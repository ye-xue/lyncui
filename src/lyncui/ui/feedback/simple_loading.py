"""
轻量级加载指示器 - 性能优化的Loading组件
"""

import math
from typing import List, Optional, Tuple

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike
from .._mask import resolve_mask_radius
from ..core import Component
from ._loading_base import _LoadingBase


class SimpleLoading(_LoadingBase):
    """
    简单加载指示器 - 呼吸效果

    优势：
    - 不需要复杂的圆弧绘制
    - 只需改变透明度/颜色
    - 渲染调用极少
    - 性能提升10倍以上

    尺寸通过 SizedBox 包裹控制（Flutter 风格）：
        SizedBox(width=16, height=16, child=SimpleLoading())

    包裹子组件（有 child 时大小由子组件决定，加载指示器呼吸动画）：
        SimpleLoading(
            child=Button(text="提交"),
            spinning=True,
        )

    """

    token_component = "SimpleLoading"

    def __init__(
        self,
        color: Optional[ColorLike] = None,
        size: Optional[int] = None,
        child: Optional[Component] = None,
        spinning: bool = True,
        overlay_opacity: Optional[float] = None,
        key=None,
    ):
        """
        Args:
            color: 圆点颜色
            size: 加载图标尺寸，None 使用主题 height_small
            child: 子组件
            spinning: 是否处于加载状态
            overlay_opacity: 加载遮罩不透明度；None（默认）使用主题 ``bg_mask`` 自带 alpha
        """
        super().__init__(
            color=color,
            size=size,
            child=child,
            spinning=spinning,
            overlay_opacity=overlay_opacity,
            key=key,
        )

        self._opacity = 1.0
        self._scale = 1.0
        self._animation_phase = 0.0
        self._animation_speed = 1.5

    def on_animation_frame(self, frame):
        if not self._animation_active:
            return

        self._animation_phase += frame.delta_time * self._animation_speed
        breath = 0.5 + 0.5 * math.sin(self._animation_phase * math.pi * 2)
        self._opacity = 0.1 + 0.9 * breath
        self._scale = 0.4 + 0.6 * breath

        # 逐帧声明失效：帧循环只驱动 WM_PAINT，不驱动分层渲染的脏标记。
        # 绘制周期内调用被 _painting 守卫挂起（仅上报渲染器），单层后端零额外开销。
        self.request_repaint()

    def render(self, context: IGraphicsContext):
        if not self.visible:
            return

        # ✅ self.color 现在直接为 Color 实例
        color = self.effective_color

        if self._child:
            self._child.paint(context)

        if self._spinning and self._child:
            overlay_rect = Rect(0, 0, self.width, self.height)
            overlay_color = self._mask_color()
            context.draw_rectangle(
                overlay_rect,
                overlay_color,
                radius=resolve_mask_radius(self._child),
            )

            display_size = self.effective_size * self._scale
            center_x = self.width / 2
            center_y = self.height / 2
            radius = display_size / 2

            fill_color = Color(color.r, color.g, color.b, int(255 * self._opacity))

            rect = Rect(center_x - radius, center_y - radius, display_size, display_size)
            context.draw_rectangle(rect, fill_color=fill_color, border_color=None, radius=display_size / 2)
        elif not self._child:
            center_x = self.width / 2
            center_y = self.height / 2
            size = min(self.width, self.height) * self._scale
            radius = size / 2

            fill_color = Color(color.r, color.g, color.b, int(255 * self._opacity))

            rect = Rect(center_x - radius, center_y - radius, size, size)
            context.draw_rectangle(rect, fill_color=fill_color, border_color=None, radius=size / 2)


class DotLoading(_LoadingBase):
    """
    点阵加载指示器 - 呼吸效果

    比SimpleLoading稍微复杂一点，但仍然比Spinner轻量很多

    尺寸通过 SizedBox 包裹控制（Flutter 风格）：
        SizedBox(width=48, height=16, child=DotLoading())

    包裹子组件（有 child 时大小由子组件决定，加载指示器呼吸动画）：
        DotLoading(
            child=Button(text="提交"),
            spinning=True,
        )

    """

    token_component = "DotLoading"

    # ── 声明式属性（reactive_attr）──
    # dot_count 保留手写 property：setter 需重建相位 / 缩放数组并校验 >= 1
    _dot_count: int
    _base_phases: List[float]
    _phases: List[float]
    _scales: List[float]

    @property
    def dot_count(self) -> int:
        """圆点数量（>= 1；运行期可调整）。"""
        return self._dot_count

    @dot_count.setter
    def dot_count(self, value: int):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"DotLoading.dot_count 必须是 >= 1 的整数，收到 {value!r}")
        if getattr(self, "_dot_count", None) == value:
            return
        self._dot_count = value
        # 相位 / 缩放数组按数量重建：否则动态调大后 on_animation_frame 越界、
        # 调小后残留旧相位；count=0 还会让 dot_size 除零。
        step = 1.0 / value
        self._base_phases = [i * step for i in range(value)]
        self._phases = [i * step for i in range(value)]
        self._scales = [1.0] * value
        self.request_layout()
        self.request_repaint()

    def __init__(
        self,
        color: Optional[ColorLike] = None,
        dot_count: int = 3,
        size: Optional[int] = None,
        child: Optional[Component] = None,
        spinning: bool = True,
        overlay_opacity: Optional[float] = None,
        key=None,
    ):
        """
        Args:
            color: 圆点颜色
            dot_count: 圆点数量
            size: 加载图标尺寸，None 使用主题 height_small
            child: 子组件
            spinning: 是否处于加载状态
            overlay_opacity: 加载遮罩不透明度；None（默认）使用主题 ``bg_mask`` 自带 alpha
        """
        super().__init__(
            color=color,
            size=size,
            child=child,
            spinning=spinning,
            overlay_opacity=overlay_opacity,
            key=key,
        )

        self._dot_count = 0
        self._base_phases = []
        self._phases = []
        self._scales = []
        self.dot_count = dot_count
        self._animation_speed = 1.0

    @property
    def dot_size(self) -> int:
        """圆点尺寸（由 effective_size 与 dot_count 派生）。"""
        return int(self.effective_size // (self.dot_count * 2))

    def _indicator_extent(self) -> Tuple[float, float]:
        """无 child 时指示器占位：宽=effective_size，高=圆点直径。"""
        return (float(self.effective_size), float(self.dot_size * 2))

    def on_animation_frame(self, frame):
        if not self._animation_active:
            return

        for i in range(self.dot_count):
            self._phases[i] += frame.delta_time * self._animation_speed
            breath = 0.5 + 0.5 * math.sin((self._phases[i] + self._base_phases[i]) * math.pi * 2)
            self._scales[i] = 0.4 + 0.6 * breath

        # 逐帧声明失效：帧循环只驱动 WM_PAINT，不驱动分层渲染的脏标记。
        # 绘制周期内调用被 _painting 守卫挂起（仅上报渲染器），单层后端零额外开销。
        self.request_repaint()

    def _draw_dots(self, context, abs_x, abs_y, area_w, area_h, color: Color):
        spacing = area_w / self.dot_count

        for i in range(self.dot_count):
            breath = 0.5 + 0.5 * math.sin((self._phases[i] + self._base_phases[i]) * math.pi * 2)
            opacity = 0.1 + 0.9 * breath

            dot_size = self.dot_size * self._scales[i]
            dot_radius = dot_size / 2

            dot_x = abs_x + i * spacing + (spacing - dot_size) / 2
            dot_y = abs_y + (area_h - dot_size) / 2

            rect = Rect(dot_x, dot_y, dot_size, dot_size)
            fill_color = Color(color.r, color.g, color.b, int(255 * opacity))

            context.draw_rectangle(rect, fill_color=fill_color, border_color=None, radius=dot_radius)

    def render(self, context: IGraphicsContext):
        if not self.visible:
            return

        # ✅ self.color 现在直接为 Color 实例
        color = self.effective_color

        if self._child:
            self._child.paint(context)

        if self._spinning and self._child:
            overlay_rect = Rect(0, 0, self.width, self.height)
            overlay_color = self._mask_color()
            context.draw_rectangle(
                overlay_rect,
                overlay_color,
                radius=resolve_mask_radius(self._child),
            )

            area_w = self.effective_size
            area_h = self.dot_size * 2
            dots_x = (self.width - area_w) / 2
            dots_y = (self.height - area_h) / 2
            self._draw_dots(context, dots_x, dots_y, area_w, area_h, color)
        elif not self._child:
            self._draw_dots(context, 0, 0, self.width, self.height, color)
