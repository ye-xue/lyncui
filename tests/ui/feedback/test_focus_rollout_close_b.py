"""P1-A 反馈关闭件 B（Modal / Drawer / PerformanceOverlay）焦点 + 命中 + 键盘回归。

覆盖审计 F-FB-05（Modal/Drawer 关闭件视觉 14–20 且不可聚焦）与 F-PERF-01
（PerformanceOverlay 关闭件命中 20、无 hover）：

- 关闭件注册 FocusManager（挂载注册 / 卸载注销），聚焦绘制统一焦点环
  （外侧 2px 描边，alpha == ``FOCUS_RING_ALPHA``），失焦零绘制；
- 视觉矩形外 2–6px 点击仍命中关闭并触发既有 close 语义，远端不命中；
  焦点 / 命中改动不影响布局尺寸（视觉 / 命中分离，AGENTS §18）；
- Enter / Space 关闭；禁用（disabled）不响应。
"""

import pytest

from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect
from tiny_gui.core.events import EventType
from tiny_gui.ui import Drawer, Modal, PerformanceOverlay, Window
from tiny_gui.ui._focus_ring import FOCUS_RING_SPREAD

_ENTER = 13
_SPACE = 32


def _press(runner, key_code: int) -> None:
    """派发一次 KEY_DOWN（焦点组件优先接收）。"""
    runner.dispatch_key(EventType.KEY_DOWN, key_code)


def _ring_rects(ctx):
    """焦点环外层扩散环的外边界（统一 helper）。"""
    return [ring_visual_rect(call) for call in ring_calls(ctx.calls)]


# ==================== Modal ====================


def _mount_modal(headless_runner, **modal_kwargs):
    window = Window(title="modal", width=420, height=320)
    modal = Modal(title="提示", content="内容", **modal_kwargs)
    window.add_child(modal)
    runner = headless_runner(window)
    runner.pump_frame()
    modal.show()
    runner.pump_frame()
    # 入场动画固定在完成态（progress=1 / zoom=1）：只验证稳定态视觉与命中
    modal._anim_ctrl.stop()
    modal._jump_anim(forward=True)
    modal.request_repaint()
    runner.pump_frame()
    return runner, window, modal


def _modal_close_point(modal):
    """关闭件图标视觉左缘外 3px（32×32 盒内居中 16 图标，盒命中 32）。"""
    close_button = modal._close_button
    assert close_button is not None
    abs_x, abs_y = close_button.get_absolute_position()
    icon_x = abs_x + (close_button.width - close_button.size) / 2
    return (
        int(icon_x - 3),
        int(abs_y + close_button.height / 2),
    )


def test_modal_close_registers_and_unregisters_focus(headless_runner):
    runner, window, modal = _mount_modal(headless_runner)
    close_button = modal._close_button
    assert close_button is not None

    assert close_button in window.focus_manager._focusable_components

    runner.teardown()
    assert close_button not in window.focus_manager._focusable_components


def test_modal_tab_reaches_close_focus(headless_runner):
    """Tab 键盘可达：焦点顺序先到关闭件（modal 内首个可聚焦件）。"""
    _runner, window, modal = _mount_modal(headless_runner)

    # P1-B：打开后焦点已自动进入 modal（F-FB-07），遍历前显式清空以验证
    # 「从无焦点开始 Tab 先到关闭件」的原有契约
    window.focus_manager.clear_focus()
    assert window.focus_manager.focus_next() is modal._close_button


def test_modal_without_close_button_has_no_focus_stop(headless_runner):
    _runner, window, modal = _mount_modal(headless_runner, closable=False)

    assert modal._close_button is None

    modal.closable = True
    close_button = modal._close_button
    assert close_button is not None
    assert close_button in window.focus_manager._focusable_components

    modal.closable = False
    assert modal._close_button is None
    assert close_button not in window.focus_manager._focusable_components


def test_modal_close_focus_ring_only_when_focused(headless_runner):
    runner, window, modal = _mount_modal(headless_runner)
    close_button = modal._close_button
    assert close_button is not None

    # P1-B：打开即把焦点移入 modal，关闭件（首个可聚焦件）已聚焦并绘制环
    assert window.focus_manager.get_focused() is close_button
    ctx = runner.pump_frame()
    assert len(_ring_rects(ctx)) == 1

    # 失焦后不再绘制焦点环（环只在聚焦时出现）
    window.focus_manager.clear_focus()
    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []

    window.focus_manager.request_focus(close_button)
    ctx = runner.pump_frame()
    rings = _ring_rects(ctx)
    assert len(rings) == 1
    # Icon 在自身局部坐标绘制统一焦点环（2px 外扩）
    assert rings[0].x == pytest.approx(-FOCUS_RING_SPREAD)
    assert rings[0].width == pytest.approx(close_button.width + FOCUS_RING_SPREAD * 2)

    window.focus_manager.clear_focus()
    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []


def test_modal_expanded_close_hit_closes(headless_runner):
    runner, window, modal = _mount_modal(headless_runner)
    x, y = _modal_close_point(modal)

    # 视觉外 3px 仍解析到关闭件命中（命中区外扩而非视觉/布局变化）
    assert window.find_component_at(x, y) is modal._close_button

    runner.click(x, y)

    assert modal._visible is False


def test_modal_close_hit_does_not_change_layout(headless_runner):
    runner, window, modal = _mount_modal(headless_runner)
    container = modal._modal_container
    before = (modal.width, modal.height, container.width, container.height)

    window.focus_manager.request_focus(modal._close_button)
    runner.pump_frame()

    after = (modal.width, modal.height, container.width, container.height)
    assert after == before


def test_modal_click_far_from_close_keeps_open(headless_runner):
    runner, _window, modal = _mount_modal(headless_runner)
    panel_x, panel_y, panel_w, panel_h = (
        modal._modal_container.offset_x,
        modal._modal_container.offset_y,
        modal._modal_container.width,
        modal._modal_container.height,
    )
    abs_x, abs_y = modal.get_absolute_position()
    runner.click(int(abs_x + panel_x + panel_w / 2), int(abs_y + panel_y + panel_h / 2))

    assert modal._visible is True


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_modal_keyboard_closes_when_close_focused(headless_runner, key_code):
    runner, window, modal = _mount_modal(headless_runner)
    window.focus_manager.request_focus(modal._close_button)

    _press(runner, key_code)

    assert modal._visible is False


def test_modal_keyboard_disabled_does_not_close(headless_runner):
    runner, window, modal = _mount_modal(headless_runner)
    close_button = modal._close_button
    assert close_button is not None
    window.focus_manager.request_focus(close_button)
    close_button.disabled = True

    _press(runner, _ENTER)

    assert modal._visible is True


def test_modal_disabled_blocks_close_click(headless_runner):
    runner, _window, modal = _mount_modal(headless_runner)
    modal.disabled = True
    x, y = _modal_close_point(modal)

    runner.click(x, y)

    assert modal._visible is True


# ==================== Drawer ====================


def _mount_drawer(headless_runner, **kwargs):
    window = Window(title="drawer", width=600, height=400)
    drawer = Drawer(title="设置", open=True, **kwargs)
    window.add_child(drawer)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window, drawer


def _drawer_close_point(drawer):
    """关闭件视觉左缘外 3px（视觉 16，外扩命中 24 → slack 4）。"""
    visual_x, visual_y, visual_size = drawer._close_button_rect()
    abs_x, abs_y = drawer.get_absolute_position()
    return (
        int(abs_x + visual_x + visual_size / 2),
        int(abs_y + visual_y + visual_size / 2),
    )


def test_drawer_close_registers_and_unregisters_focus(headless_runner):
    runner, window, drawer = _mount_drawer(headless_runner)
    button = drawer._close_button
    assert button is not None

    assert button in window.focus_manager._focusable_components
    assert drawer not in window.focus_manager._focusable_components

    runner.teardown()
    assert button not in window.focus_manager._focusable_components


def test_drawer_tab_reaches_close_focus(headless_runner):
    """Tab 键盘可达：Drawer 关闭件是内容树里的首个焦点停靠点。"""
    _runner, window, drawer = _mount_drawer(headless_runner)

    assert window.focus_manager.focus_next() is drawer._close_button


def test_drawer_closable_toggle_syncs_focus_registration(headless_runner):
    _runner, window, drawer = _mount_drawer(headless_runner, closable=False)

    assert drawer not in window.focus_manager._focusable_components
    assert drawer._close_button is None

    drawer.closable = True
    button = drawer._close_button
    assert button is not None
    assert button in window.focus_manager._focusable_components
    assert drawer not in window.focus_manager._focusable_components

    drawer.closable = False
    assert drawer._close_button is None
    assert button not in window.focus_manager._focusable_components


def test_drawer_close_focus_ring_only_when_focused(headless_runner):
    runner, window, drawer = _mount_drawer(headless_runner)
    button = drawer._close_button
    assert button is not None

    # P1-B：打开即把焦点移入抽屉关闭件（CloseButton），绘制焦点环
    assert window.focus_manager.get_focused() is button
    ctx = runner.pump_frame()
    assert len(_ring_rects(ctx)) == 1

    # 失焦后不再绘制焦点环
    window.focus_manager.clear_focus()
    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []

    window.focus_manager.request_focus(button)
    ctx = runner.pump_frame()
    rings = _ring_rects(ctx)
    assert len(rings) == 1
    assert rings[0].x == pytest.approx(-FOCUS_RING_SPREAD)
    assert rings[0].width == pytest.approx(button.width + FOCUS_RING_SPREAD * 2)

    window.focus_manager.clear_focus()
    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []


def test_drawer_expanded_close_hit_closes(headless_runner):
    runner, _window, drawer = _mount_drawer(headless_runner)
    x, y = _drawer_close_point(drawer)

    runner.click(x, y)

    assert drawer._visible is False


def test_drawer_close_hit_does_not_change_layout(headless_runner):
    runner, window, drawer = _mount_drawer(headless_runner)
    before = (drawer.width, drawer.height, drawer._panel_width)

    window.focus_manager.request_focus(drawer)
    runner.pump_frame()

    assert (drawer.width, drawer.height, drawer._panel_width) == before


def test_drawer_click_far_from_close_keeps_open(headless_runner):
    runner, _window, drawer = _mount_drawer(headless_runner)
    abs_x, abs_y = drawer.get_absolute_position()
    runner.click(int(abs_x + drawer.width - 80), int(abs_y + 200))

    assert drawer._visible is True


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_drawer_keyboard_closes_when_close_focused(headless_runner, key_code):
    runner, window, drawer = _mount_drawer(headless_runner, on_close=lambda e: None)
    window.focus_manager.request_focus(drawer._close_button)

    _press(runner, key_code)

    assert drawer._visible is False


def test_drawer_keyboard_disabled_does_not_close(headless_runner):
    runner, window, drawer = _mount_drawer(headless_runner)
    window.focus_manager.request_focus(drawer._close_button)
    drawer.disabled = True

    _press(runner, _ENTER)

    assert drawer._visible is True


def test_drawer_disabled_blocks_close_click(headless_runner):
    runner, _window, drawer = _mount_drawer(headless_runner)
    drawer.disabled = True
    x, y = _drawer_close_point(drawer)

    runner.click(x, y)

    assert drawer._visible is True


# ==================== PerformanceOverlay ====================


def _mount_perf_overlay(headless_runner):
    window = Window(title="perf", width=400, height=300)
    runner = headless_runner(window)
    runner.pump_frame()
    overlay = window.perf_overlay.show()
    runner.pump_frame()
    return runner, window, overlay


def _overlay_close_point(overlay, *, offset: float = 3.0):
    """关闭件视觉左缘外 ``offset`` px（视觉 12，外扩命中 24 → slack 6）。"""
    visual = overlay._close_visual_rect()
    return (
        int(overlay.offset_x + visual.x - offset),
        int(overlay.offset_y + visual.y + visual.height / 2),
    )


def test_perf_overlay_close_registers_and_unregisters_focus(headless_runner):
    runner, window, overlay = _mount_perf_overlay(headless_runner)
    button = overlay._close_button
    assert button is not None

    assert button in window.focus_manager._focusable_components

    runner.teardown()
    assert button not in window.focus_manager._focusable_components


def test_perf_overlay_close_focus_ring_only_when_focused(headless_runner):
    runner, window, overlay = _mount_perf_overlay(headless_runner)
    button = overlay._close_button
    assert button is not None

    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []

    window.focus_manager.request_focus(button)
    ctx = runner.pump_frame()
    rings = _ring_rects(ctx)
    assert len(rings) == 1
    assert rings[0].x == pytest.approx(-FOCUS_RING_SPREAD)

    window.focus_manager.clear_focus()
    ctx = runner.pump_frame()
    assert _ring_rects(ctx) == []


def test_perf_overlay_expanded_close_hit_closes(headless_runner):
    runner, _window, overlay = _mount_perf_overlay(headless_runner)
    closed = []
    overlay.on_close = lambda: closed.append(True)
    x, y = _overlay_close_point(overlay)

    runner.click(x, y)

    assert overlay.visible is False
    assert closed == [True]


def test_perf_overlay_tab_reaches_close_focus(headless_runner):
    """Tab 键盘可达：PerformanceOverlay 关闭件是浮层内唯一焦点停靠点。"""
    _runner, window, overlay = _mount_perf_overlay(headless_runner)

    assert window.focus_manager.focus_next() is overlay._close_button


def test_perf_overlay_close_hit_rect_is_at_least_24():
    overlay = PerformanceOverlay()
    overlay.width, overlay.height = 232, 200
    button = overlay._close_button
    assert button is not None
    hx, hy, hw, hh = button._hit_rect()

    assert hw >= 24
    assert hh >= 24
    # 视觉尺寸不变（关闭图标仍为 close_size = 12）
    visual = overlay._close_visual_rect()
    assert (visual.width, visual.height) == (12, 12)


def test_perf_overlay_close_hit_does_not_change_layout(headless_runner):
    runner, window, overlay = _mount_perf_overlay(headless_runner)
    before = (overlay.width, overlay.height)

    window.focus_manager.request_focus(overlay._close_button)
    runner.pump_frame()

    assert (overlay.width, overlay.height) == before


def test_perf_overlay_click_far_from_close_keeps_visible(headless_runner):
    runner, _window, overlay = _mount_perf_overlay(headless_runner)
    runner.click(int(overlay.offset_x + 10), int(overlay.offset_y + 120))

    assert overlay.visible is True


def test_perf_overlay_close_hover_feedback(headless_runner):
    """hover 反馈补齐（审计 F-PERF-01：关闭件此前只有按下态）。"""
    runner, _window, overlay = _mount_perf_overlay(headless_runner)
    button = overlay._close_button
    assert button is not None
    x, y = _overlay_close_point(overlay, offset=0)

    runner.move_mouse(x, y)
    assert button._hovered is True

    runner.move_mouse(int(overlay.offset_x + 10), int(overlay.offset_y + 120))
    assert button._hovered is False


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_perf_overlay_keyboard_closes_when_close_focused(headless_runner, key_code):
    runner, window, overlay = _mount_perf_overlay(headless_runner)
    closed = []
    overlay.on_close = lambda: closed.append(True)
    window.focus_manager.request_focus(overlay._close_button)

    _press(runner, key_code)

    assert overlay.visible is False
    assert closed == [True]


def test_perf_overlay_keyboard_disabled_does_not_close(headless_runner):
    runner, window, overlay = _mount_perf_overlay(headless_runner)
    window.focus_manager.request_focus(overlay._close_button)
    overlay.disabled = True

    _press(runner, _ENTER)

    assert overlay.visible is True


def test_perf_overlay_disabled_blocks_close_click(headless_runner):
    runner, _window, overlay = _mount_perf_overlay(headless_runner)
    overlay.disabled = True
    x, y = _overlay_close_point(overlay, offset=0)

    runner.click(x, y)

    assert overlay.visible is True
