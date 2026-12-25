"""Popconfirm 气泡确认框测试。"""


import pytest

from lyncui.core.events import EventType
from lyncui.theme import theme_manager
from lyncui.ui import Button, Container, Padding, Popconfirm, Text, Window
from lyncui.ui._metrics import popconfirm_metrics
from lyncui.ui.enums import ButtonColor


def _make(headless_runner, popconfirm, *, width=400, height=300, x=0, y=0):
    holder = Padding(padding=(x, y, 0, 0), child=popconfirm)
    window = Window(title="popconfirm", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _open(popconfirm, runner):
    popconfirm.open = True
    runner.pump_frame()


def _settle(window):
    """立即收尾显隐动画：zoom-big-fast 退场 settled 后才 release / 通知关闭。"""
    window.animation_manager.finish_all()


def _center(widget):
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height / 2)


class TestPopconfirmDefaults:
    def test_defaults(self):
        pc = Popconfirm(title="确认？", child=Button(text="删除"))
        assert pc.title == "确认？"
        assert pc.ok_text == "确定"
        assert pc.cancel_text == "取消"
        assert pc.ok_type == ButtonColor.PRIMARY
        assert pc.show_cancel is True
        assert pc.open is False
        assert pc.confirm_loading is False

    def test_enum_conversion(self):
        pc = Popconfirm(ok_type="danger")
        assert pc.ok_type == ButtonColor.DANGER

    def test_unknown_kwarg(self):
        with pytest.raises(ValueError):
            Popconfirm(title="x", on_bogus=lambda e: None)

    def test_trigger_normalization(self):
        pc = Popconfirm(trigger=["hover", "focus"])
        assert {mode.value for mode in pc.trigger} == {"hover", "focus"}

    def test_layout_wraps_child(self):
        child = Button(text="触发")
        pc = Popconfirm(title="确认", child=child)
        w, h = pc.layout(__import__("lyncui.ui", fromlist=["BoxConstraints"]).BoxConstraints(0, 300, 0, 300))
        assert child.offset_x == 0 and child.offset_y == 0
        assert w == child.width and h == child.height


class TestPopconfirmInteraction:
    def test_click_trigger_toggles(self, headless_runner):
        changes = []
        pc = Popconfirm(title="确认删除？", child=Button(text="删除"), on_open_change=changes.append)
        window, runner = _make(headless_runner, pc, x=20, y=20)
        x, y = _center(pc)

        runner.click(x, y)
        runner.pump_frame()
        assert pc.open is True
        assert pc._bubble is not None and pc._bubble.visible is True
        assert changes == [True]

        runner.click(x, y)
        runner.pump_frame()
        assert pc.open is False
        # 退场动画 settled 后才触发关闭回调
        _settle(window)
        runner.pump_frame()
        assert changes == [True, False]

    def test_outside_click_closes(self, headless_runner):
        pc = Popconfirm(title="确认删除？", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 390, 290)
        runner.pump_frame()
        assert pc.open is False

    def test_escape_closes(self, headless_runner):
        pc = Popconfirm(title="确认删除？", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)

        runner.dispatch_key(EventType.KEY_DOWN, 27)
        runner.pump_frame()
        assert pc.open is False

    def test_disabled_blocks_open(self, headless_runner):
        pc = Popconfirm(title="确认", child=Button(text="删除"), disabled=True)
        window, runner = _make(headless_runner, pc, x=20, y=20)
        x, y = _center(pc)
        runner.click(x, y)
        runner.pump_frame()
        assert pc.open is False

    def test_disabling_closes_open_bubble(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        pc.disabled = True
        runner.pump_frame()
        assert pc.open is False

    def test_hover_trigger(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), trigger="hover")
        window, runner = _make(headless_runner, pc, x=20, y=20)
        x, y = _center(pc)
        runner.move_mouse(x, y)
        runner.pump_frame()
        assert pc.open is True

        runner.move_mouse(390, 290)
        runner.pump_frame()
        assert pc._hover_timer_id is not None
        pc._hover_close_elapsed()
        runner.pump_frame()
        assert pc.open is False

    def test_hover_enter_bubble_cancels_close(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), trigger="hover")
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        pc._schedule_hover_close()
        assert pc._hover_timer_id is not None
        pc._cancel_hover_close()
        assert pc._hover_timer_id is None


class TestPopconfirmControlled:
    def test_controlled_open(self, headless_runner):
        changes = []
        pc = Popconfirm(
            title="确认", child=Container(width=80, height=24), open=False, on_open_change=changes.append
        )
        window, runner = _make(headless_runner, pc, x=20, y=20)
        x, y = _center(pc)

        runner.click(x, y)
        runner.pump_frame()
        assert pc.open is False
        assert changes == [True]

        pc.open = True
        runner.pump_frame()
        assert pc._is_open is True
        assert changes == [True]

    def test_controlled_confirm_loading(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        pc.confirm_loading = True
        runner.pump_frame()
        assert pc.confirm_loading is True
        assert pc._bubble._ok_button.loading is True
        assert pc._bubble._cancel_button.disabled is True
        pc.confirm_loading = None
        assert pc.confirm_loading is False


class TestPopconfirmActions:
    def test_confirm_sync(self, headless_runner):
        confirmed = []
        pc = Popconfirm(
            title="确认删除？", child=Container(width=80, height=24), on_confirm=lambda e: confirmed.append(1)
        )
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()

        ok = pc._bubble._ok_button
        ox, oy = _center(ok)
        runner.click(ox, oy)
        runner.pump_frame()
        assert confirmed == [1]
        assert pc.open is False

    def test_cancel(self, headless_runner):
        cancelled = []
        pc = Popconfirm(
            title="确认删除？", child=Container(width=80, height=24), on_cancel=lambda e: cancelled.append(1)
        )
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()

        cancel = pc._bubble._cancel_button
        assert cancel is not None
        cx, cy = _center(cancel)
        runner.click(cx, cy)
        runner.pump_frame()
        assert cancelled == [1]
        assert pc.open is False

    def test_show_cancel_false(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), show_cancel=False)
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()
        assert pc._bubble._cancel_button is None
        assert pc._bubble._ok_button is not None

    def test_danger_ok_type_and_icon(self, headless_runner):
        pc = Popconfirm(title="删除？", child=Container(width=80, height=24), ok_type="danger")
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()
        assert pc._bubble._icon_widget is not None
        # antd Popconfirm 图标恒为 colorWarning，与 okType 无关
        assert pc._bubble._icon_widget.color == theme_manager.current_theme.warning

    def test_custom_icon(self, headless_runner):
        icon = Text(text="!")
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), icon=icon)
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()
        assert pc._bubble._icon_widget is icon
        assert icon.parent is pc._bubble

    def test_bubble_buttons_hit_testable(self, headless_runner):
        pc = Popconfirm(title="确认删除？", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        runner.pump_frame()

        ok = pc._bubble._ok_button
        ox, oy = _center(ok)
        target = window.find_component_at(ox, oy)
        assert target is not None
        node = target
        while node is not None and node is not ok:
            node = node.parent
        assert node is ok

    def test_click_inside_padding_keeps_open(self, headless_runner):
        pc = Popconfirm(title="确认删除？", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        bubble = pc._bubble
        runner.dispatch_mouse(
            EventType.MOUSE_DOWN,
            int(bubble.offset_x + 2),
            int(bubble.offset_y + 2),
        )
        runner.pump_frame()
        assert pc.open is True


class TestPopconfirmAsync:
    def test_async_success_closes(self):
        async def ok():
            return True

        pc = Popconfirm(title="确认", on_confirm=lambda e: ok())
        pc._is_open = True
        pc._handle_confirm(None)
        assert pc._is_open is False
        assert pc.confirm_loading is False

    def test_async_failure_keeps_open(self):
        async def boom():
            raise RuntimeError("failed")

        pc = Popconfirm(title="确认", on_confirm=lambda e: boom())
        pc._is_open = True
        pc._handle_confirm(None)
        assert pc._is_open is True
        assert pc.confirm_loading is False


class TestPopconfirmPlacementAndLifecycle:
    def test_placement_bottom(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), placement="bottom")
        window, runner = _make(headless_runner, pc, x=100, y=20)
        host_x, host_y = pc.get_absolute_position()
        _open(pc, runner)

        bubble = pc._bubble
        assert bubble.offset_y > host_y
        assert abs((bubble.offset_x + bubble.width / 2) - (host_x + pc.width / 2)) < 1e-6

    def test_flip_when_no_space(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24), placement="bottom")
        window, runner = _make(headless_runner, pc, width=400, height=120, x=100, y=90)
        _open(pc, runner)
        bubble = pc._bubble
        layer = window.overlay_host.layer_for(bubble)
        assert layer.resolved_side.value == "top"

    def test_unmount_disposes_overlay(self, headless_runner):
        pc = Popconfirm(title="确认", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, pc, x=20, y=20)
        _open(pc, runner)
        bubble = pc._bubble

        pc.parent.remove_child(pc)
        runner.pump_frame()
        assert pc._bubble is None
        assert bubble not in window.overlays
        assert pc._escape_registered is False

    def test_metrics_schema(self):
        metrics = popconfirm_metrics()
        assert metrics["min_width"] == 180
        assert metrics["max_width"] == 320
        assert metrics["arrow_size"] == 6
