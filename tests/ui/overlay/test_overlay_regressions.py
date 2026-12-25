"""浮层 resize / scroll / DPI / 多浮层 / owner 级联回归（T2.6）

全部 headless 驱动，不依赖 time.sleep：
- 窗口 resize 后锚定面板跟随锚点并夹取；
- 页面滚动时锚定面板跟随锚点；
- DPI 变化后逻辑像素位置/尺寸不变；
- 多浮层叠加的 z 序、barrier 与焦点遮挡；
- 浮层打开时父组件卸载 → owner 级别联销毁（Select / Picker / Tooltip / Popover）。
"""

from lyncui.ui import (
    BoxConstraints,
    Component,
    Container,
    ListView,
    Padding,
    Popover,
    Select,
    TimePicker,
    Tooltip,
    Window,
)
from lyncui.ui.overlay import OverlayPlacement, OverlaySide


class _Probe(Component):
    def __init__(self, preferred=(80, 24), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return


def _window(headless_runner, *, width=400, height=300):
    win = Window(title="t26", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestAnchoredOverlayResizeScrollDpi:
    def test_resize_keeps_panel_attached_to_anchor(self, headless_runner):
        win, runner = _window(headless_runner)
        anchor = _Probe()
        win.add_child(Padding(padding=(40, 60, 0, 0), child=anchor))
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()
        assert (panel.offset_x, panel.offset_y) == (40, 84)

        runner.resize(400, 500)
        runner.pump_frame()
        assert (panel.offset_x, panel.offset_y) == (40, 84)

        # 高度收缩：下方空间不足 → 翻转到上方并夹取到窗口 margin 内
        runner.resize(400, 140)
        runner.pump_frame()
        assert panel.offset_y == 4
        assert win.overlay_host.layer_for(panel).resolved_side == OverlaySide.TOP

    def test_page_scroll_moves_panel_with_anchor(self, headless_runner):
        win, runner = _window(headless_runner)
        anchor = _Probe()
        list_view = ListView(
            children=[_Probe(preferred=(400, 120)), anchor, _Probe(preferred=(400, 600))]
        )
        win.add_child(list_view)
        runner.pump_frame()

        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()
        anchor_abs = anchor.get_absolute_position()
        panel_y = panel.offset_y

        list_view.scroll_offset = 50
        list_view.request_layout()
        runner.pump_frame()

        assert anchor.get_absolute_position()[1] == anchor_abs[1] - 50
        assert panel.offset_y == panel_y - 50

    def test_dpi_change_keeps_logical_position_and_size(self, headless_runner):
        win, runner = _window(headless_runner)
        anchor = _Probe()
        win.add_child(Padding(padding=(40, 60, 0, 0), child=anchor))
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()
        before = (panel.offset_x, panel.offset_y, panel.width, panel.height)

        runner.set_dpi_scale(2.0)
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y, panel.width, panel.height) == before
        assert (anchor.width, anchor.height) == (80, 24)

        runner.set_dpi_scale(1.0)
        runner.pump_frame()
        assert (panel.offset_x, panel.offset_y, panel.width, panel.height) == before


class TestMultiOverlayStacking:
    def _setup(self, headless_runner):
        win, runner = _window(headless_runner)
        content = Container(width=400, height=300)
        win.add_child(content)
        anchor = _Probe()
        win.add_child(anchor)
        lower = _Probe(preferred=(180, 120))
        upper = _Probe(preferred=(120, 80))
        win.show_overlay(
            lower,
            layer="popover",
            placement=OverlayPlacement(anchor=anchor, preferred_side="bottom"),
        )
        runner.pump_frame()
        win.show_overlay(
            upper,
            layer="tooltip",
            barrier=True,
            placement=OverlayPlacement(
                anchor=anchor, preferred_side="bottom", offset=(40, 40)
            ),
        )
        runner.pump_frame()
        return win, runner, content, lower, upper

    def test_z_order_follows_insertion_order(self, headless_runner):
        win, runner, _content, lower, upper = self._setup(headless_runner)

        # 插入序 = z 序：upper 后显示，视觉组与 overlays 顺序一致
        assert win.overlays == (lower, upper)
        visual = win.overlay_host._visual_layers()
        assert [token for token, _component in visual[1:]] == [lower, upper]

    def test_barrier_blocks_lower_overlay_and_content(self, headless_runner):
        win, runner, _content, lower, upper = self._setup(headless_runner)

        # upper 覆盖区域命中 upper
        assert win.find_component_at(50, 70) is upper
        # lower 独占区域：被上层 barrier 拦截（不落到 lower，也不落到内容区）
        assert win.find_component_at(10, 70) is None

        win.overlay_host.release(upper)
        runner.pump_frame()
        assert win.find_component_at(10, 70) is lower

    def test_focus_blocked_by_upper_barrier_and_restored(self, headless_runner):
        win, runner, content, _lower, upper = self._setup(headless_runner)

        win.focus_manager.request_focus(content)
        assert win.focus_manager.get_focused() is None

        win.overlay_host.release(upper)
        runner.pump_frame()
        win.focus_manager.request_focus(content)
        assert win.focus_manager.get_focused() is content


class TestOwnerCascadeOnParentUnmount:
    def test_select_dropdown_disposed_with_select(self, headless_runner):
        win, runner = _window(headless_runner)
        select = Select(options=[{"label": 'a', "value": 'a'}, {"label": 'b', "value": 'b'}, {"label": 'c', "value": 'c'}])
        win.add_child(select)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        overlay = select._overlay
        assert win.overlay_host.contains(overlay) is True

        win.remove_child(select)
        runner.pump_frame()

        assert win.overlay_host.contains(overlay) is False
        assert win.overlay_host.layer_for(overlay) is None

    def test_picker_panel_disposed_with_picker(self, headless_runner):
        win, runner = _window(headless_runner)
        picker = TimePicker(value="08:00:30")
        win.add_child(picker)
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        overlay = picker._overlay
        assert overlay is not None and win.overlay_host.contains(overlay) is True

        win.remove_child(picker)
        runner.pump_frame()

        assert win.overlay_host.layer_for(overlay) is None

    def test_tooltip_bubble_disposed_with_host(self, headless_runner):
        win, runner = _window(headless_runner)
        tooltip = Tooltip(title="提示", child=Container(width=80, height=24))
        win.add_child(tooltip)
        runner.pump_frame()
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None

        win.remove_child(tooltip)
        runner.pump_frame()

        assert win.overlay_host.layer_for(bubble) is None

    def test_popover_bubble_disposed_with_host(self, headless_runner):
        win, runner = _window(headless_runner)
        popover = Popover(content="内容", child=Container(width=80, height=24))
        win.add_child(popover)
        runner.pump_frame()
        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble is not None

        win.remove_child(popover)
        runner.pump_frame()

        assert win.overlay_host.layer_for(bubble) is None
