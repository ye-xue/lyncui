"""共享菜单面板与级联控制器（Menu 弹层 / ContextMenu / Dropdown）。

``MenuPanel`` 只负责一个面板的布局、绘制与行交互；跨面板的级联、hover 同步、
延迟关闭由 ``MenuPanelController`` 统一管理。宿主（Menu / ContextMenu）通过
``MenuPanelHost`` 协议提供行高、宽度、选中态与生命周期钩子；Dropdown 根面板与
级联子面板同样由这套面板/控制器绘制与协调。

溢出滚动由面板组合的真实 ``Scrollbar`` 子组件负责绘制与指针交互：宽度、
最小滑块、颜色与悬停态统一复用布局组件的主题规范，不再在面板里自绘指示条。
"""

from typing import TYPE_CHECKING, Any, Callable, List, Mapping, Optional, Protocol, Tuple

from ...core import Font, Rect
from ...core.animation import AnimationController, Curves
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import paint_focus_ring
from .._metrics import menu_metrics, resolve_component_tokens
from .._presence import Presence
from ..core import BoxConstraints, Component
from ..feedback._shadow import paint_shadow_group, shadow_group_bounds
from ..layouts._wheel import resolve_wheel_deltas
from ..layouts.scrollbar import Scrollbar
from ..overlay._motion import OverlayPose
from ..overlay.component import OverlayComponent
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._menu_items import (
    POPUP_GAP,
    WINDOW_MARGIN,
    MenuItem,
    ellipsize_text,
    is_danger_item,
    is_divider_item,
    menu_text_width,
    render_menu_icon,
)

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    pass

_AUTO_CLOSE_DELAY_MS = 250

#: 滚轮每档（120）对应的面板滚动距离（逻辑像素），与 ListView 一致
_WHEEL_STEP = 40

def menu_panel_content_height(host: "MenuPanelHost", items: List[MenuItem]) -> float:
    """菜单项列表的完整内容高度（含上下留白与行间距，未按可用高度裁剪）。"""
    if not items:
        return 0.0
    pad_y = float(host.menu_panel_pad_y())
    gap_y = float(host.menu_item_margin_y())
    divider_h = float(host.menu_divider_height())
    item_h = host.menu_item_height()
    rows_h = sum(divider_h if is_divider_item(item) else item_h for item in items)
    return 2 * pad_y + rows_h + gap_y * (len(items) - 1)


def menu_panel_width(
    items: List[MenuItem],
    *,
    show_icon: bool = True,
    tokens: Optional[Mapping[str, Any]] = None,
    metrics: Optional[Mapping[str, int]] = None,
) -> float:
    """菜单浮层的自然宽度（Menu 弹层与 Dropdown 级联子面板共用）。

    容纳最长标签、图标列、快捷键列与级联箭头列，并收敛到
    ``metrics["popup_min_width" .. "popup_max_width"]``。Dropdown 根面板
    的固定 ``menu_width`` 由 ``MenuPanel.preferred_width`` 单独覆盖，不走此估算。
    """
    resolved = resolve_component_tokens("Menu") if tokens is None else tokens
    m: Mapping[str, int] = menu_metrics() if metrics is None else metrics
    has_icon = any(item.checked is not None for item in items) or (
        show_icon and any(item.icon for item in items)
    )
    has_arrow = any(item.children for item in items)
    label_w = max(
        (menu_text_width(item.label, int(resolved["font_size"])) for item in items),
        default=0.0,
    )
    width = m["item_pad_x"] * 2 + label_w
    if has_icon:
        width += float(m["icon_slot"]) + float(m["icon_gap"])
    shortcut_w = max(
        (
            menu_text_width(item.shortcut, int(resolved["shortcut_font_size"]))
            for item in items
            if item.shortcut
        ),
        default=0.0,
    )
    if shortcut_w:
        width += shortcut_w + float(m["shortcut_gap"])
    if has_arrow:
        width += float(m["arrow_size"]) + 8
    width = max(width, float(m["popup_min_width"]))
    return min(width, float(m["popup_max_width"]))


def vertical_fit(
    row_abs_top: float,
    row_h: float,
    pref_h: float,
    win_h: float,
    margin: float,
) -> Tuple[float, str]:
    """计算贴行弹层的垂直高度上限与对齐方式（antd rightTop / rightBottom）。

    Args:
        row_abs_top: 触发行顶部的窗口坐标。
        row_h: 触发行高度。
        pref_h: 弹层内容完整高度。
        win_h: 窗口客户区高度。
        margin: 与窗口边缘的最小距离。

    Returns:
        ``(高度上限, 对齐方式)``：``"start"`` = 弹层顶边对齐行顶（rightTop）；
        ``"end"`` = 弹层底边对齐行底（rightBottom）。高度上限取行上下两侧
        可用空间的较大值，保证弹层贴在行上且不超出窗口。
    """
    below = max(0.0, win_h - margin - row_abs_top)
    above = max(0.0, row_abs_top + row_h - margin)
    cap = max(below, above)
    panel_h = min(pref_h, cap)
    align = "start" if panel_h <= below else "end"
    return cap, align


class MenuPanelHost(Protocol):
    """菜单面板的宿主契约（Menu / ContextMenu 共同实现）。"""

    def menu_is_open(self) -> bool: ...

    def menu_item_height(self) -> float: ...

    def menu_item_pad_x(self) -> float: ...

    def menu_item_margin_y(self) -> float: ...

    def menu_panel_pad_y(self) -> float: ...

    def menu_divider_height(self) -> float: ...

    def menu_icon_slot(self, font_size: float) -> float: ...

    def menu_icon_gap(self) -> float: ...

    def menu_panel_width(self, items: List[MenuItem]) -> float: ...

    def menu_label_width(self, label: str) -> float: ...

    def menu_show_icon(self) -> bool: ...

    def menu_active_key(self) -> str: ...

    def menu_controller(self) -> Optional["MenuPanelController"]: ...

    def menu_on_panel_hover(self, panel: "MenuPanel", item: Optional[MenuItem]) -> None: ...

    def menu_on_panel_leave(self, panel: "MenuPanel", x: float, y: float) -> None: ...

    def menu_on_title_click(self, item: MenuItem, event=None) -> None: ...

    def menu_select_leaf(self, key: str, event=None) -> None: ...

    def menu_close_panels(self) -> None: ...

    def menu_outside_press(self, x: float, y: float) -> None: ...

    def menu_point_in_trigger(self, x: float, y: float) -> bool: ...

    def menu_panel_owner(self) -> Component: ...

    def menu_on_subpanel_open(self, panel: "MenuPanel") -> None: ...

    def menu_on_subpanel_close(self, panel: "MenuPanel") -> None: ...

    def menu_close_delay_ms(self) -> int: ...

    def get_root_window(self): ...


class MenuPanel(OverlayComponent):
    """一层菜单面板（独立锚定浮层条目）。

    视觉与行交互只有这一份实现：Menu / ContextMenu / Dropdown 的根面板与各级
    子菜单都由本类绘制和命中。宿主通过 ``menu_panel_tokens()``（可选）提供最终
    视觉 token；未提供时读 ``Menu`` 组件 token，因此默认菜单浮层保持同色、同字、
    同圆角、同 hover / selected / danger / disabled 表现。

    溢出时由内部子组件 ``scrollbar``（真实 ``Scrollbar``，默认 ``THUMB_ONLY``）
    负责绘制与指针交互。``scroll_offset`` 是面板唯一的滚动事实，由布局烤进行
    坐标，视觉与命中同源；滚动条宽度、滑块下限、配色只走 ``Scrollbar`` token。
    """

    # 由 MenuPanelController 显式 adopt/release，不使用默认层
    default_layer: Optional[str] = None

    # 显隐过渡：antd zoom-big-fast（0.1s 缩放 + 淡入淡出），时长读主题 token
    # （``duration_fast``；动效关闭时 Presence 同步落终值，零动画帧）。
    MOTION_DURATION = "fast"
    # antd motionEaseOutCirc / motionEaseInOutCirc（zoom 入场 / 退场曲线）
    MOTION_ENTER_CURVE = Curves.ease_out_circ
    MOTION_LEAVE_CURVE = Curves.ease_in_out_circ
    # 缩放入场起点：缩放原点为面板左上角（贴锚点/父项行生长，antd 语义）
    ENTER_SCALE = 0.85

    def __init__(
        self,
        host: MenuPanelHost,
        items: List[MenuItem],
        parent_item: Optional[MenuItem],
        level: int,
        placement: OverlayPlacement,
        dismiss_on_outside_click: bool = False,
        max_height: Optional[float] = None,
        max_height_provider: Optional[Callable[[], Optional[float]]] = None,
        width: Optional[float] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._host = host
        self.items = items
        self.parent_item = parent_item
        self.level = level
        self.hovered_index = -1
        self.overlay_placement = placement
        self.overlay_dismiss_on_outside_click = dismiss_on_outside_click
        # 内容超过可用高度时面板内部滚动（antd 弹层 max-height + overflow-y）
        self._max_height = max_height
        # 动态上限（窗口 resize / 锚点移动后每次布局重算；优先于静态值）
        self._max_height_provider = max_height_provider
        # 固定首选宽度（Dropdown.menu_width）；None = 由宿主按 items 估算
        self._preferred_width = None if width is None else max(0.0, float(width))
        # 面板自己持有滚动偏移（钳制在 max_scroll）；Scrollbar 子组件只同步显示。
        self._scroll_offset = 0.0
        # 由 adopt(show=True) 的可见性切换驱动显示（与 ContextMenu 一致）
        self._visible = False
        # 键盘宿主适配器（Dropdown 根面板用 roving focus 的标签）；
        # None 时面板本身就是键盘控制器宿主（Menu / ContextMenu）。
        self.keyboard_host: Optional[Any] = None

        # 真实 Scrollbar 子组件：贴右缘悬浮，不占内容宽度；未溢出时禁用且
        # 滑块尺寸为 0（不绘制、不参与命中），溢出状态由布局期同步。
        self.scrollbar = Scrollbar(
            orientation="vertical",
            mode="thumb_only",
            on_scroll=self._on_scrollbar_scroll,
        )
        self.add_child(self.scrollbar)

        # 显隐动效（antd zoom-big-fast）：Presence 封装 OverlayMotion —— 时长 / 曲线
        # 启动期读 token，可中断反向，退场收尾回调里由控制器摘层；动画帧只重绘、
        # 不重排（AGENTS §8.7 / GUIDE_animation §8.4）。
        self._presence = Presence(
            self,
            hidden=OverlayPose(opacity=0.0, scale=self.ENTER_SCALE),
            duration=self.MOTION_DURATION,
            enter_curve=self.MOTION_ENTER_CURVE,
            leave_curve=self.MOTION_LEAVE_CURVE,
            initial_present=False,
        )

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel)

    # ==================== 溢出滚动（真实 Scrollbar） ====================

    @property
    def scroll_offset(self) -> float:
        """内容纵向滚动偏移（逻辑像素，0 = 顶部；写入时按 ``max_scroll`` 钳制）。"""
        return self._scroll_offset

    @scroll_offset.setter
    def scroll_offset(self, value: float):
        new_value = min(max(0.0, float(value)), self.max_scroll)
        if new_value == self._scroll_offset:
            return
        self._scroll_offset = new_value
        self._sync_scrollbar()
        self.request_repaint()

    def _scrollbar_y_inset(self) -> float:
        """滚动条上下缩进：至少让出面板圆角，轨道端点落在面板直边上。

        面板圆角取实时 ``menu`` token（默认 8）；缩进后滚动条不压圆角，也不写死
        像素。面板比圆角还矮时不绘制滚动条（见 ``_place_scrollbar``）。
        """
        return max(0.0, float(self._tokens()["panel_border_radius"]))

    def _scrollbar_height(self) -> float:
        """滚动条可用轨道高度（面板高减去上下圆角缩进，不小于 0）。"""
        return max(0.0, float(self.height) - 2.0 * self._scrollbar_y_inset())

    def _scrollbar_right_inset(self) -> float:
        """滚动条贴右缘的右缩进（主题 spacing token，不挤占内容的内边距区）。"""
        return max(0.0, float(theme_manager.current_theme.spacing_xxs))

    def _scrollbar_x(self, bar_w: float) -> float:
        """滚动条贴右缘的 x（不超过面板右缘）。"""
        return max(0.0, float(self.width) - bar_w - self._scrollbar_right_inset())

    @property
    def logical_children(self) -> List[Component]:
        """声明子组件只读投影：内部 Scrollbar 不是宿主声明的菜单内容。

        Scrollbar 仍是真实子组件（``children`` / ``_children`` 有它，参与布局、
        绘制、命中与冒泡）；它只是面板的实现细节，不污染声明关系查询。
        """
        return [child for child in super().logical_children if child is not self.scrollbar]

    def _sync_scrollbar(self) -> None:
        """把面板滚动状态同步给 Scrollbar（包括未溢出时的清零/禁用）。"""
        content_h = self.content_height
        max_scroll = self.max_scroll
        rail_h = max(0.0, float(self.scrollbar.height))
        rail_w = max(0.0, float(self.scrollbar.width))
        viewport_h = max(0.0, float(self.height))
        self._clamp_scroll()
        self.scrollbar.update_scroll_state(
            self._scroll_offset,
            max_scroll if self.can_scroll() else 0.0,
            viewport_h,
            content_h,
            track_length=rail_h,
        )
        # disabled 只禁交互（不再绘制/命中由零尺寸滑块保证）；不修改 visible，
        # 避免在 layout 中触发子组件的 request_layout。
        self.scrollbar.disabled = not self.can_scroll() or rail_h <= 0.0 or rail_w <= 0.0

    def _place_scrollbar(self) -> None:
        """滚动条走完整布局（layout → set_bounds_internal），贴右缘悬浮不挤内容。"""
        bar_w = float(self.scrollbar.fixed_size)
        want_h = self._scrollbar_height()
        y = self._scrollbar_y_inset()
        # 极窄面板不允许滚动条越出布局矩形：可用宽度不足时收窄交叉轴。
        inset_x = self._scrollbar_right_inset()
        available_w = min(bar_w, max(0.0, float(self.width) - inset_x))
        laid_w, laid_h = self.scrollbar.layout(BoxConstraints.tight(available_w, want_h))
        x = self._scrollbar_x(float(laid_w))
        self.scrollbar.set_bounds_internal(x, y, float(laid_w), float(laid_h))

    def _set_scroll_offset(self, offset: float) -> bool:
        """面板唯一滚动写入：钳制、重绘并同步 Scrollbar 滑块几何。"""
        old = self._scroll_offset
        self.scroll_offset = offset
        return self._scroll_offset != old

    def _on_scrollbar_scroll(self, offset: int) -> None:
        """Scrollbar 拖动 / 轨道点击 / 滚轮回调：落到面板统一滚动入口。"""
        if self._set_scroll_offset(offset):
            self._sync_cascade_after_scroll()

    def _sync_cascade_after_scroll(self) -> None:
        """行位置随滚动变化：截断更深的级联面板，避免子面板与 hover 行脱节。"""
        controller = self._host.menu_controller()
        if controller is not None:
            controller.sync_subpanels(self, None)

    # ==================== 显隐动画 ====================

    @property
    def is_closing(self) -> bool:
        """是否正在播放退场动画（期间仍绘制收尾帧，但不再参与交互）。"""
        return self._presence.is_leaving

    @property
    def _anim_ctrl(self) -> AnimationController:
        """兼容入口：显隐动画 controller（由 ``Presence`` / ``OverlayMotion`` 持有）。"""
        return self._presence.animation_controller

    @property
    def _anim_tween(self) -> "_ProgressView":
        """兼容入口：显隐进度视图（``.value`` 即 0→1 进度）。"""
        return _ProgressView(self._presence)

    def _on_show(self):
        self._reset_scrollbar_interaction()
        self._presence.show()

    def show(self):
        """显示面板；退场途中再次 show 则从当前 pose 反向续播（复用根实例）。"""
        if self.visible and self._presence.is_leaving:
            self._on_show()
            self._visible = True
            self.request_repaint()
            return
        super().show()

    def animate_close(self, on_done: Callable[[], None]) -> bool:
        """收起动画结束后回调 ``on_done``（通常由回调从宿主摘层）。

        Returns:
            True 表示收尾回调已接管（异步退场中，或已同步收尾并触发回调）；
            False 表示面板从未显示、无可动画，调用方应立即摘层。
        """
        # 关闭一开始就终止滚动条拖动 / 悬停：退场动画期间面板已不可交互。
        self._reset_scrollbar_interaction()
        if not self._presence.is_present:
            return False
        # Presence.hide 幂等：退场途中重复调用保留首个完成回调（首个为 None 时
        # 采用后传入的回调），无窗口 / 动效关闭时同步落终值并立即回调。
        self._presence.hide(on_done)
        return True

    def find_component_at(self, x: float, y: float):
        # 收起动画期间面板不可交互（视觉仍在，点击路由到下层）
        if self._presence.is_leaving:
            return None
        return super().find_component_at(x, y)

    def on_mount(self):
        """挂载时接回显隐动效（复用同一实例再挂载：父容器换 root / 主题重建）。"""
        self._presence.revive()
        super().on_mount()

    def on_unmount(self):
        self._reset_scrollbar_interaction()
        self._presence.dispose()
        super().on_unmount()

    def _on_hide(self):
        """隐藏 / 退场收尾时复位滚动条指针状态（保留根实例下次复用）。"""
        self._reset_scrollbar_interaction()
        super()._on_hide()

    def _reset_scrollbar_interaction(self) -> None:
        """终止拖动并清理悬停：面板关闭 / 隐藏后，滚动条不得继续吞指针事件。"""
        scrollbar = getattr(self, "scrollbar", None)
        if scrollbar is None:
            return
        was_dragging = bool(scrollbar.is_dragging)
        scrollbar.is_dragging = False
        scrollbar.hovered = False
        scrollbar.track_hovered = False
        if was_dragging:
            root = self.get_root_window()
            focus_manager = getattr(root, "focus_manager", None) if root is not None else None
            if focus_manager is not None and focus_manager.get_mouse_capture() is scrollbar:
                focus_manager.release_mouse_capture(scrollbar)
        scrollbar.request_repaint()

    # ==================== 几何 ====================

    @property
    def item_height(self) -> float:
        return self._host.menu_item_height()

    @property
    def preferred_width(self) -> Optional[float]:
        """固定首选宽度（None = 按菜单内容估算）。"""
        return self._preferred_width

    @preferred_width.setter
    def preferred_width(self, value: Optional[float]):
        new_value = None if value is None else max(0.0, float(value))
        if self._preferred_width == new_value:
            return
        self._preferred_width = new_value
        self.request_layout()

    def _tokens(self) -> Mapping[str, Any]:
        """本次绘制的最终视觉 token（宿主可覆盖；默认 Menu 组件 token）。"""
        resolver = getattr(self._host, "menu_panel_tokens", None)
        if callable(resolver):
            resolved: Mapping[str, Any] = resolver()
            return resolved
        return resolve_component_tokens("Menu")

    def _owner_component(self, host: "MenuPanelHost") -> Component:
        """浮层层条目的生命周期 owner（ContextMenu 继承 MenuPanel 时 self 即 owner）。"""
        if self is host:
            return self
        return host.menu_panel_owner()

    def _row_height(self, item: MenuItem) -> float:
        tokens = self._tokens()
        divider_h = float(tokens.get("divider_height", menu_metrics()["divider_height"]))
        return divider_h if is_divider_item(item) else self.item_height

    def _item_margin_y(self) -> float:
        """相邻行间距（Menu antd ``itemMarginBlock`` = 4；Dropdown 行 margin = 0）。

        Menu / ContextMenu 同时把它当作首末行到面板边缘的留白（与 hover 背景左右
        内缩 ``hover_inset``（antd ``itemMarginInline``）同值）；声明了独立
        ``panel_pad_y`` 的宿主（Dropdown）则用该键承担上下留白。
        """
        metrics = menu_metrics()
        return float(self._tokens().get("item_margin_y", metrics["item_margin_y"]))

    def _panel_pad_y(self) -> float:
        """面板内容区上下留白（Dropdown antd ``paddingXXS`` = 4；未声明时回退行间距）。"""
        tokens = self._tokens()
        if "panel_pad_y" in tokens:
            return float(tokens["panel_pad_y"])
        return self._item_margin_y()

    def row_top(self, index: int) -> float:
        """第 index 行的顶部 y（含上下留白与行间距，分割线行更矮）。"""
        pad_y = self._panel_pad_y()
        margin_y = self._item_margin_y()
        return pad_y + sum(self._row_height(it) for it in self.items[:index]) + margin_y * index

    def _item_margin_x(self) -> float:
        return float(self._tokens().get("hover_inset", menu_metrics()["hover_inset"]))

    @property
    def max_height(self) -> Optional[float]:
        """面板高度上限（None = 完全由布局约束决定）。"""
        return self._max_height

    @max_height.setter
    def max_height(self, value: Optional[float]):
        new_value = None if value is None else max(0.0, float(value))
        if self._max_height == new_value:
            return
        self._max_height = new_value
        self._clamp_scroll()
        self.request_layout()

    def _effective_max_height(self) -> Optional[float]:
        """本次布局实际生效的高度上限（动态 provider 优先）。"""
        provider = self._max_height_provider
        if provider is not None:
            try:
                value = provider()
            except (AttributeError, RuntimeError, ValueError):  # 窗口销毁等瞬态：回退静态值
                value = self._max_height
            return None if value is None else max(0.0, float(value))
        return self._max_height

    @property
    def content_height(self) -> float:
        """全部行的总高度（含上下留白与行间距，未按面板高度裁剪）。"""
        if not self.items:
            return 0.0
        margin_y = self._item_margin_y()
        rows_h = sum(self._row_height(it) for it in self.items)
        return 2 * self._panel_pad_y() + rows_h + margin_y * (len(self.items) - 1)

    @property
    def max_scroll(self) -> float:
        return max(0.0, self.content_height - self.height)

    def can_scroll(self) -> bool:
        """内容高度超过面板高度时可在面板内滚动。"""
        return self.max_scroll > 0.5

    def _clamp_scroll(self) -> None:
        self._scroll_offset = min(max(0.0, self._scroll_offset), self.max_scroll)

    def scroll_by(self, delta: float) -> bool:
        """按逻辑像素滚动面板内容；返回是否发生变化（滚轮 / 外部程序滚动）。"""
        old = self.scroll_offset
        if not self._set_scroll_offset(old + delta):
            return False
        self._sync_cascade_after_scroll()
        return True

    def ensure_visible(self, index: int) -> bool:
        """把第 index 行滚动到可视区内（键盘导航 / 级联定位用）。"""
        if index < 0 or index >= len(self.items):
            return False
        top = self.row_top(index)
        bottom = top + self._row_height(self.items[index])
        target = self.scroll_offset
        if top < target:
            target = top
        elif bottom > target + self.height:
            target = bottom - self.height
        return self._set_scroll_offset(target)

    def get_preferred_size(self) -> Tuple[float, float]:
        return (
            self._preferred_width
            if self._preferred_width is not None
            else self._host.menu_panel_width(self.items),
            self.content_height,
        )

    def _height_limit(self, constraints: BoxConstraints) -> float:
        limit = constraints.max_height
        # 浮层条目约束先扣掉窗口四周 margin，内容限高不能再扣第二次
        effective = self._effective_max_height()
        if effective is not None:
            limit = min(limit, effective)
        return max(0.0, limit)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        limit_h = self._height_limit(constraints)
        self.width, self.height = constraints.constrain(pref_w, min(pref_h, limit_h))
        self._clamp_scroll()
        # 先让子组件得到本帧轨道尺寸，再按最新滑块状态同步（顺序不可反）。
        self._place_scrollbar()
        self._sync_scrollbar()
        return (self.width, self.height)

    def contains(self, mx: float, my: float) -> bool:
        """窗口坐标命中（测试/级联同步使用）。"""
        ax, ay = self.get_absolute_position()
        return ax <= mx < ax + self.width and ay <= my < ay + self.height

    def _row_at(self, ly: float) -> int:
        """局部 y 命中的行下标（含分割线行，考虑滚动偏移），未命中返回 -1。"""
        if ly < 0 or ly > self.height:
            return -1
        content_y = ly + self.scroll_offset
        if content_y < 0 or content_y > self.content_height:
            return -1
        margin_y = self._item_margin_y()
        top = self._panel_pad_y()
        for i, item in enumerate(self.items):
            bottom = top + self._row_height(item)
            if top <= content_y < bottom:
                return i
            top = bottom + margin_y
        return -1

    def index_at(self, mx: float, my: float) -> int:
        """返回窗口坐标 (mx, my) 命中的菜单项下标，未命中返回 -1。"""
        if not self.contains(mx, my):
            return -1
        ax, ay = self.get_absolute_position()
        return self._row_at(my - ay)

    def _item_at_local(self, lx: float, ly: float) -> Tuple[Optional[MenuItem], int]:
        if lx < 0 or ly < 0 or lx > self.width or ly > self.height:
            return None, -1
        idx = self._row_at(ly)
        if idx < 0:
            return None, -1
        item = self.items[idx]
        if is_divider_item(item):
            return None, -1
        return item, idx

    # ==================== 事件处理 ====================

    def _handle_mouse_move(self, event):
        host = self._host
        if not host.menu_is_open():
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if event.target is self.scrollbar:
            # 指针在滚动条上：清除行高亮外观，但滚动条只是悬浮在行内容右侧的内部
            # 子组件，不是“悬停从某行变成了空行”。若照常上报 None，控制器会立即
            # sync_subpanels(panel, None)，鼠标还没越过滚动条热区就无法进入子菜单。
            # 与 antd（滚动容器不参与菜单项悬停，子菜单关闭可被进入取消）对齐：
            # 这里保留本面板已经展开的子级联，把它的父项交给宿主（仍会取消延迟关闭，
            # 且 sync_subpanels 判定 already_open 后不重建实例）。真正发生滚动时再由
            # _sync_cascade_after_scroll 截断，避免子面板与已滚走的行脱节。
            if self.hovered_index != -1:
                self.hovered_index = -1
                self.request_repaint()
            self.set_cursor(CursorType.ARROW)
            controller = host.menu_controller()
            open_parent: Optional[MenuItem] = None
            if controller is not None:
                panels = controller.panels
                level = controller.level_of(self)
                if 0 <= level < len(panels) - 1:
                    open_parent = panels[level + 1].parent_item
            host.menu_on_panel_hover(self, open_parent)
            return
        # 级联子面板的 logical_parent 是宿主（Menu / ContextMenu），子面板内的
        # MOUSE_MOVE 会沿声明链冒泡回父面板。父面板若照常处理，局部坐标落在自身
        # 矩形之外 → hover 判空 → sync_subpanels(父, None) 把刚展开的子面板收掉
        # （表现为“鼠标移入子菜单就消失”）。只处理直接命中本面板的移动。
        if event.target is not self:
            return
        item, idx = self._item_at_local(event.local_x, event.local_y)
        if idx != self.hovered_index:
            self.hovered_index = idx
            self.request_repaint()
        if item is not None and item.disabled:
            item = None
        self.set_cursor(CursorType.HAND if item is not None else CursorType.ARROW)
        host.menu_on_panel_hover(self, item)

    def _handle_mouse_down(self, event):
        host = self._host
        if not host.menu_is_open():
            return
        if not hasattr(event, "mouse") or not event.mouse:
            host.menu_close_panels()
            return
        item, _idx = self._item_at_local(event.local_x, event.local_y)
        # 面板内按下由面板消费，避免冒泡到下层内容
        event.stop_propagation()
        if getattr(event.mouse, "button", "left") != "left":
            return
        if item is None or item.disabled:
            return
        if item.children:
            host.menu_on_title_click(item, event)
            controller = host.menu_controller()
            if controller is not None:
                controller.sync_subpanels(self, item)
        else:
            host.menu_select_leaf(item.key, event)

    def _handle_mouse_leave(self, event):
        if not self._host.menu_is_open():
            return
        if event.target is not self:
            return
        mouse = getattr(event, "mouse", None)
        x = float(getattr(mouse, "x", -1.0))
        y = float(getattr(mouse, "y", -1.0))
        self._host.menu_on_panel_leave(self, x, y)

    def _handle_mouse_wheel(self, event):
        if not self._host.menu_is_open():
            return
        # 内容超出面板高度时，滚轮在面板内滚动（antd 弹层 overflow-y:auto 语义），
        # 滚动消费事件、不关闭菜单；不可滚动时才沿用"滚轮关闭"行为。
        if self.can_scroll():
            mouse = getattr(event, "mouse", None)
            vertical_delta, _horizontal = resolve_wheel_deltas(mouse if mouse is not None else object())
            delta = int(vertical_delta / 120 * _WHEEL_STEP)
            if delta:
                # 到达滚动边界仍消费本次滚轮（不理解为"关闭菜单"）
                self.scroll_by(-delta)
                event.stop_propagation()
                return
        self._host.menu_close_panels()
        event.stop_propagation()

    def _handle_key_down(self, event):
        """Dropdown 根面板持有真实焦点时的键盘入口（共享控制器 / roving focus）。"""
        if getattr(event, "target", None) is not self:
            return
        adapter = self.keyboard_host
        if adapter is not None:
            adapter._handle_menu_key_event(event)

    def bind_roving_keyboard(self, host: Any) -> None:
        """由宿主 roving focus 管理此 Dropdown 面板的键盘输入（根 / 级联一致）。"""
        if self.keyboard_host is host:
            return
        self.keyboard_host = host
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    def _on_overlay_outside_press(self, x: float, y: float):
        self._host.menu_outside_press(x, y)

    # ==================== 渲染 ====================

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：包含次级阴影溢出布局矩形的部分（AGENTS §18）。

        显隐过渡的缩放入场只向原点收缩（scale ≤ 1），故按布局矩形外扩即保守。
        """
        return shadow_group_bounds(self.width, self.height)

    def render(self, context: IGraphicsContext):
        host = self._host
        # 关闭中（退场动画帧）仍继续绘制淡出 / 缩放；其余不可见状态直接跳过
        if not host.menu_is_open() and not self._presence.is_present:
            return
        pose = self._presence.pose
        if pose.opacity >= 1.0 and pose.scale == 1.0:
            self._paint_panel(context)
            return
        # 显隐过渡：缩放原点为面板左上角（贴父项行生长），透明度同步；
        # 只改绘制期属性，绝不触发布局（AGENTS §8.7）。
        context.save()
        try:
            context.set_opacity(max(0.0, pose.opacity))
            if pose.scale != 1.0:
                context.scale(pose.scale, pose.scale)
            self._paint_panel(context)
        finally:
            context.restore()

    def _item_pad_x(self) -> float:
        """左右内边距：宿主可覆盖（ContextMenu.padding_x），默认菜单 token。"""
        getter = getattr(self._host, "menu_item_pad_x", None)
        if callable(getter):
            return float(getter())
        return float(menu_metrics()["item_pad_x"])

    def _paint_panel(self, context: IGraphicsContext):
        host = self._host
        tokens = self._tokens()
        font_size = int(tokens["font_size"])
        font = Font(size=font_size, weight=int(tokens["font_weight"]))
        active_font = Font(size=font_size, weight=int(tokens["selected_font_weight"]))
        panel_radius = float(tokens["panel_border_radius"])
        divider_color = tokens["divider"]
        divider_width = float(tokens["divider_width"])
        active_key = host.menu_active_key()
        show_icon = host.menu_show_icon()
        metrics = menu_metrics()
        hover_inset = self._item_margin_x()
        arrow_size = float(tokens.get("arrow_size", metrics["arrow_size"]))
        item_radius = float(tokens.get("sub_menu_item_border_radius", tokens["item_border_radius"]))
        margin_y = self._item_margin_y()
        pad_y = self._panel_pad_y()
        focus_rect: Optional[Rect] = None

        # 弹层表面 = colorBgElevated + 次级阴影 + 表面圆角（浮层语言统一：阴影表达
        # 层级，不再用 1px 描边）。阴影走 ``_shadow`` 位图缓存，长面板稳定帧只 blit。
        paint_shadow_group(context, Rect(0, 0, self.width, self.height), panel_radius)
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=tokens["panel_bg"],
            border_color=None,
            border_width=0,
            radius=panel_radius,
        )

        has_icon_col = any(it.checked is not None for it in self.items) or (
            show_icon and any(it.icon for it in self.items)
        )

        # 内容区裁剪到面板矩形（滚动后行不得画到面板背景之外）
        context.save_clip()
        context.clip_rect(0, 0, self.width, self.height)
        try:
            # 首行距面板顶边 = 面板上下留白（Dropdown paddingXXS / Menu 行间距）
            row_y = pad_y - self.scroll_offset
            for i, item in enumerate(self.items):
                if row_y >= self.height:
                    break
                row_h = self._row_height(item)
                if row_y + row_h <= 0:
                    row_y += row_h + margin_y
                    continue

                # 独立分割项（空标签 + divided）：整行就是一根线
                if is_divider_item(item):
                    context.draw_rectangle(
                        Rect(
                            2 * hover_inset,
                            row_y + (row_h - divider_width) / 2,
                            self.width - 4 * hover_inset,
                            divider_width,
                        ),
                        fill_color=divider_color,
                    )
                    row_y += row_h + margin_y
                    continue

                is_active = item.key == active_key
                is_hovered = i == self.hovered_index and not item.disabled
                danger = is_danger_item(item)

                # 分割线（divided 项顶部，首行不画）
                if item.divided and i > 0:
                    context.draw_rectangle(
                        Rect(2 * hover_inset, row_y, self.width - 4 * hover_inset, divider_width),
                        fill_color=divider_color,
                    )

                # antd 语义：hover = controlItemBgHover；选中/激活 = controlItemBgActive；
                # danger 项 hover 使用 error_bg（与 inline 一致）
                if is_active or is_hovered:
                    # divided 项顶部的分割线不参与高亮（行内 1px 让位给分割线）
                    bg_top = divider_width if (item.divided and i > 0) else 0.0
                    highlight = Rect(
                        hover_inset,
                        row_y + bg_top,
                        self.width - 2 * hover_inset,
                        row_h - bg_top,
                    )
                    if is_active:
                        highlight_fill = (
                            tokens["danger_item_selected_bg"]
                            if danger
                            else tokens["item_selected_bg"]
                        )
                    else:
                        highlight_fill = tokens["item_danger_hover_bg"] if danger else tokens["item_hover_bg"]
                    context.draw_rectangle(
                        highlight,
                        fill_color=highlight_fill,
                        radius=item_radius,
                    )
                    if is_hovered:
                        focus_rect = highlight

                # antd Menu token：itemHoverColor = colorText（hover 不改字色），
                # subMenuItemSelectedColor = colorPrimary（仅选中/激活项）；
                # danger 项按 hover / selected 分态，disabled 优先
                if item.disabled:
                    color_obj = tokens["item_disabled_color"]
                elif danger:
                    if is_active:
                        color_obj = tokens["danger_item_selected_color"]
                    elif is_hovered:
                        color_obj = tokens["danger_item_hover_color"]
                    else:
                        color_obj = tokens["item_danger_color"]
                elif is_active:
                    color_obj = tokens["sub_menu_item_selected_color"]
                else:
                    color_obj = tokens["item_color"]

                content_x = self._item_pad_x()
                if has_icon_col:
                    slot_w = host.menu_icon_slot(font_size)
                    if item.checked:
                        context.draw_text(
                            "✓",
                            Rect(content_x, row_y + (row_h - font_size) / 2, slot_w, font_size),
                            font,
                            color_obj,
                        )
                    elif item.icon and show_icon:
                        render_menu_icon(
                            context,
                            item.icon,
                            content_x,
                            row_y + (row_h - font_size) / 2,
                            slot_w,
                            font_size,
                            font,
                            color_obj,
                            host=self,
                        )
                    content_x += slot_w + host.menu_icon_gap()

                # 长标签按可用宽度省略（antd 弹层 text-overflow: ellipsis 语义）：
                # 可用宽度 = 面板右缘 - 右内边距 - 箭头列 - 快捷键列 - 间距
                label_right = self.width - self._item_pad_x()
                if item.children:
                    label_right -= arrow_size + 8
                shortcut_w = 0.0
                if item.shortcut:
                    shortcut_w = menu_text_width(item.shortcut, int(tokens["shortcut_font_size"]))
                    label_right -= shortcut_w + host.menu_icon_gap()
                label_max_w = max(8.0, label_right - content_x)
                label_text = ellipsize_text(item.label, font_size, label_max_w)
                label_w = min(
                    float(tokens.get("label_width", menu_text_width(label_text, font_size)))
                    + host.menu_icon_gap(),
                    label_max_w,
                )
                context.draw_text(
                    label_text,
                    Rect(
                        content_x,
                        row_y + (row_h - font_size) / 2,
                        label_w,
                        font_size,
                    ),
                    active_font if is_active else font,
                    color_obj,
                )

                if item.shortcut:
                    shortcut_size = int(tokens["shortcut_font_size"])
                    shortcut_right = self.width - self._item_pad_x()
                    if item.children:
                        shortcut_right -= arrow_size + 8
                    shortcut_color = tokens["shortcut_disabled"] if item.disabled else tokens["shortcut"]
                    context.draw_text(
                        item.shortcut,
                        Rect(
                            shortcut_right - shortcut_w,
                            row_y + (row_h - shortcut_size) / 2,
                            shortcut_w,
                            shortcut_size,
                        ),
                        Font(size=shortcut_size),
                        shortcut_color,
                    )

                if item.children:
                    from ..display.icons import Right

                    arrow_color = tokens["item_color"]
                    if item.disabled:
                        arrow_color = tokens["item_disabled_color"]
                    elif danger:
                        arrow_color = tokens["item_danger_color"]
                    arrow = Right(
                        size=arrow_size,
                        color=arrow_color,
                    )
                    arrow.parent = self
                    arrow.layout(BoxConstraints.tight(arrow_size, arrow_size))
                    arrow.set_bounds_internal(
                        self.width - self._item_pad_x() - arrow_size,
                        row_y + (row_h - arrow_size) / 2,
                        arrow_size,
                        arrow_size,
                    )
                    arrow.update_absolute_position()
                    arrow.paint(context)

                row_y += row_h + margin_y
            if focus_rect is not None and self._is_keyboard_focus_visible(self.hovered_index):
                paint_focus_ring(
                    context,
                    focus_rect,
                    item_radius,
                    border_width=float(theme_manager.current_theme.line_width),
                )
        finally:
            context.restore_clip()

        if self.can_scroll():
            self._paint_scrollbar(context)

    def _is_keyboard_focus_visible(self, item_index: Optional[int] = None) -> bool:
        """面板自身持有真实焦点、处于键盘模态，且高亮行是实际的键盘焦点行。

        Dropdown 的 roving focus 每次按键会同步 ``hovered_index``；鼠标移动到
        另一行而不按方向键时，焦点环不能追着指针跑（仅保留 hover 命令语义）。
        """
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is None or not manager.has_focus(self):
            return False
        if item_index is not None and self.keyboard_host is not None:
            focused_index = getattr(self.keyboard_host, "_focused_row", lambda: -1)()
            if focused_index != item_index:
                return False
        checker = getattr(manager, "is_focus_visible", None)
        return True if checker is None else bool(checker())

    def _paint_scrollbar(self, context: IGraphicsContext) -> None:
        """通过真实 Scrollbar 子组件绘制滑块（宽度/颜色/悬停态复用 Scrollbar token）。

        滚动条在布局期已按面板圆角内缩到右侧直边带内，滑块胶囊不会压到圆角之外；
        这里只绘制子组件，不再自绘指示条，也不改变行内容与阴影的绘制。
        """
        scrollbar = self.scrollbar
        if not scrollbar.visible or scrollbar.disabled:
            return
        if scrollbar.thumb_rect.width <= 0 or scrollbar.thumb_rect.height <= 0:
            return
        scrollbar.paint(context)


class _ProgressView:
    """``MenuPanel._anim_tween`` 兼容视图：读取显隐进度（0→1）。

    历史上 ``_anim_tween`` 是 ``Tween(0, 1)``；迁移到 ``Presence`` 后只保留只读
    ``.value`` 语义（既有测试 / 排障代码读取进度，不写回）。
    """

    __slots__ = ("_presence",)

    def __init__(self, presence: Presence):
        self._presence = presence

    @property
    def value(self) -> float:
        return self._presence.progress


class MenuPanelController:
    """多级菜单面板协调器（入栈/出栈、hover 级联、延迟关闭）。

    ``retain_root=True`` 供 Dropdown 这类「面板实例由触发器复用」的宿主使用：
    整体关闭时根面板仍播退场，但收尾只出层不销毁；子面板照常销毁。
    """

    def __init__(
        self,
        host: MenuPanelHost,
        *,
        dispose_root: bool = True,
        retain_root: bool = False,
    ):
        self._host = host
        self._dispose_root = dispose_root
        self._retain_root = retain_root
        self._panels: List[MenuPanel] = []
        self._root: Optional[MenuPanel] = None
        self._auto_close_timer_id: Optional[int] = None

    @property
    def root_panel(self) -> Optional[MenuPanel]:
        return self._root

    @property
    def panels(self) -> Tuple[MenuPanel, ...]:
        return tuple(self._panels)

    @property
    def deepest_panel(self) -> Optional[MenuPanel]:
        return self._panels[-1] if self._panels else None

    # ==================== 面板构建 ====================

    def build_root_panel(
        self,
        items: List[MenuItem],
        parent_item: Optional[MenuItem],
        placement: OverlayPlacement,
        dismiss_on_outside_click: bool = True,
        max_height: Optional[float] = None,
        max_height_provider: Optional[Callable[[], Optional[float]]] = None,
    ) -> MenuPanel:
        """构建并采用根面板（重置所有级联面板）。"""
        # 切换 / 重置根面板（如悬停另一顶级项）是语义替换：旧面板立即出层，
        # 不播退场（整体关闭才走 close_all 的退场路径）。
        self.close_all(animate=False)
        panel = MenuPanel(
            self._host,
            items,
            parent_item,
            level=0,
            placement=placement,
            dismiss_on_outside_click=dismiss_on_outside_click,
            max_height=max_height,
            max_height_provider=max_height_provider,
        )
        self._root = panel
        self._panels.append(panel)
        self._push(panel)
        return panel

    def attach_root_panel(self, panel: MenuPanel) -> None:
        """注册已由外部 adopt 的根面板（ContextMenu 自身即根面板）。"""
        self.close_all(animate=False)
        self._root = panel
        self._panels.append(panel)

    def sync_subpanels(self, panel: MenuPanel, hovered_item: Optional[MenuItem]) -> bool:
        """hover 同步级联面板：保留已展开的同项子面板，切换项时替换，逐级截断。

        与 antd（rc-menu SubMenu）一致：鼠标在同一个父项内继续移动不应重建子面板
        ——否则面板实例被反复替换，入场动画每次从 0 重播，表现为子菜单闪烁。
        """
        try:
            level = self._panels.index(panel)
        except ValueError:
            return False
        # 先判定"该项的子面板已展开"：保留实例，只截断更深的级联
        already_open = (
            hovered_item is not None
            and level + 1 < len(self._panels)
            and self._panels[level + 1].parent_item is hovered_item
        )
        keep = level + 2 if already_open else level + 1
        changed = False
        while len(self._panels) > keep:
            closed = self._panels.pop()
            self._host.menu_on_subpanel_close(closed)
            self._dispose_panel(closed)
            changed = True
        if already_open or hovered_item is None or not hovered_item.children:
            return changed
        placement, sub_max_height = self._subpanel_placement(panel, hovered_item)
        sub = MenuPanel(
            self._host,
            hovered_item.children,
            parent_item=hovered_item,
            level=level + 1,
            placement=placement,
            dismiss_on_outside_click=False,
            max_height=sub_max_height,
            max_height_provider=lambda: self._subpanel_height_limit(panel, hovered_item),
        )
        self._panels.append(sub)
        self._push(sub)
        self._host.menu_on_subpanel_open(sub)
        return True

    def _subpanel_height_limit(self, panel: MenuPanel, item: MenuItem) -> Optional[float]:
        """子面板高度上限：随父面板滚动 / 窗口 resize 动态重算。"""
        root = self._host.get_root_window()
        if root is None:
            return None
        index = next((i for i, it in enumerate(panel.items) if it is item), -1)
        row_top = panel.row_top(index) - panel.scroll_offset if index >= 0 else 0.0
        _ax, ay = panel.get_absolute_position()
        cap, _align = vertical_fit(
            ay + row_top, panel._row_height(item), 0.0, float(root.height), WINDOW_MARGIN
        )
        return cap

    @staticmethod
    def _row_offset(panel: MenuPanel, item: MenuItem) -> float:
        """子面板顶边相对父面板的可见纵向偏移（计入父面板滚动）。"""
        for i, it in enumerate(panel.items):
            if it is item:
                return panel.row_top(i) - panel.scroll_offset
        return 0.0

    def _subpanel_placement(self, panel: MenuPanel, item: MenuItem) -> Tuple[OverlayPlacement, float]:
        """计算级联子面板放置：右侧优先 + 垂直 start/end 对齐 + 高度上限。

        对齐语义与 antd rc-trigger 的 ``rightTop`` / ``rightBottom`` 一致：
        空间足够时子面板顶边对齐 hover 行（start）；底部放不下但上方放得下时
        子面板底边对齐 hover 行底（end）；高度上限取行上下两侧可用空间的较大值，
        超长列表在面板内部滚动，且弹层始终贴在触发行上、不超出窗口。
        """
        root = self._host.get_root_window()
        margin = WINDOW_MARGIN
        win_h = float(root.height) if root is not None else 0.0
        children = item.children or []
        pref_h = menu_panel_content_height(self._host, children)
        index = next((i for i, it in enumerate(panel.items) if it is item), -1)
        row_top = panel.row_top(index) - panel.scroll_offset if index >= 0 else 0.0
        row_h = panel._row_height(item)
        _ax, ay = panel.get_absolute_position()
        cap, align = vertical_fit(ay + row_top, row_h, pref_h, win_h, margin)
        dy = row_top if align == "start" else row_top + row_h - panel.height
        placement = OverlayPlacement(
            anchor=panel,
            preferred_side=OverlaySide.RIGHT,
            offset=(POPUP_GAP, dy),
            margin=margin,
            cross_axis_align=align,
        )
        return placement, cap

    def close_deepest(self) -> Optional[MenuPanel]:
        """关闭最深层子面板（根面板保留）。"""
        if len(self._panels) <= 1:
            return None
        panel = self._panels.pop()
        self._host.menu_on_subpanel_close(panel)
        self._dispose_panel(panel)
        return panel

    # ==================== 键盘导航 ====================

    def active_panel(self) -> Optional[MenuPanel]:
        """当前接收键盘导航的面板（最深层）。"""
        return self.deepest_panel or self._root

    def move_hover(self, delta: int) -> bool:
        """在当前面板内移动高亮项（跳过禁用项与分割线）。"""
        panel = self.active_panel()
        if panel is None or not panel.items:
            return False
        count = len(panel.items)
        index = panel.hovered_index
        for _ in range(count):
            if index < 0:
                index = 0 if delta > 0 else count - 1
            else:
                index = (index + delta) % count
            item = panel.items[index]
            if not item.disabled and not is_divider_item(item):
                panel.hovered_index = index
                panel.ensure_visible(index)
                panel.request_repaint()
                return True
        return False

    def focus_first(self, panel: MenuPanel) -> None:
        """把面板高亮定位到第一个可用项。"""
        for index, item in enumerate(panel.items):
            if not item.disabled and not is_divider_item(item):
                panel.hovered_index = index
                panel.ensure_visible(index)
                panel.request_repaint()
                return

    def activate_hovered(self, event=None) -> bool:
        """Enter：有子菜单则展开，叶子项交给宿主选择。"""
        panel = self.active_panel()
        if panel is None:
            return False
        index = panel.hovered_index
        if index < 0 or index >= len(panel.items):
            return False
        item = panel.items[index]
        if item.disabled or is_divider_item(item):
            return False
        if item.children:
            return self.open_hovered_submenu()
        self._host.menu_select_leaf(item.key, event)
        return True

    def open_hovered_submenu(self) -> bool:
        """→：展开当前高亮项的子菜单并聚焦首项。"""
        panel = self.active_panel()
        if panel is None:
            return False
        index = panel.hovered_index
        if index < 0 or index >= len(panel.items):
            return False
        item = panel.items[index]
        if item.disabled or not item.children:
            return False
        self._host.menu_on_title_click(item)
        self.sync_subpanels(panel, item)
        subpanel = self.deepest_panel
        if subpanel is not None and subpanel is not panel:
            self.focus_first(subpanel)
            return True
        return False

    def _root_host(self) -> "MenuPanelHost":
        """根面板的键盘宿主：Dropdown 用 roving focus，其余仍是原宿主。"""
        if self._root is not None and self._root.keyboard_host is not None:
            host: MenuPanelHost = self._root.keyboard_host
            return host
        return self._host

    def handle_key(self, event) -> bool:
        """处理菜单键盘事件（↑↓ / →← / Enter / Esc）；返回是否已消费。"""
        host = self._root_host()
        if not host.menu_is_open():
            return False
        key_name = getattr(getattr(event, "key", None), "key_name", "")
        if key_name in ("ArrowDown", "ArrowUp"):
            step = 1 if key_name == "ArrowDown" else -1
            move = getattr(host, "_move_focused_row", None)
            if callable(move):
                move(step)
            else:
                self.move_hover(step)
            return True
        if key_name == "ArrowRight":
            self._before_arrow_command(host)
            self.open_hovered_submenu()
            self._after_arrow_command(host)
            return True
        if key_name == "ArrowLeft":
            closed = self.close_deepest()
            if closed is not None:
                self._sync_host_focus(host)
            return True
        if key_name == "Enter":
            self._before_arrow_command(host)
            self.activate_hovered(event)
            self._after_arrow_command(host)
            return True
        if key_name == "Escape":
            if len(self._panels) > 1:
                # Esc 逐层退出，与 Menu / ContextMenu / Dropdown 共用本分支。
                close = getattr(host, "_close_focused_panel", None)
                if callable(close):
                    close()
                else:
                    self.close_deepest()
                self._sync_host_focus(host)
                return True
            host.menu_close_panels()
            return True
        return False

    @staticmethod
    def _sync_host_focus(host: MenuPanelHost) -> None:
        sync = getattr(host, "_sync_focus_to_deepest", None)
        if callable(sync):
            sync()

    def _before_arrow_command(self, host: MenuPanelHost) -> None:
        """宿主 roving focus 持久化的是最新焦点行；展开 / 激活前对齐到活动面板。"""
        sync = getattr(host, "_before_menu_arrow_command", None)
        if callable(sync):
            sync()

    def _after_arrow_command(self, host: MenuPanelHost) -> None:
        sync = getattr(host, "_after_menu_arrow_command", None)
        if callable(sync):
            sync()

    def _push(self, panel: MenuPanel, *, adopt: bool = True):
        root = self._host.get_root_window()
        if root is None:
            return
        if not adopt:
            return
        tokens = panel._tokens()
        root.overlay_host.adopt(
            panel,
            layer="popover",
            owner=panel._owner_component(self._host),
            placement=panel.overlay_placement,
            dismiss_on_outside_click=panel.overlay_dismiss_on_outside_click,
            consume_outside_press=bool(tokens.get("consume_outside_press", False)),
        )

    def _dispose_panel(
        self,
        panel: MenuPanel,
        animate: bool = True,
        on_settled: Optional[Callable[[], None]] = None,
    ):
        """摘除面板：默认先播收起动画（antd zoom-big-fast），结束后再出层。

        Args:
            panel: 待摘除面板。
            animate: True 时播退场动画后再 ``overlay_host.dispose``；False 立即出层。
            on_settled: 出层完成后回调（``close_all`` 用它统计「全部收尾」；
                无窗口 / 立即出层 / 动画收尾都会恰好调用一次）。
        """
        root = self._host.get_root_window()
        if root is None:
            if on_settled is not None:
                on_settled()
            return

        def _finish() -> None:
            try:
                root.overlay_host.dispose(panel)
            finally:
                if on_settled is not None:
                    on_settled()

        # animate_close 返回 True：收尾回调已接管（异步中，或已同步出层）；
        # False：面板从未显示，调用方立即出层（回调不会触发）。
        if animate and panel.animate_close(_finish):
            return
        root.overlay_host.dispose(panel)
        if on_settled is not None:
            on_settled()

    def dispose_all(self) -> None:
        """宿主卸载 / 重建：立即销毁全部面板（取消挂起退场，实例进入终态）。"""
        self.cancel_auto_close()
        panels = list(self._panels)
        if self._root is not None and self._root not in panels:
            panels.append(self._root)
        self._panels.clear()
        self._root = None
        for panel in panels:
            host = panel.get_root_window()
            if host is not None:
                host.overlay_host.dispose(panel)

    # ==================== 查询 / 关闭 ====================

    def level_of(self, panel: MenuPanel) -> int:
        try:
            return self._panels.index(panel)
        except ValueError:
            return -1

    def point_in_panels(self, x: float, y: float, min_level: int = 0) -> bool:
        return any(p.level >= min_level and p.contains(x, y) for p in self._panels)

    def panel_at(self, x: float, y: float) -> Optional[MenuPanel]:
        """窗口坐标命中的最上层面板（含滚动偏移无关的矩形命中）。"""
        for panel in reversed(self._panels):
            if panel.contains(x, y):
                return panel
        return None

    def point_in_bar(self, x: float, y: float) -> bool:
        return self._host.menu_point_in_trigger(x, y)

    def close_all(
        self,
        animate: bool = True,
        *,
        on_closed: Optional[Callable[[], None]] = None,
    ):
        """关闭全部面板：逐面板播放退场，收尾后出层（整体关闭的唯一入口）。

        控制器列表在**开始关闭时立即清空**：交互、hover 同步与 ``open_keys``
        同步失效（视觉在退场动画里继续）；每个面板独立收尾——
        ``dispose_root=True``（Menu）出层销毁，``dispose_root=False``
        （ContextMenu 自身即根面板）只播退场、不摘层，由宿主在 ``on_closed``
        里收尾（如 ``hide()`` 触发关闭回调 / 焦点归还）。``retain_root=True``
        （Dropdown）根面板退场后只出层保留实例，下次打开复用同一个 ``MenuPanel``。

        Args:
            animate: True 时各面板播放退场动画（antd zoom-big-fast 语义）；
                False 立即出层（卸载 / 重置路径）。动效关闭或无动画环境时
                Presence 走同步降级，回调立即触发。
            on_closed: 全部门板收尾后回调（恰好一次；面板为空时立即触发）。
        """
        self.cancel_auto_close()
        panels = list(self._panels)
        root = self._root
        self._panels.clear()
        self._root = None
        if not panels:
            if on_closed is not None:
                on_closed()
            return
        remaining = [len(panels)]

        def _settle() -> None:
            remaining[0] -= 1
            if remaining[0] <= 0 and on_closed is not None:
                on_closed()

        for panel in panels:
            if panel is root and not self._dispose_root:
                # 根面板（ContextMenu 自身）不摘层：只播退场，宿主 on_closed 收尾。
                # animate_close 返回 True 表示收尾回调接管（含同步降级路径）。
                if animate and panel.animate_close(_settle):
                    continue
                _settle()
            elif panel is root and self._retain_root:
                # Dropdown：退场后只出层保留实例（不置终态），重新打开复用同一对象。
                retained = panel

                def _release() -> None:
                    self._release_retained_root(retained, _settle)

                if animate and panel.animate_close(_release):
                    continue
                self._release_retained_root(retained, _settle)
            else:
                self._dispose_panel(panel, animate=animate, on_settled=_settle)

    @staticmethod
    def _release_retained_root(panel: MenuPanel, on_settled: Callable[[], None]) -> None:
        root = panel.get_root_window()
        try:
            if root is not None:
                root.overlay_host.release(panel)
            panel._reset_scrollbar_interaction()
            panel._visible = False
        finally:
            panel._presence.snap_present(False)
            on_settled()

    # ==================== 延迟关闭 ====================

    def schedule_auto_close(self):
        """鼠标移出所有浮层区域后延迟关闭（面板间隙穿越时不闪烁）。"""
        if self._auto_close_timer_id is not None:
            return
        root = self._host.get_root_window()
        if root is None:
            return
        delay_ms = max(0, int(self._host.menu_close_delay_ms()))
        if delay_ms == 0:
            self._auto_close_tick()
            return
        self._auto_close_timer_id = root.timer_manager.set_timer(
            self._auto_close_tick, delay_ms
        )

    def cancel_auto_close(self):
        if self._auto_close_timer_id is not None:
            root = self._host.get_root_window()
            if root is not None:
                root.timer_manager.kill_timer(self._auto_close_timer_id)
            self._auto_close_timer_id = None

    def _auto_close_tick(self):
        self._auto_close_timer_id = None
        if self._host.menu_is_open():
            self._host.menu_close_panels()


__all__ = [
    "MenuPanel",
    "MenuPanelController",
    "MenuPanelHost",
    "menu_panel_content_height",
    "vertical_fit",
]
