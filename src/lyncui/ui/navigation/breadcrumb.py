"""
Breadcrumb 面包屑导航组件
显示当前页面的路径层级（组合式架构）
"""

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from ...core import Rect
from ...core.events import EventType
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, dispatch_click
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import breadcrumb_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from ..display import Text
from ..layouts import Container, Row

#: 折叠省略符（antd Breadcrumb 折叠中间项显示 "..."）
_ELLIPSIS_TEXT = "..."


@dataclass
class BreadcrumbItem:
    """面包屑项（``title`` 为显示文本，``path`` 为应用路由标识）。"""

    title: str
    path: Optional[str] = None


class _BreadcrumbLink(FocusableMixin, Container):
    """可点击面包屑链接项（F-NAV-12）。

    颜色对齐 antd（F-NAV-22）：默认 ``text_secondary``，悬停转 ``text``；
    - 悬停：文字色切换 + 手型光标；
    - 键盘：可聚焦（FocusManager），Enter / Space 与鼠标点击等价（原生 MOUSE_CLICK
      复用既有点击回调链）；
    - 焦点像素：统一 focus-visible 焦点环（绘制期属性，不改布局）；
    - 命中：视觉矩形外扩到 ≥24 高（AGENTS §18，视觉不变、不挤压布局）。
    """

    def __init__(
        self,
        title: str,
        on_click: Callable,
        *,
        font_size: int,
        **kwargs,
    ):
        tokens = resolve_component_tokens("Breadcrumb")
        self._hovered = False
        self._label = Text(
            text=title,
            font_size=font_size,
            color=tokens["link"],
        )
        super().__init__(child=self._label, on_click=on_click, **kwargs)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        # FocusableMixin 的焦点监听注册在捕获阶段（FocusManager 以 AT_TARGET 派发时
        # 不会触发），这里用目标阶段监听保证焦点环失效（F-NAV-12）。
        self.on(EventType.FOCUS_IN, self._on_focus_repaint)
        self.on(EventType.FOCUS_OUT, self._on_focus_repaint)
        self._init_focusable()

    def _on_focus_repaint(self, event=None) -> None:
        self.request_repaint()

    def _handle_mouse_enter(self, event=None):
        if self._hovered:
            return
        self._hovered = True
        # antd Breadcrumb 链接 hover：colorText（F-NAV-22）
        self._label.color = resolve_component_tokens("Breadcrumb")["link_hover"]
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event=None):
        if not self._hovered:
            return
        self._hovered = False
        self._label.color = resolve_component_tokens("Breadcrumb")["link"]
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_key_down(self, event) -> None:
        """键盘激活：Enter / Space 与鼠标点击等价。"""
        if event.target is not self or not self.is_focused():
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        if key.key_name in ("Enter", "Space"):
            dispatch_click(self)
            event.stop_propagation()

    def render(self, context):
        super().render(context)
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=float(resolve_component_tokens("Breadcrumb")["border_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def find_component_at(self, x: float, y: float):
        """命中矩形外扩到 ≥24（垂直方向），负局部坐标不做 int 截断。"""
        if not self.visible:
            return None
        hit = expand_hit_rect(0, 0, self.width, self.height)
        if not contains_hit(hit, x, y):
            return None
        return self


class _BreadcrumbEllipsis(Container):
    """折叠省略项（``...``，F-NAV-22）：点击展开全部路径。

    与 :class:`_BreadcrumbLink` 同样使用 ``_hit_area`` 把命中外扩到 ≥24，
    视觉尺寸不变、不参与布局挤压。
    """

    def __init__(self, on_click: Callable, *, font_size: int):
        tokens = resolve_component_tokens("Breadcrumb")
        self._hovered = False
        self._label = Text(
            text=_ELLIPSIS_TEXT,
            font_size=font_size,
            color=tokens["link"],
        )
        super().__init__(child=self._label, on_click=on_click)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)

    def _handle_mouse_enter(self, event=None):
        if self._hovered:
            return
        self._hovered = True
        self._label.color = resolve_component_tokens("Breadcrumb")["link_hover"]
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event=None):
        if not self._hovered:
            return
        self._hovered = False
        self._label.color = resolve_component_tokens("Breadcrumb")["link"]
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def find_component_at(self, x: float, y: float):
        """命中矩形外扩到 ≥24（垂直方向），负局部坐标不做 int 截断。"""
        if not self.visible:
            return None
        hit = expand_hit_rect(0, 0, self.width, self.height)
        if not contains_hit(hit, x, y):
            return None
        return self


class Breadcrumb(Component):
    """
    面包屑导航组件

    组合式架构：
    Breadcrumb
    └── _root (Row)
        ├── 链接 / 末项文本
        ├── 分隔符（左右留白走 ``separator_margin_x``）
        └── 折叠省略项（窄宽度下显示 ``...``，可点击展开，F-NAV-22）

    特性：
    - 支持自定义分隔符
    - 支持点击导航
    - 长路径按可用宽度折叠中间项（保留首项 + 省略符 + 末项）
    - 支持自定义项目

    用法：
        Breadcrumb(items=[
            BreadcrumbItem("首页", "/home"),
            BreadcrumbItem("用户管理", "/users"),
            BreadcrumbItem("用户详情"),
        ])

    """

    @property
    def items(self) -> List["BreadcrumbItem"]:
        return self._items

    @items.setter
    def items(self, value):
        self._items = value or []
        self._rebuild()

    @property
    def on_click(self):
        """点击可导航项回调（接收 item 与原生 Event）。"""
        return self._on_item_click

    @on_click.setter
    def on_click(self, value):
        self._on_item_click = value

    @property
    def separator(self) -> str:
        return self._separator

    @separator.setter
    def separator(self, value: str):
        self._separator = value
        self._rebuild()

    def __init__(
        self,
        items: Optional[List[BreadcrumbItem]] = None,
        separator: str = "/",
        on_click: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            items: 面包屑项列表（None 表示空列表）
            separator: 分隔符字符串
            on_click: 点击可导航项回调，接收 (item, event)
            **kwargs: 基类 Component 参数
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）；_items/_separator/_root 为手写 property 的存储字段，
        # super 后、_rebuild（同时依赖三者）使用前初始化
        self._items = items or []
        self._separator = separator
        self._root: Optional[Row] = None
        #: 可点击链接项（焦点注册 / 扩展命中按该列表判定；不含折叠省略项）
        self._links: List[_BreadcrumbLink] = []
        #: 折叠省略项（``...``）；仅在 >=3 项时创建
        self._ellipsis_nodes: List[Component] = []
        #: 逐项 / 分隔符节点（折叠状态只切可见性，不重建树）
        self._item_nodes: List[Component] = []
        self._sep_nodes: List[Component] = []
        #: 用户点击省略符后展开全部路径（下一次 items / 主题重建时复位）
        self._expanded = False
        #: 当前是否处于折叠态（仅用于状态判断 / 测试断言）
        self._folded = False
        self._on_item_click = on_click
        # Breadcrumb 的 on_click 是条目回调，不参与基类便捷事件转发
        self._event_callbacks.pop(EventType.MOUSE_CLICK, None)

        # 初次重建（_items/_separator/_root 已就绪）
        self._rebuild()

    # ==================== 构建 / 折叠 ====================

    def _make_separator(self, font_size: int) -> Container:
        """分隔符节点：文字用组件 token ``separator``，左右留白走 ``separator_margin_x``。"""
        margin_x = int(breadcrumb_metrics()["separator_margin_x"])
        return Container(
            child=Text(
                text=self._separator,
                font_size=font_size,
                color=resolve_component_tokens("Breadcrumb")["separator"],
            ),
            padding=(margin_x, 0, margin_x, 0),
        )

    def _rebuild(self):
        tokens = resolve_component_tokens("Breadcrumb")
        font_size = int(tokens["font_size"])

        row_children: List[Component] = []
        links: List[_BreadcrumbLink] = []
        item_nodes: List[Component] = []
        sep_nodes: List[Component] = []
        ellipsis_nodes: List[Component] = []

        for i, item in enumerate(self._items):
            is_last = i == len(self._items) - 1

            if is_last or not item.path:
                # antd：末项 / 不可导航项用 colorText
                item_node: Component = Text(
                    text=item.title,
                    font_size=font_size,
                    color=tokens["last"],
                )
            else:
                item_node = _BreadcrumbLink(
                    item.title,
                    on_click=lambda event, it=item: self._handle_item_click(it, event),
                    font_size=font_size,
                )
                links.append(item_node)
            row_children.append(item_node)
            item_nodes.append(item_node)

            if not is_last:
                sep_node = self._make_separator(font_size)
                row_children.append(sep_node)
                sep_nodes.append(sep_node)

        # 折叠省略组：插在首项分隔符之后（folded 可见顺序 = 首项 / ... / 末项），
        # 默认隐藏；展开时整体隐藏、逐项恢复（F-NAV-22）。
        if len(self._items) >= 3:
            left_sep = self._make_separator(font_size)
            ellipsis = _BreadcrumbEllipsis(
                self._toggle_expanded,
                font_size=font_size,
            )
            right_sep = self._make_separator(font_size)
            ellipsis_nodes = [left_sep, ellipsis, right_sep]
            for node in ellipsis_nodes:
                node.visible = False
            # row_children = [item0, sep0, ...] → 插到索引 2（item0 的分隔符之后）
            row_children[2:2] = ellipsis_nodes

        old_root = self._root
        new_root = Row(children=row_children, spacing=0, padding=0)
        self._links = links
        self._item_nodes = item_nodes
        self._sep_nodes = sep_nodes
        self._ellipsis_nodes = ellipsis_nodes
        self._expanded = False
        self._folded = False
        if old_root is not None and old_root in self._children:
            # 运行期重建：旧 root 走卸载（on_unmount / 绑定清理），新 root 立即挂载
            self.replace_child(old_root, new_root)
        else:
            self.add_child(new_root)
        self._root = new_root

        if self.is_mounted:
            self.request_layout()

    def _handle_item_click(self, item: BreadcrumbItem, event):
        if self._on_item_click is not None:
            self._on_item_click(item, event)
        event.stop_propagation()

    def _toggle_expanded(self, event=None) -> None:
        """点击 ``...``：展开全部路径（再次折叠走 items / 主题重建复位）。"""
        if self._expanded:
            return
        self._expanded = True
        self.request_layout()

    def _natural_width(self) -> float:
        """未折叠时全部节点（含分隔符）的自然宽度。"""
        total = 0.0
        for node in self._item_nodes:
            total += float(node.get_preferred_size()[0])
        for node in self._sep_nodes:
            total += float(node.get_preferred_size()[0])
        return total

    def _set_nodes_visible(self, nodes: List[Component], visible: bool) -> None:
        for node in nodes:
            if node.visible != visible:
                node.visible = visible

    def _apply_fold(self, constraints: BoxConstraints) -> None:
        """按可用宽度决定是否折叠中间项（只切可见性，不重建树）。

        - 宽度无界 / 用户已展开 / 全部放得下：全部可见；
        - 否则保留首项 + ``...`` (+ 末项)，中间项与分隔符隐藏。
        """
        if len(self._ellipsis_nodes) == 0:
            return
        available = constraints.max_width
        fold = (
            not self._expanded
            and available != float("inf")
            and self._natural_width() > available
        )
        if not fold:
            self._set_nodes_visible(self._item_nodes, True)
            self._set_nodes_visible(self._sep_nodes, True)
            self._set_nodes_visible(self._ellipsis_nodes, False)
            self._folded = False
            return

        left_sep, ellipsis, right_sep = self._ellipsis_nodes
        first_w = float(self._item_nodes[0].get_preferred_size()[0])
        last_w = float(self._item_nodes[-1].get_preferred_size()[0])
        left_w = float(left_sep.get_preferred_size()[0])
        ellipsis_w = float(ellipsis.get_preferred_size()[0])
        right_w = float(right_sep.get_preferred_size()[0])
        head_w = first_w + left_w + ellipsis_w
        keep_last = head_w + right_w + last_w <= available
        # 极窄时先去掉省略符左侧分隔符，保证「首项 + ...」提示本身不越界
        show_left_sep = keep_last or head_w <= available

        self._set_nodes_visible(self._item_nodes, False)
        self._set_nodes_visible(self._sep_nodes, False)
        self._set_nodes_visible(self._ellipsis_nodes, False)
        self._item_nodes[0].visible = True
        left_sep.visible = show_left_sep
        ellipsis.visible = True
        if keep_last:
            self._item_nodes[-1].visible = True
            right_sep.visible = True
        self._folded = True

    def on_mount(self):
        """挂载时注册主题监听：子 Text 的颜色是构建时快照。"""
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        self._rebuild()

    def get_preferred_size(self) -> Tuple[float, float]:
        line_h = float(breadcrumb_metrics()["line_height"])
        if self._root is None:
            return (0.0, line_h)
        # 宽度按内容测量而不是固定 300：窄约束下容器按固定值预留会压邻组件
        width, height = self._root.get_preferred_size()
        return (float(width), max(float(height), line_h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._root:
            self.width = 0
            self.height = 0
            return (0, 0)

        # 行高 token（原 ``font_size_base + 4`` 字面量 18，F-NAV-22）：作为最小行高
        # 下传，既保留 antd 面色带高度，又不改变子文本的实测高度（命中语义不变）
        line_h = float(breadcrumb_metrics()["line_height"])
        self._apply_fold(constraints)

        min_height = max(constraints.min_height, line_h)
        if constraints.max_height != float("inf"):
            min_height = min(min_height, constraints.max_height)
        root_constraints = BoxConstraints(
            constraints.min_width,
            constraints.max_width,
            min_height,
            constraints.max_height,
        )
        w, h = self._root.layout(root_constraints)
        self._root.set_bounds_internal(0, 0, w, h)
        self.width = w
        self.height = h
        return (w, h)

    def render(self, context):
        if not self._root:
            return
        self._root.paint(context)

    def find_component_at(self, x, y):
        if not self.visible or not self._root:
            return None
        if 0 <= x <= self.width and 0 <= y <= self.height:
            result = self._root.find_component_at(x, y)
            if result is not None:
                return result
        # 链接 / 省略符命中区 ≥24 高（AGENTS §18）：越过布局矩形 / Row 的 contains
        # 守卫，按节点的视觉矩形外扩后判定；只扩大命中，不改变视觉与布局。
        hit_nodes: List[Component] = list(self._links)
        if self._ellipsis_nodes:
            hit_nodes.append(self._ellipsis_nodes[1])
        for node in hit_nodes:
            if not node.visible:
                continue
            hit = expand_hit_rect(node.offset_x, node.offset_y, node.width, node.height)
            if contains_hit(hit, x, y):
                return node
        return None

    @property
    def is_mounted(self) -> bool:
        """只读转发基类挂载标志（不可写：挂载状态只应由生命周期系统管理）"""
        return getattr(self, "_is_mounted", False)
