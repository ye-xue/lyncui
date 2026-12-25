"""
Menu 菜单组件
为页面和功能提供导航的菜单
"""

from typing import Callable, Dict, List, Optional, Set, Tuple, Union

from ...core import Color, Font, Rect
from ...core.animation import (
    Animation,
    AnimationController,
    CurvedAnimation,
    Tween,
)
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._glyph_cache import paint_glyph_cached
from .._metrics import menu_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from ..display.icons import Down, Right
from ..enums import MenuMode, MenuTriggerAction
from ..motion import (
    MotionValue,
    dispose_motion_values,
    lerp_color,
    motion_curve,
    motion_duration,
    revive_motion_values,
    should_animate,
)
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._menu_items import POPUP_GAP as _POPUP_GAP
from ._menu_items import WINDOW_MARGIN as _WINDOW_MARGIN
from ._menu_items import MenuItem, ellipsize_text, is_danger_item, is_divider_item, menu_text_width, render_menu_icon
from ._menu_panel import MenuPanel, MenuPanelController, menu_panel_content_height, vertical_fit

#: 水平菜单溢出的合成子菜单 key（内部项，不进入 open_keys / on_open_change）
_OVERFLOW_KEY = "__menu_overflow__"

#: inline 动画缓动后的 tween 条目：(controller, tween, listener)
_InlineMotion = Tuple[AnimationController, Animation, Callable[[], None]]


class Menu(FocusableMixin, Component):
    """
    菜单组件（对齐 antd Menu items API 的核心子集）

    特性：
    - 三种模式：``horizontal``（顶级项横排，子菜单浮层）、``vertical``（纵向列表，
      子菜单右侧浮层，antd 默认模式）与 ``inline``（纵向内联展开）
    - ``inline_collapsed``：收起为图标栏，子菜单改为右侧浮层（antd vertical 语义）
    - 浮层子菜单：多级级联、悬停/点击切换、外点关闭、退场动画；
      内容超过可用高度时**面板内滚动**（antd max-height + overflow-y），
      级联面板按 hover 行 start/end 对齐（rightTop / rightBottom）
    - 弹层表面 = colorBgElevated + 1px 描边（不绘制投影：长列表弹层每帧的
      多趟阴影填充开销明显，描边即可区分层级）
    - inline 子菜单展开/收起为 antd motion-collapse 语义：展开时一次性布局预留
      最终高度、绘制期 clip + opacity 揭示；收起时绘制期裁剪并把下方行上移，
      收尾一次性收缩布局；箭头按进度绘制期旋转（动画帧不 request_layout）
    - 水平栏放不下的顶级项自动收进 ``…`` 合成子菜单（antd overflowedIndicator）
    - 长标签按可用宽度省略（``…``）：inline 受菜单宽度限制，弹层受
      ``menu_metrics()["popup_max_width"]``（默认 360）限制，且不与快捷键 / 箭头列重叠
    - danger 项（``MenuItem(danger=True)``）在 inline / 水平栏 / 弹层统一使用 error 色
    - ``disabled``：Menu 级禁用交互；``MenuItem.disabled`` 禁用单项
    - 选中：``selected_keys``（``multiple=True`` 多选，``selectable=False`` 仅点击不选中）；
      ``default_selected_keys`` / ``default_open_keys`` 提供初始值
    - 回调：``on_select`` / ``on_deselect`` / ``on_click`` / ``on_title_click`` /
      ``on_open_change``，载荷为 info 字典（key / item / key_path / event / domEvent）
    - 触发与延迟：``trigger_submenu_action``（hover / click）、
      ``submenu_open_delay`` / ``submenu_close_delay``（秒）
    - ``inline_indent``：inline 模式每级缩进覆盖
    - 数据：仅 ``items=[MenuItem(...)]`` 一种树形入口；字典列表可经
      ``MenuItem.from_list`` / ``MenuItem.from_dict`` 转换

    用法：
        Menu(
            items=[
                MenuItem("home", "首页", icon="🏠"),
                MenuItem("user", "用户管理", children=[
                    MenuItem("user-list", "用户列表"),
                    MenuItem("user-role", "角色管理"),
                ]),
                MenuItem("delete", "删除", danger=True),
            ],
            mode=MenuMode.INLINE,
            on_select=lambda info: print(info["key"], info["key_path"]),
        )

    说明：
    - 0.11 起不再支持 ``Menu`` 嵌套 ``Menu``（组件树）；数据统一用 ``MenuItem`` 树。
      ``items`` 是唯一声明式入口；运行期赋值 ``data=``（字典列表）会经
      ``MenuItem.from_list`` 转换
    - 未实现 antd 的 ``type='group'`` 分组项、每菜单 dark theme、``expandIcon`` 自定义、
      ``title`` Tooltip；键盘导航在浮层打开期间生效（不依赖组件焦点，
      焦点在其他输入组件时不劫持方向键）
    """

    # ── 声明式属性（reactive_attr）──
    # mode / inline_collapsed 保留手写 property：切换时需关闭已打开的面板并清理 hover
    # selected_keys/open_keys 保留手写 property：单选取限制 / 稳定 key 校验 / 用户通知
    _selected_keys: List[str]
    _open_keys: List[str]
    _collapsed_width: float
    _mode: MenuMode
    _inline_collapsed: bool
    _popup_open: bool
    _hovered_key: Optional[str]
    _overflowed_indicator: str
    _overflow_item: Optional[MenuItem]
    _selectable: bool
    _multiple: bool
    _trigger_submenu_action: MenuTriggerAction
    _submenu_open_delay: float
    _submenu_close_delay: float
    _inline_indent: Optional[float]
    _pending_open_timer_id: Optional[int]
    _pending_open_item: Optional[MenuItem]
    _inline_motions: Dict[str, _InlineMotion]
    _inline_closing: Set[str]
    #: 键盘焦点所在菜单项 key（roving focus；None 表示未同步）
    _focus_key: Optional[str]

    @property
    def mode(self) -> MenuMode:
        return self._mode

    @mode.setter
    def mode(self, value):
        converted = self.convert_enum(value, MenuMode)
        if self._mode == converted:
            return
        self._mode = converted
        self._close_popup()
        self._cancel_pending_open()
        self._cancel_inline_motions()
        self._hovered_key = None
        self.request_layout()

    @property
    def inline_collapsed(self) -> bool:
        return self._inline_collapsed

    @inline_collapsed.setter
    def inline_collapsed(self, value: bool):
        collapsed = bool(value)
        if self._inline_collapsed == collapsed:
            return
        self._inline_collapsed = collapsed
        self._close_popup()
        self._cancel_pending_open()
        self._cancel_inline_motions()
        self._hovered_key = None
        self.request_layout()

    @property
    def selected_keys(self) -> List[str]:
        """选中 key 列表（最多 1 项）。"""
        return list(self._selected_keys)

    @selected_keys.setter
    def selected_keys(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        if len(keys) > 1 and not self._multiple:
            raise ValueError("Menu.selected_keys 最多只能包含 1 个 key（multiple=True 可多选）")
        known = {item.key for item in self._all_items(self._items)}
        unknown = [key for key in keys if key not in known]
        if unknown:
            raise ValueError(f"Menu.selected_keys 包含未知 key: {unknown}")
        self._selected_keys = keys
        self.request_repaint()

    @property
    def open_keys(self) -> List[str]:
        """展开的子菜单 key 列表。"""
        return list(self._open_keys)

    @open_keys.setter
    def open_keys(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        known = {item.key for item in self._all_items(self._items)}
        unknown = [key for key in keys if key not in known]
        if unknown:
            raise ValueError(f"Menu.open_keys 包含未知 key: {unknown}")
        if getattr(self, "_inline_motions", None):
            self._cancel_inline_motions()
        self._open_keys = keys
        self.request_layout()

    @property
    def on_select(self):
        return self._on_select

    @on_select.setter
    def on_select(self, value):
        self._on_select = value

    @property
    def on_open_change(self):
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value):
        self._on_open_change = value

    @property
    def on_deselect(self):
        """取消选中回调（单选模式下点击已选项时触发，antd onDeselect 语义）。"""
        return self._on_deselect

    @on_deselect.setter
    def on_deselect(self, value):
        self._on_deselect = value

    @property
    def on_click(self):
        """菜单项点击回调（任意可点击项，含 selectable=False 时；antd onClick）。"""
        return self._on_click

    @on_click.setter
    def on_click(self, value):
        self._on_click = value

    @property
    def on_title_click(self):
        """子菜单标题点击回调（antd onTitleClick）。"""
        return self._on_title_click

    @on_title_click.setter
    def on_title_click(self, value):
        self._on_title_click = value

    @property
    def selectable(self) -> bool:
        return self._selectable

    @selectable.setter
    def selectable(self, value: bool):
        selectable = bool(value)
        if self._selectable == selectable:
            return
        self._selectable = selectable
        self.request_repaint()

    @property
    def multiple(self) -> bool:
        return self._multiple

    @multiple.setter
    def multiple(self, value: bool):
        multiple = bool(value)
        if self._multiple == multiple:
            return
        self._multiple = multiple
        if not multiple and len(self._selected_keys) > 1:
            self._selected_keys = self._selected_keys[:1]
        self.request_repaint()

    @property
    def trigger_submenu_action(self) -> MenuTriggerAction:
        return self._trigger_submenu_action

    @trigger_submenu_action.setter
    def trigger_submenu_action(self, value):
        action = self.convert_enum(value, MenuTriggerAction)
        if self._trigger_submenu_action == action:
            return
        self._trigger_submenu_action = action
        self.request_repaint()

    @property
    def submenu_open_delay(self) -> float:
        """子菜单浮层打开延迟（秒；antd subMenuOpenDelay）。"""
        return self._submenu_open_delay

    @submenu_open_delay.setter
    def submenu_open_delay(self, value: float):
        delay = max(0.0, float(value))
        if self._submenu_open_delay == delay:
            return
        self._submenu_open_delay = delay

    @property
    def submenu_close_delay(self) -> float:
        """鼠标移出后关闭子菜单浮层的延迟（秒；antd subMenuCloseDelay）。"""
        return self._submenu_close_delay

    @submenu_close_delay.setter
    def submenu_close_delay(self, value: float):
        delay = max(0.0, float(value))
        if self._submenu_close_delay == delay:
            return
        self._submenu_close_delay = delay

    @property
    def inline_indent(self) -> Optional[float]:
        """inline 模式每级缩进（antd inlineIndent）；None = 使用 menu metrics。"""
        return self._inline_indent

    @inline_indent.setter
    def inline_indent(self, value: Optional[float]):
        indent = None if value is None else max(0.0, float(value))
        if self._inline_indent == indent:
            return
        self._inline_indent = indent
        self.request_layout()

    @property
    def collapsed_width(self) -> float:
        """收起后的宽度（antd ``collapsedWidth = controlHeightLG × 2`` = 80）。"""
        return self._collapsed_width

    @collapsed_width.setter
    def collapsed_width(self, value: float):
        self._collapsed_width = float(value)
        self.request_layout()

    def _all_items(self, items: Optional[List[MenuItem]] = None, depth: int = 0, path: Tuple[str, ...] = ()) -> List[MenuItem]:
        result = []
        for item in items or []:
            result.append(item)
            if item.children:
                result.extend(self._all_items(item.children, depth + 1))
        return result

    @property
    def active_key(self) -> str:
        """兼容只读查询：当前选中 key 或空串。"""
        return self._selected_keys[0] if self._selected_keys else ""

    # items/data/show_icon 保留手写 property：
    # setter 含列表归一化（value or []）/ bool() 归一化

    @property
    def items(self):
        return self._items

    @items.setter
    def items(self, value):
        self._items = value or []
        self.request_layout()

    @property
    def data(self):
        return self._items

    @data.setter
    def data(self, value):
        self._items = MenuItem.from_list(value) if value else []
        self.request_layout()

    @property
    def show_icon(self) -> bool:
        return self._show_icon

    @show_icon.setter
    def show_icon(self, value: bool):
        self._show_icon = bool(value)
        self.request_repaint()

    @property
    def overflowed_indicator(self) -> str:
        """水平模式溢出折叠项的指示文本（默认 ``…``，antd overflowedIndicator）。"""
        return self._overflowed_indicator

    @overflowed_indicator.setter
    def overflowed_indicator(self, value: str):
        text = str(value)
        if self._overflowed_indicator == text:
            return
        self._overflowed_indicator = text
        self._overflow_item = None
        self.request_layout()

    @property
    def popup_open(self) -> bool:
        """子菜单浮层是否打开（水平 / 收起模式；只读）"""
        return self._popup_open

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        disabled = bool(value)
        if self._disabled == disabled:
            return
        self._disabled = disabled
        if disabled:
            if getattr(self, "_popup_open", False):
                self._close_popup()
            self._cancel_pending_open()
            if getattr(self, "_inline_motions", None):
                self._cancel_inline_motions()
            self._hovered_key = None
        self.request_repaint()

    def __init__(
        self,
        items: Optional[List[MenuItem]] = None,
        mode: Union[MenuMode, str] = MenuMode.INLINE,
        selected_keys: Optional[List[str]] = None,
        default_selected_keys: Optional[List[str]] = None,
        open_keys: Optional[List[str]] = None,
        default_open_keys: Optional[List[str]] = None,
        inline_collapsed: bool = False,
        collapsed_width: Optional[float] = None,
        show_icon: bool = True,
        overflowed_indicator: str = "…",
        selectable: bool = True,
        multiple: bool = False,
        trigger_submenu_action: Union[MenuTriggerAction, str] = MenuTriggerAction.HOVER,
        submenu_open_delay: float = 0.0,
        submenu_close_delay: float = 0.25,
        inline_indent: Optional[float] = None,
        on_select: Optional[Callable] = None,
        on_deselect: Optional[Callable] = None,
        on_click: Optional[Callable] = None,
        on_title_click: Optional[Callable] = None,
        on_open_change: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            items: MenuItem 列表（仅此一种数据入口；字典用 MenuItem.from_list 转换）
            mode: 菜单模式（horizontal / vertical / inline）
            selected_keys: 选中 key 列表（单选模式最多 1 项；multiple=True 可多选）
            default_selected_keys: 未传 selected_keys 时的初始选中（uncontrolled 习惯）
            open_keys: 展开的子菜单 key 列表
            default_open_keys: 未传 open_keys 时的初始展开
            inline_collapsed: inline 模式是否收起为图标栏（子菜单改右侧浮层，antd vertical）
            collapsed_width: 收起后的宽度（None 取 ``menu_metrics()["collapsed_width"]``，
                antd ``collapsedWidth = controlHeightLG × 2`` = 80）
            show_icon: 是否显示菜单项图标
            overflowed_indicator: 水平模式放不下的项收进该指示文本的子菜单（默认 ``…``）
            selectable: 是否允许选中（False 时 on_select/on_deselect 不触发，on_click 仍触发）
            multiple: 是否允许多选（selected_keys 可包含多项，点击切换选中）
            trigger_submenu_action: 子菜单浮层打开方式（hover / click）
            submenu_open_delay: hover 打开子菜单浮层前的延迟（秒）
            submenu_close_delay: 鼠标移出后关闭浮层的延迟（秒）
            inline_indent: inline 模式每级缩进（None = 使用 menu metrics）
            on_select: 选中回调，接收 info（key / item / selected_keys / key_path / event / domEvent）
            on_deselect: 取消选中回调，接收同结构 info（antd onDeselect）
            on_click: 菜单项点击回调（载荷同 info，任意可点击项；antd onClick）
            on_title_click: 子菜单标题点击回调（antd onTitleClick）
            on_open_change: 展开回调，接收最新 open_keys 列表
            **kwargs: 基类 Component 参数
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._hovered_key = None
        # hover 背景色 0.3s 过渡（antd motionDurationSlow + motionEaseInOut）
        self._hover_motion = MotionValue(
            self, initial=0.0, duration="slow", curve="default"
        )
        self._motion_values = [self._hover_motion]
        # 键盘焦点菜单项 key（roving focus；首次聚焦时对齐选中 / 首个可用项）
        self._focus_key = None
        self._on_select = on_select
        self._on_deselect = on_deselect
        self._on_click = on_click
        self._on_title_click = on_title_click
        self._on_open_change = on_open_change
        self._selected_keys = []
        self._open_keys = []
        self._collapsed_width = float(
            collapsed_width if collapsed_width is not None else menu_metrics()["collapsed_width"]
        )
        self._items = []
        # mode / inline_collapsed 手写 property 依赖字段（先于 setter 赋值）
        self._mode = MenuMode.INLINE
        self._inline_collapsed = False
        # 水平模式弹出子菜单浮层状态
        self._popup_open = False
        self._overlay: Optional[MenuPanelController] = None
        # 水平模式溢出折叠：合成溢出项（保持对象身份稳定）
        self._overflowed_indicator = str(overflowed_indicator)
        self._overflow_item = None
        # P3 行为参数（构造期直接存字段，避免 setter 依赖顺序）
        self._selectable = bool(selectable)
        self._multiple = bool(multiple)
        self._trigger_submenu_action = self.convert_enum(
            trigger_submenu_action, MenuTriggerAction
        )
        self._submenu_open_delay = max(0.0, float(submenu_open_delay))
        self._submenu_close_delay = max(0.0, float(submenu_close_delay))
        self._inline_indent = None if inline_indent is None else max(0.0, float(inline_indent))
        self._pending_open_timer_id = None
        self._pending_open_item = None
        # inline 子菜单展开/收起动画状态
        self._inline_motions = {}
        self._inline_closing = set()

        # property 参数走 setter
        self.show_icon = show_icon
        self.mode = self.convert_enum(mode, MenuMode)
        self.inline_collapsed = inline_collapsed
        if collapsed_width is not None:
            self.collapsed_width = collapsed_width

        seen = set()

        def validate(entries: List[MenuItem]):
            for entry in entries:
                if not entry.key:
                    raise ValueError("MenuItem 必须提供非空 key")
                if entry.key in seen:
                    raise ValueError(f"MenuItem key 重复: {entry.key!r}")
                seen.add(entry.key)
                if entry.children:
                    validate(entry.children)

        validate(items or [])
        self._items = items or []
        initial_selected = selected_keys if selected_keys is not None else default_selected_keys
        initial_open = open_keys if open_keys is not None else default_open_keys
        self.selected_keys = initial_selected or []
        self.open_keys = initial_open or []

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)

        # 焦点：注册 FocusManager + 焦点环（FocusableMixin）；水平条 / inline 行键盘可达
        # （F-NAV-06）；弹层内的键盘导航仍由 MenuPanelController 负责，不在此重复实现。
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_focus_key_down)
        self.on(EventType.FOCUS_IN, self._on_focus_in)
        self.on(EventType.FOCUS_OUT, self._on_focus_out)

    # ==================== 焦点 / 键盘（F-NAV-06） ====================

    def _nav_focus_entries(self) -> List[Tuple[MenuItem, float, float, float, float]]:
        """键盘焦点导航顺序：``(item, x, y, width, height)``（跳过禁用项 / 分割线）。"""
        entries: List[Tuple[MenuItem, float, float, float, float]] = []
        if self.mode == MenuMode.HORIZONTAL:
            item_h = self._get_item_height()
            for item, bx, bw in self._bar_layout_current():
                if item.disabled or self._is_divider_item(item):
                    continue
                entries.append((item, bx, 0.0, bw, item_h))
            return entries
        rows, _blocks, _total = self._layout_inline_rows()
        for item, depth, row_y, _stack in rows:
            if item.disabled or self._is_divider_item(item):
                continue
            entries.append((item, 0.0, row_y, self.width, self._row_height(item, depth)))
        return entries

    def _sync_focus_key(self) -> None:
        """对齐焦点项：无效时优先选中项，其次首个可用项。"""
        entries = self._nav_focus_entries()
        if not entries:
            self._focus_key = None
            return
        keys = [item.key for item, _x, _y, _w, _h in entries]
        if self._focus_key in keys:
            return
        for key in self._selected_keys:
            if key in keys:
                self._focus_key = key
                return
        self._focus_key = keys[0]

    def _focus_entry(self) -> Optional[Tuple[MenuItem, float, float, float, float]]:
        """当前焦点项及其视觉矩形（未聚焦 / 无可用项时返回 None）。"""
        self._sync_focus_key()
        for entry in self._nav_focus_entries():
            if entry[0].key == self._focus_key:
                return entry
        return None

    def _on_focus_in(self, event=None) -> None:
        self._sync_focus_key()
        self.request_repaint()

    def _on_focus_out(self, event=None) -> None:
        self.request_repaint()

    def _move_focus(self, step: int) -> None:
        """在当前可见项中循环移动键盘焦点。"""
        entries = self._nav_focus_entries()
        if not entries:
            return
        keys = [item.key for item, _x, _y, _w, _h in entries]
        self._sync_focus_key()
        if self._focus_key in keys:
            position = keys.index(self._focus_key)
            self._focus_key = keys[(position + step) % len(keys)]
        else:
            self._focus_key = keys[0] if step > 0 else keys[-1]
        self.request_repaint()

    def _parent_key_of(self, target: MenuItem) -> Optional[str]:
        """查找菜单项父级 key（顶级项返回 None）。"""
        def walk(items: List[MenuItem]) -> Optional[str]:
            for item in items:
                for child in item.children or []:
                    if child is target:
                        return item.key
                    found = walk([child])
                    if found is not None:
                        return found
            return None

        return walk(self._items)

    def _focus_first_child(self, item: MenuItem) -> None:
        """把键盘焦点移到第一个可用子项。"""
        for child in item.children or []:
            if not child.disabled and not self._is_divider_item(child):
                self._focus_key = child.key
                self.request_repaint()
                return

    def _focus_open_popup(self, item: MenuItem) -> None:
        """打开子菜单浮层并把面板高亮定位到首项（键盘进入弹层导航）。"""
        self._fire_on_title_click(item)
        self._open_popup(item)
        controller = self._overlay
        if controller is not None and controller.root_panel is not None:
            controller.focus_first(controller.root_panel)
        self.request_repaint()

    def _focus_expand(self, item: MenuItem) -> None:
        """→：inline 展开（展开后进入子项）/ 浮层模式打开子菜单。"""
        if not item.children:
            return
        if self.mode == MenuMode.INLINE and not self._inline_collapsed:
            if item.key not in self._open_keys:
                self._toggle_open_key(item.key)
            self._focus_first_child(item)
            return
        self._focus_open_popup(item)

    def _focus_collapse(self, item: MenuItem) -> None:
        """←：inline 收起已展开子菜单 / 焦点回到父项。"""
        if self.mode == MenuMode.INLINE and not self._inline_collapsed:
            if item.children and item.key in self._open_keys:
                self._toggle_open_key(item.key)
                return
        parent_key = self._parent_key_of(item)
        if parent_key is not None:
            self._focus_key = parent_key
            self.request_repaint()

    def _focus_activate(self, item: MenuItem) -> None:
        """Enter / Space：叶子项选中；子菜单项展开 / 打开浮层。"""
        self._focus_key = item.key
        if item.children:
            if self.mode == MenuMode.INLINE and not self._inline_collapsed:
                self._toggle_open_key(item.key)
                self._focus_first_child(item)
            else:
                self._focus_open_popup(item)
            return
        self._select_leaf(item.key)

    def _handle_focus_key_down(self, event) -> None:
        """菜单栏 / inline 行键盘导航：↑↓ 移动、←→ 展开收起、Enter/Space 激活。"""
        if event.target is not self or self.disabled or not self.is_focused():
            return
        if self._popup_open:
            # 弹层打开期间键盘导航由 MenuPanelController（OverlayHost 捕获阶段）负责
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        entries = self._nav_focus_entries()
        if not entries:
            return
        self._sync_focus_key()
        item = entries[0][0]
        for candidate in entries:
            if candidate[0].key == self._focus_key:
                item = candidate[0]
                break
        handled = True
        if self.mode == MenuMode.HORIZONTAL:
            if name in ("ArrowLeft", "ArrowUp"):
                self._move_focus(-1)
            elif name in ("ArrowRight", "ArrowDown"):
                self._move_focus(1)
            elif name in ("Enter", "Space"):
                self._focus_activate(item)
            else:
                handled = False
        else:
            if name == "ArrowUp":
                self._move_focus(-1)
            elif name == "ArrowDown":
                self._move_focus(1)
            elif name == "ArrowRight":
                self._focus_expand(item)
            elif name == "ArrowLeft":
                self._focus_collapse(item)
            elif name in ("Enter", "Space"):
                self._focus_activate(item)
            else:
                handled = False
        if handled:
            event.stop_propagation()

    def _paint_focus_ring(self, context: IGraphicsContext) -> None:
        """焦点菜单项绘制统一焦点环（绘制期属性，仅聚焦且 focus-visible 时）。

        focus-visible 输入模态由 ``FocusManager`` 统一记录（鼠标按下 → 指针模态，
        键盘输入 → 键盘模态）：antd 的选中态只有平铺背景，指针点选时不应再叠
        焦点环；键盘导航 / Tab 聚焦仍然绘制。
        """
        if self.disabled or not self.is_focused() or not self.is_focus_visible():
            return
        entry = self._focus_entry()
        if entry is None:
            return
        _item, x, y, w, h = entry
        # 环贴合条目的视觉面（与选中 / 悬停圆角背景同源），而不是整行：
        # 垂直行内缩 hover_inset / 上下 2px，水平栏内缩 hover_inset / 2。
        metrics = menu_metrics()
        hover_inset = float(metrics["hover_inset"])
        if self.mode == MenuMode.HORIZONTAL:
            dx = dy = hover_inset / 2.0
            dw = max(0.0, w - hover_inset)
            dh = max(0.0, h - hover_inset)
        else:
            dx = hover_inset
            dy = 2.0
            dw = max(0.0, w - hover_inset * 2.0)
            dh = max(0.0, h - 4.0)
        self.paint_focus_ring(
            context,
            Rect(x + dx, y + dy, dw, dh),
            radius=float(resolve_component_tokens("Menu")["item_border_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（AGENTS §18，视觉外扩不扩大命中）。"""
        return focus_ring_bounds(self.width, self.height)

    def _auto_register_convenience_callbacks(self) -> None:
        """Menu.on_click 是"菜单项点击"业务回调（info 载荷），不接入基类便捷事件转发。

        基类默认会把 ``on_click`` 注册为 MOUSE_CLICK 转发器（原生 Event），
        与 Menu 的 info 载荷冲突；这里跳过它，其余便捷回调保持不变。
        """
        for attr, event_type in self._CONVENIENCE_EVENT_HANDLERS:
            if attr == "on_click":
                continue
            self.on(event_type, self._make_convenience_handler(attr))

    # ==================== inline 展开/收起动画（antd motion-collapse） ====================
    #
    # ADR 0008 / 审计 §6 边界：base 层内不做逐帧高度布局。动效拆成两段纯绘制期操作：
    # - 展开：状态切换时**一次性** request_layout 到最终高度（子块空间立即预留），
    #   渲染按进度对子块 clip + opacity 揭示内容；动画帧只 request_repaint。
    # - 收起：动画期间保持展开态布局（先不收缩，避免子项溢出菜单布局盒 / 被兄弟
    #   组件遮挡），渲染按进度 clip + opacity 收起内容并把下方行绘制期上移；
    #   动画结束（settle）时一次性 request_layout 收缩到最终高度。
    # 箭头按同一进度绘制期 rotate，同样不参与动画帧布局。

    def _set_hovered_key(self, key: Optional[str]) -> None:
        """更新 hover 项并驱动背景色 0.3s 过渡（antd motionDurationSlow）。"""
        if self._hovered_key == key:
            return
        old = self._hovered_key
        self._hovered_key = key
        if old is not None or key is not None:
            # 切换到新项时从 0 重新淡入；移出时回落 0。
            self._hover_motion.snap_to(0.0)
            self._hover_motion.set_target(1.0 if key is not None else 0.0)

    def _animation_manager(self):
        root = self.get_root_window()
        return getattr(root, "animation_manager", None) if root is not None else None

    def _inline_progress(self, key: str) -> float:
        motion = self._inline_motions.get(key)
        if motion is not None:
            return float(motion[1].value)
        return 1.0 if key in self._open_keys else 0.0

    def _start_inline_motion(self, key: str, opening: bool) -> bool:
        """启动/反转一个子菜单块的展开或收起动画；无动画环境时返回 False。

        时长 / 曲线在**启动期**读取 motion token（``motion_duration("base")`` /
        ``motion_curve("default")``，主题切换后新动画即时生效）；动效关闭
        （``reduced`` / ``off``）时 ``motion_duration()`` 返回 0，调用方走一次性
        布局跳变终值（无动画帧）。
        """
        am = self._animation_manager()
        duration = motion_duration("base")
        if am is None or duration <= 0.0 or not should_animate():
            self._inline_closing.discard(key)
            return False
        existing = self._inline_motions.get(key)
        if existing is not None:
            # 反向续播：保留当前进度，只更新本次启动期解析的 token
            ctrl, tween, _listener = existing
            ctrl.duration = duration
            curved = getattr(tween, "_parent", None)
            if isinstance(curved, CurvedAnimation):
                curved._curve = motion_curve("default")
            if opening:
                self._inline_closing.discard(key)
                ctrl.forward()
            else:
                self._inline_closing.add(key)
                ctrl.reverse()
            am.register(ctrl)
            return True

        ctrl = AnimationController(duration)
        if not opening:
            # 收起从进度 1 起步（先写 elapsed 再建曲线 / tween，缓存初值即终态 1）
            ctrl._elapsed = duration
            self._inline_closing.add(key)
        curved = CurvedAnimation(ctrl, motion_curve("default"))
        tween = Tween(0.0, 1.0).animate(curved)

        def listener():
            # 动画帧只标重绘（绘制期属性）；收尾帧的布局收缩交给 _finish_inline_motion
            self.request_repaint()
            if not ctrl.is_animation_active():
                self._finish_inline_motion(key)

        ctrl.add_listener(listener)
        if opening:
            ctrl.forward()
        else:
            ctrl.reverse()
        self._inline_motions[key] = (ctrl, tween, listener)
        am.register(ctrl)
        return True

    def _finish_inline_motion(self, key: str) -> None:
        motion = self._inline_motions.pop(key, None)
        was_closing = key in self._inline_closing
        self._inline_closing.discard(key)
        if motion is not None:
            ctrl, _tween, listener = motion
            ctrl.remove_listener(listener)
            ctrl.stop()
            am = self._animation_manager()
            if am is not None:
                am.unregister(ctrl)
        if was_closing:
            # 收起收尾：动画期间保持展开态布局，这里一次性收缩到最终高度
            # （整个收起过程仅此一次 request_layout，动画帧不触发布局）
            self.request_layout()
        self.request_repaint()

    def _cancel_inline_motions(self) -> None:
        """立即结束全部 inline 动画（程序化改 open_keys / 卸载 / 模式切换）。"""
        motions = list(self._inline_motions.items())
        self._inline_motions.clear()
        self._inline_closing.clear()
        am = self._animation_manager()
        for _key, (ctrl, _tween, listener) in motions:
            ctrl.remove_listener(listener)
            ctrl.stop()
            if am is not None:
                am.unregister(ctrl)
        self.request_layout()
        self.request_repaint()

    def _layout_inline_rows(
        self,
    ) -> Tuple[
        List[Tuple[MenuItem, int, float, Tuple[Tuple[str, float], ...]]],
        Dict[str, Tuple[float, float]],
        float,
    ]:
        """inline 行布局（含展开/收起动画的绘制期位移）。

        布局高度按**状态终值**计算：``_open_keys`` 中的块始终计入完整子块高度
        （展开时一次性预留空间），``_inline_closing`` 中的块在收起动画期间也保持
        完整高度（动画结束才收缩），动画帧不重排。

        Returns:
            ``(rows, blocks, total_height)``：rows 为 ``(item, depth, visual_y,
            clip_stack)``（``visual_y`` 已计入“收起块把其后行绘制期上移”的位移，
            展开块只预留空间、不移位；``clip_stack`` 是需要裁剪 / 透明的外层动画块
            ``(key, progress)`` 链）；blocks 为 ``{key: (visual_block_top,
            block_height)}``（绘制 clip 的锚点）；total_height 为布局高度。
        """
        rows: List[Tuple[MenuItem, int, float, Tuple[Tuple[str, float], ...]]] = []
        blocks: Dict[str, Tuple[float, float]] = {}
        closing = self._inline_closing
        # 绘制期上移量（全局累计）：任一收起块退出后，其后的全部行（含祖先块的
        # 后续兄弟行）都按释放的块高上移，动画结束后的一次性布局收缩不再跳动。
        shift = [0.0]

        def walk(
            items: List[MenuItem],
            depth: int,
            top: float,
            stack: Tuple[Tuple[str, float], ...],
        ) -> float:
            cursor = top
            for item in items:
                row_h = self._row_height(item, depth)
                rows.append((item, depth, cursor - shift[0], stack))
                block_h = row_h
                expanded = (
                    self.mode == MenuMode.INLINE
                    and not self._inline_collapsed
                    and bool(item.children)
                    and (item.key in self._open_keys or item.key in closing)
                )
                if expanded:
                    progress = self._inline_progress(item.key)
                    record = progress < 1.0
                    child_stack = stack + ((item.key, progress),) if record else stack
                    entry_shift = shift[0]
                    child_h = walk(item.children or [], depth + 1, cursor + row_h, child_stack)
                    if record:
                        blocks[item.key] = (cursor + row_h - entry_shift, child_h)
                    block_h = row_h + child_h
                    if item.key in closing:
                        shift[0] += child_h * (1.0 - progress)
                cursor += block_h
            return cursor - top

        total = walk(self._items, 0, 0.0, ())
        return rows, blocks, total

    def _flatten_visible_items(self, items: Optional[List[MenuItem]] = None, depth: int = 0) -> List[Tuple[MenuItem, int]]:
        # 收起模式（inline_collapsed）子菜单走浮层；inline 展开动画期间子项仍在可见行内
        _rows, _blocks, _total = self._layout_inline_rows()
        return [(item, depth) for item, depth, _y, _stack in _rows]

    def _get_item_height(self) -> float:
        """菜单项行高（antd ``itemHeight = controlHeightLG`` = 40；分档无关）。"""
        return menu_metrics()["item_height"]

    def _get_bar_height(self) -> float:
        """水平栏高度（antd ``horizontalLineHeight = controlHeightLG × 1.15`` = 46）。

        这是**顶层水平栏**的视觉高度，弹层子项仍用 ``itemHeight``。
        """
        if self._mode is MenuMode.HORIZONTAL:
            return float(menu_metrics()["horizontal_height"])
        return self._get_item_height()

    def _get_sub_item_height(self) -> float:
        return menu_metrics()["item_height"]

    @staticmethod
    def _is_divider_item(item: MenuItem) -> bool:
        return is_divider_item(item)

    def _row_height(self, item: MenuItem, depth: int = 0) -> float:
        if self._is_divider_item(item):
            return float(menu_metrics()["divider_height"])
        return self._get_sub_item_height() if depth > 0 else self._get_item_height()

    def _get_total_height(self) -> float:
        if self.mode == MenuMode.HORIZONTAL:
            return self._get_item_height()
        _rows, _blocks, total = self._layout_inline_rows()
        return total

    def _find_item_by_key(self, items: List[MenuItem], key: str) -> Optional[MenuItem]:
        for item in items:
            if item.key == key:
                return item
            if item.children:
                found = self._find_item_by_key(item.children, key)
                if found:
                    return found
        return None

    def _is_ancestor_of_active(self, item: MenuItem) -> bool:
        """该项是否为任一选中项（多选）的祖先。"""
        if not self._selected_keys or not item.children:
            return False
        return any(
            self._find_item_by_key(item.children, key) is not None
            for key in self._selected_keys
        )

    def _render_menu_icon(
        self,
        context: IGraphicsContext,
        icon,
        x: float,
        y: float,
        w: float,
        h: float,
        font: Font,
        color: Color,
        parent: Optional[Component] = None,
    ):
        render_menu_icon(context, icon, x, y, w, h, font, color, parent if parent is not None else self)

    def _inline_point_visible(
        self,
        local_y: float,
        stack: Tuple[Tuple[str, float], ...],
        blocks: Dict[str, Tuple[float, float]],
    ) -> bool:
        """命中点是否落在所有外层动画块的可见裁剪区内（视觉与命中同源）。"""
        for key, progress in stack:
            block = blocks.get(key)
            if block is None:
                continue
            block_top, block_h = block
            reveal_h = block_h * max(0.0, min(1.0, progress))
            if not (block_top <= local_y < block_top + reveal_h):
                return False
        return True

    def _find_item_at_y(self, local_y: float):
        """根据 y 坐标查找对应的菜单项（考虑子项不同高度；分割线行不可命中）

        行 y 使用绘制期视觉坐标（收起块把下方行上移），并跳过尚未被动画块
        揭示 / 已收起的裁剪区域，保证视觉位置与可点击区域一致（AGENTS §18）。
        """
        rows, blocks, _total = self._layout_inline_rows()
        for item, depth, row_y, stack in rows:
            if not self._inline_point_visible(local_y, stack, blocks):
                continue
            item_h = self._row_height(item, depth)
            if row_y <= local_y < row_y + item_h:
                if self._is_divider_item(item):
                    return None, None
                return item, depth
        return None, None

    def _uses_popup_submenus(self) -> bool:
        """子菜单是否以浮层形式展开（水平 / 纵向 / 收起模式）。"""
        return (
            self.mode in (MenuMode.HORIZONTAL, MenuMode.VERTICAL)
            or (self.mode == MenuMode.INLINE and self._inline_collapsed)
        )

    def _handle_mouse_move(self, event):
        # 弹出面板是 logical_parent=本 Menu 的浮层，其 MOUSE_MOVE 会冒泡回这里；
        # 只处理直接命中菜单自身的移动，否则会把面板内悬停误判为菜单栏悬停。
        if event.target is not self:
            return
        if self.disabled:
            if self._hovered_key is not None:
                self._set_hovered_key(None)
                self.set_cursor(CursorType.ARROW)
                self.request_repaint()
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        local_y = event.local_y

        if self.mode == MenuMode.HORIZONTAL:
            item = self._bar_item_at_local(event.local_x)
            found = item.key if item is not None and not item.disabled else None
            if found != self._hovered_key:
                self._set_hovered_key(found)
                self.set_cursor(CursorType.HAND if found else CursorType.ARROW)
                self.request_repaint()
            self._sync_popup_on_hover(item)
            return

        found = None
        item, depth = self._find_item_at_y(local_y)
        if item and not item.disabled:
            found = item.key

        if found != self._hovered_key:
            self._set_hovered_key(found)
            self.set_cursor(CursorType.HAND if found else CursorType.ARROW)
            self.request_repaint()

        # 纵向浮层模式（vertical / 收起）：悬停父项展开浮层（antd vertical hover 语义）
        if self.mode != MenuMode.HORIZONTAL and self._uses_popup_submenus():
            self._sync_popup_on_hover(item)

    def _sync_popup_on_hover(self, item: Optional[MenuItem]) -> None:
        """弹层型子菜单的 hover 同步：打开 / 切换 / 收起 / 延迟关闭。"""
        if self._trigger_submenu_action != MenuTriggerAction.HOVER:
            # click 触发（antd triggerSubMenuAction=click）：hover 不打开/切换/关闭
            self._cancel_pending_open()
            if self._popup_open:
                controller = self._overlay
                if controller is not None:
                    controller.cancel_auto_close()
            return
        self._cancel_pending_open()
        controller = self._overlay
        if self._popup_open and controller is not None:
            controller.cancel_auto_close()
            if item is not None and not item.disabled and item.children:
                root_panel = controller.root_panel
                if root_panel is None or root_panel.parent_item is not item:
                    # 切换父项：关闭旧面板（触发 close 回调）后打开新面板
                    self._close_popup()
                    self._schedule_popup_open(item)
                    self._set_hovered_key(item.key)
                    self.request_repaint()
                self.set_cursor(CursorType.HAND)
                return
            if item is not None and not item.disabled:
                # 悬停叶子项：立即收起
                self._close_popup()
                return
            # 空白 / 禁用项：延迟关闭，给鼠标移入面板留缓冲
            controller.schedule_auto_close()
            return
        if item is not None and not item.disabled and item.children:
            self._schedule_popup_open(item)

    def _cancel_pending_open(self) -> None:
        """取消尚未触发的 hover 打开定时器。"""
        timer_id = getattr(self, "_pending_open_timer_id", None)
        self._pending_open_timer_id = None
        self._pending_open_item = None
        if timer_id is None:
            return
        root = self.get_root_window()
        if root is not None:
            root.timer_manager.kill_timer(timer_id)

    def _schedule_popup_open(self, item: MenuItem) -> None:
        """按 submenu_open_delay 延迟打开子菜单浮层（0 = 立即打开）。"""
        delay_ms = int(self._submenu_open_delay * 1000)
        root = self.get_root_window()
        if delay_ms <= 0 or root is None:
            self._open_popup(item)
            return
        self._pending_open_item = item
        self._pending_open_timer_id = root.timer_manager.set_timer(
            self._open_pending_popup, delay_ms
        )

    def _open_pending_popup(self) -> None:
        self._pending_open_timer_id = None
        item = self._pending_open_item
        self._pending_open_item = None
        if item is None or self.disabled or self._hovered_key != item.key:
            return
        self._open_popup(item)

    def _handle_mouse_leave(self, event):
        self._cancel_pending_open()
        if self._hovered_key is not None:
            self._set_hovered_key(None)
            self.set_cursor(CursorType.ARROW)
            self.request_repaint()
        if not self._popup_open or not self._uses_popup_submenus():
            return
        if self._trigger_submenu_action != MenuTriggerAction.HOVER:
            # click 触发：只有外部点击（OverlayHost 外点协议）才关闭，鼠标移出不关闭
            return
        controller = self._overlay
        if controller is None:
            return
        mouse = getattr(event, "mouse", None)
        x = float(getattr(mouse, "x", -1.0))
        y = float(getattr(mouse, "y", -1.0))
        if x < 0 or y < 0:
            # 鼠标离开窗口客户区：立即关闭
            self._close_popup()
            return
        if controller.point_in_panels(x, y) or controller.point_in_bar(x, y):
            # 移入面板/菜单栏：由目标组件接管 hover
            return
        controller.schedule_auto_close()

    def _handle_mouse_down(self, event):
        if self.disabled:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return

        # 鼠标点击同步键盘焦点索引（水平条 / inline 行共用 roving focus），并请求焦点
        if getattr(event, "target", self) is self:
            clicked: Optional[MenuItem]
            if self.mode == MenuMode.HORIZONTAL:
                clicked = self._bar_item_at_local(event.local_x)
            else:
                clicked, _depth = self._find_item_at_y(event.local_y)
            if clicked is not None and not clicked.disabled and not self._is_divider_item(clicked):
                self._focus_key = clicked.key
            self.request_focus()
            self.request_repaint()

        if self._uses_popup_submenus():
            if self.mode == MenuMode.HORIZONTAL:
                item = self._bar_item_at_local(event.local_x)
            else:
                item, _depth = self._find_item_at_y(event.local_y)
            if item is None or item.disabled:
                return
            if item.children:
                self._fire_on_title_click(item, event)
                if (
                    self.mode == MenuMode.INLINE
                    or self._trigger_submenu_action == MenuTriggerAction.CLICK
                ):
                    self._toggle_popup(item)
                else:
                    self._open_popup(item)
            else:
                self._select_leaf(item.key, event)
            return

        local_y = event.local_y

        item, depth = self._find_item_at_y(local_y)
        if not item or item.disabled:
            return

        if item.children and self.mode == MenuMode.INLINE:
            self._fire_on_title_click(item, event)
            self._toggle_open_key(item.key)
        else:
            self._select_key(item.key, event)
            self.request_repaint()

    def _toggle_popup(self, item: MenuItem) -> None:
        """点击子菜单标题在"打开 / 关闭"之间切换（click 触发 / 收起模式）。"""
        if self.disabled:
            return
        controller = self._overlay
        if (
            self._popup_open
            and controller is not None
            and controller.root_panel is not None
            and controller.root_panel.parent_item is item
        ):
            self._close_popup()
            return
        self._open_popup(item)

    def _global_wheel_target(self) -> Optional[Component]:
        """窗口级滚轮监听的挂载点（OverlayHost）。

        ``Window`` 是三阶段事件流的边界节点，自身 ``on()`` 回调不会被派发；
        ``OverlayHost`` 是内容区与全部浮层的共同祖先，在其捕获阶段注册可
        覆盖窗口内任意组件目标（旧全屏浮层"滚动即收起"行为）。
        """
        root = self.get_root_window()
        return getattr(root, "overlay_host", None) if root is not None else None

    def on_mount(self):
        super().on_mount()
        revive_motion_values(self)
        # 弹出期间滚轮任意位置都应收起面板（旧全屏浮层行为）；捕获阶段拦截，
        # 避免滚轮先滚动下层内容。键盘导航同样走宿主捕获阶段（不依赖焦点）。
        target = self._global_wheel_target()
        if target is not None:
            target.on(EventType.MOUSE_WHEEL, self._handle_global_wheel, capture=True)
            # 捕获阶段覆盖“有焦点”的派发路径；普通监听覆盖无焦点时的树遍历路径
            target.on(EventType.KEY_DOWN, self._handle_key_down, capture=True)
            target.on(EventType.KEY_DOWN, self._handle_key_down)

    def _handle_global_wheel(self, event):
        if not self._popup_open:
            return
        controller = self._overlay
        mouse = getattr(event, "mouse", None)
        if controller is not None and mouse is not None:
            panel = controller.panel_at(float(mouse.x), float(mouse.y))
            if panel is not None and panel.can_scroll():
                # 面板自身滚动（MenuPanel._handle_mouse_wheel），不关闭菜单
                return
        self._close_popup()
        event.stop_propagation()

    def _keyboard_scope_ok(self) -> bool:
        """键盘导航作用域守卫：焦点在菜单外的其他组件时不劫持按键。

        弹层打开期间 Menu 在 OverlayHost 捕获阶段监听方向键；若用户此时正在
        输入框等组件里编辑，方向键必须留给获得焦点的组件（antd 菜单键盘仅在
        菜单自身持有焦点时响应）。
        """
        window = self.get_root_window()
        focus_manager = getattr(window, "focus_manager", None) if window is not None else None
        if focus_manager is None:
            return True
        focused = focus_manager.get_focused_component()
        if focused is None or focused is self:
            return True
        controller = self._overlay
        if controller is not None:
            node = focused
            while node is not None:
                if node is self or node in controller.panels:
                    return True
                node = getattr(node, "logical_parent", None)
        return False

    def _handle_key_down(self, event):
        if not self._popup_open or not self._keyboard_scope_ok():
            return
        controller = self._overlay
        if controller is not None and controller.handle_key(event):
            event.stop_propagation()

    def on_unmount(self):
        """卸载时关闭全部子菜单面板并移除窗口级滚轮/键盘监听。"""
        self._cancel_pending_open()
        self._cancel_inline_motions()
        self._close_popup(animate=False)
        dispose_motion_values(self)
        target = self._global_wheel_target()
        if target is not None:
            target.off(EventType.MOUSE_WHEEL, self._handle_global_wheel, capture=True)
            target.off(EventType.KEY_DOWN, self._handle_key_down, capture=True)
            target.off(EventType.KEY_DOWN, self._handle_key_down)
        self._overlay = None
        super().on_unmount()

    def get_preferred_size(self) -> Tuple[float, float]:
        if self.mode == MenuMode.HORIZONTAL:
            return (self._bar_content_width(), self._get_bar_height())
        if self.inline_collapsed:
            return (self.collapsed_width, self._get_total_height())
        else:
            return (240, self._get_total_height())

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width, self.height = constraints.constrain(pref_w, pref_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self.mode == MenuMode.HORIZONTAL:
            self._render_horizontal(context)
        else:
            self._render_vertical(context)
        # focus-visible：焦点环最后绘制（绘制期属性，不触发布局）
        self._paint_focus_ring(context)

    # ==================== 水平模式（浮层子菜单） ====================

    def _label_width(self, label: str) -> float:
        """文字宽度估算（东亚全角 / 其他 0.6 倍，跨平台降级方案）。"""
        return menu_text_width(label, int(resolve_component_tokens("Menu")["font_size"]))

    def _bar_item_width(self, item: MenuItem) -> float:
        """单个顶级项的宽度（内容自适应：文字估算 + 图标/箭头占位）。"""
        metrics = menu_metrics()
        icon_gap = float(metrics["icon_gap"])
        icon_slot = float(metrics["icon_slot"])
        arrow_size = float(metrics["arrow_size"])
        w = float(metrics["item_pad_x"]) * 2 + self._label_width(item.label)
        if item.icon and self._show_icon:
            w += icon_slot + icon_gap
        if item.children:
            w += arrow_size + 4
        return max(w, float(metrics["bar_item_min_width"]))

    def _bar_content_width(self) -> float:
        """全部顶级项排开所需的总宽度（不受可用宽度限制）。"""
        if not self._items:
            return float(menu_metrics()["bar_pad_x"]) * 2
        metrics = menu_metrics()
        total = sum(self._bar_item_width(item) for item in self._items)
        total += float(metrics["bar_gap"]) * (len(self._items) - 1)
        return total + float(metrics["bar_pad_x"]) * 2

    def _get_bar_layout(self, max_width: Optional[float] = None) -> List[Tuple[MenuItem, float, float]]:
        """水平菜单栏顶级项布局，返回 (item, x, width)（x 相对 Menu 左缘）。

        超过 ``max_width`` 的项收进一个合成"更多"子菜单（antd overflowedIndicator
        语义）；合成项的 key 是内部常量，其 ``children`` 指向被折叠的真实项。
        """
        metrics = menu_metrics()
        pad_x = float(metrics["bar_pad_x"])
        gap = float(metrics["bar_gap"])
        widths = [self._bar_item_width(item) for item in self._items]
        if max_width is None or not self._items:
            visible_items = list(self._items)
            overflow_items: List[MenuItem] = []
        else:
            total = self._bar_content_width()
            if total <= max_width:
                visible_items = list(self._items)
                overflow_items = []
            else:
                overflow_w = self._bar_item_width(
                    MenuItem(key=_OVERFLOW_KEY, label=self._overflowed_indicator, children=[])
                )
                room = max_width - 2 * pad_x - overflow_w - gap
                visible_items = []
                used = 0.0
                for item, w in zip(self._items, widths):
                    need = w if not visible_items else gap + w
                    if used + need > room:
                        break
                    visible_items.append(item)
                    used += need
                overflow_items = list(self._items[len(visible_items):])

        result: List[Tuple[MenuItem, float, float]] = []
        x = pad_x
        for item, w in zip(visible_items, widths):
            result.append((item, x, w))
            x += w + gap
        if overflow_items:
            overflow_item = self._ensure_overflow_item(overflow_items)
            w = self._bar_item_width(overflow_item)
            result.append((overflow_item, x, w))
        return result

    def _ensure_overflow_item(self, items: List[MenuItem]) -> MenuItem:
        """合成溢出子菜单项（保持实例与 key 稳定，避免每次重算切换面板）。"""
        item = self._overflow_item
        if item is None:
            item = MenuItem(
                key=_OVERFLOW_KEY,
                label=self._overflowed_indicator,
                children=list(items),
            )
            self._overflow_item = item
        else:
            item.label = self._overflowed_indicator
            item.children = list(items)
        return item

    def _bar_layout_current(self) -> List[Tuple[MenuItem, float, float]]:
        """按当前已布局宽度返回栏布局（未布局时退回完整内容布局）。"""
        return self._get_bar_layout(self.width if self.width > 0 else None)

    def _bar_item_at_local(self, local_x: float) -> Optional[MenuItem]:
        """根据 Menu 局部 x 坐标查找菜单栏顶级项（含溢出项）"""
        for item, bx, bw in self._bar_layout_current():
            if bx <= local_x < bx + bw:
                return item
        return None

    def _bar_item_at_window(self, window_x: float, window_y: float) -> Optional[MenuItem]:
        """根据窗口坐标查找菜单栏顶级项（y 须落在菜单栏高度范围内）"""
        abs_x, abs_y = self.get_absolute_position()
        if not (abs_y <= window_y < abs_y + self.height):
            return None
        return self._bar_item_at_local(window_x - abs_x)

    def _get_popup_anchor_offset(self, item: MenuItem) -> float:
        """顶级项在菜单栏内的 x 偏移（根面板锚定 Menu 时的水平平移量）"""
        for it, bx, _bw in self._bar_layout_current():
            if it is item:
                return bx
        return 0.0

    def _get_popup_width(self, items: List[MenuItem]) -> float:
        """计算弹出面板宽度（容纳最长标签 + 可选图标列 + 可选快捷键 + 可选箭头列）。

        宽度上限 ``menu_metrics()["popup_max_width"]``（默认 360）：超长标签的
        弹层不再无限加宽，超出部分由 ``_paint_panel`` 以省略号截断。
        """
        tokens = resolve_component_tokens("Menu")
        metrics = menu_metrics()
        has_icon = any(item.checked is not None for item in items) or (
            self._show_icon and any(item.icon for item in items)
        )
        has_arrow = any(item.children for item in items)
        label_w = max((self._label_width(item.label) for item in items), default=0.0)
        width = metrics["item_pad_x"] * 2 + label_w
        if has_icon:
            width += float(metrics["icon_slot"]) + float(metrics["icon_gap"])
        shortcut_w = max(
            (
                menu_text_width(item.shortcut, int(tokens["shortcut_font_size"]))
                for item in items
                if item.shortcut
            ),
            default=0.0,
        )
        if shortcut_w:
            width += shortcut_w + float(metrics["shortcut_gap"])
        if has_arrow:
            width += float(metrics["arrow_size"]) + 8
        width = max(width, float(metrics["popup_min_width"]))
        return min(width, float(metrics["popup_max_width"]))

    def _ensure_popup_overlay(self) -> "MenuPanelController":
        if self._overlay is None:
            self._overlay = MenuPanelController(self)
        return self._overlay

    def _item_row_top(self, item: MenuItem) -> float:
        """顶级行项的顶部 y（inline 模式：仅顶级行参与累加）。"""
        top = 0.0
        for it in self._items:
            if it is item:
                return top
            top += self._row_height(it, 0)
        return 0.0

    def _popup_height_limit(self) -> Optional[float]:
        """水平模式根弹层高度上限（每次布局重算，窗口 resize / 菜单栏滚动后仍成立）。"""
        window = self.get_root_window()
        if window is None:
            return None
        win_h = float(window.height)
        margin = _WINDOW_MARGIN
        _mx, my = self.get_absolute_position()
        below = win_h - (my + self.height) - _POPUP_GAP - margin
        above = my - _POPUP_GAP - margin
        return max(0.0, below, above)

    def _collapsed_height_limit(self, item: MenuItem) -> Optional[float]:
        """收起模式根弹层高度上限（按触发行的上下空间动态重算）。"""
        window = self.get_root_window()
        if window is None:
            return None
        margin = _WINDOW_MARGIN
        row_top = self._item_row_top(item)
        row_h = self._row_height(item, 0)
        _mx, my = self.get_absolute_position()
        cap, _align = vertical_fit(
            my + row_top, row_h, 0.0, float(window.height), margin
        )
        return cap

    def _popup_root_placement(
        self, item: MenuItem
    ) -> Tuple[OverlayPlacement, float, Callable[[], Optional[float]]]:
        """根弹层放置 + 高度上限（含动态 provider）。

        - horizontal：菜单栏下方优先（空间不足由 placement 翻转到上方），
          上限取上下两侧可用空间的较大值，长列表在面板内滚动，避免盖住菜单栏；
        - vertical / inline_collapsed：右侧弹层，垂直 start/end 对齐触发项
          （antd vertical 语义），上限取触发项上下可用空间的较大值。
        """
        window = self.get_root_window()
        win_h = float(window.height) if window is not None else 0.0
        margin = _WINDOW_MARGIN
        pref_h = menu_panel_content_height(self, item.children or [])
        if self.mode == MenuMode.HORIZONTAL:
            _mx, my = self.get_absolute_position()
            below = win_h - (my + self.height) - _POPUP_GAP - margin
            above = my - _POPUP_GAP - margin
            max_h = max(0.0, below, above)
            placement = OverlayPlacement(
                anchor=self,
                preferred_side=OverlaySide.BOTTOM,
                offset=(self._get_popup_anchor_offset(item), _POPUP_GAP),
                margin=margin,
            )
            return placement, max_h, self._popup_height_limit

        # inline_collapsed：右侧弹层 + 与触发行垂直对齐
        row_top = self._item_row_top(item)
        row_h = self._row_height(item, 0)
        _mx, my = self.get_absolute_position()
        cap, align = vertical_fit(my + row_top, row_h, pref_h, win_h, margin)
        dy = row_top if align == "start" else row_top + row_h - self.height
        placement = OverlayPlacement(
            anchor=self,
            preferred_side=OverlaySide.RIGHT,
            offset=(_POPUP_GAP, dy),
            margin=margin,
            cross_axis_align=align,
        )
        return placement, cap, lambda: self._collapsed_height_limit(item)

    def _open_popup(self, item: MenuItem):
        """打开顶级项的子菜单面板（已打开时切换到该项）

        悬停顶级父项（推荐）或点击均可触发。每个面板是独立锚定浮层条目，
        由 ``OverlayLayer`` 参与正常 layout pass。
        """
        if self.disabled or not item.children:
            return
        controller = self._ensure_popup_overlay()
        root_panel = controller.root_panel
        if self._popup_open and root_panel is not None and root_panel.parent_item is item:
            controller.cancel_auto_close()
            return
        self._popup_open = True
        # 切换顶层浮层时移除旧根项 key：否则 open_keys / on_open_change
        # 会同时保留两个“已展开”的顶层菜单（脏数据）。
        old_keys = [
            panel.parent_item.key
            for panel in (controller.panels if controller is not None else ())
            if panel.parent_item is not None and panel.parent_item.key != _OVERFLOW_KEY
        ]
        placement, max_height, max_height_provider = self._popup_root_placement(item)
        controller.build_root_panel(
            item.children or [],
            item,
            placement,
            dismiss_on_outside_click=True,
            max_height=max_height,
            max_height_provider=max_height_provider,
        )
        # 溢出折叠项是内部合成 key：不进入 open_keys / on_open_change
        changed = False
        for key in old_keys:
            if key != item.key and key in self._open_keys:
                self._open_keys.remove(key)
                changed = True
        if item.key != _OVERFLOW_KEY and item.key not in self._open_keys:
            self._open_keys.append(item.key)
            changed = True
        if changed and self._on_open_change:
            self._on_open_change(list(self._open_keys))
        self.request_repaint()

    def _close_popup(self, animate: bool = True):
        """关闭全部子菜单面板（含级联层）。

        Args:
            animate: 是否播放退场动画（antd zoom-big-fast）；卸载时传 False
                立即出层，避免动画回调落在已销毁窗口上。
        """
        if not self._popup_open:
            return
        controller = self._overlay
        old_keys = [
            panel.parent_item.key
            for panel in (controller.panels if controller is not None else ())
            if panel.parent_item is not None and panel.parent_item.key != _OVERFLOW_KEY
        ]
        self._popup_open = False
        if controller is not None:
            controller.close_all(animate=animate)
        self._set_hovered_key(None)
        changed = False
        for key in old_keys:
            if key in self._open_keys:
                self._open_keys.remove(key)
                changed = True
        if changed and self._on_open_change:
            self._on_open_change(list(self._open_keys))
        self.request_repaint()

    # ==================== MenuPanelHost 协议 ====================

    def menu_is_open(self) -> bool:
        return self._popup_open

    def menu_item_height(self) -> float:
        return self._get_item_height()

    def menu_item_pad_x(self) -> float:
        return float(menu_metrics()["item_pad_x"])

    def menu_item_margin_y(self) -> float:
        """相邻行间距（Menu antd ``itemMarginBlock`` = 4，margin 合并见首选高度）。"""
        return float(menu_metrics()["item_margin_y"])

    def menu_panel_pad_y(self) -> float:
        """Menu 弹层上下留白 = 行间距（antd itemMarginBlock 首末行合并）。"""
        return float(menu_metrics()["item_margin_y"])

    def menu_divider_height(self) -> float:
        return float(menu_metrics()["divider_height"])

    def menu_icon_slot(self, font_size: float) -> float:
        """面板行图标槽宽（menu schema ``icon_slot``，默认 = font_size_base + 4）。"""
        return float(menu_metrics()["icon_slot"])

    def menu_icon_gap(self) -> float:
        """图标槽与文字之间 / 文字右侧呼吸空间（menu schema ``icon_gap``）。"""
        return float(menu_metrics()["icon_gap"])

    def menu_panel_width(self, items: List[MenuItem]) -> float:
        return self._get_popup_width(items)

    def menu_label_width(self, label: str) -> float:
        return self._label_width(label)

    def menu_show_icon(self) -> bool:
        return self._show_icon

    def menu_active_key(self) -> str:
        return self.active_key

    def menu_controller(self) -> Optional["MenuPanelController"]:
        return self._overlay

    def menu_on_panel_hover(self, panel: "MenuPanel", item: Optional[MenuItem]) -> None:
        self._on_panel_hover(panel, item)

    def menu_on_panel_leave(self, panel: "MenuPanel", x: float, y: float) -> None:
        self._on_panel_leave(panel, x, y)

    def menu_on_title_click(self, item: MenuItem, event=None) -> None:
        self._fire_on_title_click(item, event)

    def menu_select_leaf(self, key: str, event=None) -> None:
        self._select_key(key, event)

    def menu_close_panels(self) -> None:
        self._close_popup()

    def menu_outside_press(self, x: float, y: float) -> None:
        self._on_popup_outside_press(x, y)

    def menu_point_in_trigger(self, x: float, y: float) -> bool:
        return self.hit_test(x, y)

    def menu_panel_owner(self) -> Component:
        return self

    def menu_close_delay_ms(self) -> int:
        return int(max(0.0, self._submenu_close_delay) * 1000)

    def menu_on_subpanel_open(self, panel: "MenuPanel") -> None:
        """级联子面板打开：把子菜单 key 并入 open_keys（antd openKeys 语义）。"""
        item = panel.parent_item
        if item is None or item.key == _OVERFLOW_KEY:
            return
        if item.key not in self._open_keys:
            self._open_keys.append(item.key)
            if self._on_open_change:
                self._on_open_change(list(self._open_keys))

    def menu_on_subpanel_close(self, panel: "MenuPanel") -> None:
        """级联子面板关闭：从 open_keys 移除对应子菜单 key。"""
        item = panel.parent_item
        if item is None or item.key == _OVERFLOW_KEY:
            return
        if item.key in self._open_keys:
            self._open_keys.remove(item.key)
            if self._on_open_change:
                self._on_open_change(list(self._open_keys))

    # ==================== 面板交互协调 ====================

    def _on_panel_hover(self, panel: "MenuPanel", item: Optional[MenuItem]):
        """面板内 hover：更新菜单栏高亮并同步级联面板。"""
        controller = self._overlay
        if controller is None or not self._popup_open:
            return
        controller.cancel_auto_close()
        key = item.key if item is not None else None
        if key != self._hovered_key:
            self._set_hovered_key(key)
            self.request_repaint()
        if self._trigger_submenu_action != MenuTriggerAction.HOVER:
            # click 触发：面板内悬停不打开级联子菜单（点击标题才打开）
            return
        if controller.sync_subpanels(panel, item):
            self.request_repaint()

    def _on_panel_leave(self, panel: "MenuPanel", x: float, y: float):
        """面板 mouseleave：移入更深面板时保留父行高亮，移出全部区域后延迟关闭。"""
        controller = self._overlay
        if controller is None or not self._popup_open:
            return
        if x < 0 or y < 0:
            # 鼠标离开窗口客户区：立即关闭
            self._close_popup()
            return
        level = controller.level_of(panel)
        if level >= 0 and controller.point_in_panels(x, y, min_level=level + 1):
            # 移入本面板展开的子面板：父行保持高亮
            return
        if panel.hovered_index != -1:
            panel.hovered_index = -1
            panel.request_repaint()
        if controller.point_in_panels(x, y) or controller.point_in_bar(x, y):
            # 移入其他面板/菜单栏：由目标组件接管 hover
            return
        if self._trigger_submenu_action != MenuTriggerAction.HOVER:
            # click 触发：移出面板不自动关闭（由外点关闭）
            return
        controller.schedule_auto_close()

    def _on_popup_outside_press(self, x: float, y: float):
        """根面板外按下：菜单栏内选中/切换，其余区域关闭全部面板。"""
        if not self._popup_open:
            return
        if self.mode == MenuMode.HORIZONTAL:
            bar_item = self._bar_item_at_window(x, y)
            if bar_item is not None and not bar_item.disabled:
                if bar_item.children:
                    controller = self._overlay
                    root_panel = controller.root_panel if controller is not None else None
                    if root_panel is None or root_panel.parent_item is not bar_item:
                        self._open_popup(bar_item)
                        self._set_hovered_key(bar_item.key)
                        self.request_repaint()
                else:
                    self._select_leaf(bar_item.key)
                return
        self._close_popup()

    def _item_info(self, item: MenuItem, event=None) -> dict:
        """菜单项回调载荷（antd onClick / onSelect / onTitleClick 字段）。"""
        return {
            "key": item.key,
            "item": item,
            "key_path": self._key_path(item.key),
            "event": event,
            "domEvent": event,
        }

    def _fire_on_title_click(self, item: MenuItem, event=None) -> None:
        if self._on_title_click is not None:
            self._on_title_click(self._item_info(item, event))

    def _select_key(self, key: str, event=None):
        item = self._find_item_by_key(self._items, key)
        if item is None:
            return
        if self._on_click is not None:
            self._on_click(self._item_info(item, event))
        if not self._selectable:
            # selectable=False：不改变选中态，但仍关闭弹层（antd 行为）
            self._close_popup()
            self.request_repaint()
            return
        info = self._item_info(item, event)
        info["selected_keys"] = [key]
        if self._multiple:
            if key in self._selected_keys:
                self._selected_keys = [k for k in self._selected_keys if k != key]
                info["selected_keys"] = list(self._selected_keys)
                if self._on_deselect:
                    self._on_deselect(info)
            else:
                self._selected_keys = self._selected_keys + [key]
                info["selected_keys"] = list(self._selected_keys)
                if self._on_select:
                    self._on_select(info)
            # 多选保持弹层打开（antd multiple 不关闭弹层）
            self.request_repaint()
            return
        if self._selected_keys == [key]:
            # antd 单选语义：再次点击已选中项触发 onDeselect（选中态保持）
            info["selected_keys"] = list(self._selected_keys)
            if self._on_deselect:
                self._on_deselect(info)
            self._close_popup()
            self.request_repaint()
            return
        self._selected_keys = [key]
        if self._on_select:
            self._on_select(info)
        self._close_popup()
        self.request_repaint()

    def _key_path(self, key: str) -> List[str]:
        path: List[str] = []

        def walk(entries: List[MenuItem], trail: List[str]) -> bool:
            for entry in entries:
                current = trail + [entry.key]
                if entry.key == key:
                    path.extend(current)
                    return True
                if entry.children and walk(entry.children, current):
                    return True
            return False

        walk(self._items, [])
        return path

    def _toggle_open_key(self, key: str):
        """展开/收起 inline 子菜单：open_keys 立即更新，视觉做 motion-collapse。

        展开：一次性布局到最终高度（子块空间立即预留），内容由绘制期 clip /
        opacity 揭示；收起：动画期间保持展开态布局，收尾时一次性收缩（见
        ``_finish_inline_motion``）。两条路径的动画帧都不调用 ``request_layout``。
        """
        opening = key not in self._open_keys
        if opening:
            self._open_keys = self._open_keys + [key]
        else:
            self._open_keys = [k for k in self._open_keys if k != key]
        animated = self._start_inline_motion(key, opening)
        if self._on_open_change:
            self._on_open_change(list(self._open_keys))
        if opening or not animated:
            # 展开 / 无动画降级（reduced / off / 无 animation_manager）：
            # 一次性布局到最终高度，动画帧不再触发布局。
            self.request_layout()
        self.request_repaint()

    def _select_leaf(self, key: str, event=None):
        """选中叶子项（水平菜单栏与弹层面板通用）"""
        self._select_key(key, event)

    def _render_horizontal(self, context: IGraphicsContext):
        # 激活文字/指示条用 primary；悬停/展开背景用 fill_tertiary（antd 语义）。
        # 水平菜单激活态不铺底色，仅靠文字色与指示条区分。
        tokens = resolve_component_tokens("Menu")
        bg_color = tokens["bg"]
        primary_color = tokens["horizontal_item_selected_color"]
        hover_bg = tokens["horizontal_item_hover_bg"]
        horizontal_radius = float(tokens["horizontal_item_border_radius"])
        active_bar_width = float(tokens["active_bar_width"])
        active_bg = tokens["horizontal_item_selected_bg"]
        font_size = int(tokens["font_size"])
        item_h = self._get_item_height()
        metrics = menu_metrics()
        icon_gap = float(metrics["icon_gap"])
        icon_slot = float(metrics["icon_slot"])
        arrow_size = float(metrics["arrow_size"])
        hover_inset = float(metrics["hover_inset"])
        indicator_height = float(tokens["indicator_height"])

        bg_rect = Rect(0, 0, self.width, self.height)
        context.draw_rectangle(bg_rect, fill_color=bg_color)

        font = Font(size=font_size, weight=int(tokens["font_weight"]))
        active_font = Font(size=font_size, weight=int(tokens["selected_font_weight"]))

        for item, bx, bw in self._bar_layout_current():
            is_active = item.key in self._selected_keys or self._is_ancestor_of_active(item)
            controller = self._overlay
            root_panel = controller.root_panel if controller is not None else None
            is_open = (
                self._popup_open
                and root_panel is not None
                and root_panel.parent_item is item
            )
            is_hovered = item.key == self._hovered_key and not item.disabled
            danger = is_danger_item(item)

            # hover / 展开中：fill_tertiary 圆角背景（内缩自 hover_inset）；
            # danger 项 hover 使用 error_bg（与 inline / 弹层一致）
            if (is_hovered or is_open) and not item.disabled and not self.disabled:
                hover_rect = Rect(
                    bx + hover_inset / 2,
                    hover_inset / 2,
                    bw - hover_inset,
                    item_h - hover_inset,
                )
                hover_fill = tokens["item_danger_hover_bg"] if danger else hover_bg
                hover_progress = 1.0 if is_open else max(
                    0.0, min(1.0, self._hover_motion.value)
                )
                context.draw_rectangle(
                    hover_rect,
                    fill_color=lerp_color(bg_color, hover_fill, hover_progress),
                    radius=horizontal_radius,
                )

            if is_active and not item.disabled and not self.disabled and active_bg.a > 0:
                context.draw_rectangle(
                    Rect(bx, 0, bw, item_h),
                    fill_color=active_bg,
                    radius=horizontal_radius,
                )

            # 激活项（自身或子孙被选中）：文字 primary + 底部 2px 指示条（antd 水平菜单语义）
            if self.disabled or item.disabled:
                color_obj = tokens["item_disabled_color"]
            elif danger:
                if is_active:
                    color_obj = tokens["danger_item_selected_color"]
                elif is_hovered or is_open:
                    color_obj = tokens["danger_item_hover_color"]
                else:
                    color_obj = tokens["item_danger_color"]
            elif is_active:
                color_obj = tokens["horizontal_item_selected_color"]
            elif is_hovered or is_open:
                color_obj = tokens["horizontal_item_hover_color"]
            else:
                color_obj = tokens["item_color"]

            if is_active and not item.disabled and not self.disabled:
                # antd 水平指示条 inset = itemPaddingInline（不占满整项）；
                # activeBarWidth > 0 时改用居中指定宽度
                indicator_inset = menu_metrics()["item_pad_x"]
                if active_bar_width > 0:
                    indicator_x = bx + (bw - active_bar_width) / 2
                    indicator_w = active_bar_width
                else:
                    indicator_x = bx + indicator_inset
                    indicator_w = max(0.0, bw - indicator_inset * 2)
                indicator_rect = Rect(
                    indicator_x,
                    item_h - indicator_height,
                    indicator_w,
                    indicator_height,
                )
                context.draw_rectangle(indicator_rect, fill_color=primary_color)

            content_x = bx + menu_metrics()["item_pad_x"]
            if item.icon and self._show_icon:
                self._render_menu_icon(
                    context,
                    item.icon,
                    content_x,
                    (item_h - font_size) / 2,
                    icon_slot,
                    font_size,
                    active_font if is_active else font,
                    color_obj,
                )
                content_x += icon_slot + icon_gap

            label_rect = Rect(
                content_x,
                (item_h - font_size) / 2,
                self._label_width(item.label) + icon_gap,
                font_size,
            )
            context.draw_text(item.label, label_rect, active_font if is_active else font, color_obj)
            content_x += self._label_width(item.label)

            # 有子菜单的顶级项： Down 箭头提示浮层（独立空间，紧随文字之后）
            if item.children:
                arrow_color = color_obj
                paint_glyph_cached(
                    context,
                    self,
                    "submenu-arrow",
                    lambda: Down(size=arrow_size, color=arrow_color),
                    content_x + 2,
                    (item_h - arrow_size) / 2,
                    arrow_size,
                    color=arrow_color,
                )

    def _render_vertical(self, context: IGraphicsContext):
        # 激活背景用 primary_bg（T10 后 = AntD colorPrimaryBg）
        tokens = resolve_component_tokens("Menu")
        bg_color = tokens["bg"]
        primary_color = tokens["item_selected_color"]
        active_bg = tokens["item_selected_bg"]
        hover_bg = tokens["item_hover_bg"]
        item_radius = float(tokens["item_border_radius"])
        divider_color = tokens["divider"]
        divider_width = float(tokens["divider_width"])
        metrics = menu_metrics()
        if self._inline_indent is None:
            indent_px = float(metrics["indent"])
            base_indent = float(metrics["base_indent"])
        else:
            # antd inlineIndent：每级缩进可配置；首级仍用 metrics 基准缩进
            indent_px = float(self._inline_indent)
            base_indent = float(metrics["base_indent"])
        hover_inset = float(metrics["hover_inset"])
        arrow_size = float(metrics["arrow_size"])
        # 收起态图标槽宽（antd `calc(50% - 8px - marginXXS)`：16 图标 + 4 外边距）
        icon_slot_for_collapsed = float(tokens["collapsed_icon_size"])
        font_size_base = int(tokens["font_size"])

        bg_rect = Rect(0, 0, self.width, self.height)
        context.draw_rectangle(bg_rect, fill_color=bg_color)

        rows, blocks, _total = self._layout_inline_rows()
        font = Font(size=font_size_base, weight=int(tokens["font_weight"]))
        active_font = Font(size=font_size_base, weight=int(tokens["selected_font_weight"]))

        controller = self._overlay
        popup_root = controller.root_panel if (controller is not None and self._popup_open) else None

        # 展开/收起动画块：进入块时按 (clip 高度 + opacity) 套裁剪，退出时还原。
        # 行 y 已含“收起块把下方行绘制期上移”的位移；clip 高度 = 块高 * 进度，
        # 展开块从顶部揭示、收起块从底部裁掉（antd motion-collapse 语义），
        # 动画帧只改绘制期属性，绝不触发 request_layout（AGENTS §8.7 / ADR 0008）。
        active_stack: List[str] = []
        try:
            for i, (item, depth, iy, row_stack) in enumerate(rows):
                row_keys = [key for key, _progress in row_stack]
                common = 0
                while (
                    common < len(active_stack)
                    and common < len(row_keys)
                    and active_stack[common] == row_keys[common]
                ):
                    common += 1
                while len(active_stack) > common:
                    context.restore_clip()
                    context.restore()
                    active_stack.pop()
                for key, progress in row_stack[common:]:
                    block_top, block_h = blocks.get(key, (iy, 0.0))
                    reveal = max(0.0, min(1.0, progress))
                    context.save()
                    context.save_clip()
                    context.clip_rect(0, block_top, self.width, max(0.0, block_h * reveal))
                    opacity = 1.0
                    for _stack_key, stack_progress in row_stack:
                        opacity *= max(0.0, min(1.0, stack_progress))
                    context.set_opacity(opacity)
                    active_stack.append(key)

                item_h = self._row_height(item, depth)

                # 独立分割项（空标签 + divided）：整行就是一根线（垂直居中）
                if self._is_divider_item(item):
                    context.draw_rectangle(
                        Rect(
                            2 * hover_inset,
                            iy + (item_h - divider_width) / 2,
                            self.width - 4 * hover_inset,
                            divider_width,
                        ),
                        fill_color=divider_color,
                    )
                    continue

                is_active = item.key in self._selected_keys
                is_ancestor_active = not is_active and self._is_ancestor_of_active(item)
                is_hovered = item.key == self._hovered_key
                # 浮层模式（vertical / 收起）：弹层打开期间父项保持高亮（antd -active 语义）
                is_open = (
                    self._uses_popup_submenus()
                    and popup_root is not None
                    and popup_root.parent_item is item
                )

                # 分割线（divided 项顶部，首行不画）
                if item.divided and i > 0:
                    context.draw_rectangle(
                        Rect(2 * hover_inset, iy, self.width - 4 * hover_inset, divider_width),
                        fill_color=divider_color,
                    )

                danger = is_danger_item(item)
                # 激活项：primary_bg 圆角背景 + rounded corners（danger 用 danger 选中底）
                if is_active:
                    active_rect = Rect(
                        hover_inset, iy + 2, self.width - 2 * hover_inset, item_h - 4
                    )
                    active_fill = tokens["danger_item_selected_bg"] if danger else active_bg
                    context.draw_rectangle(active_rect, fill_color=active_fill, radius=item_radius)

                # hover：fill_tertiary 圆角背景；danger 项使用 error_bg；展开态用 activeBg
                if (is_hovered or is_open) and not is_active and not item.disabled and not self.disabled:
                    hover_rect = Rect(
                        hover_inset, iy + 2, self.width - 2 * hover_inset, item_h - 4
                    )
                    if danger:
                        hover_fill = tokens["danger_item_hover_bg"] if not is_open else tokens["danger_item_active_bg"]
                    else:
                        hover_fill = tokens["item_active_bg"] if is_open else hover_bg
                    hover_progress = 1.0 if is_open else max(
                        0.0, min(1.0, self._hover_motion.value)
                    )
                    context.draw_rectangle(
                        hover_rect,
                        fill_color=lerp_color(bg_color, hover_fill, hover_progress),
                        radius=item_radius,
                    )

                # disabled：text_disabled；danger：error / hover / selected 分态
                if self.disabled or item.disabled:
                    color_obj = tokens["item_disabled_color"]
                elif danger:
                    if is_active:
                        color_obj = tokens["danger_item_selected_color"]
                    elif is_hovered or is_open:
                        color_obj = tokens["danger_item_hover_color"]
                    else:
                        color_obj = tokens["item_danger_color"]
                elif is_active or is_ancestor_active:
                    color_obj = primary_color
                elif is_hovered or is_open:
                    # antd `itemHoverColor: colorText`（垂直 / 内联）；水平模式才用主色
                    # （`horizontalItemHoverColor: colorPrimary`）。
                    color_obj = (
                        tokens["horizontal_item_hover_color"]
                        if self._mode is MenuMode.HORIZONTAL
                        else tokens["item_hover_color"]
                    )
                else:
                    color_obj = tokens["item_color"]  # antd：未选中 = colorText

                # 缩进：base_indent + depth * indent（menu schema indent/base_indent）
                indent: float = depth * indent_px + base_indent
                if self.inline_collapsed:
                    # antd 收起态图标居中：`calc(50% - 8px - marginXXS)`
                    indent = (self.collapsed_width - icon_slot_for_collapsed) / 2

                use_font = active_font if is_active else font

                if self.inline_collapsed and item.icon and self._show_icon:
                    self._render_menu_icon(
                        context,
                        item.icon,
                        indent - 8,
                        iy + (item_h - font_size_base) / 2,
                        icon_slot_for_collapsed,
                        font_size_base,
                        use_font,
                        color_obj,
                    )
                elif self.inline_collapsed:
                    label_rect = Rect(
                        indent - 4,
                        iy + (item_h - font_size_base) / 2,
                        8,
                        font_size_base,
                    )
                    context.draw_text(item.label[0], label_rect, use_font, color_obj)
                else:
                    label_x = indent
                    if item.icon and self._show_icon:
                        self._render_menu_icon(
                            context,
                            item.icon,
                            label_x,
                            iy + (item_h - font_size_base) / 2,
                            font_size_base + 4,
                            font_size_base,
                            use_font,
                            color_obj,
                        )
                        label_x += font_size_base + 8
                    elif depth > 0 and self._show_icon:
                        # 显示图标时：无图标的子项偏移一个图标宽度，与有图标项的文字对齐
                        # 不显示图标（show_icon=False）：纯文字布局，文字直接从缩进处开始
                        label_x += font_size_base + 8
                    # 长标签按可用宽度省略（antd inline text-overflow: ellipsis 语义）
                    right_reserve = 20.0
                    if item.children and self.mode == MenuMode.INLINE:
                        right_reserve += arrow_size + 4
                    label_max_w = max(8.0, self.width - label_x - right_reserve)
                    label_text = ellipsize_text(item.label, font_size_base, label_max_w)
                    label_rect = Rect(
                        label_x,
                        iy + (item_h - font_size_base) / 2,
                        min(self._label_width(label_text) + 4, label_max_w),
                        font_size_base,
                    )
                    context.draw_text(label_text, label_rect, use_font, color_obj)

                    if item.children:
                        arrow_s = arrow_size
                        arrow_color = tokens["arrow"]
                        arrow_x = self.width - 20
                        arrow_y = iy + (item_h - arrow_s) / 2
                        glyph_key: Tuple[object, ...] = ("submenu-arrow-right",)
                        angle = 0.0
                        if self.mode == MenuMode.INLINE and not self._inline_collapsed:
                            # 展开箭头绘制期旋转：Right 图标按进度旋转 90° → Down
                            progress = max(0.0, min(1.0, self._inline_progress(item.key)))
                            angle = 90.0 * progress
                        if angle != 0.0:
                            context.save()
                            context.rotate(angle, arrow_x + arrow_s / 2, arrow_y + arrow_s / 2)
                        paint_glyph_cached(
                            context,
                            self,
                            glyph_key,
                            lambda: Right(size=arrow_s, color=arrow_color),
                            arrow_x,
                            arrow_y,
                            arrow_s,
                            color=arrow_color,
                        )
                        if angle != 0.0:
                            context.restore()
        finally:
            while active_stack:
                context.restore_clip()
                context.restore()
                active_stack.pop()
