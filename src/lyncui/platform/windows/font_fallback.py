"""
Windows GDI 字体回退 (Font Fallback) 工具
使用 GDI API 检测字体字形支持，实现跨字体的智能文本分段

跨平台的文本簇处理函数位于 core/text_utils.py
"""

import ctypes
from ctypes import c_void_p, windll
from functools import lru_cache
from typing import Dict, Optional, Tuple

from ...core import DEFAULT_FALLBACK_FAMILIES, Font
from ...core.text_utils import (
    find_emoji_font,
    split_into_clusters,
)

user32 = windll.user32
gdi32 = windll.gdi32

_glyph_cache: Dict[Tuple[str, int, bool, str], bool] = {}
_fallback_hfont_cache: Dict[Tuple[str, int, bool, int], int] = {}
_screen_dc_for_glyph: Optional[int] = None

# _split_text_by_font() 使用 @lru_cache 提供完整结果缓存
# 对静态文本（按钮标签、tab 标题等）一次 fallback，后续 O(1) 命中。
# ⚠ 容量必须大于"单帧同时绘制的不同文本数"：容量过小会导致每帧轮转整个
# 文本集合时 100% 未命中（LRU 抖动）。8192 可覆盖大页面/长列表的可见文本。
_SPLIT_TEXT_CACHE_SIZE = 8192


def _get_screen_dc():
    global _screen_dc_for_glyph
    if _screen_dc_for_glyph is None:
        _screen_dc_for_glyph = int(user32.GetDC(0))
    return _screen_dc_for_glyph


def _create_check_hfont(family: str, weight: int, italic: bool) -> int:
    key = (family, weight, italic, 134)
    if (existing := _fallback_hfont_cache.get(key)) is not None:
        return int(existing)

    w = weight if weight >= 100 else 400
    it = 1 if italic else 0
    font_size = -12

    hfont = gdi32.CreateFontW(font_size, 0, 0, 0, w, it, 0, 0, 134, 0, 0, 0, 0, family)
    if not hfont:
        hfont = gdi32.CreateFontW(font_size, 0, 0, 0, w, it, 0, 0, 0, 0, 0, 0, 0, family)
    if hfont:
        _fallback_hfont_cache[key] = hfont
    return hfont or 0


def _font_has_glyph(family: str, char: str, weight: int = 400, italic: bool = False) -> bool:
    if not char or not family:
        return False

    cache_key = (family, weight, italic, char)
    if (cached := _glyph_cache.get(cache_key)) is not None:
        return bool(cached)

    hfont = _create_check_hfont(family, weight, italic)
    if not hfont:
        _glyph_cache[cache_key] = False
        return False

    screen_dc = _get_screen_dc()
    gdi32.SaveDC(c_void_p(screen_dc))
    try:
        gdi32.SelectObject(c_void_p(screen_dc), c_void_p(hfont))

        glyph_index = ctypes.c_uint()
        result = gdi32.GetGlyphIndicesW(
            c_void_p(screen_dc), ctypes.c_wchar_p(char), 1, ctypes.byref(glyph_index), 0x0001
        )
        if result == 0xFFFFFFFF:
            has_glyph = False
        else:
            has_glyph = glyph_index.value != 0xFFFF

        _glyph_cache[cache_key] = has_glyph
        return has_glyph
    finally:
        gdi32.RestoreDC(c_void_p(screen_dc), -1)


def _get_fallback_chain(font: Font) -> tuple:
    if font.fallback_families:
        return tuple(font.fallback_families)
    return DEFAULT_FALLBACK_FAMILIES


@lru_cache(maxsize=_SPLIT_TEXT_CACHE_SIZE)
def _split_text_by_font(text: str, font: Font) -> tuple:
    if not text:
        return ()

    primary_family = font.family
    fallback_chain = _get_fallback_chain(font)
    weight = font.weight
    italic = font.italic

    # 先将文本拆分为字形簇，保持 emoji 序列完整
    clusters = split_into_clusters(text)

    segments = []
    current_family = primary_family
    current_segment = ""

    for cluster_type, cluster_text in clusters:
        if cluster_type == "emoji":
            # emoji 序列必须作为整体渲染，优先使用 emoji 字体
            if current_segment:
                segments.append((current_family, current_segment))
                current_segment = ""

            emoji_font = find_emoji_font(fallback_chain, primary_family)
            segments.append((emoji_font, cluster_text))
            current_family = primary_family
            continue

        # 普通字符：逐字符检查字体回退
        for char in cluster_text:
            if _font_has_glyph(current_family, char, weight, italic):
                current_segment += char
                continue

            if current_segment:
                segments.append((current_family, current_segment))
                current_segment = ""

            found = False
            for fb_family in fallback_chain:
                if _font_has_glyph(fb_family, char, weight, italic):
                    current_family = fb_family
                    current_segment = char
                    found = True
                    break

            if not found:
                current_family = primary_family
                current_segment = char

    if current_segment:
        segments.append((current_family, current_segment))

    return tuple(segments)


def _cleanup_glyph_cache():
    global _glyph_cache, _fallback_hfont_cache, _screen_dc_for_glyph
    _glyph_cache.clear()
    _split_text_by_font.cache_clear()
    for hfont in _fallback_hfont_cache.values():
        if hfont:
            gdi32.DeleteObject(c_void_p(hfont))
    _fallback_hfont_cache.clear()
    if _screen_dc_for_glyph is not None:
        user32.ReleaseDC(0, _screen_dc_for_glyph)
        _screen_dc_for_glyph = None
