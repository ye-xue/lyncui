"""程序化绘制场景的字形组件复用与统一绘制助手。

菜单 / 树 / 折叠面板 / 分页 / 穿梭框等在 render 内按行程序化绘制，无法为
每个槽位维持真实子组件；直接每帧构造 Icon/Svg 会反复触发 Svg 解析与对象
分配。本模块提供"按 key 缓存实例 + tight 布局绘制"的唯一路径。

未挂入组件树的字形不参与布局/命中，只借宿主本地坐标系绘制（父级仅用于
主题/窗口归属解析）。
"""

from typing import Any, Callable, Dict, Hashable

from .core import BoxConstraints


class GlyphCache:
    """按 key 缓存字形组件实例（每个宿主组件一份，避免跨组件共享父链状态）。"""

    __slots__ = ("_glyphs",)

    def __init__(self):
        self._glyphs: Dict[Hashable, Any] = {}

    def get(self, key: Hashable, factory: Callable[[], Any]) -> Any:
        glyph = self._glyphs.get(key)
        if glyph is None:
            glyph = factory()
            self._glyphs[key] = glyph
        return glyph


def _cache_for(owner: Any) -> GlyphCache:
    cache = getattr(owner, "_glyph_cache", None)
    if cache is None:
        cache = GlyphCache()
        setattr(owner, "_glyph_cache", cache)
    return cache


def paint_glyph(
    context: Any,
    owner: Any,
    glyph: Any,
    x: float,
    y: float,
    size: float,
    *,
    color: Any = None,
) -> None:
    """把组件形态字形（Icon/Svg）按 tight 尺寸绘制到宿主本地坐标槽位。"""
    if color is not None and hasattr(glyph, "color"):
        glyph.color = color
    glyph.parent = owner
    glyph.layout(BoxConstraints.tight(size, size))
    glyph.set_bounds_internal(x, y, size, size)
    # 字形不在宿主 _children 中，树级 update_absolute_position(force=True) 永远到不了它；
    # 而槽位 offset 恒定，set_bounds_internal 不会标脏。必须强制重算，否则宿主滚动/移动后
    # 字形保留旧的绝对坐标，会被 Svg 视口剔除误判为不可见（图标消失）。
    glyph.update_absolute_position(force=True)
    glyph.paint(context)


def paint_glyph_cached(
    context: Any,
    owner: Any,
    key: Hashable,
    factory: Callable[[], Any],
    x: float,
    y: float,
    size: float,
    *,
    color: Any = None,
) -> None:
    """缓存 + 绘制：同一 key 复用实例；factory 仅在首次或换 key 时调用。"""
    glyph = _cache_for(owner).get(key, factory)
    paint_glyph(context, owner, glyph, x, y, size, color=color)
