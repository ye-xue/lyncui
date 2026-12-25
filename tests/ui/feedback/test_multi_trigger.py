"""Tooltip / Popover 多触发方式（hover / click / focus 任意组合）。"""

import pytest

from lyncui.ui import Container, Popover, Tooltip, TriggerMode, Window
from lyncui.ui._trigger_modes import normalize_trigger_modes


class TestTriggerNormalization:
    def test_single_and_sequence(self):
        assert normalize_trigger_modes("hover") == frozenset({TriggerMode.HOVER})
        assert normalize_trigger_modes(["hover", "click"]) == frozenset(
            {TriggerMode.HOVER, TriggerMode.CLICK}
        )
        assert normalize_trigger_modes(("click", TriggerMode.FOCUS)) == frozenset(
            {TriggerMode.CLICK, TriggerMode.FOCUS}
        )

    def test_invalid_values_rejected(self):
        with pytest.raises(ValueError):
            normalize_trigger_modes([])
        with pytest.raises(ValueError):
            normalize_trigger_modes("dblclick")
        with pytest.raises(TypeError):
            normalize_trigger_modes(123)


class TestTooltipMultiTrigger:
    def test_trigger_property_accepts_sequence(self):
        tooltip = Tooltip(title="提示", trigger=["hover", "click"])
        assert tooltip.trigger == frozenset({TriggerMode.HOVER, TriggerMode.CLICK})

    def test_trigger_rejects_unknown(self):
        with pytest.raises(ValueError):
            Tooltip(title="提示", trigger=["hover", "double_click"])

    def test_hover_and_click_both_active(self):
        tooltip = Tooltip(title="提示", trigger=["hover", "click"])
        tooltip._handle_mouse_enter(None)
        tooltip._on_show_timer()
        assert tooltip._visible_tooltip is True

        tooltip._handle_mouse_leave(None)
        assert tooltip._visible_tooltip is False

        tooltip._handle_mouse_click(None)
        assert tooltip._visible_tooltip is True
        tooltip._handle_mouse_click(None)
        assert tooltip._visible_tooltip is False

    def test_focus_not_enabled_when_absent(self):
        tooltip = Tooltip(title="提示", trigger=["hover", "click"])
        tooltip._handle_focus_in(None)
        assert tooltip._visible_tooltip is False

    def test_focus_only_trigger(self):
        tooltip = Tooltip(title="提示", trigger="focus")
        tooltip._handle_mouse_enter(None)
        assert tooltip._visible_tooltip is False
        tooltip._handle_focus_in(None)
        tooltip._on_show_timer()
        assert tooltip._visible_tooltip is True
        tooltip._handle_focus_out(None)
        assert tooltip._visible_tooltip is False


class TestPopoverMultiTrigger:
    @staticmethod
    def _mount(headless_runner, popover):
        window = Window(title="popover-trigger", width=400, height=300, children=[popover])
        runner = headless_runner(window)
        runner.pump_frame()
        return window, runner

    def test_trigger_property_accepts_sequence(self):
        popover = Popover(content="内容", trigger=("hover", "focus"))
        assert popover.trigger == frozenset({TriggerMode.HOVER, TriggerMode.FOCUS})

    def test_hover_and_click_together(self, headless_runner):
        popover = Popover(
            content="内容",
            child=Container(width=80, height=24),
            trigger=["hover", "click"],
        )
        window, runner = self._mount(headless_runner, popover)
        try:
            x, y = popover.get_absolute_position()
            runner.move_mouse(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is True

            runner.move_mouse(395, 295)
            runner.pump_frame()
            assert popover.popover_visible is False

            runner.click(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is True
            runner.click(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is False
        finally:
            runner.teardown()

    def test_hover_and_focus_together(self, headless_runner):
        child = Container(width=80, height=24)
        popover = Popover(content="内容", child=child, trigger=["hover", "focus"])
        window, runner = self._mount(headless_runner, popover)
        try:
            window.focus_manager.request_focus(child)
            runner.pump_frame()
            assert popover.popover_visible is True

            window.focus_manager.clear_focus()
            runner.pump_frame()
            assert popover.popover_visible is False

            x, y = popover.get_absolute_position()
            runner.move_mouse(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is True
        finally:
            runner.teardown()

    def test_trigger_update_at_runtime(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24))
        window, runner = self._mount(headless_runner, popover)
        try:
            x, y = popover.get_absolute_position()
            popover.trigger = ["click"]
            runner.move_mouse(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is False

            runner.click(int(x + 5), int(y + 5))
            runner.pump_frame()
            assert popover.popover_visible is True
        finally:
            runner.teardown()
