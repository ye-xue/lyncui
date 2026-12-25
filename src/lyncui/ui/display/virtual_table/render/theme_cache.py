"""文本测量缓存 + 正文字体缓存 Mixin

P0 性能优化：避免每帧重复创建 Font 实例，并通过 ``IGraphicsContext.measure_text``
实现精确文本宽度测量（带 LRU 简化缓存）。

从原 __init__.py 拆分而来。该 Mixin 假设宿主类（VirtualTable）已初始化以下属性：
  - self._text_measure_cache: LruCache[Tuple[str, int, str, int, bool, float], float]
  - self._measure_context: Optional[IGraphicsContext]
  - self._body_font_cache: Optional[Font]
  - self._size: ComponentSize（ComponentToken 档位）
  - self._component_tokens_cache: Optional[Tuple[Theme, Mapping[str, Any]]]
  - self._ASCII_CHAR_W / self._CJK_CHAR_W: float  （估算用字符宽度常量）

文本测量结果按 (text, size, family, weight, italic, dpi) 缓存（VT16），
避免重复调用底层 measure_text，同时不跨字体/DPI 复用错误宽度。
"""

from typing import TYPE_CHECKING, Any, Mapping, Optional, Tuple

from .....core import Font
from .....platform.rendering import IGraphicsContext
from .....theme import Theme, theme_manager

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class ThemeCacheMixin:
    """文本测量 + 正文字体 + ComponentToken 缓存 Mixin

    提供以下能力（均为 P0 性能优化）：
    1. _get_body_font(): 缓存正文字体 Font 实例
    2. _measure_text_precise(text, font): 优先用 context.measure_text，带 LRU 缓存
    3. _set_measure_context(ctx): render 阶段注入 context
    4. _invalidate_text_measure_cache() / _invalidate_theme_cache(): 缓存失效
    5. _tokens(): 解析后的 Table ComponentToken（按主题 identity 缓存）

    宿主类需保证上述属性已初始化（VirtualTable.__init__ 中已初始化）。
    """

    # 宿主属性类型声明（赋值推导会得到 Font / IGraphicsContext，需显式放宽为 Optional）
    _body_font_cache: Optional[Font]
    _measure_context: Optional[IGraphicsContext]
    _component_tokens_cache: Optional[Tuple[Theme, Mapping[str, Any]]]

    def _tokens(self: "VirtualTableHost") -> Mapping[str, Any]:
        """当前主题下 Table 的最终 ComponentToken（默认 → theme.components）。

        按主题 identity 缓存（ThemeScope 子树与全局主题可能在同一帧内交替
        读取）；主题切换 / 覆盖变化由 ``_invalidate_theme_cache`` 失效
        （``_on_theme_changed`` 调用）。
        """
        theme = theme_manager.current_theme
        cached = self._component_tokens_cache
        if cached is None or cached[0] is not theme:
            from ...._metrics import table_tokens

            cached = (theme, table_tokens(self._size))
            self._component_tokens_cache = cached
            # 主题变化：正文字体（按字号构建）必须随 token 重建
            self._body_font_cache = None
        return cached[1]

    def _get_body_font(self: "VirtualTableHost") -> Font:
        """获取正文字体（缓存实例，主题变更时通过 _invalidate_theme_cache 刷新）"""
        font = self._body_font_cache
        if font is None:
            # 数值列纵向对比要求等宽数字（tabular-nums，GUIDE_design §3.5）
            font = Font(size=int(self._tokens()["cell_font_size"]), tabular=True)
            self._body_font_cache = font
        return font

    # ===== 精确文本测量 =====

    def _set_measure_context(self: "VirtualTableHost", context: IGraphicsContext):
        """注入渲染上下文用于精确文本测量（render 阶段调用）

        DPI 变化会让同一 (text, font) 的物理测量结果不同：检测到变化即清空
        测量缓存（VT16）。
        """
        dpi = float(getattr(context, "dpi_scale", 1.0))
        # getattr 兜底：最小宿主 / 老版本实例可能尚未初始化该字段
        if float(getattr(self, "_measure_dpi_scale", 1.0)) != dpi:
            self._measure_dpi_scale = dpi
            self._invalidate_text_measure_cache()
        self._measure_context = context

    def _measure_text_precise(self: "VirtualTableHost", text: str, font: Font) -> float:
        """精确测量文本宽度（优先用 context.measure_text，带缓存）

        render 阶段有 context 可用；layout/event 阶段无 context 时回退到估算。
        缓存使用 LRU 淘汰策略，避免超限时全量清空引起的缓存抖动。
        """
        if not text:
            return 0.0
        text = str(text)
        # VT16：字体族 / 字重 / 斜体 / DPI 都影响测量宽度，旧键只有 (text, size)
        # 会在切主题、粗体表头或改 DPI 后复用错误结果（影响截断与 AUTO 列宽）。
        cache_key = (
            text,
            font.size,
            font.family,
            font.weight,
            font.italic,
            float(getattr(self, "_measure_dpi_scale", 1.0)),
        )
        cached = self._text_measure_cache.get(cache_key)
        if cached is not None:
            return cached

        if self._measure_context is not None:
            try:
                w, _h = self._measure_context.measure_text(text, font)
                w = float(w)
                self._text_measure_cache.set(cache_key, w)
                return w
            except Exception:
                pass
        # 回退到估算
        return self._measure_text(text)

    # ===== 缓存失效 =====

    def _invalidate_text_measure_cache(self: Any):
        """清空文本测量缓存（字体/数据变更时调用）"""
        self._text_measure_cache.clear()

    def _invalidate_theme_cache(self: Any):
        """清空字体 / ComponentToken 缓存（主题切换时调用）"""
        self._body_font_cache = None
        self._component_tokens_cache = None
