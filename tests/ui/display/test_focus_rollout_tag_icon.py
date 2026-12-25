"""Tag / Icon 焦点环 + 键盘 + 命中外扩回归（P1-A 逐组件接入）。

覆盖审计 F-DA-09（可交互组件无焦点/键盘）、F-DA-12（Tag 关闭件命中 10 < 24）、
F-DA-07/08（Icon ``_pressed`` 死状态 / disabled 未拦截）在展示小件上的接入：

- Tag：closable / checkable 才注册 FocusManager；聚焦绘制统一焦点环（外侧 2px
  描边，``FOCUS_RING_ALPHA``），未聚焦零绘制；Enter / Space 关闭或切换选中（复用
  ``on_close`` / ``on_change``）；关闭件视觉 10×10，命中外扩到 ≥24（视觉 / 布局不变）；
  disabled 不响应。
- Icon：只有 clickable 图标注册 / 可聚焦；Enter / Space 与点击等价；命中矩形外扩到
  ≥24（视觉 16 / 布局不变）；hover / 按下切换 primary / primary_hover 颜色；
  disabled 不记录悬停态、不响应点击与键盘。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import CheckableTag, Icon, Tag, Window
from lyncui.ui._focus_ring import FOCUS_RING_SPREAD
from lyncui.ui._hit_area import HIT_MIN_SIZE
from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect

_KEY_CODES = {"enter": 13, "space": 32}

_SVG_TRIANGLE = '<svg viewBox="0 0 24 24"><path d="M12 2L2 22h20L12 2z"/></svg>'


# ==================== 公共辅助 ====================


def _mount(headless_runner, child, width=240, height=120):
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window


def _press(runner, key_name: str) -> None:
    runner.dispatch_key(EventType.KEY_DOWN, _KEY_CODES[key_name])


def _ring_calls(ctx):
    """本次绘制中的统一焦点环（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


def _close_point(tag):
    cx, cy, cw, ch = tag._close_rect
    return int(cx + cw / 2), int(cy + ch / 2)


# ==================== Tag：焦点 / 键盘 ====================


class TestTagFocus:
    def test_tag_registers_focus_only_when_interactive(self, headless_runner):
        closable = Tag(text="可关闭", closable=True)
        window = Window(title="T", width=240, height=120, child=closable)
        runner = headless_runner(window)
        runner.pump_frame()
        assert closable in window.focus_manager._focusable_components
        runner.teardown()
        assert closable not in window.focus_manager._focusable_components

        checkable = CheckableTag(text="可选")
        window = Window(title="T", width=240, height=120, child=checkable)
        runner = headless_runner(window)
        runner.pump_frame()
        assert checkable in window.focus_manager._focusable_components
        runner.teardown()

        plain = Tag(text="展示")
        window = Window(title="T", width=240, height=120, child=plain)
        runner = headless_runner(window)
        runner.pump_frame()
        assert plain not in window.focus_manager._focusable_components

    def test_tag_focus_ring_only_when_focused(self, headless_runner):
        tag = Tag(text="可关闭", closable=True)
        runner, window = _mount(headless_runner, tag)

        # paint_bounds 为焦点环外扩（视觉外扩不扩大命中）
        x, y, w, h = tag.paint_bounds()
        assert (x, y) == (-FOCUS_RING_SPREAD, -FOCUS_RING_SPREAD)
        assert (w, h) == (tag.width + FOCUS_RING_SPREAD * 2, tag.height + FOCUS_RING_SPREAD * 2)

        ctx = runner.pump_frame()
        assert _ring_calls(ctx) == []

        window.focus_manager.request_focus(tag)
        ctx = runner.pump_frame()
        rings = _ring_calls(ctx)
        assert len(rings) == 1
        bounds = ring_visual_rect(rings[0])
        assert bounds.x == -FOCUS_RING_SPREAD
        assert bounds.y == -FOCUS_RING_SPREAD

    def test_runtime_interactivity_toggle_syncs_focus_registration(self, headless_runner):
        tag = Tag(text="标签")
        runner, window = _mount(headless_runner, tag)
        assert tag not in window.focus_manager._focusable_components

        tag.closable = True
        assert tag in window.focus_manager._focusable_components
        tag.closable = False
        assert tag not in window.focus_manager._focusable_components

        tag.checkable = True
        assert tag in window.focus_manager._focusable_components
        tag.checkable = False
        assert tag not in window.focus_manager._focusable_components

    def test_disabled_tag_cannot_focus_or_activate(self, headless_runner):
        calls = []
        tag = Tag(text="可关闭", closable=True, disabled=True, on_close=lambda e: calls.append(e))
        runner, window = _mount(headless_runner, tag)

        window.focus_manager.request_focus(tag)
        assert window.focus_manager.get_focused() is None
        _press(runner, "enter")
        _press(runner, "space")
        close_x, close_y = _close_point(tag)
        runner.click(close_x, close_y)

        assert calls == []
        ctx = runner.pump_frame()
        assert _ring_calls(ctx) == []


class TestTagKeyboard:
    @pytest.mark.parametrize("key_name", ["enter", "space"])
    def test_keyboard_close_triggers_on_close_once(self, headless_runner, key_name):
        calls = []
        tag = Tag(text="可关闭", closable=True, on_close=lambda e: calls.append(e))
        runner, window = _mount(headless_runner, tag)
        window.focus_manager.request_focus(tag)

        _press(runner, key_name)

        assert len(calls) == 1
        # 键盘激活把原生 Event 交给 on_close（与鼠标点击同一回调语义）
        assert calls[0].type == EventType.KEY_DOWN

    def test_checkable_tag_keyboard_toggles_and_calls_on_change(self, headless_runner):
        changes = []
        tag = Tag(text="可选", checkable=True, on_change=changes.append)
        runner, window = _mount(headless_runner, tag)
        window.focus_manager.request_focus(tag)

        _press(runner, "space")
        assert tag.checked is True
        _press(runner, "enter")
        assert tag.checked is False
        assert changes == [True, False]


class TestTagCloseHitArea:
    def test_close_hover_and_pressed_feedback(self, headless_runner):
        tag = Tag(text="可关闭", closable=True)
        runner, _window = _mount(headless_runner, tag)

        close_x, close_y = _close_point(tag)
        runner.move_mouse(close_x, close_y)
        assert tag._close_hovered is True

        runner.dispatch_mouse(EventType.MOUSE_DOWN, close_x, close_y)
        assert tag._close_pressed is True

    def test_close_visual_10_hit_expanded_to_24(self, headless_runner):
        calls = []
        tag = Tag(text="可关闭", closable=True, on_close=lambda e: calls.append(e))
        _runner, _window = _mount(headless_runner, tag)

        cx, cy, cw, ch = tag._close_rect
        hx, hy, hw, hh = tag._close_hit_rect()
        # 视觉不变（10×10），命中以中心外扩到 ≥24×24
        assert (cw, ch) == (tag.effective_close_size, tag.effective_close_size)
        assert hw >= HIT_MIN_SIZE and hh >= HIT_MIN_SIZE
        assert hx == pytest.approx(cx - (hw - cw) / 2)
        assert hy == pytest.approx(cy - (hh - ch) / 2)
        # 布局矩形未被外扩命中挤压
        assert tag.width == pytest.approx(tag.get_preferred_size()[0])

    def test_click_outside_close_visual_but_inside_hit_area_closes(self, headless_runner):
        calls = []
        tag = Tag(text="可关闭", closable=True, on_close=lambda e: calls.append(e))
        runner, _window = _mount(headless_runner, tag)

        cx, cy, _cw, ch = tag._close_rect
        # 视觉左缘外 4px（2–6px 区间）仍在 ≥24 命中区内
        runner.click(int(cx) - 4, int(cy + ch // 2))
        assert len(calls) == 1

    def test_click_far_outside_close_area_does_not_close(self, headless_runner):
        calls = []
        tag = Tag(text="可关闭", closable=True, on_close=lambda e: calls.append(e))
        runner, _window = _mount(headless_runner, tag)

        cy = int(tag.height // 2)
        runner.click(0, cy)
        assert calls == []


class TestTagCloseClick:
    def test_click_on_close_visual_triggers_on_close_once(self, headless_runner):
        calls = []
        tag = Tag(text="可关闭", closable=True, on_close=lambda e: calls.append(e))
        runner, _window = _mount(headless_runner, tag)

        close_x, close_y = _close_point(tag)
        runner.click(close_x, close_y)
        assert len(calls) == 1


# ==================== Icon：焦点 / 键盘 / 命中 / 交互色 ====================


class TestIconFocus:
    def test_clickable_icon_registers_focus_plain_icon_does_not(self, headless_runner):
        icon = Icon(text="X", size=16, on_click=lambda e: None)
        window = Window(title="T", width=240, height=120, child=icon)
        runner = headless_runner(window)
        runner.pump_frame()
        assert icon in window.focus_manager._focusable_components
        runner.teardown()
        assert icon not in window.focus_manager._focusable_components

        plain = Icon(text="X", size=16)
        window = Window(title="T", width=240, height=120, child=plain)
        runner = headless_runner(window)
        runner.pump_frame()
        assert plain not in window.focus_manager._focusable_components

    def test_icon_focus_ring_only_when_focused(self, headless_runner):
        icon = Icon(text="X", size=16, on_click=lambda e: None)
        runner, window = _mount(headless_runner, icon)

        # paint_bounds 为焦点环外扩（视觉外扩不扩大命中）
        x, y, w, h = icon.paint_bounds()
        assert (x, y) == (-FOCUS_RING_SPREAD, -FOCUS_RING_SPREAD)
        assert (w, h) == (icon.width + FOCUS_RING_SPREAD * 2, icon.height + FOCUS_RING_SPREAD * 2)

        ctx = runner.pump_frame()
        assert _ring_calls(ctx) == []

        window.focus_manager.request_focus(icon)
        ctx = runner.pump_frame()
        rings = _ring_calls(ctx)
        assert len(rings) == 1
        assert ring_visual_rect(rings[0]).x == -FOCUS_RING_SPREAD

    def test_icon_keyboard_enter_space_dispatch_click(self, headless_runner):
        clicks = []
        icon = Icon(text="X", size=16, on_click=lambda e: clicks.append(e))
        runner, window = _mount(headless_runner, icon)
        window.focus_manager.request_focus(icon)

        _press(runner, "enter")
        _press(runner, "space")

        assert len(clicks) == 2
        assert clicks[0].type == EventType.MOUSE_CLICK

    def test_disabled_icon_ignores_hover_click_and_keyboard(self, headless_runner):
        clicks = []
        icon = Icon(text="X", size=16, on_click=lambda e: clicks.append(e), disabled=True)
        runner, window = _mount(headless_runner, icon)

        window.focus_manager.request_focus(icon)
        assert window.focus_manager.get_focused() is None
        runner.move_mouse(8, 8)
        assert icon._hovered is False
        # disabled：不显示手型光标
        assert runner.headless_window.cursor == CursorType.ARROW
        _press(runner, "enter")
        runner.click(8, 8)
        assert clicks == []


class TestIconHitArea:
    def test_visual_16_hit_expanded_to_24_without_layout_change(self, headless_runner):
        icon = Icon(text="X", size=16, on_click=lambda e: None)
        _runner, _window = _mount(headless_runner, icon)

        assert (icon.width, icon.height) == (16, 16)
        hx, hy, hw, hh = icon._expanded_hit_rect()
        assert (hw, hh) == (HIT_MIN_SIZE, HIT_MIN_SIZE)
        # 命中区以视觉矩形为中心
        assert hx == -(HIT_MIN_SIZE - icon.width) / 2
        assert hy == -(HIT_MIN_SIZE - icon.height) / 2
        # 视觉外、命中区内 → 命中；命中区外 → 不命中
        assert icon.find_component_at(16, 8) is icon
        assert icon.find_component_at(21, 8) is None

    def test_click_outside_visual_but_inside_hit_area_triggers_click(self, headless_runner):
        clicks = []
        icon = Icon(text="X", size=16, on_click=lambda e: clicks.append(e))
        runner, _window = _mount(headless_runner, icon)

        runner.click(16, 8)

        assert len(clicks) == 1
        assert (icon.width, icon.height) == (16, 16)


class TestIconInteractionColor:
    def test_hover_and_pressed_colors(self, headless_runner):
        icon = Icon(text="X", size=16, on_click=lambda e: None)
        runner, _window = _mount(headless_runner, icon)
        theme = theme_manager.current_theme

        ctx = runner.pump_frame()
        assert [c["color"] for c in ctx.calls if c["method"] == "draw_text"] == [theme.text]

        runner.move_mouse(8, 8)
        # 可点击且启用：手型光标 + hover 色
        assert runner.headless_window.cursor == CursorType.HAND
        ctx = runner.pump_frame()
        assert theme.primary in [c["color"] for c in ctx.calls if c["method"] == "draw_text"]

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 8, 8)
        ctx = runner.pump_frame()
        assert theme.primary_hover in [c["color"] for c in ctx.calls if c["method"] == "draw_text"]

    def test_explicit_color_is_not_overridden_by_hover(self, headless_runner):
        from lyncui.core import Color

        custom = Color.from_hex("#123456")
        icon = Icon(text="X", size=16, color=custom, on_click=lambda e: None)
        runner, _window = _mount(headless_runner, icon)

        runner.move_mouse(8, 8)
        ctx = runner.pump_frame()
        assert [c["color"] for c in ctx.calls if c["method"] == "draw_text"] == [custom]

    def test_svg_icon_hover_syncs_primary_to_svg_child(self, headless_runner):
        icon = Icon(svg=_SVG_TRIANGLE, size=16, on_click=lambda e: None)
        runner, _window = _mount(headless_runner, icon)
        theme = theme_manager.current_theme
        svg_widget = icon._get_svg_widget()
        assert svg_widget is not None

        runner.move_mouse(8, 8)
        runner.pump_frame()
        assert svg_widget.color == theme.primary
