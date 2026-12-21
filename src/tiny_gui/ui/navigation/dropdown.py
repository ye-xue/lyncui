"""Dropdown 下拉菜单（触发器 + 复用 Menu 的纵向菜单浮层）。

- child: 触发器组件；menu: 菜单项列表（或 ``{"items": [...]}``）
- trigger: 触发方式，接受 ``"click"`` / ``"hover"`` 或其序列（多触发）
- menu items: MenuItem（danger / disabled / divided / children 级联子菜单）
- 子菜单为 Menu 的 ``vertical`` 模式：悬停父项向右弹出级联面板（antd 语义），
  级联、延迟关闭、面板内滚动复用 ``MenuPanelController``
- 菜单项超出可用高度时面板内滚动（``ScrollView``），面板高度按锚点上下
  较大一侧收敛，不溢出窗口
- 回调：``on_select`` / ``on_title_click`` / ``on_open_change``；点击子菜单标题
  （含 ``children`` 的父项）触发 ``on_title_click``，载荷同 Menu（antd onTitleClick）
- 受控 open（``open=True/False`` + ``on_open_change``），placement 支持
  bottomLeft / bottom / bottomRight / topLeft / top / topRight
"""

from typing import TYPE_CHECKING, Any, Callable, FrozenSet, List, Optional, Tuple, Union, cast

from ...core import Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from .._metrics import dropdown_metrics, resolve_component_tokens
from .._trigger_modes import TriggerSelection, normalize_trigger_modes
from ..core import BoxConstraints, Component
from ..enums import TriggerMode
from ..feedback._shadow import paint_shadow_group, shadow_group_bounds
from ..layouts import Container, ScrollView
from ..overlay.anchored_panel import AnchoredPanel
from ..overlay.placement import OverlaySide
from ._menu_items import MenuItem
from .menu import Menu

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ._menu_panel import MenuPanel

__all__ = ["Dropdown"]

_PLACEMENTS = {
    "bottomLeft": (OverlaySide.BOTTOM, "start"),
    "bottom": (OverlaySide.BOTTOM, "center"),
    "bottomRight": (OverlaySide.BOTTOM, "end"),
    "topLeft": (OverlaySide.TOP, "start"),
    "top": (OverlaySide.TOP, "center"),
    "topRight": (OverlaySide.TOP, "end"),
}

_DROPDOWN_TRIGGERS = frozenset({TriggerMode.CLICK, TriggerMode.HOVER})

_CLOSE_DELAY_MS = 140


class _DropdownMenu(Menu):
    """Dropdown 内嵌菜单：纵向模式，子菜单为右侧级联浮层（antd Dropdown 语义）。

    与外层 Dropdown 协调三件事：
    - 移入级联面板视为仍在 Dropdown 内，取消悬停触发的延迟关闭；
    - 外点落在 Dropdown 面板 / 触发器内时只收起级联（由触发器自身切换开合，
      避免同一次点击先关后开）；
    - 外点落在全部面板之外时连同 Dropdown 一起关闭。
    """

    def __init__(self, dropdown: "Dropdown", **kwargs):
        self._dropdown = dropdown
        super().__init__(**kwargs)
        # 与 ContextMenu 同语义：焦点被 Tab / 程序化转移离开菜单时收起面板
        self.on(EventType.FOCUS_OUT, self._handle_focus_out)

    def _handle_focus_out(self, event) -> None:
        self._dropdown._on_menu_focus_out()

    def menu_outside_press(self, x: float, y: float) -> None:
        super().menu_outside_press(x, y)
        if not self._dropdown._point_in_panel_or_trigger(x, y):
            self._dropdown._request_open(False)

    def menu_on_panel_hover(self, panel: "MenuPanel", item: Optional[MenuItem]) -> None:
        super().menu_on_panel_hover(panel, item)
        self._dropdown._cancel_pending_close()

    def menu_on_panel_leave(self, panel: "MenuPanel", x: float, y: float) -> None:
        super().menu_on_panel_leave(panel, x, y)
        self._dropdown._on_menu_panel_leave(x, y)

    # ==================== 键盘焦点 ====================

    def _on_focus_in(self, event=None) -> None:
        super()._on_focus_in(event)
        self._ensure_focus_visible()

    def _move_focus(self, step: int) -> None:
        super()._move_focus(step)
        self._ensure_focus_visible()

    def _ensure_focus_visible(self) -> None:
        """键盘焦点项滚入面板视口（复用 ScrollView 的偏移，不另建滚动）。"""
        panel = self._dropdown._panel
        if panel is None or self._focus_key is None:
            return
        item = next((entry for entry in self._items if entry.key == self._focus_key), None)
        if item is None:
            return
        scroll = panel.scroll
        top = self._item_row_top(item)
        bottom = top + self._row_height(item, 0)
        target = scroll.scroll_offset
        if top < target:
            target = top
        elif bottom > target + scroll.height:
            target = bottom - scroll.height
        target = max(0.0, min(target, scroll.max_scroll))
        if target != scroll.scroll_offset:
            scroll.scroll_offset = target


class _DropdownPanel(AnchoredPanel):
    def __init__(self, dropdown: "Dropdown", *, side: OverlaySide, cross_axis_align: str):
        super().__init__(
            dropdown,
            anchor=dropdown,
            preferred_side=side,
            gap=4.0,
            margin=4.0,
            cross_axis_align=cross_axis_align,
            dismiss_on_outside_click=True,
        )
        self._dropdown = dropdown
        self.menu = _DropdownMenu(
            dropdown,
            items=list(dropdown._menu_items),
            mode="vertical",
            on_select=dropdown._on_menu_select,
            on_title_click=dropdown._on_menu_title_click,
        )
        self.scroll = ScrollView(child=self.menu)
        self.container = Container(
            child=self.scroll,
            width=dropdown.menu_width,
            alignment="top_left",
        )
        self._sync_surface()
        self.add_child(self.container)
        self.on(EventType.MOUSE_ENTER, lambda e: dropdown._cancel_pending_close())
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)

    def _handle_mouse_leave(self, event) -> None:
        """移出面板：移入触发器 / 级联面板时不关闭，其余位置走延迟关闭。"""
        mouse = getattr(event, "mouse", None)
        if mouse is not None and self._dropdown._point_in_open_surfaces(
            float(mouse.x), float(mouse.y)
        ):
            return
        self._dropdown._schedule_close()

    def _sync_surface(self) -> None:
        """按当前主题刷新浮层表面（B3-1：Dropdown 面板跨主题不得冻结）。

        面板关闭只隐藏、不销毁（同一实例复用），因此颜色 / 圆角 / 内边距必须
        在每次 layout 重新读取，不能在构造期把 ``current_theme`` 快照进 Container。
        表面语言 = bg_elevated + 次级阴影 + 表面圆角（阴影由面板自身绘制）。
        """
        tokens = resolve_component_tokens("Dropdown")
        container = self.container
        container.bg_color = tokens["panel_bg"]
        container.border_color = None
        container.border_width = 0
        container.border_radius = int(tokens["border_radius"])
        container.padding = dropdown_metrics()["padding"]

    def _on_overlay_outside_press(self, x: float, y: float):
        self._dropdown._request_open(False)

    def _available_height(self) -> Optional[float]:
        """面板可用高度：锚点上下取较大一侧（与 Menu 弹层的限高口径一致）。"""
        window = self._dropdown.get_root_window()
        if window is None:
            return None
        placement = self.overlay_placement
        if placement is None:
            return None
        rect = placement.anchor_rect()
        if rect is None:
            return None
        _ax, ay, _aw, ah = rect
        above = ay - self.gap - self.margin
        below = float(window.height) - (ay + ah) - self.gap - self.margin
        return max(0.0, above, below)

    def _close_menu_popups(self) -> None:
        """收起内嵌菜单的级联浮层（Dropdown 关闭 / 重建前先收子面板）。"""
        self.menu._close_popup(animate=False)

    def dispose_panel(self) -> None:
        self._close_menu_popups()
        super().dispose_panel()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self._sync_surface()
        pad_v = self.container.padding_top + self.container.padding_bottom
        _pref_w, pref_h = self.menu.get_preferred_size()
        limit = self._available_height()
        # 内容不足时收缩到内容高度；超出时收敛到可用高度，剩余部分由 ScrollView 滚动
        viewport_h = pref_h if limit is None else min(pref_h, max(0.0, limit - pad_v))
        box_h = min(viewport_h + pad_v, constraints.max_height)
        child_w, child_h = self.container.layout(
            BoxConstraints.loose(constraints.max_width, box_h)
        )
        self.width, self.height = constraints.constrain(child_w, child_h)
        self.container.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        # 次级阴影先于面板表面绘制（浮层条目内部局部坐标；pose 变换由基类施加）
        paint_shadow_group(
            context,
            Rect(0.0, 0.0, self.width, self.height),
            float(resolve_component_tokens("Dropdown")["border_radius"]),
        )
        self.container.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：pose 绘制范围 ∪ 次级阴影外扩（AGENTS §18）。"""
        left, top, width, height = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height)
        right = max(left + width, sx + sw)
        bottom = max(top + height, sy + sh)
        left = min(left, sx)
        top = min(top, sy)
        return (left, top, right - left, bottom - top)


class Dropdown(Component):
    """下拉菜单（触发器 + 纵向 Menu 浮层）。

    菜单项支持 ``MenuItem.children`` 级联子菜单：悬停父项向右弹出子面板，
    与 Menu 的 ``vertical`` 模式共用级联 / 延迟关闭 / 面板内滚动设施。
    菜单项较多时面板高度收敛到锚点可用空间，内部滚动。
    打开后焦点进入菜单：↑↓ 移动、→ 展开子菜单、← 收起、Enter 选中、
    Esc 先收级联面板再关 Dropdown；关闭时归还打开前的焦点。

    用法::

        Dropdown(
            child=Button(text="操作"),
            menu=[
                MenuItem("edit", "编辑"),
                MenuItem("more", "更多", children=[
                    MenuItem("copy", "复制"),
                    MenuItem("move", "移动"),
                ]),
                MenuItem("delete", "删除", divided=True, **{"danger": True}),
            ],
            trigger="click",
            on_select=lambda key, item: print(key),
        )
    """

    def __init__(
        self,
        child: Component,
        menu: Optional[Union[List[Union[MenuItem, dict]], dict]] = None,
        trigger: TriggerSelection = "click",
        placement: str = "bottomLeft",
        open: Optional[bool] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        on_select: Optional[Callable[[str, MenuItem], None]] = None,
        on_title_click: Optional[Callable] = None,
        menu_width: int = 160,
        disabled: bool = False,
        **kwargs,
    ):
        """
        Args:
            child: 触发器组件（Button / Text / 任意组件）
            menu: 菜单项列表（MenuItem 或 {label, key, disabled, divided, danger} 字典），
                也接受 ``{"items": [...]}``；MenuItem.children 为级联子菜单
            trigger: 触发方式（``"click"`` / ``"hover"`` 或其序列）
            placement: 弹出位置（bottomLeft / bottom / bottomRight / topLeft / top / topRight）
            open: 受控开关（None 非受控；True/False 受控）
            on_open_change: 开合请求回调（受控模式必须自行更新 open）
            on_select: 菜单项选中回调 ``(key, MenuItem)``（含级联子项）
            on_title_click: 子菜单标题点击回调（antd onTitleClick），接收 info 字典
                （key / item / key_path / event / domEvent），载荷同 Menu
            menu_width: 菜单浮层宽度
            disabled: 是否禁用
        """
        super().__init__(**kwargs)
        if not isinstance(child, Component):
            raise TypeError("Dropdown.child 必须是 Component")
        if placement not in _PLACEMENTS:
            raise ValueError(f"未知 placement {placement!r}，可用: {sorted(_PLACEMENTS)}")

        self._child: Component = child
        self.add_child(child)
        self._menu_items: List[MenuItem] = self._normalize_menu(menu)
        self._triggers = normalize_trigger_modes(
            trigger, allowed=_DROPDOWN_TRIGGERS, param_name="Dropdown.trigger"
        )
        self._placement = placement
        self._open_setting: Optional[bool] = None
        self._open_state = False
        self._on_open_change = on_open_change
        self._on_select = on_select
        self._on_title_click = on_title_click
        self._menu_width = max(80, int(menu_width))
        self._disabled = bool(disabled)
        self._panel: Optional[_DropdownPanel] = None
        self._close_timer_id: Optional[int] = None
        # 打开前持有焦点的组件：关闭时归还（用户已改点其他组件则不抢回）
        self._previous_focus: Optional[Component] = None
        # 归还焦点期间菜单会收到 FOCUS_OUT：不得反向触发关闭
        self._suppress_focus_close = False

        # 经 property setter 赋值：支持 open=<signal> 的响应式受控绑定
        self.open = cast(Any, open)

        self.on(EventType.MOUSE_CLICK, self._handle_trigger_click)
        # ENTER / LEAVE 用目标阶段：捕获阶段会收到子组件自身的 LEAVE，
        # 把「移入触发器子组件」误判为整体移出（红线 8）。DOM 语义下容器
        # 只在自己的有效悬停区域进出时收到 ENTER/LEAVE。
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    # ==================== 配置 ====================

    @staticmethod
    def _normalize_menu(
        menu: Optional[Union[List[Union[MenuItem, dict]], dict]],
    ) -> List[MenuItem]:
        if menu is None:
            raw_items: List[Union[MenuItem, dict]] = []
        elif isinstance(menu, dict):
            unknown = set(menu) - {"items"}
            if unknown:
                raise ValueError(f"Dropdown.menu 不支持键 {sorted(unknown)}，仅支持 'items'")
            raw_items = list(menu.get("items") or [])
        elif isinstance(menu, (list, tuple)):
            raw_items = list(menu)
        else:
            raise TypeError(
                f"Dropdown.menu 只接受列表或 {{'items': [...]}}，收到 {type(menu).__name__}"
            )

        normalized: List[MenuItem] = []
        for item in raw_items:
            if isinstance(item, MenuItem):
                normalized.append(item)
            elif isinstance(item, dict):
                data = dict(item)
                danger = bool(data.pop("danger", False))
                entry = MenuItem.from_dict(data)
                if danger:
                    entry.extra["danger"] = True
                normalized.append(entry)
            else:
                raise TypeError(
                    f"Dropdown.menu 只接受 MenuItem 或字典，收到 {type(item).__name__}"
                )
        return normalized

    @property
    def child(self) -> Component:
        """触发器组件。"""
        return self._child

    @child.setter
    def child(self, value: Component):
        if not isinstance(value, Component):
            raise TypeError("Dropdown.child 必须是 Component")
        if value is self._child:
            return
        previous = self._child
        self._child = value
        self.replace_child(previous, value)

    @property
    def menu(self) -> List[MenuItem]:
        return list(self._menu_items)

    @menu.setter
    def menu(self, value: Optional[Union[List[Union[MenuItem, dict]], dict]]):
        self._menu_items = self._normalize_menu(value)
        if self._panel is not None:
            # 级联面板引用旧 items：换数据前先收起，避免悬停行列与面板内容错位
            self._panel._close_menu_popups()
            self._panel.menu.items = list(self._menu_items)
        self.request_repaint()

    @property
    def trigger(self) -> FrozenSet[TriggerMode]:
        return self._triggers

    @trigger.setter
    def trigger(self, value: TriggerSelection):
        converted = normalize_trigger_modes(
            value, allowed=_DROPDOWN_TRIGGERS, param_name="Dropdown.trigger"
        )
        if self._triggers == converted:
            return
        self._triggers = converted
        if TriggerMode.CLICK not in converted:
            self._request_open(False)

    @property
    def placement(self) -> str:
        return self._placement

    @placement.setter
    def placement(self, value: str):
        if value not in _PLACEMENTS:
            raise ValueError(f"未知 placement {value!r}，可用: {sorted(_PLACEMENTS)}")
        if self._placement == value:
            return
        self._placement = value
        if self._panel is not None:
            self._panel.dispose_panel()
            self._panel = None
            self._open_state = False
        self.request_repaint()

    @property
    def menu_width(self) -> int:
        return self._menu_width

    @menu_width.setter
    def menu_width(self, value: int):
        normalized = max(80, int(value))
        if self._menu_width == normalized:
            return
        self._menu_width = normalized
        if self._panel is not None:
            self._panel.container.preferred_width = normalized
            self._panel.request_layout()

    @property
    def open(self) -> bool:
        if self._open_setting is not None:
            return bool(self._open_setting)
        return self._open_state

    @open.setter
    def open(self, value: Optional[bool]):
        self._open_setting = value
        if value is not None:
            self._apply_open(bool(value))

    @property
    def on_open_change(self) -> Optional[Callable[[bool], None]]:
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value: Optional[Callable[[bool], None]]):
        self._on_open_change = value

    @property
    def on_select(self) -> Optional[Callable[[str, MenuItem], None]]:
        return self._on_select

    @on_select.setter
    def on_select(self, value: Optional[Callable[[str, MenuItem], None]]):
        self._on_select = value

    @property
    def on_title_click(self) -> Optional[Callable]:
        """子菜单标题点击回调（antd onTitleClick），载荷同 Menu 的 info 字典。"""
        return self._on_title_click

    @on_title_click.setter
    def on_title_click(self, value: Optional[Callable]):
        self._on_title_click = value

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        if value:
            self._request_open(False)
        self.request_repaint()

    # ==================== 开合 ====================

    def _request_open(self, next_open: bool) -> None:
        if self._disabled and next_open:
            return
        if self._open_setting is not None:
            # 受控：只发请求，由父层更新 open
            if self._on_open_change is not None and next_open != self.open:
                self._on_open_change(next_open)
            return
        self._set_open_state(next_open)

    def _apply_open(self, next_open: bool) -> None:
        if next_open == self._open_state and next_open == (self._panel is not None and self._panel.visible):
            return
        self._set_open_state(next_open)

    def _set_open_state(self, next_open: bool) -> None:
        if next_open:
            self._cancel_pending_close()
            reopening = not self._open_state
            if self._panel is None:
                side, align = _PLACEMENTS[self._placement]
                self._panel = _DropdownPanel(self, side=side, cross_axis_align=align)
            if reopening:
                # 重新打开从列表顶部开始（面板实例复用，滚动偏移不继承）
                self._panel.scroll.scroll_offset = 0.0
            self._panel.open_panel()
            self._open_state = True
            self._take_menu_focus()
        else:
            # 先归还焦点再启动退场：菜单卸载会清空焦点，之后无法判断归属
            self._restore_focus()
            if self._panel is not None:
                self._panel._close_menu_popups()
                if self._panel.visible:
                    self._panel.close()
            self._open_state = False
        self.request_repaint()

    # ==================== 焦点归属 ====================

    def _take_menu_focus(self) -> None:
        """打开后把焦点交给内嵌 Menu（方向键 / Enter / Esc 由 Menu 既有设施处理）。"""
        panel = self._panel
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if panel is None or focus_manager is None:
            return
        current = focus_manager.get_focused_component()
        if current is not None and not self._focus_within_panel(current, panel):
            self._previous_focus = current
        focus_manager.request_focus(panel.menu)

    def _restore_focus(self) -> None:
        """关闭时归还打开前的焦点；焦点已被用户移出本面板则不抢回。"""
        panel = self._panel
        previous = self._previous_focus
        self._previous_focus = None
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if panel is None or focus_manager is None:
            return
        focused = focus_manager.get_focused_component()
        if focused is None or not self._focus_within_panel(focused, panel):
            return
        target = previous if previous is not None and getattr(previous, "_is_mounted", False) else self
        self._suppress_focus_close = True
        try:
            focus_manager.request_focus(target)
        finally:
            self._suppress_focus_close = False

    def _on_menu_focus_out(self) -> None:
        """菜单失焦（Tab / 程序化转移）时收起 Dropdown。

        与 ContextMenu 的 ``FOCUS_OUT`` 一致；两种豁免：
        - 归还焦点（关闭路径自己触发）不反向关闭；
        - 焦点被清空（点击空白 / 触发器 clear_focus）交给外点与触发器逻辑处理，
          否则同一次点击会先关后开。
        """
        if self._suppress_focus_close or not self.open:
            return
        panel = self._panel
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if panel is None or focus_manager is None:
            return
        focused = focus_manager.get_focused_component()
        if focused is None or self._focus_within_panel(focused, panel):
            return
        self._request_open(False)

    @staticmethod
    def _focus_within_panel(focused: Component, panel: "_DropdownPanel") -> bool:
        """焦点是否落在 Dropdown 面板子树内（含内嵌 Menu 与级联面板）。"""
        node: Optional[Component] = focused
        while node is not None:
            if node is panel or node is panel.menu:
                return True
            node = getattr(node, "logical_parent", None)
        return False

    def _on_menu_select(self, info: Any) -> None:
        key = info.get("key") if isinstance(info, dict) else None
        item = self._find_menu_item(key) if key is not None else None
        self._request_open(False)
        if item is not None and self._on_select is not None:
            self._on_select(item.key, item)

    def _on_menu_title_click(self, info: Any) -> None:
        """内嵌菜单的子菜单标题点击转发（读当前回调，支持运行期替换）。"""
        if self._on_title_click is not None:
            self._on_title_click(info)

    def _find_menu_item(self, key: str) -> Optional[MenuItem]:
        """按键查找菜单项（含级联子项）。"""

        def walk(entries: List[MenuItem]) -> Optional[MenuItem]:
            for entry in entries:
                if entry.key == key:
                    return entry
                if entry.children:
                    found = walk(entry.children)
                    if found is not None:
                        return found
            return None

        return walk(self._menu_items)

    # ==================== 浮层区域判定 ====================

    def _point_in_panel(self, x: float, y: float) -> bool:
        panel = self._panel
        if panel is None or not panel.visible:
            return False
        ax, ay = panel.get_absolute_position()
        return ax <= x < ax + panel.width and ay <= y < ay + panel.height

    def _point_in_panel_or_trigger(self, x: float, y: float) -> bool:
        """窗口坐标是否落在 Dropdown 面板或触发器内（不含级联子面板）。"""
        return self.hit_test(x, y) or self._point_in_panel(x, y)

    def _point_in_open_surfaces(self, x: float, y: float) -> bool:
        """窗口坐标是否落在触发器 / Dropdown 面板 / 任一菜单级联面板内。"""
        if self._point_in_panel_or_trigger(x, y):
            return True
        panel = self._panel
        if panel is None:
            return False
        controller = panel.menu.menu_controller()
        return controller is not None and controller.point_in_panels(x, y)

    def _on_menu_panel_leave(self, x: float, y: float) -> None:
        """鼠标离开级联面板：未移入触发器 / 面板 / 其他级联面板时延迟关闭。"""
        if TriggerMode.HOVER not in self._triggers:
            return
        if x < 0 or y < 0 or self._point_in_open_surfaces(x, y):
            return
        self._schedule_close()

    # ==================== 触发器交互 ====================

    def _is_trigger_target(self, target) -> bool:
        """事件目标是否属于触发器子树（浮层沿 logical_parent 冒泡回 Dropdown）。"""
        if target is self:
            return True
        node = target
        while node is not None and node is not self:
            if node is self._child:
                return True
            node = getattr(node, "logical_parent", None)
        return False

    def _handle_trigger_click(self, event):
        if self._disabled:
            return
        # 菜单面板 / 级联面板的点击会沿 logical_parent 冒泡到这里：只处理触发器自身
        if not self._is_trigger_target(getattr(event, "target", None)):
            return
        if TriggerMode.CLICK in self._triggers:
            self._request_open(not self.open)

    def _handle_mouse_enter(self, event):
        if TriggerMode.HOVER not in self._triggers or self._disabled:
            return
        self._cancel_pending_close()
        self._request_open(True)

    def _handle_mouse_leave(self, event):
        if TriggerMode.HOVER not in self._triggers:
            return
        if self._panel is not None and self._panel.visible:
            self._schedule_close()
        else:
            self._request_open(False)

    def _handle_key_down(self, event):
        if not hasattr(event, "key") or not event.key:
            return
        if event.key.key_name in ("Escape", "Esc") and self.open:
            self._request_open(False)
            event.stop_propagation()

    def _schedule_close(self) -> None:
        if TriggerMode.HOVER not in self._triggers or self._open_setting is not None:
            return
        root = self.get_root_window()
        timer_manager = getattr(root, "timer_manager", None) if root is not None else None
        self._cancel_pending_close()
        if timer_manager is not None:
            self._close_timer_id = timer_manager.set_timer(self._close_after_delay, _CLOSE_DELAY_MS)
        else:
            self._set_open_state(False)

    def _close_after_delay(self) -> None:
        self._close_timer_id = None
        self._request_open(False)

    def _cancel_pending_close(self) -> None:
        if self._close_timer_id is None:
            return
        root = self.get_root_window()
        timer_manager = getattr(root, "timer_manager", None) if root is not None else None
        if timer_manager is not None:
            timer_manager.kill_timer(self._close_timer_id)
        self._close_timer_id = None

    # ==================== 布局 / 绘制 ====================

    def on_mount(self):
        super().on_mount()
        if self._open_setting is not None and self._open_setting:
            self._set_open_state(True)

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._child.get_preferred_size()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width, height = self._child.layout(constraints)
        self._child.set_bounds_internal(0, 0, width, height)
        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        self._child.paint(context)

    def on_unmount(self):
        self._cancel_pending_close()
        if self._panel is not None:
            self._panel.dispose_panel()
            self._panel = None
        self._open_state = False
        super().on_unmount()
