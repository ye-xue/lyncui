"""测试字体回退功能

本测试覆盖：
1. Font dataclass 的 fallback_families 字段和默认值
2. DEFAULT_FALLBACK_FAMILIES 常量
3. _get_fallback_chain() 回退链构建
4. _font_has_glyph() 字形检测
5. _split_text_by_font() 文本分段
6. D2D Renderer measure_text 字体回退
7. 缓存清理
8. 边界条件
"""

import sys

import pytest

from lyncui.core import DEFAULT_FALLBACK_FAMILIES, Font

# 检测 Windows 专用模块是否可用
_WINDOWS_FONT_FALLBACK_AVAILABLE = sys.platform == "win32"
try:
    from lyncui.platform.windows.font_fallback import (
        _cleanup_glyph_cache,
        _font_has_glyph,
        _get_fallback_chain,
        _glyph_cache,
        _split_text_by_font,
    )
except ImportError:
    _WINDOWS_FONT_FALLBACK_AVAILABLE = False

requires_windows = pytest.mark.skipif(
    not _WINDOWS_FONT_FALLBACK_AVAILABLE,
    reason="windows_font_fallback 仅在 Windows 平台可用",
)


class TestFontDataclass:
    def test_default_fallback_families_empty(self):
        font = Font()
        assert font.fallback_families == ()

    def test_default_fallback_families_empty_explicit(self):
        font = Font(family="Consolas", size=16, weight=700, italic=True)
        assert font.fallback_families == ()

    def test_custom_fallback_families(self):
        font = Font(fallback_families=("Arial", "SimSun"))
        assert font.fallback_families == ("Arial", "SimSun")

    def test_custom_fallback_single(self):
        font = Font(fallback_families=("Microsoft YaHei",))
        assert font.fallback_families == ("Microsoft YaHei",)

    def test_default_fields_unchanged(self):
        font = Font()
        assert font.family == "Microsoft YaHei"
        assert font.size == 14
        assert font.weight == 400
        assert font.italic is False
        assert font.underline is False
        assert font.strikeout is False

    def test_equality_with_same_fallback(self):
        f1 = Font(family="Arial", fallback_families=("SimSun",))
        f2 = Font(family="Arial", fallback_families=("SimSun",))
        assert f1 == f2

    def test_inequality_different_fallback(self):
        f1 = Font(family="Arial", fallback_families=("SimSun",))
        f2 = Font(family="Arial", fallback_families=("Microsoft YaHei",))
        assert f1 != f2

    def test_inequality_fallback_vs_no_fallback(self):
        f1 = Font(family="Arial", fallback_families=("SimSun",))
        f2 = Font(family="Arial")
        assert f1 != f2


class TestDefaultFallbackFamilies:
    def test_not_empty(self):
        assert len(DEFAULT_FALLBACK_FAMILIES) > 0

    def test_is_tuple(self):
        assert isinstance(DEFAULT_FALLBACK_FAMILIES, tuple)

    def test_contains_microsoft_ya_hei(self):
        assert "Microsoft YaHei" in DEFAULT_FALLBACK_FAMILIES

    def test_contains_emoji_font(self):
        assert "Segoe UI Emoji" in DEFAULT_FALLBACK_FAMILIES

    def test_contains_symbol_font(self):
        assert "Segoe UI Symbol" in DEFAULT_FALLBACK_FAMILIES

    def test_contains_fallback_sans(self):
        assert "Arial" in DEFAULT_FALLBACK_FAMILIES

    def test_from_core(self):
        from lyncui.core import DEFAULT_FALLBACK_FAMILIES as df

        assert df == DEFAULT_FALLBACK_FAMILIES


@requires_windows
class TestGetFallbackChain:
    def test_returns_default_when_empty(self):
        font = Font(family="Arial")
        chain = _get_fallback_chain(font)
        assert chain == DEFAULT_FALLBACK_FAMILIES

    def test_returns_custom_when_specified(self):
        custom = ("SimSun", "KaiTi")
        font = Font(family="Arial", fallback_families=custom)
        chain = _get_fallback_chain(font)
        assert chain == custom

    def test_custom_chain_overrides_default(self):
        custom = ("SimSun",)
        font = Font(family="Arial", fallback_families=custom)
        chain = _get_fallback_chain(font)
        assert chain == custom
        assert chain != DEFAULT_FALLBACK_FAMILIES


@requires_windows
class TestFontHasGlyph:
    def test_ascii_char_present(self):
        assert _font_has_glyph("Consolas", "A") is True
        assert _font_has_glyph("Microsoft YaHei", "A") is True

    def test_cjk_char_in_cjk_font(self):
        assert _font_has_glyph("Microsoft YaHei", "\u4e2d") is True

    def test_empty_char_returns_false(self):
        assert _font_has_glyph("Consolas", "") is False

    def test_empty_family_returns_false(self):
        assert _font_has_glyph("", "A") is False

    def test_numeric_char_present(self):
        assert _font_has_glyph("Consolas", "1") is True
        assert _font_has_glyph("Arial", "9") is True

    def test_symbol_chars_present(self):
        for ch in ("!", "@", "#", "$", "%", " ", "."):
            assert _font_has_glyph("Arial", ch) is True, f"Arial should have '{ch}'"

    def test_result_is_cached(self):
        _glyph_cache.clear()
        _font_has_glyph("Consolas", "A", 400, False)
        cache_key = ("Consolas", 400, False, "A")
        assert cache_key in _glyph_cache
        assert _glyph_cache[cache_key] is True

    def test_mixed_weight_and_italic_in_cache(self):
        _glyph_cache.clear()
        _font_has_glyph("Consolas", "A", 400, False)
        _font_has_glyph("Consolas", "A", 700, False)
        _font_has_glyph("Consolas", "A", 400, True)
        assert ("Consolas", 400, False, "A") in _glyph_cache
        assert ("Consolas", 700, False, "A") in _glyph_cache
        assert ("Consolas", 400, True, "A") in _glyph_cache


@requires_windows
class TestSplitTextByFont:
    def test_empty_text_returns_empty(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("", font)
        assert result == ()

    def test_pure_ascii_no_fallback_needed(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("Hello World", font)
        assert len(result) == 1
        assert result[0][0] == "Consolas"
        assert result[0][1] == "Hello World"

    def test_pure_cjk_with_cjk_font(self):
        font = Font(family="Microsoft YaHei")
        result = _split_text_by_font("\u4f60\u597d\u4e16\u754c", font)
        assert len(result) == 1
        assert result[0][0] == "Microsoft YaHei"

    def test_single_character(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("X", font)
        assert len(result) == 1
        assert result[0][1] == "X"

    def test_all_segments_concatenate_to_original(self):
        font = Font(family="Consolas")
        text = "Hello\u4f60\u597dWorld\u4e16\u754c123"
        result = _split_text_by_font(text, font)
        reconstructed = "".join(seg[1] for seg in result)
        assert reconstructed == text

    def test_no_duplicate_families_adjacent(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("ABC DEF", font)
        assert len(result) == 1

    def test_segments_are_tuples(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("Test", font)
        for seg in result:
            assert isinstance(seg, tuple)
            assert len(seg) == 2
            assert isinstance(seg[0], str)
            assert isinstance(seg[1], str)

    def test_custom_fallback_chain(self):
        font = Font(family="Consolas", fallback_families=("Arial",))
        result = _split_text_by_font("Hello", font)
        assert result[0][0] == "Consolas"

    def test_mixed_emoji_text(self):
        font = Font(family="Consolas")
        text = "Hello \u2605 World"
        result = _split_text_by_font(text, font)
        reconstructed = "".join(seg[1] for seg in result)
        assert reconstructed == text


@pytest.fixture(scope="module")
def _d2d_renderer():
    from lyncui.platform.windows.d2d_renderer import DIRECT2D_AVAILABLE, D2DRenderer

    if not DIRECT2D_AVAILABLE:
        pytest.skip("Direct2D 不可用")
    renderer = D2DRenderer()
    yield renderer
    renderer.shutdown()


@requires_windows
class TestD2DMeasureText:
    def test_measure_ascii_text(self, _d2d_renderer):
        font = Font(family="Consolas", size=14)
        w, h = _d2d_renderer.measure_text("Hello", font)
        assert w > 0
        assert h > 0

    def test_measure_empty_text(self, _d2d_renderer):
        font = Font(family="Consolas")
        w, h = _d2d_renderer.measure_text("", font)
        assert w == 0
        assert h == 0

    def test_measure_mixed_text(self, _d2d_renderer):
        font = Font(family="Consolas", size=14)
        w, h = _d2d_renderer.measure_text("Hello\u4f60\u597dWorld", font)
        assert w > 0
        assert h > 0

    def test_measure_single_char(self, _d2d_renderer):
        font = Font(family="Consolas", size=14)
        w_single, _ = _d2d_renderer.measure_text("A", font)
        w_double, _ = _d2d_renderer.measure_text("AB", font)
        assert w_double > w_single

    def test_measure_with_fallback_font(self, _d2d_renderer):
        font = Font(family="Consolas", size=14, fallback_families=("Microsoft YaHei",))
        w, h = _d2d_renderer.measure_text("Hello\u4f60\u597d", font)
        assert w > 0
        assert h > 0

    def test_measure_bold_italic(self, _d2d_renderer):
        font = Font(family="Consolas", size=14, weight=700, italic=True)
        w, h = _d2d_renderer.measure_text("Hello", font)
        assert w > 0
        assert h > 0


@requires_windows
class TestEdgeCases:
    def test_very_long_text_measure(self, _d2d_renderer):
        font = Font(family="Consolas", size=14)
        long_text = "A" * 1000
        w, h = _d2d_renderer.measure_text(long_text, font)
        assert w > 0
        assert h > 0

    def test_unicode_special_chars(self):
        font = Font(family="Consolas")
        text = "\u00a9\u00ae\u2122\u00b0\u00b1\u00bd"
        result = _split_text_by_font(text, font)
        reconstructed = "".join(seg[1] for seg in result)
        assert reconstructed == text

    def test_newline_tab_in_text(self):
        font = Font(family="Consolas")
        text = "Line1\nLine2\tTab"
        result = _split_text_by_font(text, font)
        reconstructed = "".join(seg[1] for seg in result)
        assert reconstructed == text

    def test_only_whitespace(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("   \t  ", font)
        assert len(result) >= 1

    def test_multiple_fonts_in_result(self):
        font = Font(family="Consolas")
        result = _split_text_by_font("Test String", font)
        for family, segment in result:
            assert family
            assert isinstance(family, str)
            assert segment

    def test_fallback_chain_does_not_include_primary(self):
        font = Font(family="Consolas")
        chain = _get_fallback_chain(font)
        assert "Consolas" not in chain


@requires_windows
class TestCacheCleanup:
    def test_glyph_cache_can_be_cleared(self):
        _glyph_cache.clear()
        _font_has_glyph("Consolas", "A")
        assert len(_glyph_cache) > 0
        _cleanup_glyph_cache()
        assert len(_glyph_cache) == 0

    def test_glyph_cache_fills_on_use(self):
        _glyph_cache.clear()
        assert len(_glyph_cache) == 0
        _font_has_glyph("Consolas", "X")
        assert len(_glyph_cache) > 0
