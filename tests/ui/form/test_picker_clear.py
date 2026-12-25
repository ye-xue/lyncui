"""Picker 清空按钮（allow_clear）：hover / 面板展开显示，点击写回空值。"""

import pytest

from lyncui.ui import DatePicker, TimePicker, Window

CASES = [
    (DatePicker, {"value": "2024-06-15"}),
    (DatePicker, {"value": "2024-06-15 13:45:30", "show_time": True}),
    (TimePicker, {"value": "13:45:30"}),
]


def _mount(headless_runner, picker):
    window = Window(title="picker-clear", width=520, height=420, children=[picker])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _hover(runner, picker):
    x, y = picker.get_absolute_position()
    runner.move_mouse(int(x) + 20, int(y) + 10)
    runner.pump_frame()


def _click_clear(runner, picker):
    _hover(runner, picker)
    abs_x, abs_y = picker.get_absolute_position()
    bx, by, size = picker._clear_button_rect()
    runner.click(
        int(abs_x + bx + size / 2),
        int(abs_y + by + size / 2),
    )
    runner.pump_frame()


@pytest.mark.parametrize("picker_cls, kwargs", CASES)
class TestPickerAllowClear:
    def test_default_enabled_and_hidden_without_hover(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls(**kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            assert picker.allow_clear is True
            assert picker._clear_visible() is False
            assert picker._trigger_icon.visible is True
        finally:
            runner.teardown()

    def test_hover_shows_clear_and_hides_suffix_icon(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls(**kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            _hover(runner, picker)
            assert picker._clear_visible() is True
            assert picker._trigger_icon.visible is False

            runner.move_mouse(400, 380)
            runner.pump_frame()
            assert picker._clear_visible() is False
            assert picker._trigger_icon.visible is True
        finally:
            runner.teardown()

    def test_click_clear_writes_empty_and_fires_on_change(self, headless_runner, picker_cls, kwargs):
        changes = []
        picker = picker_cls(on_change=changes.append, **kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            _click_clear(runner, picker)
            assert picker.value == ""
            assert changes == [""]
            assert picker.panel_visible is False
        finally:
            runner.teardown()

    def test_empty_value_has_no_clear_button(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls()
        _window, runner = _mount(headless_runner, picker)
        try:
            _hover(runner, picker)
            assert picker._clear_visible() is False
        finally:
            runner.teardown()

    def test_allow_clear_false_hides_button(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls(allow_clear=False, **kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            _hover(runner, picker)
            assert picker._clear_visible() is False
            assert picker._trigger_icon.visible is True
        finally:
            runner.teardown()

    def test_disabled_has_no_clear_button(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls(disabled=True, **kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            _hover(runner, picker)
            assert picker._clear_visible() is False
            runner.click(0, 0)
            runner.pump_frame()
            assert picker.value == kwargs["value"]
        finally:
            runner.teardown()

    def test_read_only_hides_clear_and_sets_trigger(self, picker_cls, kwargs):
        extra = {key: value for key, value in kwargs.items() if key != "value"}
        picker = picker_cls(value=kwargs["value"], read_only=True, **extra)
        assert picker.read_only is True
        assert picker._trigger_input.read_only is True
        picker._trigger_hovered = True
        assert picker._clear_visible() is False

        picker.read_only = False
        assert picker._trigger_input.read_only is False
        assert picker._clear_visible() is True

    def test_panel_open_keeps_clear_visible_without_hover(self, headless_runner, picker_cls, kwargs):
        picker = picker_cls(**kwargs)
        _window, runner = _mount(headless_runner, picker)
        try:
            abs_x, abs_y = picker.get_absolute_position()
            runner.click(int(abs_x) + 20, int(abs_y) + 10)
            runner.pump_frame()
            assert picker.panel_visible is True
            assert picker._clear_visible() is True
        finally:
            runner.teardown()
