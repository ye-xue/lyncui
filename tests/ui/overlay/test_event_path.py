"""事件路径：命中沿宿主树、捕获/冒泡沿逻辑树（O1.4）

验收面（TODO O1.4）：

- 在页面里声明的 Modal，其内部点击冒泡到页面 handler（可 stop）；
- ``local_x/local_y`` 相对 ``current_target`` 在跨采用路径上正确；
- 捕获阶段顺序：声明者（页面）先于目标；
- 嵌套宿主：内层浮层事件冒泡到内层声明者，局部坐标按当前 target 换算。
"""

from lyncui.core.events import EventType
from lyncui.ui import (
    BoxConstraints,
    Button,
    Column,
    Component,
    Modal,
    OverlayComponent,
    Padding,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.overlay import OverlayHost


class _Probe(Component):
    def __init__(self, preferred=(80, 40), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return


class _OverlayProbe(OverlayComponent):
    """页面内声明的浮层探针（惰性采用：show() 时才进层）。"""

    default_layer = "tooltip"

    def __init__(self, preferred=(120, 80), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.visible = False

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return


def _make_window(headless_runner, content=None):
    win = Window(title="event-path", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestModalDeclaredInPage:
    def test_click_inside_dialog_bubbles_to_page_handler(self, headless_runner):
        page = Column(children=[Text("page")])
        win, runner = _make_window(headless_runner, page)

        events = []
        page.on(EventType.MOUSE_DOWN, lambda event: events.append(("page", event.local_x, event.local_y)))

        dialog = Modal(title="提示", content="内容")
        page.add_child(dialog)
        dialog.show()
        runner.pump_frame()

        target = win.find_component_at(200, 150)
        assert target is not None and target is not win

        box = dialog._modal_container.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_DOWN,
            int(box[0] + 4),
            int(box[1] + 4),
        )

        assert [name for name, _x, _y in events] == ["page"]

    def test_page_handler_can_stop_dialog_bubbling(self, headless_runner):
        page = Column(children=[Text("page")])
        outer_calls = []

        def on_page(event):
            outer_calls.append("page")
            event.stop_propagation()

        page.on(EventType.MOUSE_DOWN, on_page)

        wrapper_calls = []
        holder = Padding(padding=0, child=page)
        holder.on(EventType.MOUSE_DOWN, lambda event: wrapper_calls.append("wrapper"))
        win, runner = _make_window(headless_runner, holder)

        dialog = Modal(title="提示", content="内容")
        page.add_child(dialog)
        dialog.show()
        runner.pump_frame()

        box = dialog._modal_container.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_DOWN,
            int(box[0] + 4),
            int(box[1] + 4),
        )

        assert outer_calls == ["page"]
        assert wrapper_calls == []  # stop_propagation 终止后续冒泡


class TestLocalCoordinatesAcrossAdoption:
    def test_local_coordinates_follow_current_target(self, headless_runner):
        panel = _OverlayProbe()
        page = Column(children=[Text("page"), panel])
        holder = Padding(padding=(20, 30, 0, 0), child=page)
        win, runner = _make_window(headless_runner, holder)

        records = []
        page.on(
            EventType.MOUSE_DOWN,
            lambda event: records.append((event.local_x, event.local_y)),
        )
        panel.on(
            EventType.MOUSE_DOWN,
            lambda event: records.append((event.local_x, event.local_y)),
        )

        panel.show()
        runner.pump_frame()

        # 浮层在窗口 (0,0)，页面在 (20,30)：同一窗口坐标在 target 阶段与
        # 冒泡到页面时分别换算为各自局部坐标
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 10)

        assert records == [(10, 10), (-10, -20)]

    def test_capture_handler_runs_before_target(self, headless_runner):
        panel = _OverlayProbe()
        page = Column(children=[Text("page"), panel])
        holder = Padding(padding=(20, 30, 0, 0), child=page)
        win, runner = _make_window(headless_runner, holder)

        calls = []
        page.on(EventType.MOUSE_DOWN, lambda event: calls.append("page-capture"), capture=True)
        panel.on(EventType.MOUSE_DOWN, lambda event: calls.append("target"))
        page.on(EventType.MOUSE_DOWN, lambda event: calls.append("page-bubble"))

        panel.show()
        runner.pump_frame()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 10)

        assert calls == ["page-capture", "target", "page-bubble"]


class TestNestedHostEventPath:
    def test_inner_overlay_bubbles_to_inner_declarer(self, headless_runner):
        inner_page = Column(children=[Text("inner")])
        inner_host = OverlayHost(layers=["modal", "tooltip"])
        inner_page.add_child(SizedBox(width=200, height=150, child=inner_host))
        outer_page = Column(children=[inner_page])
        win, runner = _make_window(headless_runner, outer_page)

        calls = []
        inner_page.on(EventType.MOUSE_DOWN, lambda event: calls.append(("inner", event.local_x)))
        outer_page.on(EventType.MOUSE_DOWN, lambda event: calls.append(("outer", event.local_x)))

        panel = _Probe(preferred=(80, 40))
        inner_host.adopt(panel, layer="tooltip", owner=inner_page)
        runner.pump_frame()

        assert panel.logical_parent is inner_page
        # 内层宿主在 Column 中位于 Text 之后 (0, 20)；浮层面板在宿主 (0, 0)
        assert win.find_component_at(10, 30) is panel
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 30)

        # 声明者优先级：内层页面先收到冒泡，再沿逻辑树到外层页面
        names = [name for name, _x in calls]
        assert names == ["inner", "outer"]

    def test_window_level_button_click_unaffected(self, headless_runner):
        clicks = []
        button = Button(text="ok", on_click=lambda e=None: clicks.append("click"))
        win, runner = _make_window(headless_runner, Column(children=[button]))
        runner.pump_frame()

        box = button.get_absolute_position()
        x = int(box[0] + button.width / 2)
        y = int(box[1] + button.height / 2)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.dispatch_mouse(EventType.MOUSE_UP, x, y)

        assert clicks == ["click"]
