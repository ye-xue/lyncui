"""上下文菜单（右键菜单）

统一入口是窗口级服务 ``window.context_menu.show(...)``：

- 菜单是 ``popover`` 层的浮层条目，以请求点为锚，不进入目标组件子树；
- 打开时按窗口边缘自动翻转 / 夹取；
- 点击外部关闭并消费该次点击（菜单是模态式临时浮层）；
- 默认打开时接管焦点，↑ / ↓ / Enter / Esc 直接作用于菜单，关闭后焦点归还；
  ``take_focus=False`` 时保持调用方焦点（文本菜单保留选区），键盘走宿主捕获阶段；
- 支持 ``MenuItem.children`` 级联子菜单（鼠标悬停 / 点击 / → 展开，← 收起）；
  面板 hover / leave 协调与 ``Menu`` 一致：移入子面板保留父行高亮，鼠标移出
  全部面板后延迟关闭整个菜单（antd Dropdown 语义）；
- 子菜单标题（含级联层）被点击或键盘展开时触发 ``on_title_click``，载荷同
  ``Menu`` 的 info 字典；点击标题只展开子菜单，不关闭菜单。

组件本身即根菜单面板；创建 / 销毁 / 替换由 ``ContextMenuService`` 统一管理。
"""

from typing import Callable, List, Optional, Sequence, Tuple

from ...core.events import EventType
from ...platform.window import CursorType
from ...theme import theme_manager
from .._metrics import context_menu_metrics, menu_metrics
from ..core import Component
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._menu_items import MenuItem, menu_text_width
from ._menu_panel import _AUTO_CLOSE_DELAY_MS, MenuPanel, MenuPanelController


class ContextMenu(MenuPanel):
    """上下文菜单根面板（由 ``window.context_menu`` 创建与销毁）。"""

    default_layer = "popover"

    # 面板距窗口客户区边缘的最小间距
    VIEWPORT_MARGIN = 4.0

    def __init__(
        self,
        items: Sequence[MenuItem],
        on_select: Optional[Callable] = None,
        on_close: Optional[Callable[[], None]] = None,
        take_focus: bool = True,
        on_title_click: Optional[Callable] = None,
        **kwargs,
    ) -> None:
        """
        Args:
            items: 菜单项（``MenuItem``，支持 ``children`` 级联子菜单）。
            on_select: 选中回调，接收 info（key / selected_keys / key_path / event）。
            on_close: 菜单关闭回调（外点 / Esc / 选中项 / 主动 close 均触发一次）。
            take_focus: 打开时是否接管焦点。文本编辑类菜单传 False，避免
                FOCUS_OUT 清空选择；键盘导航改由 OverlayHost 捕获阶段处理。
            on_title_click: 子菜单标题点击回调（antd onTitleClick），接收同 ``Menu``
                的 info 字典（key / item / key_path / event / domEvent）；点击标题
                只展开子菜单，不关闭菜单。
        """
        if not items:
            raise ValueError("ContextMenu requires at least one item")

        # 宿主状态必须先于 MenuPanel.__init__ 就绪（host=self）
        self._on_select = on_select
        self._on_title_click = on_title_click
        self._on_close = on_close
        self._take_focus = take_focus
        self._closed = False
        self._closing_menu = False
        self._input_target: Optional[Component] = None
        self._previous_focus: Optional[Component] = None
        self._overlay: Optional[MenuPanelController] = None

        super().__init__(
            host=self,
            items=list(items),
            parent_item=None,
            level=0,
            placement=self._default_placement(),
            dismiss_on_outside_click=True,
            **kwargs,
        )
        self.overlay_consume_outside_press = True

        self._overlay = MenuPanelController(self, dispose_root=False)
        self._overlay.attach_root_panel(self)

        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.CONTEXT_MENU, self._handle_context_menu)
        self.on(EventType.FOCUS_OUT, self._handle_focus_out)

    # ==================== 配置 ====================

    @property
    def on_select(self) -> Optional[Callable]:
        return self._on_select

    @on_select.setter
    def on_select(self, value: Optional[Callable]):
        self._on_select = value

    @property
    def on_title_click(self) -> Optional[Callable]:
        """子菜单标题点击回调（antd onTitleClick），载荷同 Menu 的 info 字典。"""
        return self._on_title_click

    @on_title_click.setter
    def on_title_click(self, value: Optional[Callable]):
        self._on_title_click = value

    @property
    def on_close(self) -> Optional[Callable[[], None]]:
        return self._on_close

    @on_close.setter
    def on_close(self, value: Optional[Callable[[], None]]):
        self._on_close = value

    def place_at(self, x: float, y: float) -> None:
        """以窗口客户区坐标点 ``(x, y)`` 为锚点设置放置描述（show 前调用）。"""
        self.overlay_placement = _point_placement(x, y, self.VIEWPORT_MARGIN)

    def _default_placement(self) -> OverlayPlacement:
        return _point_placement(0.0, 0.0, self.VIEWPORT_MARGIN)

    # ==================== MenuPanelHost 协议 ====================

    def menu_is_open(self) -> bool:
        return self.visible

    def menu_item_height(self) -> float:
        return float(context_menu_metrics()["item_height"])

    def menu_item_pad_x(self) -> float:
        """ContextMenu 的左右内边距：与宽度计算同源（padding_x token）。"""
        return float(context_menu_metrics()["padding_x"])

    def menu_item_margin_y(self) -> float:
        """ContextMenu 行间距沿用 Menu 色彩/几何模板（antd ``itemMarginBlock`` = 4）。"""
        return float(menu_metrics()["item_margin_y"])

    def menu_panel_pad_y(self) -> float:
        return float(menu_metrics()["item_margin_y"])

    def menu_divider_height(self) -> float:
        return float(menu_metrics()["divider_height"])

    def menu_icon_slot(self, font_size: float) -> float:
        """面板行图标槽宽（context_menu schema ``icon_slot_extra``）。"""
        return font_size + float(context_menu_metrics()["icon_slot_extra"])

    def menu_icon_gap(self) -> float:
        """图标槽与文字之间的间距（context_menu schema ``icon_gap``）。"""
        return float(context_menu_metrics()["icon_gap"])

    def menu_panel_width(self, items: List[MenuItem]) -> float:
        metrics = context_menu_metrics()
        font_size = theme_manager.current_theme.font_size_base
        label_width = max((self.menu_label_width(item.label) for item in items), default=0.0)
        width = float(metrics["padding_x"]) * 2 + label_width + float(metrics["label_trailing"])
        if any(item.icon for item in items) or any(item.checked is not None for item in items):
            width += font_size + float(metrics["icon_slot_extra"]) + float(metrics["icon_gap"])
        shortcut_width = max(
            (
                menu_text_width(item.shortcut, theme_manager.current_theme.font_size_sm)
                for item in items
                if item.shortcut
            ),
            default=0.0,
        )
        if shortcut_width:
            width += shortcut_width + float(metrics["shortcut_gap"])
        return max(width, float(metrics["min_width"]))

    def menu_label_width(self, label: str) -> float:
        return menu_text_width(label, theme_manager.current_theme.font_size_base)

    def menu_show_icon(self) -> bool:
        return True

    def menu_active_key(self) -> str:
        return ""

    def menu_controller(self) -> Optional[MenuPanelController]:
        return self._overlay

    def menu_on_panel_hover(self, panel: MenuPanel, item: Optional[MenuItem]) -> None:
        controller = self._overlay
        if controller is None:
            return
        # 与 Menu 一致：hover 进入面板即取消"移出后延迟关闭"
        controller.cancel_auto_close()
        if controller.sync_subpanels(panel, item):
            self.request_repaint()

    def menu_on_panel_leave(self, panel: MenuPanel, x: float, y: float) -> None:
        """面板 mouseleave：与 Menu 的面板协调语义一致。

        - 移入本面板展开的子面板：父行保持高亮；
        - 移入其他面板：清除本面板 hover，由目标面板接管；
        - 移出全部面板：清除所有面板 hover 后延迟关闭整个菜单（antd 语义）。
        """
        controller = self._overlay
        if controller is None:
            return
        level = controller.level_of(panel)
        if level >= 0 and controller.point_in_panels(x, y, min_level=level + 1):
            return
        if controller.point_in_panels(x, y):
            self._clear_panel_hover(panel)
            return
        for entry in controller.panels:
            self._clear_panel_hover(entry)
        controller.schedule_auto_close()

    def menu_on_title_click(self, item: MenuItem, event=None) -> None:
        """子菜单标题点击（鼠标点击 / 键盘展开）：载荷同 Menu 的 info 字典。"""
        callback = self._on_title_click
        if callback is None:
            return
        callback(self._item_info(item, event))

    def _item_info(self, item: MenuItem, event=None) -> dict:
        return {
            "key": item.key,
            "item": item,
            "key_path": self._key_path(item.key),
            "event": event,
            "domEvent": event,
        }

    @staticmethod
    def _clear_panel_hover(panel: MenuPanel) -> None:
        if panel.hovered_index != -1:
            panel.hovered_index = -1
            panel.request_repaint()

    def menu_select_leaf(self, key: str, event=None) -> None:
        self._select_leaf(key, event)

    def menu_close_panels(self) -> None:
        self._close_popup()

    def menu_outside_press(self, x: float, y: float) -> None:
        self._close_popup()

    def menu_point_in_trigger(self, x: float, y: float) -> bool:
        return False

    def menu_panel_owner(self) -> Component:
        return self

    def menu_on_subpanel_open(self, panel: MenuPanel) -> None:
        """ContextMenu 不维护 open_keys（一次性菜单），级联状态由控制器持有。"""

    def menu_on_subpanel_close(self, panel: MenuPanel) -> None:
        """ContextMenu 不维护 open_keys（一次性菜单），级联状态由控制器持有。"""

    def menu_close_delay_ms(self) -> int:
        return _AUTO_CLOSE_DELAY_MS

    # ==================== 选择 / 关闭 ====================

    def _select_leaf(self, key: str, event=None) -> None:
        callback = self._on_select
        info = {
            "key": key,
            "item": self._find_item(key),
            "selected_keys": [key],
            "key_path": self._key_path(key),
            "event": event,
            "domEvent": event,
        }
        # 先关菜单再执行动作：动作可能打开对话框 / 销毁声明组件
        self._close_popup()
        if callback is not None:
            callback(info)

    def _find_item(self, key: str) -> Optional[MenuItem]:
        def walk(entries: List[MenuItem]) -> Optional[MenuItem]:
            for entry in entries:
                if entry.key == key:
                    return entry
                if entry.children:
                    found = walk(entry.children)
                    if found is not None:
                        return found
            return None

        return walk(list(self.items))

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

        walk(list(self.items), [])
        return path

    def _close_popup(self) -> None:
        """关闭整个菜单（浮层宿主外点 / Esc / 选中项 / 滚轮 / 焦点丢失共用）。

        与 Menu 的弹层关闭一致：先逐面板播放退场（含根面板自身），全部收尾后
        才真正 ``hide()``（逻辑不可见 + 关闭回调）。关闭动作立即释放键盘接管与
        焦点，避免退场动画的 0.1s 内出现「可见但键盘失效」的中间态。
        """
        if self._closing_menu or not self.visible:
            return
        self._closing_menu = True
        self._release_close_input()
        controller = self._overlay
        if controller is not None and controller.panels:
            controller.close_all(animate=True, on_closed=self._finish_menu_close)
        else:
            self._finish_menu_close()

    def _finish_menu_close(self) -> None:
        """退场动画全部收尾：落逻辑可见性并触发 ``_on_hide`` 清理 / 回调。"""
        self._closing_menu = False
        if self.visible:
            super().hide()

    def _release_close_input(self) -> None:
        """关闭动作开始即释放窗口级键盘接管与焦点（幂等）。"""
        self._unregister_global_wheel()
        self._restore_focus()
        if self.get_root_window() is not None:
            self.set_cursor(CursorType.ARROW)

    def _handle_context_menu(self, event) -> None:
        # 菜单内再次右键：关闭并吞掉，不再向声明处冒泡重新打开
        self._close_popup()
        event.stop_propagation()

    def _handle_focus_out(self, event) -> None:
        # Tab / 程序化焦点转移：菜单失去焦点即关闭，避免“可见但键盘失效”的僵尸菜单
        self._close_popup()

    # ==================== 键盘导航 ====================

    def _handle_key_down(self, event) -> None:
        controller = self._overlay
        if controller is not None and controller.handle_key(event):
            event.stop_propagation()

    # ==================== 生命周期 ====================

    def on_unmount(self):
        self._unregister_global_wheel()
        self._restore_focus()
        if self._overlay is not None:
            # 卸载路径：立即出层（不播退场，避免动画回调落在已销毁组件上）
            self._overlay.close_all(animate=False)
        super().on_unmount()

    def _global_input_target(self) -> Optional[Component]:
        root = self.get_root_window()
        return getattr(root, "overlay_host", None) if root is not None else None

    def _register_global_wheel(self) -> None:
        """窗口级捕获：滚轮收起菜单；未接管焦点时键盘导航也走这里。"""
        target = self._global_input_target()
        if target is None or self._input_target is target:
            return
        self._unregister_global_wheel()
        target.on(EventType.MOUSE_WHEEL, self._handle_global_wheel, capture=True)
        # 捕获阶段覆盖“有焦点”的派发路径；普通监听覆盖无焦点时的树遍历路径
        target.on(EventType.KEY_DOWN, self._handle_key_down, capture=True)
        target.on(EventType.KEY_DOWN, self._handle_key_down)
        self._input_target = target

    def _unregister_global_wheel(self) -> None:
        target = self._input_target
        if target is None:
            return
        target.off(EventType.MOUSE_WHEEL, self._handle_global_wheel, capture=True)
        target.off(EventType.KEY_DOWN, self._handle_key_down, capture=True)
        target.off(EventType.KEY_DOWN, self._handle_key_down)
        self._input_target = None

    def _handle_global_wheel(self, event) -> None:
        if not self.visible or self._closing_menu:
            return
        self._close_popup()
        event.stop_propagation()

    def _take_over_focus(self) -> None:
        """菜单打开时接管焦点（原生菜单语义），关闭后归还。"""
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if focus_manager is None:
            return
        current = focus_manager.get_focused()
        if current is not self:
            self._previous_focus = current
        self.request_focus()

    def _restore_focus(self) -> None:
        previous = self._previous_focus
        self._previous_focus = None
        if previous is None:
            return
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if focus_manager is None:
            return
        if focus_manager.get_focused() is self and getattr(previous, "_is_mounted", False):
            focus_manager.request_focus(previous)

    def _on_show(self):
        super()._on_show()
        self._closed = False
        self._closing_menu = False
        if self._overlay is not None and not self._overlay.panels:
            self._overlay.attach_root_panel(self)
        self._register_global_wheel()
        if self._take_focus:
            self._take_over_focus()

    def _on_hide(self):
        super()._on_hide()
        if self._closed:
            return
        self._closed = True
        self._closing_menu = False
        # 兜底：未经 _close_popup 的直接 hide()（服务 close / release）立即清理面板，
        # 不播退场（浮层条目已出栈时也没有可绘制目标）。
        if self._overlay is not None:
            self._overlay.close_all(animate=False)
        self._release_close_input()
        callback = self._on_close
        if callback is not None:
            callback()


def _point_placement(x: float, y: float, margin: float) -> OverlayPlacement:
    point_x = float(x)
    point_y = float(y)

    def _point_rect() -> Tuple[float, float, float, float]:
        return (point_x, point_y, 0.0, 0.0)

    return OverlayPlacement(
        anchor=None,
        anchor_rect_provider=_point_rect,
        preferred_side=OverlaySide.BOTTOM,
        offset=(0.0, 0.0),
        margin=margin,
        cross_axis_align="start",
    )


__all__ = ["ContextMenu"]
