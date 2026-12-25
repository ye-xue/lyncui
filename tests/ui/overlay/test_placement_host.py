"""命名层内的多锚定面板放置（O2.4）

验收面（TODO O2.4）：

- 层布局读取每个条目自己的 ``placement``，面板尺寸由内容 + 窗口约束决定，
  位置每次布局重算（resize / scroll / DPI 跟随）；
- ``match_anchor_width`` / ``flip`` / ``clamp`` / ``cross_axis_align`` /
  ``anchor_rect_provider`` 保留；
- 命中裁剪到各自面板实际矩形；外点关闭仍由宿主统一处理；
- ``resolved_side`` / ``on_overlay_side_resolved`` 对每个面板分别生效。
"""

from lyncui.core.events import EventType
from lyncui.ui import Container, ListView, Padding, Window
from lyncui.ui.overlay import OverlayPlacement, OverlaySide


class _Probe(Container):
    """固定首选尺寸 + 记录 placement 解析方向。"""

    def __init__(self, preferred=(120, 80), **kwargs):
        super().__init__(width=preferred[0], height=preferred[1], **kwargs)
        self.resolved_sides = []
        self.outside_presses = []

    def on_overlay_side_resolved(self, side):
        self.resolved_sides.append(side)

    def _on_overlay_outside_press(self, x, y):
        self.outside_presses.append((x, y))
        self.visible = False
        self.request_layout()


def _make_window(headless_runner, width=400, height=300):
    win = Window(title="placement-host", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _anchor(win, x, y, size=(80, 24)):
    anchor = Container(width=size[0], height=size[1])
    win.add_child(Padding(padding=(x, y, 0, 0), child=anchor))
    return anchor


class TestSharedLayerPlacement:
    def test_each_panel_uses_its_own_anchor(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a1 = _anchor(win, 20, 30)
        a2 = _anchor(win, 200, 30)
        panel1 = _Probe(preferred=(120, 80))
        panel2 = _Probe(preferred=(100, 60))

        win.show_overlay(
            panel1, layer="dropdown", placement=OverlayPlacement(anchor=a1, clamp=False)
        )
        win.show_overlay(
            panel2, layer="dropdown", placement=OverlayPlacement(anchor=a2, clamp=False)
        )
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel1)
        assert win.overlay_host.layer_for(panel2) is layer
        assert layer.children == [panel1, panel2]
        assert (panel1.offset_x, panel1.offset_y) == (20, 54)
        assert (panel2.offset_x, panel2.offset_y) == (200, 54)
        assert (panel1.width, panel1.height) == (120, 80)
        assert (panel2.width, panel2.height) == (100, 60)

    def test_resolved_side_is_per_panel(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a1 = _anchor(win, 20, 30)
        a2 = _anchor(win, 200, 240)  # 下方空间不足 → 翻转
        panel1 = _Probe(preferred=(120, 60))
        panel2 = _Probe(preferred=(100, 60))

        win.show_overlay(
            panel1, layer="popover", placement=OverlayPlacement(anchor=a1, preferred_side="bottom")
        )
        win.show_overlay(
            panel2, layer="popover", placement=OverlayPlacement(anchor=a2, preferred_side="bottom")
        )
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel1)
        assert panel1.resolved_sides[-1] is OverlaySide.BOTTOM
        assert panel2.resolved_sides[-1] is OverlaySide.TOP
        assert layer.resolved_side_for(panel1) is OverlaySide.BOTTOM
        assert layer.resolved_side_for(panel2) is OverlaySide.TOP
        # 多层内条目时旧单值属性未定义（用 resolved_side_for）
        assert layer.resolved_side is None

    def test_hit_is_clipped_to_each_panel(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=400, height=300)
        win.add_child(content)
        a1 = _anchor(win, 20, 30)
        a2 = _anchor(win, 250, 30)
        panel1 = _Probe(preferred=(100, 60))
        panel2 = _Probe(preferred=(80, 60))

        win.show_overlay(panel1, layer="popover", placement=OverlayPlacement(anchor=a1, clamp=False))
        win.show_overlay(panel2, layer="popover", placement=OverlayPlacement(anchor=a2, clamp=False))
        runner.pump_frame()

        assert win.find_component_at(30, 60) is panel1
        assert win.find_component_at(260, 60) is panel2
        # 两个面板之外：非 barrier 层 → 落到内容区
        assert win.find_component_at(200, 120) is content

    def test_resize_recomputes_all_panels(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a1 = _anchor(win, 20, 170)
        a2 = _anchor(win, 200, 170)
        panel1 = _Probe(preferred=(100, 80))
        panel2 = _Probe(preferred=(100, 80))
        win.show_overlay(panel1, layer="dropdown", placement=OverlayPlacement(anchor=a1))
        win.show_overlay(panel2, layer="dropdown", placement=OverlayPlacement(anchor=a2))
        runner.pump_frame()
        assert panel1.resolved_sides[-1] is OverlaySide.BOTTOM

        runner.resize(400, 260)  # 下方空间不足 → 翻转
        runner.pump_frame()

        assert panel1.resolved_sides[-1] is OverlaySide.TOP
        assert panel2.resolved_sides[-1] is OverlaySide.TOP
        layer = win.overlay_host.layer_for(panel1)
        for panel in (panel1, panel2):
            assert 0 <= panel.offset_y <= 260 - panel.height
            assert 0 <= panel.offset_x <= 400 - panel.width
        assert (layer.width, layer.height) == (400, 260)

    def test_match_anchor_width_only_for_declared_panel(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor = _anchor(win, 20, 30, size=(120, 24))
        matched = _Probe(preferred=(50, 60))
        loose = _Probe(preferred=(50, 60))

        win.show_overlay(
            matched,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, match_anchor_width=True, clamp=False),
        )
        win.show_overlay(
            loose, layer="dropdown", placement=OverlayPlacement(anchor=anchor, clamp=False)
        )
        runner.pump_frame()

        assert matched.width == 120  # 与锚点等宽
        assert loose.width == 50  # 内容尺寸

    def test_scroll_moves_all_anchored_panels(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a1 = Container(width=400, height=20)
        a2 = Container(width=400, height=20)
        # 追加填充内容使总高超过视口：scroll_offset=40 才不会被钳制为 0
        list_view = ListView(
            children=[Container(width=400, height=100), a1, a2, Container(width=400, height=300)]
        )
        win.add_child(list_view)
        runner.pump_frame()

        panel1 = _Probe(preferred=(80, 40))
        panel2 = _Probe(preferred=(80, 40))
        win.show_overlay(panel1, layer="dropdown", placement=OverlayPlacement(anchor=a1))
        win.show_overlay(panel2, layer="dropdown", placement=OverlayPlacement(anchor=a2))
        runner.pump_frame()
        before = (panel1.offset_y, panel2.offset_y)

        list_view.scroll_offset = 40
        list_view.request_layout()
        runner.pump_frame()

        assert (panel1.offset_y, panel2.offset_y) == (before[0] - 40, before[1] - 40)


class TestOutsidePressSharedLayer:
    def test_outside_press_dismisses_only_topmost_dismissible(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=400, height=300)
        win.add_child(content)
        a1 = _anchor(win, 20, 30)
        a2 = _anchor(win, 250, 30)
        lower = _Probe(preferred=(80, 50))
        upper = _Probe(preferred=(80, 50))
        win.show_overlay(
            lower,
            layer="popover",
            placement=OverlayPlacement(anchor=a1, clamp=False),
            dismiss_on_outside_click=True,
        )
        win.show_overlay(
            upper,
            layer="popover",
            placement=OverlayPlacement(anchor=a2, clamp=False),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        # 面板外点击：自顶向下第一个 dismiss 条目消费事件
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert upper.outside_presses == [(200, 200)]
        assert lower.outside_presses == []

    def test_inside_press_is_not_dismissed(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=400, height=300)
        win.add_child(content)
        anchor = _anchor(win, 20, 30)
        panel = _Probe(preferred=(80, 50))
        win.show_overlay(
            panel,
            layer="popover",
            placement=OverlayPlacement(anchor=anchor, clamp=False),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 30, 60)

        assert panel.outside_presses == []
        assert panel.visible is True
