"""D2DGraphicsContext（T4.3 拆分）

单个渲染目标上的绘制上下文：D2D/DWrite 调用、文本格式与 layout 缓存、
brush/stroke 缓存、路径/图像/渐变绘制、位图缓存与变换栈。
"""

import math
from ctypes import c_float, c_ubyte, c_void_p
from typing import List, Literal, Optional, Tuple

from ...core import Color, Font, Rect
from ...core.logger import logger
from ...core.text_utils import expand_cluster_widths
from ...libs.lru_cache import LruCache
from ..hints import bitmap_cache_enabled
from ..rendering import IGraphicsContext, ImageDrawResult, Path
from . import d2d_com as _com
from .d2d_com import (
    _DWRITE_WEIGHT_MAP,
    _WIN81_PLUS,
    D2D1_ALPHA_MODE_PREMULTIPLIED,
    D2D1_ANTIALIAS_MODE_PER_PRIMITIVE,
    D2D1_BITMAP_INTERPOLATION_MODE_LINEAR,
    D2D1_BITMAP_PROPERTIES,
    D2D1_CAP_STYLE_FLAT,
    D2D1_CAP_STYLE_ROUND,
    D2D1_CAP_STYLE_SQUARE,
    D2D1_COLOR_F,
    D2D1_DASH_STYLE_DASH,
    D2D1_DASH_STYLE_SOLID,
    D2D1_DRAW_TEXT_OPTIONS_ENABLE_COLOR_FONT,
    D2D1_EXTEND_MODE_CLAMP,
    D2D1_FIGURE_END_OPEN,
    D2D1_GAMMA_2_2,
    D2D1_GRADIENT_STOP,
    D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE,
    D2D1_LAYER_PARAMETERS,
    D2D1_LINE_JOIN_BEVEL,
    D2D1_LINE_JOIN_MITER,
    D2D1_LINE_JOIN_ROUND,
    D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES,
    D2D1_MATRIX_3X2_F,
    D2D1_PIXEL_FORMAT,
    D2D1_POINT_2F,
    D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES,
    D2D1_RECT_F,
    D2D1_STROKE_STYLE_PROPERTIES,
    D2D1_TEXT_ANTIALIAS_MODE_CLEARTYPE,
    DWRITE_FONT_FEATURE_TAG_TABULAR_FIGURES,
    DWRITE_FONT_STRETCH_NORMAL,
    DWRITE_FONT_STYLE_ITALIC,
    DWRITE_FONT_STYLE_NORMAL,
    DWRITE_FONT_WEIGHT_NORMAL,
    DWRITE_PARAGRAPH_ALIGNMENT_NEAR,
    DWRITE_TEXT_ALIGNMENT_LEADING,
    DWRITE_WORD_WRAPPING_NO_WRAP,
    DXGI_FORMAT_B8G8R8A8_UNORM,
    _make_measure_key,
    _measure_cache,
    _utf16_len,
    com_release,
    d2d_brt_get_bitmap,
    d2d_factory_create_stroke_style,
    d2d_rt_begin_draw,
    d2d_rt_clear,
    d2d_rt_create_bitmap,
    d2d_rt_create_compatible_render_target,
    d2d_rt_create_gradient_stop_collection,
    d2d_rt_create_layer,
    d2d_rt_create_linear_gradient_brush,
    d2d_rt_create_radial_gradient_brush,
    d2d_rt_create_solid_brush,
    d2d_rt_draw_bitmap,
    d2d_rt_draw_ellipse,
    d2d_rt_draw_geometry,
    d2d_rt_draw_line,
    d2d_rt_draw_rectangle,
    d2d_rt_draw_text_layout,
    d2d_rt_end_draw,
    d2d_rt_fill_ellipse,
    d2d_rt_fill_geometry,
    d2d_rt_fill_rectangle,
    d2d_rt_get_transform,
    d2d_rt_pop_clip,
    d2d_rt_pop_layer,
    d2d_rt_push_clip,
    d2d_rt_push_layer,
    d2d_rt_set_antialias_mode,
    d2d_rt_set_text_antialias_mode,
    d2d_rt_set_transform,
    d2d_sink_end_figure,
    dw_factory_create_text_format,
    dw_factory_create_text_layout,
    dw_factory_create_typography,
    dw_text_format_set_paragraph_alignment,
    dw_text_format_set_text_alignment,
    dw_text_format_set_word_wrapping,
    dw_text_layout_get_cluster_metrics,
    dw_text_layout_get_metrics,
    dw_text_layout_set_strikethrough,
    dw_text_layout_set_typography,
    dw_text_layout_set_underline,
    dw_typography_add_font_feature,
)
from .d2d_image import _decode_image, _ImageKeyCache
from .d2d_path import D2DPath
from .font_fallback import _split_text_by_font


class D2DGraphicsContext(IGraphicsContext):
    """Direct2D 图形上下文实现"""

    def __init__(
        self,
        render_target,
        dpi_scale: float = 1.0,
        window_handle=None,
        width=0,
        height=0,
        custom_scale: float = 1.0,
        bitmap_cache: dict = None,
        brushes_cache: dict = None,
        strokes_cache: dict = None,
        text_formats_cache: dict = None,
        text_layouts_cache: "Optional[LruCache]" = None,
        image_cache: dict = None,
        image_key_cache: "_ImageKeyCache" = None,
    ):
        self.render_target = render_target
        self.dpi_scale = dpi_scale
        self._custom_scale = custom_scale
        self._scale = custom_scale
        self.window_handle = window_handle
        self.width = width
        self.height = height

        self._global_opacity = 1.0
        self._state_stack = []
        self._clip_stack = []

        # 变换镜像：Python 侧维护 RT 当前 2D 变换 (m11, m12, m21, m22, m31, m32)，
        # 避免 save/translate/restore 每次都走 COM GetTransform/SetTransform
        # （每个组件绘制原为 5 次 COM 调用，镜像后通常 ≤2 次，且相同变换直接跳过）。
        # 安全性：仅本类方法（save/restore/translate/rotate/scale/set_transform）会
        # 修改 RT 变换；创建时读取一次实际值，保证与 RT 状态一致。
        self._cur_transform: Tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        if self.render_target:
            m0 = d2d_rt_get_transform(self.render_target)
            self._cur_transform = (m0._11, m0._12, m0._21, m0._22, m0._31, m0._32)

        # 缓存生命周期由 D2DRenderer 统一管理，避免每帧 dispose 重建 COM 资源：
        # - brushes: 绑定到具体 RT，按窗口存储；RT 重建时清空，cleanup(hwnd) 时释放
        # - strokes / text_formats / text_layouts: 工厂级对象
        #   （_com._d2d_factory / _com._dwrite_factory 创建），跨 RT 共享，仅在 shutdown 时释放
        # 未传入（如 create_bitmap_cache 内部临时上下文）时使用临时空字典，
        # 此时 _owns_*_cache=True，dispose 时由上下文自身释放。
        self._cached_brushes = brushes_cache if brushes_cache is not None else {}
        self._cached_strokes = strokes_cache if strokes_cache is not None else {}
        self._cached_text_formats = text_formats_cache if text_formats_cache is not None else {}
        # IDWriteTextLayout 也是 factory-bound（由 IDWriteFactory.CreateTextLayout 创建），
        # 不绑定到具体 RT，可跨 RT 共享。缓存以 LRU 限制内存占用。
        self._cached_text_layouts = text_layouts_cache if text_layouts_cache is not None else LruCache(
            max_size=1024, on_evict=com_release
        )
        self._owns_brush_cache = brushes_cache is None
        self._owns_stroke_cache = strokes_cache is None
        self._owns_text_format_cache = text_formats_cache is None
        self._owns_text_layout_cache = text_layouts_cache is None
        self._bitmap_cache = bitmap_cache if bitmap_cache is not None else {}
        # 图像位图缓存（key -> (w, h, bitmap)）：bitmap 绑定到当前 RT 的资源域，
        # RT 重建时必须由渲染器统一清空；未传入（临时上下文）时使用独立空缓存。
        # image_key_cache 负责生成稳定 key（bytes 按内容指纹，避免每帧重复哈希）。
        self._image_cache = image_cache if image_cache is not None else {}
        self._image_key_cache = image_key_cache
        # tabular-nums 的 IDWriteTypography（工厂级对象；本上下文独占，dispose 释放）
        self._tabular_typography: Optional[c_void_p] = None

        if self.render_target:
            d2d_rt_set_antialias_mode(self.render_target, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE)
            d2d_rt_set_text_antialias_mode(self.render_target, D2D1_TEXT_ANTIALIAS_MODE_CLEARTYPE)

    def _s(self, value: float) -> float:
        return value * self._scale

    def _to_d2d_rect(self, rect) -> D2D1_RECT_F:
        s = self._scale
        return D2D1_RECT_F(rect.x * s, rect.y * s, (rect.x + rect.width) * s, (rect.y + rect.height) * s)

    def _color_to_d2d(self, color: Color) -> D2D1_COLOR_F:
        effective_alpha = (color.a / 255.0) * self._global_opacity
        return D2D1_COLOR_F(color.r / 255.0, color.g / 255.0, color.b / 255.0, effective_alpha)

    def _get_solid_brush(self, color: Color) -> c_void_p:
        key = (color.r, color.g, color.b, color.a, int(self._global_opacity * 255))
        if (existing := self._cached_brushes.get(key)) is not None:
            return existing

        d2d_color = self._color_to_d2d(color)
        hr, brush = d2d_rt_create_solid_brush(self.render_target, d2d_color)
        if hr != 0:
            raise RuntimeError(f"CreateSolidColorBrush failed: 0x{hr & 0xFFFFFFFF:08X}")
        self._cached_brushes[key] = brush
        return brush

    def _get_text_format(self, font: Font, family: str = None) -> c_void_p:
        if family is None:
            family = font.family
        key = (family, font.size, font.weight, font.italic)
        if (existing := self._cached_text_formats.get(key)) is not None:
            return existing

        weight = _DWRITE_WEIGHT_MAP.get(font.weight, DWRITE_FONT_WEIGHT_NORMAL)
        style = DWRITE_FONT_STYLE_ITALIC if font.italic else DWRITE_FONT_STYLE_NORMAL

        text_format = c_void_p()
        hr = dw_factory_create_text_format(
            _com._dwrite_factory, family, None, weight, style, DWRITE_FONT_STRETCH_NORMAL, font.size, "", text_format
        )
        if hr != 0:
            hr = dw_factory_create_text_format(
                _com._dwrite_factory,
                "Microsoft YaHei",
                None,
                weight,
                style,
                DWRITE_FONT_STRETCH_NORMAL,
                font.size,
                "",
                text_format,
            )
        if hr != 0:
            raise RuntimeError(f"CreateTextFormat failed: 0x{hr & 0xFFFFFFFF:08X}")

        dw_text_format_set_text_alignment(text_format, DWRITE_TEXT_ALIGNMENT_LEADING)
        dw_text_format_set_paragraph_alignment(text_format, DWRITE_PARAGRAPH_ALIGNMENT_NEAR)
        dw_text_format_set_word_wrapping(text_format, DWRITE_WORD_WRAPPING_NO_WRAP)

        self._cached_text_formats[key] = text_format
        return text_format

    def _get_tabular_typography(self) -> Optional[c_void_p]:
        """等宽数字（tabular-nums）的 ``IDWriteTypography``，按上下文懒创建并缓存。"""
        if self._tabular_typography is not None:
            return self._tabular_typography
        out = c_void_p()
        hr = dw_factory_create_typography(_com._dwrite_factory, out)
        if hr != 0 or not out:
            return None
        hr = dw_typography_add_font_feature(out, DWRITE_FONT_FEATURE_TAG_TABULAR_FIGURES, 1)
        if hr != 0:
            com_release(out)
            return None
        self._tabular_typography = out
        return out

    def _apply_font_traits(self, text_layout, font: Font) -> None:
        """把 Font 的 ``tabular-nums`` 特性应用到文本布局（整段）。"""
        if font.tabular:
            typography = self._get_tabular_typography()
            if typography is not None:
                # 0xFFFFFFFF 表示整段：DWrite 自动裁剪到文本长度
                dw_text_layout_set_typography(text_layout, typography, 0, 0xFFFFFFFF)

    @staticmethod
    def _cap_style_to_d2d(linecap: Literal["round", "flat", "square"]):
        mapping = {"round": D2D1_CAP_STYLE_ROUND, "flat": D2D1_CAP_STYLE_FLAT, "square": D2D1_CAP_STYLE_SQUARE}
        return mapping.get(linecap, D2D1_CAP_STYLE_ROUND)

    @staticmethod
    def _join_style_to_d2d(linejoin: Literal["round", "miter", "bevel"]):
        mapping = {"round": D2D1_LINE_JOIN_ROUND, "miter": D2D1_LINE_JOIN_MITER, "bevel": D2D1_LINE_JOIN_BEVEL}
        return mapping.get(linejoin, D2D1_LINE_JOIN_ROUND)

    def _get_stroke_style(
        self,
        linecap: Literal["round", "flat", "square"] = "round",
        linejoin: Literal["round", "miter", "bevel"] = "round",
        dash: bool = False,
    ):
        cap = self._cap_style_to_d2d(linecap)
        join = self._join_style_to_d2d(linejoin)
        dash_style = D2D1_DASH_STYLE_DASH if dash else D2D1_DASH_STYLE_SOLID
        key = (cap, join, dash_style)
        if (existing := self._cached_strokes.get(key)) is not None:
            return existing

        props = D2D1_STROKE_STYLE_PROPERTIES(cap, cap, cap, join, 10.0, dash_style, 0.0)
        hr, ss = d2d_factory_create_stroke_style(_com._d2d_factory, props, None, 0)
        if hr != 0:
            return None
        self._cached_strokes[key] = ss
        return ss

    def _get_round_stroke_style(self):
        return self._get_stroke_style("round", "round")

    def _get_dash_stroke_style(self):
        return self._get_stroke_style("flat", "miter", dash=True)

    def _create_rounded_rect_geometry(self, rect: Rect, radius: float):
        path = D2DPath(self._custom_scale)
        path.add_rect(rect, radius)
        path.close()
        path._finalize()
        geometry = path._geometry
        path._geometry = None
        path._disposed = True
        return geometry

    def clear(self, color: Color):
        if not self.render_target:
            return
        d2d_color = self._color_to_d2d(color)
        d2d_rt_clear(self.render_target, d2d_color)

    def draw_rectangle(
        self,
        rect: Rect,
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
        radius: float = 0.0,
        dash: bool = False,
    ):
        if not self.render_target:
            return

        stroke = self._get_dash_stroke_style() if dash else self._get_round_stroke_style()

        if radius > 0:
            geometry = self._create_rounded_rect_geometry(rect, radius)
            try:
                if fill_color:
                    brush = self._get_solid_brush(fill_color)
                    d2d_rt_fill_geometry(self.render_target, geometry, brush, None)
                if border_color:
                    brush = self._get_solid_brush(border_color)
                    d2d_rt_draw_geometry(self.render_target, geometry, brush, self._s(border_width), stroke)
            finally:
                com_release(geometry)
        else:
            d2d_rect = self._to_d2d_rect(rect)
            if fill_color:
                brush = self._get_solid_brush(fill_color)
                d2d_rt_fill_rectangle(self.render_target, d2d_rect, brush)
            if border_color:
                brush = self._get_solid_brush(border_color)
                d2d_rt_draw_rectangle(self.render_target, d2d_rect, brush, self._s(border_width), stroke)

    def draw_text(self, text: str, rect: Rect, font: Font, color: Color):
        """绘制文本（使用 DirectWrite TextLayout + DrawTextLayout，支持字体回退）

        性能优化：IDWriteTextLayout 是 factory-bound 对象，创建开销较大（涉及文本分析、
        字形分簇等）。此处按 (text, family, size, weight, italic, max_w, max_h) 缓存
        TextLayout，命中后直接 DrawTextLayout，避免每帧重复创建/释放 COM 对象。
        """
        if not text or not self.render_target:
            return

        segments = _split_text_by_font(text, font)
        brush = self._get_solid_brush(color)
        s = self._scale

        x = rect.left * s
        max_x = (rect.x + rect.width) * s
        target_h = rect.height * s

        scaled_font = Font(
            size=font.size * s,
            weight=font.weight,
            italic=font.italic,
            family=font.family,
            tabular=font.tabular,
        )
        text_options = D2D1_DRAW_TEXT_OPTIONS_ENABLE_COLOR_FONT if _WIN81_PLUS else 0

        for seg_family, seg_text in segments:
            text_format = self._get_text_format(scaled_font, seg_family)
            max_w = max_x - x
            if max_w <= 0:
                break

            # 缓存 key：max_w/max_h 取整以提升命中率（亚像素差异对布局无影响）
            max_w_int = int(max_w)
            max_h_int = int(target_h)
            cache_key = (
                seg_text,
                seg_family,
                scaled_font.size,
                scaled_font.weight,
                scaled_font.italic,
                font.underline,
                font.strikeout,
                font.tabular,
                max_w_int,
                max_h_int,
            )

            text_layout = self._cached_text_layouts.get(cache_key)
            if text_layout is None:
                new_layout = c_void_p()
                hr = dw_factory_create_text_layout(
                    _com._dwrite_factory, seg_text, _utf16_len(seg_text), text_format, max_w, target_h, new_layout
                )
                if hr != 0:
                    continue
                if font.underline or font.strikeout:
                    full_range = _utf16_len(seg_text)
                    if font.underline:
                        dw_text_layout_set_underline(new_layout, True, 0, full_range)
                    if font.strikeout:
                        dw_text_layout_set_strikethrough(new_layout, True, 0, full_range)
                self._apply_font_traits(new_layout, font)
                self._cached_text_layouts.set(cache_key, new_layout)
                text_layout = new_layout

            metrics = dw_text_layout_get_metrics(text_layout)
            layout_w = metrics.widthIncludingTrailingWhitespace
            layout_h = metrics.height

            origin_y = rect.top * s + (target_h - layout_h) / 2.0

            d2d_rt_draw_text_layout(
                self.render_target, D2D1_POINT_2F(x, origin_y), text_layout, brush, text_options
            )

            x += layout_w

    def _measure_text_with_format(self, text: str, text_format, font: Optional[Font] = None) -> Tuple[float, float]:
        """使用指定的 text_format 测量文本尺寸（可带 Font 的 tabular-nums 特性）"""
        if not text:
            return (0.0, 0.0)

        text_layout = c_void_p()
        hr = dw_factory_create_text_layout(
            _com._dwrite_factory, text, _utf16_len(text), text_format, 65536.0, 65536.0, text_layout
        )
        if hr != 0:
            return (0.0, 0.0)

        try:
            if font is not None:
                self._apply_font_traits(text_layout, font)
            metrics = dw_text_layout_get_metrics(text_layout)
            return (metrics.widthIncludingTrailingWhitespace, metrics.height)
        finally:
            com_release(text_layout)

    def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
        """测量文本尺寸（支持字体回退，带全局缓存）"""
        if not text or not _com._dwrite_factory:
            return (0.0, 0.0)

        # 查询全局缓存
        key = _make_measure_key(text, font)
        if (cached := _measure_cache.get(key)) is not None:
            return cached

        try:
            # 按字体回退链拆分文本，分别测量后累加
            segments = _split_text_by_font(text, font)
            total_width = 0.0
            max_height = 0.0

            for seg_family, seg_text in segments:
                text_format = self._get_text_format(font, seg_family)
                seg_w, seg_h = self._measure_text_with_format(seg_text, text_format, font)
                total_width += seg_w
                max_height = max(max_height, seg_h)

            result = (total_width, max_height)
            _measure_cache.set(key, result)
            return result
        except Exception as e:
            logger.debug("[D2D] measure_text error: %s", e)
            return (0.0, 0.0)

    def measure_text_cumulative(self, text: str, font: Font) -> list:
        """测量文本每个位置的累积宽度（支持字体回退，带全局缓存）

        性能优化：使用 IDWriteTextLayout::GetClusterMetrics 一次性获取所有簇的宽度，
        再经 expand_cluster_widths 展开为字符级累积宽度（长度 = len(text) + 1）。
        对 N 字符文本，COM 调用从 O(N) 降到 O(segments)。
        """
        if not text:
            return [0]

        # 查询全局缓存（key 加 '_cumul' 后缀区分）
        key = _make_measure_key(text, font) + ("_cumul",)
        cached = _measure_cache.get(key)
        if cached is not None:
            return cached

        try:
            # 按字体回退链拆分文本（不拆分簇，段内簇度量与段文本一一对应）
            segments = _split_text_by_font(text, font)

            widths = [0.0]
            current_width = 0.0

            for seg_family, seg_text in segments:
                text_format = self._get_text_format(font, seg_family)
                seg_cluster_metrics = self._get_cluster_widths(seg_text, text_format)
                seg_widths = expand_cluster_widths(seg_text, seg_cluster_metrics)
                base = widths[-1]
                # seg_widths[0] 恒为 0（段起点），与 base 重复，跳过
                for w in seg_widths[1:]:
                    widths.append(base + w)
                current_width = widths[-1]

            # 防御：展开结果异常时补齐到 len(text) + 1
            while len(widths) < len(text) + 1:
                widths.append(current_width)

            _measure_cache.set(key, widths)
            return widths
        except Exception:
            return [0.0] * (len(text) + 1)

    def _get_cluster_widths(self, text: str, text_format) -> list:
        """使用 GetClusterMetrics 获取簇度量列表（单次 COM 调用）

        对每个簇，返回 (width, length) 元组。length 为该簇覆盖的 UTF-16 单元数，
        由调用方（expand_cluster_widths）展开到字符级。

        Args:
            text: 文本
            text_format: IDWriteTextFormat 指针

        Returns:
            list[tuple[float, int]]: 每个簇的 (宽度, UTF-16 长度)
        """
        if not text:
            return []

        text_layout = c_void_p()
        hr = dw_factory_create_text_layout(
            _com._dwrite_factory, text, _utf16_len(text), text_format, 65536.0, 65536.0, text_layout
        )
        if hr != 0 or not text_layout:
            # 回退到逐字符测量
            return [(self._measure_text_with_format(ch, text_format)[0], _utf16_len(ch)) for ch in text]

        try:
            # 文本长度作为最大簇数上界（每个簇至少 1 字符）
            max_clusters = _utf16_len(text)
            clusters = dw_text_layout_get_cluster_metrics(text_layout, max_clusters)
            if not clusters:
                return [(self._measure_text_with_format(ch, text_format)[0], _utf16_len(ch)) for ch in text]
            return [(c.width, c.length) for c in clusters]
        finally:
            com_release(text_layout)

    def draw_ellipse(self, rect: Rect, fill_color: Color, border_color: Optional[Color] = None):
        if not self.render_target:
            return
        s = self._scale
        cx = (rect.x + rect.width / 2) * s
        cy = (rect.y + rect.height / 2) * s
        rx = (rect.width / 2) * s
        ry = (rect.height / 2) * s

        if fill_color:
            brush = self._get_solid_brush(fill_color)
            d2d_rt_fill_ellipse(self.render_target, cx, cy, rx, ry, brush)
        if border_color:
            brush = self._get_solid_brush(border_color)
            d2d_rt_draw_ellipse(self.render_target, cx, cy, rx, ry, brush, 1.0, None)

    def draw_arc(self, rect: Rect, start_angle: float, sweep_angle: float, color: Color, width: float = 1.0):
        if not self.render_target:
            return
        s = self._scale
        if abs(sweep_angle) >= 360.0 - 0.01:
            # 整圆：AddArc 起终点重合会被 Direct2D 当作退化线段而不绘制，改用椭圆描边
            brush = self._get_solid_brush(color)
            d2d_rt_draw_ellipse(
                self.render_target,
                (rect.x + rect.width / 2) * s,
                (rect.y + rect.height / 2) * s,
                rect.width / 2 * s,
                rect.height / 2 * s,
                brush,
                self._s(width),
                self._get_round_stroke_style(),
            )
            return
        sw = rect.width * s
        sh = rect.height * s
        cache_key = ("arc", round(sw, 1), round(sh, 1), round(sweep_angle, 1))
        geometry = self._bitmap_cache.get(cache_key)
        if geometry is None:
            # 构建位置无关几何体：圆心在 (0, 0)，由 translate/rotate 定位
            origin_rect = Rect(-rect.width / 2, -rect.height / 2, rect.width, rect.height)
            path = D2DPath(self._custom_scale)
            path.arc_to(origin_rect, 0, sweep_angle)
            if path._figure_open:
                d2d_sink_end_figure(path._sink, D2D1_FIGURE_END_OPEN)
                path._figure_open = False
            path._finalize()
            geometry = path._geometry
            path._geometry = None  # 转移所有权到缓存
            path._disposed = True
            self._bitmap_cache[cache_key] = geometry

        center_x = rect.x + rect.width / 2
        center_y = rect.y + rect.height / 2
        self.save()
        self.translate(center_x, center_y)
        self.rotate(start_angle, 0, 0)
        brush = self._get_solid_brush(color)
        stroke = self._get_round_stroke_style()
        d2d_rt_draw_geometry(self.render_target, geometry, brush, self._s(width), stroke)
        self.restore()

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: Color, width: float = 1.0):
        if not self.render_target:
            return
        s = self._scale
        brush = self._get_solid_brush(color)
        stroke = self._get_round_stroke_style()
        d2d_rt_draw_line(
            self.render_target, D2D1_POINT_2F(x1 * s, y1 * s), D2D1_POINT_2F(x2 * s, y2 * s), brush, width * s, stroke
        )

    def _apply_transform(self, transform: Tuple[float, float, float, float, float, float]) -> None:
        """应用变换到 RT（与镜像相同则跳过 COM 调用）。"""
        if not self.render_target or transform == self._cur_transform:
            return
        self._cur_transform = transform
        d2d_rt_set_transform(
            self.render_target, D2D1_MATRIX_3X2_F(transform[0], transform[1], transform[2], transform[3], transform[4], transform[5])
        )

    def save(self):
        # 纯 Python 状态入栈（不访问 COM）：变换由 _cur_transform 镜像维护
        self._state_stack.append((self._global_opacity, self._cur_transform))

    def restore(self):
        if not self._state_stack:
            return
        opacity, transform = self._state_stack.pop()
        self._global_opacity = opacity
        self._apply_transform(transform)

    def save_clip(self):
        self.save()

    def clip_rect(self, x: float, y: float, width: float, height: float):
        if not self.render_target:
            return
        s = self._scale
        d2d_rect = D2D1_RECT_F(x * s, y * s, (x + width) * s, (y + height) * s)
        d2d_rt_push_clip(self.render_target, d2d_rect, D2D1_ANTIALIAS_MODE_PER_PRIMITIVE)
        self._clip_stack.append(True)

    def restore_clip(self):
        if not self.render_target:
            return
        if self._clip_stack:
            item = self._clip_stack.pop()
            if item is True:
                d2d_rt_pop_clip(self.render_target)
            else:
                d2d_rt_pop_layer(self.render_target)
                com_release(item)
        self.restore()

    def draw_polygon(
        self,
        points: list,
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
    ):
        if not self.render_target:
            return
        path = D2DPath(self._custom_scale)
        path.add_polygon(points)
        path.close()
        path._finalize()
        try:
            if fill_color:
                brush = self._get_solid_brush(fill_color)
                d2d_rt_fill_geometry(self.render_target, path._geometry, brush, None)
            if border_color:
                brush = self._get_solid_brush(border_color)
                stroke = self._get_round_stroke_style()
                d2d_rt_draw_geometry(self.render_target, path._geometry, brush, self._s(border_width), stroke)
        finally:
            if path._geometry:
                com_release(path._geometry)
            path._geometry = None
            path._disposed = True

    def draw_bezier(
        self,
        start: Tuple[float, float],
        control1: Tuple[float, float],
        control2: Tuple[float, float],
        end: Tuple[float, float],
        color: Color,
        width: float = 1.0,
    ):
        if not self.render_target:
            return
        path = D2DPath(self._custom_scale)
        path.move_to(start[0], start[1])
        path.bezier_to(control1[0], control1[1], control2[0], control2[1], end[0], end[1])
        path.close()
        path._finalize()
        try:
            brush = self._get_solid_brush(color)
            stroke = self._get_round_stroke_style()
            d2d_rt_draw_geometry(self.render_target, path._geometry, brush, self._s(width), stroke)
        finally:
            if path._geometry:
                com_release(path._geometry)
            path._geometry = None
            path._disposed = True

    def draw_image(self, image_data, rect: Rect, opacity: float = 1.0) -> ImageDrawResult:
        """绘制图像（WIC 解码 PNG/JPEG/BMP/GIF/TIFF 等，带位图缓存）

        解码与 D2D 位图创建每个缓存条目只做一次；后续帧命中缓存直接 DrawBitmap。
        bytes 输入的内容指纹由渲染器级 image_key_cache 缓存（避免每帧重复哈希）。

        Returns:
            ``ImageDrawResult``：解码 / 位图创建 / 渲染目标不可用时返回
            ``ok=False``，供调用方回退占位；成功返回 ``ok=True``。
        """
        if not self.render_target:
            return ImageDrawResult(False, "no_render_target")
        try:
            cache_key = self._image_key_cache.key_for(image_data) if self._image_key_cache is not None else None
            entry = self._image_cache.get(cache_key) if cache_key is not None else None

            if entry is None:
                w, h, bgra_pixels = _decode_image(image_data)
                if w <= 0 or h <= 0 or not bgra_pixels:
                    return ImageDrawResult(False, "decode_failed")

                pitch = w * 4
                pixel_arr = (c_ubyte * len(bgra_pixels))(*bgra_pixels)
                pixel_format = D2D1_PIXEL_FORMAT(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED)
                props = D2D1_BITMAP_PROPERTIES(pixel_format, 96.0, 96.0)

                hr, bitmap = d2d_rt_create_bitmap(self.render_target, w, h, pixel_arr, pitch, props)
                if hr != 0 or not bitmap:
                    return ImageDrawResult(False, "bitmap_failed")
                entry = (w, h, bitmap)
                if cache_key is not None:
                    self._image_cache[cache_key] = entry

            w, h, bitmap = entry
            dst = self._to_d2d_rect(rect)
            src = D2D1_RECT_F(0, 0, c_float(w), c_float(h))
            d2d_rt_draw_bitmap(self.render_target, bitmap, dst, opacity, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, src)
            return ImageDrawResult(True)
        except Exception:
            return ImageDrawResult(False, "exception")

    def draw_gradient_rect(
        self,
        rect: Rect,
        start_color: Color = None,
        end_color: Color = None,
        horizontal: bool = True,
        radius: float = 0.0,
        colors: Optional[List[Color]] = None,
        angle: Optional[float] = None,
    ):
        if not self.render_target:
            return

        d2d_rect = self._to_d2d_rect(rect)

        if colors is not None and len(colors) >= 2:
            n = len(colors)
            stop_list = [
                D2D1_GRADIENT_STOP(i / (n - 1), self._color_to_d2d(c)) for i, c in enumerate(colors)
            ]
            stops = (D2D1_GRADIENT_STOP * n)(*stop_list)
            stop_count = n
        else:
            stops = (D2D1_GRADIENT_STOP * 2)(
                D2D1_GRADIENT_STOP(0.0, self._color_to_d2d(start_color)),
                D2D1_GRADIENT_STOP(1.0, self._color_to_d2d(end_color)),
            )
            stop_count = 2

        hr, collection = d2d_rt_create_gradient_stop_collection(
            self.render_target, stops, stop_count, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP
        )
        if hr != 0:
            return

        try:
            if angle is not None:
                cx = (d2d_rect.left + d2d_rect.right) / 2
                cy = (d2d_rect.top + d2d_rect.bottom) / 2
                half_w = (d2d_rect.right - d2d_rect.left) / 2
                half_h = (d2d_rect.bottom - d2d_rect.top) / 2
                theta = math.radians(angle)
                ux, uy = math.cos(theta), math.sin(theta)
                projections = [
                    px * ux + py * uy
                    for px, py in ((-half_w, -half_h), (half_w, -half_h), (-half_w, half_h), (half_w, half_h))
                ]
                lo, hi = min(projections), max(projections)
                start_point = (cx + ux * lo, cy + uy * lo)
                end_point = (cx + ux * hi, cy + uy * hi)
            elif horizontal:
                start_point = (d2d_rect.left, d2d_rect.top)
                end_point = (d2d_rect.right, d2d_rect.top)
            else:
                start_point = (d2d_rect.left, d2d_rect.top)
                end_point = (d2d_rect.left, d2d_rect.bottom)

            grad_props = D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES(
                D2D1_POINT_2F(*start_point), D2D1_POINT_2F(*end_point)
            )

            brush = c_void_p()
            hr = d2d_rt_create_linear_gradient_brush(self.render_target, grad_props, None, collection, brush)
            if hr != 0:
                com_release(collection)
                return

            try:
                if radius > 0:
                    geometry = self._create_rounded_rect_geometry(rect, radius)
                    try:
                        d2d_rt_fill_geometry(self.render_target, geometry, brush, None)
                    finally:
                        com_release(geometry)
                else:
                    d2d_rt_fill_rectangle(self.render_target, d2d_rect, brush)
            finally:
                com_release(brush)
        finally:
            com_release(collection)

    def draw_radial_gradient(
        self,
        rect: Rect,
        center_color: Color,
        outer_color: Color,
        center_x_ratio: float = 0.5,
        center_y_ratio: float = 0.5,
    ):
        if not self.render_target:
            return

        d2d_rect = self._to_d2d_rect(rect)
        stops = (D2D1_GRADIENT_STOP * 2)(
            D2D1_GRADIENT_STOP(0.0, self._color_to_d2d(center_color)),
            D2D1_GRADIENT_STOP(1.0, self._color_to_d2d(outer_color)),
        )

        hr, collection = d2d_rt_create_gradient_stop_collection(
            self.render_target, stops, 2, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP
        )
        if hr != 0:
            return

        try:
            center = D2D1_POINT_2F(
                d2d_rect.left + (d2d_rect.right - d2d_rect.left) * center_x_ratio,
                d2d_rect.top + (d2d_rect.bottom - d2d_rect.top) * center_y_ratio,
            )
            radius_x = (d2d_rect.right - d2d_rect.left) / 2
            radius_y = (d2d_rect.bottom - d2d_rect.top) / 2
            radius = max(radius_x, radius_y)

            grad_props = D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES(center, D2D1_POINT_2F(0, 0), radius, radius)

            brush = c_void_p()
            hr = d2d_rt_create_radial_gradient_brush(self.render_target, grad_props, None, collection, brush)
            if hr != 0:
                com_release(collection)
                return

            try:
                d2d_rt_fill_rectangle(self.render_target, d2d_rect, brush)
            finally:
                com_release(brush)
        finally:
            com_release(collection)

    def set_opacity(self, opacity: float):
        self._global_opacity = opacity

    def rotate(self, angle: float, center_x: float = 0.0, center_y: float = 0.0):
        if not self.render_target:
            return
        rad = math.radians(angle)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        s = self._scale
        cx = center_x * s
        cy = center_y * s
        tx = cx * (1 - cos_a) + cy * sin_a
        ty = cy * (1 - cos_a) - cx * sin_a
        m11, m12, m21, m22, m31, m32 = self._cur_transform
        self._apply_transform(
            (
                m11 * cos_a + m21 * sin_a,
                m12 * cos_a + m22 * sin_a,
                -m11 * sin_a + m21 * cos_a,
                -m12 * sin_a + m22 * cos_a,
                m11 * tx + m21 * ty + m31,
                m12 * tx + m22 * ty + m32,
            )
        )

    def translate(self, dx: float, dy: float):
        if not self.render_target:
            return
        s = self._scale
        sx = dx * s
        sy = dy * s
        m11, m12, m21, m22, m31, m32 = self._cur_transform
        self._apply_transform((m11, m12, m21, m22, m11 * sx + m21 * sy + m31, m12 * sx + m22 * sy + m32))

    def scale(self, sx: float, sy: float):
        if not self.render_target:
            return
        m11, m12, m21, m22, m31, m32 = self._cur_transform
        self._apply_transform((m11 * sx, m12 * sx, m21 * sy, m22 * sy, m31, m32))

    def set_transform(self, a: float, b: float, c: float, d: float, e: float, f: float):
        """直接设置 2D 仿射变换矩阵（与当前变换左乘组合）

        SVG matrix(a,b,c,d,e,f) 对应的仿射矩阵：
            | a  c  e |
            | b  d  f |
        D2D MATRIX_3X2_F(_11,_12,_21,_22,_31,_32) 对应：
            | _11  _21  _31 |
            | _12  _22  _32 |
        左乘 M * S 结果：
            _11 = m11*a + m21*b, _12 = m12*a + m22*b
            _21 = m11*c + m21*d, _22 = m12*c + m22*d
            _31 = m11*e + m21*f + m31, _32 = m12*e + m22*f + m32
        """
        if not self.render_target:
            return
        s = self._scale
        m11, m12, m21, m22, m31, m32 = self._cur_transform
        self._apply_transform(
            (
                m11 * a + m21 * b,
                m12 * a + m22 * b,
                m11 * c + m21 * d,
                m12 * c + m22 * d,
                m11 * (e * s) + m21 * (f * s) + m31,
                m12 * (e * s) + m22 * (f * s) + m32,
            )
        )

    def draw_blurred_rect(self, rect: Rect, blur_radius: float, color: Color):
        self.draw_shadow(rect, color, 0, 0, blur_radius)

    def draw_glow_effect(
        self, center_x: float, center_y: float, radius: float, glow_color: Color, intensity: float = 1.0
    ):
        glow_rect = Rect(center_x - radius, center_y - radius, radius * 2, radius * 2)
        outer_color = Color(glow_color.r, glow_color.g, glow_color.b, 0)
        center_a = int(glow_color.a * intensity * self._global_opacity)
        center_color = Color(glow_color.r, glow_color.g, glow_color.b, center_a)
        self.draw_radial_gradient(glow_rect, center_color, outer_color)

    def draw_shadow(
        self, rect: Rect, shadow_color: Color, offset_x: float = 2.0, offset_y: float = 2.0, blur_radius: float = 4.0
    ):
        shadow_rect = Rect(
            rect.x + offset_x - blur_radius,
            rect.y + offset_y - blur_radius,
            rect.width + blur_radius * 2,
            rect.height + blur_radius * 2,
        )
        outer_color = Color(shadow_color.r, shadow_color.g, shadow_color.b, 0)
        self.draw_radial_gradient(shadow_rect, shadow_color, outer_color)

    def create_path(self) -> "D2DPath":
        return D2DPath(self._custom_scale)

    def draw_path(
        self,
        path: "Path",
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
        linecap: Literal["round", "flat", "square"] = "round",
        linejoin: Literal["round", "miter", "bevel"] = "round",
    ):
        if not isinstance(path, D2DPath):
            raise TypeError(
                f"draw_path expects a Path created by this backend's create_path(), got {type(path).__name__}"
            )
        if not self.render_target:
            return

        if path._sink:
            path._finalize()

        if not path._geometry:
            return

        try:
            if fill_color:
                brush = self._get_solid_brush(fill_color)
                d2d_rt_fill_geometry(self.render_target, path._geometry, brush, None)
            if border_color:
                brush = self._get_solid_brush(border_color)
                stroke = self._get_stroke_style(linecap, linejoin)
                d2d_rt_draw_geometry(self.render_target, path._geometry, brush, self._s(border_width), stroke)
        except Exception as e:
            logger.debug("[D2D] draw_path error: %s", e)

    def clip_path(self, path: "Path"):
        """按路径几何裁剪后续绘制（几何蒙版层）。

        ``layerOptions`` 必须是 ``D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE``：
        几何蒙版层把内容画进独立的透明表面再按掩码合成，而 ClearType 文本的
        抗锯齿依赖下层不透明像素。用 ``D2D1_LAYER_OPTIONS_NONE`` 时层表面未
        初始化，层内所有 ClearType 文本（表格单元格、Avatar 首字母、Image
        占位文字等）都被 alpha 合成规则吞掉——表格只画出底色与分割线。
        该选项让层表面先清成透明黑，ClearType 文本可正确合成到层与下层。
        """
        if not isinstance(path, D2DPath):
            raise TypeError(
                f"clip_path expects a Path created by this backend's create_path(), got {type(path).__name__}"
            )
        if not self.render_target:
            return
        if path._sink:
            path._finalize()
        if not path._geometry:
            return
        layer = d2d_rt_create_layer(self.render_target, None)
        if not layer:
            return
        infinite = D2D1_RECT_F(-1e9, -1e9, 1e9, 1e9)
        identity = D2D1_MATRIX_3X2_F(1, 0, 0, 1, 0, 0)
        params = D2D1_LAYER_PARAMETERS(
            infinite,
            path._geometry,
            D2D1_ANTIALIAS_MODE_PER_PRIMITIVE,
            identity,
            1.0,
            None,
            D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE,
        )
        d2d_rt_push_layer(self.render_target, params, layer)
        self._clip_stack.append(layer)

    @property
    def cache_scale(self) -> float:
        """位图缓存缩放标识（逻辑像素 × 该值 = 缓存像素；D2D 上下文由 dpi_scale 携带）"""
        return self.dpi_scale

    def create_bitmap_cache(self, cache_id, width: float, height: float, draw_fn) -> bool:
        if not bitmap_cache_enabled():
            return False
        if cache_id in self._bitmap_cache:
            return True
        if not self.render_target:
            return False
        if len(self._bitmap_cache) >= 512:
            oldest_key = next(iter(self._bitmap_cache))
            com_release(self._bitmap_cache.pop(oldest_key))
        try:
            pw = int(self._s(width))
            ph = int(self._s(height))
            if pw <= 0 or ph <= 0:
                return False
            hr, bitmap_rt = d2d_rt_create_compatible_render_target(self.render_target, float(pw), float(ph))
            if hr != 0 or not bitmap_rt:
                return False
            # bitmap_rt 是独立的兼容 RT，brush 不能与主 RT 共享；但 stroke/text_format
            # 是工厂级对象，可以共享以避免重复创建。
            temp_brushes = {}
            try:
                d2d_rt_begin_draw(bitmap_rt)
                d2d_rt_clear(bitmap_rt, D2D1_COLOR_F(0, 0, 0, 0))
                cache_ctx = D2DGraphicsContext(
                    bitmap_rt,
                    dpi_scale=self.dpi_scale,
                    custom_scale=self._custom_scale,
                    brushes_cache=temp_brushes,
                    strokes_cache=self._cached_strokes,
                    text_formats_cache=self._cached_text_formats,
                    text_layouts_cache=self._cached_text_layouts,
                )
                draw_fn(cache_ctx)
                d2d_rt_end_draw(bitmap_rt)
                hr, bitmap = d2d_brt_get_bitmap(bitmap_rt)
                if hr != 0 or not bitmap:
                    return False
                self._bitmap_cache[cache_id] = bitmap
                return True
            finally:
                # 释放临时 brush（绑定到 bitmap_rt，随 RT 一起销毁）
                for b in temp_brushes.values():
                    com_release(b)
                com_release(bitmap_rt)
        except Exception:
            return False

    def draw_bitmap_cache(self, cache_id, rect, opacity: float = 1.0) -> bool:
        bitmap = self._bitmap_cache.get(cache_id)
        if not bitmap:
            return False
        try:
            dst = self._to_d2d_rect(rect)
            src = D2D1_RECT_F(0, 0, c_float(1e9), c_float(1e9))
            # 全局透明度（set_opacity，如入场/淡出）与调用方透明度相乘，
            # 否则位图缓存路径（Svg 图标等）不受 set_opacity 影响、不随容器淡入淡出
            effective_opacity = opacity * self._global_opacity
            d2d_rt_draw_bitmap(
                self.render_target, bitmap, dst, effective_opacity, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, src
            )
            return True
        except Exception:
            return False

    def invalidate_bitmap_cache(self, cache_id=None):
        if cache_id is None:
            for bmp in self._bitmap_cache.values():
                com_release(bmp)
            self._bitmap_cache.clear()
        elif cache_id in self._bitmap_cache:
            com_release(self._bitmap_cache.pop(cache_id))

    def dispose(self):
        # 仅释放临时上下文自己拥有的缓存；渲染器管理的共享缓存
        # （_owns_*_cache=False）由 D2DRenderer 在 cleanup/shutdown 时统一释放，
        # 避免每帧 end_paint → dispose 释放并重建所有 brush/stroke/text_format。
        if self._owns_brush_cache:
            for brush in self._cached_brushes.values():
                com_release(brush)
            self._cached_brushes.clear()
        if self._owns_stroke_cache:
            for ss in self._cached_strokes.values():
                com_release(ss)
            self._cached_strokes.clear()
        if self._owns_text_format_cache:
            for tf in self._cached_text_formats.values():
                com_release(tf)
            self._cached_text_formats.clear()
        if self._owns_text_layout_cache:
            self._cached_text_layouts.clear()
        if self._tabular_typography is not None:
            com_release(self._tabular_typography)
            self._tabular_typography = None


# ==================== Direct2D Renderer 实现 ====================


