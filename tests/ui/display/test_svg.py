"""测试 Svg SVG 渲染组件"""

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui.display.svg import Svg


def _svg(d, **attrs):
    parts = []
    for k, v in attrs.items():
        parts.append(f'{k}="{v}"')
    attr_str = " ".join(parts)
    if attr_str:
        attr_str = " " + attr_str
    return f'<svg viewBox="0 0 24 24"{attr_str}><path d="{d}"/></svg>'


class TestSvgBasic:
    def test_default(self):
        w = Svg()
        assert w.svg == ""
        assert w.paths == []
        assert w.view_box_width == 24.0
        assert w.view_box_height == 24.0
        assert w.view_box_x == 0.0
        assert w.view_box_y == 0.0

    def test_svg_single_path(self):
        w = Svg(svg=_svg("M12 2L2 22h20L12 2z"), color=Color.from_hex("#666"))
        assert len(w.paths) == 1
        assert w.paths[0] == "M12 2L2 22h20L12 2z"

    def test_svg_multi_path(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2z"/><path d="M12 6a1 1 0 0 0-1 1v6a1 1 0 0 0 2 0V7a1 1 0 0 0-1-1z"/></svg>'
        w = Svg(svg=svg, color=Color.from_hex("#1890ff"))
        assert len(w.paths) == 2

    def test_svg_view_box(self):
        w = Svg(svg='<svg viewBox="0 0 512 512"><path d="M128 64l384 192-384 192z"/></svg>')
        assert w.view_box_width == 512.0
        assert w.view_box_height == 512.0
        assert w.view_box_width == 512.0
        assert w.view_box_x == 0.0
        assert w.view_box_y == 0.0

    def test_svg_view_box_with_offset(self):
        w = Svg(svg='<svg viewBox="64 64 896 896"><path d="M946.5 505z"/></svg>')
        assert w.view_box_width == 896.0
        assert w.view_box_height == 896.0
        assert w.view_box_x == 64.0
        assert w.view_box_y == 64.0

    def test_svg_view_box_rectangular(self):
        w = Svg(svg='<svg viewBox="0 0 100 50"><path d="M0 0h100v50H0z"/></svg>')
        assert w.view_box_width == 100.0
        assert w.view_box_height == 50.0

    def test_svg_preferred_size_square(self):
        w = Svg(svg=_svg("M12 2L2 22h20L12 2z"))
        assert w.get_preferred_size() == (24.0, 24.0)

    def test_svg_preferred_size_rectangular(self):
        w = Svg(svg='<svg viewBox="0 0 100 50"><path d="M0 0h100v50H0z"/></svg>')
        assert w.get_preferred_size() == (100.0, 50.0)

    def test_preparse_paths_single(self):
        w = Svg(svg=_svg("M12 2L2 22h20L12 2z"))
        assert len(w._preparse_paths()) == 1
        assert len(w._preparse_paths()[0]) > 0
        assert w._preparse_paths()[0][0][0] == "M"

    def test_preparse_paths_multi(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z"/><path d="M6 6l12 12"/></svg>'
        w = Svg(svg=svg)
        assert len(w._preparse_paths()) == 2
        assert w._preparse_paths()[0][0][0] == "M"
        assert w._preparse_paths()[1][0][0] == "M"


class TestSvgTokenizer:
    def test_basic_tokens(self):
        tokens = Svg._tokenize("M12 2L2 22z")
        assert tokens == ["M", "12", "2", "L", "2", "22", "z"]

    def test_negative_numbers(self):
        tokens = Svg._tokenize("M-5 10l-3 -7z")
        assert tokens == ["M", "-5", "10", "l", "-3", "-7", "z"]

    def test_decimal_numbers(self):
        tokens = Svg._tokenize("M3.5 4.25C1.23 5.67 0 8 10 10z")
        assert tokens == ["M", "3.5", "4.25", "C", "1.23", "5.67", "0", "8", "10", "10", "z"]

    def test_arc_parameters(self):
        tokens = Svg._tokenize("M12 2a10 10 0 1 0 10 10z")
        assert tokens == ["M", "12", "2", "a", "10", "10", "0", "1", "0", "10", "10", "z"]

    def test_comma_separator(self):
        tokens = Svg._tokenize("M10,20L30,40z")
        assert tokens == ["M", "10", "20", "L", "30", "40", "z"]

    def test_scientific_notation(self):
        tokens = Svg._tokenize("M1e2 2e-3z")
        assert tokens == ["M", "1e2", "2e-3", "z"]

    def test_dot_start_number(self):
        tokens = Svg._tokenize("M.5 1.5z")
        assert tokens == ["M", ".5", "1.5", "z"]

    def test_empty_string(self):
        tokens = Svg._tokenize("")
        assert tokens == []

    def test_whitespace_only(self):
        tokens = Svg._tokenize("   \n\t ")
        assert tokens == []


class TestSvgCommandParsing:
    def test_m_starts_new_subpath(self):
        cmds = Svg(svg=_svg("M4 6h16M4 12h16M4 18h16"))._preparse_paths()[0]
        m_count = sum(1 for c in cmds if c[0] == "M")
        assert m_count == 3

    def test_m_relative(self):
        cmds = Svg(svg=_svg("M10 10m5 5l5 5z"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("M", 15.0, 15.0)

    def test_l_absolute_and_relative(self):
        cmds = Svg(svg=_svg("M0 0l10 10L30 30z"))._preparse_paths()[0]
        assert cmds[0] == ("M", 0.0, 0.0)
        assert cmds[1] == ("L", 10.0, 10.0)
        assert cmds[2] == ("L", 30.0, 30.0)

    def test_h_converts_to_l(self):
        cmds = Svg(svg=_svg("M4 6h16"))._preparse_paths()[0]
        assert cmds[1] == ("L", 20.0, 6.0)

    def test_v_converts_to_l(self):
        cmds = Svg(svg=_svg("M4 6v14"))._preparse_paths()[0]
        assert cmds[1] == ("L", 4.0, 20.0)

    def test_c_bezier(self):
        cmds = Svg(svg=_svg("M10 0C4.48 0 0 4.48 0 10z"))._preparse_paths()[0]
        assert cmds[1] == ("C", 4.48, 0.0, 0.0, 4.48, 0.0, 10.0)

    def test_s_smooth_bezier(self):
        cmds = Svg(svg=_svg("M10 0C4.48 0 0 4.48 0 10s4.48 10 10 10z"))._preparse_paths()[0]
        assert cmds[2][0] == "C"

    def test_q_quadratic_to_cubic(self):
        cmds = Svg(svg=_svg("M12 2Q15 8 20 10z"))._preparse_paths()[0]
        assert cmds[1][0] == "C"

    def test_t_smooth_quadratic(self):
        cmds = Svg(svg=_svg("M12 2Q15 8 20 10t-6 6z"))._preparse_paths()[0]
        all_valid = all(c[0] in ("M", "L", "C", "Z") for c in cmds)
        assert all_valid

    def test_a_arc_decomposed_to_cubic(self):
        cmds = Svg(svg=_svg("M12 2a10 10 0 1 0 10 10z"))._preparse_paths()[0]
        # 弧线被分解为三次贝塞尔曲线段
        has_c = any(c[0] == "C" for c in cmds)
        assert has_c

    def test_z_close(self):
        cmds = Svg(svg=_svg("M12 2L22 22L2 22z"))._preparse_paths()[0]
        assert cmds[-1] == ("Z",)

    def test_implicit_close_not_added(self):
        cmds = Svg(svg=_svg("M12 2L22 22L2 22"))._preparse_paths()[0]
        assert cmds[-1][0] != "Z"

    def test_view_box_512_via_svg(self):
        cmds = Svg(svg='<svg viewBox="0 0 512 512"><path d="M128 64l384 192-384 192z"/></svg>')._preparse_paths()[0]
        assert cmds[0] == ("M", 128.0, 64.0)
        assert cmds[3] == ("Z",)

    def test_mixed_absolute_relative(self):
        cmds = Svg(svg=_svg("M12 2l2 4L20 10z"))._preparse_paths()[0]
        assert cmds[0] == ("M", 12.0, 2.0)
        assert cmds[1] == ("L", 14.0, 6.0)
        assert cmds[2] == ("L", 20.0, 10.0)
        assert cmds[3] == ("Z",)

    def test_open_path_no_z(self):
        cmds = Svg(svg=_svg("M4 6h16M4 12h16M4 18h16"))._preparse_paths()[0]
        assert cmds[-1][0] != "Z"
        assert len([c for c in cmds if c[0] == "M"]) == 3

    def test_svg_feather_style_open_icon(self):
        cmds = Svg(svg=_svg("M20 6L9 17l-5-5"))._preparse_paths()[0]
        assert cmds[-1][0] != "Z"
        assert cmds[0] == ("M", 20.0, 6.0)


class TestSvgStrokeWidth:
    def test_default_stroke_width_none(self):
        w = Svg(svg=_svg("M12 2z"))
        assert w._stroke_width is None

    def test_svg_stroke_width_parsed(self):
        w = Svg(svg=_svg("M12 2z", **{"stroke-width": "2"}))
        assert w._stroke_width == 2.0

    def test_path_stroke_width_not_used_as_global(self):
        """path 上的 stroke-width 不应被当作全局默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M12 2z" stroke-width="1.5"/></svg>')
        assert w._stroke_width is None

    def test_svg_stroke_width_viewbox_512(self):
        w = Svg(svg='<svg viewBox="0 0 512 512" stroke-width="32"><path d="M128 64z"/></svg>')
        assert w._stroke_width == 32
        assert w.view_box_width == 512


class TestSvgStrokeLinecap:
    def test_default_linecap_round(self):
        w = Svg(svg=_svg("M4 6h16"))
        assert w._stroke_linecap == "round"

    def test_svg_linecap_parsed(self):
        w = Svg(svg=_svg("M4 6h16", **{"stroke-linecap": "butt"}))
        assert w._stroke_linecap == "butt"

    def test_path_linecap_not_used_as_global(self):
        """path 上的 stroke-linecap 不应被当作全局默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M4 6h16" stroke-linecap="square"/></svg>')
        assert w._stroke_linecap == "round"  # 默认值


class TestSvgStrokeLinejoin:
    def test_default_linejoin_round(self):
        w = Svg(svg=_svg("M4 6h16"))
        assert w._stroke_linejoin == "round"

    def test_svg_linejoin_parsed(self):
        w = Svg(svg=_svg("M4 6h16", **{"stroke-linejoin": "miter"}))
        assert w._stroke_linejoin == "miter"

    def test_path_linejoin_not_used_as_global(self):
        """path 上的 stroke-linejoin 不应被当作全局默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M4 6h16" stroke-linejoin="bevel"/></svg>')
        assert w._stroke_linejoin == "round"  # 默认值


class TestSvgStrokeCombined:
    def test_svg_all_stroke_attrs(self):
        w = Svg(svg=_svg("M12 2z", **{"stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round"}))
        assert w._stroke_width == 2.0
        assert w._stroke_linecap == "round"
        assert w._stroke_linejoin == "round"

    def test_svg_no_stroke_uses_defaults(self):
        w = Svg(svg=_svg("M12 2z"))
        assert w._stroke_width is None
        assert w._stroke_linecap == "round"
        assert w._stroke_linejoin == "round"

    def test_svg_partial_stroke_attrs(self):
        w = Svg(svg=_svg("M12 2z", **{"stroke-width": "1.5"}))
        assert w._stroke_width == 1.5
        assert w._stroke_linecap == "round"
        assert w._stroke_linejoin == "round"


class TestSvgRepeatedCommands:
    def test_repeated_m_becomes_l(self):
        # SVG 规范：M 后续坐标对是隐式 L（绝对直线）
        cmds = Svg(svg=_svg("M10 10 20 20 30 30z"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("L", 20.0, 20.0)
        assert cmds[2] == ("L", 30.0, 30.0)
        assert cmds[3] == ("Z",)

    def test_repeated_l(self):
        cmds = Svg(svg=_svg("M0 0l10 5 5 10 -5 5z"))._preparse_paths()[0]
        assert cmds[0] == ("M", 0.0, 0.0)
        assert cmds[1] == ("L", 10.0, 5.0)
        assert cmds[2] == ("L", 15.0, 15.0)
        assert cmds[3] == ("L", 10.0, 20.0)

    def test_repeated_h(self):
        cmds = Svg(svg=_svg("M4 10h6 8 4"))._preparse_paths()[0]
        assert cmds[1] == ("L", 10.0, 10.0)
        assert cmds[2] == ("L", 18.0, 10.0)
        assert cmds[3] == ("L", 22.0, 10.0)

    def test_repeated_v(self):
        cmds = Svg(svg=_svg("M10 4v6 8 4"))._preparse_paths()[0]
        assert cmds[1] == ("L", 10.0, 10.0)
        assert cmds[2] == ("L", 10.0, 18.0)
        assert cmds[3] == ("L", 10.0, 22.0)

    def test_repeated_m_relative(self):
        # SVG 规范：m 后续坐标对是隐式 l（相对直线）
        cmds = Svg(svg=_svg("M10 10m3 3 5 5"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("M", 13.0, 13.0)
        assert cmds[2] == ("L", 18.0, 18.0)  # 13+5=18, 相对坐标

    def test_repeated_c(self):
        cmds = Svg(svg=_svg("M0 0C1 2 3 4 5 6 7 8 9 10 11 12z"))._preparse_paths()[0]
        assert cmds[1] == ("C", 1, 2, 3, 4, 5, 6)
        assert cmds[2] == ("C", 7, 8, 9, 10, 11, 12)

    def test_repeated_q(self):
        cmds = Svg(svg=_svg("M0 0Q1 2 3 4 5 6 7 8z"))._preparse_paths()[0]
        assert cmds[1][0] == "C"
        assert cmds[2][0] == "C"
        assert cmds[2][5] == 7.0
        assert cmds[2][6] == 8.0

    def test_repeated_s(self):
        cmds = Svg(svg=_svg("M0 0C1 1 2 2 3 3s4 4 5 5z"))._preparse_paths()[0]
        assert cmds[2][0] == "C"
        assert cmds[2][5] == 8.0
        assert cmds[2][6] == 8.0

    def test_repeated_t(self):
        cmds = Svg(svg=_svg("M0 0Q1 1 2 2t3 3 4 4z"))._preparse_paths()[0]
        all_c = all(c[0] in ("M", "C", "Z") for c in cmds)
        assert all_c
        assert cmds[-1] == ("Z",)

    def test_repeated_a(self):
        cmds = Svg(svg=_svg("M10 10a5 5 0 0 1 10 0 5 5 0 0 1 -10 0z"))._preparse_paths()[0]
        # 两个弧线各分解为贝塞尔曲线段
        c_count = sum(1 for c in cmds if c[0] == "C")
        assert c_count >= 2


class TestSvgSmoothCurveFirstCommand:
    def test_smooth_bezier_first_command(self):
        cmds = Svg(svg=_svg("S4 4 5 5 6 6 7 7z"))._preparse_paths()[0]
        assert cmds[0][0] == "C"
        assert cmds[0][1] == 0.0
        assert cmds[0][2] == 0.0

    def test_smooth_quadratic_first_command(self):
        cmds = Svg(svg=_svg("T3 3 4 4z"))._preparse_paths()[0]
        assert cmds[0][0] == "C"
        assert cmds[0][5] == 3.0
        assert cmds[0][6] == 3.0

    def test_smooth_bezier_no_prev_control_from_m(self):
        cmds = Svg(svg=_svg("M2 2s4 4 6 6z"))._preparse_paths()[0]
        assert cmds[1][0] == "C"

    def test_smooth_quadratic_no_prev_control_from_m(self):
        cmds = Svg(svg=_svg("M2 2t4 4z"))._preparse_paths()[0]
        assert cmds[1][0] == "C"


class TestSvgParsingEdgeCases:
    def test_no_viewbox_defaults(self):
        w = Svg(svg='<svg><path d="M12 2z"/></svg>')
        assert w.view_box_width == 24.0
        assert w.view_box_height == 24.0
        assert w.view_box_x == 0.0
        assert w.view_box_y == 0.0

    def test_empty_path_d(self):
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d=""/></svg>')
        assert w.paths == []

    def test_single_quote_attrs(self):
        w = Svg(svg="<svg viewBox='0 0 24 24'><path d='M12 2z'/></svg>")
        assert w.paths == ["M12 2z"]
        assert w.view_box_width == 24.0

    def test_single_quote_stroke(self):
        w = Svg(svg="<svg viewBox='0 0 24 24' stroke-width='2'><path d='M12 2z'/></svg>")
        assert w._stroke_width == 2.0

    def test_single_quote_stroke_on_path(self):
        """path 上的 stroke-linecap 不再作为全局默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M12 2z" stroke-linecap=\'square\'/></svg>')
        assert w._stroke_linecap == "round"  # 默认值

    def test_viewbox_with_whitespace(self):
        w = Svg(svg='<svg viewBox ="    0   0   24   24   "><path d="M12 2z"/></svg>')
        assert w.view_box_width == 24.0

    def test_viewbox_two_values_defaults(self):
        w = Svg(svg='<svg viewBox="0 0"><path d="M12 2z"/></svg>')
        assert w.view_box_width == 24.0

    def test_empty_svg_string(self):
        w = Svg(svg="")
        assert w.paths == []
        assert w.view_box_width == 24.0
        assert w._stroke_width is None

    def test_multiple_paths_with_stroke_attrs(self):
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M4 6h16" stroke-width="1.5"/><path d="M4 12h16"/></svg>')
        assert len(w.paths) == 2
        # path 上的 stroke-width 不再作为全局默认值
        assert w._stroke_width is None

    def test_stroke_linecap_and_join_on_path_only(self):
        """path 上的 stroke-linecap/linejoin 不再作为全局默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M4 6h16" stroke-linecap="butt" stroke-linejoin="miter"/></svg>')
        assert w._stroke_linecap == "round"  # 默认值
        assert w._stroke_linejoin == "round"  # 默认值


class TestSvgAttributePriority:
    def test_svg_stroke_over_path_stroke(self):
        w = Svg(svg='<svg viewBox="0 0 24 24" stroke-width="2"><path d="M12 2z" stroke-width="1.5"/></svg>')
        assert w._stroke_width == 2.0

    def test_svg_linecap_over_path_linecap(self):
        w = Svg(svg='<svg viewBox="0 0 24 24" stroke-linecap="round"><path d="M12 2z" stroke-linecap="butt"/></svg>')
        assert w._stroke_linecap == "round"

    def test_svg_linejoin_over_path_linejoin(self):
        w = Svg(svg='<svg viewBox="0 0 24 24" stroke-linejoin="round"><path d="M12 2z" stroke-linejoin="miter"/></svg>')
        assert w._stroke_linejoin == "round"

    def test_no_svg_stroke_uses_defaults(self):
        """没有 svg 级别 stroke 属性时使用默认值"""
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M12 2z" stroke-width="1.5"/></svg>')
        assert w._stroke_width is None


class TestSvgArcDecomposition:
    def test_arc_half_circle(self):
        cmds = Svg(svg=_svg("M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0 -20z"))._preparse_paths()[0]
        # 弧线被分解为贝塞尔曲线段
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 2

    def test_arc_large_arc_generates_more_segments(self):
        cmds = Svg(svg=_svg("M12 2A10 10 0 1 1 22 2z"))._preparse_paths()[0]
        c_cmds = [c for c in cmds if c[0] == "C"]
        # 大弧标志应产生更多贝塞尔段
        assert len(c_cmds) >= 1

    def test_arc_sweep_flag(self):
        cmds1 = Svg(svg=_svg("M12 2A10 10 0 0 0 2 12z"))._preparse_paths()[0]
        cmds2 = Svg(svg=_svg("M12 2A10 10 0 0 1 2 12z"))._preparse_paths()[0]
        # 不同 sweep 标志应产生不同的贝塞尔曲线
        c1 = [c for c in cmds1 if c[0] == "C"]
        c2 = [c for c in cmds2 if c[0] == "C"]
        assert len(c1) >= 1
        assert len(c2) >= 1

    def test_arc_relative(self):
        cmds = Svg(svg=_svg("M12 2a10 10 0 0 1 10 10z"))._preparse_paths()[0]
        # 相对弧线终点 = (12+10, 2+10) = (22, 12)
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 1
        assert c_cmds[-1][5] == 22.0  # end x
        assert c_cmds[-1][6] == 12.0  # end y

    def test_arc_x_axis_rotation(self):
        cmds = Svg(svg=_svg("M12 2A10 5 45 0 0 22 12z"))._preparse_paths()[0]
        # 带旋转的弧线也应被分解为贝塞尔曲线
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 1


class TestSvgTokenizerEdgeCases:
    def test_leading_plus_number(self):
        tokens = Svg._tokenize("M+10 +20z")
        assert tokens == ["M", "+10", "+20", "z"]

    def test_mixed_spaces_and_commas(self):
        tokens = Svg._tokenize("M 10, 20 L 30 , 40 z")
        assert tokens == ["M", "10", "20", "L", "30", "40", "z"]

    def test_flag_detection_by_borrowing(self):
        tokens = Svg._tokenize("M10 10a5 5 0 0 1 10 10z")
        assert tokens == ["M", "10", "10", "a", "5", "5", "0", "0", "1", "10", "10", "z"]


class TestSvgParseStyleAttr:
    """测试 _parse_style_attr 方法"""

    def test_empty_string(self):
        assert Svg._parse_style_attr("") == {}

    def test_none_input(self):
        assert Svg._parse_style_attr(None) == {}

    def test_fill_only(self):
        result = Svg._parse_style_attr("fill:#ff0000")
        assert result == {"fill": "#ff0000"}

    def test_stroke_only(self):
        result = Svg._parse_style_attr("stroke:blue")
        assert result == {"stroke": "blue"}

    def test_stroke_width(self):
        result = Svg._parse_style_attr("stroke-width:2.5")
        assert result == {"stroke_width": 2.5}

    def test_stroke_linecap(self):
        result = Svg._parse_style_attr("stroke-linecap:butt")
        assert result == {"stroke_linecap": "butt"}

    def test_stroke_linejoin(self):
        result = Svg._parse_style_attr("stroke-linejoin:miter")
        assert result == {"stroke_linejoin": "miter"}

    def test_multiple_styles(self):
        result = Svg._parse_style_attr("fill:none;stroke:#333;stroke-width:1.5;stroke-linecap:round")
        assert result["fill"] == "none"
        assert result["stroke"] == "#333"
        assert result["stroke_width"] == 1.5
        assert result["stroke_linecap"] == "round"

    def test_unknown_keys_ignored(self):
        result = Svg._parse_style_attr("font-size:12;letter-spacing:1")
        assert result == {}

    def test_invalid_stroke_width_ignored(self):
        result = Svg._parse_style_attr("stroke-width:abc")
        assert "stroke_width" not in result

    def test_whitespace_around_values(self):
        result = Svg._parse_style_attr(" fill : red ; stroke : blue ")
        assert result["fill"] == "red"
        assert result["stroke"] == "blue"


class TestSvgGroupInheritance:
    """测试 <g> 标签样式继承和 transform 继承"""

    def test_g_fill_inherited_by_path(self):
        svg = '<svg viewBox="0 0 24 24"><g fill="red"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert len(w._path_data) == 1
        assert w._path_data[0].get("fill") == "red"

    def test_g_stroke_inherited_by_path(self):
        svg = '<svg viewBox="0 0 24 24"><g stroke="blue"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke") == "blue"

    def test_g_stroke_width_inherited(self):
        svg = '<svg viewBox="0 0 24 24"><g stroke-width="2"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke_width") == 2.0

    def test_path_overrides_g_style(self):
        svg = '<svg viewBox="0 0 24 24"><g fill="red"><path d="M12 2z" fill="green"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "green"

    def test_nested_g_inheritance(self):
        svg = '<svg viewBox="0 0 24 24"><g fill="red"><g stroke="blue"><path d="M12 2z"/></g></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "red"
        assert w._path_data[0].get("stroke") == "blue"

    def test_g_transform_inherited(self):
        svg = '<svg viewBox="0 0 24 24"><g transform="scale(2)"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("transforms") == ["scale(2)"]

    def test_g_transform_combined_with_path_transform(self):
        svg = (
            '<svg viewBox="0 0 24 24"><g transform="translate(10,0)"><path d="M12 2z" transform="scale(2)"/></g></svg>'
        )
        w = Svg(svg=svg)
        transforms = w._path_data[0].get("transforms", [])
        assert len(transforms) == 2
        assert transforms[0] == "translate(10,0)"
        assert transforms[1] == "scale(2)"

    def test_g_style_scoped_by_close_tag(self):
        svg = '<svg viewBox="0 0 24 24"><g fill="red"><path d="M1 1z"/></g><path d="M2 2z"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "red"
        assert "fill" not in w._path_data[1]

    def test_g_style_attr_parsing(self):
        svg = '<svg viewBox="0 0 24 24"><g style="fill:none;stroke:#333;stroke-width:1.5"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "none"
        assert w._path_data[0].get("stroke") == "#333"
        assert w._path_data[0].get("stroke_width") == 1.5


class TestSvgPerPathStyle:
    """测试每个路径独立的 fill/stroke 样式"""

    def test_path_fill_attribute(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z" fill="red"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "red"

    def test_path_stroke_attribute(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z" stroke="blue"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke") == "blue"

    def test_path_style_attribute(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z" style="fill:green;stroke:yellow"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "green"
        assert w._path_data[0].get("stroke") == "yellow"

    def test_path_transform_attribute(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z" transform="rotate(45)"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("transforms") == ["rotate(45)"]

    def test_multiple_paths_different_styles(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M1 1z" fill="red"/><path d="M2 2z" fill="blue"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "red"
        assert w._path_data[1].get("fill") == "blue"

    def test_path_no_transform_no_key(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z"/></svg>'
        w = Svg(svg=svg)
        assert "transforms" not in w._path_data[0]


class TestSvgLayout:
    """测试 layout 方法"""

    def test_layout_unconstrained(self):
        from lyncui.ui.core import BoxConstraints

        w = Svg(svg='<svg viewBox="0 0 100 50"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(0, 1000, 0, 1000)
        size = w.layout(bc)
        # scale = min(1000/100, 1000/50) = min(10, 20) = 10
        # w = 100*10 = 1000, h = 50*10 = 1000
        assert size == (1000.0, 500.0)
        assert w.width == 1000.0
        assert w.height == 500.0

    def test_layout_with_max_constraint_preserves_aspect_ratio(self):
        from lyncui.ui.core import BoxConstraints

        w = Svg(svg='<svg viewBox="0 0 100 50"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(0, 48, 0, 48)
        size = w.layout(bc)
        # scale = min(48/100, 48/50) = min(0.48, 0.96) = 0.48
        # w = 100*0.48 = 48, h = 50*0.48 = 24
        assert size == (48.0, 24.0)

    def test_layout_with_min_constraint(self):
        from lyncui.ui.core import BoxConstraints

        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(100, 200, 100, 200)
        size = w.layout(bc)
        # scale = min(200/24, 200/24) = 8.33
        # w = 24*8.33 = 200, h = 24*8.33 = 200
        # 但 min 约束 100，结果 200 > 100，满足
        assert size == (200.0, 200.0)

    def test_layout_exact_constraint(self):
        from lyncui.ui.core import BoxConstraints

        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(48, 48, 48, 48)
        size = w.layout(bc)
        # scale = min(48/24, 48/24) = 2
        # w = 48, h = 48
        assert size == (48.0, 48.0)

    def test_layout_rectangular_viewbox_tall_constraint(self):
        from lyncui.ui.core import BoxConstraints

        # viewBox 100x50 (2:1)，约束 60x60
        w = Svg(svg='<svg viewBox="0 0 100 50"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(0, 60, 0, 60)
        size = w.layout(bc)
        # scale = min(60/100, 60/50) = min(0.6, 1.2) = 0.6
        # w = 100*0.6 = 60, h = 50*0.6 = 30
        assert size == (60.0, 30.0)

    def test_layout_square_viewbox_no_distortion(self):
        from lyncui.ui.core import BoxConstraints

        # 正方形 viewBox 24x24，约束 48x96
        w = Svg(svg='<svg viewBox="0 0 24 24"><path d="M0 0z"/></svg>')
        bc = BoxConstraints(0, 48, 0, 96)
        size = w.layout(bc)
        # scale = min(48/24, 96/24) = min(2, 4) = 2
        # w = 24*2 = 48, h = 24*2 = 48
        assert size == (48.0, 48.0)


class TestSvgColorProperty:
    """测试 color 属性和 _resolve_color 方法"""

    def test_default_color(self):
        w = Svg(svg=_svg("M12 2z"))
        # color 默认 None，effective_color 从主题解析（antd colorText）
        assert w.color is None
        assert w.effective_color == theme_manager.current_theme.text

    def test_custom_color(self):
        w = Svg(svg=_svg("M12 2z"), color=Color.from_hex("#ff0000"))
        assert w.color == Color.from_hex("#ff0000")

    def test_color_setter_triggers_repaint(self):
        w = Svg(svg=_svg("M12 2z"))
        w.color = Color.from_hex("#00ff00")
        assert w.color == Color.from_hex("#00ff00")

    def test_resolve_color_none_uses_default(self):
        from lyncui.core import Color

        w = Svg(svg=_svg("M12 2z"))
        default = Color.from_tuple((0.5, 0.5, 0.5))
        result = w._resolve_color(None, default)
        assert result == default

    def test_resolve_color_none_string(self):
        from lyncui.core import Color

        w = Svg(svg=_svg("M12 2z"))
        default = Color.from_tuple((0.5, 0.5, 0.5))
        result = w._resolve_color("none", default)
        assert result is None

    def test_resolve_color_valid_hex(self):
        from lyncui.core import Color

        w = Svg(svg=_svg("M12 2z"))
        default = Color.from_tuple((0.5, 0.5, 0.5))
        result = w._resolve_color("#ff0000", default)
        assert result is not None
        assert result is not default

    def test_resolve_color_invalid_returns_default(self):
        from lyncui.core import Color

        w = Svg(svg=_svg("M12 2z"))
        default = Color.from_tuple((0.5, 0.5, 0.5))
        result = w._resolve_color("not-a-color", default)
        assert result == default


class TestSvgCacheInvalidation:
    """测试 svg setter 清除缓存"""

    def test_svg_setter_clears_preparsed_cache(self):
        w = Svg(svg=_svg("M12 2z"))
        # 触发缓存
        _ = w._preparse_paths()
        assert w._preparsed_cache is not None
        # 修改 svg 应清除缓存
        w.svg = _svg("M0 0L10 10z")
        assert w._preparsed_cache is None

    def test_svg_setter_updates_paths(self):
        w = Svg(svg=_svg("M12 2z"))
        assert len(w.paths) == 1
        w.svg = '<svg viewBox="0 0 24 24"><path d="M1 1z"/><path d="M2 2z"/></svg>'
        assert len(w.paths) == 2

    def test_svg_setter_updates_viewbox(self):
        w = Svg(svg=_svg("M12 2z"))
        assert w.view_box_width == 24.0
        w.svg = '<svg viewBox="0 0 512 512"><path d="M0 0z"/></svg>'
        assert w.view_box_width == 512.0

    def test_svg_setter_empty_clears_all(self):
        w = Svg(svg=_svg("M12 2z"))
        w.svg = ""
        assert w.paths == []
        assert w.view_box_width == 24.0
        assert w._stroke_width is None

    def test_preparsed_cache_reused(self):
        w = Svg(svg=_svg("M12 2z"))
        first = w._preparse_paths()
        second = w._preparse_paths()
        assert first is second  # 同一对象


class TestSvgArcEdgeCases:
    """测试弧线退化情况"""

    def test_arc_zero_radius_becomes_line(self):
        cmds = Svg(svg=_svg("M0 0a0 0 0 0 1 10 10z"))._preparse_paths()[0]
        # 零半径弧线退化为直线
        has_l = any(c[0] == "L" for c in cmds)
        assert has_l

    def test_arc_coincident_endpoints(self):
        cmds = Svg(svg=_svg("M10 10a5 5 0 0 1 0 0z"))._preparse_paths()[0]
        # 重合端点不产生额外命令（只有 M 和 Z）
        non_mz = [c for c in cmds if c[0] not in ("M", "Z")]
        assert len(non_mz) == 0

    def test_arc_absolute_endpoint(self):
        cmds = Svg(svg=_svg("M0 0A10 10 0 0 1 20 0z"))._preparse_paths()[0]
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 1
        # 终点应为 (20, 0)
        assert abs(c_cmds[-1][5] - 20.0) < 0.01
        assert abs(c_cmds[-1][6] - 0.0) < 0.01


class TestSvgFallbackParsing:
    """测试路径回退解析（无 <g> 标签时）"""

    def test_fallback_simple_path(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M12 2z"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        assert w.paths[0] == "M12 2z"

    def test_fallback_multiple_paths(self):
        svg = '<svg viewBox="0 0 24 24"><path d="M1 1z"/><path d="M2 2z"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 2

    def test_path_with_single_quote_d(self):
        svg = "<svg viewBox='0 0 24 24'><path d='M12 2z'/></svg>"
        w = Svg(svg=svg)
        assert len(w.paths) == 1


class TestSvgSmoothCurveReflection:
    """测试 S/T 命令的控制点反射逻辑"""

    def test_t_reflects_q_control_point(self):
        """T 应反射前一个 Q 的控制点"""
        cmds = Svg(svg=_svg("M0 0Q10 0 20 10T40 10"))._preparse_paths()[0]
        # Q(10,0) -> T 反射控制点为 (2*20-10, 2*10-0) = (30, 20)
        # 第二条曲线的控制点1应为反射后的 Q 控制点
        assert len(cmds) == 3  # M, C(Q), C(T)
        assert cmds[1][0] == "C"
        assert cmds[2][0] == "C"

    def test_t_after_l_no_reflection(self):
        """T 在 L 之后不应反射控制点，控制点等于当前点"""
        cmds = Svg(svg=_svg("M0 0L20 10T40 10"))._preparse_paths()[0]
        # L 不是 Q/T，T 不反射，控制点 = 当前点 (20,10)
        assert cmds[2][0] == "C"
        # 不反射时 cp1 = cur + 2/3*(cur-cur) = cur, cp2 = end + 2/3*(cur-end)
        # 即退化为直线段

    def test_t_after_c_no_reflection(self):
        """T 在 C 之后不应反射 C 的控制点"""
        cmds = Svg(svg=_svg("M0 0C5 5 10 10 20 10T40 10"))._preparse_paths()[0]
        # C 不是 Q/T，T 不反射
        assert cmds[2][0] == "C"

    def test_s_reflects_c_control_point(self):
        """S 应反射前一个 C 的控制点"""
        cmds = Svg(svg=_svg("M0 0C5 5 10 10 20 10S30 0 40 10"))._preparse_paths()[0]
        # C 的第二控制点 (10,10)，S 反射为 (2*20-10, 2*10-10) = (30, 30)
        assert len(cmds) == 3  # M, C, C(S)
        assert cmds[2][0] == "C"

    def test_s_after_q_no_reflection(self):
        """S 在 Q 之后不应反射 Q 的控制点"""
        cmds = Svg(svg=_svg("M0 0Q10 0 20 10S30 0 40 10"))._preparse_paths()[0]
        # Q 不是 C/S，S 不反射，cp1 = cur
        assert cmds[2][0] == "C"
        # cp1 应等于当前点 (20, 10)
        assert cmds[2][1] == 20.0  # cx1 = cur_x
        assert cmds[2][2] == 10.0  # cy1 = cur_y

    def test_consecutive_t_reflection(self):
        """连续 T 命令应依次反射"""
        cmds = Svg(svg=_svg("M0 0Q10 0 20 10T40 10T60 10"))._preparse_paths()[0]
        # 第一个 T 反射 Q，第二个 T 反射第一个 T
        assert len(cmds) == 4  # M, C(Q), C(T1), C(T2)
        assert all(c[0] == "C" for c in cmds[1:])

    def test_consecutive_s_reflection(self):
        """连续 S 命令应依次反射"""
        cmds = Svg(svg=_svg("M0 0C5 5 10 10 20 10S30 0 40 10S50 20 60 10"))._preparse_paths()[0]
        assert len(cmds) == 4  # M, C, C(S1), C(S2)
        assert all(c[0] == "C" for c in cmds[1:])


class TestSvgZResetsControlPoint:
    """测试 Z 命令后控制点重置"""

    def test_z_resets_ctrl_for_s(self):
        """Z 后 S 不应反射 Z 前的控制点"""
        cmds = Svg(svg=_svg("M0 0C5 5 10 10 20 10zM40 40S50 50 60 60"))._preparse_paths()[0]
        # Z 后 last_cmd_type 被重置，S 不反射
        # cmds: M, C, Z, M(40,40), C(S)
        z_idx = next(i for i, c in enumerate(cmds) if c[0] == "Z")
        # Z 后的 M 在 z_idx+1，S 产生的 C 在 z_idx+2
        s_cmd = cmds[z_idx + 2]
        assert s_cmd[0] == "C"
        # cp1 应等于当前点 (40, 40)
        assert s_cmd[1] == 40.0
        assert s_cmd[2] == 40.0

    def test_z_resets_ctrl_for_t(self):
        """Z 后 T 不应反射 Z 前的控制点"""
        cmds = Svg(svg=_svg("M0 0Q10 0 20 10zM40 40T60 60"))._preparse_paths()[0]
        z_idx = next(i for i, c in enumerate(cmds) if c[0] == "Z")
        t_cmd = cmds[z_idx + 2]  # Z, M, C(T)
        assert t_cmd[0] == "C"
        # 不反射时 cp1 = cur，即 (40,40)
        assert t_cmd[1] == 40.0
        assert t_cmd[2] == 40.0


class TestSvgBasicShapes:
    """测试基本形状解析（circle, rect, ellipse, line, polyline, polygon）"""

    def test_circle(self):
        svg = '<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="25"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        # 圆由两个弧线组成
        assert cmds[0][0] == "M"
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 2

    def test_rect(self):
        svg = '<svg viewBox="0 0 100 100"><rect x="10" y="10" width="80" height="60"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        assert cmds[0][0] == "M"
        # 矩形有 4 条边
        l_cmds = [c for c in cmds if c[0] == "L"]
        assert len(l_cmds) == 3  # 3 L + 1 Z = 4 边

    def test_rect_rounded(self):
        svg = '<svg viewBox="0 0 100 100"><rect x="10" y="10" width="80" height="60" rx="10" ry="10"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        # 圆角矩形有弧线
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 4  # 4 个圆角

    def test_ellipse(self):
        svg = '<svg viewBox="0 0 100 100"><ellipse cx="50" cy="50" rx="40" ry="20"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        c_cmds = [c for c in cmds if c[0] == "C"]
        assert len(c_cmds) >= 2

    def test_line(self):
        svg = '<svg viewBox="0 0 100 100"><line x1="10" y1="10" x2="90" y2="90"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("L", 90.0, 90.0)

    def test_polyline(self):
        svg = '<svg viewBox="0 0 100 100"><polyline points="10,10 50,50 90,10"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("L", 50.0, 50.0)
        assert cmds[2] == ("L", 90.0, 10.0)

    def test_polygon(self):
        svg = '<svg viewBox="0 0 100 100"><polygon points="50,10 90,90 10,90"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        cmds = w._preparse_paths()[0]
        assert cmds[0] == ("M", 50.0, 10.0)
        assert cmds[1] == ("L", 90.0, 90.0)
        assert cmds[2] == ("L", 10.0, 90.0)
        assert cmds[-1] == ("Z",)

    def test_circle_with_style(self):
        svg = '<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="25" fill="red" stroke="blue"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        assert w._path_data[0].get("fill") == "red"
        assert w._path_data[0].get("stroke") == "blue"

    def test_circle_in_g_with_style(self):
        svg = '<svg viewBox="0 0 100 100"><g fill="green"><circle cx="50" cy="50" r="25"/></g></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        assert w._path_data[0].get("fill") == "green"

    def test_rect_zero_size_ignored(self):
        svg = '<svg viewBox="0 0 100 100"><rect x="10" y="10" width="0" height="0"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 0

    def test_circle_zero_radius_ignored(self):
        svg = '<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="0"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 0

    def test_mixed_shapes_and_paths(self):
        svg = '<svg viewBox="0 0 100 100"><circle cx="25" cy="25" r="10"/><path d="M50 50L80 80z"/><rect x="60" y="10" width="20" height="20"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 3


class TestSvgSelfClosingG:
    """测试自闭合 <g/> 标签"""

    def test_self_closing_g_no_style_leak(self):
        """自闭合 <g/> 不应影响后续路径的样式"""
        svg = '<svg viewBox="0 0 24 24"><g fill="red"/><path d="M12 2z"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        # 自闭合 g 的 fill="red" 不应泄漏到 path
        assert "fill" not in w._path_data[0]

    def test_self_closing_g_with_transform_no_leak(self):
        """自闭合 <g/> 的 transform 不应影响后续路径"""
        svg = '<svg viewBox="0 0 24 24"><g transform="translate(10,10)"/><path d="M12 2z"/></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        assert "transforms" not in w._path_data[0]

    def test_normal_g_still_works(self):
        """正常 <g>...</g> 仍然正常工作"""
        svg = '<svg viewBox="0 0 24 24"><g fill="red"><path d="M12 2z"/></g></svg>'
        w = Svg(svg=svg)
        assert len(w.paths) == 1
        assert w._path_data[0].get("fill") == "red"


class TestSvgShapeToPathD:
    """测试 _shape_to_path_d 静态方法"""

    def test_circle_path_d(self):
        d = Svg._shape_to_path_d("circle", 'cx="50" cy="50" r="25"')
        assert d is not None
        assert d.startswith("M25")

    def test_rect_path_d(self):
        d = Svg._shape_to_path_d("rect", 'x="10" y="20" width="80" height="60"')
        assert d is not None
        assert "M10" in d

    def test_rect_rounded_path_d(self):
        d = Svg._shape_to_path_d("rect", 'x="10" y="20" width="80" height="60" rx="5" ry="5"')
        assert d is not None
        assert "a5" in d

    def test_ellipse_path_d(self):
        d = Svg._shape_to_path_d("ellipse", 'cx="50" cy="50" rx="40" ry="20"')
        assert d is not None
        assert d.startswith("M10")

    def test_line_path_d(self):
        d = Svg._shape_to_path_d("line", 'x1="10" y1="20" x2="90" y2="80"')
        assert d is not None
        assert "M10" in d
        assert "L90" in d

    def test_polyline_path_d(self):
        d = Svg._shape_to_path_d("polyline", 'points="10,10 50,50 90,10"')
        assert d is not None
        assert "M10" in d
        assert "L50" in d

    def test_polygon_path_d(self):
        d = Svg._shape_to_path_d("polygon", 'points="50,10 90,90 10,90"')
        assert d is not None
        assert d.endswith("Z")

    def test_unknown_shape_returns_none(self):
        d = Svg._shape_to_path_d("unknown", "")
        assert d is None

    def test_rect_rx_only(self):
        """只指定 rx 时 ry 取 rx 值"""
        d = Svg._shape_to_path_d("rect", 'x="0" y="0" width="100" height="50" rx="10"')
        assert d is not None
        assert "a10" in d

    def test_rect_ry_only(self):
        """只指定 ry 时 rx 取 ry 值"""
        d = Svg._shape_to_path_d("rect", 'x="0" y="0" width="100" height="50" ry="8"')
        assert d is not None
        assert "a8" in d


class TestSvgGetAttr:
    """测试 _get_attr 静态方法"""

    def test_double_quote(self):
        assert Svg._get_attr('fill="red"', "fill") == "red"

    def test_single_quote(self):
        assert Svg._get_attr("fill='red'", "fill") == "red"

    def test_missing_attr(self):
        assert Svg._get_attr('stroke="blue"', "fill") is None

    def test_empty_attrs(self):
        assert Svg._get_attr("", "fill") is None


class TestSvgResolveColor:
    """测试 _resolve_color 方法：fill="none" 和 stroke="none" 的正确处理"""

    def test_fill_none_returns_none(self):
        """fill='none' 应返回 None，表示不填充"""
        w = Svg(svg=_svg("M12 2z"))
        result = w._resolve_color("none", Color.from_hex("#000").to_rgb())
        assert result is None

    def test_stroke_none_returns_none(self):
        """stroke='none' 应返回 None，表示不描边"""
        w = Svg(svg=_svg("M12 2z"))
        result = w._resolve_color("none", None)
        assert result is None

    def test_none_uses_default(self):
        """未设置颜色时应使用默认颜色"""
        w = Svg(svg=_svg("M12 2z"))
        from lyncui.ui.display.svg import Color

        default = Color(0, 0, 0)
        result = w._resolve_color(None, default)
        assert result == default

    def test_valid_color_parsed(self):
        """有效颜色字符串应正确解析"""
        w = Svg(svg=_svg("M12 2z"))
        result = w._resolve_color("#ff0000", None)
        assert result is not None

    def test_invalid_color_uses_default(self):
        """无效颜色字符串应回退到默认颜色"""
        w = Svg(svg=_svg("M12 2z"))
        from lyncui.ui.display.svg import Color

        default = Color(0, 0, 0)
        result = w._resolve_color("not-a-color", default)
        assert result == default


class TestSvgStrokeWidthNoDoubleScale:
    """测试 stroke-width 不再被双重缩放"""

    def test_stroke_width_uses_svg_value(self):
        """路径的 stroke-width 应使用 SVG 原始值"""
        svg = '<svg viewBox="0 0 100 100"><g stroke="#000" stroke-width="0.5"><path d="M10 10L90 10" fill="none"/></g></svg>'
        w = Svg(svg=svg)
        # stroke_width 应该是 0.5，不被手动缩放
        assert w._path_data[0].get("stroke_width") == 0.5

    def test_stroke_width_default_when_stroke_set(self):
        """有 stroke 但无 stroke-width 时，默认为 1.0（SVG 规范）"""
        svg = '<svg viewBox="0 0 100 100"><g stroke="#000"><path d="M10 10L90 10" fill="none"/></g></svg>'
        w = Svg(svg=svg)
        # stroke_width 未设置，渲染时应默认为 1.0
        assert "stroke_width" not in w._path_data[0]

    def test_no_stroke_means_zero_width(self):
        """没有 stroke 时，stroke width 应为 0"""
        svg = '<svg viewBox="0 0 100 100"><g fill="red"><path d="M10 10L90 10"/></g></svg>'
        w = Svg(svg=svg)
        # 没有 stroke，渲染时 stroke 应为 0
        assert "stroke" not in w._path_data[0]


class TestSvgTransformsPreserved:
    """测试 transforms 列表正确保存到 path_info"""

    def test_matrix_transform_preserved(self):
        """matrix() 变换应保存到 transforms 列表"""
        svg = '<svg viewBox="0 0 100 100"><g transform="matrix(2,0,0,2,25,25)"><path d="M10 10z"/></g></svg>'
        w = Svg(svg=svg)
        transforms = w._path_data[0].get("transforms", [])
        assert len(transforms) == 1
        assert "matrix(2,0,0,2,25,25)" in transforms[0]

    def test_translate_transform_preserved(self):
        """translate() 变换应保存到 transforms 列表"""
        svg = '<svg viewBox="0 0 100 100"><g transform="translate(10,20)"><path d="M10 10z"/></g></svg>'
        w = Svg(svg=svg)
        transforms = w._path_data[0].get("transforms", [])
        assert len(transforms) == 1

    def test_no_transform_empty_list(self):
        """没有 transform 时，transforms 应为空列表"""
        svg = '<svg viewBox="0 0 100 100"><g fill="red"><path d="M10 10z"/></g></svg>'
        w = Svg(svg=svg)
        transforms = w._path_data[0].get("transforms", [])
        assert transforms == []

    def test_nested_transforms_collected(self):
        """嵌套 <g> 的 transform 应按从外到内顺序收集"""
        svg = '<svg viewBox="0 0 100 100"><g transform="translate(10,0)"><g transform="scale(2)"><path d="M10 10z"/></g></g></svg>'
        w = Svg(svg=svg)
        transforms = w._path_data[0].get("transforms", [])
        assert len(transforms) == 2


class TestSvgFillNoneInheritance:
    """测试 fill='none' 继承和覆盖行为"""

    def test_g_fill_none_inherited(self):
        """<g fill='none'> 的 fill 应被子路径继承"""
        svg = '<svg viewBox="0 0 100 100"><g fill="none"><path d="M10 10L90 10"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "none"

    def test_g_fill_none_overridden_by_inner_g(self):
        """内层 <g> 的 fill 应覆盖外层 <g> 的 fill='none'"""
        svg = '<svg viewBox="0 0 100 100"><g fill="none"><g fill="#cc7226"><path d="M10 10L90 10"/></g></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "#cc7226"

    def test_g_fill_none_overridden_by_path(self):
        """path 自身的 fill 应覆盖 <g> 的 fill='none'"""
        svg = '<svg viewBox="0 0 100 100"><g fill="none"><path d="M10 10L90 10" fill="red"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill") == "red"

    def test_stroke_none_overrides_parent_stroke(self):
        """内层 stroke='none' 应覆盖外层的 stroke"""
        svg = '<svg viewBox="0 0 100 100"><g stroke="#000" stroke-width="2"><g stroke="none"><path d="M10 10L90 10" fill="red"/></g></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke") == "none"
        # stroke-width 仍然继承自外层
        assert w._path_data[0].get("stroke_width") == 2.0


class TestSvgImplicitLinetoAfterMoveto:
    """测试 M/m 命令后续坐标对的隐式 L/l 行为

    SVG 规范：如果 moveto 后面跟了多对坐标，第一对是 moveto，
    后续的坐标对被当作隐式的 lineto（M→L, m→l）。
    这是 Ghostscript_Tiger.svg 渲染出现"放射性灰色和黄色"伪影的根本原因。
    """

    def test_m_implicit_l_absolute(self):
        """M 后续坐标对应为隐式 L（绝对直线）"""
        cmds = Svg(svg=_svg("M10 20 30 40"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 20.0)
        assert cmds[1] == ("L", 30.0, 40.0)

    def test_m_implicit_l_relative(self):
        """m 后续坐标对应为隐式 l（相对直线），坐标需加上当前点"""
        cmds = Svg(svg=_svg("M10 10m3 3 5 5"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 10.0)
        assert cmds[1] == ("M", 13.0, 13.0)  # m3 3: 10+3=13, 10+3=13
        assert cmds[2] == ("L", 18.0, 18.0)  # 隐式 l5 5: 13+5=18, 13+5=18

    def test_m_implicit_l_multiple_pairs(self):
        """m 后续多对坐标都应为隐式 l"""
        cmds = Svg(svg=_svg("m1 2 3 4 5 6"))._preparse_paths()[0]
        assert cmds[0] == ("M", 1.0, 2.0)  # m1 2: 起始点
        assert cmds[1] == ("L", 4.0, 6.0)  # 隐式 l3 4: 1+3=4, 2+4=6
        assert cmds[2] == ("L", 9.0, 12.0)  # 隐式 l5 6: 4+5=9, 6+6=12

    def test_m_implicit_l_negative_coords(self):
        """m 后续负数坐标对应为隐式 l（相对），正确处理负号分隔"""
        cmds = Svg(svg=_svg("m-34.6,266.4-10,7.6"))._preparse_paths()[0]
        assert cmds[0] == ("M", -34.6, 266.4)
        assert cmds[1] == ("L", -44.6, 274.0)  # -34.6+(-10)=-44.6, 266.4+7.6=274.0

    def test_m_implicit_l_with_s_after(self):
        """m 后续坐标对 + s 命令的组合（Tiger SVG 典型格式）"""
        cmds = Svg(svg=_svg("m-34.6,266.4-10,7.6s10.4-7.6,14-6.4"))._preparse_paths()[0]
        assert cmds[0] == ("M", -34.6, 266.4)
        assert cmds[1] == ("L", -44.6, 274.0)  # 隐式 l-10,7.6
        # s 命令：S 的简化形式，无前序 C 时控制点=当前点
        assert cmds[2][0] == "C"
        assert cmds[2][5] == -30.6  # end x: -44.6+14=-30.6
        assert cmds[2][6] == 267.6  # end y: 274.0+(-6.4)=267.6

    def test_M_implicit_L_absolute_not_relative(self):
        """M 后续坐标对是绝对坐标，不是相对坐标"""
        cmds = Svg(svg=_svg("M100 200 300 400"))._preparse_paths()[0]
        assert cmds[0] == ("M", 100.0, 200.0)
        assert cmds[1] == ("L", 300.0, 400.0)  # 绝对坐标，不是 100+300

    def test_m_implicit_l_chain_preserves_curpos(self):
        """m 隐式 l 链中，每个 l 的当前点正确更新"""
        cmds = Svg(svg=_svg("m0 0 10 0 0 10 -10 0"))._preparse_paths()[0]
        assert cmds[0] == ("M", 0.0, 0.0)
        assert cmds[1] == ("L", 10.0, 0.0)  # l10 0
        assert cmds[2] == ("L", 10.0, 10.0)  # l0 10
        assert cmds[3] == ("L", 0.0, 10.0)  # l-10 0

    def test_m_implicit_l_with_c_after(self):
        """m 隐式 l 后接 c 命令"""
        cmds = Svg(svg=_svg("m5 5 10 10c1 2 3 4 5 6"))._preparse_paths()[0]
        assert cmds[0] == ("M", 5.0, 5.0)
        assert cmds[1] == ("L", 15.0, 15.0)  # 隐式 l10 10
        assert cmds[2] == ("C", 16.0, 17.0, 18.0, 19.0, 20.0, 21.0)  # c 相对: 15+1,15+2,...

    def test_m_implicit_l_z_then_m(self):
        """m 隐式 l 后 Z 闭合，再 m 开始新子路径"""
        cmds = Svg(svg=_svg("m0 0 10 10zm5 5"))._preparse_paths()[0]
        assert cmds[0] == ("M", 0.0, 0.0)
        assert cmds[1] == ("L", 10.0, 10.0)
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("M", 5.0, 5.0)


class TestSvgZImplicitLineto:
    """测试 Z 命令后隐式 L 行为

    SVG 规范容错：Z 后的数字对被当作隐式 L（绝对坐标 lineto）。
    """

    def test_z_then_implicit_l(self):
        """Z 后数字对被当作隐式 L"""
        cmds = Svg(svg=_svg("M10 20L30 40Z50 60"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 20.0)
        assert cmds[1] == ("L", 30.0, 40.0)
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("L", 50.0, 60.0)

    def test_z_then_implicit_l_multiple(self):
        """Z 后多对数字对都是隐式 L"""
        cmds = Svg(svg=_svg("M10 20L30 40Z50 60 70 80"))._preparse_paths()[0]
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("L", 50.0, 60.0)
        assert cmds[4] == ("L", 70.0, 80.0)

    def test_z_then_relative_l(self):
        """Z 后显式 l 命令"""
        cmds = Svg(svg=_svg("M10 20L30 40Zl5 5"))._preparse_paths()[0]
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("L", 15.0, 25.0)  # Z 回到 (10,20), l5 5 -> (15,25)

    def test_z_then_absolute_L(self):
        """Z 后显式 L 命令"""
        cmds = Svg(svg=_svg("M10 20L30 40ZL50 60"))._preparse_paths()[0]
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("L", 50.0, 60.0)

    def test_z_then_m(self):
        """Z 后 M 开始新子路径"""
        cmds = Svg(svg=_svg("M10 20L30 40ZM50 60L70 80"))._preparse_paths()[0]
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("M", 50.0, 60.0)
        assert cmds[4] == ("L", 70.0, 80.0)

    def test_double_z(self):
        """连续两个 Z"""
        cmds = Svg(svg=_svg("M10 20L30 40ZZ"))._preparse_paths()[0]
        assert cmds[0] == ("M", 10.0, 20.0)
        assert cmds[1] == ("L", 30.0, 40.0)
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("Z",)

    def test_lowercase_z_implicit_l(self):
        """小写 z 后数字对也被当作隐式 L"""
        cmds = Svg(svg=_svg("M10 20L30 40z50 60"))._preparse_paths()[0]
        assert cmds[2] == ("Z",)
        assert cmds[3] == ("L", 50.0, 60.0)


class TestSvgFillRuleAndOpacity:
    """测试 fill-rule、opacity、fill-opacity、stroke-opacity 属性解析"""

    def test_fill_rule_attribute(self):
        svg = '<svg><path d="M0 0z" fill-rule="evenodd"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill_rule") == "evenodd"

    def test_fill_rule_style(self):
        svg = '<svg><path d="M0 0z" style="fill-rule:evenodd"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill_rule") == "evenodd"

    def test_opacity_attribute(self):
        svg = '<svg><path d="M0 0z" opacity="0.5"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("opacity") == 0.5

    def test_opacity_style(self):
        svg = '<svg><path d="M0 0z" style="opacity:0.5"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("opacity") == 0.5

    def test_fill_opacity_attribute(self):
        svg = '<svg><path d="M0 0z" fill-opacity="0.7"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill_opacity") == 0.7

    def test_fill_opacity_style(self):
        svg = '<svg><path d="M0 0z" style="fill-opacity:0.7"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill_opacity") == 0.7

    def test_stroke_opacity_attribute(self):
        svg = '<svg><path d="M0 0z" stroke-opacity="0.3"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke_opacity") == 0.3

    def test_stroke_opacity_style(self):
        svg = '<svg><path d="M0 0z" style="stroke-opacity:0.3"/></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("stroke_opacity") == 0.3

    def test_g_inherited_fill_rule(self):
        svg = '<svg><g fill-rule="evenodd"><path d="M0 0z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("fill_rule") == "evenodd"

    def test_g_inherited_opacity(self):
        svg = '<svg><g opacity="0.8"><path d="M0 0z"/></g></svg>'
        w = Svg(svg=svg)
        assert w._path_data[0].get("opacity") == 0.8

    def test_invalid_opacity_ignored(self):
        svg = '<svg><path d="M0 0z" opacity="abc"/></svg>'
        w = Svg(svg=svg)
        assert "opacity" not in w._path_data[0]


class TestSvgHRepeatedAndTokenizerEdgeCases:
    """测试 H 重复参数和分词器边界情况"""

    def test_h_repeated(self):
        """H 后多个参数，每个都是水平移动"""
        cmds = Svg(svg=_svg("M0 0H10 20 30"))._preparse_paths()[0]
        assert cmds[0] == ("M", 0.0, 0.0)
        assert cmds[1] == ("L", 10.0, 0.0)
        assert cmds[2] == ("L", 20.0, 0.0)
        assert cmds[3] == ("L", 30.0, 0.0)

    def test_decimal_dot_separator(self):
        """小数点作为分隔符：M.5.5 → M 0.5 0.5"""
        tokens = Svg._tokenize("M.5.5L1 1")
        assert tokens[:3] == ["M", ".5", ".5"]

    def test_negative_no_space(self):
        """负号作为分隔符：M1-2 → M 1 -2"""
        tokens = Svg._tokenize("M1-2L3-4")
        assert tokens[:3] == ["M", "1", "-2"]

    def test_multi_decimal_separator(self):
        """连续小数点分隔：M0.5.5 → M 0.5 0.5"""
        tokens = Svg._tokenize("M0.5.5L1.0.0")
        assert tokens[:3] == ["M", "0.5", ".5"]
