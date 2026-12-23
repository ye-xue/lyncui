"""
Progress 进度条组件
操作进度反馈，支持线性和环形两种模式
"""

from typing import Callable, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from .._metrics import progress_info_font_size, progress_metrics, resolve_component_tokens
from .._semantic_colors import resolve_color
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, ProgressStatus, ProgressType
from ..motion import animation_manager_of, motion_duration, should_animate_status

_INDICATOR_RATIO = 0.3  # 不确定进度指示块占轨道宽度的比例


class Progress(Component):
    """
    进度条组件

    特性：
    - 支持线性进度条（默认）
    - 支持环形进度条
    - 支持仪表盘（dashboard，缺口圆环）
    - 支持不确定进度（动画）
    - 支持自定义颜色
    - 支持 format 自定义文案

    用法：
        progress = Progress(percent=60)
        progress = Progress(percent=80, type="circle")
        progress = Progress(percent=75, type="dashboard", format=lambda p: f"{p:.1f}%")
        progress = Progress(indeterminate=True)
    """

    # ── 声明式属性（reactive_attr）──
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    type = reactive_attr(default=ProgressType.LINE, invalidates="layout", enum=ProgressType)
    show_info = reactive_attr(default=True, invalidates="layout")
    stroke_color: Optional[Color] = color_attr(default=None)
    rail_color: Optional[Color] = color_attr(default=None)
    stroke_width: Optional[int] = reactive_attr(default=None, invalidates="repaint")
    bar_height: Optional[int] = reactive_attr(default=None, invalidates="layout")
    circle_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    # 字号参与首选尺寸 / 布局（F-DA-21）：运行期改 font_size 必须重排，仅重绘会残留旧尺寸
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    status = reactive_attr(default=ProgressStatus.NORMAL, invalidates="repaint", enum=ProgressStatus)

    # percent/indeterminate/format 保留手写 property：
    # percent 钳制 0~100；圆形不确定组合明确拒绝；format 需要可调用校验
    _percent: float
    _indeterminate: bool
    _format: Optional[Callable[[float], str]]

    @property
    def format(self) -> Optional[Callable[[float], str]]:
        """自定义文案回调 ``fn(percent) -> str``（None 使用默认百分比）。"""
        return self._format

    @format.setter
    def format(self, value: Optional[Callable[[float], str]]):
        if value is not None and not callable(value):
            raise ValueError(f"Progress.format 只接受可调用对象或 None，收到 {type(value).__name__}")
        self._format = value
        self.request_repaint()

    @property
    def percent(self) -> float:
        """进度百分比（0–100，AntD 语义；默认 0）。"""
        return self._percent

    @percent.setter
    def percent(self, val: float):
        converted = max(0.0, min(100.0, float(val)))
        if self._percent == converted:
            return
        self._percent = converted
        self._start_percent_animation()
        self.request_repaint()

    @property
    def indeterminate(self) -> bool:
        """线性不确定进度（原生扩展；不支持环形）。"""
        return self._indeterminate

    @indeterminate.setter
    def indeterminate(self, value: bool):
        value = bool(value)
        if value and self.type in (ProgressType.CIRCLE, ProgressType.DASHBOARD):
            raise ValueError("Progress 不支持环形/仪表盘与 indeterminate=True 的组合")
        if self._indeterminate == value:
            return
        self._indeterminate = value
        # 不确定态不绘制确定进度：切换瞬间直接落位，避免退出循环后残留中间值
        self._snap_percent()
        if self._is_mounted:
            self._start_animation() if value else self._stop_animation()
        self.request_repaint()

    def __init__(
        self,
        percent: float = 0,
        type: Union[ProgressType, str] = ProgressType.LINE,
        indeterminate: bool = False,
        show_info: bool = True,
        stroke_color: Optional[ColorLike] = None,
        rail_color: Optional[ColorLike] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        stroke_width: Optional[int] = None,
        bar_height: Optional[int] = None,
        circle_size: Optional[int] = None,
        font_size: Optional[int] = None,
        status: Union[ProgressStatus, str] = ProgressStatus.NORMAL,
        format: Optional[Callable[[float], str]] = None,
        **kwargs,
    ):
        """
        Args:
            percent: 进度百分比（0–100）
            type: 形态（line/circle/dashboard）
            indeterminate: 是否为不确定进度模式（仅线性；环形/仪表盘不支持）
            show_info: 是否显示进度文案
            stroke_color: 进度条颜色（None 时使用主题主色）
            rail_color: 轨道颜色（None 时使用主题 fill_secondary）
            stroke_width: 环形/Dashboard 的线条宽度（None 自动计算）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），决定条高/环形尺寸的默认值
            bar_height: 线性进度条高度（None 使用 size 档位默认值）
            circle_size: 环形/Dashboard 尺寸（None 使用 size 档位默认值）
            font_size: 百分比文字字体大小（None 使用 size 档位默认值）
            status: 进度状态（normal / success / exception）
            format: 自定义文案 ``fn(percent) -> str``（None 显示 ``{percent}%``）
        """
        super().__init__(**kwargs)

        self._percent = 0.0
        self._indeterminate = False
        self._format = None
        # 确定态 percent 绘制期过渡（antd Progress 条宽/描边 0.3s easeInOutCirc）：
        # 渲染读 _display_percent，动画帧只 request_repaint（禁止逐帧布局）。
        self._display_percent = 0.0
        self._percent_tween: Optional[Tween] = None
        self._percent_ctrl = AnimationController(0.0)
        self._percent_curved = CurvedAnimation(self._percent_ctrl, Curves.ease_in_out_circ)
        self._percent_ctrl.add_listener(self._on_percent_frame)
        self.type = self.convert_enum(type, ProgressType)
        self.percent = percent
        self.indeterminate = indeterminate
        self.show_info = show_info
        self.stroke_color = stroke_color  # type: ignore[assignment]
        self.rail_color = rail_color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize)
        self.stroke_width = stroke_width
        self.bar_height = bar_height
        self.circle_size = circle_size
        self.font_size = font_size
        self.status = self.convert_enum(status, ProgressStatus)
        self.format = format
        self._anim_offset = 0.0
        self._animation_active = False

    @property
    def effective_color(self) -> Color:
        """最终生效的进度条颜色（用户值 > status > 主题主色）。"""
        if self.stroke_color is not None:
            return resolve_color(self.stroke_color, default_token="primary")
        if self.status is ProgressStatus.SUCCESS:
            return theme_manager.current_theme.success
        if self.status is ProgressStatus.EXCEPTION:
            return theme_manager.current_theme.error
        return cast(Color, resolve_component_tokens("Progress", self.size)["bg"])

    @property
    def effective_track_color(self) -> Color:
        """最终生效的轨道颜色（用户值优先于组件 token ``remaining``，antd 语义为 fill 系列）。"""
        if self.rail_color is not None:
            return self.rail_color
        return cast(Color, resolve_component_tokens("Progress", self.size)["remaining"])

    @property
    def effective_bar_height(self) -> int:
        """最终生效的线性进度条高度（用户值优先于 size 档位默认值）。"""
        if self.bar_height is not None:
            return int(self.bar_height)
        return progress_metrics(self.size)["bar_height"]

    @property
    def effective_circle_size(self) -> int:
        """最终生效的环形进度条尺寸（用户值优先于 size 档位默认值）。"""
        if self.circle_size is not None:
            return int(self.circle_size)
        return progress_metrics(self.size)["circle_size"]

    @property
    def effective_info_font_size(self) -> int:
        """环形 / 仪表盘信息字号：显式值优先，否则按圆环尺寸派生并夹到字阶 token。

        antd 环内百分比随半径放大，但必须落在 10/12/14/16/18/24 字阶内；
        ``size // 5`` 在 160 大档会得到 32，既超 24 上限也不是字阶值
        （GUIDE_design §2.2 P2）。派生规则统一在 ``_metrics.progress_info_font_size``。
        """
        if self.font_size is not None:
            return int(self.font_size)
        token_font = int(resolve_component_tokens("Progress", self.size)["circle_text_font_size"])
        if token_font > 0:
            return token_font
        return progress_info_font_size(self.effective_circle_size)

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于默认值）。"""
        if self.font_size is not None:
            return self.font_size
        return theme_manager.current_theme.font_size_base

    def mount(self):
        super().mount()
        if self.indeterminate:
            self._start_animation()

    def on_unmount(self):
        self._stop_animation()
        self._stop_percent_tween()
        super().on_unmount()

    def _start_animation(self):
        window = self.get_root_window()
        animation_manager = getattr(window, "animation_manager", None)
        if not should_animate_status():
            # 动效完全关闭（off 档位）：不确定态显示**静态指示块**，不注册帧循环
            # （零渲染帧 / 省电）；恢复 full 不自动补播。同时清掉旧注册关系，
            # 避免 _animation_active 假阳性（F-DA-22）。
            # reduced 档位仍保留循环：不确定态进度是状态反馈，非装饰动效
            # （对齐 antd v6 Progress 未接入 genNoMotionStyle）。
            self._animation_active = False
            return
        if window is not None and animation_manager is not None:
            self._animation_active = True
            animation_manager.register(self)

    def _stop_animation(self):
        if self._animation_active:
            self._animation_active = False
            window = self.get_root_window()
            animation_manager = getattr(window, "animation_manager", None)
            if window is not None and animation_manager is not None:
                animation_manager.unregister(self)

    def stop(self) -> None:
        """``AnimationManager.finish_all()`` 兜底（运行时切 reduced / off）。

        立即停止不确定进度循环并退役注册关系，终值落位为静态指示块；
        ``_animation_active`` 复位，避免切档后仍为假阳性。
        """
        self._stop_animation()
        self._snap_percent()
        self.request_repaint()

    # ==================== 确定态 percent 过渡（绘制期） ====================

    def _start_percent_animation(self) -> None:
        """percent 变化时启动绘制期过渡。

        未挂载 / 无 ``animation_manager`` / 动效关闭（时长 0）时直接落终值；
        动画只改 ``_display_percent`` 并逐帧 ``request_repaint()``，绝不触发布局。
        """
        if self._indeterminate:
            self._snap_percent()
            return
        target = self._percent
        manager = animation_manager_of(self)
        # antd motionDurationSlow：确定态条宽/描边过渡 0.3s（theme.duration_slow）
        duration = motion_duration("slow")
        if manager is None or duration <= 0.0 or target == self._display_percent:
            self._snap_percent()
            return
        self._percent_tween = Tween(self._display_percent, target)
        self._percent_ctrl.duration = duration
        self._percent_ctrl.reset()
        self._percent_ctrl.forward()
        manager.register(self._percent_ctrl)

    def _snap_percent(self) -> None:
        """直接落终值（首帧 / 动效关闭 / 不确定态）。"""
        self._stop_percent_tween()
        self._display_percent = self._percent

    def _stop_percent_tween(self) -> None:
        if self._percent_tween is None:
            return
        self._percent_tween = None
        self._percent_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self._percent_ctrl)

    def _on_percent_frame(self) -> None:
        """controller listener：按曲线进度求值并逐帧失效（AGENTS §8.5）。"""
        tween = self._percent_tween
        if tween is None:
            return
        if self._percent_ctrl.is_animation_active():
            self._display_percent = float(tween.lerp(self._percent_curved.value))
        else:
            self._display_percent = self._percent
            self._percent_tween = None
        self.request_repaint()

    def on_animation_frame(self, frame):
        if not self._animation_active:
            return
        self._anim_offset += frame.delta_time * 100
        # 按完整循环长度回绕，避免旧的固定阈值在宽进度条上造成周期内跳变
        span = self._track_width * (1 + _INDICATOR_RATIO)
        if span > 0:
            self._anim_offset %= span
        # 逐帧声明失效：帧循环只驱动 WM_PAINT，不驱动分层渲染的脏标记。
        # 绘制周期内调用被 _painting 守卫挂起（仅上报渲染器），单层后端零额外开销。
        self.request_repaint()

    def is_animation_active(self) -> bool:
        # 不得混入 visible：分层渲染下 AnimationManager 会剪除 is_animation_active()
        # 为假的项，隐藏一帧就会被注销，再显示后永久冻结（P1）。可见性交给
        # is_animation_paused（暂停但不注销，恢复后从当前进度续播）。
        return self._animation_active

    def is_animation_paused(self) -> bool:
        """不可见时暂停推进（保留注册关系，无需重新注册即可续播）。"""
        return not self.visible

    @property
    def _info_width(self) -> float:
        """线性进度右侧文案占用的宽度（含间距）；不显示时为 0。"""
        if not self.show_info or self.indeterminate:
            return 0.0
        if self.type in (ProgressType.CIRCLE, ProgressType.DASHBOARD):
            return 0.0
        gap = progress_metrics(self.size)["info_gap"]
        return float(estimate_text_width(self._info_text(), self.effective_font_size) + gap)

    @property
    def _track_width(self) -> float:
        """轨道可用宽度：首选宽度已为右侧文案预留（P1，禁止画到布局矩形外）。"""
        return max(1.0, self.width - self._info_width)

    def get_preferred_size(self) -> Tuple[float, float]:
        if self.type in (ProgressType.CIRCLE, ProgressType.DASHBOARD):
            s = self.effective_circle_size
            return (s, s)
        else:
            w = 200 + self._info_width
            h = self.effective_bar_height
            if self.show_info:
                h = max(h, self.effective_font_size + progress_metrics(self.size)["info_pad"])
            return (w, h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self.type is ProgressType.CIRCLE:
            self._render_circle(context)
        elif self.type is ProgressType.DASHBOARD:
            self._render_dashboard(context)
        else:
            self._render_bar(context)

    def _info_text(self) -> str:
        if self._format is not None:
            return str(self._format(self.percent))
        return f"{self.percent:.0f}%"

    def _render_bar(self, context: IGraphicsContext):
        bar_h = self.effective_bar_height
        # 局部坐标：原点 (0,0) 已由 render() 的 translate 应用
        bar_y = (self.height - bar_h) / 2
        bar_width = self._track_width

        track_rect = Rect(0, bar_y, bar_width, bar_h)
        r = bar_h / 2
        context.draw_rectangle(
            track_rect,
            fill_color=self.effective_track_color,
            border_color=None,
            radius=r,
        )

        if self.indeterminate:
            indicator_w = bar_width * _INDICATOR_RATIO
            span = bar_width + indicator_w
            offset = (self._anim_offset % span) - indicator_w if span > 0 else -indicator_w
            # 指示块夹取到轨道内：越过端点的部分按轨道胶囊端头裁圆，
            # 直接画到组件边界外会被脏区/窗口裁剪成直角
            x0 = max(0.0, offset)
            x1 = min(bar_width, offset + indicator_w)
            if x1 > x0:
                context.draw_rectangle(
                    Rect(x0, bar_y, x1 - x0, bar_h),
                    fill_color=self.effective_color,
                    border_color=None,
                    radius=min(r, (x1 - x0) / 2),
                )
        else:
            # 绘制期过渡值：条宽按插值 percent 计算（动画帧不触发布局）
            pct = self._display_percent / 100
            fill_width = max(0, bar_width * pct)
            if fill_width > 0:
                fill_rect = Rect(0, bar_y, fill_width, bar_h)
                context.draw_rectangle(
                    fill_rect,
                    fill_color=self.effective_color,
                    border_color=None,
                    radius=r,
                )

        if self.show_info and not self.indeterminate:
            pct_text = self._info_text()
            font = Font(size=self.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
            text_color = resolve_component_tokens("Progress", self.size)["text"]

            tw, th = (
                context.measure_text(pct_text, font)
                if hasattr(context, "measure_text")
                else (len(pct_text) * 8, self.effective_font_size)
            )
            gap = progress_metrics(self.size)["info_gap"]
            text_x = self._track_width + gap
            text_y = (self.height - th) / 2
            # 文案已由首选宽度预留；实测算量略大于估算时左移贴齐右边界，
            # 紧约束下放不下时宁可不画，也不越界压邻组件。
            if text_x + tw > self.width:
                text_x = max(0.0, self.width - tw)
            if tw <= self.width:
                text_rect = Rect(text_x, text_y, tw, th)
                context.draw_text(pct_text, text_rect, font, text_color)

    def _render_circle(self, context: IGraphicsContext):
        size = self.effective_circle_size
        # antd：strokeWidth = max(3 / width × 100, 6) ⇒ 约 width×0.06，下限 6
        stroke = self.stroke_width or max(6, round(size * 0.06))
        # 局部坐标：圆心即 (size/2, size/2)
        cx = size / 2
        cy = size / 2
        radius = (size - stroke) / 2

        track_rect = Rect(0, 0, size, size)
        context.draw_ellipse(
            track_rect,
            fill_color=self.effective_track_color,
        )

        if not self.indeterminate:
            # 绘制期过渡值：弧长按插值 percent 计算
            pct = self._display_percent / 100
            start_angle = -90
            sweep_angle = 360 * pct

            arc_rect = Rect(cx - radius, cy - radius, radius * 2, radius * 2)
            context.draw_arc(
                arc_rect,
                start_angle,
                sweep_angle,
                self.effective_color,
                stroke,
            )

        if self.show_info and not self.indeterminate:
            pct_text = self._info_text()
            font_size = self.effective_info_font_size
            font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_strong)
            text_color = resolve_component_tokens("Progress", self.size)["text"]

            tw, th = (
                context.measure_text(pct_text, font)
                if hasattr(context, "measure_text")
                else (len(pct_text) * 8, font_size)
            )
            text_x = cx - tw / 2
            text_y = cy - th / 2
            text_rect = Rect(text_x, text_y, tw, th)
            context.draw_text(pct_text, text_rect, font, text_color)

    def _render_dashboard(self, context: IGraphicsContext):
        """仪表盘（缺口圆环）：底部留 90° 缺口，进度从 135° 顺时针推进。"""
        size = self.effective_circle_size
        # antd：strokeWidth = max(3 / width × 100, 6) ⇒ 约 width×0.06，下限 6
        stroke = self.stroke_width or max(6, round(size * 0.06))
        cx = size / 2
        cy = size / 2
        radius = (size - stroke) / 2
        arc_rect = Rect(cx - radius, cy - radius, radius * 2, radius * 2)

        context.draw_arc(arc_rect, 135, 270, self.effective_track_color, stroke)
        if not self.indeterminate and self._display_percent > 0:
            context.draw_arc(
                arc_rect,
                135,
                270 * self._display_percent / 100,
                self.effective_color,
                stroke,
            )

        if self.show_info and not self.indeterminate:
            pct_text = self._info_text()
            font_size = self.effective_info_font_size
            font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_strong)
            text_color = resolve_component_tokens("Progress", self.size)["text"]
            tw, th = (
                context.measure_text(pct_text, font)
                if hasattr(context, "measure_text")
                else (len(pct_text) * 8, font_size)
            )
            text_rect = Rect(cx - tw / 2, cy - th / 2, tw, th)
            context.draw_text(pct_text, text_rect, font, text_color)
