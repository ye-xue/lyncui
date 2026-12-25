"""Tier 1 无头基准场景。

每个场景 = 组件树构建（``build``） + 每帧驱动（``mutate``） + 可选自检（``verify``）。

场景只依赖运行器的两个能力：``pump_frame``（驱动单帧）与 ``dispatch_mouse``
（注入鼠标事件）。因此除冷启动场景外，均可被 e2e 脚本通过适配器复用。
"""

from typing import Any, Callable, Dict, List, Optional

from lyncui.core.events import EventType
from lyncui.ui import (
    AnimatedProps,
    Button,
    Column,
    Container,
    GridView,
    ListView,
    Opacity,
    OverlayHost,
    OverlayPlacement,
    Row,
    SizedBox,
    TableColumn,
    Text,
    VirtualTable,
)
from lyncui.ui.core import Component


class Scenario:
    """基准场景基类。"""

    name: str = "scenario"
    description: str = ""
    #: 默认测量帧数与预热帧数（可被 CLI 覆盖）
    default_frames: int = 200
    default_warmup: int = 20
    #: 是否参与插桩计数 pass（冷启动场景在插桩 pass 中无法复现冷状态，故关闭）
    track_counts: bool = True

    def __init__(self) -> None:
        self._runner: Any = None

    def bind(self, runner: Any) -> None:
        """绑定运行器（需提供 ``dispatch_mouse`` / ``window``）。"""
        self._runner = runner

    def build(self) -> Component:
        """构建组件树（每次运行新建，避免跨场景污染）。"""
        raise NotImplementedError

    def mutate(self, frame: int) -> None:
        """每帧在 ``pump_frame`` 之前调用（默认无操作）。"""

    def verify(self) -> Optional[str]:
        """场景自检，返回人类可读说明（None 表示无自检）。"""
        return None

    # ---- 事件注入辅助 ----

    def _wheel_scroll(self, wheel_delta: int = -120) -> None:
        """在窗口中心注入滚轮事件（滚动场景通用）。"""
        window = self._runner.window
        x = int(window.width) // 2
        y = int(window.height) // 2
        self._runner.dispatch_mouse(EventType.MOUSE_WHEEL, x, y, wheel_delta=wheel_delta)


class FlatTreeScenario(Scenario):
    """S1：平坦宽树 —— N 个 Text 的 Column（线性组件成本）。"""

    def __init__(self, count: int):
        super().__init__()
        self.count = count
        self.name = f"S1_flat_{count}"
        self.description = f"平坦组件树：{count} 个 Text 的 Column"

    def build(self) -> Component:
        return Column(children=[Text(text=f"row {i}: 平坦组件树基准文本") for i in range(self.count)])


class DeepNestScenario(Scenario):
    """S2：深嵌套 —— depth 层 Container 包裹单个叶子（递归深度成本）。"""

    def __init__(self, depth: int = 20):
        super().__init__()
        self.depth = depth
        self.name = f"S2_deep_{depth}"
        self.description = f"深嵌套：{depth} 层 Container 包裹叶子"

    def build(self) -> Component:
        node: Component = Text(text="deep leaf")
        for _ in range(self.depth):
            node = Container(child=node, padding=2)
        return node


class LayoutChurnScenario(Scenario):
    """S3：布局抖动 —— 每帧改一个 Text 触发全树重布局。"""

    def __init__(self, count: int = 500):
        super().__init__()
        self.count = count
        self.name = f"S3_layout_churn_{count}"
        self.description = f"布局抖动：{count} 个 Text，每帧一个文本变化触发重布局"
        self._targets: List[Text] = []

    def build(self) -> Component:
        self._targets = [Text(text=f"row {i}") for i in range(self.count)]
        return Column(children=self._targets)

    def mutate(self, frame: int) -> None:
        self._targets[frame % len(self._targets)].text = f"churn {frame}"


class RepaintOnlyScenario(Scenario):
    """S4：纯重绘 —— 每帧改一个 Opacity 触发重绘（无布局）。"""

    def __init__(self, count: int = 500):
        super().__init__()
        self.count = count
        self.name = f"S4_repaint_only_{count}"
        self.description = f"纯重绘：{count} 个 Opacity，每帧一个透明度变化"
        self._targets: List[Opacity] = []

    def build(self) -> Component:
        self._targets = [
            Opacity(opacity=1.0, child=Container(width=24, height=16, child=Text(text=f"r{i}")))
            for i in range(self.count)
        ]
        return Column(children=self._targets)

    def mutate(self, frame: int) -> None:
        self._targets[frame % len(self._targets)].opacity = 0.5 if frame % 2 == 0 else 1.0


class ListScrollScenario(Scenario):
    """S5：列表滚动 —— 虚拟化（item_extent）与非虚拟化对照。"""

    def __init__(self, count: int = 10000, virtual: bool = True):
        super().__init__()
        self.count = count
        self.virtual = virtual
        suffix = "virtual" if virtual else "plain"
        self.name = f"S5_list_{count}_{suffix}"
        self.description = f"列表滚动：{count} 项，{'虚拟化' if virtual else '全量布局'}"
        self._list_view: Optional[ListView] = None

    def build(self) -> Component:
        items = [Text(text=f"item {i}: 列表滚动基准") for i in range(self.count)]
        self._list_view = ListView(children=items, item_extent=32 if self.virtual else None)
        return self._list_view

    def mutate(self, frame: int) -> None:
        self._wheel_scroll()

    def verify(self) -> Optional[str]:
        offset = self._list_view.scroll_offset if self._list_view else 0.0
        return f"scroll_offset={offset:.1f}（应 > 0，确认滚轮事件生效）"


class GridScrollScenario(Scenario):
    """S6：网格滚动 —— 虚拟化网格滚动成本。"""

    def __init__(self, count: int = 10000, virtual: bool = True):
        super().__init__()
        self.count = count
        self.virtual = virtual
        suffix = "virtual" if virtual else "plain"
        self.name = f"S6_grid_{count}_{suffix}"
        self.description = f"网格滚动：{count} 格，{'虚拟化' if virtual else '全量布局'}"
        self._grid: Optional[GridView] = None

    def build(self) -> Component:
        cells = [Container(width=120, height=60, child=Text(text=f"cell {i}")) for i in range(self.count)]
        self._grid = GridView(children=cells, columns=4, item_extent=80 if self.virtual else None)
        return self._grid

    def mutate(self, frame: int) -> None:
        self._wheel_scroll()

    def verify(self) -> Optional[str]:
        offset = self._grid.scroll_offset if self._grid else 0.0
        return f"scroll_offset={offset:.1f}（应 > 0，确认滚轮事件生效）"


class VirtualTableScenario(Scenario):
    """S7：虚拟表格 —— 10 万行按需构建（row_builder 懒加载）。"""

    def __init__(self, rows: int = 100000):
        super().__init__()
        self.rows = rows
        self.name = f"S7_virtual_table_{rows}"
        self.description = f"虚拟表格：{rows} 行，滚动浏览"
        self._table: Optional[VirtualTable] = None

    def build(self) -> Component:
        columns = [
            TableColumn(key="id", title="ID", width=80),
            TableColumn(key="name", title="名称", width=200),
            TableColumn(key="value", title="值", width=120),
        ]
        self._table = VirtualTable(
            columns=columns,
            row_count=self.rows,
            row_builder=lambda i: {"id": i, "name": f"记录 {i}", "value": i * 2},
        )
        return self._table

    def mutate(self, frame: int) -> None:
        self._wheel_scroll()

    def verify(self) -> Optional[str]:
        offset = getattr(self._table, "scroll_offset", 0.0) if self._table else 0.0
        return f"scroll_offset={offset:.1f}（应 > 0，确认滚轮事件生效）"


class AnimationScenario(Scenario):
    """S8：并发动画 —— K 个 AnimatedProps 循环呼吸（帧循环 + 属性写入成本）。"""

    def __init__(self, count: int = 100):
        super().__init__()
        self.count = count
        self.name = f"S8_anim_{count}"
        self.description = f"并发动画：{count} 个 AnimatedProps 无限往返"
        self._anims: List[AnimatedProps] = []

    def build(self) -> Component:
        self._anims = [
            AnimatedProps(
                opacity=0.2,
                duration=1.0,
                repeat=0,
                auto_reverse=True,
                child=Opacity(opacity=1.0, child=Container(width=24, height=16, child=Text(text=str(i)))),
            )
            for i in range(self.count)
        ]
        return Column(children=self._anims)

    def verify(self) -> Optional[str]:
        active = sum(1 for a in self._anims if a.is_animating)
        return f"active_animations={active}/{self.count}（应全部活跃）"


class EventDispatchScenario(Scenario):
    """S9：事件分发 —— 深树中的鼠标移动/点击（三阶段分发 + 命中测试成本）。"""

    def __init__(self, depth: int = 10, leaves: int = 20):
        super().__init__()
        self.depth = depth
        self.leaves = leaves
        self.name = "S9_event_deep"
        self.description = f"事件分发：{depth} 层嵌套 + {leaves} 个按钮，逐帧注入鼠标事件"

    def build(self) -> Component:
        node: Component = Row(children=[Button(text=f"b{i}") for i in range(self.leaves)])
        for _ in range(self.depth):
            node = Container(child=node, padding=4)
        return node

    def mutate(self, frame: int) -> None:
        x = 60 + (frame * 7) % 400
        y = 30 + (frame * 11) % 200
        self._runner.dispatch_mouse(EventType.MOUSE_MOVE, x, y)
        if frame % 5 == 0:
            self._runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
            self._runner.dispatch_mouse(EventType.MOUSE_UP, x, y)


class TextMeasureScenario(Scenario):
    """S10：文本测量冷启动 —— 首次布局需要测量 500 段不同文本。

    冷启动只发生在第一帧，插桩 pass 无法复现，故关闭计数采集。
    """

    track_counts = False

    def __init__(self, count: int = 500):
        super().__init__()
        self.count = count
        self.name = f"S10_text_cold_{count}"
        self.description = f"文本测量冷启动：{count} 段不同文本首次布局"
        self.default_warmup = 0
        self.default_frames = 30

    def build(self) -> Component:
        return Column(children=[Text(text=f"文本测量样本 {i} — ABCdef {i * 7} 中文混排") for i in range(self.count)])


# ==================== S11 / S12：浮层专项（O0.2 基线，O7.2 扩展） ====================


class OverlayToggleScenario(Scenario):
    """S11：浮层开关 —— N 个浮层轮换显示（每次 hide 当前 + show 下一个）。

    浮层由 ``Window.show_overlay`` 采用到独立视觉层；出栈只隐藏、层与实例保留，
    因此每帧测量的是「隐藏 + 复用已有层显示」的成本，以及保留层不参与布局/命中
    的开销（隐藏层 ``visible=False`` 时布局/绘制跳过）。
    """

    def __init__(self, count: int = 100):
        super().__init__()
        self.count = count
        self.name = f"S11_overlay_toggle_{count}"
        self.description = f"浮层开关：{count} 个浮层轮换显示（每帧 hide+show）"
        self._panels: List[Component] = []
        self._window: Any = None
        self._active = 0

    def build(self) -> Component:
        return Column(children=[Text(text="overlay toggle base content")])

    def bind(self, runner: Any) -> None:
        super().bind(runner)
        window = runner.window
        self._window = window
        self._panels = [
            Container(width=120, height=80, child=Text(text=f"overlay panel {i}"))
            for i in range(self.count)
        ]
        window.show_overlay(self._panels[0], layer="tooltip")
        self._active = 0

    def mutate(self, frame: int) -> None:
        if self._window is None or len(self._panels) < 2:
            return
        next_index = (self._active + 1) % len(self._panels)
        self._window.overlay_host.release(self._panels[self._active])
        self._window.show_overlay(self._panels[next_index], layer="tooltip")
        self._active = next_index

    def verify(self) -> Optional[str]:
        visible = sum(1 for panel in self._panels if panel.visible)
        return f"visible_overlays={visible}/{self.count}（应为 1，其余为保留隐藏层）"


class MessageBurstScenario(Scenario):
    """S12：消息突发 —— 一帧内 100 条消息，之后逐帧关闭（条目组件增删成本）。

    对齐「服务突发」负载：Message 组件等价于 O3.2 服务创建条目视图，
    条目进入组件树、每帧关闭一条触发动画与布局。
    """

    def __init__(self, count: int = 100):
        super().__init__()
        self.count = count
        self.name = f"S12_message_burst_{count}"
        self.description = f"消息突发：一帧内 {count} 条消息，之后逐帧关闭"
        self.default_frames = 120
        self.default_warmup = 5
        self._message: Any = None
        self._items: List[Any] = []

    def build(self) -> Component:
        from lyncui.ui import Message

        self._message = Message()
        return Column(children=[Text(text="message burst base content"), self._message])

    def mutate(self, frame: int) -> None:
        if self._message is None:
            return
        if frame == 0:
            from lyncui.ui import MessageItem

            self._items = [
                MessageItem(f"突发消息 {i}", duration=10_000_000)
                for i in range(self.count)
            ]
            for item in self._items:
                self._message.append_item(item)
            return
        if 1 <= frame <= len(self._items):
            self._message.remove_item(self._items[frame - 1])

    def verify(self) -> Optional[str]:
        active = len(self._message.items) if self._message is not None else -1
        return f"items={active}（全部关闭后应为 0）"


# ==================== S13 / S14 / S15：O7.2 浮层专项扩展 ====================


class OverlayBurstScenario(Scenario):
    """S13：浮层突发 —— 一帧内 adopt 100 个浮层，下一帧全部 release，循环。

    测量宿主 adopt/release 的批量成本（挂载、层内子序、视觉组声明），
    以及释放后保留隐藏层的开销。
    """

    def __init__(self, count: int = 100):
        super().__init__()
        self.count = count
        self.name = f"S13_overlay_burst_{count}"
        self.description = f"浮层突发：一帧 adopt {count} 个，下一帧全部 release"
        self.default_frames = 120
        self.default_warmup = 5
        self._panels: List[Component] = []
        self._window: Any = None
        self._active = False

    def build(self) -> Component:
        return Column(children=[Text(text="overlay burst base content")])

    def bind(self, runner: Any) -> None:
        super().bind(runner)
        self._window = runner.window
        self._panels = [
            Container(width=80, height=60, child=Text(text=f"burst {i}"))
            for i in range(self.count)
        ]

    def mutate(self, frame: int) -> None:
        if self._window is None:
            return
        host = self._window.overlay_host
        if self._active:
            for panel in self._panels:
                host.release(panel)
        else:
            for panel in self._panels:
                self._window.show_overlay(panel, layer="tooltip")
        self._active = not self._active

    def verify(self) -> Optional[str]:
        active = len(self._window.overlays) if self._window is not None else -1
        return f"active_overlays={active}（每帧应为 0 或 {self.count}）"


class NestedHostDepthScenario(Scenario):
    """S14：嵌套宿主 —— 5 层 OverlayHost，每帧 toggle 最内层浮层。

    验证嵌套宿主的 adopt/release 与 z 序作用域成本；内层浮层只在内层
    host 范围布局/命中。
    """

    def __init__(self, depth: int = 5):
        super().__init__()
        self.depth = depth
        self.name = f"S14_nested_host_{depth}"
        self.description = f"嵌套宿主：{depth} 层 OverlayHost，内层浮层 toggle"
        self.default_frames = 120
        self._deep_host: Any = None
        self._hosts: List[Any] = []
        self._panel: Optional[Component] = None
        self._visible = False

    def build(self) -> Component:
        inner: Component = OverlayHost(layers=["tooltip"])
        self._hosts.append(inner)
        node = SizedBox(width=340, height=260, child=inner)
        for _ in range(self.depth - 1):
            host = OverlayHost(layers=["tooltip"])
            self._hosts.append(host)
            host.add_child(node)
            node = SizedBox(width=380, height=300, child=host)
        self._deep_host = self._hosts[0]
        return Column(children=[node])

    def bind(self, runner: Any) -> None:
        super().bind(runner)
        self._panel = Container(width=120, height=80, child=Text(text="nested overlay"))
        self._deep_host.adopt(self._panel, layer="tooltip")

    def mutate(self, frame: int) -> None:
        if self._panel is None:
            return
        if self._visible:
            self._deep_host.release(self._panel)
        else:
            self._deep_host.adopt(self._panel, layer="tooltip")
        self._visible = not self._visible

    def verify(self) -> Optional[str]:
        adopted = (
            self._deep_host.layer_for(self._panel) is not None
            if self._panel is not None
            else False
        )
        return f"hosts={len(self._hosts)}, deepest_adopted={adopted}"


class AnchoredScrollScenario(Scenario):
    """S15：锚定浮层滚动跟随 —— ListView 每帧滚动，锚定 popover 重新解析位置。"""

    def __init__(self, rows: int = 200):
        super().__init__()
        self.rows = rows
        self.name = f"S15_anchored_scroll_{rows}"
        self.description = f"锚定浮层：{rows} 行列表每帧滚动，popover 跟随锚点"
        self.default_frames = 120
        self._anchor: Optional[Component] = None
        self._panel: Optional[Component] = None
        self._window: Any = None

    def build(self) -> Component:
        items = [Text(text=f"row {i}") for i in range(self.rows)]
        self._anchor = items[min(60, len(items) - 1)]
        listing = ListView(padding=8, child=Column(children=items))
        return SizedBox(width=640, height=720, child=listing)

    def bind(self, runner: Any) -> None:
        super().bind(runner)
        self._window = runner.window
        self._panel = Container(width=200, height=56, child=Text(text="anchored popover"))
        self._window.show_overlay(
            self._panel,
            layer="popover",
            placement=OverlayPlacement(
                anchor=self._anchor,
                preferred_side="bottom",
                offset=(0.0, 4.0),
            ),
        )

    def mutate(self, frame: int) -> None:
        # 列表右侧注入滚轮（避开锚定面板），触发列表滚动 + 锚点位置变化
        self._runner.dispatch_mouse(
            EventType.MOUSE_WHEEL, 600, 680, wheel_delta=-120
        )

    def verify(self) -> Optional[str]:
        if self._window is None or self._panel is None:
            return "missing window/panel"
        layer = self._window.overlay_host.layer_for(self._panel)
        side = getattr(layer, "resolved_side", None) if layer is not None else None
        return f"panel_adopted={layer is not None}, resolved_side={side}"


# ==================== 注册表 ====================


def _registry() -> Dict[str, Callable[[], Scenario]]:
    return {
        "S1_flat_100": lambda: FlatTreeScenario(100),
        "S1_flat_500": lambda: FlatTreeScenario(500),
        "S1_flat_1000": lambda: FlatTreeScenario(1000),
        "S2_deep_20": lambda: DeepNestScenario(20),
        "S3_layout_churn_500": lambda: LayoutChurnScenario(500),
        "S4_repaint_only_500": lambda: RepaintOnlyScenario(500),
        "S5_list_1k_plain": lambda: ListScrollScenario(1000, virtual=False),
        "S5_list_10k_virtual": lambda: ListScrollScenario(10000, virtual=True),
        "S6_grid_10k_virtual": lambda: GridScrollScenario(10000, virtual=True),
        "S7_virtual_table_100k": lambda: VirtualTableScenario(100000),
        "S8_anim_10": lambda: AnimationScenario(10),
        "S8_anim_100": lambda: AnimationScenario(100),
        "S9_event_deep": lambda: EventDispatchScenario(),
        "S10_text_cold_500": lambda: TextMeasureScenario(500),
        "S11_overlay_toggle_50": lambda: OverlayToggleScenario(50),
        "S11_overlay_toggle_100": lambda: OverlayToggleScenario(100),
        "S12_message_burst_100": lambda: MessageBurstScenario(100),
        "S13_overlay_burst_100": lambda: OverlayBurstScenario(100),
        "S14_nested_host_5": lambda: NestedHostDepthScenario(5),
        "S15_anchored_scroll_200": lambda: AnchoredScrollScenario(200),
    }


SCENARIO_FACTORIES: Dict[str, Callable[[], Scenario]] = _registry()


def list_scenario_names() -> List[str]:
    return list(SCENARIO_FACTORIES.keys())


def create_scenario(name: str) -> Scenario:
    if name not in SCENARIO_FACTORIES:
        raise KeyError(f"未知场景 '{name}'；可用场景：{', '.join(list_scenario_names())}")
    return SCENARIO_FACTORIES[name]()
