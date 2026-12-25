"""theme 公共导出面（A13）：颜色工具只保留 ``Color`` 一套 API。"""

import pytest

import lyncui.theme as theme


def test_alpha_and_mix_not_exported():
    assert "alpha" not in theme.__all__
    assert "mix" not in theme.__all__
    with pytest.raises(ImportError):
        from lyncui.theme import alpha  # noqa: F401


def test_palette_generators_still_exported():
    assert "generate_palette" in theme.__all__
    assert "generate_neutral_palette" in theme.__all__


def test_color_api_is_the_replacement():
    from lyncui.core import Color

    assert Color(255, 0, 0).with_alpha(0.5).a == 128
    assert Color(0, 0, 0).mix(Color(255, 255, 255), 0.5).r == 128
