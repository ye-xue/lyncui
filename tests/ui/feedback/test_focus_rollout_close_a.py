"""P1-A 反馈关闭件（Alert / Message / Notification）焦点 + 命中 + 键盘回归。

对应审计 F-FB-05：关闭件视觉 14–16 保持不变，命中经 ``expand_hit_rect``
外扩到 ≥24×24；关闭件注册 FocusManager、聚焦绘制统一焦点环；Enter / Space
与鼠标点击等价（复用既有 close / on_close 回调链）；disabled 不响应。

每个组件覆盖：注册 / 注销、焦点环出现 / 消失、视觉外 2–3px 命中且布局尺寸
不变、远端不命中、Enter / Space 关闭、禁用不触发。
"""

import pytest

from lyncui.ui import Alert, BoxConstraints, Notification, NotificationItem, Window
from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect

_ENTER = 13
_SPACE = 32


# ==================== 通用辅助 ====================


def _ring_rectangles(ctx):
    """本帧中统一焦点环的外环绘制（2px / 10% primary，alpha==FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


def _advance(window, runner, frames: int = 30):
    """推进动作帧让条目入场 / 高度过渡落位（每帧 1/60s）。"""
    for _ in range(frames):
        window.animation_manager._process_frame(1 / 60)
        runner.pump_frame()


# ==================== Alert ====================


def _mount_alert(headless_runner, **kwargs):
    closed = []
    alert = Alert(title="提示信息", closable=True, on_close=lambda event: closed.append(event), **kwargs)
    window = Window(title="T", width=320, height=140, child=alert)
    runner = headless_runner(window)
    runner.pump_frame()
    close = alert._close_button
    assert close is not None
    return window, runner, alert, close, closed


def test_alert_close_registers_and_unregisters_focus(headless_runner):
    window, runner, _alert, close, _closed = _mount_alert(headless_runner)

    assert close in window.focus_manager._focusable_components

    runner.teardown()
    assert close not in window.focus_manager._focusable_components


def test_alert_close_paints_focus_ring_only_when_focused(headless_runner):
    window, runner, _alert, close, _closed = _mount_alert(headless_runner)

    assert _ring_rectangles(runner.pump_frame()) == []

    window.focus_manager.request_focus(close)
    contexts = [runner.pump_frame()]
    rings = _ring_rectangles(contexts[0])
    assert len(rings) == 1
    bounds = ring_visual_rect(rings[0])
    assert bounds.width == close.width + 2 * 2  # 外边界外扩 2px（FOCUS_RING_SPREAD）
    assert bounds.height == close.height + 2 * 2

    window.focus_manager.clear_focus()
    assert _ring_rectangles(runner.pump_frame()) == []


def test_alert_close_hit_rect_is_24():
    # 构造期不经布局：用布局后的尺寸验证命中矩形（视觉 14 → 命中 24）
    alert = Alert(title="提示信息", closable=True)
    alert.layout(BoxConstraints(0, 320, 0, 140))
    close = alert._close_button
    assert close is not None
    x, y, w, h = close._hit_rect()
    assert (w, h) == (24.0, 24.0)
    assert (x, y) == ((close.width - w) / 2, (close.height - h) / 2)


def test_alert_close_hit_expands_without_layout_change(headless_runner):
    _window, runner, alert, close, closed = _mount_alert(headless_runner)
    layout_size = (alert.width, alert.height)
    x, y = close.get_absolute_position()

    # 视觉矩形右侧外 3px：命中区 24×24（视觉 14 → 单侧 slack 5）仍命中
    runner.click(int(x + close.width + 3), int(y + close.height / 2))

    assert len(closed) == 1
    assert (alert.width, alert.height) == layout_size


def test_alert_close_far_point_is_not_hit(headless_runner):
    _window, runner, _alert, close, closed = _mount_alert(headless_runner)
    x, y = close.get_absolute_position()

    runner.click(int(x) - 80, int(y + close.height / 2))

    assert closed == []


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_alert_close_enter_and_space_close(headless_runner, key_code):
    window, runner, _alert, close, closed = _mount_alert(headless_runner)
    window.focus_manager.request_focus(close)

    runner.press_key(key_code)

    assert len(closed) == 1


def test_alert_close_disabled_does_not_trigger(headless_runner):
    closed = []
    alert = Alert(title="提示信息", closable=True, disabled=True, on_close=lambda event: closed.append(event))
    window = Window(title="T", width=320, height=140, child=alert)
    runner = headless_runner(window)
    runner.pump_frame()
    close = alert._close_button
    assert close is not None

    # 禁用组件不可聚焦（FocusManager 拒绝）；直接点击 / 按键同样不得触发
    window.focus_manager.request_focus(close)
    assert window.focus_manager.get_focused_component() is not close
    x, y = close.get_absolute_position()
    runner.click(int(x + close.width + 3), int(y + close.height / 2))
    runner.press_key(_ENTER)

    assert closed == []


# ==================== Message ====================


def _open_message(headless_runner):
    closed = []
    window = Window(title="T", width=800, height=600)
    runner = headless_runner(window)
    window.message.open("提示内容", duration=0, closable=True, on_close=lambda: closed.append(True))
    runner.pump_frame()
    view = window.message.view
    item = view.items[0]
    close = item.parts["close"]
    return window, runner, view, item, close, closed


def test_message_close_registers_and_unregisters_focus(headless_runner):
    window, _runner, view, item, close, _closed = _open_message(headless_runner)

    assert close in window.focus_manager._focusable_components

    view.remove_item(item)
    assert close not in window.focus_manager._focusable_components


def test_message_close_paints_focus_ring_only_when_focused(headless_runner):
    window, runner, _view, _item, close, _closed = _open_message(headless_runner)
    _advance(window, runner)

    assert _ring_rectangles(runner.pump_frame()) == []

    window.focus_manager.request_focus(close)
    rings = _ring_rectangles(runner.pump_frame())
    assert len(rings) == 1

    window.focus_manager.clear_focus()
    assert _ring_rectangles(runner.pump_frame()) == []


def test_message_close_hit_expands_without_layout_change(headless_runner):
    window, runner, view, item, close, _closed = _open_message(headless_runner)
    _advance(window, runner)
    layout_size = (view.width, view.height)
    x, y = close.get_absolute_position()

    # 视觉矩形右侧外 3px（视觉 14 → 命中 24）
    runner.click(int(x + close.width + 3), int(y + close.height / 2))

    assert item.closing is True
    assert (view.width, view.height) == layout_size


def test_message_close_far_point_is_not_hit(headless_runner):
    window, runner, view, item, _close, _closed = _open_message(headless_runner)
    _advance(window, runner)
    abs_x, abs_y = view.get_absolute_position()

    runner.click(int(abs_x + item.msg_offset_x + 10), int(abs_y + item.msg_offset_y + item.msg_height / 2))

    assert item.closing is False


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_message_close_enter_and_space_close(headless_runner, key_code):
    window, runner, _view, item, close, _closed = _open_message(headless_runner)
    _advance(window, runner)
    window.focus_manager.request_focus(close)

    runner.press_key(key_code)

    assert item.closing is True


def test_message_close_disabled_does_not_trigger(headless_runner):
    window, runner, view, item, close, _closed = _open_message(headless_runner)
    _advance(window, runner)
    window.focus_manager.request_focus(close)
    view.disabled = True

    runner.press_key(_ENTER)
    x, y = close.get_absolute_position()
    runner.click(int(x + close.width + 3), int(y + close.height / 2))

    assert item.closing is False


# ==================== Notification ====================


def _mount_notification(headless_runner):
    window = Window(title="T", width=800, height=600)
    runner = headless_runner(window)
    view = Notification(stack=False)
    window.show_overlay(view, layer="notification")
    item = NotificationItem(title="标题", description="内容")
    view.add_item(item)
    _advance(window, runner)
    return window, runner, view, item


def test_notification_close_registers_and_unregisters_focus(headless_runner):
    window, _runner, view, item = _mount_notification(headless_runner)
    handle = view._close_buttons[item]

    assert handle in window.focus_manager._focusable_components

    view.close_item(item)
    assert item.closing is True
    assert handle not in window.focus_manager._focusable_components


def test_notification_close_hit_rect_is_24():
    x, y, w, h = Notification._close_hit_rect(369.0, 18.0, 16.0)
    assert (w, h) == (24.0, 24.0)
    # 关闭件位于卡片右上角：外扩量全部向上，下缘贴合视觉矩形底边（26）
    assert y + h == 18.0 + 16.0 / 2
    assert x <= 369.0 - 16.0 / 2


def test_notification_close_paints_focus_ring_only_when_focused(headless_runner):
    window, runner, view, item = _mount_notification(headless_runner)
    handle = view._close_buttons[item]

    assert _ring_rectangles(runner.pump_frame()) == []

    window.focus_manager.request_focus(handle)
    rings = _ring_rectangles(runner.pump_frame())
    assert len(rings) == 1

    window.focus_manager.clear_focus()
    assert _ring_rectangles(runner.pump_frame()) == []


def test_notification_close_hit_expands_without_layout_change(headless_runner):
    from lyncui.ui._metrics import notification_metrics

    window, runner, view, item = _mount_notification(headless_runner)
    metrics = notification_metrics()
    close_cy = metrics["padding_top"] + metrics["icon_size"] / 2.0
    layout_size = (view.width, view.height)
    geometry = view._layouts[item]
    abs_x, abs_y = view.get_absolute_position()
    # 卡片局部：关闭中心 (width - close_inset, padding_top + icon_size/2)；
    # 命中矩形由组件 _close_hit_rect 统一解析（视觉 close_size，命中 ≥24）
    close_cx = geometry.width - metrics["close_inset"]
    hit_x, hit_y, hit_w, hit_h = view._close_hit_rect(
        close_cx, close_cy, float(metrics["close_size"])
    )
    # 取命中矩形内、视觉矩形之外的左下角点（验证「命中 ≥24」而非只看视觉中心）
    point_x = int(abs_x + geometry.paint_x + hit_x + 2)
    point_y = int(abs_y + geometry.paint_y + hit_y + hit_h - 2)

    runner.click(point_x, point_y)

    assert item.closing is True
    assert (view.width, view.height) == layout_size


def test_notification_close_far_point_is_not_hit(headless_runner):
    from lyncui.ui._metrics import notification_metrics

    window, runner, view, item = _mount_notification(headless_runner)
    metrics = notification_metrics()
    close_cy = metrics["padding_top"] + metrics["icon_size"] / 2.0
    geometry = view._layouts[item]
    abs_x, abs_y = view.get_absolute_position()

    runner.click(int(abs_x + geometry.paint_x + 40), int(abs_y + geometry.paint_y + close_cy))

    assert item.closing is False


@pytest.mark.parametrize("key_code", [_ENTER, _SPACE])
def test_notification_close_enter_and_space_close(headless_runner, key_code):
    window, runner, view, item = _mount_notification(headless_runner)
    handle = view._close_buttons[item]
    window.focus_manager.request_focus(handle)

    runner.press_key(key_code)

    assert item.closing is True


def test_notification_close_disabled_does_not_trigger(headless_runner):
    window, runner, view, item = _mount_notification(headless_runner)
    handle = view._close_buttons[item]
    window.focus_manager.request_focus(handle)
    view.disabled = True

    runner.press_key(_ENTER)
    geometry = view._layouts[item]
    abs_x, abs_y = view.get_absolute_position()
    runner.click(int(abs_x + geometry.paint_x + (geometry.width - 15) + 16 / 2 + 3), int(abs_y + geometry.paint_y + 18))

    assert item.closing is False
