"""
滚动条组件
提供可视化的滚动条UI，支持多种显示模式
"""

from typing import Callable, Optional, Union, cast

from ...core import Color, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ...platform.rendering import IGraphicsContext
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import resolve_component_tokens, scrollbar_metrics
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ScrollbarMode, ScrollDirection
from ..motion import animation_manager_of, motion_curve, motion_duration, should_animate
from ._wheel import resolve_wheel_deltas

#: 滑块长度下限（占轨道比例）。内容极多时若只依赖绝对下限（20px），
#: 400px 级轨道上滑块只剩不到 5%，8px 宽时几乎看不见，故加比例下限。
MIN_THUMB_RATIO = 0.08


def compute_thumb_extent(
    track_length: float,
    min_thumb_size: float,
    viewport_size: float,
    content_size: float,
) -> float:
    """滑块长度：绝对下限、轨道比例下限、内容比例三者取大（并 clamp 到轨道）。

    独立函数便于命中测试方（如 Input 自带滚动条）用局部几何值复用同一口径，
    避免视觉位置与可点击区域不一致。
    """
    if content_size <= 0 or track_length <= 0:
        return 0.0
    minimum = max(float(min_thumb_size), float(track_length) * MIN_THUMB_RATIO)
    extent = max(minimum, float(track_length) * (viewport_size / content_size))
    return min(extent, float(track_length))


class Scrollbar(Component):
    """滚动条组件

    显示当前滚动位置和可滚动范围。
    支持鼠标拖拽滚动，支持多种显示模式。
    """

    AUTO_HIDE_DELAY = 1.5
    # 停留时长占 AUTO_HIDE_DELAY 的比例（其余作为淡出时间；淡出时长本身走 motion token）
    _HOLD_RATIO = 0.6
    #: 淡出时长 token：历史 0.6s（AUTO_HIDE_DELAY * 40%）取最近档
    #: ``theme.duration_slow`` 0.3s；曲线走退场 token ``easing_leave``。
    #: 两者均在淡出启动期由 motion_duration() / motion_curve() 解析，
    #: 不在构造器快照（审计 F-PRIM-11）。
    _FADE_DURATION_TOKEN = "slow"
    _FADE_CURVE_TOKEN = "leave"

    #: 滑块长度下限（占轨道比例），见模块级 ``MIN_THUMB_RATIO``
    MIN_THUMB_RATIO = MIN_THUMB_RATIO

    # ── 声明式属性（reactive_attr）──
    # mode 保留手写 property：setter 需复位 AUTO 淡出状态并启停自动隐藏 timer
    _mode: ScrollbarMode
    # 组件级颜色覆盖（None = antd 默认 fill_secondary / fill）
    thumb_color: Optional[Color] = color_attr(default=None)
    thumb_hover_color: Optional[Color] = color_attr(default=None)
    track_color: Optional[Color] = color_attr(default=None)
    # 逻辑像素为浮点（AGENTS §2 / VT16）：默认值显式用 0.0，避免 reactive_attr
    # 被推断成 int 后拒绝 update_scroll_state 的 float 入参。
    scroll_offset = reactive_attr(default=0.0, invalidates="repaint")
    max_scroll = reactive_attr(default=0.0, invalidates="repaint")
    viewport_size = reactive_attr(default=0.0, invalidates="repaint")
    content_size = reactive_attr(default=0.0, invalidates="repaint")

    # orientation 保留手写 property：setter 需拒绝 BOTH（Scrollbar 只有单轴）
    _orientation: ScrollDirection

    # disabled 保留手写 property：setter 需清理拖拽 / 悬停残留（P1-B 交互闸门）。
    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁交互（拖动 / 轨道点击滚动 / 滚轮转发），不覆盖语义色：
        轨道与滑块照常按主题 token 绘制（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        if normalized:
            # 拖拽期间被程序置为 disabled：终止拖动并释放残留鼠标捕获
            if getattr(self, "is_dragging", False):
                self.is_dragging = False
                window = self.get_root_window()
                if window is not None:
                    window.focus_manager.release_mouse_capture(self)
            self.hovered = False
            self.track_hovered = False
        self.request_repaint()

    def __init__(
        self,
        orientation: Union[ScrollDirection, str] = ScrollDirection.VERTICAL,
        mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        scroll_offset: int = 0,
        max_scroll: int = 0,
        viewport_size: int = 0,
        content_size: int = 0,
        on_scroll: Optional[Callable[[int], None]] = None,
        disabled: bool = False,
        key=None,
    ):
        """初始化 Scrollbar

        Args:
            orientation: 滚动条方向（垂直/水平）
            mode: 滚动条显示模式
            scroll_offset: 当前滚动偏移量
            max_scroll: 最大可滚动距离
            viewport_size: 视口尺寸
            content_size: 内容总尺寸
            on_scroll: 滚动回调函数，接收新的滚动偏移量
            disabled: 是否禁用交互（拖动 / 轨道点击 / 滚轮转发；视觉仍绘制）
            key: 组件的可选标识 key
        """
        # disabled setter 需清理未初始化的拖拽 / 悬停状态（getattr 守卫），走 base kwargs
        super().__init__(key=key, disabled=disabled)

        # orientation setter 读取 _orientation，super 后、setter 前初始化
        self._orientation = ScrollDirection.VERTICAL

        # property 参数走 setter
        self.orientation = self.convert_enum(orientation, ScrollDirection)
        self.mode = self.convert_enum(mode, ScrollbarMode)
        self.scroll_offset = scroll_offset
        self.max_scroll = max_scroll
        self.viewport_size = viewport_size
        self.content_size = content_size
        self.on_scroll = on_scroll

        self.thumb_rect = Rect(0, 0, 0, 0)
        self.is_dragging = False
        self.drag_start_offset: float = 0
        self.drag_start_pos: float = 0

        # 滑块沿滚动轴可移动的轨道长度；0 时回退到组件自身尺寸。
        # 与 viewport_size 分离：双轴 ScrollView 会为角落让位缩短轨道，
        # 但滑块比例仍应基于真实视口。
        self._track_length: float = 0

        self.hovered = False
        self.track_hovered = False

        self._auto_visible = False
        self._opacity = 1.0
        self._auto_hide_timer_id: Optional[int] = None
        # 淡出动画：延迟 timer 到点后启动（帧循环驱动，其余时间零渲染）。
        # 占位 controller（时长 0）/ 中性曲线只用于构造；真实时长与退场曲线
        # 在 ``_on_auto_hide_delay`` 启动期由 motion token 解析（不构造期快照）。
        self._fade_ctrl = AnimationController(duration=0.0)
        self._fade_curved = CurvedAnimation(self._fade_ctrl, Curves.linear)
        self._fade_tween = Tween(1.0, 0.0).animate(self._fade_curved)
        self._fade_ctrl.add_listener(self._on_fade_changed)

        from ...core.events import EventType

        self.on(EventType.MOUSE_DOWN, self._on_mouse_down)
        self.on(EventType.MOUSE_UP, self._on_mouse_up)
        self.on(EventType.MOUSE_MOVE, self._on_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._on_mouse_leave)
        self.on(EventType.MOUSE_WHEEL, self._on_mouse_wheel)

    @property
    def _FADE_DURATION(self) -> float:
        """淡出时长（秒）：只读别名，按 motion token 动态解析（不构造期快照）。

        保留原类常量名的只读访问（既有测试 / 调试用）；实际动画时长在淡出启动期
        由 ``motion_duration(_FADE_DURATION_TOKEN)`` 写入 controller。
        """
        return motion_duration(self._FADE_DURATION_TOKEN)

    @property
    def fixed_size(self) -> float:
        """轨道粗细：每次读当前主题 metrics（B3-9：组件跨主题不得冻结尺寸）。"""
        return float(scrollbar_metrics()["size"])

    @property
    def radius(self) -> float:
        """轨道与滑块统一圆角：胶囊半径 = 轨道粗细 / 2（尺寸派生）。

        F-PRIM-12：此前轨道读 ``theme.border_radius_sm``、滑块读 ``fixed_size // 2``，
        同一条内两种圆角来源（自定义 ``border_radius`` 时轨道变圆、滑块不变）。
        统一为尺寸派生胶囊（antd 滚动条语义）；轨道与滑块只读这一个出口。
        """
        return self.fixed_size / 2

    @property
    def min_thumb_size(self) -> float:
        """滑块长度绝对下限：每次读当前主题 metrics（B3-9）。"""
        return float(scrollbar_metrics()["min_thumb_size"])

    @property
    def orientation(self) -> ScrollDirection:
        return self._orientation

    @orientation.setter
    def orientation(self, value: Union[ScrollDirection, str]):
        direction = self.convert_enum(value, ScrollDirection)
        if direction == ScrollDirection.BOTH:
            raise ValueError("Scrollbar 仅支持 vertical / horizontal 方向")
        if direction == self._orientation:
            return
        self._orientation = direction
        self.request_layout()

    @property
    def mode(self) -> ScrollbarMode:
        return self._mode

    @mode.setter
    def mode(self, value: Union[ScrollbarMode, str]):
        converted = self.convert_enum(value, ScrollbarMode)
        if getattr(self, "_mode", None) == converted:
            return
        self._mode = converted
        # 模式切换必须复位淡出状态：AUTO 淡出到 _opacity=0 后切回 ALWAYS /
        # THUMB_ONLY，若不复位会永久不可见（P2）。
        fade = getattr(self, "_fade_ctrl", None)
        if fade is not None:
            fade.stop()
        self._opacity = 1.0
        self._auto_visible = converted in (ScrollbarMode.ALWAYS, ScrollbarMode.THUMB_ONLY)
        if converted == ScrollbarMode.AUTO and getattr(self, "_is_mounted", False):
            self._auto_visible = True
            self._stop_auto_hide_timer()
            self._start_auto_hide_timer()
        self.request_repaint()

    def _should_show_track(self) -> bool:
        if self.mode == ScrollbarMode.NEVER or self.mode == ScrollbarMode.THUMB_ONLY:
            return False
        return self._is_visible()

    def _should_show_thumb(self) -> bool:
        if self.mode == ScrollbarMode.NEVER:
            return False
        return self._is_visible()

    def _is_visible(self) -> bool:
        if self.mode == ScrollbarMode.ALWAYS:
            return True
        if self.mode == ScrollbarMode.THUMB_ONLY:
            return True
        if self.mode == ScrollbarMode.HOVER:
            return self.hovered or self.track_hovered or self.is_dragging
        if self.mode == ScrollbarMode.AUTO:
            return self._auto_visible or self.hovered or self.track_hovered or self.is_dragging
        return False

    def _start_auto_hide_timer(self):
        if self._auto_hide_timer_id is not None or self._fade_ctrl.is_animation_active():
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None)
        if window is not None and timer_manager is not None:
            # 一次性 timer：停留 AUTO_HIDE_DELAY*60% 后启动淡出动画（停留期零渲染）
            # AUTO_HIDE_DELAY 为秒，timer_manager 收毫秒，边界处显式换算
            self._auto_hide_timer_id = timer_manager.set_timer(
                self._on_auto_hide_delay,
                int(self.AUTO_HIDE_DELAY * self._HOLD_RATIO * 1000),
            )

    def _stop_auto_hide_timer(self):
        if self._auto_hide_timer_id is not None:
            window = self.get_root_window()
            timer_manager = getattr(window, "timer_manager", None)
            if window is not None and timer_manager is not None:
                timer_manager.kill_timer(self._auto_hide_timer_id)
            self._auto_hide_timer_id = None
        self._stop_fade()

    def _stop_fade(self):
        """停止淡出动画并恢复完全不透明（滚动即恢复 / 卸载清理）。"""
        self._fade_ctrl.stop()
        self._opacity = 1.0

    def _on_auto_hide_delay(self):
        """停留结束：启动淡出动画（仅淡出期间帧循环驱动）。

        时长 / 曲线在**启动期**由 motion token 解析（``_FADE_DURATION_TOKEN`` /
        ``_FADE_CURVE_TOKEN``）；无动画环境或动效关闭（reduced / off）时立即落
        终值且不注册帧（审计 F-PRIM-11）。
        """
        self._auto_hide_timer_id = None
        if self.mode != ScrollbarMode.AUTO or not self._auto_visible:
            return
        duration = motion_duration(self._FADE_DURATION_TOKEN)
        animation_manager = animation_manager_of(self)
        if not should_animate() or duration <= 0.0 or animation_manager is None:
            # 无动画环境（测试/未挂载）/ 动效关闭：直接跳变隐藏，零动画帧。
            self._auto_visible = False
            self._opacity = 0.0
            self.request_repaint()
            return
        self._fade_curved._curve = motion_curve(self._FADE_CURVE_TOKEN)
        self._fade_ctrl.duration = duration
        self._fade_ctrl.reset()
        self._fade_ctrl.forward()
        animation_manager.register(self._fade_ctrl)

    def _on_fade_changed(self):
        """淡出动画每帧回调：更新不透明度，完成时收起滚动条。

        逐帧声明失效（AGENTS §8.8）：帧循环只驱动 WM_PAINT，分层渲染下
        干净视觉组由 should_paint_layer 跳过——不逐帧标脏则淡出冻结。
        """
        if self.mode != ScrollbarMode.AUTO:
            # 淡出期间模式切换：停止动画并恢复完全显示，避免半透明卡死
            self._fade_ctrl.stop()
            self._opacity = 1.0
            self.request_repaint()
            return
        self._opacity = self._fade_tween.value
        if not self._fade_ctrl.is_animation_active():
            self._auto_visible = False
        self.request_repaint()

    def notify_scroll_active(self):
        if self.mode == ScrollbarMode.AUTO:
            self._auto_visible = True
            self._opacity = 1.0
            # 重置倒计时：取消进行中的延迟/淡出，重新开始（滚动即恢复显示）
            self._stop_auto_hide_timer()
            self._start_auto_hide_timer()

    def on_unmount(self):
        """卸载：清理延迟 timer 并注销淡出动画。"""
        self._stop_auto_hide_timer()
        window = self.get_root_window()
        animation_manager = getattr(window, "animation_manager", None) if window else None
        if animation_manager is not None:
            animation_manager.unregister(self._fade_ctrl)
        super().on_unmount()

    def get_preferred_size(self) -> tuple:
        if self.orientation == ScrollDirection.VERTICAL:
            return (self.fixed_size, 100)
        else:
            return (100, self.fixed_size)

    def layout(self, constraints: BoxConstraints) -> tuple:
        if self.orientation == ScrollDirection.VERTICAL:
            width = min(self.fixed_size, constraints.max_width)
            height = constraints.max_height if constraints.max_height != float("inf") else 100
        else:
            width = constraints.max_width if constraints.max_width != float("inf") else 100
            height = min(self.fixed_size, constraints.max_height)

        # layout 返回值必须落在父约束内（clamp 到 min/max）
        width, height = constraints.constrain(width, height)
        self.width = int(width)
        self.height = int(height)

        self._update_thumb_rect()

        return (self.width, self.height)

    def thumb_extent(self, track_length: float) -> float:
        """滑块沿滚动轴的长度（绝对下限 / 轨道比例下限 / 内容比例三者取大）。"""
        return compute_thumb_extent(
            track_length, self.min_thumb_size, self.viewport_size, self.content_size
        )

    def _visual_thickness(self) -> float:
        """轨道 / 滑块交叉轴粗细：``fixed_size`` 与布局分配尺寸取小。

        父容器 tight 约束可能把交叉轴拉宽（如 ``SizedBox(width=12)``）或压窄；
        轨道与滑块必须同粗细且落在布局矩形内，多余空间在交叉轴居中。
        """
        if self.orientation == ScrollDirection.VERTICAL:
            allocated = float(self.width)
        else:
            allocated = float(self.height)
        return max(0.0, min(self.fixed_size, allocated))

    def _track_rect(self) -> Rect:
        """轨道视觉矩形（局部坐标）：交叉轴居中、与滑块同粗细。"""
        thickness = self._visual_thickness()
        if self.orientation == ScrollDirection.VERTICAL:
            cross = max(0.0, (float(self.width) - thickness) / 2)
            return Rect(cross, 0.0, thickness, float(self.height))
        cross = max(0.0, (float(self.height) - thickness) / 2)
        return Rect(0.0, cross, float(self.width), thickness)

    def _update_thumb_rect(self):
        if self.content_size <= 0 or self.max_scroll <= 0:
            self.thumb_rect = Rect(0, 0, 0, 0)
            return

        thickness = self._visual_thickness()
        thumb_x: float
        thumb_y: float
        if self.orientation == ScrollDirection.VERTICAL:
            track_height = self._track_length if self._track_length > 0 else self.height
            thumb_height = self.thumb_extent(track_height)

            if self.max_scroll > 0:
                scroll_ratio = self.scroll_offset / self.max_scroll
                available_track = track_height - thumb_height
                thumb_y = int(scroll_ratio * available_track)
            else:
                thumb_y = 0.0

            thumb_x = max(0.0, (float(self.width) - thickness) / 2)
            self.thumb_rect = Rect(thumb_x, thumb_y, thickness, thumb_height)
        else:
            track_width = self._track_length if self._track_length > 0 else self.width
            thumb_width = self.thumb_extent(track_width)

            if self.max_scroll > 0:
                scroll_ratio = self.scroll_offset / self.max_scroll
                available_track = track_width - thumb_width
                thumb_x = int(scroll_ratio * available_track)
            else:
                thumb_x = 0.0

            thumb_y = max(0.0, (float(self.height) - thickness) / 2)
            self.thumb_rect = Rect(thumb_x, thumb_y, thumb_width, thickness)

    def _get_thumb_color(self) -> Color:
        # antd 语义：滑块 colorFillSecondary，hover/拖拽加深为 colorFill
        tokens = resolve_component_tokens("Scrollbar")
        if self.is_dragging or self.hovered:
            if self.thumb_hover_color is not None:
                return self.thumb_hover_color
            if self.thumb_color is not None:
                return self.thumb_color
            return cast(Color, tokens["thumb_hover"])
        if self.thumb_color is not None:
            return self.thumb_color
        return cast(Color, tokens["thumb"])

    def _get_track_color(self) -> Color:
        if self.track_color is not None:
            return self.track_color
        return cast(Color, resolve_component_tokens("Scrollbar")["track"])

    def render(self, context: IGraphicsContext):
        if self.thumb_rect.width <= 0 or self.thumb_rect.height <= 0:
            return

        if not self._should_show_thumb():
            return

        opacity = self._opacity
        if self.mode == ScrollbarMode.HOVER:
            if not self.hovered and not self.track_hovered and not self.is_dragging:
                opacity = 0.0

        if opacity <= 0.0:
            return

        # 淡出走画布全局透明度（paint 的 save/restore 保证作用域）。填充 token 是
        # 低 alpha 的基色（亮色主题≈黑、暗色主题≈白），把 RGB 向背景混合会丢掉
        # alpha，先画出近不透明的基色块（黑条/白条）再逐渐变淡。
        if opacity < 1.0:
            context.set_opacity(opacity)

        thickness = self._visual_thickness()
        radius = min(self.radius, thickness / 2)

        # 轨道/滑块用局部坐标绘制
        if self._should_show_track():
            context.draw_rectangle(
                self._track_rect(),
                fill_color=self._get_track_color(),
                border_color=None,
                # 轨道与滑块同一胶囊半径来源（F-PRIM-12）
                radius=radius,
            )

        # 滑块用局部坐标：thumb_rect 已是相对滚动条原点的偏移
        thumb_render_rect = Rect(
            self.thumb_rect.x, self.thumb_rect.y, self.thumb_rect.width, self.thumb_rect.height
        )
        context.draw_rectangle(
            thumb_render_rect,
            fill_color=self._get_thumb_color(),
            border_color=None,
            # 轨道与滑块同一胶囊半径来源（F-PRIM-12）
            radius=radius,
        )

    def find_component_at(self, x: float, y: float):
        """命中区外扩到 ≥24（视觉轨道 / 滑块保持 6–8，AGENTS §18）。

        滚动条是贴边 overlay：可视区域窄，但悬停 / 拖动需要一个可用的热区；
        禁用或 NEVER 模式直接放行给内容（disabled 只禁自身交互，不吞事件）。
        """
        if not self.visible or self.disabled or self.mode == ScrollbarMode.NEVER:
            return None
        if self.width <= 0 or self.height <= 0:
            return None
        if contains_hit(expand_hit_rect(0.0, 0.0, float(self.width), float(self.height)), x, y):
            return self
        return None

    def _hit_test_thumb(self, local_x: float, local_y: float) -> bool:
        thumb = self.thumb_rect
        return contains_hit(
            expand_hit_rect(thumb.x, thumb.y, thumb.width, thumb.height), local_x, local_y
        )

    def _hit_test_track(self, local_x: float, local_y: float) -> bool:
        return contains_hit(
            expand_hit_rect(0.0, 0.0, float(self.width), float(self.height)), local_x, local_y
        )

    def _on_mouse_down(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        # disabled 只禁交互：不开始拖拽 / 不响应轨道点击（视觉仍绘制）
        if self.disabled:
            return

        if self.mode == ScrollbarMode.NEVER:
            return
        # 仅左键可拖动 / 跳转：右键按下不得开始拖拽或移动滑块
        if getattr(event.mouse, "button", "left") != "left":
            return
        if not self.is_dragging:
            # 命中判定走外扩热区（视觉 6–8、命中 ≥24），不能用布局矩形 hit_test
            if not self._hit_test_track(event.local_x, event.local_y):
                if self.track_hovered:
                    self.track_hovered = False
                    self.request_repaint()
                return

        local_x, local_y = event.local_x, event.local_y
        thumb_hit = self._hit_test_thumb(local_x, local_y)
        track_hit = self._hit_test_track(local_x, local_y)

        if thumb_hit:
            self.is_dragging = True
            window = self.get_root_window()
            if window:
                window.focus_manager.request_mouse_capture(self)
            self.drag_start_offset = self.scroll_offset
            if self.orientation == ScrollDirection.VERTICAL:
                self.drag_start_pos = local_y
            else:
                self.drag_start_pos = local_x
            event.stop_propagation()
        elif track_hit:
            self._scroll_to_position(local_x, local_y)
            event.stop_propagation()

    def _on_mouse_up(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        if self.disabled:
            # 拖拽中途被禁用（setter 已清理）；此处兜底释放残留状态
            if self.is_dragging:
                self.is_dragging = False
                window = self.get_root_window()
                if window:
                    window.focus_manager.release_mouse_capture(self)
            return

        if self.is_dragging:
            self.is_dragging = False
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)
            event.stop_propagation()

    def _on_mouse_move(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        # disabled 只禁交互：不更新 hover 高亮 / 不拖动（视觉仍按默认 token 绘制）
        if self.disabled:
            if self.hovered or self.track_hovered:
                self.hovered = False
                self.track_hovered = False
                self.request_repaint()
            return

        if self.mode == ScrollbarMode.NEVER:
            return

        local_x, local_y = event.local_x, event.local_y
        thumb_hit = self._hit_test_thumb(local_x, local_y)
        track_hit = self._hit_test_track(local_x, local_y)

        if self.is_dragging:
            if self.orientation == ScrollDirection.VERTICAL:
                track_height = self._track_length if self._track_length > 0 else self.height
                thumb_height = self.thumb_rect.height
                available_track = track_height - thumb_height

                if available_track > 0 and self.max_scroll > 0:
                    delta = local_y - self.drag_start_pos
                    scroll_ratio = delta / available_track
                    new_offset = int(self.drag_start_offset + scroll_ratio * self.max_scroll)
                    new_offset = max(0, min(new_offset, int(self.max_scroll)))

                    if new_offset != self.scroll_offset:
                        self.scroll_offset = new_offset

                    if self.on_scroll:
                        self.on_scroll(int(new_offset))
            else:
                track_width = self._track_length if self._track_length > 0 else self.width
                thumb_width = self.thumb_rect.width
                available_track = track_width - thumb_width

                if available_track > 0 and self.max_scroll > 0:
                    delta = local_x - self.drag_start_pos
                    scroll_ratio = delta / available_track
                    new_offset = int(self.drag_start_offset + scroll_ratio * self.max_scroll)
                    new_offset = max(0, min(new_offset, int(self.max_scroll)))

                    if self.on_scroll:
                        self.on_scroll(int(new_offset))

            event.stop_propagation()
        else:
            was_hovered = self.hovered
            was_track_hovered = self.track_hovered
            self.hovered = thumb_hit
            self.track_hovered = track_hit
            if was_hovered != self.hovered or was_track_hovered != self.track_hovered:
                self.request_repaint()

    def _on_mouse_leave(self, event):
        changed = False
        if self.hovered:
            self.hovered = False
            changed = True
        if self.track_hovered:
            self.track_hovered = False
            changed = True
        if changed:
            self.request_repaint()

    def _on_mouse_wheel(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        # disabled 只禁交互：不转发滚轮滚动（事件继续冒泡给父级处理）
        if self.disabled:
            return

        if self.mode == ScrollbarMode.NEVER:
            return

        mouse_data = event.mouse

        if self.max_scroll > 0:
            vertical_delta, horizontal_delta = resolve_wheel_deltas(mouse_data)
            delta = horizontal_delta if self.orientation == ScrollDirection.HORIZONTAL else vertical_delta

            if delta != 0:
                scroll_distance = int(delta / 120 * 40)
                if self.orientation == ScrollDirection.HORIZONTAL:
                    new_offset = self.scroll_offset + scroll_distance
                else:
                    new_offset = self.scroll_offset - scroll_distance
                new_offset = max(0, min(new_offset, int(self.max_scroll)))

                if new_offset != self.scroll_offset:
                    self.scroll_offset = new_offset
                    self._update_thumb_rect()
                    self.notify_scroll_active()
                    if self.on_scroll:
                        self.on_scroll(int(new_offset))
                    self.request_repaint()
                event.stop_propagation()

    def _scroll_to_position(self, x: float, y: float):
        if self.orientation == ScrollDirection.VERTICAL:
            track_height = (
                self._track_length if self._track_length > 0 else self.height
            ) - self.thumb_rect.height
            if track_height > 0:
                scroll_ratio = y / track_height
                new_offset = int(scroll_ratio * self.max_scroll)
                new_offset = max(0, min(new_offset, int(self.max_scroll)))
                if self.on_scroll:
                    self.on_scroll(int(new_offset))
        else:
            track_width = (
                self._track_length if self._track_length > 0 else self.width
            ) - self.thumb_rect.width
            if track_width > 0:
                scroll_ratio = x / track_width
                new_offset = int(scroll_ratio * self.max_scroll)
                new_offset = max(0, min(new_offset, int(self.max_scroll)))
                if self.on_scroll:
                    self.on_scroll(int(new_offset))

    def update_scroll_state(
        self,
        scroll_offset: float,
        max_scroll: float,
        viewport_size: float,
        content_size: float,
        track_length: Optional[float] = None,
    ):
        self.scroll_offset = scroll_offset
        self.max_scroll = max_scroll
        self.viewport_size = viewport_size
        self.content_size = content_size
        # 调用方未显式给出轨道长度时，按旧契约以视口尺寸为轨道长度
        self._track_length = float(track_length) if track_length is not None else float(viewport_size)

        self._update_thumb_rect()
