"""数据组件空 / 加载 / 错误三态共享视图与绘制（GUIDE_design §3.4）。

Chart / Table / Transfer / Select / TreeSelect 等数据驱动组件在无数据、加载中、
加载失败时必须给出明确状态（审计 P0：F-CHART-01 / F-TB-01..03 / F-TR-01 /
F-SEL-01）。本模块是这些组件共用的唯一三态实现，避免每个组件自定义一套文案、
字阶、图标与几何：

- ``create_empty_view``：空态视图（``Empty``）——说明「为什么空」，可选下一步操作；
- ``create_loading_view``：加载态（``Spin`` 居中，保持容器尺寸，不产生布局跳动）；
- ``create_error_view``：错误态（``Alert`` + 重试按钮，错误不只靠颜色表达）；
- ``draw_empty_state``：绘制型空态（自绘面板用），与 ``Empty`` 同一字阶 / 色板 /
  图形几何。

统一空态图形是 ``EMPTY_GRAPHIC`` 哨兵：``Empty`` 组件与 ``draw_empty_state``
都调用 ``draw_empty_graphic`` 绘制同一矢量插画（主题可染色的「空盒子」），
不再是 Emoji 文本（F-DA-27 / 审计附录 D「空态通道统一」）。需要文本图标时
显式传 ``EMPTY_IMAGE`` 或任意字符串。

视觉值只读当前主题 token 与 ``empty_metrics()``（AGENTS §6 / §17），禁止硬编码
颜色 / 字号 / 间距。
"""

from typing import TYPE_CHECKING, Optional, Union

from ..core.graphics import Font, Rect
from ._metrics import empty_metrics, resolve_component_tokens
from .core import Component

if TYPE_CHECKING:
    from ..platform.rendering import IGraphicsContext

#: 默认空态主文案（对齐 antd emptyText）
EMPTY_DESCRIPTION = "暂无数据"

#: 默认空态「下一步」说明（§3.4：空态要说明原因 + 邀请下一步，不能只有一句文案）
EMPTY_DETAILS = "可尝试调整筛选条件，或稍后重试"

#: 显式文本图形的 emoji 常量（默认 *不再* 使用；保留给需要文本图标的调用方）。
#: 默认空态图形请用 ``EMPTY_GRAPHIC``（矢量插画，可主题染色、跨平台一致）。
EMPTY_IMAGE = "📭"

#: 共享矢量插画相对图标边长的比例（盒体 / 盒口横线 / 顶部圆点）。
#: ``Empty`` 组件与 ``draw_empty_state`` 共用这一套几何，避免两处实现漂移。
_GRAPHIC_BOX_RATIO_X = 0.14
_GRAPHIC_BOX_RATIO_Y = 0.22
_GRAPHIC_BOX_RATIO_W = 0.72
_GRAPHIC_BOX_RATIO_H = 0.56
_GRAPHIC_LINE_RATIO_X = 0.24
_GRAPHIC_LINE_RATIO_Y = 0.56
_GRAPHIC_LINE_RATIO_W = 0.52
_GRAPHIC_LINE_RATIO_H = 0.05
_GRAPHIC_DOT_RATIO = 0.10
_GRAPHIC_DOT_RATIO_Y = 0.10


class _EmptyGraphicMarker:
    """哨兵：使用共享矢量空态插画（而非文本图标）。"""

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - 仅调试展示
        return "EMPTY_GRAPHIC"


#: 空态图形哨兵：``Empty(image=EMPTY_GRAPHIC)`` / ``draw_empty_state(image=...)``
#: 绘制共享矢量插画；``None`` 不绘制图形；字符串按文本图标绘制。
EMPTY_GRAPHIC = _EmptyGraphicMarker()

#: 空态图形参数的完整取值域：共享矢量插画 / 文本图标 / 不绘制。
EmptyGraphicSpec = Union[str, _EmptyGraphicMarker, None]

#: 组件型空态的完整图形取值域（额外允许直接挂一个自定义 ``Component``）。
EmptyImageSpec = Union[EmptyGraphicSpec, Component]


def draw_empty_graphic(context: "IGraphicsContext", rect: Rect) -> None:
    """在 ``rect`` 内居中绘制共享矢量空态插画（盒体 + 盒口横线 + 顶部圆点）。

    所有颜色与圆角在绘制期读取当前主题；几何按 ``rect`` 短边等比缩放，
    因此同一个函数既服务 ``Empty`` 组件（``rect`` = 布局矩形），也服务自绘
    面板（``rect`` = ``empty_metrics()["icon_size"]`` 见方的区域）。

    Args:
        context: 图形上下文。
        rect: 插画可用区域（局部坐标）；短边 <= 0 时不绘制。
    """
    theme = resolve_component_tokens("Empty")
    side = min(float(rect.width), float(rect.height))
    if side <= 0:
        return
    left = rect.x + (rect.width - side) / 2.0
    top = rect.y + (rect.height - side) / 2.0
    # 盒体：主题填充 + 次级边框（信息层级：图形弱于标题 / 说明）
    context.draw_rectangle(
        Rect(
            left + side * _GRAPHIC_BOX_RATIO_X,
            top + side * _GRAPHIC_BOX_RATIO_Y,
            side * _GRAPHIC_BOX_RATIO_W,
            side * _GRAPHIC_BOX_RATIO_H,
        ),
        fill_color=theme["bg"],
        border_color=theme["border"],
        border_width=float(theme["border_width"]),
        radius=float(theme["graphic_radius"]),
    )
    # 盒口横线（text_quaternary 描边语义）
    line_h = max(1.0, side * _GRAPHIC_LINE_RATIO_H)
    context.draw_rectangle(
        Rect(
            left + side * _GRAPHIC_LINE_RATIO_X,
            top + side * _GRAPHIC_LINE_RATIO_Y,
            side * _GRAPHIC_LINE_RATIO_W,
            line_h,
        ),
        fill_color=theme["graphic"],
        border_color=None,
        radius=line_h / 2,
    )
    # 顶部小圆点（装饰，可主题染色）
    dot = max(2.0, side * _GRAPHIC_DOT_RATIO)
    context.draw_ellipse(
        Rect(left + (side - dot) / 2.0, top + side * _GRAPHIC_DOT_RATIO_Y, dot, dot),
        fill_color=theme["graphic"],
    )


def create_empty_view(
    description: str = EMPTY_DESCRIPTION,
    details: Optional[str] = EMPTY_DETAILS,
    image: EmptyImageSpec = EMPTY_GRAPHIC,
    extra: Optional[Component] = None,
) -> Component:
    """创建标准空态视图（``Empty`` 的统一构造出口）。

    Args:
        description: 主文案（「为什么空」）。
        details: 次级说明（默认给下一步引导；显式 ``None`` 可关闭）。
        image: 图形——``EMPTY_GRAPHIC``（默认，共享矢量插画）/ 字符串（文本图标）/
            None（不绘制图形）。
        extra: 下一步操作组件（如「新建」「刷新」按钮）。

    Returns:
        可直接挂到组件树上的 ``Empty`` 实例。
    """
    from .display.empty import Empty

    children = [extra] if extra is not None else None
    return Empty(description=description, details=details, image=image, children=children)


def create_loading_view(tip: str = "", size: Optional[int] = None) -> Component:
    """创建加载态视图：``Spin`` 在可用区域内居中，保持容器尺寸稳定。

    Args:
        tip: 加载提示文本（空串只有指示器）。
        size: 指示器尺寸；None 使用 ``loading_metrics()`` 默认值。
    """
    from .feedback.loading import Spin
    from .layouts.center import Center

    return Center(child=Spin(size=size, tip=tip))


def create_error_view(
    title: str,
    description: str = "",
    on_retry: Optional[object] = None,
    retry_text: str = "重试",
) -> Component:
    """创建错误态视图：``Alert``（错误语义色 + 图标通道）+ 可选重试按钮。

    Args:
        title: 错误主文案（发生了什么）。
        description: 错误说明（为什么 / 下一步），可为空。
        on_retry: 重试回调（便捷事件回调接收原生 ``Event``）；None 不显示重试按钮。
        retry_text: 重试按钮文案。
    """
    from .display.button import Button
    from .feedback.alert import Alert
    from .layouts.center import Center

    action: Optional[Component] = None
    if on_retry is not None:
        action = Button(text=retry_text, on_click=on_retry)  # type: ignore[arg-type]
    alert = Alert(title=title, description=description, type="error", action=action)
    return Center(child=alert)


def draw_empty_state(
    context: "IGraphicsContext",
    rect: Rect,
    description: str = EMPTY_DESCRIPTION,
    details: Optional[str] = None,
    image: EmptyGraphicSpec = EMPTY_GRAPHIC,
) -> None:
    """在给定矩形内居中绘制标准空态（自绘面板用）。

    与 ``Empty`` 使用同一套视觉：图形（共享矢量插画或文本图标）、
    主文案 ``font_size_lg`` / ``text_secondary``、次级说明 ``font_size_sm`` /
    ``text_tertiary``，间距取主题 ``spacing_xs``。调用方负责裁剪（该方法不改变
    裁剪栈）。

    Args:
        context: 图形上下文。
        rect: 可用区域（局部坐标）。
        description: 主文案。
        details: 次级说明（None 不绘制）。
        image: 图形——``EMPTY_GRAPHIC``（默认，共享矢量插画）/ 字符串（文本图标）/
            None（不绘制图形）。
    """
    tokens = resolve_component_tokens("Empty")
    gap = float(tokens["gap"])
    icon_size = float(empty_metrics()["icon_size"])
    description_font = Font(
        size=int(tokens["description_font_size"]), weight=int(tokens["description_weight"])
    )
    details_font = Font(
        size=int(tokens["details_font_size"]), weight=int(tokens["details_weight"])
    )

    desc_w, desc_h = context.measure_text(description, description_font)
    details_w, details_h = context.measure_text(details, details_font) if details else (0.0, 0.0)

    icon_font: Optional[Font] = None
    icon_w = icon_h = 0.0
    if image is EMPTY_GRAPHIC:
        icon_w = icon_h = icon_size
    elif isinstance(image, str) and image:
        icon_font = Font(size=int(icon_size), weight=int(tokens["details_weight"]))
        icon_w, icon_h = context.measure_text(image, icon_font)

    has_image = icon_font is not None or image is EMPTY_GRAPHIC
    total_h = (icon_h + gap if has_image else 0.0) + desc_h
    if details:
        total_h += gap + details_h

    center_x = rect.x + rect.width / 2.0
    y = rect.y + max(0.0, (rect.height - total_h) / 2.0)

    if image is EMPTY_GRAPHIC:
        draw_empty_graphic(context, Rect(center_x - icon_w / 2.0, y, icon_w, icon_h))
        y += icon_h + gap
    elif icon_font is not None:
        assert isinstance(image, str)
        context.draw_text(
            image,
            Rect(center_x - icon_w / 2.0, y, icon_w, icon_h),
            icon_font,
            tokens["graphic"],
        )
        y += icon_h + gap

    context.draw_text(
        description,
        Rect(center_x - desc_w / 2.0, y, desc_w, desc_h),
        description_font,
        tokens["description"],
    )
    y += desc_h

    if details:
        y += gap
        context.draw_text(
            details,
            Rect(center_x - details_w / 2.0, y, details_w, details_h),
            details_font,
            tokens["details"],
        )


__all__ = [
    "EMPTY_DESCRIPTION",
    "EMPTY_DETAILS",
    "EMPTY_GRAPHIC",
    "EMPTY_IMAGE",
    "EmptyGraphicSpec",
    "EmptyImageSpec",
    "create_empty_view",
    "create_loading_view",
    "create_error_view",
    "draw_empty_graphic",
    "draw_empty_state",
]
