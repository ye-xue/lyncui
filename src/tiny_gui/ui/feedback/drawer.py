"""
Drawer 抽屉面板组件
从屏幕边缘滑出的面板
"""

import math
from typing import Any, Callable, Optional, Tuple, Union

from ...core import Curves, Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, paint_focus_ring
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import drawer_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import DrawerPlacement
from ..overlay.component import _AnimatedOverlayBase
from ._shadow import paint_shadow_group, shadow_group_bounds

#: 焦点归还目标哨兵：尚未记录打开前焦点 / 已归还
_FOCUS_RETURN_UNSET: Any = object()

#: 面板入场淡入起始不透明度（antd `es/drawer/style/motion.js` `getFadeStyle(0.7, …)`）
_PANEL_FADE_FROM = 0.7


class Drawer(FocusableMixin, _AnimatedOverlayBase):
    """
    抽屉面板组件

    特性：
    - 支持四个方向滑出
    - 支持遮罩层
    - 支持标题 / 右上角附加内容 / 底部页脚
    - 支持 size（default / large / 自定义像素）
    - 支持关闭按钮（closable）：命中 ≥24×24、可聚焦（FocusManager 注册 + 统一
      焦点环）、Enter / Space 关闭（F-FB-05）
    - ESC 关闭（keyboard，默认开启）：走统一关闭请求 on_close，受控场景由
      调用方在回调中更新 open 信号（F-FB-06）
    - 打开时焦点进入抽屉、关闭动画收尾后归还打开前焦点（F-INFRA-03）
    - 点击遮罩关闭
    - 滑入/滑出过渡动画（无动画环境时直接跳变）

    用法：
        Drawer(
            title="设置",
            child=Text(text="内容"),
            placement=DrawerPlacement.RIGHT,
            size="large",
            footer=Button(text="确定"),
            on_close=lambda e: print("closed")
        )

    """

    # Drawer 作为普通子组件渲染（默认层为 None，走内容区 / BASE_LAYER）
    default_layer = None

    # 滑入/滑出是绘制期平移（对子树施加变换）：子组件布局坐标不代表实际绘制
    # 位置，禁用子树视口剔除并同步 paint_bounds（AGENTS §18 / 审计 §6 红线 4）
    _allows_subtree_culling = False

    # 滑入/滑出动画时长：由 _AnimatedOverlayBase 在**动画启动期**读取主题 token
    # ``duration_slow``（0.3s，antd Drawer 的 motionDurationSlow；动效关闭时由
    # motion_duration() 归零并跳变终值）。不在类属性 / 构造器里快照时长。
    _anim_duration_token = "slow"
    # antd Drawer motion `transition: all` 使用 CSS `ease`（不是 easeOutCirc）
    _anim_enter_curve = Curves.ease
    _anim_leave_curve = Curves.ease

    # ── 声明式属性（reactive_attr）──
    placement = reactive_attr(default=DrawerPlacement.RIGHT, invalidates="layout", enum=DrawerPlacement)
    title = reactive_attr(default="", invalidates="repaint")
    mask = reactive_attr(default=True, invalidates=None)
    mask_closable = reactive_attr(default=True, invalidates=None)
    #: 是否支持 ESC 键关闭（默认开启，对齐 antd Drawer keyboard）
    keyboard = reactive_attr(default=True, invalidates=None)

    _size: Union[str, float]
    _closable: bool
    _extra: Optional[Component]
    _footer: Optional[Component]

    @property
    def size(self) -> Union[str, float]:
        """面板尺寸：``"default"`` / ``"large"`` 或自定义像素（AntD 6 取代 width）。"""
        return self._size

    @size.setter
    def size(self, value: Union[int, float, str]):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized not in ("default", "large"):
                raise ValueError(f"Drawer.size 只接受 default / large 或非负数值，收到 {value!r}")
            converted: Union[str, float] = normalized
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Drawer.size 只接受 default / large 或非负数值，收到 {value!r}")
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Drawer.size 只接受非负有限数值，收到 {value!r}")
            converted = float(value)
        if self._size == converted:
            return
        self._size = converted
        self.request_layout()
        self.request_repaint()

    @property
    def effective_size(self) -> float:
        """最终生效的面板宽度 / 高度（预设走 metrics）。"""
        metrics = drawer_metrics()
        if self._size == "large":
            return float(metrics["large_width"])
        if self._size == "default":
            return float(metrics["width"])
        return float(self._size)

    @property
    def closable(self) -> bool:
        return self._closable

    @closable.setter
    def closable(self, value: bool):
        value = bool(value)
        if self._closable == value:
            return
        self._closable = value
        self._sync_close_focus_registration()
        self.request_layout()
        self.request_repaint()

    @property
    def extra(self) -> Optional[Component]:
        """头部右上角附加内容（位于关闭按钮左侧）。"""
        return self._extra

    @extra.setter
    def extra(self, value: Optional[Component]):
        if self._extra is value:
            return
        if self._extra is not None:
            self.remove_child(self._extra)
        self._extra = value
        if value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def footer(self) -> Optional[Component]:
        """底部页脚内容（固定在面板底部，上方带分隔线）。"""
        return self._footer

    @footer.setter
    def footer(self, value: Optional[Component]):
        if self._footer is value:
            return
        if self._footer is not None:
            self.remove_child(self._footer)
        self._footer = value
        if value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def _panel_width(self) -> float:
        if self.placement in (DrawerPlacement.LEFT, DrawerPlacement.RIGHT):
            return min(self.width, self.effective_size)
        return self.width

    @property
    def _panel_height(self) -> float:
        if self.placement in (DrawerPlacement.TOP, DrawerPlacement.BOTTOM):
            return min(self.height, self.effective_size)
        return self.height

    def _header_height(self) -> float:
        if self.title or self._extra is not None or self._closable:
            return float(drawer_metrics()["header_height"])
        return 0.0

    def _footer_area_height(self) -> float:
        if self._footer is None:
            return 0.0
        return float(self._footer.get_preferred_size()[1]) + float(drawer_metrics()["footer_padding_v"]) * 2

    _child: Optional["Component"]

    @property
    def child(self) -> Optional[Component]:
        """抽屉内容组件（运行期替换走组件树挂载/卸载）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        old = self._child
        if old is not None and old in self._children:
            self.remove_child(old)
        self._child = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()
        self.request_repaint()

    def __init__(
        self,
        title: str = "",
        child: Optional[Component] = None,
        placement: Union[DrawerPlacement, str] = DrawerPlacement.RIGHT,
        mask: bool = True,
        mask_closable: bool = True,
        size: Union[int, float, str] = "default",
        closable: bool = True,
        extra: Optional[Component] = None,
        footer: Optional[Component] = None,
        on_close: Optional[Callable] = None,
        after_open_change: Optional[Callable[[bool], None]] = None,
        open: bool = False,
        keyboard: bool = True,
        **kwargs,
    ):
        """
        Args:
            title: 标题文字
            child: 子组件
            placement: 抽屉滑出方向（left/right/top/bottom）
            mask: 是否显示遮罩层
            mask_closable: 点击遮罩是否关闭
            size: 面板尺寸（default / large / 像素值；左右为宽、上下为高）
            closable: 是否显示右上角关闭按钮
            extra: 头部右上角附加内容
            footer: 底部页脚内容
            on_close: 用户遮罩 / 关闭按钮 / ESC 关闭请求回调（接收 Event；
                prevent_default 可阻止关闭）
            after_open_change: 开合动画完成回调，接收 open 布尔值
            open: 初始是否显示
            keyboard: 是否支持 ESC 键关闭
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._child = child
        self._on_close = on_close
        self._after_open_change = after_open_change
        self._extra = None
        self._footer = None
        self._close_hovered = False
        self._close_pressed = False
        # 内联模式（default_layer=None）焦点归还目标：打开前焦点组件
        self._focus_return_target: Any = _FOCUS_RETURN_UNSET
        # 无焦点子组件时是否已把焦点落到抽屉自身（避免反复抢回用户清空的焦点）
        self._focus_self_taken = False

        # 滑入/滑出动画（_anim_ctrl / _anim_tween）由 _AnimatedOverlayBase 创建

        # property 参数走 setter
        # Drawer 默认不可见（覆盖基类 _visible = True）
        self.visible = False
        self._size = "default"
        self._closable = True
        self.title = title
        self.placement = self.convert_enum(placement, DrawerPlacement)
        self.mask = mask
        self.mask_closable = mask_closable
        self.size = size
        self.closable = closable
        self.keyboard = keyboard

        if self._child:
            self._child.parent = self
            self._children.append(self._child)
        if extra is not None:
            self.extra = extra
        if footer is not None:
            self.footer = footer

        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin）；关闭件即焦点目标
        self._init_focusable()
        # 焦点事件按组件直接投递（AT_TARGET 阶段），补目标阶段监听以真正触发重绘
        self.on([EventType.FOCUS_IN, EventType.FOCUS_OUT], self._on_focus_ring_changed)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.open = open

    def on_mount(self):
        super().on_mount()
        self._sync_close_focus_registration()

    def on_unmount(self):
        # 销毁前校正焦点陷阱：直接 dispose 打开中的 Drawer（宿主条目）时归还焦点；
        # 内联模式随组件卸载由 FocusManager 自动清空，不在此接管焦点。
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            host.sync_focus_trap()
        super().on_unmount()

    def _sync_close_focus_registration(self) -> None:
        """按关闭件存在性同步 FocusManager 注册（closable=False 不占 Tab 焦点停靠点）。"""
        if not getattr(self, "_is_mounted", False):
            return
        if self._closable:
            self._register_focus()
        else:
            self._unregister_focus()

    def _on_show(self):
        super()._on_show()
        # 打开即把焦点移入抽屉（F-FB-06 / F-INFRA-03）
        self._sync_overlay_focus_trap()
        self._focus_self_when_no_target()

    def _on_hide(self):
        self._close_hovered = False
        self._close_pressed = False
        super()._on_hide()

    def _on_animation_settled(self, is_open: bool):
        if not is_open:
            self._focus_self_taken = False
            # 滑出动画收尾后归还焦点（退出期间 barrier 已解除，原组件重新可聚焦）
            self._sync_overlay_focus_trap()
        if self._after_open_change is not None:
            self._after_open_change(is_open)

    # ==================== 焦点协议（F-FB-06 / F-INFRA-03） ====================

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

        - 作为宿主浮层条目（如 ``window.drawer`` 服务采用到 modal 层）：进入与
          归还由 :meth:`OverlayHost.sync_focus_trap` 统一管理；
        - 内联模式（``default_layer=None``，声明式默认）：抽屉自行记录打开前
          焦点并接管/归还（抽屉自身即可聚焦的关闭件）。
        """
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            host.sync_focus_trap()
            return
        self._sync_inline_focus()

    def _sync_inline_focus(self) -> None:
        """内联模式焦点接管 / 归还（抽屉自身即焦点目标）。"""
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
        """抽屉内无可聚焦子组件时，焦点落在抽屉自身（ESC / 键盘仍可用）。"""
        if not getattr(self, "_visible", False) or self._focus_self_taken:
            return
        manager = self._focus_manager()
        if manager is None or manager.get_focused() is not None:
            return
        self._focus_self_taken = True
        manager.request_focus(self)

    @property
    def on_close(self) -> Optional[Callable]:
        """用户遮罩关闭请求回调（接收 Event；可运行时替换/置 None）。"""
        return self._on_close

    @on_close.setter
    def on_close(self, value: Optional[Callable]):
        self._on_close = value

    @property
    def after_open_change(self) -> Optional[Callable[[bool], None]]:
        """开合动画完成回调（接收 open 布尔值；可运行时替换/置 None）。"""
        return self._after_open_change

    @after_open_change.setter
    def after_open_change(self, value: Optional[Callable[[bool], None]]):
        self._after_open_change = value

    def _panel_bounds_local(self) -> Tuple[float, float, float, float]:
        """面板在 Drawer 本地坐标系中的矩形（不含入场动画偏移）。"""
        if self.placement == DrawerPlacement.RIGHT:
            return (self.width - self._panel_width, 0.0, self._panel_width, self.height)
        if self.placement == DrawerPlacement.LEFT:
            return (0.0, 0.0, self._panel_width, self.height)
        if self.placement == DrawerPlacement.BOTTOM:
            return (0.0, self.height - self._panel_height, self.width, self._panel_height)
        return (0.0, 0.0, self.width, self._panel_height)

    @property
    def _anim_offset(self) -> Tuple[float, float]:
        """当前绘制期滑入偏移 (dx, dy)：进度 1 = 完全就位，0 = 完全在屏幕外。

        面板位置与内部子树都按该偏移绘制；命中测试必须做严格逆变换
        （``_visual_panel_bounds`` / ``_hit_close`` / ``find_component_at``），
        保证视觉与可点击区域同源（AGENTS §18）。
        """
        progress = float(self._anim_tween.value)
        if self.placement == DrawerPlacement.RIGHT:
            return (self._panel_width * (1 - progress), 0.0)
        if self.placement == DrawerPlacement.LEFT:
            return (-self._panel_width * (1 - progress), 0.0)
        if self.placement == DrawerPlacement.BOTTOM:
            return (0.0, self._panel_height * (1 - progress))
        return (0.0, -self._panel_height * (1 - progress))

    def _visual_panel_bounds(self) -> Tuple[float, float, float, float]:
        """面板当前可见矩形（布局矩形 + 绘制期滑入偏移），命中与绘制同源。"""
        panel_x, panel_y, panel_w, panel_h = self._panel_bounds_local()
        anim_dx, anim_dy = self._anim_offset
        return (panel_x + anim_dx, panel_y + anim_dy, panel_w, panel_h)

    def _shadow_offsets(self) -> Tuple[float, float]:
        """面板阴影方向（antd boxShadowDrawerLeft/Right/Up/Down）。

        左右抽屉阴影沿水平方向外扩、上下抽屉沿垂直方向外扩；偏移量取
        secondary 档 ``offset_y`` 令牌（6），模糊半径仍由 shadow helper 读取。
        """
        offset = float(theme_manager.current_theme.shadow_secondary_offset_y)
        if self.placement == DrawerPlacement.RIGHT:
            return (-offset, 0.0)
        if self.placement == DrawerPlacement.LEFT:
            return (offset, 0.0)
        if self.placement == DrawerPlacement.TOP:
            return (0.0, offset)
        return (0.0, -offset)

    def _close_button_rect(self) -> Tuple[float, float, float]:
        """关闭按钮**视觉**矩形 (x, y, size)，本地坐标（不含滑入偏移）。"""
        metrics = drawer_metrics()
        padding_h = float(metrics["padding_h"])
        close_size = float(metrics["close_size"])
        header_height = float(metrics["header_height"])
        panel_x, panel_y, panel_w, _ = self._panel_bounds_local()
        cx = panel_x + panel_w - padding_h - close_size / 2
        cy = panel_y + header_height / 2
        return (cx - close_size / 2, cy - close_size / 2, close_size)

    def _close_button_hit_rect(self) -> Tuple[float, float, float, float]:
        """关闭按钮命中矩形：视觉矩形外扩到 ≥24×24（不参与布局，AGENTS §18）。"""
        x, y, size = self._close_button_rect()
        return expand_hit_rect(x, y, size, size)

    def _hit_close(self, local_x: float, local_y: float) -> bool:
        if not self._closable or self.disabled:
            return False
        # 关闭按钮随面板绘制期平移：命中点先逆变换回布局坐标（视觉 / 命中同源）
        anim_dx, anim_dy = self._anim_offset
        local_x -= anim_dx
        local_y -= anim_dy
        return contains_hit(self._close_button_hit_rect(), local_x, local_y)

    def _handle_mouse_down(self, event):
        if not self.visible or not hasattr(event, "mouse") or not event.mouse:
            return
        local_x, local_y = event.local_x, event.local_y

        if self._hit_close(local_x, local_y):
            # antd Button 语义：按下只进入 active 态，释放时同命中才触发关闭
            self._close_pressed = True
            self.request_repaint()
            event.stop_propagation()
            return

        # 遮罩判定按面板当前可见矩形（含滑入偏移），动画期间点击落点与视觉一致
        panel_x, panel_y, panel_w, panel_h = self._visual_panel_bounds()
        if self.placement == DrawerPlacement.RIGHT:
            if local_x < panel_x and self.mask_closable:
                self._request_close(event)
        elif self.placement == DrawerPlacement.LEFT:
            if local_x > panel_x + panel_w and self.mask_closable:
                self._request_close(event)
        elif self.placement == DrawerPlacement.BOTTOM:
            if local_y < panel_y and self.mask_closable:
                self._request_close(event)
        elif self.placement == DrawerPlacement.TOP:
            if local_y > panel_y + panel_h and self.mask_closable:
                self._request_close(event)

    def _handle_mouse_up(self, event):
        if not self.visible or not hasattr(event, "mouse") or not event.mouse:
            return
        pressed = self._close_pressed
        self._close_pressed = False
        if pressed:
            self.request_repaint()
        if not pressed or self.disabled:
            return
        if self._hit_close(event.local_x, event.local_y):
            self._request_close(event)
            event.stop_propagation()

    def _handle_mouse_move(self, event):
        if not self.visible or not hasattr(event, "mouse") or not event.mouse:
            return
        was_hovered = self._close_hovered
        hovered = self._hit_close(event.local_x, event.local_y)
        was_pressed = self._close_pressed
        if not hovered:
            self._close_pressed = False
        if hovered != was_hovered or self._close_pressed != was_pressed:
            self._close_hovered = hovered
            self.request_repaint()
        if hovered:
            self.set_cursor(CursorType.HAND)
        elif was_hovered:
            self.set_cursor(CursorType.ARROW)

    def _handle_mouse_leave(self, event):
        if self._close_hovered or self._close_pressed:
            self._close_hovered = False
            self._close_pressed = False
            self.request_repaint()
        self.set_cursor(CursorType.ARROW)

    def _handle_key_down(self, event):
        """键盘：ESC 关闭（``keyboard=True``）；关闭件聚焦时 Enter / Space 关闭。"""
        if not self.visible or self.disabled:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        if key.key_name == "Escape":
            # ESC 走统一关闭请求：触发 on_close（受控场景在回调中更新 open 信号，
            # 非受控场景未 prevent_default 时自动隐藏），与关闭件 / 遮罩同一语义。
            if not self.keyboard:
                return
            self._request_close(event)
            event.stop_propagation()
            return
        # 关闭件聚焦时 Enter / Space 关闭
        if not self._closable or event.target is not self or not self.is_focused():
            return
        if key.key_name in ("Enter", "Space"):
            self._request_close(event)
            event.stop_propagation()

    def _request_close(self, event=None):
        if self.disabled:
            return
        if self._on_close is not None:
            self._on_close(event)
        if event is not None and event.is_handled:
            return
        self.hide()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width = constraints.max_width if constraints.max_width != float("inf") else 800
        self.height = constraints.max_height if constraints.max_height != float("inf") else 600

        if self.visible:
            self._sync_mount_focus()
            self._focus_self_when_no_target()
            metrics = drawer_metrics()
            padding_h = float(metrics["padding_h"])
            padding_v = float(metrics["padding_v"])
            close_size = float(metrics["close_size"])
            close_gap = float(metrics["close_gap"])
            header_height = float(metrics["header_height"])
            footer_padding_v = float(metrics["footer_padding_v"])
            panel_x, panel_y, panel_w, panel_h = self._panel_bounds_local()
            header_h = self._header_height()
            footer_area = self._footer_area_height()
            inner_w = max(0.0, panel_w - padding_h * 2)
            # antd body `padding: paddingLG(24)` 四边一致：正文上下各留 padding_v
            content_h = max(0.0, panel_h - header_h - footer_area - padding_v * 2)

            if self._child and content_h > 0:
                child_w, child_h = self._child.layout(BoxConstraints(0, inner_w, 0, content_h))
                self._child.set_bounds_internal(
                    panel_x + padding_h, panel_y + header_h + padding_v, child_w, child_h
                )

            if self._extra is not None:
                close_space = close_size + close_gap if self._closable else 0.0
                extra_w, extra_h = self._extra.layout(
                    BoxConstraints(
                        0,
                        max(0.0, inner_w - close_space),
                        0,
                        header_height,
                    )
                )
                self._extra.set_bounds_internal(
                    panel_x + panel_w - padding_h - close_space - extra_w,
                    panel_y + (header_height - extra_h) / 2,
                    extra_w,
                    extra_h,
                )

            if self._footer is not None:
                # antd footer `padding: paddingXS(8) padding(16)`：横纵内边距不同值
                footer_padding_h = float(metrics["footer_padding_h"])
                footer_h = max(0.0, footer_area - footer_padding_v * 2)
                footer_inner_w = max(0.0, panel_w - footer_padding_h * 2)
                footer_w, footer_real_h = self._footer.layout(
                    BoxConstraints(0, footer_inner_w, 0, footer_h)
                )
                self._footer.set_bounds_internal(
                    panel_x + footer_padding_h,
                    panel_y + panel_h - footer_area + footer_padding_v,
                    footer_w,
                    footer_real_h,
                )

        return (self.width, self.height)

    def _render_header(
        self, context: IGraphicsContext, px: float, py: float, pw: float
    ):
        tokens = resolve_component_tokens("Drawer")
        metrics = drawer_metrics()
        padding_h = float(metrics["padding_h"])
        close_size = float(metrics["close_size"])
        close_gap = float(metrics["close_gap"])
        header_height = float(metrics["header_height"])
        if self.title:
            font_size = int(tokens["title_font_size"])
            close_space = close_size + close_gap if self._closable else 0.0
            title_rect = Rect(
                px + padding_h,
                py + (header_height - font_size) / 2,
                max(0.0, pw - padding_h * 2 - close_space),
                float(font_size),
            )
            context.draw_text(
                self.title,
                title_rect,
                Font(size=font_size, weight=int(tokens["title_weight"])),
                tokens["title"],
            )

        if self._closable:
            close_x, close_y, close_size = self._close_button_rect()
            cx = close_x + close_size / 2
            cy = close_y + close_size / 2
            if (self._close_hovered or self._close_pressed) and not self.disabled:
                # antd close：hover 底 colorBgTextHover / active 底 colorBgTextActive
                context.draw_rectangle(
                    Rect(close_x, close_y, close_size, close_size),
                    fill_color=(
                        tokens["close_bg_active"] if self._close_pressed else tokens["close_bg"]
                    ),
                    border_color=None,
                    border_width=0,
                    radius=float(theme_manager.current_theme.border_radius_sm),
                )
            color = (
                tokens["close_hover"]
                if (self._close_hovered or self._close_pressed)
                else tokens["close"]
            )
            # antd close 盒 24、图标字形 16（paddingXS 8 的盒内边距）
            inset = float(theme_manager.current_theme.spacing_xs) / 2.0
            half = max(1.0, close_size / 2 - inset)
            context.draw_line(cx - half, cy - half, cx + half, cy + half, color, 1.5)
            context.draw_line(cx + half, cy - half, cx - half, cy + half, color, 1.5)
            # 关闭件 focus-visible：统一焦点环（仅聚焦；绘制期属性，不触发布局）
            if not self.disabled and self.is_focused() and self.is_focus_visible():
                paint_focus_ring(
                    context,
                    Rect(close_x, close_y, close_size, close_size),
                    radius=float(theme_manager.current_theme.border_radius_sm),
                    border_width=float(tokens["border_width"]),
                )

        context.draw_line(
            px, py + header_height, px + pw, py + header_height,
            tokens["border"], float(tokens["border_width"]),
        )

    def render(self, context: IGraphicsContext):
        if not self.visible:
            return

        progress = float(self._anim_tween.value)
        if progress <= 0:
            return

        tokens = resolve_component_tokens("Drawer")
        # 动画偏移：面板从屏幕外滑入/滑出（纯绘制期平移，不参与布局）
        anim_dx, anim_dy = self._anim_offset

        if self.mask:
            mask_rect = Rect(0, 0, self.width, self.height)
            # ✅ antd 语义：遮罩用 colorBgMask（自带 0.45 alpha）
            mask_color = tokens["mask"]
            context.draw_rectangle(mask_rect, fill_color=mask_color.with_alpha(int(mask_color.a * progress)))

        panel_x, panel_y, panel_w, panel_h = self._panel_bounds_local()

        # 面板 / 头部 / 页脚 / 内容子树统一在平移后的坐标系中绘制；
        # find_component_at / _hit_close / 遮罩判定使用同一偏移的严格逆变换。
        context.save()
        try:
            if anim_dx != 0 or anim_dy != 0:
                context.translate(anim_dx, anim_dy)
            # antd Drawer 面板 = 淡入 `opacity 0.7 → 1` **叠加** 位移
            # （`es/drawer/style/motion.js` `getPanelMotionStyles` → `getFadeStyle(0.7, …)`）。
            # 只做位移会让入场显得"硬"；这里按同一进度插值，绘制期属性不触发布局。
            panel_opacity = _PANEL_FADE_FROM + (1.0 - _PANEL_FADE_FROM) * progress
            if panel_opacity < 1.0:
                context.set_opacity(max(0.0, min(1.0, panel_opacity)))

            drawer_rect = Rect(panel_x, panel_y, panel_w, panel_h)
            # 表面语言 = 次级阴影 + bg_elevated；方向随 placement（antd boxShadowDrawer*）
            panel_radius = float(tokens["border_radius"])
            shadow_dx, shadow_dy = self._shadow_offsets()
            paint_shadow_group(
                context,
                drawer_rect,
                panel_radius,
                offset_x=shadow_dx,
                offset_y=shadow_dy,
            )
            context.draw_rectangle(
                drawer_rect,
                fill_color=tokens["bg"],
                border_color=None,
                radius=panel_radius,
            )

            header_h = self._header_height()
            if header_h > 0:
                self._render_header(context, panel_x, panel_y, panel_w)

            footer_area = self._footer_area_height()
            if self._footer is not None and footer_area > 0:
                footer_top = panel_y + panel_h - footer_area
                context.draw_line(
                    panel_x,
                    footer_top,
                    panel_x + panel_w,
                    footer_top,
                    tokens["border"],
                    float(tokens["border_width"]),
                )

            if self._child:
                self._child.paint(context)
            if self._extra is not None:
                self._extra.paint(context)
            if self._footer is not None:
                self._footer.paint(context)
        finally:
            context.restore()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：保守包含面板阴影与滑入/滑出时超出布局矩形的绘制区域（AGENTS §18）。"""
        anim_dx, anim_dy = self._anim_offset
        shadow_dx, shadow_dy = self._shadow_offsets()
        sx, sy, sw, sh = shadow_group_bounds(
            self.width, self.height, offset_x=shadow_dx, offset_y=shadow_dy
        )
        left = sx + min(0.0, anim_dx)
        top = sy + min(0.0, anim_dy)
        return (left, top, sw + abs(anim_dx), sh + abs(anim_dy))

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中测试考虑绘制期滑入偏移：逆变换到布局坐标后递归子树（AGENTS §18）。

        ``render`` 对面板与子树统一施加 ``translate(dx, dy)``（dx/dy 为滑入偏移），
        因此把命中点减去同一偏移即可还原布局坐标；遮罩区域（子树未命中）返回
        自身，保证动画期间点击落点与视觉面板位置一致。
        """
        if not self.visible or not self.contains_point(x, y):
            return None
        anim_dx, anim_dy = self._anim_offset
        local_x = x - anim_dx
        local_y = y - anim_dy
        virtual = self.virtual_children
        children = self._children + virtual if virtual else self._children
        for child in reversed(children):
            result = child.find_component_at(local_x - child.offset_x, local_y - child.offset_y)
            if result:
                return result
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.visible:
            return False
        abs_x, abs_y = self.get_absolute_position()
        return abs_x <= window_mouse_x < abs_x + self.width and abs_y <= window_mouse_y < abs_y + self.height
