"""Dropdown 下拉菜单（触发器 + 复用 MenuPanel 的纵向菜单浮层）。

- child: 触发器组件；menu: 菜单项列表（或 ``{"items": [...]}``）
- trigger: 触发方式，接受 ``"click"`` / ``"hover"`` 或其序列（多触发）
- menu items: MenuItem（danger / disabled / divided / children 级联子菜单）
- 几何走独立 ``dropdown`` schema（对齐 antd Dropdown：32px 紧凑行高、面板上下留白 4、
  行间距 0、行内缩 4、item 圆角 4），不复用 Menu 的 40px 行高与 4px 行间距
- 根面板与各级子菜单都是同一个 ``MenuPanel``：行绘制、hover / danger / disabled、
  选中配色、滚动条与进出场动效不再经过内嵌 Menu 的第二套绘制
- 根面板由 ``MenuPanelController`` 显式采用：悬停父项向右弹出级联子面板，
  级联、延迟关闭、面板内滚动统一由控制器协调
- 菜单项超出可用高度时面板内滚动，面板高度按锚点上下较大一侧收敛，不溢出窗口
- 回调：``on_select`` / ``on_title_click`` / ``on_open_change``；点击子菜单标题
  （含 ``children`` 的父项）触发 ``on_title_click``，载荷同 Menu（antd onTitleClick）
- 受控 open（``open=True/False`` + ``on_open_change``），placement 支持
  bottomLeft / bottom / bottomRight / topLeft / top / topRight
"""

from typing import Any, Callable, FrozenSet, List, Optional, Tuple, Union, cast

from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import dropdown_metrics, overlay_metrics, resolve_component_tokens
from .._trigger_modes import TriggerSelection, normalize_trigger_modes
from ..core import BoxConstraints, Component
from ..enums import TriggerMode
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._menu_items import MenuItem
from ._menu_panel import MenuPanel, MenuPanelController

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


class _DropdownKeyHost:
    """Dropdown 面板的焦点 / 键盘适配：事实（焦点归属）交回触发器。"""

    def __init__(self, dropdown: "Dropdown"):
        self._dropdown = dropdown

    def _handle_menu_key_event(self, event) -> None:
        if self._dropdown.open:
            self._dropdown._handle_menu_key_event(event)

    def _menu_focus_out(self, event) -> None:
        if getattr(event, "target", None) is not getattr(event, "current_target", None):
            return
        target = getattr(event, "target", None)
        if target is None or target.keyboard_host is not self:
            return
        self._dropdown._menu_focus_changed()

    def menu_is_open(self) -> bool:
        return self._dropdown.menu_is_open()

    def menu_close_panels(self) -> None:
        self._dropdown._request_open(False)

    def _restore_menu_focus(self) -> None:
        self._dropdown._restore_focus()

    def _move_focused_row(self, step: int) -> bool:
        return self._dropdown._move_focused_row(step)

    def _sync_focus_to_deepest(self) -> None:
        self._dropdown._sync_focus_to_deepest()

    def _before_menu_arrow_command(self) -> None:
        self._dropdown._before_menu_arrow_command()

    def _after_menu_arrow_command(self) -> None:
        self._dropdown._after_menu_arrow_command()

    def _focused_row(self) -> int:
        panel = self._dropdown._panel
        if panel is None or self._dropdown._focus_key is None:
            return -1
        for index, item in enumerate(panel.items):
            if item.key == self._dropdown._focus_key:
                return index
        return -1


def _text_width(text: str, font_size: float) -> float:
    """复用 MenuPanel 的文本测量口径（避免 Dropdown 自造宽度估算）。"""
    from ._menu_items import menu_text_width

    return menu_text_width(text, font_size)


class Dropdown(Component):
    """下拉菜单（触发器 + 根/子菜单共用的纵向 ``MenuPanel`` 浮层）。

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
        self._panel: Optional[MenuPanel] = None
        self._controller: Optional[MenuPanelController] = None
        self._close_timer_id: Optional[int] = None
        # 键盘游标是 Dropdown 的 roving focus（与 Menu 同一语义）；
        # 面板只负责绘制与 hover，键盘命令交回触发器处理。
        self._focus_key: Optional[str] = None
        self._keyboard_host = _DropdownKeyHost(self)
        # 打开前持有焦点的组件：关闭时归还（用户已改点其他组件则不抢回）
        self._previous_focus: Optional[Component] = None
        # 归还焦点期间菜单会收到 FOCUS_OUT：不得反向触发关闭
        self._suppress_focus_close = False
        self._hover_entered = False

        # 经 property setter 赋值：支持 open=<signal> 的响应式受控绑定
        self.open = cast(Any, open)

        self.on(EventType.MOUSE_CLICK, self._handle_trigger_click)
        # ENTER / LEAVE 用目标阶段：捕获阶段会收到子组件自身的 LEAVE，
        # 把「移入触发器子组件」误判为整体移出（红线 8）。DOM 语义下容器
        # 只在自己的有效悬停区域进出时收到 ENTER/LEAVE。
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)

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
            self._close_cascade()
            self._panel.items = list(self._menu_items)
            self._panel.scroll_offset = 0.0
            self._panel.request_layout()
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
            self._dispose_root()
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
            self._panel.preferred_width = float(normalized)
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
            if self._controller is None:
                self._controller = MenuPanelController(self, retain_root=True)
            reopening = not self._open_state
            if self._panel is None or self._panel._overlay_disposed:
                self._panel = self._build_root_panel()
            if reopening and not self._panel.is_closing:
                # 重新打开从列表顶部开始（面板实例复用，滚动偏移不继承）
                self._panel.scroll_offset = 0.0
            if reopening:
                # 真正重新打开是全新一次进入：roving focus 从首个可用项开始，
                # 不继承上次的键盘焦点 / 滚动位置（退场途中重开不算新一次）。
                self._focus_key = None
                self._sync_focus_key()
                self._panel.hovered_index = -1
            self._adopt_root()
            self._controller.attach_root_panel(self._panel)
            if self._panel.is_closing:
                # 退场途中重新打开：从当前 pose 反向续播（可中断），保留根实例。
                self._panel._presence.show()
                self._panel._visible = True
                self._panel.request_repaint()
            else:
                self._panel.show()
            self._open_state = True
            self._take_menu_focus()
            self._ensure_focus_row_visible()
        else:
            # 先归还焦点再启动退场：菜单卸载会清空焦点，之后无法判断归属
            self._restore_focus()
            if self._controller is not None:
                if self._panel is not None and self._panel.is_closing:
                    # 已在退场：保持首轮收尾回调（幂等），不重启动画。
                    pass
                else:
                    self._controller.close_all(animate=True)
            elif self._panel is not None and self._panel.visible:
                self._panel.hide()
            self._open_state = False
        self.request_repaint()

    def _build_root_panel(self) -> MenuPanel:
        side, cross_axis_align = _PLACEMENTS[self._placement]
        metrics = overlay_metrics()
        gap = float(metrics["gap"])
        margin = float(metrics["margin"])
        panel = MenuPanel(
            self,
            items=list(self._menu_items),
            parent_item=None,
            level=0,
            placement=self._make_root_placement(side, cross_axis_align, gap, margin),
            dismiss_on_outside_click=True,
            width=float(self._menu_width),
            max_height_provider=self._available_height,
        )
        self._bind_panel_input(panel)
        panel._visible = False
        return panel

    def _bind_panel_input(self, panel: MenuPanel) -> None:
        """为复用根 / 新建级联安装同一套输入绑定（键盘 → 控制器，失焦 → 触发器）。"""
        if panel.keyboard_host is not self._keyboard_host:
            panel.bind_roving_keyboard(self._keyboard_host)
            panel.on(EventType.FOCUS_OUT, self._keyboard_host._menu_focus_out)
            panel.on(EventType.MOUSE_ENTER, self._handle_panel_enter)
            panel.on(EventType.MOUSE_DOWN, self._handle_panel_press, capture=True)

    def _handle_panel_press(self, event) -> None:
        """面板内按下：只命中根面板空白 / 已有子项时收掉级联（不误触行选择）。"""
        target = getattr(event, "target", None)
        controller = self._controller
        root = self._panel
        if controller is None or root is None or not self.menu_is_open():
            return
        if target is not root:
            # 级联面板内部：点击叶子走选择；空白 / 已展开父项由面板自己的目标处理。
            return
        if len(controller.panels) <= 1:
            return
        mouse = getattr(event, "mouse", None)
        if mouse is None:
            return
        local_x, local_y = event.local_x, event.local_y
        item, row = root._item_at_local(local_x, local_y)
        if row >= 0 and item is not None and not item.disabled and not item.children:
            return
        # 与旧内嵌 Menu 的 MOUSE_DOWN 一致：根面板空白 / 父项 / 禁用行收起其子面板，
        # 根 Dropdown 保持打开；随后 MenuPanel 的常规点击处理仍可切换父项。
        self._close_cascade()

    def _handle_panel_enter(self, event) -> None:
        """鼠标移入任一面板（含后续打开的级联）：取消触发器 / 面板的延迟关闭。"""
        if event.target is getattr(event, "current_target", None):
            self._cancel_pending_close()

    def _make_root_placement(
        self, side: OverlaySide, cross_axis_align: str, gap: float, margin: float
    ) -> OverlayPlacement:
        offset = (0.0, gap) if side in (OverlaySide.TOP, OverlaySide.BOTTOM) else (gap, 0.0)
        return OverlayPlacement(
            anchor=self,
            preferred_side=side,
            offset=offset,
            margin=margin,
            cross_axis_align=cross_axis_align,
        )

    def _available_height(self) -> Optional[float]:
        """锚点上下可用高度（MenuPanel / OverlayLayer 的布局约束统一限高）。"""
        root = self.get_root_window()
        panel = self._panel
        if root is None or panel is None or panel.overlay_placement is None:
            return None
        rect = panel.overlay_placement.anchor_rect()
        if rect is None:
            return None
        _ax, ay, _aw, ah = rect
        margin = panel.overlay_placement.margin
        gap = float(overlay_metrics()["gap"])
        above = ay - gap - margin
        below = float(root.height) - (ay + ah) - gap - margin
        return max(0.0, above, below)

    def _adopt_root(self) -> None:
        panel = self._panel
        if panel is None or self._controller is None:
            return
        root = self.get_root_window()
        if root is None:
            return
        metrics = overlay_metrics()
        panel.overlay_placement = self._make_root_placement(
            *_PLACEMENTS[self._placement],
            float(metrics["gap"]),
            float(metrics["margin"]),
        )
        root.overlay_host.adopt(
            panel,
            layer="popover",
            owner=self,
            placement=panel.overlay_placement,
            dismiss_on_outside_click=True,
        )

    def _close_cascade(self) -> None:
        controller = self._controller
        if controller is None:
            return
        controller.cancel_auto_close()
        while len(controller.panels) > 1:
            controller.close_deepest()
            self.request_repaint()

    def _dispose_root(self) -> None:
        controller = self._controller
        panel = self._panel
        if panel is not None:
            panel.hide()
        if controller is not None:
            controller.dispose_all()
        if panel is not None and getattr(panel, "_is_mounted", False):
            host = panel.get_root_window()
            if host is not None:
                host.overlay_host.dispose(panel)
        self._panel = None
        self._controller = None

    # ==================== 焦点归属 ====================

    def _take_menu_focus(self) -> None:
        """打开后把真实焦点交给根 MenuPanel（键盘统一走 MenuPanelController）。"""
        panel = self._panel
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if panel is None or focus_manager is None:
            return
        current = focus_manager.get_focused_component()
        if current is not None and not self._focus_within_panel(current, panel):
            self._previous_focus = current
        if current is not panel:
            focus_manager.request_focus(panel)

    # ==================== 键盘（roving focus） ====================

    def _focus_entries(self) -> List[MenuItem]:
        from ._menu_items import is_divider_item

        return [
            item
            for item in self._menu_items
            if not item.disabled and not is_divider_item(item)
        ]

    def _sync_focus_key(self) -> None:
        entries = self._focus_entries()
        if not entries:
            self._focus_key = None
            return
        if any(item.key == self._focus_key for item in entries):
            return
        self._focus_key = entries[0].key

    def _focus_entry(self) -> Optional[Tuple[MenuItem, float, float, float, float]]:
        """当前焦点项及其视觉矩形（供共享绘制 / 键鼠同源高亮 / 测试）。"""
        self._sync_focus_key()
        panel = self._panel
        if panel is None:
            return None
        for index, item in enumerate(panel.items):
            if item.key == self._focus_key:
                return (
                    item,
                    float(panel._item_margin_x()),
                    panel.row_top(index),
                    panel.width - 2.0 * panel._item_margin_x(),
                    panel._row_height(item),
                )
        return None

    def _ensure_focus_row_visible(self) -> None:
        panel = self._panel
        if panel is None or self._focus_key is None:
            return
        for index, item in enumerate(panel.items):
            if item.key == self._focus_key:
                panel.ensure_visible(index)
                panel.request_repaint()
                return

    def _move_focused_row(self, step: int) -> bool:
        """键盘移动统一委托控制器（跳过禁用 / 分割、循环、滚入可视区）。"""
        controller = self._controller
        if controller is None or not controller.panels:
            return False
        self._before_menu_arrow_command()
        moved = controller.move_hover(step)
        if moved:
            self._sync_focus_to_deepest()
        return moved

    def _focus_open_submenu(self, item: MenuItem) -> None:
        """→ / Enter（父项）：展开级联并让共享控制器聚焦子面板首项。"""
        panel = self._panel
        controller = self._controller
        if panel is None or controller is None or not item.children:
            return
        index = next((i for i, entry in enumerate(panel.items) if entry is item), -1)
        if index < 0:
            return
        panel.hovered_index = index
        controller.open_hovered_submenu()
        self._sync_focus_to_deepest()

    def _sync_focus_to_deepest(self) -> None:
        controller = self._controller
        if controller is None:
            return
        deepest = controller.deepest_panel
        if deepest is None:
            return
        candidates = [deepest, *reversed(controller.panels[:-1])]
        for panel in candidates:
            index = panel.hovered_index
            if 0 <= index < len(panel.items):
                item = panel.items[index]
                if not item.disabled and item.key:
                    self._focus_key = item.key
                    return

    def _before_menu_arrow_command(self) -> None:
        """键盘命令前把 roving focus 对齐到控制器当前活动面板的真实高亮行。"""
        controller = self._controller
        panel = self._panel
        if controller is None or panel is None or not controller.panels:
            return
        self._sync_focus_key()
        self._set_active_panel_by_focus()

    def _after_menu_arrow_command(self) -> None:
        """命令后：子面板的 hover 首项接棒为 roving focus；无子面板时保留原焦点。"""
        controller = self._controller
        if controller is None:
            return
        if controller.deepest_panel is not None and controller.deepest_panel is not self._panel:
            self._sync_focus_to_deepest()

    def _close_focused_panel(self) -> None:
        """Esc 的关闭事实：只收当前（最深层）面板，不改变根 Dropdown 的开关。"""
        controller = self._controller
        if controller is not None:
            controller.close_deepest()

    def _set_active_panel_by_focus(self) -> None:
        """根据 roving focus 的 key 选择应响应横向 / Enter 命令的面板。"""
        controller = self._controller
        if controller is None or not controller.panels:
            return
        deepest = controller.deepest_panel
        if deepest is None or deepest is not self._panel:
            # 子面板由键盘打开：hover 首项即 roving focus。
            if deepest is not None:
                self._sync_focus_to_deepest()
            return
        # 只有根面板：鼠标 hover 的叶子可能已把高亮从键盘焦点行移开；
        # 重新以真实 _focus_key 对齐，保证下一键 / Enter 作用于已聚焦项。
        for row, item in enumerate(deepest.items):
            if item.key == self._focus_key:
                if not item.disabled:
                    self._move_focus_visual_to_row(row)
                return

    def _move_focus_visual_to_row(self, row: int) -> None:
        """把键盘焦点行的绘制高亮同步到共享面板（并滚入可视区）。"""
        panel = self._panel
        if panel is None or not (0 <= row < len(panel.items)):
            return
        panel.hovered_index = row
        panel.ensure_visible(row)
        panel.request_repaint()

    def _keyboard_action_for(self, key_name: str):
        """对只属于 Dropdown 的按键（Enter / Space / Tab）的语义映射。

        方向键与 Esc 直接走 MenuPanelController.handle_key；
        Enter / Space 在共享控制器里是鼠标 hover 激活，Dropdown 则以真实焦点项为准。
        """
        if key_name in ("ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft", "Escape"):
            return "controller"
        if key_name in ("Enter", "Space"):
            self._set_active_panel_by_focus()
            return "activate"
        if key_name == "Tab":
            return "tab"
        return None

    def _handle_menu_key_event(self, event) -> None:
        """Dropdown 仅把「焦点行 / Enter 选择 / 关闭请求」交给共享控制器。"""
        controller = self._controller
        if controller is None:
            return
        key_name = getattr(getattr(event, "key", None), "key_name", "")
        action = self._keyboard_action_for(key_name)
        if action == "controller":
            controller.handle_key(event)
            event.stop_propagation()
        elif action == "activate":
            # 与 Menu roving focus 一致：Enter / Space 激活真实焦点项；
            # 子菜单首项仍由控制器 open_hovered_submenu 聚焦。
            controller.activate_hovered(event)
            self._after_menu_arrow_command()
            event.stop_propagation()
        elif action == "tab":
            self._request_open(False)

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

    def _focus_within_panel(self, focused: Optional[Component], panel: MenuPanel) -> bool:
        """焦点是否落在 Dropdown 根面板或控制器持有的级联面板内。"""
        controller = self._controller
        node: Optional[Component] = focused
        while node is not None:
            if node is panel or (controller is not None and node in controller.panels):
                return True
            node = getattr(node, "logical_parent", None)
        return False

    def _on_menu_select(self, info: Any) -> None:
        key = info.get("key") if isinstance(info, dict) else None
        item = self._find_menu_item(key) if key is not None else None
        self._request_open(False)
        if item is not None and self._on_select is not None:
            self._on_select(item.key, item)

    def menu_select_leaf(self, key: str, event=None) -> None:
        item = self._find_menu_item(key)
        self._request_open(False)
        if item is not None and self._on_select is not None:
            self._on_select(item.key, item)

    def menu_on_title_click(self, item: MenuItem, event=None) -> None:
        """MenuPanelHost：子菜单标题点击 / 键盘展开 → 转发 on_title_click（info 同 Menu）。"""
        if self._on_title_click is not None:
            self._on_title_click(
                {
                    "key": item.key,
                    "item": item,
                    "key_path": self._item_key_path(item.key),
                    "event": event,
                    "domEvent": event,
                }
            )

    def _menu_focus_changed(self) -> None:
        """共享面板持有真实焦点：失焦交回触发器的可关闭判断。"""
        self._on_menu_focus_out()

    def _item_key_path(self, key: str) -> List[str]:
        result: List[str] = []

        def walk(entries: List[MenuItem], trail: List[str]) -> bool:
            for entry in entries:
                path = trail + [entry.key]
                if entry.key == key:
                    result.extend(path)
                    return True
                if entry.children and walk(entry.children, path):
                    return True
            return False

        walk(self._menu_items, [])
        return result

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
        controller = self._controller
        return controller is not None and controller.point_in_panels(x, y)

    # ==================== MenuPanelHost 协议 ====================

    def menu_is_open(self) -> bool:
        return self._open_state and self._panel is not None

    def menu_item_height(self) -> float:
        return float(self._panel_metrics()["item_height"])

    def menu_item_pad_x(self) -> float:
        return float(self._panel_metrics()["item_pad_x"])

    def menu_item_margin_y(self) -> float:
        """相邻行间距：antd Dropdown 菜单项 margin 为 0（紧凑连续行）。"""
        return float(self._panel_metrics()["item_margin_y"])

    def menu_panel_pad_y(self) -> float:
        """面板上下留白：antd Dropdown ``dropdownEdgeChildPadding = paddingXXS`` = 4。"""
        return float(self._panel_metrics()["panel_pad_y"])

    def menu_divider_height(self) -> float:
        return float(self._panel_metrics()["divider_height"])

    def menu_icon_slot(self, font_size: float) -> float:
        return float(self._panel_metrics()["icon_slot"])

    def menu_icon_gap(self) -> float:
        return float(self._panel_metrics()["icon_gap"])

    @staticmethod
    def _panel_metrics() -> dict:
        """本次布局的 Dropdown 专属几何（独立 ``dropdown`` schema，含组件覆盖）。"""
        return dropdown_metrics()

    def menu_panel_width(self, items: List[MenuItem]) -> float:
        from ._menu_panel import menu_panel_width

        return menu_panel_width(
            items,
            tokens=self.menu_panel_tokens(),
            metrics=self._panel_metrics(),
        )

    def menu_label_width(self, label: str) -> float:
        return _text_width(label, float(self._panel_metrics()["font_size"]))

    def menu_show_icon(self) -> bool:
        return True

    def menu_active_key(self) -> str:
        return ""

    def menu_controller(self) -> Optional[MenuPanelController]:
        return self._controller

    def menu_panel_tokens(self) -> dict:
        """共享 MenuPanel 的绘制 token。

        几何来自独立 ``dropdown`` schema（antd Dropdown 32px 紧凑菜单，不沿用 Menu 的
        行高 / 间距 / 覆盖）；颜色默认与 Menu 同色板，未在 ``Dropdown`` 下显式覆盖的
        颜色仍沿用 ``Menu`` 的已解析值（0.23.2 兼容）。
        """
        from .._component_tokens import COLOR_SCHEMAS
        from .._metrics import COMPONENT_OVERRIDE_ALIASES

        tokens = dict(resolve_component_tokens("Dropdown"))
        theme = theme_manager.current_theme
        overrides = theme.components.get("Dropdown") or {}
        aliases = COMPONENT_OVERRIDE_ALIASES.get("Dropdown", {})
        explicit = {aliases.get(key, key) for key in overrides}
        menu_tokens = resolve_component_tokens("Menu")
        for key in COLOR_SCHEMAS.get("Dropdown", ()):
            if key not in explicit and key in menu_tokens:
                tokens[key] = menu_tokens[key]
        return tokens

    def menu_on_panel_hover(self, panel: MenuPanel, item: Optional[MenuItem]) -> None:
        controller = self._controller
        if controller is None or not self.menu_is_open():
            return
        self._cancel_pending_close()
        controller.cancel_auto_close()
        # 面板内移动（带叶子 / 父项）不改变触发器的开合；仅同步级联。
        controller.sync_subpanels(panel, item)
        self.request_repaint()

    def menu_on_panel_leave(self, panel: MenuPanel, x: float, y: float) -> None:
        if TriggerMode.HOVER not in self._triggers:
            return
        if x < 0 or y < 0:
            self._schedule_close()
            return
        if self._point_in_open_surfaces(x, y):
            return
        self._schedule_close()

    def menu_close_panels(self) -> None:
        self._request_open(False)

    def menu_outside_press(self, x: float, y: float) -> None:
        self._request_open(False)

    def menu_point_in_trigger(self, x: float, y: float) -> bool:
        return self.hit_test(x, y)

    def menu_panel_owner(self) -> Component:
        return self

    def menu_on_subpanel_open(self, panel: MenuPanel) -> None:
        self._cancel_pending_close()
        self._bind_panel_input(panel)

    def menu_on_subpanel_close(self, panel: MenuPanel) -> None:
        pass

    def menu_close_delay_ms(self) -> int:
        return _CLOSE_DELAY_MS

    # ==================== 触发器交互 ====================

    def _is_trigger_target(self, target) -> bool:
        """事件目标是否属于触发器子树（浮层沿 logical_parent 冒泡回 Dropdown）。"""
        if target is self:
            return True
        panel = self._panel
        if panel is not None and target is panel:
            return False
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
        if event.target is not self and not self._is_trigger_target(getattr(event, "target", None)):
            return
        self._hover_entered = True
        self._cancel_pending_close()
        self._request_open(True)

    def _handle_mouse_leave(self, event):
        if TriggerMode.HOVER not in self._triggers:
            return
        if self._open_state:
            # 面板内的 MOUSE_LEAVE 可能沿声明链冒泡到触发器：只处理触发器自身离开。
            if event.target is not self:
                return
            if self._panel is not None and self._panel.visible:
                self._schedule_close()
                return
        if self._open_state or not self._hover_entered:
            self._request_open(False)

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
            panel = self._panel
            panel.hide()
            if self._controller is not None:
                self._controller.dispose_all()
            if getattr(panel, "_is_mounted", False):
                root = panel.get_root_window()
                if root is not None:
                    root.overlay_host.dispose(panel)
            self._panel = None
            self._controller = None
        self._open_state = False
        super().on_unmount()
