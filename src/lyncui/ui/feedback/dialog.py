"""
Modal 模态框组件（单组件模型，O4.1）

遮罩由 Modal 自身绘制，面板是它的子组件；浮层模式下 Modal 本身就是
``"modal"`` 命名层里的条目（``layer=None`` 时内联渲染，无遮罩）。
"""

import asyncio
import inspect
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from ...core import Rect
from ...core.background import run_in_background
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import modal_metrics, resolve_component_tokens
from .._semantic_colors import resolve_type_color
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..display.close_button import CloseButton
from ..enums import ButtonColor, MainAxisAlignment, MainAxisSize, ModalType
from ..motion import motion_duration
from ..overlay.component import _AnimatedOverlayBase
from ._modal_surface import layout_centered_panel, point_in_panel, render_mask
from ._shadow import paint_shadow_group, shadow_group_bounds
from ._type_style import icon_for_type

#: footer 未显式传入（使用默认按钮组）
_DEFAULT_FOOTER: Any = object()

#: 焦点归还目标哨兵：尚未记录打开前焦点 / 已归还
_FOCUS_RETURN_UNSET: Any = object()


class Modal(_AnimatedOverlayBase):
    """
    对话框组件（单组件模型）

    浮层模式（默认 ``layer="modal"``）：Modal 自身是 modal 层条目，绘制全窗
    遮罩并把面板居中；点击遮罩 / ESC / 关闭按钮走组件内部处理。
    内联模式（显式 ``layer=None``）：只渲染面板，无遮罩、不进浮层栈。

    特性：
    - 基于全窗遮罩，阻止底层交互（barrier 由宿主层统一拦截）
    - 支持多种类型（info/success/warning/error/confirm）
    - 支持自定义标题、内容、底部按钮、child 子树
    - 点击遮罩（可配置）与 ESC 关闭
    - 打开时焦点进入对话框（首个可聚焦子组件；无则对话框自身）、关闭动画
      收尾后归还打开前焦点（F-FB-07 / F-INFRA-03）
    - 关闭件（closable）：通用 CloseButton（命中 ≥24×24、可聚焦 + 统一焦点环、
      Enter / Space 等价点击关闭件，F-FB-05）
    - 声明式开关 ``open=``（Signal getter 自动订阅）
    """

    # 单组件模型（O4.1）：Modal 自身以默认层 "modal" 采用；
    # 显式 ``layer=None`` 时内联渲染（O2.1）
    default_layer = "modal"

    # 入场缩放：antd Modal zoom（scale 0.2→1）+ 遮罩 fade，曲线由基类 antd 曲线提供
    _anim_zoom_from = 0.2

    # ── 声明式属性（reactive_attr）──
    close_on_esc = reactive_attr(default=True, invalidates=None)

    # type/title/content/closable/panel_width/ok_text/cancel_text 保留手写 property：
    # setter 触发 _build_dialog_content() 子组件重建；
    # visible/mask_closable/keyboard 为代理 / 多字段联动

    #: 面板容器 / 面板内容（单组件模型：均为 Modal 的子组件）
    _modal_container: Optional[Component]
    _modal_body: Optional[Component]
    #: 承载 antd contentPadding（竖直 / 水平两档）的内边距容器
    _modal_body_frame: Optional[Component]

    def __init__(
        self,
        title: str = "",
        content: str = "",
        child: Optional[Component] = None,
        type: Union[ModalType, str] = ModalType.INFO,
        mask_closable: bool = False,
        keyboard: bool = True,
        closable: bool = True,
        panel_width: Optional[int] = None,
        on_ok: Optional[Callable] = None,
        on_cancel: Optional[Callable] = None,
        after_open_change: Optional[Callable[[bool], None]] = None,
        ok_text: str = "确定",
        cancel_text: str = "取消",
        ok_type: Union[ButtonColor, str] = ButtonColor.PRIMARY,
        open: bool = False,
        footer: Any = _DEFAULT_FOOTER,
        ok_button_props: Optional[Dict[str, Any]] = None,
        cancel_button_props: Optional[Dict[str, Any]] = None,
        confirm_loading: bool = False,
        **kwargs,
    ):
        """
        Args:
            title: 标题文字
            content: 内容文字
            child: 自定义内容组件，优先级高于 content
            type: 模态框语义（info/success/warning/error/confirm，对齐 antd Modal.method）
            mask_closable: 点击遮罩是否关闭
            keyboard: 是否支持 ESC 键关闭
            closable: 是否显示关闭按钮
            panel_width: 面板宽度，None 时使用 metrics 默认值
            on_ok: 确认按钮回调（接收 Event）
            on_cancel: 取消/关闭/X/Esc/遮罩关闭请求回调（接收 Event；prevent_default 可阻止关闭）
            after_open_change: 开合动画完成回调，接收 open 布尔值
            ok_text: 确认按钮文字
            cancel_text: 取消按钮文字
            ok_type: 确认按钮语义色（默认 primary；支持 danger 等 ButtonColor）
            open: 初始是否显示
            footer: 自定义底部内容。缺省使用默认按钮组；``footer=None`` 隐藏底部；
                传入 Component 则替换整个按钮组
            ok_button_props: 确认按钮额外参数（如 disabled / loading / color）
            cancel_button_props: 取消按钮额外参数
            confirm_loading: 确认中 loading（确认按钮显示加载态，取消仍可用）
        """
        if "width" in kwargs:
            raise TypeError("Modal(width=...) 已移除，请改用 panel_width=...")
        # 例外（§11）：Component.__init__ 的 kwargs 循环会在 super() 期间触发
        # open setter（响应式绑定立即执行一次）；此时 _anim_ctrl/_on_close 尚未就绪，
        # 用就绪标记把初始赋值降级为「只记可见性」，挂载后再走 show/hide 语义。
        self._dialog_ready = False

        super().__init__(**kwargs)

        # 例外：type/title/content/show_close_button/dialog_width/confirm_text/cancel_text 的 setter
        # 均触发 _build_dialog_content()（依赖 _type/_title/_show_close_button 等字段已初始化），
        # init 阶段直接赋私有字段，末尾统一调用一次 _build_dialog_content()。
        self._type = self.convert_enum(type, ModalType)
        self._title = title
        self._content = content
        self._closable = closable
        self._mask_closable = mask_closable
        self._panel_width = panel_width
        self._ok_text = ok_text
        self._cancel_text = cancel_text
        self._ok_type = self.convert_enum(ok_type, ButtonColor)
        self._custom_child = child
        self._on_ok = on_ok
        self._on_cancel = on_cancel
        self._after_open_change = after_open_change
        self._footer = footer
        self._ok_button_props: Dict[str, Any] = dict(ok_button_props or {})
        self._cancel_button_props: Dict[str, Any] = dict(cancel_button_props or {})
        self._confirm_loading = bool(confirm_loading)
        self._ok_pending = False
        self._ok_generation = 0
        self._ok_button = None
        self._cancel_button = None

        self._modal_container = None
        self._modal_body = None
        self._modal_body_frame = None
        # 内联模式（layer=None）焦点归还目标：打开前焦点组件（哨兵 = 未记录/已归还）
        self._focus_return_target: Any = _FOCUS_RETURN_UNSET
        # 无焦点子组件时是否已把焦点落到对话框自身（避免反复抢回用户清空的焦点）
        self._focus_self_taken = False
        # 关闭件（CloseButton；closable=False 时为 None）
        self._close_button: Optional[CloseButton] = None

        # property 参数走 setter（visible 由 _AnimatedOverlayBase 提供）
        self._visible = False
        self.keyboard = keyboard

        self._build_modal_content()
        # ESC 与遮罩点击（单组件模型：Modal 自身即 modal 层条目）；
        # 关闭件的焦点 / 命中 / Enter-Space / hover / 按下由 CloseButton 承担（F-FB-05）
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self._dialog_ready = True
        self.open = open

    @property
    def type(self) -> ModalType:
        return self._type

    @type.setter
    def type(self, value: ModalType):
        self._type = self.convert_enum(value, ModalType)
        self._rebuild_modal()

    @property
    def open(self) -> bool:
        """声明式开关（``open=signal``）：True 显示、False 隐藏（带进场/退场动画）。"""
        return self._visible

    @open.setter
    def open(self, value: bool):
        if not self._dialog_ready:
            # init 期（kwargs 绑定首次求值）：只记录目标可见性
            self._visible = bool(value)
            return
        if bool(value):
            self.show()
        else:
            self.hide()

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str):
        self._title = value
        self._rebuild_modal()

    @property
    def content(self) -> str:
        return self._content

    @content.setter
    def content(self, value: str):
        self._content = value
        self._rebuild_modal()

    @property
    def mask_closable(self) -> bool:
        return self._mask_closable

    @mask_closable.setter
    def mask_closable(self, value: bool):
        self._mask_closable = value
        self.request_layout()

    @property
    def closable(self) -> bool:
        return self._closable

    @closable.setter
    def closable(self, value: bool):
        self._closable = value
        self._rebuild_modal()

    @property
    def panel_width(self) -> Optional[int]:
        return self._panel_width

    @panel_width.setter
    def panel_width(self, value: Optional[int]):
        self._panel_width = value
        self._rebuild_modal()

    @property
    def effective_panel_width(self) -> int:
        """最终生效的面板宽度（用户值优先于 metrics 默认值）。"""
        if self._panel_width is not None:
            return self._panel_width
        return int(resolve_component_tokens("Modal")["width"])

    @property
    def ok_text(self) -> str:
        return self._ok_text

    @ok_text.setter
    def ok_text(self, value: str):
        self._ok_text = value
        self._rebuild_modal()

    @property
    def ok_type(self) -> ButtonColor:
        """确认按钮语义色（默认 primary，支持 danger）。"""
        return self._ok_type

    @ok_type.setter
    def ok_type(self, value: Union[ButtonColor, str]):
        converted = self.convert_enum(value, ButtonColor)
        if self._ok_type == converted:
            return
        self._ok_type = converted
        self._rebuild_modal()

    @property
    def cancel_text(self) -> str:
        return self._cancel_text

    @cancel_text.setter
    def cancel_text(self, value: str):
        self._cancel_text = value
        self._rebuild_modal()

    @property
    def on_ok(self) -> Optional[Callable]:
        """确认按钮回调（接收 Event；可运行时替换/置 None）。"""
        return self._on_ok

    @on_ok.setter
    def on_ok(self, value: Optional[Callable]):
        self._on_ok = value

    @property
    def on_cancel(self) -> Optional[Callable]:
        """取消请求回调（接收 Event；可运行时替换/置 None）。"""
        return self._on_cancel

    @on_cancel.setter
    def on_cancel(self, value: Optional[Callable]):
        # 取消回调是否为空决定 footer 是否出现取消按钮
        self._on_cancel = value
        self._rebuild_modal()

    @property
    def after_open_change(self) -> Optional[Callable[[bool], None]]:
        """开合动画完成回调（接收 open 布尔值；可运行时替换/置 None）。"""
        return self._after_open_change

    @after_open_change.setter
    def after_open_change(self, value: Optional[Callable[[bool], None]]):
        self._after_open_change = value

    @property
    def footer(self) -> Optional[Component]:
        """自定义 footer 组件（None = 隐藏底部 / 默认按钮组由构造缺省决定）。"""
        return self._footer if isinstance(self._footer, Component) else None

    @footer.setter
    def footer(self, value: Optional[Component]):
        if value is not None and not isinstance(value, Component):
            raise TypeError(f"footer 必须是 Component 或 None，收到 {type(value).__name__}")
        self._footer = value
        self._rebuild_modal()

    @property
    def ok_button_props(self) -> Dict[str, Any]:
        return dict(self._ok_button_props)

    @ok_button_props.setter
    def ok_button_props(self, value: Optional[Dict[str, Any]]):
        props = dict(value or {})
        if "on_click" in props:
            raise ValueError("ok_button_props 不支持 on_click（确认语义由 Modal 管理）")
        self._ok_button_props = props
        self._rebuild_modal()

    @property
    def cancel_button_props(self) -> Dict[str, Any]:
        return dict(self._cancel_button_props)

    @cancel_button_props.setter
    def cancel_button_props(self, value: Optional[Dict[str, Any]]):
        props = dict(value or {})
        if "on_click" in props:
            raise ValueError("cancel_button_props 不支持 on_click（取消语义由 Modal 管理）")
        self._cancel_button_props = props
        self._rebuild_modal()

    @property
    def confirm_loading(self) -> bool:
        """确认中 loading（确认按钮显示加载态；取消仍可用）。"""
        return self._confirm_loading

    @confirm_loading.setter
    def confirm_loading(self, value: bool):
        self._set_confirm_loading(bool(value))

    def _set_confirm_loading(self, value: bool) -> None:
        self._confirm_loading = value
        button = self._ok_button
        if button is not None:
            button.loading = value

    def _build_modal_content(self):
        from ..display import Text
        from ..display.button import Button
        from ..layouts import Column, Row, SizedBox
        from ..layouts.container import Container

        # 内容会在属性 / 主题变化时重建（``_rebuild_modal``），此处读取 metrics
        # 即可让 ``SeedTokens(components={"Modal": {...}})`` 覆盖生效（§6）。
        metrics = modal_metrics()
        tokens = resolve_component_tokens("Modal")
        children: List[Component] = []

        header_children: List[Component] = []
        icon_fn = icon_for_type(self._type, default=None)
        if icon_fn is not None:
            icon_color = resolve_type_color(self._type, default_token="info")
            header_children.append(icon_fn(size=float(tokens["icon_size"]), color=icon_color))
            header_children.append(SizedBox(width=metrics["title_icon_gap"]))

        header_children.append(
            Text(
                text=self._title or "提示",
                font_size=int(tokens["title_font_size"]),
                line_height=float(tokens["title_line_height"]),
                color=tokens["title"],
                strong=True,
            )
        )

        header: Component = Row(children=header_children, spacing=0)
        header = Container(child=header, color=tokens["header_bg"])

        self._close_button = None
        if self._closable:
            # antd modalCloseBtnSize = controlHeight(32) 盒，glyph 16；hover 圆底 radius 4
            close_btn = CloseButton(
                size=float(metrics["close_size"]),
                box_size=float(metrics["close_box_size"]),
                color=tokens["close"],
                hover_color=tokens["close_hover"],
                active_color=tokens["close_pressed"],
                hover_background=tokens["close_bg"],
                active_background=tokens["close_bg_active"],
                radius=float(theme_manager.current_theme.border_radius_sm),
                owner=self,
                on_click=self._handle_close,
            )
            self._close_button = close_btn
            header = Row(
                children=[header, close_btn],
                main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
                spacing=0,
            )

        children.append(header)

        children.append(SizedBox(height=metrics["header_gap"]))

        if self._custom_child:
            children.append(self._custom_child)
        elif self._content:
            content_text = Text(
                text=self._content,
                font_size=int(tokens["content_font_size"]),
                color=tokens["content"],
                wrap=True,
            )
            children.append(content_text)

        if self._footer is not None:
            # antd：contentGap 只在有 footer 时承担正文与底部间距
            children.append(SizedBox(height=metrics["content_gap"]))

        self._ok_button = None
        self._cancel_button = None
        if self._footer is None:
            pass  # footer=None：隐藏底部
        elif isinstance(self._footer, Component):
            custom_footer = self._footer
            if custom_footer.parent is not None:
                custom_footer.parent.detach_child(custom_footer)
            children.append(custom_footer)
        else:
            footer_children: List[Component] = []

            if self._type == ModalType.CONFIRM or self._on_cancel:
                cancel_kwargs: Dict[str, Any] = {
                    "text": self._cancel_text,
                    "on_click": self._handle_cancel,
                }
                cancel_kwargs.update(self._cancel_button_props)
                self._cancel_button = Button(**cancel_kwargs)
                footer_children.append(self._cancel_button)
                footer_children.append(SizedBox(width=metrics["footer_gap"]))

            ok_kwargs: Dict[str, Any] = {
                "text": self._ok_text,
                "color": self._ok_type,
                "variant": "solid",
                "on_click": self._handle_ok,
            }
            ok_kwargs.update(self._ok_button_props)
            self._ok_button = Button(**ok_kwargs)
            footer_children.append(self._ok_button)

            footer: Component = Row(
                children=footer_children,
                spacing=0,
                main_axis_align=MainAxisAlignment.END,
            )
            children.append(Container(child=footer, color=tokens["footer_bg"]))

        if self._ok_button is not None and self._confirm_loading:
            self._ok_button.loading = True

        old_container = self._modal_container
        self._modal_body = Column(
            children=children,
            spacing=0,
            padding=0,
            main_axis_size=MainAxisSize.MIN,
        )
        # antd contentPadding 竖直 / 水平不同档（20 / 24）；Column 只支持均等 padding，
        # 因此内外边距交给外层 Container 的 insets。
        self._modal_body_frame = Container(
            child=self._modal_body,
            padding=(
                metrics["padding_h"],
                metrics["padding_v"],
                metrics["padding_h"],
                metrics["padding_v"],
            ),
        )

        container = Container(
            child=self._modal_body_frame,
            width=self.effective_panel_width,
            color=tokens["bg"],
            border_radius=int(tokens["border_radius"]),
        )
        self._modal_container = container
        # 单组件模型（O4.1）：面板是 Modal 的子组件，遮罩由 Modal 自身绘制
        if old_container is not None and old_container is not container and old_container.parent is self:
            self.remove_child(old_container)
        if container.parent is not self:
            self.add_child(container)

    # ==================== 放置 / 重建 ====================

    def _is_inline(self) -> bool:
        """显式 ``layer=None``：内联渲染（无遮罩、无浮层栈）。"""
        return self.effective_layer is None

    def _on_layer_changed(self):
        super()._on_layer_changed()

    def _rebuild_modal(self):
        """重建对话框内容（属性/主题变化，方法名沿用）：保留显示状态。"""
        was_visible = self.visible
        self._build_modal_content()
        if was_visible and not self.visible:
            self.show()
        if getattr(self, "_is_mounted", False):
            self.request_layout()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        # 销毁前校正焦点陷阱：直接 dispose 打开中的 Modal（宿主条目）时归还焦点；
        # 内联模式随组件卸载由 FocusManager 自动清空，不在此接管焦点。
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            host.sync_focus_trap()
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        self._rebuild_modal()

    def _on_show(self):
        super()._on_show()
        # 打开即把焦点移入对话框（F-FB-07 / F-INFRA-03）
        self._sync_overlay_focus_trap()
        self._focus_self_when_no_target()

    def _on_animation_settled(self, is_open: bool):
        if not is_open:
            self._focus_self_taken = False
            # 关闭动画收尾后归还焦点（对齐 antd Modal afterClose；此时退出动画
            # 期间的 barrier 已解除，原焦点组件重新可聚焦）
            self._sync_overlay_focus_trap()
        if self._after_open_change is not None:
            self._after_open_change(is_open)

    # ==================== 焦点协议（F-FB-07 / F-INFRA-03） ====================

    def _overlay_host(self):
        """最近的浮层宿主（沿宿主父链；内联模式下返回根宿主，仅用于判定归属）。"""
        from ..overlay.host import OverlayHost

        node = getattr(self, "parent", None)
        while node is not None:
            if isinstance(node, OverlayHost):
                return node
            node = getattr(node, "parent", None)
        return None

    def _focus_manager(self):
        window = self.get_root_window()
        return getattr(window, "focus_manager", None) if window is not None else None

    def _sync_overlay_focus_trap(self) -> None:
        """打开/关闭时同步焦点协议。

        - 作为宿主浮层条目（默认 ``layer="modal"``，含服务 modal）：焦点进入与
          归还由 :meth:`OverlayHost.sync_focus_trap` 统一管理（barrier +
          focus_trap 语义、嵌套 modal 逐层归还）；
        - 内联模式（显式 ``layer=None``）：没有宿主 barrier/焦点陷阱，对话框
          自行记录打开前焦点并接管/归还。
        """
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            host.sync_focus_trap()
            return
        self._sync_inline_focus()

    def _sync_inline_focus(self) -> None:
        """内联模式焦点接管 / 归还（对话框自身即焦点目标，ESC 由它处理）。"""
        manager = self._focus_manager()
        if manager is None:
            return
        if self.visible:
            if self._focus_return_target is _FOCUS_RETURN_UNSET:
                self._focus_return_target = manager.get_focused()
            manager.request_focus(self)
            return
        if self._focus_return_target is _FOCUS_RETURN_UNSET:
            return
        target = self._focus_return_target
        self._focus_return_target = _FOCUS_RETURN_UNSET
        if target is not None and getattr(target, "_is_mounted", False):
            manager.request_focus(target)
            if manager.get_focused() is target:
                return
        # 打开前无焦点 / 原组件已卸载：关闭后清空焦点
        manager.request_focus(None)

    def _sync_mount_focus(self) -> None:
        """内联模式下构造期 ``open=True``：首次布局（子组件已挂载）补齐焦点进入。"""
        if not self.visible or self._focus_return_target is not _FOCUS_RETURN_UNSET:
            return
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            return
        self._sync_inline_focus()

    def _focus_self_when_no_target(self) -> None:
        """对话框内无可聚焦子组件时，焦点落在对话框自身（ESC / 键盘仍可用）。

        仅在**打开状态**下、当前无焦点且尚未接管过时生效：避免用户主动清空焦点
        后被反复抢回；关闭动画期间 ``_visible`` 已为 False，不会误聚焦退场中的
        对话框。
        """
        if not getattr(self, "_visible", False) or self._focus_self_taken:
            return
        manager = self._focus_manager()
        if manager is None or manager.get_focused() is not None:
            return
        self._focus_self_taken = True
        manager.request_focus(self)

    def _handle_ok(self, event=None):
        """确认：同步回调后立即关闭；返回 awaitable 时挂起关闭并显示 confirmLoading。

        异步期间重复点击被去重；失败（异常）时保持打开并复位 loading。
        """
        if self._ok_pending or self._confirm_loading:
            return
        if self._on_ok is None:
            self.hide()
            return
        result = self._on_ok(event)
        if inspect.isawaitable(result):
            self._start_async_ok(result)
            return
        self.hide()

    def _start_async_ok(self, awaitable: Any) -> None:
        self._ok_pending = True
        self._set_confirm_loading(True)
        generation = self._ok_generation

        def done(_result: Any) -> None:
            self._finish_async_ok(generation, success=True)

        def failed(exc: BaseException) -> None:
            logger.error("[Modal] on_ok 异步确认失败: %s", exc)
            self._finish_async_ok(generation, success=False)

        window = self.get_root_window()
        loop = getattr(window, "event_loop", None) if window is not None else None

        def worker() -> Any:
            return asyncio.run(awaitable)

        if loop is None:
            try:
                done(asyncio.run(awaitable))
            except Exception as exc:  # noqa: BLE001 - 异步校验/确认失败统一保持打开
                failed(exc)
            return
        run_in_background(worker, on_complete=done, on_error=failed, event_loop=loop)

    def _finish_async_ok(self, generation: int, success: bool) -> None:
        if generation != self._ok_generation:
            return  # 已取消 / 已重新打开：忽略过期完成
        self._ok_pending = False
        self._set_confirm_loading(False)
        if success and self._visible:
            self.hide()

    def _handle_cancel(self, event=None):
        if self._on_cancel:
            self._on_cancel(event)
        if event is not None and event.is_handled:
            return
        # 取消始终可用：使挂起中的异步确认失效
        self._ok_generation += 1
        self._ok_pending = False
        self._set_confirm_loading(False)
        if self._visible:
            self.hide()

    def _handle_close(self, event=None):
        if self.disabled:
            return
        self._handle_cancel(event)

    def _handle_mask_click(self, event=None):
        self._handle_cancel(event)

    # ==================== 关闭件（命中几何；交互状态由 CloseButton 自管） ====================

    def _close_button_rect_local(self) -> Optional[Tuple[float, float, float, float]]:
        """关闭件视觉矩形：Modal 布局坐标系 ``(x, y, w, h)``（不含外扩）。

        关闭件是面板子树的叶子（Container → Column → Row → CloseButton），沿 ``parent``
        累加 offset 得到布局坐标；入场 zoom 变换下与子组件绘制同源（AGENTS §18）。
        """
        button = self._close_button
        if button is None or not button.visible or button.width <= 0 or button.height <= 0:
            return None
        x, y = 0.0, 0.0
        node: Optional[Component] = button
        while node is not None and node is not self:
            x += node.offset_x
            y += node.offset_y
            node = node.parent
        if node is not self:
            return None
        return (x, y, float(button.width), float(button.height))

    def _close_button_hit_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """关闭件命中矩形（面板容器局部坐标）：视觉矩形外扩到 ≥24×24。"""
        container = self._modal_container
        rect = self._close_button_rect_local()
        if container is None or rect is None:
            return None
        x, y, width, height = rect
        return expand_hit_rect(x - container.offset_x, y - container.offset_y, width, height)

    def _handle_mouse_down(self, event):
        """遮罩点击：面板内不消费（事件沿逻辑树冒泡）；遮罩消费并按配置关闭。"""
        if self._is_inline() or not hasattr(event, "mouse") or not event.mouse:
            return
        container = self._modal_container
        if container is None:
            return
        if point_in_panel(container, event.local_x, event.local_y):
            return
        if self._mask_closable:
            self._handle_mask_click(event)
        event.stop_propagation()

    def _handle_key_down(self, event):
        # 隐藏后仍持有焦点的 Modal 不得吞掉 ESC 并误调 on_cancel（P1）
        if not self.visible:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        if self.keyboard and key.key_name == "Escape":
            self._handle_cancel(event)
            event.stop_propagation()

    # ==================== 布局 / 绘制 / 命中 ====================

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        container = self._modal_container
        if container is None or not self.visible:
            self.width = 0
            self.height = 0
            return (0.0, 0.0)
        self.width, self.height = layout_centered_panel(
            container, constraints, inline=self._is_inline()
        )
        if self._is_inline():
            self._sync_mount_focus()
        self._focus_self_when_no_target()
        return (self.width, self.height)

    def _mask_progress(self) -> float:
        """遮罩淡入进度（antd 遮罩 = `motionDurationMid`(0.2s) + linear）。

        antd 里遮罩与面板是**两条独立时间线**（遮罩 fade 0.2s / 面板 zoom 0.3s）。
        本仓用单一 controller 驱动整窗失效，因此按两条时长的比值把面板进度换算成
        遮罩进度：遮罩在面板走到 2/3 时即完成，与 antd 的观感一致，且不新增帧循环。
        """
        panel = float(self._anim_tween.value)
        if not self._anim_ctrl.is_animation_active():
            return max(0.0, min(1.0, panel))
        mask_duration = max(1e-6, motion_duration("base"))
        panel_duration = max(1e-6, motion_duration("slow"))
        return max(0.0, min(1.0, panel * panel_duration / mask_duration))

    def render(self, context: IGraphicsContext):
        if not self.visible:
            return
        progress = self._anim_tween.value
        if progress <= 0:
            return
        inline = self._is_inline()
        tokens = resolve_component_tokens("Modal")
        zoom = 1.0 if inline else self._anim_scale
        if not inline:
            # antd Modal 是**两条时间线**：遮罩 `initFadeMotion` = motionDurationMid(0.2s) +
            # **linear**（es/style/motion/fade.js），面板 zoom 用 motionDurationSlow(0.3s) +
            # easeOutCirc / easeInOutCirc。早期两者共用面板曲线，遮罩比 antd 慢 0.1s 且非线性。
            render_mask(
                context,
                self.width,
                self.height,
                tokens["mask"],
                self._mask_progress(),
            )
            if progress < 1.0:
                context.set_opacity(progress)
            # 面板入场缩放（antd Modal zoom：scale 0.2→1，原点 = 面板中心）
            if zoom < 1.0 and self._modal_container is not None:
                cx, cy = self._panel_center()
                context.save()
                context.translate(cx, cy)
                context.scale(zoom, zoom)
                context.translate(-cx, -cy)
        # 面板阴影先于面板绘制（同处入场 zoom / fade 变换内，随面板一起缩放淡入）；
        # 表面语言 = 次级阴影 + bg_elevated + 表面圆角，不再依赖描边表达层级。
        container = self._modal_container
        if container is not None and container.width > 0 and container.height > 0:
            paint_shadow_group(
                context,
                Rect(container.offset_x, container.offset_y, container.width, container.height),
                float(tokens["border_radius"]),
            )
        for child in self._children:
            if child.visible:
                child.paint(context)
        if not inline and zoom < 1.0 and self._modal_container is not None:
            context.restore()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：包含面板阴影溢出布局矩形的部分（AGENTS §18）。"""
        left, top, right, bottom = 0.0, 0.0, self.width, self.height
        container = self._modal_container
        if container is not None:
            sx, sy, sw, sh = shadow_group_bounds(container.width, container.height)
            left = min(left, container.offset_x + sx)
            top = min(top, container.offset_y + sy)
            right = max(right, container.offset_x + sx + sw)
            bottom = max(bottom, container.offset_y + sy + sh)
        return (left, top, right - left, bottom - top)

    def _panel_center(self) -> Tuple[float, float]:
        """面板中心（Modal 局部坐标；入场缩放原点）。"""
        container = self._modal_container
        if container is None:
            return (self.width / 2.0, self.height / 2.0)
        return (
            container.offset_x + container.width / 2.0,
            container.offset_y + container.height / 2.0,
        )

    def find_component_at(self, x: float, y: float):
        container = self._modal_container
        if not self.visible or container is None:
            return None
        # 入场缩放期间把命中点逆变换回布局坐标（视觉与命中同源，AGENTS §18）
        zoom = 1.0 if self._is_inline() else self._anim_scale
        if zoom < 1.0 and zoom > 0.0:
            cx, cy = self._panel_center()
            x = cx + (x - cx) / zoom
            y = cy + (y - cy) / zoom
        local_x = x - container.offset_x
        local_y = y - container.offset_y
        if not self._is_inline() and not point_in_panel(container, x, y):
            # 遮罩命中：返回 Modal 自身，让遮罩点击/外点关闭由本组件处理
            return self
        # 关闭件命中区外扩到 ≥24×24（视觉 / 布局不变，AGENTS §18）；
        # 与可点击 Icon 的统一外扩命中共存（先到者解析到同一关闭件目标）
        close_hit = self._close_button_hit_rect()
        if close_hit is not None and not self.disabled and contains_hit(close_hit, local_x, local_y):
            return self._close_button
        return container.find_component_at(local_x, local_y)

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        return False
