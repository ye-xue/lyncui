"""
Spin - 加载动画组件
提供可复用的旋转加载指示器（Spin）
"""

from typing import Optional, cast

from ...core import Color, Font, Rect
from ...core.animation import AnimationFrame
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from .._mask import resolve_mask_radius
from .._metrics import loading_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import Component
from ._loading_base import _LoadingBase


class Spin(_LoadingBase):
    """
    旋转加载指示器（Spin）

    这是一个轻量级的、可嵌入到其他组件中的加载动画。
    可以独立使用，也可以作为子组件添加到任何容器中。

    特性：
    - 与渲染帧同步，自动跳帧优化
    - 生命周期管理（on_mount/on_unmount）
    - 可自定义颜色
    - 由全局动画管理器统一管理
    - 支持包裹子组件，loading时显示遮罩和动画

    尺寸通过 SizedBox 包裹控制（Flutter 风格）：
        SizedBox(width=20, height=20, child=Spin())

    用法：
        # 独立使用
        Spin()

        # 包裹子组件（推荐）
        Spin(
            child=Button(text="提交", on_click=submit),
            loading=True,
            overlay_opacity=0.5   # None（默认）使用主题 bg_mask 自带 alpha
        )

    """

    # ── 声明式属性（reactive_attr）──
    line_width = reactive_attr(default=2, invalidates="repaint")
    tip = reactive_attr(default="", invalidates="layout")

    def __init__(
        self,
        color: Optional[ColorLike] = None,
        line_width: int = 2,
        size: Optional[int] = None,
        child: Optional[Component] = None,
        spinning: bool = True,
        overlay_opacity: Optional[float] = None,
        tip: str = "",
        delay: float = 0.0,
        key=None,
    ):
        """
        Args:
            color: 旋转弧线颜色，None 使用主题色
            line_width: 弧线宽度
            size: 旋转图标尺寸，None 使用默认值
            child: 子组件
            spinning: 是否处于加载状态（默认 True）
            overlay_opacity: 加载遮罩不透明度（0–1）；None（默认）表示不覆盖
                主题 ``bg_mask`` 自带 alpha（审计 F-LO-02），显式传值仍生效
            tip: 加载提示文本（显示在指示器右侧）
            delay: 延迟显示秒数（0 = 立即显示）
        """
        # 基类 __init__ 会在 super() 期间通过同名 setter 赋值 overlay_opacity
        # （AGENTS §11 唯一例外），私有字段必须先于 super() 初始化。
        self._overlay_opacity_override: Optional[float] = None
        self._overlay_opacity = 0.5
        super().__init__(
            color=color,
            size=size,
            child=child,
            spinning=spinning,
            overlay_opacity=0.5,
            key=key,
        )
        # 默认 None：不覆盖 bg_mask 自带 alpha（只显式传值才覆盖）。
        # cast 仅服务静态类型：运行期 None / Signal 由 property setter 统一处理
        # （响应式绑定必须经过包装后的 setter，不能直接调 _set_overlay_opacity）。
        self.overlay_opacity = cast(float, overlay_opacity)

        self.line_width = line_width
        self.tip = tip
        self.delay = max(0.0, float(delay))

        self._animation_frame: float = 0
        self._rotation_speed = 360.0
        self._delay_timer_id: Optional[int] = None
        self._delay_pending = False
        # 延迟期内不绘制指示器 / 遮罩（两种模式一致；有 child 时同样生效）
        self._delay_elapsed_flag = self.delay <= 0

    @property
    def effective_size(self) -> int:
        """最终生效尺寸：用户值 > ``dot_size``（>0）> ``size`` 组件 token。"""
        if self.size is not None:
            return int(self.size)
        tokens = resolve_component_tokens(self.token_component)
        if self.token_component == "Spin":
            dot = int(tokens["dot_size"])
            if dot > 0:
                return dot
        return int(tokens["size"])

    # ==================== 遮罩不透明度 ====================

    @property
    def overlay_opacity(self) -> float:
        """遮罩不透明度（有效值）。

        未显式覆盖时返回组件 token ``mask`` 自带 alpha 的等效不透明度——绘制直接使用
        token 原值，不再用固定 0.5 覆盖主题令牌。
        """
        if self._overlay_opacity_override is None:
            return float(cast(int, resolve_component_tokens(self.token_component)["mask"].a)) / 255.0
        return self._overlay_opacity_override

    @overlay_opacity.setter
    def overlay_opacity(self, value: Optional[float]):
        self._set_overlay_opacity(value)

    def _set_overlay_opacity(self, value: Optional[float]):
        """写入遮罩不透明度覆盖值（None = 使用 ``bg_mask`` 原值）。"""
        override = None if value is None else max(0.0, min(1.0, float(value)))
        if self._overlay_opacity_override == override:
            return
        self._overlay_opacity_override = override
        # 兼容既有私有字段语义：保存显式覆盖值（None 覆盖时回退历史默认 0.5）
        self._overlay_opacity = 0.5 if override is None else override
        self.request_repaint()

    def _mask_color(self) -> Color:
        """加载遮罩颜色：默认读组件 token ``mask``（``bg_mask``），显式覆盖时按其 alpha 缩放。"""
        mask = cast(Color, resolve_component_tokens(self.token_component)["mask"])
        if self._overlay_opacity_override is None:
            return mask
        alpha = max(0, min(255, int(255 * self._overlay_opacity_override)))
        return mask.with_alpha(alpha)

    def _start_animation(self):
        """按 delay 语义启动：延迟未到只挂定时器，不启动旋转、不绘制。"""
        delay = getattr(self, "delay", 0.0)
        if (
            delay > 0
            and not getattr(self, "_delay_elapsed_flag", False)
            and not getattr(self, "_delay_pending", False)
        ):
            window = self.get_root_window()
            timer_manager = getattr(window, "timer_manager", None)
            if timer_manager is not None:
                self._delay_pending = True
                self._delay_timer_id = timer_manager.set_timer(
                    self._delay_elapsed, int(delay * 1000)
                )
                self.request_layout()
                self.request_repaint()
                return
        super()._start_animation()

    def _stop_animation(self):
        self._cancel_delay()
        self._delay_elapsed_flag = getattr(self, "delay", 0.0) <= 0
        super()._stop_animation()

    def on_mount(self):
        super().on_mount()

    def on_unmount(self):
        self._cancel_delay()
        super().on_unmount()

    def _delay_elapsed(self):
        self._delay_timer_id = None
        self._delay_pending = False
        self._delay_elapsed_flag = True
        if self._spinning:
            super()._start_animation()
        self.request_layout()
        self.request_repaint()

    def _cancel_delay(self):
        if self._delay_timer_id is not None:
            window = self.get_root_window()
            timer_manager = getattr(window, "timer_manager", None)
            if timer_manager is not None:
                timer_manager.kill_timer(self._delay_timer_id)
            self._delay_timer_id = None
        self._delay_pending = False

    @property
    def animation_frame(self) -> float:
        return self._animation_frame

    def on_animation_frame(self, frame: AnimationFrame):
        if not self._animation_active:
            return
        delta_degrees = self._rotation_speed * frame.delta_time
        self._animation_frame = (self._animation_frame - delta_degrees) % 360
        # 逐帧声明失效：帧循环只驱动 WM_PAINT，不驱动分层渲染的脏标记。
        # 绘制周期内调用被 _painting 守卫挂起（仅上报渲染器），单层后端零额外开销。
        self.request_repaint()

    def _indicator_extent(self):
        base = super()._indicator_extent()
        if self.token_component == "Spin":
            content_height = float(resolve_component_tokens("Spin")["content_height"])
            if content_height > 0:
                base = (base[0], max(base[1], content_height))
        if not self.tip:
            return base
        gap = float(loading_metrics()["gap"])
        theme = theme_manager.current_theme
        # tip 排版：12/400 + line_height_sm 20（GUIDE_design §4.4，避免 12 字号贴边）
        width = base[0] + gap + len(self.tip) * (theme.font_size_sm * 0.6)
        return (width, max(base[1], float(theme.line_height_sm)))

    def _render_spinner(self, context, center_x, center_y, display_size):
        """绘制旋转弧线（几何体由 D2D 层缓存，start_angle 由平台旋转处理）"""
        half = display_size / 2
        circle_rect = Rect(center_x - half, center_y - half, display_size, display_size)
        # ✅ self.color 已是 Color 实例，无需每帧 Color.from_hex 转换
        context.draw_arc(circle_rect, self._animation_frame, 240, color=self.effective_color, width=self.line_width)

    def render(self, context: IGraphicsContext):
        if self._child:
            self._child.paint(context)

        if self._delay_pending:
            # 延迟期内保持布局占位，但不绘制静止指示器 / 遮罩
            return

        if self._spinning and self._child:
            overlay_rect = Rect(0, 0, self.width, self.height)
            overlay_color = self._mask_color()
            context.draw_rectangle(
                overlay_rect,
                overlay_color,
                radius=resolve_mask_radius(self._child),
            )

            center_x = self.width / 2
            center_y = self.height / 2
            self._render_spinner(context, center_x, center_y, self.effective_size)
        elif not self._child and self._spinning:
            display_size = min(self.height, self.width)
            center_x = display_size / 2
            center_y = self.height / 2
            self._render_spinner(context, center_x, center_y, display_size)
            if self.tip:
                theme = theme_manager.current_theme
                font_size = theme.font_size_sm
                font = Font(size=font_size, weight=theme.font_weight_normal)
                gap = float(loading_metrics()["gap"])
                # 文本槽高度取 line_height_sm（20），字形在槽内垂直居中
                text_h = float(theme.line_height_sm)
                context.draw_text(
                    self.tip,
                    Rect(display_size + gap, (self.height - text_h) / 2, self.width - display_size - gap, text_h),
                    font,
                    theme.text_secondary,
                )
