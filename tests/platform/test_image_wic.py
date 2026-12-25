"""D2D 图像能力测试（WIC 解码 + 缓存 key）

覆盖：
- WIC 解码 PNG / JPEG / BMP 输出预乘 BGRA
- WIC 不可用时回退到内置 BMP 解析
- ``_ImageKeyCache``：路径按 (abspath, mtime) 失效、bytes 按内容指纹 + 身份记忆
- ``D2DRenderer.measure_image`` 尺寸缓存

说明：这些测试不需要真实窗口/渲染目标（WIC 解码与测量是 RT 无关的）。
"""

import base64
import sys

import pytest

from lyncui.platform.headless.renderer import _parse_image_size
from tests._image_data import make_bmp, make_png

if sys.platform == "win32":
    from lyncui.platform.windows import d2d_renderer as d2d
else:
    d2d = None

pytestmark = pytest.mark.skipif(d2d is None, reason="仅 Windows 平台可用")

# 1x1 JPEG（白底），用于验证 WIC 对 JPEG 的解码
_JPEG_1X1 = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0a"
    "HBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAA"
    "AAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q=="
)


@pytest.fixture(scope="module")
def renderer():
    from lyncui.platform.windows.d2d_renderer import DIRECT2D_AVAILABLE, D2DRenderer

    if not DIRECT2D_AVAILABLE:
        pytest.skip("Direct2D 不可用")
    r = D2DRenderer()
    yield r
    r.shutdown()


class TestWicDecode:
    def test_decode_png_bgra(self):
        result = d2d._decode_image(make_png(3, 2))
        assert result is not None
        width, height, pixels = result
        assert (width, height) == (3, 2)
        assert len(pixels) == 3 * 2 * 4
        # 不透明红色 → 预乘 BGRA = (B=0, G=0, R=255, A=255)
        assert tuple(pixels[:4]) == (0, 0, 255, 255)

    def test_decode_bmp(self):
        width, height, pixels = d2d._decode_image(make_bmp(4, 3))
        assert (width, height) == (4, 3)
        assert len(pixels) == 4 * 3 * 4

    def test_decode_jpeg(self):
        result = d2d._decode_image(_JPEG_1X1)
        assert result is not None
        width, height, pixels = result
        assert (width, height) == (1, 1)
        assert len(pixels) == 4

    def test_decode_invalid(self):
        assert d2d._decode_image(b"not an image") == (0, 0, b"")

    def test_bmp_fallback_when_wic_unavailable(self, monkeypatch):
        """WIC 不可用时回退到内置 BMP 解析（24bpp）。"""
        monkeypatch.setattr(d2d, "_wic_failed", True)
        monkeypatch.setattr(d2d, "_wic_factory", None, raising=False)
        width, height, pixels = d2d._decode_image(make_bmp(3, 2))
        assert (width, height) == (3, 2)
        assert len(pixels) == 3 * 2 * 4
        # 内置解析输出直通 BGRA（B=0,G=0,R=255,A=255）
        assert tuple(pixels[:4]) == (0, 0, 255, 255)

    def test_read_size_png(self):
        assert d2d._read_image_size(make_png(21, 13)) == (21.0, 13.0)

    def test_read_size_fallback_bmp_header(self, monkeypatch):
        monkeypatch.setattr(d2d, "_wic_failed", True)
        monkeypatch.setattr(d2d, "_wic_factory", None, raising=False)
        assert d2d._read_image_size(make_bmp(9, 5)) == (9.0, 5.0)


class TestMeasureImage:
    def test_measure_image_png(self, renderer):
        assert renderer.measure_image(make_png(128, 64)) == (128.0, 64.0)

    def test_measure_image_cached(self, renderer):
        data = make_png(64, 48)
        renderer._image_size_cache.clear()
        assert renderer.measure_image(data) == (64.0, 48.0)
        assert renderer.measure_image(data) == (64.0, 48.0)
        assert len(renderer._image_size_cache) == 1

    def test_measure_image_invalid(self, renderer):
        assert renderer.measure_image(b"definitely not an image") == (0.0, 0.0)


class TestImageKeyCache:
    def test_bytes_key_stable_for_same_object(self):
        cache = d2d._ImageKeyCache()
        data = make_png(4, 4)
        key1 = cache.key_for(data)
        key2 = cache.key_for(data)
        assert key1 == key2
        assert key1[0] == "bytes"

    def test_bytes_key_differs_for_different_content(self):
        cache = d2d._ImageKeyCache()
        assert cache.key_for(make_png(4, 4)) != cache.key_for(make_png(5, 4))

    def test_bytes_identity_memo_holds_reference(self):
        cache = d2d._ImageKeyCache(max_entries=2)
        data = make_png(4, 4)
        cache.key_for(data)
        assert any(entry[0] is data for entry in cache._entries.values())

    def test_bytes_entries_bounded(self):
        cache = d2d._ImageKeyCache(max_entries=2)
        for i in range(5):
            cache.key_for(make_png(i + 1, i + 1))
        assert len(cache._entries) == 2

    def test_path_key_invalidated_on_change(self, tmp_path):
        import os

        path = tmp_path / "img.png"
        path.write_bytes(make_png(4, 4))
        os.utime(path, ns=(1_000_000_000, 1_000_000_000))
        cache = d2d._ImageKeyCache()
        key1 = cache.key_for(str(path))
        assert key1[0] == "path"

        path.write_bytes(make_png(8, 8))
        os.utime(path, ns=(2_000_000_000, 2_000_000_000))
        key2 = cache.key_for(str(path))
        assert key1 != key2

    def test_missing_path_returns_none(self):
        cache = d2d._ImageKeyCache()
        assert cache.key_for("Z:/definitely/not/here.png") is None


class TestHeadlessD2DParserAgreement:
    """两个后端的尺寸解析结果一致（PNG/BMP）。"""

    def test_png_agreement(self):
        data = make_png(17, 9)
        headless_size = _parse_image_size(data)
        assert headless_size == (17.0, 9.0)
        assert d2d._read_image_size(data) == headless_size

    def test_bmp_agreement(self):
        data = make_bmp(11, 6)
        headless_size = _parse_image_size(data)
        assert headless_size == (11.0, 6.0)
        assert d2d._read_image_size(data) == headless_size
