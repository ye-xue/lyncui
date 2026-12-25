"""测试渲染系统抽象接口"""

from lyncui.core import DEFAULT_FALLBACK_FAMILIES, Color, Font, Rect
from lyncui.platform.rendering import IGraphicsContext

# ==================== Rect ====================


def test_rect_creation():
    r = Rect(10, 20, 100, 50)
    assert r.x == 10
    assert r.y == 20
    assert r.width == 100
    assert r.height == 50


def test_rect_edges():
    r = Rect(10, 20, 100, 50)
    assert r.left == 10
    assert r.top == 20
    assert r.right == 110
    assert r.bottom == 70


def test_rect_equality():
    assert Rect(10, 20, 100, 50) == Rect(10, 20, 100, 50)
    assert Rect(10, 20, 100, 50) != Rect(10, 20, 200, 50)


def test_rect_not_equals_non_rect():
    assert Rect(0, 0, 10, 10).__eq__("not_a_rect") is NotImplemented


def test_rect_float_edges():
    """预计算的 right/bottom 在浮点数坐标下正确"""
    r = Rect(10.5, 20.3, 100.7, 50.9)
    assert r.right == 10.5 + 100.7
    assert r.bottom == 20.3 + 50.9


def test_rect_zero_size():
    """零宽高矩形的 right/bottom 等于 x/y"""
    r = Rect(5, 10, 0, 0)
    assert r.right == 5
    assert r.bottom == 10


def test_rect_negative_coords():
    """负坐标下 right/bottom 仍正确"""
    r = Rect(-10, -20, 100, 50)
    assert r.right == 90
    assert r.bottom == 30


# ==================== Color ====================


def test_color_creation():
    c = Color(64, 158, 255)
    assert c.r == 64
    assert c.g == 158
    assert c.b == 255
    assert c.a == 255


def test_color_from_rgb():
    c = Color.from_rgb(255, 0, 0)
    assert c.r == 255
    assert c.g == 0
    assert c.b == 0
    assert c.a == 255


def test_color_from_rgba():
    c = Color.from_rgba(255, 0, 0, 128)
    assert c.r == 255
    assert c.g == 0
    assert c.b == 0
    assert c.a == 128


def test_color_from_hex():
    c = Color.from_hex("#409EFF")
    assert c.r == 64
    assert c.g == 158
    assert c.b == 255
    assert c.a == 255


def test_color_from_hex_short():
    """#RGB 缩写格式"""
    c = Color.from_hex("#fff")
    assert (c.r, c.g, c.b, c.a) == (255, 255, 255, 255)


def test_color_from_hex_with_alpha():
    """#RRGGBBAA 格式"""
    c = Color.from_hex("#409EFF80")
    assert (c.r, c.g, c.b) == (64, 158, 255)
    assert c.a == 128


def test_color_from_hex_rgb_func():
    """rgb(r,g,b) CSS 函数"""
    c = Color.from_hex("rgb(64, 158, 255)")
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 255)


def test_color_from_hex_rgba_func():
    """rgba(r,g,b,a) CSS 函数"""
    c = Color.from_hex("rgba(64, 158, 255, 100)")
    assert (c.r, c.g, c.b) == (64, 158, 255)
    assert c.a == 100


def test_color_from_hex_rgba_float_alpha():
    """rgba(r,g,b,a) 中 a 为 0.0-1.0 浮点（CSS 标准）"""
    c = Color.from_hex("rgba(0, 0, 0, 0.5)")
    assert (c.r, c.g, c.b) == (0, 0, 0)
    assert c.a == 128  # 0.5 * 255 ≈ 128


def test_color_from_hex_no_prefix():
    """无 # 前缀"""
    c = Color.from_hex("409EFF")
    assert (c.r, c.g, c.b) == (64, 158, 255)


def test_color_from_hex_passthrough_color():
    """Color 实例原样返回"""
    original = Color(1, 2, 3)
    assert Color.from_hex(original) is original


def test_color_from_hex_rejects_int():
    """int 等非字符串/元组输入应抛 ValueError（避免静默掩盖错误）"""
    import pytest

    with pytest.raises(ValueError):
        Color.from_hex(123)


def test_color_from_hex_rejects_bad_tuple_length():
    import pytest

    with pytest.raises(ValueError):
        Color.from_hex((1, 2, 3, 4, 5))


def test_color_to_rgb():
    c = Color(64, 158, 255)
    assert c.to_rgb() == (64, 158, 255)


def test_color_to_hex():
    c = Color(64, 158, 255)
    assert c.to_hex() == "#409eff"


def test_color_with_alpha():
    c = Color(64, 158, 255)
    c2 = c.with_alpha(100)
    assert (c2.r, c2.g, c2.b) == (64, 158, 255)
    assert c2.a == 100
    # 原对象不变
    assert c.a == 255


def test_color_lighten():
    c = Color(100, 100, 100)
    lighter = c.lighten(1.5)
    assert (lighter.r, lighter.g, lighter.b) == (150, 150, 150)


def test_color_lighten_clamps_to_255():
    c = Color(200, 200, 200)
    lighter = c.lighten(2.0)
    assert (lighter.r, lighter.g, lighter.b) == (255, 255, 255)


def test_color_darken():
    c = Color(100, 100, 100)
    darker = c.darken(0.5)
    assert (darker.r, darker.g, darker.b) == (50, 50, 50)


def test_color_hashable():
    """新增 __hash__（原 __eq__ 重写后需要配套 hash 才能用于集合/字典键）"""
    assert hash(Color(1, 2, 3)) == hash(Color(1, 2, 3))
    assert len({Color(1, 2, 3), Color(1, 2, 3)}) == 1


def test_color_from_tuple():
    c = Color.from_tuple((64, 158, 255))
    assert (c.r, c.g, c.b) == (64, 158, 255)


def test_color_equality():
    assert Color(10, 20, 30) == Color(10, 20, 30)
    assert Color(10, 20, 30) != Color(10, 20, 31)


def test_color_not_equals_non_color():
    assert Color(0, 0, 0).__eq__("not_a_color") is NotImplemented


# ==================== Color 单参数初始化 ====================


def test_color_init_from_hex_string():
    c = Color("#409EFF")
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 255)


def test_color_init_from_short_hex_string():
    c = Color("#fff")
    assert (c.r, c.g, c.b, c.a) == (255, 255, 255, 255)


def test_color_init_from_hex_string_with_alpha():
    c = Color("#409EFF80")
    assert (c.r, c.g, c.b) == (64, 158, 255)
    assert c.a == 128


def test_color_init_from_hex_string_without_prefix():
    c = Color("409EFF")
    assert (c.r, c.g, c.b) == (64, 158, 255)


def test_color_init_from_rgb_string():
    c = Color("rgb(64, 158, 255)")
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 255)


def test_color_init_from_rgba_string():
    c = Color("rgba(64, 158, 255, 0.5)")
    assert (c.r, c.g, c.b) == (64, 158, 255)
    assert c.a == 128


def test_color_init_from_tuple():
    c = Color((64, 158, 255))
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 255)


def test_color_init_from_list_with_alpha():
    c = Color([64, 158, 255, 100])
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 100)


def test_color_init_from_color_copies():
    original = Color(1, 2, 3, 4)
    copied = Color(original)
    assert copied == original
    assert copied is not original


def test_color_init_string_matches_from_hex():
    assert Color("#409EFF") == Color.from_hex("#409EFF")


def test_color_init_keyword_numeric():
    c = Color(r=64, g=158, b=255, a=100)
    assert (c.r, c.g, c.b, c.a) == (64, 158, 255, 100)


def test_color_init_rejects_no_args():
    import pytest

    with pytest.raises(ValueError):
        Color()


def test_color_init_rejects_single_int():
    """单个 int 有歧义（无法区分 r/g/b），应抛 ValueError"""
    import pytest

    with pytest.raises(ValueError):
        Color(123)


def test_color_init_rejects_partial_numeric():
    import pytest

    with pytest.raises(ValueError):
        Color(123, 45)


def test_color_init_rejects_bad_tuple_length():
    import pytest

    with pytest.raises(ValueError):
        Color((1, 2, 3, 4, 5))


def test_color_init_rejects_unsupported_text():
    import pytest

    with pytest.raises(ValueError):
        Color("not-a-color")


def test_color_toplevel_export():
    """Color 从 lyncui 顶层导出，且与 core.Color 为同一类"""
    from lyncui import Color as TopLevelColor

    assert TopLevelColor is Color


# ==================== Font ====================


def test_font_defaults():
    f = Font()
    assert f.family == "Microsoft YaHei"
    assert f.size == 14
    assert f.weight == 400
    assert f.italic is False
    assert f.underline is False
    assert f.strikeout is False


def test_font_custom():
    f = Font(family="Arial", size=16, weight=700, italic=True)
    assert f.family == "Arial"
    assert f.size == 16
    assert f.weight == 700
    assert f.italic is True


def test_font_equality():
    assert Font("Arial", 12) == Font("Arial", 12)
    assert Font("Arial", 12) != Font("Arial", 14)


def test_font_not_equals_non_font():
    assert Font().__eq__("not_a_font") is NotImplemented


# ==================== DEFAULT_FALLBACK_FAMILIES ====================


def test_default_fallback_families():
    assert "Microsoft YaHei" in DEFAULT_FALLBACK_FAMILIES
    assert "Segoe UI Emoji" in DEFAULT_FALLBACK_FAMILIES


# ==================== IGraphicsContext ====================


def test_igraphics_context_is_abstract():
    """确保 IGraphicsContext 不能直接实例化"""
    import pytest

    with pytest.raises(TypeError):
        IGraphicsContext()


# ==================== @final 装饰器测试 ====================


def test_rect_is_final():
    """Rect 标记为 @final（类型检查器层面禁止继承）"""
    assert getattr(Rect, "__final__", False) is True


def test_color_is_final():
    """Color 标记为 @final"""
    assert getattr(Color, "__final__", False) is True


def test_font_is_final():
    """Font 标记为 @final"""
    assert getattr(Font, "__final__", False) is True


# ==================== IRenderer / Path 契约 ====================


def test_irenderer_has_no_create_context():
    """create_context 已从接口移除：D2D 无法脱离窗口提供真实上下文，
    独立上下文统一走 create_measure_context。"""
    from lyncui.platform.rendering import IRenderer

    assert not hasattr(IRenderer, "create_context")


def test_path_is_abstract():
    """Path 已改为 ABC，不能直接实例化。"""
    import pytest

    from lyncui.platform.rendering import Path

    with pytest.raises(TypeError):
        Path()


def test_path_declares_full_abstract_surface():
    from lyncui.platform.rendering import Path

    assert Path.__abstractmethods__ == {
        "move_to",
        "line_to",
        "arc_to",
        "bezier_to",
        "add_rect",
        "add_ellipse",
        "add_polygon",
        "close",
        "dispose",
    }


def test_measure_text_declared_float_contract():
    """IGraphicsContext.measure_text 的返回契约必须是浮点二元组。"""
    # rendering.py 使用 `from __future__ import annotations`，注解以字符串保存；
    # 且 Font 仅在 TYPE_CHECKING 下导入，故直接断言注解文本（不可用 get_type_hints）。
    assert IGraphicsContext.measure_text.__annotations__["return"] == "Tuple[float, float]"
