"""
Transform 静态变换包装器

对子组件应用 translate / rotate / scale 变换。
变换原点默认组件中心，可通过 ``origin_x`` / ``origin_y``（0..1 相对比例）指定
任意原点（如 Tooltip 气泡以箭头尖端为缩放原点）。

用法：
    Transform(dx=10, dy=20, child=box)
    Transform(rotation=45, child=icon)
    Transform(scale_x=1.5, scale_y=1.5, child=image)
    Transform(scale_x=0.8, scale_y=0.8, origin_x=0.5, origin_y=1.0, child=bubble)
"""

import math
from typing import Optional, Tuple

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import Component
from ._base import _SingleChildEffectBase


class Transform(_SingleChildEffectBase):
    """
    静态变换包装器

    对子组件应用 translate / rotate / scale 变换。
    变换原点默认为组件中心，可用 ``origin_x`` / ``origin_y`` 指定相对原点
    （0 = 左/上，1 = 右/下；越界值会被钳制）。

    用法：
        Transform(dx=10, dy=20, child=box)
        Transform(rotation=45, child=icon)
        Transform(scale_x=1.5, scale_y=1.5, child=image)
        Transform(scale_x=0.8, scale_y=0.8, origin_x=0.5, origin_y=1.0, child=bubble)
    """

    # 子树绘制期应用变换：子组件布局坐标不代表实际绘制位置，禁用子树视口剔除
    _allows_subtree_culling = False

    # ── 声明式属性（reactive_attr）──
    dx = reactive_attr(default=0.0, invalidates="repaint")
    dy = reactive_attr(default=0.0, invalidates="repaint")
    rotation = reactive_attr(default=0.0, invalidates="repaint")
    scale_x = reactive_attr(default=1.0, invalidates="repaint")
    scale_y = reactive_attr(default=1.0, invalidates="repaint")
    # 变换原点（相对比例；0.5/0.5 = 组件中心，与历史行为一致）
    origin_x = reactive_attr(default=0.5, invalidates="repaint")
    origin_y = reactive_attr(default=0.5, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        dx: float = 0.0,
        dy: float = 0.0,
        rotation: float = 0.0,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
        origin_x: float = 0.5,
        origin_y: float = 0.5,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            dx: X 轴偏移量（支持 Signal/Memo getter）
            dy: Y 轴偏移量（支持 Signal/Memo getter）
            rotation: 旋转角度（度，支持 Signal/Memo getter）
            scale_x: X 轴缩放比例（支持 Signal/Memo getter）
            scale_y: Y 轴缩放比例（支持 Signal/Memo getter）
            origin_x: 变换原点 X（相对比例 0..1，默认组件中心）
            origin_y: 变换原点 Y（相对比例 0..1，默认组件中心）
        """
        super().__init__(child=child, **kwargs)
        self.dx = dx
        self.dy = dy
        self.rotation = rotation
        self.scale_x = scale_x
        self.scale_y = scale_y
        self.origin_x = origin_x
        self.origin_y = origin_y

    # ==================== 几何 ====================

    def _origin(self) -> Tuple[float, float]:
        """变换原点（组件局部坐标）。"""
        ox = max(0.0, min(1.0, float(self.origin_x))) * self.width
        oy = max(0.0, min(1.0, float(self.origin_y))) * self.height
        return (ox, oy)

    def _transform_point(self, x: float, y: float, ox: float, oy: float) -> Tuple[float, float]:
        """正向变换一个局部点（与 render 的变换序列一致：平移 → 旋转 → 缩放）。"""
        px = x + self.dx
        py = y + self.dy
        if self.rotation != 0:
            rad = math.radians(self.rotation)
            cos_r = math.cos(rad)
            sin_r = math.sin(rad)
            dxp, dyp = px - ox, py - oy
            px = ox + dxp * cos_r - dyp * sin_r
            py = oy + dxp * sin_r + dyp * cos_r
        if self.scale_x != 1.0 or self.scale_y != 1.0:
            px = ox + (px - ox) * self.scale_x
            py = oy + (py - oy) * self.scale_y
        return (px, py)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：纯平移时为精确矩形；含旋转/缩放时返回四角变换后的包围盒。"""
        w, h = self.width, self.height
        if self.rotation == 0 and self.scale_x == 1.0 and self.scale_y == 1.0:
            return (self.dx, self.dy, w, h)
        ox, oy = self._origin()
        corners = [
            self._transform_point(0.0, 0.0, ox, oy),
            self._transform_point(w, 0.0, ox, oy),
            self._transform_point(0.0, h, ox, oy),
            self._transform_point(w, h, ox, oy),
        ]
        xs = [point[0] for point in corners]
        ys = [point[1] for point in corners]
        left, top = min(xs), min(ys)
        return (left, top, max(xs) - left, max(ys) - top)

    # ==================== 渲染 ====================

    def render(self, ctx: IGraphicsContext):
        if not self._child:
            return

        # 变换枢轴为 origin（默认组件局部中心 (w/2, h/2)，不依赖绝对窗口坐标）
        ox, oy = self._origin()

        if self.dx != 0 or self.dy != 0:
            ctx.translate(self.dx, self.dy)

        if self.rotation != 0:
            ctx.rotate(self.rotation, ox, oy)

        if self.scale_x != 1.0 or self.scale_y != 1.0:
            # 围绕原点缩放：translate(ox,oy) → scale → translate(-ox,-oy)
            ctx.translate(ox, oy)
            ctx.scale(self.scale_x, self.scale_y)
            ctx.translate(-ox, -oy)

        self._child.paint(ctx)

    # ==================== 命中 ====================

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中测试考虑渲染变换：把命中点逆变换到子组件局部坐标再递归。

        render 的变换序列为 p' = S(R(T(p)))（平移 → 旋转 → 缩放，均以 origin 为枢轴），
        此处做镜像逆变换 p = T⁻¹(R⁻¹(S⁻¹(p'))) 后再判定子组件，
        保证视觉位置与可点击区域一致。

        Args:
            x: 相对 Transform 的局部 X 坐标
            y: 相对 Transform 的局部 Y 坐标

        Returns:
            命中的子组件；未命中子组件但落在 Transform 范围内时返回自身
        """
        if not self.visible or not self.contains_point(x, y):
            return None
        if not self._child:
            return self

        ox, oy = self._origin()

        px, py = x, y

        # 1. 逆缩放（围绕原点缩放 1/sx, 1/sy）
        sx, sy = self.scale_x, self.scale_y
        if sx == 0 or sy == 0:
            # 缩放到零：子组件在视觉上不可见，仅 Transform 自身可被命中
            return self
        if sx != 1.0 or sy != 1.0:
            px = ox + (px - ox) / sx
            py = oy + (py - oy) / sy

        # 2. 逆旋转（围绕原点旋转 -rotation）
        if self.rotation != 0:
            rad = math.radians(-self.rotation)
            cos_r = math.cos(rad)
            sin_r = math.sin(rad)
            dxp, dyp = px - ox, py - oy
            px = ox + dxp * cos_r - dyp * sin_r
            py = oy + dxp * sin_r + dyp * cos_r

        # 3. 逆平移
        px -= self.dx
        py -= self.dy

        child = self._child
        result = child.find_component_at(px - child.offset_x, py - child.offset_y)
        return result or self
