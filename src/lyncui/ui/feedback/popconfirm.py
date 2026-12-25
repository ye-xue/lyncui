"""Popconfirm 气泡确认框：锚定触发组件旁的轻量二次确认。

对齐 AntD ``Popconfirm``（title / description / ok_text / cancel_text / ok_type /
show_cancel / icon / trigger / open / on_confirm / on_cancel）。
气泡复用 ``build_bubble_path`` 箭头轮廓与 ``OverlayPlacement`` 翻转/夹取；
与 Tooltip / Popover 不同，气泡必须参与命中（确认 / 取消按钮可点击）。
"""

import asyncio
import inspect
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.background import run_in_background
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import popconfirm_metrics
from .._single_child import SingleChildPropertyMixin
from .._trigger_modes import TriggerSelection, normalize_trigger_modes
from ..core import BoxConstraints, Component
from ..display.button import Button
from ..display.icon import Icon
from ..display.icons import QuestionCircle, Warning
from ..enums import ButtonColor, TriggerMode
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._anchored_bubble import _AnchoredBubbleBase, build_bubble_path, outward_offset, wrap_text
from ._shadow import paint_shadow_group, shadow_group_bounds

_HOVER_CLOSE_MS = 150


def _semantic_icon_color(theme, _ok_type: ButtonColor):
    """antd Popconfirm 图标恒为 colorWarning（与 okType 无关）。"""
    return theme.warning


class _PopconfirmBubble(_AnchoredBubbleBase):
    """Popconfirm 交互气泡：参与命中（按钮可点击），字符串标题/描述自绘。"""

    default_layer = None

    def __init__(self, popconfirm: "Popconfirm"):
        super().__init__(popconfirm)
        self._popconfirm = popconfirm
        self._ok_button: Optional[Button] = None
        self._cancel_button: Optional[Button] = None
        self._title_widget: Optional[Component] = None
        self._desc_widget: Optional[Component] = None
        self._icon_widget: Optional[Component] = None
        self._title_lines: List[str] = []
        self._desc_lines: List[str] = []
        # 图标是否是组件自动创建的（颜色/尺寸来自主题）；用户传 Component 时为 False
        self._icon_uses_theme_color = False
        # 悬浮触发：指针移入气泡时取消关闭计时，移出时重新计时
        self.on(EventType.MOUSE_ENTER, lambda e: popconfirm._cancel_hover_close())
        self.on(EventType.MOUSE_LEAVE, lambda e: popconfirm._handle_mouse_leave(e))

    def _on_overlay_outside_press(self, x: float, y: float):
        self._popconfirm._request_open(False)

    # ==================== 子组件同步 ====================

    def _detach_widgets(self) -> None:
        for widget in (self._ok_button, self._cancel_button, self._title_widget, self._desc_widget, self._icon_widget):
            if widget is not None and widget.parent is self:
                self.remove_child(widget)
        self._ok_button = None
        self._cancel_button = None
        self._title_widget = None
        self._desc_widget = None
        self._icon_widget = None
        self._icon_uses_theme_color = False

    def _sync_widgets(self) -> None:
        self._detach_widgets()
        pc = self._popconfirm
        metrics = popconfirm_metrics()
        icon_size = float(metrics["icon_size"])

        icon = pc.icon
        if icon is not None:
            if isinstance(icon, Component):
                self._icon_widget = icon
                self._icon_uses_theme_color = False
            else:
                self._icon_widget = Icon(
                    text=str(icon), size=icon_size, color=pc._icon_color()
                )
                self._icon_uses_theme_color = True
        else:
            factory = Warning if pc.ok_type == ButtonColor.DANGER else QuestionCircle
            self._icon_widget = factory(size=icon_size, color=pc._icon_color())
            self._icon_uses_theme_color = True

        title = pc.title
        if isinstance(title, Component):
            self._title_widget = title
        description = pc.description
        if isinstance(description, Component):
            self._desc_widget = description

        ok_props = dict(pc.ok_button_props or {})
        ok_props.setdefault("text", pc.ok_text)
        ok_props.setdefault("size", "small")
        ok_props.setdefault("variant", "solid")
        ok_props.setdefault("color", pc.ok_type)
        ok_props["on_click"] = self._handle_ok_click
        self._ok_button = Button(**ok_props)

        if pc.show_cancel:
            cancel_props = dict(pc.cancel_button_props or {})
            cancel_props.setdefault("text", pc.cancel_text)
            cancel_props.setdefault("size", "small")
            cancel_props["on_click"] = self._handle_cancel_click
            self._cancel_button = Button(**cancel_props)

        for widget in (
            self._icon_widget,
            self._title_widget,
            self._desc_widget,
            self._ok_button,
            self._cancel_button,
        ):
            if widget is not None:
                self.add_child(widget)
        self._sync_loading()

    def _sync_loading(self) -> None:
        loading = self._popconfirm.confirm_loading
        if self._ok_button is not None:
            self._ok_button.loading = loading
            self._ok_button.disabled = loading
        if self._cancel_button is not None:
            self._cancel_button.disabled = loading

    def _handle_ok_click(self, event):
        self._popconfirm._handle_confirm(event)

    def _handle_cancel_click(self, event):
        self._popconfirm._handle_cancel_click(event)

    # ==================== 尺寸测量 ====================

    def _natural_text_width(self, value: Union[str, Component]) -> float:
        from ...core.text_utils import estimate_text_width

        if isinstance(value, Component):
            return value.get_preferred_size()[0]
        if not value:
            return 0.0
        font_size = theme_manager.current_theme.font_size_base
        return float(estimate_text_width(str(value), font_size))

    def _measure(self, max_width: float) -> Tuple[float, float]:
        if self._popconfirm._bubble_dirty:
            self._sync_widgets()
            self._popconfirm._bubble_dirty = False
        pc = self._popconfirm
        metrics = popconfirm_metrics()
        t = theme_manager.current_theme
        pad_h = float(metrics["padding_h"])
        pad_v = float(metrics["padding_v"])
        icon_size = float(metrics["icon_size"])
        desc_gap = float(metrics["desc_gap"])

        if self._icon_widget is not None and self._icon_uses_theme_color:
            # B3-5：图标为组件自动创建时，每轮 layout 重读主题语义色 / 尺寸，
            # 避免气泡存活期间切主题后图标停留首帧快照。
            setattr(self._icon_widget, "color", pc._icon_color())
            setattr(self._icon_widget, "size", icon_size)

        icon_w = icon_size + float(metrics["icon_gap"])
        text_natural = max(
            self._natural_text_width(pc.title),
            self._natural_text_width(pc.description) if pc.description else 0.0,
        )
        buttons_w = 0.0
        if self._ok_button is not None:
            buttons_w += self._ok_button.get_preferred_size()[0]
        if self._cancel_button is not None:
            buttons_w += self._cancel_button.get_preferred_size()[0] + float(metrics["button_gap"])
        wanted = max(text_natural + icon_w, buttons_w, float(metrics["min_width"]))
        width = min(wanted + pad_h * 2, float(metrics["max_width"]), max_width)

        text_w = max(10.0, width - pad_h * 2 - icon_w)
        font_size = t.font_size_base
        title_lines = wrap_text(str(pc.title), text_w, font_size) if isinstance(pc.title, str) and pc.title else []
        desc_lines = (
            wrap_text(str(pc.description), text_w, font_size)
            if isinstance(pc.description, str) and pc.description
            else []
        )
        self._title_lines = title_lines
        self._desc_lines = desc_lines

        content_h: float = len(title_lines) * (font_size + 4)
        if desc_lines:
            if title_lines:
                content_h += desc_gap
            content_h += len(desc_lines) * (font_size + 4)
        if self._title_widget is not None:
            _, h = self._title_widget.layout(BoxConstraints(0, text_w, 0, float("inf")))
            content_h = max(content_h, h)
        if self._desc_widget is not None:
            _, h = self._desc_widget.layout(BoxConstraints(0, text_w, 0, float("inf")))
            content_h += (desc_gap if self._title_widget is not None else 0) + h

        if self._icon_widget is not None:
            self._icon_widget.layout(BoxConstraints(0, icon_size, 0, icon_size))
        button_h = 0.0
        for button in (self._ok_button, self._cancel_button):
            if button is not None:
                _, bh = button.get_preferred_size()
                button_h = max(button_h, bh)

        height = pad_v * 2 + max(content_h, icon_size) + float(metrics["button_gap"]) + button_h
        return (width, height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self._measure(constraints.max_width)
        self.width, self.height = constraints.constrain(pref_w, pref_h)
        metrics = popconfirm_metrics()
        pad_h = float(metrics["padding_h"])
        pad_v = float(metrics["padding_v"])
        gap = float(metrics["button_gap"])
        icon_size = float(metrics["icon_size"])
        desc_gap = float(metrics["desc_gap"])
        icon_w = icon_size + float(metrics["icon_gap"])

        text_x = pad_h + icon_w
        text_w = max(10.0, self.width - pad_h - text_x)

        y = pad_v
        if self._icon_widget is not None:
            self._icon_widget.set_bounds_internal(pad_h, pad_v, icon_size, icon_size)

        font_size = theme_manager.current_theme.font_size_base
        line_h = font_size + 4
        if self._title_widget is not None:
            w, h = self._title_widget.layout(BoxConstraints(0, text_w, 0, float("inf")))
            self._title_widget.set_bounds_internal(text_x, y, w, h)
            y += h
        else:
            y += len(self._title_lines) * line_h
        if self._desc_widget is not None:
            y += desc_gap
            w, h = self._desc_widget.layout(BoxConstraints(0, text_w, 0, float("inf")))
            self._desc_widget.set_bounds_internal(text_x, y, w, h)
        elif self._desc_lines:
            y += desc_gap

        button_y = self.height - pad_v - max(
            (b.get_preferred_size()[1] for b in (self._ok_button, self._cancel_button) if b is not None),
            default=0.0,
        )
        x = self.width - pad_h
        for button in (self._cancel_button, self._ok_button):
            if button is None:
                continue
            bw, bh = button.get_preferred_size()
            x -= bw
            button.layout(BoxConstraints(0, bw, 0, bh))
            button.set_bounds_internal(x, button_y, bw, bh)
            x -= gap
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def _render_content(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        metrics = popconfirm_metrics()
        side = self._resolved_side
        radius = t.border_radius_lg
        arrow = float(metrics["arrow_size"])
        tip_x, tip_y = self._arrow_tip_local()

        path = build_bubble_path(
            context,
            width=self.width,
            height=self.height,
            tip_x=tip_x,
            tip_y=tip_y,
            side=side,
            arrow_size=arrow,
            radius=radius,
        )
        # 真实软阴影（secondary 档成组）：先于表面绘制，替代旧「实心偏移色块」假阴影
        paint_shadow_group(context, Rect(0.0, 0.0, self.width, self.height), radius)
        context.draw_path(path, fill_color=t.bg_elevated)
        path.dispose()

        if self._icon_widget is not None:
            self._icon_widget.paint(context)
        if self._title_widget is not None:
            self._title_widget.paint(context)

        metrics_pad = popconfirm_metrics()
        pad_h = float(metrics_pad["padding_h"])
        pad_v = float(metrics_pad["padding_v"])
        desc_gap = float(metrics_pad["desc_gap"])
        font_size = t.font_size_base
        line_h = font_size + 4
        text_x = pad_h + float(metrics_pad["icon_size"]) + float(metrics_pad["icon_gap"])
        y = pad_v
        if self._title_widget is None:
            # antd：有描述时标题 fontWeightStrong(600)，无描述时 normal
            title_weight = (
                theme_manager.current_theme.font_weight_strong
                if self._popconfirm.description
                else theme_manager.current_theme.font_weight_normal
            )
            font = Font(size=font_size, weight=title_weight)
            for line in self._title_lines:
                context.draw_text(line, Rect(text_x, y, self.width - pad_h - text_x, line_h), font, t.text)
                y += line_h
        elif self._title_lines:
            y += len(self._title_lines) * line_h
        if self._desc_widget is not None:
            self._desc_widget.paint(context)
        elif self._desc_lines:
            y += desc_gap
            font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)
            for line in self._desc_lines:
                context.draw_text(
                    line, Rect(text_x, y, self.width - pad_h - text_x, line_h), font, t.text_secondary
                )
                y += line_h
        if self._cancel_button is not None:
            self._cancel_button.paint(context)
        if self._ok_button is not None:
            self._ok_button.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        left, top, width, height = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height)
        right = max(left + width, sx + sw)
        bottom = max(top + height, sy + sh)
        left = min(left, sx)
        top = min(top, sy)
        return (left, top, right - left, bottom - top)

    # ==================== 命中 ====================

    def find_component_at(self, x: float, y: float):
        # 退场动画期间视觉仍在，但点击路由到下层（与关闭语义一致）
        if self.is_closing or not self.visible or not self.contains_point(x, y):
            return None
        for child in reversed(self._children):
            if not child.visible:
                continue
            result = child.find_component_at(x - child.offset_x, y - child.offset_y)
            if result is not None:
                return result
        return self


class Popconfirm(SingleChildPropertyMixin, Component):
    """气泡确认框。

    用法::

        Popconfirm(title="确认删除该记录？", ok_type="danger", child=Button(text="删除"),
                   on_confirm=lambda e: delete())
    """

    BUBBLE_GAP = 8
    ARROW_SIZE = 6
    VIEWPORT_MARGIN = 8

    def __init__(
        self,
        title: Union[str, Component] = "",
        description: Optional[Union[str, Component]] = None,
        ok_text: str = "确定",
        cancel_text: str = "取消",
        ok_type: Union[ButtonColor, str] = ButtonColor.PRIMARY,
        ok_button_props: Optional[Dict[str, Any]] = None,
        cancel_button_props: Optional[Dict[str, Any]] = None,
        show_cancel: bool = True,
        icon: Optional[Union[str, Component]] = None,
        placement: Union[OverlaySide, str] = OverlaySide.TOP,
        trigger: TriggerSelection = TriggerMode.CLICK,
        open: Optional[bool] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        on_confirm: Optional[Callable[[Any], Any]] = None,
        on_cancel: Optional[Callable[[Any], None]] = None,
        confirm_loading: Optional[bool] = None,
        child: Optional[Component] = None,
        disabled: bool = False,
        **kwargs,
    ):
        """
        Args:
            title: 主文案（字符串或组件）
            description: 补充说明（字符串或组件）
            ok_text: 确认按钮文案
            cancel_text: 取消按钮文案
            ok_type: 确认按钮颜色（危险操作传 ``"danger"``）
            ok_button_props: 透传 Button 的额外参数
            cancel_button_props: 透传 Button 的额外参数
            show_cancel: 是否显示取消按钮
            icon: 自定义图标（字符串为字形，或组件；None 默认 QuestionCircle，danger 用 Warning）
            placement: 气泡方向（top/bottom/left/right，自动翻转）
            trigger: 触发方式（click / hover / focus 组合，默认 click）
            open: 受控开关（None 非受控）
            on_open_change: 开合变化回调
            on_confirm: 确认回调；返回 awaitable 时自动 loading
            on_cancel: 取消回调
            confirm_loading: 受控确认 loading（None 非受控）
            child: 触发组件（必填）
            disabled: 禁用时不响应触发；已打开时立即关闭
        """
        super().__init__(**kwargs)

        self._title: Union[str, Component] = ""
        self._description: Optional[Union[str, Component]] = None
        self._ok_text = "确定"
        self._cancel_text = "取消"
        self._ok_type = ButtonColor.PRIMARY
        self._ok_button_props: Optional[Dict[str, Any]] = None
        self._cancel_button_props: Optional[Dict[str, Any]] = None
        self._show_cancel = True
        self._icon: Optional[Union[str, Component]] = None
        self._placement = OverlaySide.TOP
        self._triggers: FrozenSet[TriggerMode] = normalize_trigger_modes(
            trigger, allowed=(TriggerMode.CLICK, TriggerMode.HOVER, TriggerMode.FOCUS),
            param_name="Popconfirm.trigger",
        )
        self._open_setting: Optional[bool] = None
        self._is_open = False
        self._on_open_change = on_open_change
        self._on_confirm = on_confirm
        self._on_cancel = on_cancel
        self._confirm_loading_setting: Optional[bool] = None
        self._loading_internal = False
        self._bubble: Optional[_PopconfirmBubble] = None
        self._bubble_dirty = True
        self._controlled_open = open is not None
        self._child = child
        self._escape_registered = False
        self._hover_timer_id: Optional[int] = None
        self._pending_generation = 0

        if child is not None:
            child.parent = self
            self._children.append(child)

        self._title = title
        self.description = description
        self.ok_text = ok_text
        self.cancel_text = cancel_text
        self.ok_type = self.convert_enum(ok_type, ButtonColor)
        self.ok_button_props = ok_button_props
        self.cancel_button_props = cancel_button_props
        self.show_cancel = show_cancel
        self.icon = icon
        self.placement = OverlaySide.coerce(placement)
        self._disabled = False
        self.disabled = disabled
        if open is not None:
            self.open = open
        self._confirm_loading_setting = confirm_loading

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_CLICK, self._handle_trigger_click, capture=True)
        if child is not None:
            child.on(EventType.FOCUS_IN, self._handle_focus_in)
            child.on(EventType.FOCUS_OUT, self._handle_focus_out)

    # ==================== 属性 ====================

    @property
    def title(self) -> Union[str, Component]:
        return self._title

    @title.setter
    def title(self, value: Union[str, Component]):
        if self._title is value or self._title == value:
            return
        self._title = value
        self._request_bubble_update(layout=True)

    @property
    def description(self) -> Optional[Union[str, Component]]:
        return self._description

    @description.setter
    def description(self, value: Optional[Union[str, Component]]):
        if self._description is value or self._description == value:
            return
        self._description = value
        self._request_bubble_update(layout=True)

    @property
    def ok_text(self) -> str:
        return self._ok_text

    @ok_text.setter
    def ok_text(self, value: str):
        value = str(value)
        if self._ok_text == value:
            return
        self._ok_text = value
        self._request_bubble_update(layout=True)

    @property
    def cancel_text(self) -> str:
        return self._cancel_text

    @cancel_text.setter
    def cancel_text(self, value: str):
        value = str(value)
        if self._cancel_text == value:
            return
        self._cancel_text = value
        self._request_bubble_update(layout=True)

    @property
    def ok_type(self) -> ButtonColor:
        return self._ok_type

    @ok_type.setter
    def ok_type(self, value: Union[ButtonColor, str]):
        converted = self.convert_enum(value, ButtonColor)
        if self._ok_type == converted:
            return
        self._ok_type = converted
        self._request_bubble_update(layout=True)

    @property
    def ok_button_props(self) -> Optional[Dict[str, Any]]:
        return self._ok_button_props

    @ok_button_props.setter
    def ok_button_props(self, value: Optional[Dict[str, Any]]):
        if value is not None and not isinstance(value, dict):
            raise ValueError(f"Popconfirm.ok_button_props 必须是 dict 或 None，收到 {type(value).__name__}")
        if self._ok_button_props == value:
            return
        self._ok_button_props = dict(value) if value else None
        self._request_bubble_update(layout=True)

    @property
    def cancel_button_props(self) -> Optional[Dict[str, Any]]:
        return self._cancel_button_props

    @cancel_button_props.setter
    def cancel_button_props(self, value: Optional[Dict[str, Any]]):
        if value is not None and not isinstance(value, dict):
            raise ValueError(
                f"Popconfirm.cancel_button_props 必须是 dict 或 None，收到 {type(value).__name__}"
            )
        if self._cancel_button_props == value:
            return
        self._cancel_button_props = dict(value) if value else None
        self._request_bubble_update(layout=True)

    @property
    def show_cancel(self) -> bool:
        return self._show_cancel

    @show_cancel.setter
    def show_cancel(self, value: bool):
        value = bool(value)
        if self._show_cancel == value:
            return
        self._show_cancel = value
        self._request_bubble_update(layout=True)

    @property
    def icon(self) -> Optional[Union[str, Component]]:
        return self._icon

    @icon.setter
    def icon(self, value: Optional[Union[str, Component]]):
        if self._icon is value or self._icon == value:
            return
        self._icon = value
        self._request_bubble_update(layout=True)

    @property
    def placement(self) -> OverlaySide:
        return self._placement

    @placement.setter
    def placement(self, value: Union[OverlaySide, str]):
        converted = OverlaySide.coerce(value)
        if self._placement == converted:
            return
        self._placement = converted
        if self._is_open and self._bubble is not None:
            self._adopt_bubble()
        self._request_bubble_update(layout=True)

    @property
    def trigger(self) -> FrozenSet[TriggerMode]:
        return self._triggers

    @trigger.setter
    def trigger(self, value: TriggerSelection):
        converted = normalize_trigger_modes(
            value, allowed=(TriggerMode.CLICK, TriggerMode.HOVER, TriggerMode.FOCUS),
            param_name="Popconfirm.trigger",
        )
        if self._triggers == converted:
            return
        self._triggers = converted

    @property
    def open(self) -> bool:
        return self._open_setting if self._open_setting is not None else self._is_open

    @open.setter
    def open(self, value: bool):
        if self._controlled_open:
            self._open_setting = bool(value)
        self._set_open(bool(value), notify=False)

    @property
    def on_open_change(self) -> Optional[Callable[[bool], None]]:
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value: Optional[Callable[[bool], None]]):
        self._on_open_change = value

    @property
    def on_confirm(self):
        return self._on_confirm

    @on_confirm.setter
    def on_confirm(self, value):
        self._on_confirm = value

    @property
    def on_cancel(self):
        return self._on_cancel

    @on_cancel.setter
    def on_cancel(self, value):
        self._on_cancel = value

    @property
    def confirm_loading(self) -> bool:
        if self._confirm_loading_setting is not None:
            return self._confirm_loading_setting
        return self._loading_internal

    @confirm_loading.setter
    def confirm_loading(self, value: Optional[bool]):
        self._confirm_loading_setting = None if value is None else bool(value)
        if self._bubble is not None:
            self._bubble._sync_loading()

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        if value and self._is_open:
            self._request_open(False)
        self.request_repaint()

    # ==================== 放置 ====================

    def _make_placement(self) -> OverlayPlacement:
        return OverlayPlacement(
            anchor=self,
            preferred_side=self._placement,
            offset=outward_offset(self._placement, self.BUBBLE_GAP),
            margin=float(self.VIEWPORT_MARGIN),
            cross_axis_align="center",
        )

    def _adopt_bubble(self):
        root = self.get_root_window()
        if root is None or self._bubble is None:
            return
        bubble = self._bubble
        bubble.overlay_placement = self._make_placement()
        root.overlay_host.adopt(
            bubble,
            layer="popover",
            owner=self,
            placement=bubble.overlay_placement,
            dismiss_on_outside_click=True,
            consume_outside_press=False,
        )
        bubble.request_layout()

    def _request_bubble_update(self, layout: bool = False):
        if layout:
            self._bubble_dirty = True
        bubble = self._bubble
        if bubble is not None and getattr(bubble, "_is_mounted", False):
            if layout:
                bubble.request_layout()
            else:
                bubble.request_repaint()
        else:
            self.request_repaint()

    # ==================== 开合 ====================

    def _set_open(self, value: bool, notify: bool = True):
        if self._is_open == value:
            return
        self._is_open = value
        if value:
            self._cancel_hover_close()
            if self._bubble is None:
                self._bubble = _PopconfirmBubble(self)
            self._bubble_dirty = True
            self._adopt_bubble()
            self._register_escape()
            if notify and self._on_open_change is not None:
                self._on_open_change(True)
        else:
            self._animate_bubble_close(notify)

    def _animate_bubble_close(self, notify: bool):
        """退场：先播 zoom-big-fast，收尾后再 release 并通知关闭回调。"""
        self._pending_generation += 1
        self._loading_internal = False
        self._unregister_escape()
        self._cancel_hover_close()
        bubble = self._bubble
        if bubble is not None:
            bubble._sync_loading()
        root = self.get_root_window()
        if bubble is not None and root is not None:
            def _release() -> None:
                root.overlay_host.release(bubble)
                if notify and self._on_open_change is not None:
                    self._on_open_change(False)

            bubble.animate_close(_release)
        elif notify and self._on_open_change is not None:
            # 无窗口 / 气泡从未创建：无动画环境，直接落关闭回调
            self._on_open_change(False)

    def _request_open(self, value: bool):
        if self._disabled and value:
            return
        if self._open_setting is not None:
            # 受控：只通知，不自改
            if value != self._is_open and self._on_open_change is not None:
                self._on_open_change(value)
            return
        self._set_open(value, notify=True)

    def _handle_mouse_enter(self, event):
        if TriggerMode.HOVER in self._triggers:
            self._cancel_hover_close()
            self._request_open(True)

    def _handle_mouse_leave(self, event):
        if TriggerMode.HOVER in self._triggers and self._is_open:
            self._schedule_hover_close()

    def _handle_focus_in(self, event):
        if TriggerMode.FOCUS in self._triggers:
            self._request_open(True)

    def _handle_focus_out(self, event):
        if TriggerMode.FOCUS in self._triggers and self._is_open:
            self._request_open(False)

    def _handle_trigger_click(self, event):
        if TriggerMode.CLICK not in self._triggers or self._disabled:
            return
        if self._is_from_bubble(event):
            return
        self._request_open(not self._is_open)

    def _is_from_bubble(self, event) -> bool:
        node = getattr(event, "target", None)
        bubble = self._bubble
        while node is not None:
            if node is bubble:
                return True
            node = getattr(node, "parent", None) or getattr(node, "_logical_parent", None)
        return False

    # ==================== 悬浮延迟关闭 ====================

    def _schedule_hover_close(self):
        self._cancel_hover_close()
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None) if window else None
        if timer_manager is None:
            self._request_open(False)
            return
        self._hover_timer_id = timer_manager.set_timer(self._hover_close_elapsed, _HOVER_CLOSE_MS)

    def _cancel_hover_close(self):
        if self._hover_timer_id is None:
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None) if window else None
        if timer_manager is not None:
            timer_manager.kill_timer(self._hover_timer_id)
        self._hover_timer_id = None

    def _hover_close_elapsed(self):
        self._hover_timer_id = None
        if not self._is_open:
            return
        if TriggerMode.HOVER in self._triggers:
            self._request_open(False)

    # ==================== ESC ====================

    def _register_escape(self):
        if self._escape_registered:
            return
        window = self.get_root_window()
        if window is None:
            return
        # 有焦点：Window 捕获阶段；无焦点：树遍历只调用常规监听（浮层宿主为窗口首个子组件）
        window.on(EventType.KEY_DOWN, self._handle_window_key, capture=True)
        host = getattr(window, "overlay_host", None)
        if host is not None:
            host.on(EventType.KEY_DOWN, self._handle_window_key)
        self._escape_registered = True

    def _unregister_escape(self):
        if not self._escape_registered:
            return
        window = self.get_root_window()
        if window is not None:
            window.off(EventType.KEY_DOWN, self._handle_window_key, capture=True)
            host = getattr(window, "overlay_host", None)
            if host is not None:
                host.off(EventType.KEY_DOWN, self._handle_window_key)
        self._escape_registered = False

    def _handle_window_key(self, event):
        key = getattr(event, "key", None)
        if key is not None and key.key_name == "Escape" and self._is_open:
            self._request_open(False)
            event.stop_propagation()

    # ==================== 确认 / 取消 ====================

    def _handle_confirm(self, event=None):
        if self.confirm_loading:
            return
        callback = self._on_confirm
        result = callback(event) if callback is not None else None
        if inspect.isawaitable(result):
            self._start_async_confirm(result)
            return
        self._request_open(False)

    def _start_async_confirm(self, awaitable: Any) -> None:
        self._pending_generation += 1
        generation = self._pending_generation
        self._set_loading_internal(True)

        def done(_result: Any) -> None:
            self._finish_async_confirm(generation, success=True)

        def failed(exc: BaseException) -> None:
            logger.error("[Popconfirm] on_confirm 异步确认失败: %s", exc)
            self._finish_async_confirm(generation, success=False)

        window = self.get_root_window()
        loop = getattr(window, "event_loop", None) if window is not None else None

        def worker() -> Any:
            return asyncio.run(awaitable)

        if loop is None:
            try:
                done(asyncio.run(awaitable))
            except Exception as exc:  # noqa: BLE001 - 异步确认失败保持打开
                failed(exc)
            return
        run_in_background(worker, on_complete=done, on_error=failed, event_loop=loop)

    def _finish_async_confirm(self, generation: int, success: bool) -> None:
        if generation != self._pending_generation:
            return
        self._set_loading_internal(False)
        if success and self._is_open:
            self._request_open(False)

    def _set_loading_internal(self, value: bool) -> None:
        self._loading_internal = bool(value)
        if self._bubble is not None:
            self._bubble._sync_loading()

    def _handle_cancel_click(self, event=None):
        callback = self._on_cancel
        if callback is not None:
            callback(event)
        if event is not None and getattr(event, "is_handled", False):
            return
        self._pending_generation += 1
        self._loading_internal = False
        self._request_open(False)

    def _icon_color(self):
        return _semantic_icon_color(theme_manager.current_theme, self._ok_type)

    # ==================== 生命周期 / 布局 / 渲染 ====================

    def on_mount(self):
        super().on_mount()
        if self._is_open:
            self._adopt_bubble()
            self._register_escape()

    def on_unmount(self):
        self._unregister_escape()
        self._cancel_hover_close()
        root = self.get_root_window()
        if root is not None and self._bubble is not None:
            root.overlay_host.dispose(self._bubble)
        self._bubble = None
        super().on_unmount()

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._child is not None:
            return self._child.get_preferred_size()
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._child is not None:
            child_w, child_h = self._child.layout(constraints)
            self._child.set_bounds_internal(0, 0, child_w, child_h)
            self.width, self.height = child_w, child_h
        else:
            self.width, self.height = constraints.constrain(0, 0)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self._child is not None:
            self._child.paint(context)


__all__ = ["Popconfirm"]
