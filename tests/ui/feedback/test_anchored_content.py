"""Tooltip / Popover 组件内容与 focus/click 触发测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button, Popover, Text, Tooltip, Window


def _mount(root, width=600, height=420):
    win = Window(title="t", width=width, height=height, children=[root])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestTooltipComponentContent:
    def test_component_rendered_in_bubble(self):
        tooltip = Tooltip(component=Text("组件提示"), child=Button(text="触发"))
        _, runner = _mount(tooltip)
        try:
            tooltip.show()
            ctx = runner.pump_frame()
            assert "组件提示" in ctx.texts()
            assert tooltip._overlay is not None
            assert tooltip.component is not None
            assert tooltip.component.parent is tooltip._overlay
        finally:
            runner.teardown()

    def test_component_preferred_size(self):
        tooltip = Tooltip(component=Text("很长的组件提示内容"), child=Button(text="触发"))
        _, runner = _mount(tooltip)
        try:
            tooltip.show()
            runner.pump_frame()
            assert tooltip._tooltip_width > 10
            assert tooltip._tooltip_height > 10
        finally:
            runner.teardown()


class TestTooltipTriggers:
    def test_click_trigger_toggles(self):
        tooltip = Tooltip(title="提示", child=Button(text="B"), trigger="click")
        _, runner = _mount(tooltip)
        try:
            tooltip._handle_mouse_click(None)
            assert tooltip.open is True
            tooltip._handle_mouse_click(None)
            assert tooltip.open is False
        finally:
            runner.teardown()

    def test_focus_trigger(self):
        tooltip = Tooltip(title="提示", child=Button(text="B"), trigger="focus")
        _, runner = _mount(tooltip)
        try:
            tooltip._handle_focus_in(None)
            tooltip._on_show_timer()
            runner.pump_frame()
            assert tooltip.open is True
            tooltip._handle_focus_out(None)
            assert tooltip.open is False
        finally:
            runner.teardown()

    def test_hover_trigger_does_not_react_to_click(self):
        tooltip = Tooltip(title="提示", child=Button(text="B"))
        _, runner = _mount(tooltip)
        try:
            tooltip._handle_mouse_click(None)
            assert tooltip.open is False
        finally:
            runner.teardown()


class TestPopoverComponentContent:
    def test_component_rendered(self):
        content = Text("自定义内容组件")
        popover = Popover(title="标题", content=content, child=Button(text="触发"), open=True)
        _, runner = _mount(popover)
        try:
            ctx = runner.pump_frame()
            assert "自定义内容组件" in ctx.texts()
            assert "标题" in ctx.texts()
            assert content.parent is popover._overlay
        finally:
            runner.teardown()

    def test_switch_content_to_string(self):
        popover = Popover(title="T", content=Text("组件"), child=Button(text="B"), open=True)
        _, runner = _mount(popover)
        try:
            runner.pump_frame()
            popover.content = "文字内容"
            ctx = runner.pump_frame()
            assert "文字内容" in ctx.texts()
        finally:
            runner.teardown()


class TestPopoverFocusTrigger:
    def test_focus_trigger(self):
        popover = Popover(title="T", content="C", child=Button(text="B"), trigger="focus")
        _, runner = _mount(popover)
        try:
            popover._handle_focus_in(None)
            assert popover.open is True
            popover._handle_focus_out(None)
            assert popover.open is False
        finally:
            runner.teardown()

    def test_click_trigger_still_works(self):
        popover = Popover(title="T", content="C", child=Button(text="B"), trigger="click")
        _, runner = _mount(popover)
        try:
            popover._handle_mouse_click(None)
            assert popover.open is True
            popover._handle_mouse_click(None)
            assert popover.open is False
        finally:
            runner.teardown()
