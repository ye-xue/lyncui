"""浮层软阴影：离屏位图缓存与回退路径。"""

import pytest

from lyncui.core import Rect
from lyncui.platform import hints
from lyncui.theme import theme_manager
from lyncui.ui.feedback._shadow import _LAYERS, paint_elevated_shadow


class _Offscreen:
    """离屏绘制回调收到的上下文（记录绘制指令）"""

    def __init__(self, owner):
        self.owner = owner

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self.owner.offscreen_rects.append((rect, radius, fill_color))


class _CachedContext:
    """模拟支持位图缓存的 IGraphicsContext"""

    def __init__(self, scale: float = 1.0):
        self._scale = scale
        self.cache = {}
        self.drawn = []
        self.rects = []
        self.offscreen_rects = []

    @property
    def cache_scale(self) -> float:
        return self._scale

    def create_bitmap_cache(self, cache_id, width, height, draw_fn) -> bool:
        if cache_id in self.cache:
            return True
        self.cache[cache_id] = (width, height)
        draw_fn(_Offscreen(self))
        return True

    def draw_bitmap_cache(self, cache_id, rect, opacity: float = 1.0) -> bool:
        if cache_id not in self.cache:
            return False
        self.drawn.append((cache_id, rect, opacity))
        return True

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self.rects.append((rect, radius))


class _PlainContext:
    """模拟不支持位图缓存的上下文（headless / 假上下文）"""

    def __init__(self):
        self.rects = []

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self.rects.append((rect, radius))


class TestElevatedShadowCache:
    RADIUS = 8.0

    def test_first_paint_rasterizes_once_and_blits(self):
        ctx = _CachedContext()
        rect = Rect(10, 20, 200, 60)

        paint_elevated_shadow(ctx, rect, self.RADIUS)

        assert len(ctx.cache) == 1
        assert len(ctx.offscreen_rects) == _LAYERS  # 8 层在离屏上下文中绘制
        assert ctx.rects == []  # 主上下文不再逐层绘制
        assert len(ctx.drawn) == 1

        shadow_rect = ctx.drawn[0][1]
        theme = theme_manager.current_theme
        spread = float(theme.shadow_secondary_blur) / 2  # CSS blur 语义：外侧 = blur / 2
        assert shadow_rect.width == rect.width + spread * 2
        assert shadow_rect.height == (
            rect.height + spread * 2 + abs(float(theme.shadow_secondary_offset_y))
        )
        assert shadow_rect.x == rect.x - spread
        assert shadow_rect.y == rect.y - spread + min(
            0.0, float(theme.shadow_secondary_offset_y)
        )

    def test_second_paint_hits_cache(self):
        ctx = _CachedContext()
        rect = Rect(10, 20, 200, 60)

        paint_elevated_shadow(ctx, rect, self.RADIUS)
        paint_elevated_shadow(ctx, rect, self.RADIUS)

        assert len(ctx.cache) == 1
        assert len(ctx.offscreen_rects) == _LAYERS  # 只栅格化了一次
        assert len(ctx.drawn) == 2
        assert ctx.rects == []

    def test_size_and_scale_change_create_new_cache_entries(self):
        ctx = _CachedContext()
        paint_elevated_shadow(ctx, Rect(0, 0, 200, 60), self.RADIUS)
        paint_elevated_shadow(ctx, Rect(0, 0, 200, 90), self.RADIUS)
        assert len(ctx.cache) == 2

        scaled = _CachedContext(scale=2.0)
        paint_elevated_shadow(scaled, Rect(0, 0, 200, 60), self.RADIUS)
        key_cached = next(iter(ctx.cache))
        key_scaled = next(iter(scaled.cache))
        assert key_cached != key_scaled

    def test_falls_back_to_direct_layers_without_cache(self):
        ctx = _PlainContext()
        paint_elevated_shadow(ctx, Rect(0, 0, 100, 40), self.RADIUS)
        assert len(ctx.rects) == _LAYERS


class TestBitmapCacheHint:
    """``LYNCUI_BITMAP_CACHE=0`` 关闭离屏缓存（远程桌面逃生口）。"""

    RADIUS = 8.0

    @pytest.fixture(autouse=True)
    def _clean_hints(self):
        hints.reset_hints()
        yield
        hints.reset_hints()

    def test_disabled_hint_falls_back_to_direct_layers(self):
        hints.set_hint(hints.BITMAP_CACHE, "0")
        ctx = _CachedContext()

        paint_elevated_shadow(ctx, Rect(0, 0, 100, 40), self.RADIUS)

        assert ctx.cache == {}
        assert ctx.drawn == []
        assert len(ctx.rects) == _LAYERS

    def test_enabled_hint_keeps_bitmap_cache(self):
        hints.set_hint(hints.BITMAP_CACHE, "1")
        ctx = _CachedContext()

        paint_elevated_shadow(ctx, Rect(0, 0, 100, 40), self.RADIUS)

        assert len(ctx.cache) == 1
        assert len(ctx.drawn) == 1
        assert ctx.rects == []
