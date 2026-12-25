"""D2D 图像解码（WIC + 内置 BMP 回退）与缓存 key（T4.3 拆分）

WIC 工厂为进程级单例（``_wic_factory`` / ``_wic_failed``）；解码失败时
回退到纯 Python BMP 解析。``_ImageKeyCache`` 为路径/字节输入生成稳定 key。
"""

import hashlib
import os
import struct
from collections import OrderedDict
from ctypes import POINTER, byref, c_long, c_ubyte, c_uint, c_void_p, windll

from ...core.logger import logger
from .d2d_com import (
    CLSID_WICImagingFactory,
    GUID_WICPixelFormat32bppPBGRA,
    IID_IWICImagingFactory,
    _wic_converter_initialize,
    _wic_create_decoder_from_filename,
    _wic_create_decoder_from_stream,
    _wic_decoder_get_frame,
    _wic_factory_create_format_converter,
    _wic_factory_create_stream,
    _wic_source_copy_pixels,
    _wic_source_get_size,
    _wic_stream_initialize_from_memory,
    com_release,
)
from .threading_support import acquire_com_apartment, release_com_apartment


def _load_image_bytes(image_data):
    if isinstance(image_data, bytes):
        return image_data
    if isinstance(image_data, str):
        try:
            with open(image_data, "rb") as f:
                return f.read()
        except Exception:
            return None
    return None


def _parse_bmp_to_bgra(bmp_bytes):
    if len(bmp_bytes) < 54:
        return 0, 0, b""
    if bmp_bytes[0:2] != b"BM":
        return 0, 0, b""

    data_offset = struct.unpack_from("<I", bmp_bytes, 10)[0]
    width = struct.unpack_from("<i", bmp_bytes, 18)[0]
    height = abs(struct.unpack_from("<i", bmp_bytes, 22)[0])
    top_down = struct.unpack_from("<i", bmp_bytes, 22)[0] < 0
    bpp = struct.unpack_from("<H", bmp_bytes, 28)[0]
    compression = struct.unpack_from("<I", bmp_bytes, 30)[0]

    if compression != 0:
        return width, height, b""

    row_size = ((width * bpp + 31) // 32) * 4
    pixel_data = bmp_bytes[data_offset : data_offset + row_size * height]
    bgra = bytearray()

    if bpp == 32:
        for row_idx in range(height):
            src_row_start = (height - 1 - row_idx) * row_size if not top_down else row_idx * row_size
            for x in range(width):
                off = src_row_start + x * 4
                b, g, r, a = pixel_data[off], pixel_data[off + 1], pixel_data[off + 2], pixel_data[off + 3]
                if a == 0:
                    a = 255
                bgra.extend([b, g, r, a])
    elif bpp == 24:
        for row_idx in range(height):
            src_row_start = (height - 1 - row_idx) * row_size if not top_down else row_idx * row_size
            for x in range(width):
                off = src_row_start + x * 3
                b, g, r = pixel_data[off], pixel_data[off + 1], pixel_data[off + 2]
                bgra.extend([b, g, r, 255])
    else:
        return 0, 0, b""

    return width, height, bytes(bgra)


# ==================== 图像解码与缓存 key ====================

_wic_factory = None
_wic_failed = False


def _get_wic_factory():
    """懒创建 WIC 成像工厂（进程级单例）。初始化失败后不再重试。"""
    global _wic_factory, _wic_failed
    if _wic_factory is not None or _wic_failed:
        return _wic_factory
    # WIC 工厂为进程级单例：创建线程持有 COM 套间引用直到进程退出
    if not acquire_com_apartment():
        _wic_failed = True
        logger.warning("[D2D] COM apartment unavailable for WIC imaging factory")
        return None
    try:
        ole32 = windll.ole32
        ole32.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_uint, c_void_p, POINTER(c_void_p)]
        ole32.CoCreateInstance.restype = c_long

        factory = c_void_p()
        hr = ole32.CoCreateInstance(
            byref(CLSID_WICImagingFactory), None, 1, byref(IID_IWICImagingFactory), byref(factory)
        )
        if hr != 0 or not factory:
            _wic_failed = True
            release_com_apartment()
            logger.warning("[D2D] WIC imaging factory unavailable: 0x%08X", hr & 0xFFFFFFFF)
            return None
        _wic_factory = factory
        return _wic_factory
    except Exception as e:
        _wic_failed = True
        release_com_apartment()
        logger.debug("[D2D] WIC init failed: %s", e)
        return None


def _wic_open_frame(image_data):
    """打开 WIC 解码器并取出第 0 帧。

    Returns:
        (factory, frame, keepalive) —— keepalive 为 bytes 输入时保持存活的缓冲区；
        失败返回 (None, None, None)。
        调用方必须在用完后 com_release(frame)。

    Note:
        decoder/stream 在返回前已释放：frame 持有必要的解码状态引用。
    """
    factory = _get_wic_factory()
    if factory is None:
        return None, None, None

    decoder = None
    stream = None
    keepalive = None
    frame = None
    try:
        if isinstance(image_data, str):
            hr, decoder = _wic_create_decoder_from_filename(factory, image_data)
        elif isinstance(image_data, bytes) and image_data:
            hr, stream = _wic_factory_create_stream(factory)
            if hr != 0 or not stream:
                return None, None, None
            keepalive = (c_ubyte * len(image_data)).from_buffer_copy(image_data)
            hr = _wic_stream_initialize_from_memory(stream, keepalive, len(image_data))
            if hr != 0:
                return None, None, None
            hr, decoder = _wic_create_decoder_from_stream(factory, stream)
        else:
            return None, None, None

        if hr != 0 or not decoder:
            return None, None, None
        hr, frame = _wic_decoder_get_frame(decoder)
        if hr != 0 or not frame:
            return None, None, None
        return factory, frame, keepalive
    except Exception as e:
        logger.debug("[D2D] WIC open frame failed: %s", e)
        if frame:
            com_release(frame)
        return None, None, None
    finally:
        if decoder:
            com_release(decoder)
        if stream:
            com_release(stream)


def _wic_read_image_size(image_data):
    """通过 WIC 读取图像自然尺寸；失败返回 None。"""
    factory, frame, _keepalive = _wic_open_frame(image_data)
    if frame is None:
        return None
    try:
        hr, width, height = _wic_source_get_size(frame)
        if hr != 0 or width <= 0 or height <= 0:
            return None
        return (float(width), float(height))
    except Exception as e:
        logger.debug("[D2D] WIC read size failed: %s", e)
        return None
    finally:
        com_release(frame)


def _wic_decode_image(image_data):
    """通过 WIC 解码为预乘 BGRA；失败返回 None。

    Returns:
        (width, height, bgra_bytes) 或 None
    """
    factory, frame, _keepalive = _wic_open_frame(image_data)
    if frame is None:
        return None
    converter = None
    try:
        hr, converter = _wic_factory_create_format_converter(factory)
        if hr != 0 or not converter:
            return None
        hr = _wic_converter_initialize(converter, frame, GUID_WICPixelFormat32bppPBGRA)
        if hr != 0:
            return None
        hr, width, height = _wic_source_get_size(converter)
        if hr != 0 or width <= 0 or height <= 0:
            return None
        stride = width * 4
        buffer_size = stride * height
        pixel_buffer = (c_ubyte * buffer_size)()
        hr = _wic_source_copy_pixels(converter, pixel_buffer, stride, buffer_size)
        if hr != 0:
            return None
        return (width, height, bytes(pixel_buffer))
    except Exception as e:
        logger.debug("[D2D] WIC decode failed: %s", e)
        return None
    finally:
        if converter:
            com_release(converter)
        com_release(frame)


def _parse_bmp_size(bmp_bytes):
    """从 BMP 文件头读取宽高；失败返回 (0, 0)。"""
    if len(bmp_bytes) < 26 or bmp_bytes[0:2] != b"BM":
        return 0, 0
    width = struct.unpack_from("<i", bmp_bytes, 18)[0]
    height = abs(struct.unpack_from("<i", bmp_bytes, 22)[0])
    return width, height


def _decode_image(image_data):
    """解码图像为预乘 BGRA（WIC 优先，BMP 纯 Python 回退）。

    Returns:
        (width, height, bgra_bytes)；失败返回 (0, 0, b"")
    """
    result = _wic_decode_image(image_data)
    if result is not None:
        return result
    bmp_bytes = _load_image_bytes(image_data)
    if bmp_bytes is None:
        return 0, 0, b""
    return _parse_bmp_to_bgra(bmp_bytes)


def _read_image_size(image_data):
    """读取图像自然尺寸（WIC 优先，BMP 头回退）。

    Returns:
        (width, height)（浮点数）；失败返回 (0.0, 0.0)
    """
    size = _wic_read_image_size(image_data)
    if size is not None:
        return size
    bmp_bytes = _load_image_bytes(image_data)
    if bmp_bytes is None:
        return (0.0, 0.0)
    width, height = _parse_bmp_size(bmp_bytes)
    if width <= 0 or height <= 0:
        return (0.0, 0.0)
    return (float(width), float(height))


class _ImageKeyCache:
    """图像缓存 key 生成器（路径按 mtime、bytes 按内容指纹）。

    - 路径输入：``(abspath, mtime_ns, size)``，文件修改后自动失效
    - bytes 输入：首次遇到对象时计算 blake2b 指纹并缓存；
      映射持有 bytes 强引用（最多 16 个），杜绝 ``id()`` 复用导致的误判，
      也避免大字节流每帧重复哈希
    """

    def __init__(self, max_entries: int = 16):
        self._entries: "OrderedDict[int, tuple]" = OrderedDict()
        self._max_entries = max(1, max_entries)

    def key_for(self, image_data):
        if isinstance(image_data, str):
            try:
                st = os.stat(image_data)
            except OSError:
                return None
            return ("path", os.path.abspath(image_data), st.st_mtime_ns, st.st_size)
        if isinstance(image_data, bytes) and image_data:
            obj_id = id(image_data)
            entry = self._entries.get(obj_id)
            if entry is not None and entry[0] is image_data:
                self._entries.move_to_end(obj_id)
                return entry[1]
            key = ("bytes", hashlib.blake2b(image_data, digest_size=16).digest())
            self._entries[obj_id] = (image_data, key)
            self._entries.move_to_end(obj_id)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
            return key
        return None


