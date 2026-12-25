"""
Fullscreen 全屏组件
将子组件全屏显示在整个显示器上
"""

from typing import Any, Callable, Optional, Tuple, cast

from ...core import Color, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike
from .._metrics import resolve_component_tokens
from .._single_child import SingleChildPropertyMixin
from ..attributes import color_attr
from ..core import BoxConstraints, Component
from ..display.close_button import CloseButton
from ..overlay._motion import OverlayMotion, OverlayPose
from ..overlay.component import OverlayComponent

#: 内联路径（未采用到 fullscreen 层）的焦点归还哨兵：尚未记录 / 已归还
_FOCUS_RETURN_UNSET: Any = object()


class Fullscreen(SingleChildPropertyMixin, OverlayComponent):
    """
    全屏组件

    将子组件全屏显示在整个显示器上。
    当激活时，窗口进入全屏模式，子组件填充整个屏幕。

    特性：
    - 子组件填充整个屏幕（无遮罩层）
    - 自动管理窗口全屏状态
    - 显隐 fade（绘制期，antd 无对应组件，本仓自增强；动效关闭同步落终值）
    - 支持 ESC 键退出
    - **可见退出按钮**：右上角关闭件（F-LO-13），可点击 / 可聚焦 / Enter 等价退出
    - **焦点协议**：打开时焦点进入退出按钮，退出后归还打开前的焦点组件（F-LO-14）
    - 默认放置到 ``fullscreen`` 命名层（由 OverlayComponent 惰性 adopt）
    - 支持响应式绑定（active / visible 均可接收 Signal getter）

    用法：
        fs = Fullscreen(child=VideoPlayer())
        window.add_child(fs)
        fs.enter()  # 进入全屏
        fs.exit()   # 退出全屏

        # 响应式用法
        active, set_active = create_signal(False)
        fs = Fullscreen(child=content, active=active)
        set_active(True)  # 自动进入全屏
    """

    default_layer = "fullscreen"

    # ── 声明式属性（reactive_attr）──
    background_color: Optional[Color] = color_attr(default=None)

    # active 保留手写 property：setter 含进入/退出全屏副作用与回调；
    # visible 为 active 的代理

    def __init__(
        self,
        child: Optional[Component] = None,
        active=False,
        close_on_esc: bool = True,
        background_color: Optional[ColorLike] = None,
        content_max_width: Optional[float] = None,
        on_enter: Optional[Callable] = None,
        on_exit: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            active: 是否激活全屏（支持 Signal/Memo getter）
            close_on_esc: 是否支持 ESC 键退出全屏
            background_color: 全屏背景色，None 时使用主题 bg_layout
            content_max_width: 文本 / 表单类内容限宽（如 960）；None = 内容铺满。
                视频 / 画布保持铺满，不传即可（GUIDE_design §4.6）
            on_enter: 进入全屏时的回调
            on_exit: 退出全屏时的回调
        """
        # 唯一例外（§11）：基类 Component.__init__ 的 kwargs 循环会在 super() 期间
        # 触发 visible setter（代理到 active，读取 self._active），故必须前置初始化
        self._active = False
        # 内容限宽（None = 铺满）；layout 在挂载前也可能被调用，必须前置初始化
        self._content_max_width: Optional[float] = None
        # 退出件：kwargs 循环可经 visible → active setter 提前读写
        self._close_button: Optional[CloseButton] = None
        # 内联路径（enter() 时尚未采用到 fullscreen 层）的焦点归还目标
        self._focus_return_target: Any = _FOCUS_RETURN_UNSET
        # 动效（批次 3，绘制期）：显隐 fade。必须在 super() 之前创建——kwargs 循环
        # 可能经 visible → active setter 提前驱动显隐动画。
        # active / 全屏状态 / on_exit 即时生效（服务语义不变）；退场 fade 由绘制期
        # ``_screen_visible`` 代理渲染收尾帧，fade 完成后隐藏条目。
        # 退场动画不得实现 is_animation_paused()（依赖 on_settled 收尾，AGENTS §8.5）。
        self._screen_motion = OverlayMotion(
            self,
            hidden=OverlayPose(opacity=0.0),
            duration="base",
            on_settled=self._on_screen_settled,
            initial_open=False,
        )

        super().__init__(**kwargs)

        self._child = child
        self._close_on_esc = close_on_esc
        self._on_enter = on_enter
        self._on_exit = on_exit

        if child:
            self.add_child(child)
        # 退出按钮最后加入：绘制在内容之上（右上角，可点击 / 可聚焦）
        self._build_exit_button()

        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.KEY_DOWN, self._handle_key_down, capture=True)

        # property 参数 — descriptor / 包装 setter 自动处理响应式绑定
        self.background_color = background_color  # type: ignore[assignment]
        self.content_max_width = content_max_width
        self.active = active

    @property
    def content_max_width(self) -> Optional[float]:
        """文本 / 表单内容的限宽（None = 铺满）；视频 / 画布不要设置。"""
        return self._content_max_width

    @content_max_width.setter
    def content_max_width(self, value: Optional[float]):
        converted = None if value is None else max(0.0, float(value))
        if getattr(self, "_content_max_width", None) == converted:
            return
        self._content_max_width = converted
        self.request_layout()

    @property
    def active(self) -> bool:
        """目标激活状态（``exit()`` 立即为 False；淡出由绘制期代理解释）。"""
        return self._active

    @active.setter
    def active(self, value: bool):
        value = bool(value)
        motion = self._screen_motion
        if value:
            if self._active:
                return
            # 入场：active / 全屏状态即时生效，fade 由绘制期 pose 解释
            self._active = True
            self._do_enter_fullscreen()
            self._sync_exit_button()
            # 焦点进入全屏：走宿主统一焦点陷阱协议（F-INFRA-03 / Modal 同一协议）
            self._sync_overlay_focus_trap()
            motion.set_open(True)
            if self._on_enter is not None:
                self._on_enter()
            self.request_layout()
            return
        if not self._active:
            return
        if not motion.is_open:
            # 已在退场中（目标已关闭）：不重复触发
            return
        # 退场：active / 退出窗口全屏 / on_exit 均即时生效（服务语义不变），
        # 收尾帧由 ``_screen_visible`` 代理继续渲染，fade 完成后再隐藏条目。
        self._active = False
        self._sync_exit_button()
        self._do_exit_fullscreen()
        if self._on_exit is not None:
            self._on_exit()
        motion.set_open(False)
        self.request_layout()

    def _on_screen_settled(self, is_open: bool) -> None:
        """显隐动画收尾（``on_settled``）：退场 fade 完成后隐藏条目并归还焦点。"""
        if not is_open:
            self.request_repaint()
            # 退场收尾（fade 结束、barrier 视觉上消失）后归还焦点：
            # 走宿主统一协议，打开前组件已卸载 / 不可交互时自动清空焦点。
            self._sync_overlay_focus_trap()

    # ==================== 可见退出按钮（F-LO-13） ====================

    @property
    def close_button(self) -> Optional[CloseButton]:
        """可见退出按钮（右上角关闭件；未激活时不可见）。"""
        return self._close_button

    def _build_exit_button(self) -> None:
        """构建角落退出按钮：通用 :class:`CloseButton`（统一焦点环 / 命中 / 键盘）。

        关闭件自身提供焦点注册 / Enter-Space 激活 / 命中外扩 / hover 反馈，
        这里只负责放置、显隐与主题 token 同步，不重复实现交互设施（AGENTS §8.4）。
        尺寸复用 Modal 关闭件 token（同为浮层 dismiss 件；Fullscreen 无专属 metrics）。
        """
        button = CloseButton(
            size=float(resolve_component_tokens("Fullscreen")["close_size"]),
            owner=self,
            on_click=self._handle_exit_button_click,
        )
        button.visible = self._active
        self._close_button = button
        self.add_child(button)

    def _sync_exit_button_style(self) -> None:
        """实时同步退出按钮尺寸 / 交互色（切换主题后不留旧快照）。"""
        button = self._close_button
        if button is None:
            return
        icon_tokens = resolve_component_tokens("Icon")
        button.size = float(resolve_component_tokens("Fullscreen")["close_size"])
        button.color = icon_tokens["color"]
        button.hover_color = icon_tokens["hover"]
        button.active_color = icon_tokens["active"]

    def _sync_exit_button(self) -> None:
        button = self._close_button
        if button is not None:
            button.visible = self._active

    def _exit_button_bounds(self) -> Tuple[float, float, float, float]:
        """退出按钮在 Fullscreen 局部坐标中的布局矩形（右上角，安全边距取主题间距）。"""
        button = self._close_button
        size = button.width if button is not None else 0.0
        margin = float(resolve_component_tokens("Fullscreen")["corner_margin"])
        return (self.width - margin - size, margin, size, size)

    def _handle_exit_button_click(self, event=None):
        if self.disabled:
            return
        self.exit()

    # ==================== 焦点协议（F-LO-14，对齐 Modal / Drawer 协议） ====================

    def _overlay_host(self):
        """最近的浮层宿主（沿宿主父链；未采用时为 None）。"""
        from ..overlay.host import OverlayHost

        node = getattr(self, "parent", None)
        while node is not None:
            if isinstance(node, OverlayHost):
                return node
            node = getattr(node, "parent", None)
        return None

    def _focus_manager(self):
        """当前窗口 FocusManager（未挂载 / 无窗口时 None）。"""
        root = self.get_root_window()
        return getattr(root, "focus_manager", None) if root is not None else None

    def _owns(self, component: Optional[Component]) -> bool:
        """组件是否属于全屏子树（内部组件不作为“打开前焦点”记录）。"""
        node: Optional[Component] = component
        while node is not None:
            if node is self:
                return True
            node = getattr(node, "parent", None)
        return False

    def _sync_overlay_focus_trap(self) -> None:
        """同步焦点协议（F-LO-14，对齐 Modal / Drawer）。

        - **已采用到 ``fullscreen`` 层**（``show()`` / 窗口服务）：走宿主统一入口
          ``OverlayHost.sync_focus_trap()``——打开记录打开前焦点并把焦点移入全屏
          条目（内容首个可聚焦组件，无内容焦点时即角落退出按钮）；退场 fade 收尾
          归还。不在组件内重复实现记录 / 归还逻辑；
        - **内联路径**（挂到内容区后直接 ``enter()``，演示 / 兼容用法）：没有宿主
          barrier / focus_trap 语义，按 Modal 内联协议自行记录与归还。
        """
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            host.sync_focus_trap()
            return
        self._sync_inline_focus()

    def _sync_inline_focus(self) -> None:
        """内联路径焦点接管 / 归还（打开时焦点进入退出按钮，关闭后回到原组件）。"""
        manager = self._focus_manager()
        if manager is None:
            return
        if self._screen_visible:
            if self._focus_return_target is _FOCUS_RETURN_UNSET:
                current = manager.get_focused_component()
                if current is not None and self._owns(current):
                    current = None
                self._focus_return_target = current
            button = self._close_button
            if button is not None and button.visible and button.enabled:
                manager.request_focus(button)
            return
        self._restore_inline_focus(manager)

    def _restore_inline_focus(self, manager=None) -> None:
        """内联路径：把焦点归还给打开前组件（不可用则清空）。"""
        target = self._focus_return_target
        if target is _FOCUS_RETURN_UNSET:
            return
        self._focus_return_target = _FOCUS_RETURN_UNSET
        manager = manager if manager is not None else self._focus_manager()
        if manager is None:
            return
        if target is not None:
            manager.request_focus(target)
            if manager.get_focused() is target:
                return
        manager.clear_focus()

    @property
    def _screen_visible(self) -> bool:
        """退场 fade 期间仍渲染（收尾帧），fade 完成后隐藏；命中/交互只看 active。"""
        if self._active:
            return True
        return self._screen_motion.is_animating

    @property
    def on_enter(self) -> Optional[Callable]:
        """进入全屏回调（无参；可运行时替换/置 None）。"""
        return self._on_enter

    @on_enter.setter
    def on_enter(self, value: Optional[Callable]):
        self._on_enter = value

    @property
    def on_exit(self) -> Optional[Callable]:
        """退出全屏回调（无参；可运行时替换/置 None）。"""
        return self._on_exit

    @on_exit.setter
    def on_exit(self, value: Optional[Callable]):
        self._on_exit = value

    @property
    def effective_background_color(self) -> Color:
        """最终生效的背景色（未指定时使用组件 token ``bg``）。"""
        if self.background_color is not None:
            return self.background_color
        return cast(Color, resolve_component_tokens("Fullscreen")["bg"])

    @property
    def visible(self) -> bool:
        """显隐代理：退场 fade 期间仍为 True（保证收尾帧渲染与遮挡）。"""
        return self._screen_visible

    @visible.setter
    def visible(self, value: bool):
        self.active = value

    def enter(self):
        self.active = True

    def exit(self):
        self.active = False

    def toggle(self):
        self.active = not self._active

    def is_active(self) -> bool:
        return self._active

    def _do_enter_fullscreen(self):
        root = self._get_root_window()
        if root and hasattr(root, "enter_fullscreen"):
            root.enter_fullscreen()

    def _do_exit_fullscreen(self):
        root = self._get_root_window()
        if root and hasattr(root, "exit_fullscreen"):
            root.exit_fullscreen()

    def _get_root_window(self):
        current: Any = self
        while getattr(current, "parent", None) is not None:
            current = current.parent
        if hasattr(current, "enter_fullscreen"):
            return current
        return None

    def _handle_key_down(self, event):
        if not self._close_on_esc or not self._active:
            return
        if hasattr(event, "key") and event.key:
            key_name = event.key.key_name if hasattr(event.key, "key_name") else event.key
            if key_name == "Escape":
                self.exit()
                event.stop_propagation()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._screen_visible:
            self.width = 0
            self.height = 0
            return (0, 0)

        self.width = constraints.max_width
        self.height = constraints.max_height

        if self._child and self._child in self._children:
            max_w = self.width
            if self._content_max_width is not None:
                max_w = min(self.width, self._content_max_width)
            child_constraints = BoxConstraints.tight(max_w, self.height)
            child_w, child_h = self._child.layout(child_constraints)
            # 限宽内容水平居中；未限宽时与原行为一致（x=0）
            self._child.set_bounds_internal((self.width - child_w) / 2.0, 0, child_w, child_h)

        button = self._close_button
        if button is not None and button.visible:
            self._sync_exit_button_style()
            button_size = button.get_preferred_size()[0]
            button.layout(BoxConstraints.tight(button_size, button_size))
            button_x, button_y, _, _ = self._exit_button_bounds()
            button.set_bounds_internal(button_x, button_y, button.width, button.height)

        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if not self._screen_visible:
            return

        # 显隐 fade（绘制期）：退场期间 active 已为 False，按 pose.opacity 淡出收尾
        opacity = max(0.0, min(1.0, self._screen_motion.pose.opacity))
        if opacity < 1.0:
            context.save()
            context.set_opacity(opacity)

        # ✅ effective_background_color 已是 Color 实例（主题切换安全）
        bg_rect = Rect(0, 0, self.width, self.height)
        context.draw_rectangle(bg_rect, fill_color=self.effective_background_color)

        if self._child and self._child in self._children:
            self._child.paint(context)
        # 退出按钮绘制在内容之上（角落常驻 affordance）
        button = self._close_button
        if button is not None and button.visible:
            button.paint(context)

        if opacity < 1.0:
            context.restore()

    def on_mount(self):
        super().on_mount()
        # 复用同一实例再挂载：接回显隐动效
        self._screen_motion.revive()
        # 声明式 active=True（构造 / 挂载时已激活）：挂载后补同步焦点陷阱进入
        if self._active:
            self._sync_overlay_focus_trap()

    def on_unmount(self):
        host = self._overlay_host()
        if host is not None and host.is_overlay_component(self):
            # 销毁前校正焦点陷阱：直接 dispose 打开中的全屏时归还焦点
            host.sync_focus_trap()
        else:
            self._restore_inline_focus()
        self._screen_motion.dispose()
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        if not self._active:
            return None

        # 退出按钮在内容之上：先解析其命中（命中外扩 ≥24×24，视觉不变）
        button = self._close_button
        if button is not None and button.visible and button.enabled:
            result = button.find_component_at(x - button.offset_x, y - button.offset_y)
            if result:
                return result

        if self._child and self._child in self._children:
            child_x = x - self._child.offset_x
            child_y = y - self._child.offset_y
            result = self._child.find_component_at(child_x, child_y)
            if result:
                return result

        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        return self._active
