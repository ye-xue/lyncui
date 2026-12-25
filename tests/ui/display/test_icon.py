"""测试 Icon 图标组件"""

from lyncui.core import Color
from lyncui.ui import BoxConstraints
from lyncui.ui.display.icon import Icon
from lyncui.ui.display.svg import Svg


def _svg(d, **attrs):
    parts = []
    for k, v in attrs.items():
        parts.append(f'{k}="{v}"')
    attr_str = " ".join(parts)
    if attr_str:
        attr_str = " " + attr_str
    return f'<svg viewBox="0 0 24 24"{attr_str}><path d="{d}"/></svg>'


class TestIcon:
    def test_default(self):
        i = Icon()
        assert i.text == ""
        assert i.paths == []
        assert i.size == 16
        assert i.view_box_size == 24.0

    def test_text_icon(self):
        i = Icon(text="🏠", size=32, color=Color.from_hex("#1890ff"))
        assert i.text == "🏠"
        assert i.paths == []
        assert i.size == 32

    def test_svg_shortcut_creates_svg_widget(self):
        i = Icon(svg=_svg("M12 2L2 22h20L12 2z"), size=20, color=Color.from_hex("#666"))
        assert i.text == ""
        assert len(i.paths) == 1
        assert i.paths[0] == "M12 2L2 22h20L12 2z"
        # 验证 Svg 子组件被创建
        w = i._get_svg_widget()
        assert w is not None
        assert isinstance(w, Svg)

    def test_svg_multi_path(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2z"/><path d="M12 6a1 1 0 0 0-1 1v6a1 1 0 0 0 2 0V7a1 1 0 0 0-1-1z"/></svg>'
        i = Icon(svg=svg, size=24, color=Color.from_hex("#1890ff"))
        assert len(i.paths) == 2

    def test_svg_view_box(self):
        i = Icon(svg='<svg viewBox="0 0 512 512"><path d="M128 64l384 192-384 192z"/></svg>', size=48)
        assert i.view_box_size == 512.0
        assert i.view_box_x == 0.0
        assert i.view_box_y == 0.0
        assert i.size == 48

    def test_svg_view_box_with_offset(self):
        i = Icon(svg='<svg viewBox="64 64 896 896"><path d="M946.5 505z"/></svg>', size=24)
        assert i.view_box_size == 896.0
        assert i.view_box_x == 64.0
        assert i.view_box_y == 64.0

    def test_color_default(self):
        i = Icon()
        assert i._color != ""

    def test_preferred_size(self):
        i = Icon(size=32)
        pref = i.get_preferred_size()
        assert pref == (32, 32)

    def test_layout_respects_constraints(self):
        i = Icon(size=32)
        constraints = BoxConstraints(min_width=0, max_width=20, min_height=0, max_height=20)
        w, h = i.layout(constraints)
        assert w <= 20
        assert h <= 20

    def test_layout_min_constraints(self):
        i = Icon(size=16)
        constraints = BoxConstraints(min_width=24, max_width=40, min_height=24, max_height=40)
        w, h = i.layout(constraints)
        assert w >= 24
        assert h >= 24

    def test_hit_test(self):
        i = Icon(size=32)
        # 通过 set_bounds_internal 布局到 (10, 10)，绝对坐标由 offset 链惰性计算
        i.set_bounds_internal(10, 10, 32, 32)
        assert i.hit_test(10, 10) is True
        assert i.hit_test(41, 41) is True
        assert i.hit_test(42, 42) is False
        assert i.hit_test(9, 9) is False

    def test_svg_widget_child(self):
        """测试通过子组件方式使用 Svg"""
        svg_widget = Svg(svg=_svg("M12 2L2 22h20L12 2z"), color=Color.from_hex("#666"))
        i = Icon(size=24)
        i.add_child(svg_widget)
        w = i._get_svg_widget()
        assert w is svg_widget

    def test_svg_property_setter(self):
        """测试 svg 属性 setter"""
        i = Icon(size=24)
        assert i.svg == ""
        i.svg = _svg("M12 2z")
        assert i.svg == _svg("M12 2z")
        assert i._get_svg_widget() is not None

    def test_color_syncs_to_svg_widget(self):
        """测试颜色同步到 Svg 子组件"""
        i = Icon(svg=_svg("M12 2z"), size=24, color=Color.from_hex("#ff0000"))
        assert i._get_svg_widget().color == Color.from_hex("#ff0000")
        i.color = Color.from_hex("#00ff00")
        assert i._get_svg_widget().color == Color.from_hex("#00ff00")


class TestIconPropertyReactivity:
    def test_set_icon_size(self):
        i = Icon(size=16)
        assert i.size == 16
        i.size = 32
        assert i.size == 32

    def test_set_color(self):
        i = Icon(color=Color.from_hex("#ff0000"))
        assert i.color == Color.from_hex("#ff0000")
        i.color = Color.from_hex("#00ff00")
        assert i.color == Color.from_hex("#00ff00")

    def test_default_color(self):
        i = Icon()
        assert i.color != ""

    def test_size_0(self):
        i = Icon(size=0)
        assert i.size == 0
        pref = i.get_preferred_size()
        assert pref == (0, 0)

    def test_large_size(self):
        i = Icon(size=512)
        assert i.size == 512

    def test_viewbox_larger_than_size(self):
        i = Icon(svg='<svg viewBox="0 0 512 512"><path d="M128 64z"/></svg>', size=16)
        assert i.view_box_size == 512.0
        assert i.size == 16


class TestIconCacheId:
    def test_cache_id_text_icon(self):
        i = Icon(text="X", size=16, color=Color.from_hex("#333"))
        cid = i._cache_id()
        assert isinstance(cid, tuple)
        assert cid[0] == "bmp"
        assert cid[2] == 16
        assert Color.from_hex("#333") in cid

    def test_cache_id_svg_icon(self):
        i = Icon(svg=_svg("M12 2z"), size=24, color=Color.from_hex("#1890ff"))
        cid = i._cache_id()
        assert isinstance(cid, tuple)
        assert cid[0] == "bmp"
        assert cid[2] == 24
        assert Color.from_hex("#1890ff") in cid

    def test_cache_id_different_size_different(self):
        i1 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#333"))
        i2 = Icon(svg=_svg("M12 2z"), size=24, color=Color.from_hex("#333"))
        assert i1._cache_id() != i2._cache_id()

    def test_cache_id_different_color_different(self):
        i1 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#333"))
        i2 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#666"))
        assert i1._cache_id() != i2._cache_id()

    def test_cache_id_different_svg_different(self):
        i1 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#333"))
        i2 = Icon(svg=_svg("M0 0L10 10z"), size=16, color=Color.from_hex("#333"))
        assert i1._cache_id() != i2._cache_id()

    def test_cache_id_same_params_same(self):
        i1 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#333"))
        i2 = Icon(svg=_svg("M12 2z"), size=16, color=Color.from_hex("#333"))
        assert i1._cache_id() == i2._cache_id()
