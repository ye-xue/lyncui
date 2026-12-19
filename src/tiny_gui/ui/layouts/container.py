"""
Container 布局组件
"""

from typing import List, Optional, Tuple, Union

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ContainerAlignment
from ._align import align_offset
from ._insets import deflate_constraints, inflate_size, normalize_insets

# 3/9 点对齐 → (水平系数, 垂直系数)
_ALIGN_FACTORS = {
    ContainerAlignment.TOP_LEFT: (0.0, 0.0),
    ContainerAlignment.TOP_CENTER: (0.5, 0.0),
    ContainerAlignment.TOP_RIGHT: (1.0, 0.0),
    ContainerAlignment.CENTER_LEFT: (0.0, 0.5),
    ContainerAlignment.CENTER: (0.5, 0.5),
    ContainerAlignment.CENTER_RIGHT: (1.0, 0.5),
    ContainerAlignment.BOTTOM_LEFT: (0.0, 1.0),
    ContainerAlignment.BOTTOM_CENTER: (0.5, 1.0),
    ContainerAlignment.BOTTOM_RIGHT: (1.0, 1.0),
}


class LinearGradient:
    """线性渐变

    Args:
        colors: 渐变颜色列表（Color 对象），如 [Color(255,0,0), Color(0,0,255)]，
            支持 2 个及以上颜色，中间颜色等距分布
        horizontal: True 为水平渐变，False 为竖直渐变
        angle: 渐变方向角度（度数，0=水平向右，90=竖直向下），优先于 horizontal
    """

    def __init__(
        self,
        colors: Optional[List[Color]] = None,
        horizontal: bool = True,
        angle: Optional[float] = None,
    ):
        self.colors = colors or []
        self.horizontal = horizontal
        self.angle = angle


class RadialGradient:
    """径向渐变

    Args:
        center_color: 中心颜色（Color 对象）
        outer_color: 外围颜色（Color 对象）
        center_x_ratio: 中心 X 位置比例 (0~1)
        center_y_ratio: 中心 Y 位置比例 (0~1)
    """

    def __init__(
        self,
        center_color: Optional[Color] = None,
        outer_color: Optional[Color] = None,
        center_x_ratio: float = 0.5,
        center_y_ratio: float = 0.5,
    ):
        self.center_color = center_color
        self.outer_color = outer_color
        self.center_x_ratio = center_x_ratio
        self.center_y_ratio = center_y_ratio


class Container(Component):
    """通用容器（Flutter Container）

    最常用的布局容器，整合了绘制、定位和尺寸调整功能。
    支持 constraints 额外约束和 gradient 渐变背景。

    Container 作为「表面」：``border_radius`` 默认取当前主题 ``border_radius``
    （可通过 ``effective_border_radius`` 读取最终值），显式 ``border_radius=0``
    仍为直角；``shadow`` 可选 ``light`` / ``medium`` / ``secondary`` 档主题阴影，
    默认 ``None`` 不绘制。仅当配置了 ``color`` / ``gradient`` / ``border_*`` /
    ``shadow`` 时才绘制装饰层。
    """

    # ── 声明式属性（reactive_attr）──
    # 内边距 / 外边距四边字段（构造器经 setter 写入，显式注解供 mypy 推断）
    padding_left: float
    padding_top: float
    padding_right: float
    padding_bottom: float
    margin_left: float
    margin_top: float
    margin_right: float
    margin_bottom: float
    bg_color: Optional[Color] = color_attr(default=None)
    border_color: Optional[Color] = color_attr(default=None)
    border_width = reactive_attr(default=0, invalidates="repaint")
    # 表面角色：None = 未显式指定，渲染期取主题 border_radius；显式 0 = 直角
    border_radius: Optional[int] = reactive_attr(default=None, invalidates="repaint")
    constraints: Optional[BoxConstraints] = reactive_attr(default=None, invalidates="layout")
    gradient: Optional[Union[LinearGradient, RadialGradient]] = reactive_attr(default=None, invalidates="repaint")
    # 默认不裁剪：子组件的光晕 / 焦点环 / 角标可越过容器布局矩形；需要严格裁到
    # 容器表面内时显式传 ``clip_content=True``（只裁子组件绘制，不裁自身阴影/边框）。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        padding: Union[int, Tuple[int, int, int, int]] = 0,
        margin: Union[int, Tuple[int, int, int, int]] = 0,
        color: Optional[ColorLike] = None,
        border_color: Optional[ColorLike] = None,
        border_width: int = 0,
        border_radius: Optional[int] = None,
        alignment: Union[ContainerAlignment, str, None] = None,
        constraints: Optional[BoxConstraints] = None,
        gradient: Optional[Union[LinearGradient, RadialGradient]] = None,
        shadow: Optional[str] = None,
        clip_content: bool = False,
        key=None,
        **kwargs,
    ):
        """初始化 Container。

        Args:
            child: 子组件。
            width: 固定宽度，为 None 时自适应。
            height: 固定高度，为 None 时自适应。
            padding: 内边距。传入 int 表示四边均匀，传入 tuple (left,top,right,bottom) 分别指定。
            margin: 外边距。传入 int 表示四边均匀，传入 tuple (left,top,right,bottom) 分别指定。
            color: 背景颜色（Color 对象）。
            border_color: 边框颜色（Color 对象）。
            border_width: 边框宽度。
            border_radius: 边框圆角半径；None（默认）时取当前主题 ``border_radius``，
                显式 0 为直角（具体值优先，AGENTS §17）。
            alignment: 子组件对齐方式。
            constraints: 额外的 BoxConstraints，用于限制容器尺寸。
            gradient: 渐变背景，支持 LinearGradient 和 RadialGradient。
            shadow: 可选表面阴影档位 ``light`` / ``medium`` / ``secondary``；
                默认 None 不绘制，非法档位抛 ValueError。
            clip_content: 是否裁剪子组件超出容器布局矩形的绘制，默认 False 不裁剪。
                只裁子组件（不裁容器自身的背景 / 边框 / 阴影）。
            key: 组件标识键。
            **kwargs: 其他基类参数。
        """
        super().__init__(key=key, **kwargs)
        # shadow 手写 property setter 的相等守卫读取该字段（首次赋值前初始化）
        self._shadow: Optional[str] = None
        # alignment 手写 property setter 的相等守卫读取该字段（首次赋值前初始化）
        self._alignment: Optional[ContainerAlignment] = None
        self.preferred_width = width
        self.preferred_height = height
        self.padding = padding
        self.margin = margin
        self.bg_color = color  # type: ignore[assignment]
        self.border_color = border_color  # type: ignore[assignment]
        self.border_width = border_width
        self.border_radius = border_radius
        self.alignment = self.convert_enum(alignment, ContainerAlignment) if alignment is not None else None
        self.constraints = constraints
        self.gradient = gradient
        self.shadow = shadow
        self.clip_content = bool(clip_content)

        if child:
            self.add_child(child)

    @property
    def effective_border_radius(self) -> float:
        """最终生效圆角：未显式传入（``None``）时取当前主题 ``border_radius``。

        显式 ``0`` 仍为直角（具体值优先于主题默认，AGENTS §17）；主题在渲染期
        动态读取，主题切换后无需重建组件（F-PRIM-09 / GUIDE_design §7）。
        """
        if self.border_radius is None:
            return float(theme_manager.current_theme.border_radius)
        return max(0.0, float(self.border_radius))

    @property
    def shadow(self) -> Optional[str]:
        """表面阴影档位（``light`` / ``medium`` / ``secondary``；None 不绘制）。"""
        return self._shadow

    @shadow.setter
    def shadow(self, value: Optional[str]):
        if value is not None:
            # 延迟导入：feedback 包较后导入且会反向依赖布局组件，模块级导入成环
            from ..feedback._shadow import _SHADOW_GROUPS

            if not isinstance(value, str) or value not in _SHADOW_GROUPS:
                raise ValueError(f"未知阴影档位 {value!r}，可用: {sorted(_SHADOW_GROUPS)}")
        if getattr(self, "_shadow", None) == value:
            return
        self._shadow = value
        self.request_repaint()

    @property
    def padding(self):
        return (self.padding_left, self.padding_top, self.padding_right, self.padding_bottom)

    @padding.setter
    def padding(self, value):
        insets = normalize_insets(value)
        current = (
            getattr(self, "padding_left", None),
            getattr(self, "padding_top", None),
            getattr(self, "padding_right", None),
            getattr(self, "padding_bottom", None),
        )
        if current == insets:
            return
        self.padding_left, self.padding_top, self.padding_right, self.padding_bottom = insets
        self.request_layout()

    @property
    def margin(self):
        return (self.margin_left, self.margin_top, self.margin_right, self.margin_bottom)

    @margin.setter
    def margin(self, value):
        insets = normalize_insets(value)
        current = (
            getattr(self, "margin_left", None),
            getattr(self, "margin_top", None),
            getattr(self, "margin_right", None),
            getattr(self, "margin_bottom", None),
        )
        if current == insets:
            return
        self.margin_left, self.margin_top, self.margin_right, self.margin_bottom = insets
        self.request_layout()

    @property
    def alignment(self) -> Optional[ContainerAlignment]:
        return self._alignment

    @alignment.setter
    def alignment(self, value: Union[ContainerAlignment, str, None]):
        converted = None if value is None else self.convert_enum(value, ContainerAlignment)
        # 相等守卫：重复赋同值不触发重排（F-PRIM-20）
        if converted == self._alignment:
            return
        self._alignment = converted
        self.request_layout()

    def _apply_extra_constraints(self, constraints: BoxConstraints) -> BoxConstraints:
        """应用额外约束到传入约束"""
        if self.constraints is None:
            return constraints
        # AGENTS §5：固定尺寸容器用 additional.enforce(constraints) 取交集；
        # 反写会把父约束放宽到 additional 的 min/max，冲突时突破父上限
        return self.constraints.enforce(constraints)

    def get_preferred_size(self) -> Tuple[float, float]:
        if not self._children or not self._children[0].visible:
            width = self.preferred_width or 0
            height = self.preferred_height or 0
            total_width, total_height = inflate_size(width, height, self.padding)
            return inflate_size(total_width, total_height, self.margin)

        child_w, child_h = self._children[0].get_preferred_size()

        total_width, total_height = inflate_size(child_w, child_h, self.padding)

        if self.preferred_width is not None:
            total_width = max(total_width, self.preferred_width)
        if self.preferred_height is not None:
            total_height = max(total_height, self.preferred_height)

        return inflate_size(total_width, total_height, self.margin)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 应用额外约束
        constraints = self._apply_extra_constraints(constraints)

        if not self._children or not self._children[0].visible:
            # 子组件隐藏时视为空容器：保留自身 preferred/margin/padding 尺寸
            width = self.preferred_width if self.preferred_width is not None else constraints.max_width
            height = self.preferred_height if self.preferred_height is not None else constraints.max_height
            if width == float("inf"):
                width = 0
            if height == float("inf"):
                height = 0
            self.width, self.height = constraints.constrain(width, height)
            return (self.width, self.height)

        child = self._children[0]

        margin_box = deflate_constraints(constraints, self.margin)
        content_box = deflate_constraints(margin_box, self.padding)
        content_width = content_box.max_width
        content_height = content_box.max_height

        if self.preferred_width is not None:
            content_width = min(content_width, self.preferred_width - self.padding_left - self.padding_right)
        if self.preferred_height is not None:
            content_height = min(content_height, self.preferred_height - self.padding_top - self.padding_bottom)

        # Flutter: Container 有 alignment 时给子组件 loose 约束（子组件保持自身尺寸，在容器内对齐）
        # 无 alignment 时：固定尺寸维度给 tight 约束（填满），非固定维度给 loose 约束（shrink-wrap）
        if self._alignment is not None:
            child_min_width = 0.0
            child_min_height = 0.0
        else:
            child_min_width = content_width if (content_width != float("inf") and self.preferred_width is not None) else 0.0
            child_min_height = (
                content_height if (content_height != float("inf") and self.preferred_height is not None) else 0.0
            )

        child_constraints = BoxConstraints(
            min_width=max(0, child_min_width),
            max_width=max(0, content_width),
            min_height=max(0, child_min_height),
            max_height=max(0, content_height),
        )

        child_width, child_height = child.layout(child_constraints)

        # 计算实际内容区域尺寸
        if self._alignment is not None:
            # 有 alignment：内容区域取子组件和容器的较大值
            actual_content_width = max(child_width, content_width if self.preferred_width is not None else child_width)
            actual_content_height = max(child_height, content_height if self.preferred_height is not None else child_height)
        else:
            # 无 alignment：子组件填满内容区域，内容区域尺寸即为容器内容尺寸
            if self.preferred_width is not None:
                actual_content_width = content_width
            else:
                actual_content_width = max(child_width, content_width if content_width != float("inf") else child_width)
            if self.preferred_height is not None:
                actual_content_height = content_height
            else:
                actual_content_height = child_height

        ax, ay = _ALIGN_FACTORS.get(self._alignment, (0.0, 0.0)) if self._alignment is not None else (0.0, 0.0)
        child_x = align_offset(actual_content_width, child_width, ax)
        child_y = align_offset(actual_content_height, child_height, ay)

        final_child_x = self.margin_left + self.padding_left + child_x
        final_child_y = self.margin_top + self.padding_top + child_y

        child.set_bounds_internal(final_child_x, final_child_y, child_width, child_height)

        container_width, container_height = inflate_size(actual_content_width, actual_content_height, self.padding)
        container_width, container_height = inflate_size(container_width, container_height, self.margin)

        if self.preferred_width is not None:
            container_width = self.preferred_width + self.margin_left + self.margin_right
        if self.preferred_height is not None:
            container_height = self.preferred_height + self.margin_top + self.margin_bottom

        self.width, self.height = constraints.constrain(container_width, container_height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        # 背景框起点为局部 (margin_left, margin_top)
        render_x = self.margin_left
        render_y = self.margin_top
        render_width = self.width - self.margin_left - self.margin_right
        render_height = self.height - self.margin_top - self.margin_bottom

        rect = Rect(render_x, render_y, render_width, render_height)

        # 表面阴影先于背景绘制（阴影不得覆盖表面）；圆角与表面一致，
        # 档位令牌在绘制期读取（主题切换后自动跟随）。
        if self.shadow is not None and render_width > 0 and render_height > 0:
            # 延迟导入：feedback 包会反向依赖布局组件，模块级导入成环
            from ..feedback._shadow import paint_shadow_group

            paint_shadow_group(context, rect, self.effective_border_radius, group=self.shadow)

        # 渐变背景
        if self.gradient is not None:
            if isinstance(self.gradient, LinearGradient):
                colors = self.gradient.colors
                if len(colors) >= 2:
                    context.draw_gradient_rect(
                        rect,
                        start_color=colors[0],
                        end_color=colors[-1],
                        horizontal=self.gradient.horizontal,
                        radius=self.effective_border_radius,
                        colors=colors,
                        angle=self.gradient.angle,
                    )
            elif isinstance(self.gradient, RadialGradient):
                if self.gradient.center_color and self.gradient.outer_color:
                    context.draw_radial_gradient(
                        rect,
                        center_color=self.gradient.center_color,
                        outer_color=self.gradient.outer_color,
                        center_x_ratio=self.gradient.center_x_ratio,
                        center_y_ratio=self.gradient.center_y_ratio,
                    )
        elif self.bg_color:
            context.draw_rectangle(
                rect, fill_color=self.bg_color, border_color=None, radius=self.effective_border_radius
            )

        if self.clip_content:
            context.save_clip()
            context.clip_rect(0, 0, self.width, self.height)
        try:
            for child in self._children:
                child.paint(context)
        finally:
            if self.clip_content:
                context.restore_clip()

        # 边框最后画：子组件背景不得覆盖边框（否则圆角处边线会被切断）
        if self.border_width > 0 and self.border_color:
            context.draw_rectangle(
                rect,
                fill_color=None,
                border_color=self.border_color,
                border_width=self.border_width,
                radius=self.effective_border_radius,
            )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：自身阴影外扩 ∪（不裁剪时）可见子组件绘制边界（AGENTS §18）。

        ``clip_content=False``（默认）时子组件可溢出容器布局矩形，需要并入本容器的
        脏区 / 剔除边界；``clip_content=True`` 时子组件绘制被裁到布局矩形内，只保留
        布局矩形与自身阴影。视觉外扩不扩大命中（红线 3）。
        """
        bounds: Tuple[float, float, float, float] = super().paint_bounds()
        if not self.clip_content:
            from ._overflow import children_paint_bounds

            bounds = children_paint_bounds(self._children, self.width, self.height)
        if self.shadow is None:
            return bounds
        render_width = self.width - self.margin_left - self.margin_right
        render_height = self.height - self.margin_top - self.margin_bottom
        if render_width <= 0 or render_height <= 0:
            return bounds
        # 延迟导入：feedback 包会反向依赖布局组件，模块级导入成环
        from ..feedback._shadow import shadow_group_bounds

        sx, sy, sw, sh = shadow_group_bounds(render_width, render_height, group=self.shadow)
        # 阴影围绕表面（含 margin 内缩）绘制，再与布局矩形并集取保守边界
        sx += self.margin_left
        sy += self.margin_top
        bx, by, bw, bh = bounds
        left = min(bx, sx)
        top = min(by, sy)
        right = max(bx + bw, sx + sw)
        bottom = max(by + bh, sy + sh)
        return (left, top, right - left, bottom - top)
