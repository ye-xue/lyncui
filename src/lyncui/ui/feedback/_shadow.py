"""浮层圆角软阴影。

阴影由 8 层同心圆角矩形叠出（避免径向渐变在宽扁卡片边缘形成硬色带）。逐帧
重建这 8 个圆角几何并填充是通知/消息动画的主要开销之一（6 张卡片展开时约占
单帧绘制时间的 56%），而阴影外观只取决于卡片尺寸、圆角与主题阴影令牌。

因此这里走 ``IGraphicsContext.create_bitmap_cache``：首次按当前尺寸离屏栅格化
一次，后续帧直接 blit。缓存不可用（headless / 离屏渲染失败）时回退到逐层直接
绘制，行为与旧实现一致。

阴影令牌**按档成组**读取（``light`` / ``medium`` / ``secondary``）：颜色、下移
偏移、模糊半径必须来自同一档（GUIDE_design §2.4 / AGENTS §6），禁止跨档拼装。
"""

from typing import Dict, Optional, Tuple

from ...core import Color, Rect
from ...platform.hints import bitmap_cache_enabled
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager

_LAYERS = 8
_CACHE_TAG = "elevated-shadow"

#: CSS ``box-shadow`` blur radius 的几何含义：模糊半径 ``r`` 以阴影边缘为中心
#: 做高斯过渡，向表面外侧实际只外扩 ``r / 2``。本模块早期按全量 ``r`` 外扩
#: （单侧光晕是 CSS 语义的两倍），小表面（Tooltip / Popconfirm）上相对足迹被
#: 放大到气泡面积的 3.3 倍，与 antd / Carbon / Material 的观感明显偏离。
#: 统一按 CSS 语义折算，见 ``_blur_spread``。
BLUR_SPREAD_RATIO = 0.5


def _blur_spread(blur: float) -> float:
    """阴影相对表面的最大外扩量（CSS blur radius 语义：``blur / 2``）。"""
    return max(0.0, blur) * BLUR_SPREAD_RATIO


#: 阴影档位 → (颜色 token, 下移偏移 token, 模糊半径 token)。同档成组读取。
_SHADOW_GROUPS: Dict[str, Tuple[str, str, str]] = {
    "light": ("shadow_light_color", "shadow_light_offset_y", "shadow_light_blur"),
    "medium": ("shadow_medium_color", "shadow_medium_offset_y", "shadow_medium_blur"),
    "secondary": (
        "shadow_secondary_color",
        "shadow_secondary_offset_y",
        "shadow_secondary_blur",
    ),
}


def _shadow_group_tokens(group: str) -> Tuple[Color, float, float]:
    """读取某档阴影的 ``(color, offset_y, blur)``（未知档位抛 ``ValueError``）。"""
    try:
        color_name, offset_name, blur_name = _SHADOW_GROUPS[group]
    except KeyError:
        raise ValueError(f"未知阴影档位 {group!r}，可用: {sorted(_SHADOW_GROUPS)}") from None
    theme = theme_manager.current_theme
    return (
        getattr(theme, color_name),
        float(getattr(theme, offset_name)),
        max(0.0, float(getattr(theme, blur_name))),
    )


def shadow_group_bounds(
    width: float,
    height: float,
    group: str = "secondary",
    *,
    offset_x: Optional[float] = None,
    offset_y: Optional[float] = None,
) -> Tuple[float, float, float, float]:
    """阴影相对组件布局矩形 ``(0, 0, width, height)`` 的保守绘制边界。

    供绘制超出布局矩形的组件重写 ``paint_bounds()``（AGENTS §18）：各层最大
    外扩 ``blur / 2``（CSS blur 语义），整体按 ``offset_x`` / ``offset_y`` 平移
    （未显式传入时读取档位 token）。Drawer 按 placement 传入方向偏移。
    """
    _color, token_offset_y, blur = _shadow_group_tokens(group)
    dx = 0.0 if offset_x is None else float(offset_x)
    dy = token_offset_y if offset_y is None else float(offset_y)
    spread = _blur_spread(blur)
    left = -spread + min(0.0, dx)
    top = -spread + min(0.0, dy)
    return (left, top, width + spread * 2 + abs(dx), height + spread * 2 + abs(dy))


def paint_shadow_group(
    context: IGraphicsContext,
    rect: Rect,
    radius: float,
    group: str = "secondary",
    opacity: float = 1.0,
    *,
    offset_x: Optional[float] = None,
    offset_y: Optional[float] = None,
) -> None:
    """绘制某一档主题阴影（8 层同心圆角矩形，同档 color/offset/blur）。

    Args:
        context: 目标绘制上下文。
        rect: 投下阴影的表面矩形（局部坐标）。
        radius: 表面圆角半径（各层随外扩同步增大，保证边缘柔和）。
        group: 阴影档位 ``"light"`` / ``"medium"`` / ``"secondary"``。
        opacity: 整体不透明度（0–1），用于 hover / 显隐过渡期按进度淡入淡出；
            只缩放档位颜色的 alpha，不改变档位令牌本身。
        offset_x / offset_y: 可选的定向偏移覆盖（None = 读取档位 token）。
            Drawer 等贴边浮层按 placement 传入方向偏移。
    """
    color, token_offset_y, blur = _shadow_group_tokens(group)
    dx = 0.0 if offset_x is None else float(offset_x)
    dy = token_offset_y if offset_y is None else float(offset_y)
    if opacity <= 0.0:
        return
    if opacity < 1.0:
        color = color.with_alpha(max(0, int(round(color.a * opacity))))
    if blur <= 0 or color.a <= 0:
        return

    layer_color = color.with_alpha(max(1, int(round(color.a / _LAYERS))))
    spread = _blur_spread(blur)

    def _draw_layers(ctx, surface_x: float, surface_y: float) -> None:
        """以 (surface_x, surface_y) 为表面左上角逐层绘制阴影（离屏/回退共用）"""
        for i in range(_LAYERS, 0, -1):
            ratio = i / _LAYERS
            grow = spread * ratio
            ctx.draw_rectangle(
                Rect(
                    surface_x - grow + dx * ratio,
                    surface_y - grow + dy * ratio,
                    rect.width + grow * 2,
                    rect.height + grow * 2,
                ),
                fill_color=layer_color,
                radius=radius + grow,
            )

    if not bitmap_cache_enabled():
        _draw_layers(context, rect.x, rect.y)
        return

    # 阴影覆盖区域：各层最大外扩 spread（blur / 2），整体按偏移平移
    dest = Rect(
        rect.x - spread + min(0.0, dx),
        rect.y - spread + min(0.0, dy),
        rect.width + spread * 2 + abs(dx),
        rect.height + spread * 2 + abs(dy),
    )
    cache_id = (
        f"{_CACHE_TAG}:{group}",
        round(dest.width, 2),
        round(dest.height, 2),
        round(radius, 2),
        round(blur, 2),
        round(dx, 2),
        round(dy, 2),
        color.r,
        color.g,
        color.b,
        color.a,
        round(getattr(context, "cache_scale", 1.0), 3),
    )

    draw_cached = getattr(context, "draw_bitmap_cache", None)
    if callable(draw_cached) and draw_cached(cache_id, dest):
        return

    create_cached = getattr(context, "create_bitmap_cache", None)
    if callable(create_cached):
        # 离屏位图的原点 = 表面左上角相对 dest 的偏移（含方向偏移取负侧）
        def _draw_offscreen(ctx) -> None:
            _draw_layers(ctx, spread - min(0.0, dx), spread - min(0.0, dy))

        if create_cached(cache_id, dest.width, dest.height, _draw_offscreen):
            if callable(draw_cached) and draw_cached(cache_id, dest):
                return
    # 回退：逐层直接绘制（headless / 位图缓存不可用）
    _draw_layers(context, rect.x, rect.y)


def paint_elevated_shadow(context: IGraphicsContext, rect: Rect, radius: float) -> None:
    """浮层标准阴影（``secondary`` 档成组）；保留旧入口兼容既有调用方。"""
    paint_shadow_group(context, rect, radius, group="secondary")


__all__ = [
    "BLUR_SPREAD_RATIO",
    "paint_elevated_shadow",
    "paint_shadow_group",
    "shadow_group_bounds",
]
