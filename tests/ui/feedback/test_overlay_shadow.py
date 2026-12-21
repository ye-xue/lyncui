"""浮层阴影成组 / 表面圆角 / 面板语言统一（P1-A）回归测试。

覆盖：
- ``_shadow.paint_shadow_group`` 按档成组读取 color/offset/blur，逐层外扩；
- Modal / Drawer / Popover / Popconfirm / Tooltip / Menu 弹层 / Dropdown / Cascader
  面板绘制次级软阴影（headless 走逐层回退，可断言），表面圆角统一 ``border_radius_lg``；
- 浮层面板去 1px 描边（阴影 + bg_elevated 语言）；
- 阴影溢出布局矩形时 ``paint_bounds()`` 保守覆盖；
- 主题切换（border_radius / is_dark）下渲染不报错且令牌跟随；
- 本任务字重收口：popover 标题 / Menu 激活项 / 菜单面板激活项 == 600。
"""

from tiny_gui.core import Color, Rect
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    Button,
    Cascader,
    Drawer,
    Dropdown,
    Menu,
    MenuItem,
    Modal,
    Popconfirm,
    Popover,
    Tooltip,
    Window,
)
from tiny_gui.ui.enums import MenuMode
from tiny_gui.ui.feedback._shadow import (
    _LAYERS,
    paint_elevated_shadow,
    paint_shadow_group,
    shadow_group_bounds,
)

_GROUPS = ("light", "medium", "secondary")


# ==================== 测试替身 ====================


class _Recorder:
    """记录 draw_rectangle 的极简上下文（无位图缓存 → 逐层回退路径）。"""

    def __init__(self):
        self.calls = []

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self.calls.append(
            {
                "method": "draw_rectangle",
                "rect": rect,
                "fill": fill_color,
                "border": border_color,
                "border_width": border_width,
                "radius": radius,
            }
        )


class _CachedRecorder(_Recorder):
    """模拟支持位图缓存的上下文（离屏只栅格化一次）。"""

    def __init__(self):
        super().__init__()
        self.cache = {}
        self.offscreen_calls = []
        self.blits = 0

    def create_bitmap_cache(self, cache_id, width, height, draw_fn) -> bool:
        if cache_id in self.cache:
            return True
        self.cache[cache_id] = (width, height)
        draw_fn(self)
        return True

    def draw_bitmap_cache(self, cache_id, rect, opacity: float = 1.0) -> bool:
        if cache_id not in self.cache:
            return False
        self.blits += 1
        return True


def _group_color(group: str) -> Color:
    return getattr(theme_manager.current_theme, f"shadow_{group}_color")


def _shadow_rects(calls, group="secondary"):
    """从绘制记录中筛出某档成组阴影层。

    成组阴影：rgb 同档、单层 alpha = 整档颜色 / 8（逐层叠加），半径随层外扩。
    """
    color = _group_color(group)
    layer_alpha = max(1, round(color.a / _LAYERS))
    return [
        call
        for call in calls
        if call["method"] == "draw_rectangle"
        and call.get("fill") is not None
        and call["fill"].a == layer_alpha
        and call["radius"] > 0
        and call["fill"].r == color.r
        and call["fill"].g == color.g
        and call["fill"].b == color.b
    ]


def _surface_rects(calls, theme, width, height):
    """筛出尺寸匹配的浮层表面（bg_elevated 矩形）。"""
    return [
        call
        for call in calls
        if call["method"] == "draw_rectangle"
        and call.get("fill") == theme.bg_elevated
        and abs(call["rect"].width - width) < 0.5
        and abs(call["rect"].height - height) < 0.5
    ]


class _restore_theme:
    """用例结束恢复原主题注册名。"""

    def __enter__(self):
        self._original = theme_manager.current_theme.name
        return self

    def __exit__(self, *exc_info):
        theme_manager.set_theme(self._original)
        return False


def _use_theme(name: str, **seed_kwargs):
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    theme_manager.set_theme(name)
    return theme_manager.current_theme


# ==================== paint_shadow_group ====================


class TestPaintShadowGroup:
    def test_each_group_reads_same_tier_tokens(self):
        for group in _GROUPS:
            ctx = _Recorder()
            color = _group_color(group)
            blur = float(getattr(theme_manager.current_theme, f"shadow_{group}_blur"))
            offset = float(getattr(theme_manager.current_theme, f"shadow_{group}_offset_y"))
            paint_shadow_group(ctx, Rect(10, 20, 200, 60), 8.0, group=group)

            assert len(ctx.calls) == _LAYERS
            layer = ctx.calls[0]
            assert layer["fill"].r == color.r
            assert layer["fill"].g == color.g
            assert layer["fill"].b == color.b
            assert layer["fill"].a == max(1, round(color.a / _LAYERS))
            # 最外层（i=_LAYERS）：外扩 spread（blur / 2，CSS 语义）+ 整档 offset
            spread = blur / 2
            assert layer["rect"].x == 10 - spread
            assert layer["rect"].y == 20 - spread + offset
            assert layer["rect"].width == 200 + spread * 2
            assert layer["rect"].height == 60 + spread * 2
            assert layer["radius"] == 8.0 + spread
            # 逐层半径单调增长
            radii = [call["radius"] for call in ctx.calls]
            assert radii == sorted(radii, reverse=True)
            assert len(set(radii)) == _LAYERS

    def test_groups_use_distinct_cache_entries(self):
        ctx = _CachedRecorder()
        rect = Rect(0, 0, 100, 40)
        paint_shadow_group(ctx, rect, 8.0, group="light")
        paint_shadow_group(ctx, rect, 8.0, group="medium")
        paint_shadow_group(ctx, rect, 8.0, group="light")
        assert len(ctx.cache) == 2  # light / medium 各一份位图
        assert ctx.blits == 3  # 首次栅格化后即 blit；第二次 light 直接命中缓存

    def test_unknown_group_raises(self):
        import pytest

        ctx = _Recorder()
        with pytest.raises(ValueError):
            paint_shadow_group(ctx, Rect(0, 0, 10, 10), 4.0, group="heavy")

    def test_opacity_scales_alpha_only(self):
        theme = theme_manager.current_theme
        full = _Recorder()
        paint_shadow_group(full, Rect(0, 0, 100, 40), 8.0, group="light")
        half = _Recorder()
        paint_shadow_group(half, Rect(0, 0, 100, 40), 8.0, group="light", opacity=0.5)
        assert half.calls[0]["fill"].a < full.calls[0]["fill"].a
        assert half.calls[0]["fill"].r == theme.shadow_light_color.r

        none = _Recorder()
        paint_shadow_group(none, Rect(0, 0, 100, 40), 8.0, group="light", opacity=0.0)
        assert none.calls == []

    def test_elevated_shadow_is_secondary_group(self):
        plain = _Recorder()
        paint_shadow_group(plain, Rect(0, 0, 120, 50), 8.0, group="secondary")
        elevated = _Recorder()
        paint_elevated_shadow(elevated, Rect(0, 0, 120, 50), 8.0)
        assert [call["rect"] for call in elevated.calls] == [call["rect"] for call in plain.calls]
        assert [call["radius"] for call in elevated.calls] == [call["radius"] for call in plain.calls]

    def test_bounds_cover_all_layers(self):
        for group in _GROUPS:
            theme = theme_manager.current_theme
            blur = float(getattr(theme, f"shadow_{group}_blur"))
            offset = float(getattr(theme, f"shadow_{group}_offset_y"))
            spread = blur / 2  # CSS blur 语义：外侧光晕 = blur / 2
            left, top, width, height = shadow_group_bounds(100.0, 40.0, group=group)
            assert left == -spread
            assert top == -spread + min(0.0, offset)
            assert width == 100.0 + spread * 2
            assert height == 40.0 + spread * 2 + abs(offset)
            # 每层绘制矩形都应落在边界内
            ctx = _Recorder()
            paint_shadow_group(ctx, Rect(0, 0, 100, 40), 8.0, group=group)
            for call in ctx.calls:
                assert call["rect"].x >= left - 1e-6
                assert call["rect"].y >= top - 1e-6
                assert call["rect"].x + call["rect"].width <= left + width + 1e-6
                assert call["rect"].y + call["rect"].height <= top + height + 1e-6


# ==================== Modal ====================


def _mount_modal(headless_runner, **kwargs):
    win = Window(title="modal-shadow", width=480, height=320)
    modal = Modal(title="标题", content="内容", **kwargs)
    win.add_child(modal)
    runner = headless_runner(win)
    runner.pump_frame()
    modal.show()
    runner.pump_frame()
    # 固定入场动画为完成态，消除帧间进度抖动（同 test_dialog 既有做法）
    win.animation_manager.finish_all()
    modal.request_repaint()
    return win, runner, modal


class TestModalShadow:
    def test_panel_has_secondary_shadow_and_surface_radius(self, headless_runner):
        with _restore_theme():
            _win, runner, modal = _mount_modal(headless_runner)
            ctx = runner.pump_frame()
            theme = theme_manager.current_theme
            container = modal._modal_container
            assert container is not None

            surfaces = _surface_rects(ctx.calls, theme, container.width, container.height)
            assert surfaces, "Modal 面板应以 bg_elevated 绘制"
            assert surfaces[0]["radius"] == theme.border_radius_lg
            assert surfaces[0]["border"] is None

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Modal 面板应绘制次级软阴影"
            assert layers[0]["radius"] > theme.border_radius_lg

    def test_paint_bounds_cover_panel_shadow(self, headless_runner):
        with _restore_theme():
            _win, _runner, modal = _mount_modal(headless_runner)
            container = modal._modal_container
            assert container is not None
            sx, sy, sw, sh = shadow_group_bounds(container.width, container.height)
            left, top, width, height = modal.paint_bounds()
            assert left <= container.offset_x + sx + 1e-6
            assert top <= container.offset_y + sy + 1e-6
            assert left + width >= container.offset_x + sx + sw - 1e-6
            assert top + height >= container.offset_y + sy + sh - 1e-6

    def test_radius_follows_seed_tokens(self, headless_runner):
        with _restore_theme():
            theme = _use_theme("_p1a_modal_radius", border_radius=14)
            assert theme.border_radius_lg == 16
            _win, runner, modal = _mount_modal(headless_runner)
            ctx = runner.pump_frame()
            container = modal._modal_container
            assert container is not None
            surfaces = _surface_rects(ctx.calls, theme, container.width, container.height)
            assert surfaces and surfaces[0]["radius"] == 16
            layers = _shadow_rects(ctx.calls, "secondary")
            spread = float(theme.shadow_secondary_blur) / 2  # CSS blur 语义
            assert layers and layers[0]["radius"] == 16 + spread

    def test_dark_theme_shadow_tokens_follow(self, headless_runner):
        with _restore_theme():
            theme = _use_theme("_p1a_modal_dark", is_dark=True)
            _win, runner, modal = _mount_modal(headless_runner)
            ctx = runner.pump_frame()
            layers = _shadow_rects(ctx.calls, "secondary")
            assert layers
            assert layers[0]["fill"].r == theme.shadow_secondary_color.r
            assert layers[0]["fill"].a <= theme.shadow_secondary_color.a


# ==================== Drawer ====================


def _mount_drawer(headless_runner, **kwargs):
    drawer = Drawer(title="抽屉", open=True, **kwargs)
    win = Window(title="drawer-shadow", width=600, height=400, child=drawer)
    runner = headless_runner(win)
    runner.pump_frame()
    win.animation_manager.finish_all()
    drawer.request_repaint()
    return win, runner, drawer


class TestDrawerShadow:
    def test_panel_radius_and_secondary_shadow(self, headless_runner):
        with _restore_theme():
            _win, runner, drawer = _mount_drawer(headless_runner)
            ctx = runner.pump_frame()
            theme = theme_manager.current_theme
            panel_w = drawer._panel_width
            panel_h = drawer._panel_height

            surfaces = _surface_rects(ctx.calls, theme, panel_w, panel_h)
            assert surfaces, "Drawer 面板应以 bg_elevated 绘制"
            # antd Drawer `-section` 无圆角
            assert surfaces[0]["radius"] == 0
            assert surfaces[0]["border"] is None

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Drawer 面板应绘制次级软阴影"

    def test_paint_bounds_cover_panel_shadow(self, headless_runner):
        with _restore_theme():
            _win, _runner, drawer = _mount_drawer(headless_runner)
            theme = theme_manager.current_theme
            offset = float(theme.shadow_secondary_offset_y)
            panel_x, panel_y, panel_w, panel_h = drawer._panel_bounds_local()
            sx, sy, sw, sh = shadow_group_bounds(
                panel_w, panel_h, offset_x=-offset, offset_y=0.0
            )
            left, top, width, height = drawer.paint_bounds()
            assert left <= panel_x + sx + 1e-6
            assert top <= panel_y + sy + 1e-6
            assert left + width >= panel_x + sx + sw - 1e-6
            assert top + height >= panel_y + sy + sh - 1e-6

    def test_radius_does_not_follow_seed_tokens(self, headless_runner):
        with _restore_theme():
            theme = _use_theme("_p1a_drawer_radius", border_radius=14)
            _win, runner, drawer = _mount_drawer(headless_runner)
            ctx = runner.pump_frame()
            surfaces = _surface_rects(ctx.calls, theme, drawer._panel_width, drawer._panel_height)
            assert surfaces and surfaces[0]["radius"] == 0


# ==================== 锚定气泡（Popover / Popconfirm / Tooltip） ====================


def _mount_child(headless_runner, child, *, width=420, height=320):
    win = Window(title="bubble-shadow", width=width, height=height, child=child)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestBubbleShadows:
    def test_popover_bubble_has_shadow_and_no_border(self, headless_runner):
        with _restore_theme():
            popover = Popover(title="标题", content="内容", child=Button(text="触发"))
            _win, runner = _mount_child(headless_runner, popover)
            popover.open = True
            runner.pump_frame()
            ctx = runner.pump_frame()

            theme = theme_manager.current_theme
            paths = [call for call in ctx.calls if call["method"] == "draw_path"]
            assert paths, "Popover 气泡应绘制轮廓路径"
            assert paths[-1]["border"] is None, "浮层不再用 1px 描边表达层级"
            assert paths[-1]["fill"] == theme.bg_elevated

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Popover 气泡应绘制次级软阴影"
            assert layers[0]["fill"].r == theme.shadow_secondary_color.r
            assert layers[0]["radius"] > theme.border_radius_lg

    def test_popover_title_weight_is_600(self, headless_runner):
        with _restore_theme():
            popover = Popover(title="标题字重", content="内容", child=Button(text="触发"))
            _win, runner = _mount_child(headless_runner, popover)
            popover.open = True
            ctx = runner.pump_frame()
            title_calls = [
                call
                for call in ctx.calls
                if call["method"] == "draw_text" and call["text"] == "标题字重"
            ]
            assert title_calls
            assert title_calls[-1]["font"].weight == 600

    def test_popover_paint_bounds_cover_shadow(self, headless_runner):
        with _restore_theme():
            popover = Popover(title="标题", content="内容", child=Button(text="触发"))
            _win, runner = _mount_child(headless_runner, popover)
            popover.open = True
            runner.pump_frame()
            bubble = popover._overlay
            assert bubble is not None
            sx, sy, sw, sh = shadow_group_bounds(bubble.width, bubble.height)
            left, top, width, height = bubble.paint_bounds()
            assert left <= sx + 1e-6
            assert top <= sy + 1e-6
            assert left + width >= sx + sw - 1e-6
            assert top + height >= sy + sh - 1e-6

    def test_popconfirm_bubble_has_shadow_and_no_border(self, headless_runner):
        with _restore_theme():
            popconfirm = Popconfirm(title="确认删除？", child=Button(text="删除"))
            _win, runner = _mount_child(headless_runner, popconfirm)
            popconfirm.open = True
            runner.pump_frame()
            ctx = runner.pump_frame()

            theme = theme_manager.current_theme
            paths = [
                call
                for call in ctx.calls
                if call["method"] == "draw_path" and call["fill"] == theme.bg_elevated
            ]
            assert paths, "Popconfirm 气泡应绘制轮廓路径"
            assert paths[-1]["border"] is None
            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Popconfirm 气泡应绘制次级软阴影"

    def test_tooltip_bubble_has_shadow(self, headless_runner):
        with _restore_theme():
            tooltip = Tooltip(title="提示文字", child=Button(text="悬停"))
            _win, runner = _mount_child(headless_runner, tooltip)
            tooltip.show()
            runner.pump_frame()
            ctx = runner.pump_frame()

            paths = [call for call in ctx.calls if call["method"] == "draw_path"]
            assert paths and paths[-1]["border"] is None
            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Tooltip 气泡应绘制次级软阴影"


# ==================== Menu 弹层 / Dropdown / Cascader ====================


class TestMenuPanelShadow:
    def _open_menu(self, headless_runner):
        menu = Menu(
            items=[MenuItem(key="products", label="产品", children=[MenuItem(key="c0", label="子项0")])],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="menu-shadow", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        return win, runner, menu

    def test_panel_uses_shadow_instead_of_border(self, headless_runner):
        with _restore_theme():
            _win, runner, menu = self._open_menu(headless_runner)
            panel = menu._overlay.root_panel
            ctx = runner.pump_frame()
            theme = theme_manager.current_theme

            surfaces = _surface_rects(ctx.calls, theme, panel.width, panel.height)
            assert surfaces, "菜单弹层应以 bg_elevated 绘制"
            assert surfaces[0]["border"] is None
            assert surfaces[0]["border_width"] == 0
            assert surfaces[0]["radius"] == theme.border_radius_lg

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "菜单弹层应绘制次级软阴影"
            assert layers[0]["radius"] > theme.border_radius_lg

            sx, sy, sw, sh = shadow_group_bounds(panel.width, panel.height)
            left, top, width, height = panel.paint_bounds()
            assert left <= sx + 1e-6
            assert top <= sy + 1e-6
            assert left + width >= sx + sw - 1e-6
            assert top + height >= sy + sh - 1e-6

    def test_active_item_weight_stays_normal(self, headless_runner):
        with _restore_theme():
            _win, runner, menu = self._open_menu(headless_runner)
            menu.selected_keys = ["c0"]
            ctx = runner.pump_frame()
            active_calls = [
                call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "子项0"
            ]
            assert active_calls
            # antd Menu 选中项只改颜色（itemSelectedColor），不改字重
            assert active_calls[-1]["font"].weight == 400


class TestDropdownShadow:
    def test_panel_uses_shadow_instead_of_border(self, headless_runner):
        with _restore_theme():
            dropdown = Dropdown(
                child=Button(text="操作"),
                menu=[MenuItem("edit", "编辑"), MenuItem("delete", "删除")],
            )
            _win, runner = _mount_child(headless_runner, dropdown)
            dropdown._request_open(True)
            runner.pump_frame()
            ctx = runner.pump_frame()
            theme = theme_manager.current_theme
            panel = dropdown._panel
            assert panel is not None

            assert panel._tokens()["panel_border_radius"] == theme.border_radius_lg
            surfaces = _surface_rects(ctx.calls, theme, panel.width, panel.height)
            assert surfaces
            assert surfaces[0]["radius"] == theme.border_radius_lg
            assert surfaces[0]["border"] is None

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Dropdown 弹层应绘制次级软阴影"

            sx, sy, sw, sh = shadow_group_bounds(panel.width, panel.height)
            left, top, width, height = panel.paint_bounds()
            assert left <= sx + 1e-6
            assert top <= sy + 1e-6
            assert left + width >= sx + sw - 1e-6
            assert top + height >= sy + sh - 1e-6

    def test_surface_follows_theme_switch(self, headless_runner):
        with _restore_theme():
            dropdown = Dropdown(child=Button(text="操作"), menu=[MenuItem("a", "A")])
            _win, runner = _mount_child(headless_runner, dropdown)
            dropdown._request_open(True)
            runner.pump_frame()

            theme = _use_theme("_p1a_dropdown_radius", border_radius=14)
            runner.pump_frame()
            panel = dropdown._panel
            assert panel is not None
            assert panel._tokens()["panel_border_radius"] == theme.border_radius_lg == 16
            ctx = runner.pump_frame()
            surfaces = _surface_rects(ctx.calls, theme, panel.width, panel.height)
            assert surfaces and surfaces[0]["radius"] == 16
            assert surfaces[0]["border"] is None


class TestCascaderPanelShadow:
    def test_panel_uses_shadow_instead_of_border(self, headless_runner):
        with _restore_theme():
            cascader = Cascader(
                options=[{"value": "zj", "label": "浙江", "children": [{"value": "hz", "label": "杭州"}]}]
            )
            _win, runner = _mount_child(headless_runner, cascader)
            cascader._request_open(True)
            runner.pump_frame()
            ctx = runner.pump_frame()
            theme = theme_manager.current_theme
            panel = cascader._panel
            assert panel is not None

            surfaces = _surface_rects(ctx.calls, theme, panel.width, panel.height)
            assert surfaces, "Cascader 面板应以 bg_elevated 绘制"
            assert surfaces[0]["radius"] == theme.border_radius_lg
            assert surfaces[0]["border"] is None

            layers = _shadow_rects(ctx.calls, "secondary")
            assert len(layers) >= _LAYERS, "Cascader 面板应绘制次级软阴影"

            sx, sy, sw, sh = shadow_group_bounds(panel.width, panel.height)
            left, top, width, height = panel.paint_bounds()
            assert left <= sx + 1e-6
            assert top <= sy + 1e-6
            assert left + width >= sx + sw - 1e-6
            assert top + height >= sy + sh - 1e-6


# ==================== 字重收口（内联 Menu） ====================


class TestMenuInlineWeight:
    def _render_active(self, headless_runner, mode):
        menu = Menu(
            items=[MenuItem(key="a", label="A项"), MenuItem(key="b", label="B项")],
            mode=mode,
            selected_keys=["a"],
        )
        win = Window(title="menu-weight", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return runner.pump_frame()

    def test_horizontal_active_weight_stays_normal(self, headless_runner):
        with _restore_theme():
            ctx = self._render_active(headless_runner, MenuMode.HORIZONTAL)
            calls = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "A项"]
            assert calls and calls[-1]["font"].weight == 400

    def test_inline_active_weight_stays_normal(self, headless_runner):
        with _restore_theme():
            ctx = self._render_active(headless_runner, MenuMode.INLINE)
            calls = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "A项"]
            assert calls and calls[-1]["font"].weight == 400
