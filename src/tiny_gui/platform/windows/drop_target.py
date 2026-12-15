"""Windows OLE IDropTarget：文件拖放的悬停 / 落下 / 拒绝反馈。

``DragAcceptFiles``（``WS_EX_ACCEPTFILES`` + ``WM_DROPFILES``）只在落下时
投递消息，无法表达“悬停中”或“拒绝”的光标。本模块用 OLE ``IDropTarget``
实现两条路径：

- ``DropRejectTarget``（禁用）：``DragEnter`` / ``DragOver`` / ``Drop``
  一律返回 ``DROPEFFECT_NONE``，由 OLE 绘制禁止光标（circle-slash）。
- ``FileDropTarget``（启用）：读取 ``IDataObject`` 的 ``CF_HDROP``，悬停与
  落下都产出回调（``DragEnter`` / ``DragOver`` / ``DragLeave`` / ``Drop``），
  效果为 ``DROPEFFECT_COPY``。
"""

import ctypes
from ctypes import (
    POINTER,
    WINFUNCTYPE,
    Structure,
    byref,
    c_long,
    c_ubyte,
    c_ulong,
    c_void_p,
    cast,
    windll,
    wintypes,
)
from typing import Any, Callable, List, Optional, Tuple

from ...core.logger import logger
from .threading_support import acquire_ole_initialization, release_ole_initialization

ole32 = windll.ole32
ole32.RegisterDragDrop.argtypes = [wintypes.HWND, c_void_p]
ole32.RegisterDragDrop.restype = c_long
ole32.RevokeDragDrop.argtypes = [wintypes.HWND]
ole32.RevokeDragDrop.restype = c_long

shell32 = windll.shell32
shell32.DragQueryFileW.argtypes = [c_void_p, wintypes.UINT, wintypes.LPCWSTR, wintypes.UINT]
shell32.DragQueryFileW.restype = wintypes.UINT

S_OK = 0
E_NOINTERFACE = ctypes.c_long(0x80004002).value
DROPEFFECT_NONE = 0
DROPEFFECT_COPY = 1

CF_HDROP = 15
DVASPECT_CONTENT = 1
TYMED_HGLOBAL = 1


class GUID(Structure):
    """Windows GUID（IID 比较用）"""

    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", c_ubyte * 8),
    ]


IID_IUnknown = GUID(0x00000000, 0, 0, (0xC0, 0, 0, 0, 0, 0, 0, 0x46))
IID_IDropTarget = GUID(0x00000122, 0, 0, (0xC0, 0, 0, 0, 0, 0, 0, 0x46))

_QueryInterface = WINFUNCTYPE(c_long, c_void_p, POINTER(GUID), POINTER(c_void_p))
_AddRef = WINFUNCTYPE(c_ulong, c_void_p)
_Release = WINFUNCTYPE(c_ulong, c_void_p)
# POINTL 按值传递（两个 LONG，共 8 字节）。用 ABI 等价的 uint64 承载：
# x86 stdcall 下 8 字节栈槽、x64 下单个 64 位整数寄存器，均与 POINTL 一致；
# ctypes 3.8 32 位在回调中使用 Structure 按值参数会崩溃，故不直接用 POINT。
_PointArg = ctypes.c_uint64
_DragEnter = WINFUNCTYPE(
    c_long, c_void_p, c_void_p, wintypes.DWORD, _PointArg, POINTER(wintypes.DWORD)
)
_DragOver = WINFUNCTYPE(c_long, c_void_p, wintypes.DWORD, _PointArg, POINTER(wintypes.DWORD))
_DragLeave = WINFUNCTYPE(c_long, c_void_p)
_Drop = WINFUNCTYPE(
    c_long, c_void_p, c_void_p, wintypes.DWORD, _PointArg, POINTER(wintypes.DWORD)
)


class _IDropTargetVtbl(Structure):
    _fields_ = [
        ("QueryInterface", _QueryInterface),
        ("AddRef", _AddRef),
        ("Release", _Release),
        ("DragEnter", _DragEnter),
        ("DragOver", _DragOver),
        ("DragLeave", _DragLeave),
        ("Drop", _Drop),
    ]


class _IDropTarget(Structure):
    _fields_ = [("lpVtbl", POINTER(_IDropTargetVtbl))]


class _FORMATETC(Structure):
    """FORMATETC（IDataObject::GetData 的格式描述）。"""

    _fields_ = [
        ("cfFormat", wintypes.WORD),
        ("ptd", c_void_p),
        ("dwAspect", wintypes.DWORD),
        ("lindex", wintypes.LONG),
        ("tymed", wintypes.DWORD),
    ]


class _STGMEDIUM(Structure):
    """STGMEDIUM（CF_HDROP 走 TYMED_HGLOBAL，句柄在 hGlobal）。"""

    _fields_ = [
        ("tymed", wintypes.DWORD),
        ("hGlobal", c_void_p),
        ("pUnkForRelease", c_void_p),
    ]


_GetData = WINFUNCTYPE(c_long, c_void_p, POINTER(_FORMATETC), POINTER(_STGMEDIUM))


class _IDataObjectVtbl(Structure):
    # 只声明到 GetData（第 4 个方法）；前面的 QueryInterface/AddRef/Release
    # 仅占位，保证 GetData 在正确的 vtable 偏移。
    _fields_ = [
        ("QueryInterface", c_void_p),
        ("AddRef", c_void_p),
        ("Release", c_void_p),
        ("GetData", _GetData),
    ]


class _IDataObject(Structure):
    _fields_ = [("lpVtbl", POINTER(_IDataObjectVtbl))]


ole32.ReleaseStgMedium.argtypes = [POINTER(_STGMEDIUM)]
ole32.ReleaseStgMedium.restype = c_long


def _guid_matches(guid: GUID, expected: GUID) -> bool:
    return (
        guid.Data1 == expected.Data1
        and guid.Data2 == expected.Data2
        and guid.Data3 == expected.Data3
        and bytes(guid.Data4) == bytes(expected.Data4)
    )


def _decode_pointl(value: Any) -> Tuple[int, int]:
    """POINTL（按值打包为 64 位：低 32 位 x、高 32 位 y）→ 有符号坐标。"""
    if not isinstance(value, int):
        value = int(getattr(value, "value", 0))
    return (
        ctypes.c_int32(value & 0xFFFFFFFF).value,
        ctypes.c_int32((value >> 32) & 0xFFFFFFFF).value,
    )


def _files_from_hdrop(hdrop) -> List[str]:
    """从 CF_HDROP（HGLOBAL）读取文件路径列表。"""
    file_count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
    files: List[str] = []
    for index in range(file_count):
        length = shell32.DragQueryFileW(hdrop, index, None, 0)
        if length <= 0:
            continue
        buffer = ctypes.create_unicode_buffer(length + 1)
        shell32.DragQueryFileW(hdrop, index, buffer, length + 1)
        files.append(buffer.value)
    return files


class DropRejectTarget:
    """最小 IDropTarget：始终拒绝拖放，让 OLE 显示“禁止”光标。

    对象生命周期由 WindowsWindow 持有：``register()`` 后 OLE 可能 AddRef /
    Release；本类的 Release 只递减计数，不释放 Python 对象，避免回调期间
    对象被回收。窗口销毁前调用 ``revoke()`` 注销。
    """

    def __init__(self, hwnd):
        self._hwnd = hwnd
        self._ref_count = 1  # 本对象自身持有的引用
        self._vtbl = _IDropTargetVtbl(
            _QueryInterface(self._query_interface),
            _AddRef(self._add_ref),
            _Release(self._release),
            _DragEnter(self._drag_enter),
            _DragOver(self._drag_over),
            _DragLeave(self._drag_leave),
            _Drop(self._drop),
        )
        self._interface = _IDropTarget(cast(byref(self._vtbl), POINTER(_IDropTargetVtbl)))
        self._registered = False
        self._ole_acquired = False

    @property
    def is_registered(self) -> bool:
        return self._registered

    def register(self) -> bool:
        """注册为窗口的 OLE 拖放目标（幂等）。

        ``RegisterDragDrop`` 要求线程已初始化 OLE；本方法按需获取
        ``OleInitialize`` 引用，并在注册失败或 ``revoke()`` 时配对释放。
        """
        if self._registered:
            return True
        if not self._ole_acquired:
            self._ole_acquired = acquire_ole_initialization()
        if not self._ole_acquired:
            return False
        try:
            hr = ole32.RegisterDragDrop(self._hwnd, cast(byref(self._interface), c_void_p))
            self._registered = hr == S_OK
            if not self._registered:
                logger.warning("RegisterDragDrop failed: 0x%08X", hr & 0xFFFFFFFF)
        except OSError as exc:
            logger.warning("RegisterDragDrop failed: %s", exc)
            self._registered = False
        if not self._registered:
            release_ole_initialization()
            self._ole_acquired = False
        return self._registered

    def revoke(self) -> None:
        """注销拖放目标（幂等）。"""
        if self._registered:
            try:
                ole32.RevokeDragDrop(self._hwnd)
            except OSError as exc:
                logger.debug("RevokeDragDrop failed: %s", exc)
            self._registered = False
        if self._ole_acquired:
            release_ole_initialization()
            self._ole_acquired = False

    # ---------------- COM vtable ----------------

    def _query_interface(self, this, riid, ppv):
        if not ppv:
            return E_NOINTERFACE
        if riid:
            guid = riid.contents
            if _guid_matches(guid, IID_IUnknown) or _guid_matches(guid, IID_IDropTarget):
                ppv[0] = ctypes.addressof(self._interface)
                self._ref_count += 1
                return S_OK
        ppv[0] = None
        return E_NOINTERFACE

    def _add_ref(self, this):
        self._ref_count += 1
        return self._ref_count

    def _release(self, this):
        if self._ref_count > 0:
            self._ref_count -= 1
        return self._ref_count

    @staticmethod
    def _reject(pdw_effect):
        if pdw_effect:
            pdw_effect[0] = DROPEFFECT_NONE

    def _drag_enter(self, this, data_object, key_state, point, pdw_effect):
        self._reject(pdw_effect)
        return S_OK

    def _drag_over(self, this, key_state, point, pdw_effect):
        self._reject(pdw_effect)
        return S_OK

    def _drag_leave(self, this):
        return S_OK

    def _drop(self, this, data_object, key_state, point, pdw_effect):
        self._reject(pdw_effect)
        return S_OK


class FileDropTarget(DropRejectTarget):
    """接受文件拖放的 OLE IDropTarget：悬停/离开/落下回调。

    回调签名均为 ``(files: List[str], x: int, y: int)``（屏幕物理像素坐标，
    DragLeave 使用最后一次 DragEnter/DragOver 的坐标）。回调异常被隔离，
    不会穿过 COM 边界。
    """

    def __init__(
        self,
        hwnd,
        *,
        on_enter: Optional[Callable[[List[str], int, int], None]] = None,
        on_over: Optional[Callable[[List[str], int, int], None]] = None,
        on_leave: Optional[Callable[[List[str], int, int], None]] = None,
        on_drop: Optional[Callable[[List[str], int, int], None]] = None,
    ):
        super().__init__(hwnd)
        self._on_enter = on_enter
        self._on_over = on_over
        self._on_leave = on_leave
        self._on_drop = on_drop
        self._files: List[str] = []
        self._last_point: Tuple[int, int] = (0, 0)

    def revoke(self) -> None:
        super().revoke()
        self._files = []

    @staticmethod
    def _set_effect(pdw_effect, effect: int) -> None:
        if pdw_effect:
            pdw_effect[0] = effect

    @staticmethod
    def _notify(callback, files: List[str], point: Tuple[int, int]) -> None:
        if callback is None:
            return
        try:
            callback(files, point[0], point[1])
        except Exception:
            logger.exception("FileDropTarget callback failed")

    @staticmethod
    def _extract_files(data_object) -> List[str]:
        """通过 IDataObject::GetData(CF_HDROP, TYMED_HGLOBAL) 读取文件列表。"""
        if not data_object:
            return []
        if isinstance(data_object, int):
            data_ptr = data_object
        else:
            data_ptr = int(getattr(data_object, "value", 0) or 0)
        if not data_ptr:
            return []
        try:
            obj = ctypes.cast(ctypes.c_void_p(data_ptr), POINTER(_IDataObject)).contents
            vtbl = obj.lpVtbl.contents
            fmt = _FORMATETC()
            fmt.cfFormat = CF_HDROP
            fmt.ptd = None
            fmt.dwAspect = DVASPECT_CONTENT
            fmt.lindex = -1
            fmt.tymed = TYMED_HGLOBAL
            medium = _STGMEDIUM()
            hr = vtbl.GetData(ctypes.c_void_p(data_ptr), byref(fmt), byref(medium))
            if hr != S_OK:
                return []
            try:
                if not medium.hGlobal:
                    return []
                return _files_from_hdrop(medium.hGlobal)
            finally:
                ole32.ReleaseStgMedium(byref(medium))
        except Exception:
            logger.debug("Failed to extract CF_HDROP from IDataObject", exc_info=True)
            return []

    def _drag_enter(self, this, data_object, key_state, point, pdw_effect):
        files = self._extract_files(data_object)
        if not files:
            self._set_effect(pdw_effect, DROPEFFECT_NONE)
            return S_OK
        self._files = files
        self._last_point = _decode_pointl(point)
        self._set_effect(pdw_effect, DROPEFFECT_COPY)
        self._notify(self._on_enter, files, self._last_point)
        return S_OK

    def _drag_over(self, this, key_state, point, pdw_effect):
        if not self._files:
            self._set_effect(pdw_effect, DROPEFFECT_NONE)
            return S_OK
        self._last_point = _decode_pointl(point)
        self._set_effect(pdw_effect, DROPEFFECT_COPY)
        self._notify(self._on_over, self._files, self._last_point)
        return S_OK

    def _drag_leave(self, this):
        if self._files:
            files = self._files
            self._files = []
            self._notify(self._on_leave, files, self._last_point)
        return S_OK

    def _drop(self, this, data_object, key_state, point, pdw_effect):
        files = self._files or self._extract_files(data_object)
        self._files = []
        if not files:
            self._set_effect(pdw_effect, DROPEFFECT_NONE)
            return S_OK
        point_xy = _decode_pointl(point)
        self._set_effect(pdw_effect, DROPEFFECT_COPY)
        self._notify(self._on_drop, files, point_xy)
        return S_OK
