"""锚定浮层放置协议（OverlayPlacement / OverlaySide）

设计目标（T2.2，已实现）：

- 浮层面板参与正常 layout pass：面板尺寸由内容 + 约束决定，不再由浮层组件
  读取 root 尺寸后写死；
- 锚点位置在每次布局时重新解析，窗口 resize / 内容滚动 / DPI 变化后自然跟随；
- 翻转（flip）与夹取（clamp）规则集中在此模块，弹层组件不再各自实现。

坐标约定：全部为窗口客户区逻辑像素。``anchor_rect`` 与 ``panel_size`` 均使用
左上角 + 宽高；``resolve_overlay_position`` 返回面板左上角坐标与最终放置方向。

offset 语义：``(dx, dy)`` 是"沿放置方向的外扩距离 + 交叉轴平移"：

- ``BOTTOM``：面板在锚点下方，``dy`` 向下外扩，``dx`` 水平平移；
- ``TOP``：面板在锚点上方，``dy`` 向上外扩（正值远离锚点），``dx`` 水平平移；
- ``RIGHT``：面板在锚点右侧，``dx`` 向右外扩，``dy`` 垂直平移；
- ``LEFT``：面板在锚点左侧，``dx`` 向左外扩（正值远离锚点），``dy`` 垂直平移。

这样正 offset 在四个方向上都表示"离锚点更远"，避免上下方向语义相反。

交叉轴对齐（``cross_axis_align``）默认 ``start``（左/上边对齐，与 Select /
Menu 的等宽/级联面板语义一致）；Tooltip / Popover 等气泡类浮层使用
``center``，使面板在交叉轴居中、箭头指向锚点边中心。

锚点既可以是组件（``anchor``，每次布局重算其窗口矩形），也可以是任意窗口
坐标点（``anchor_rect_provider``，返回零尺寸矩形），后者用于 Tooltip 的
手动定位模式。
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Optional, Tuple, Union

from ..enums import OverlaySide

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查，避免运行时循环导入
    from ..core import Component

AnchorRect = Tuple[float, float, float, float]
PanelSize = Tuple[float, float]
ContainerSize = Tuple[float, float]
ResolvedPosition = Tuple[float, float, OverlaySide]

# 交叉轴对齐：沿主轴之外的另一轴，面板相对锚点的对齐方式
_CROSS_AXIS_ALIGN_ALIASES = {
    "start": "start",
    "left": "start",
    "top": "start",
    "center": "center",
    "end": "end",
    "right": "end",
    "bottom": "end",
}


def coerce_cross_axis_align(value: str) -> str:
    """把 ``start/center/end``（或 left/top 等别名）规范化为三档之一。"""
    key = str(value).strip().lower()
    if key not in _CROSS_AXIS_ALIGN_ALIASES:
        raise ValueError(
            f"Unknown cross_axis_align {value!r}, expected one of: start, center, end"
        )
    return _CROSS_AXIS_ALIGN_ALIASES[key]


def _cross_axis_shift(align: str, anchor_size: float, panel_size: float) -> float:
    if align == "center":
        return (anchor_size - panel_size) / 2.0
    if align == "end":
        return anchor_size - panel_size
    return 0.0


def _absolute_offset(component: Any) -> Tuple[float, float]:
    """沿父链累加 offset，得到窗口坐标（不依赖绝对坐标缓存）。"""
    x = 0.0
    y = 0.0
    node = component
    while node is not None:
        x += float(getattr(node, "offset_x", 0.0))
        y += float(getattr(node, "offset_y", 0.0))
        node = getattr(node, "parent", None)
    return (x, y)


def _side_space(
    side: OverlaySide,
    anchor_rect: AnchorRect,
    panel_size: PanelSize,
    container_size: ContainerSize,
    margin: float,
) -> float:
    """锚点某一侧可用的主轴空间（扣除 margin）。"""
    ax, ay, aw, ah = anchor_rect
    panel_w, panel_h = panel_size
    container_w, container_h = container_size
    if side == OverlaySide.BOTTOM:
        return container_h - (ay + ah) - margin
    if side == OverlaySide.TOP:
        return ay - margin
    if side == OverlaySide.RIGHT:
        return container_w - (ax + aw) - margin
    # LEFT
    return ax - margin


def _side_fits(
    side: OverlaySide,
    anchor_rect: AnchorRect,
    panel_size: PanelSize,
    container_size: ContainerSize,
    margin: float,
) -> bool:
    panel_w, panel_h = panel_size
    space = _side_space(side, anchor_rect, panel_size, container_size, margin)
    if side in (OverlaySide.TOP, OverlaySide.BOTTOM):
        return panel_h <= space
    return panel_w <= space


def _position_for_side(
    side: OverlaySide,
    anchor_rect: AnchorRect,
    panel_size: PanelSize,
    offset: Tuple[float, float],
    cross_axis_align: str = "start",
) -> Tuple[float, float]:
    ax, ay, aw, ah = anchor_rect
    panel_w, panel_h = panel_size
    dx, dy = offset
    if side == OverlaySide.BOTTOM:
        return (ax + _cross_axis_shift(cross_axis_align, aw, panel_w) + dx, ay + ah + dy)
    if side == OverlaySide.TOP:
        return (ax + _cross_axis_shift(cross_axis_align, aw, panel_w) + dx, ay - panel_h - dy)
    if side == OverlaySide.RIGHT:
        return (ax + aw + dx, ay + _cross_axis_shift(cross_axis_align, ah, panel_h) + dy)
    # LEFT
    return (ax - panel_w - dx, ay + _cross_axis_shift(cross_axis_align, ah, panel_h) + dy)


def resolve_overlay_position(
    *,
    anchor_rect: Optional[AnchorRect],
    panel_size: PanelSize,
    container_size: ContainerSize,
    preferred_side: Union[OverlaySide, str] = OverlaySide.BOTTOM,
    offset: Tuple[float, float] = (0.0, 0.0),
    flip: bool = True,
    clamp: bool = True,
    margin: float = 4.0,
    cross_axis_align: str = "start",
) -> ResolvedPosition:
    """解析锚定浮层的最终位置（纯函数，便于单元测试）。

    Args:
        anchor_rect: 锚点窗口矩形 ``(x, y, w, h)``；None 表示锚点不可用
            （未挂载 / 不可见），此时回退到左上角 ``(margin, margin)``。
        panel_size: 面板尺寸 ``(w, h)``。
        container_size: 窗口客户区尺寸 ``(w, h)``。
        preferred_side: 首选方向。
        offset: 见模块 docstring。
        flip: 首选方向空间不足且反向空间更大时翻转。
        clamp: 最终位置夹取到窗口内（保留 margin）。
        margin: 与窗口边缘的最小距离。
        cross_axis_align: 交叉轴对齐（``start`` / ``center`` / ``end``）。

    Returns:
        ``(x, y, resolved_side)``。
    """
    side = OverlaySide.coerce(preferred_side)
    align = coerce_cross_axis_align(cross_axis_align)
    panel_w = max(0.0, float(panel_size[0]))
    panel_h = max(0.0, float(panel_size[1]))
    container_w = max(0.0, float(container_size[0]))
    container_h = max(0.0, float(container_size[1]))
    margin = max(0.0, float(margin))
    dx = float(offset[0])
    dy = float(offset[1])

    if anchor_rect is None:
        x = margin
        y = margin
    else:
        if flip:
            opposite = side.opposite
            if not _side_fits(side, anchor_rect, (panel_w, panel_h), (container_w, container_h), margin):
                side_space = _side_space(
                    side, anchor_rect, (panel_w, panel_h), (container_w, container_h), margin
                )
                opposite_space = _side_space(
                    opposite, anchor_rect, (panel_w, panel_h), (container_w, container_h), margin
                )
                if opposite_space > side_space:
                    side = opposite
        x, y = _position_for_side(side, anchor_rect, (panel_w, panel_h), (dx, dy), align)

    if clamp:
        max_x = max(margin, container_w - panel_w - margin)
        max_y = max(margin, container_h - panel_h - margin)
        x = max(margin, min(x, max_x))
        y = max(margin, min(y, max_y))

    return (x, y, side)


def anchor_edge_point(anchor_rect: AnchorRect, side: Union[OverlaySide, str]) -> Tuple[float, float]:
    """锚点朝向面板一侧的边中点（气泡箭头尖端指向该点）。"""
    ax, ay, aw, ah = anchor_rect
    resolved = OverlaySide.coerce(side)
    if resolved == OverlaySide.TOP:
        return (ax + aw / 2.0, ay)
    if resolved == OverlaySide.BOTTOM:
        return (ax + aw / 2.0, ay + ah)
    if resolved == OverlaySide.LEFT:
        return (ax, ay + ah / 2.0)
    return (ax + aw, ay + ah / 2.0)


@dataclass(frozen=True)
class OverlayPlacement:
    """锚定浮层放置描述（挂在浮层条目元数据上，由 OverlayLayer 解析）。

    Attributes:
        anchor: 锚点组件（其窗口矩形在每次布局时重新计算）。
        preferred_side: 首选方向（``OverlaySide`` 或字符串）。
        offset: 见模块 docstring 的 offset 语义。
        match_anchor_width: 面板宽度是否与锚点等宽（受窗口可用宽度约束）。
        flip: 空间不足时是否翻转到反向。
        clamp: 是否把最终位置夹取到窗口内。
        margin: 与窗口边缘的最小距离。
        cross_axis_align: 交叉轴对齐（start / center / end）。Tooltip、Popover
            等气泡类浮层用 ``center`` 使箭头对准锚点中心。
        anchor_rect_provider: 自定义锚点矩形提供者（优先于 ``anchor``）。用于
            锚点是"窗口坐标点"而非组件的场景（如 Tooltip 手动定位）；返回
            ``None`` 表示锚点不可用。
        fixed: 自由定位条目（FloatingWindow）：由组件自行计算位置，宿主只提交
            几何；不能与 anchor / anchor_rect_provider 同用。
    """

    anchor: Optional["Component"]
    preferred_side: Union[OverlaySide, str] = OverlaySide.BOTTOM
    offset: Tuple[float, float] = (0.0, 0.0)
    match_anchor_width: bool = False
    flip: bool = True
    clamp: bool = True
    margin: float = 4.0
    cross_axis_align: str = "start"
    anchor_rect_provider: Optional[Callable[[], Optional[AnchorRect]]] = None
    fixed: bool = False

    def __post_init__(self):
        if self.fixed and (self.anchor is not None or self.anchor_rect_provider is not None):
            raise ValueError("fixed placement cannot be combined with an anchor")
        side = OverlaySide.coerce(self.preferred_side)
        try:
            dx, dy = self.offset
        except (TypeError, ValueError):
            raise ValueError("OverlayPlacement.offset must be a (dx, dy) pair")
        if float(self.margin) < 0:
            raise ValueError("OverlayPlacement.margin must be >= 0")
        object.__setattr__(self, "preferred_side", side)
        object.__setattr__(self, "offset", (float(dx), float(dy)))
        object.__setattr__(self, "margin", float(self.margin))
        object.__setattr__(self, "cross_axis_align", coerce_cross_axis_align(self.cross_axis_align))

    def anchor_rect(self) -> Optional[AnchorRect]:
        """返回锚点窗口矩形；锚点未挂载 / 不可见时返回 None。"""
        provider = self.anchor_rect_provider
        if provider is not None:
            rect = provider()
            if rect is None:
                return None
            x, y, w, h = rect
            return (float(x), float(y), float(w), float(h))
        anchor = self.anchor
        if anchor is None:
            return None
        if not getattr(anchor, "_is_mounted", False):
            return None
        if not getattr(anchor, "visible", True):
            return None
        x, y = _absolute_offset(anchor)
        return (x, y, float(anchor.width), float(anchor.height))

    def resolve(
        self,
        panel_size: PanelSize,
        container_size: ContainerSize,
    ) -> ResolvedPosition:
        """按当前锚点矩形解析面板位置。"""
        if self.fixed:
            raise RuntimeError("自由定位条目的位置由 FloatingWindow.layout 提交")
        return resolve_overlay_position(
            anchor_rect=self.anchor_rect(),
            panel_size=panel_size,
            container_size=container_size,
            preferred_side=self.preferred_side,
            offset=self.offset,
            flip=self.flip,
            clamp=self.clamp,
            margin=self.margin,
            cross_axis_align=self.cross_axis_align,
        )


__all__ = [
    "AnchorRect",
    "OverlayPlacement",
    "OverlaySide",
    "anchor_edge_point",
    "coerce_cross_axis_align",
    "resolve_overlay_position",
]
