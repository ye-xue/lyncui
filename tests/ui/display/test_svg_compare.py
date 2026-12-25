"""对比当前 SVG 路径解析与 svg.path 开源库的端点一致性

需要安装 svg.path: pip install svg.path
如果未安装，整个测试模块会被跳过。
"""

import os

import pytest

try:
    from svg.path import Arc, Close, CubicBezier, Line, Move, QuadraticBezier, parse_path

    HAS_SVG_PATH = True
except ImportError:
    HAS_SVG_PATH = False

from lyncui.ui.display.svg import Svg

pytestmark = pytest.mark.skipif(not HAS_SVG_PATH, reason="svg.path not installed")


def _svg(path_d):
    return f'<svg><path d="{path_d}"/></svg>'


def _compare_endpoints(d):
    """对比当前实现与 svg.path 的端点，返回不匹配数"""
    ref = parse_path(d)
    parsed = Svg(svg=_svg(d))._preparse_paths()[0]

    p_idx = 0
    mismatches = 0
    for seg in ref:
        if isinstance(seg, Arc):
            ref_end = (seg.end.real, seg.end.imag)
            c_segs = []
            while p_idx < len(parsed) and parsed[p_idx][0] == "C":
                c_segs.append(parsed[p_idx])
                p_idx += 1
                our_end = (c_segs[-1][5], c_segs[-1][6])
                if abs(our_end[0] - ref_end[0]) < 0.1 and abs(our_end[1] - ref_end[1]) < 0.1:
                    break
            if c_segs:
                our_end = (c_segs[-1][5], c_segs[-1][6])
                if abs(our_end[0] - ref_end[0]) > 0.1 or abs(our_end[1] - ref_end[1]) > 0.1:
                    mismatches += 1
        elif isinstance(seg, (Move, Line, CubicBezier, QuadraticBezier)):
            if p_idx < len(parsed):
                cmd = parsed[p_idx]
                ref_end = (seg.end.real, seg.end.imag)
                if cmd[0] in ("M", "L"):
                    our_end = (cmd[1], cmd[2])
                elif cmd[0] == "C":
                    our_end = (cmd[5], cmd[6])
                else:
                    p_idx += 1
                    continue
                if abs(our_end[0] - ref_end[0]) > 0.001 or abs(our_end[1] - ref_end[1]) > 0.001:
                    mismatches += 1
                p_idx += 1
        elif isinstance(seg, Close):
            if p_idx < len(parsed):
                p_idx += 1
    return mismatches


# ---- 参数化测试数据 ----
# (path_data, label, skip_ref)
# skip_ref=True 表示 svg.path 不支持该语法，只验证我们能解析
COMPARE_TESTS = [
    # 分词器
    ("M.5.5L1 1", "decimal_dot", False),
    ("M1-2L3-4", "negative_no_space", False),
    ("M1e2 2e-1L3E1 4", "scientific_notation", False),
    ("M0.5.5L1.0.0", "multi_decimal", False),
    ("M.1.2L.3.4", "leading_dot", False),
    ("M+1+2L+3+4", "positive_sign", True),
    ("M0,0L10,10", "comma", False),
    # M/m
    ("M10 20 30 40", "M_implicit_L", False),
    ("m10 20 30 40", "m_implicit_l", False),
    # H/h/V/v
    ("M0 0H10V10H0Z", "h_v", False),
    ("M0 0h10v10h-10z", "h_v_relative", False),
    ("M0 0H10 20 30", "H_repeated", False),
    # C/c/S/s
    ("M0 0C10 20 30 40 50 60", "C", False),
    ("M0 0c10 20 30 40 50 60", "c_relative", False),
    ("M0 0C10 20 30 40 50 60S90 100 110 120", "S_after_C", False),
    ("M0 0S30 40 50 60", "S_without_C", False),
    ("M0 0C10 20 30 40 50 60S90 100 110 120S150 160 170 180", "double_S", False),
    ("M0 0Q30 40 50 60S90 100 110 120", "S_after_Q", False),
    # Q/q/T/t
    ("M0 0Q30 40 50 60", "Q", False),
    ("M0 0Q30 40 50 60T90 100", "T_after_Q", False),
    ("M0 0T50 60", "T_without_Q", False),
    ("M0 0Q30 40 50 60T90 100T130 140", "double_T", False),
    ("M0 0C10 20 30 40 50 60T90 100", "T_after_C", False),
    # A/a
    ("M0 0A25 25 0 0 1 50 50", "A", False),
    ("M0 0A25 25 0 1 1 50 50", "A_large", False),
    ("M0 0A50 25 30 0 1 100 0", "A_rotated", False),
    ("M0 0A50 50 0 1 1 0.001 0", "A_near_full", False),
    ("M0 0A5 5 0 0 1 20 0", "A_radius_correction", False),
    ("M-5.5-67.5a7.5,7.5,0,1,0,15,0a7.5,7.5,0,1,0,-15,0", "A_tiger", False),
    ("M0 0A0.01 0.01 0 0 1 0.002 0", "A_tiny", False),
    ("M0 0A100 1 0 0 1 200 0", "A_flat_ellipse", False),
    # Z
    ("M0 0L10 10Z", "Z", False),
    ("M10 20L30 40Z50 60", "Z_implicit_L", True),
    ("M10 20L30 40Zl5 5", "Z_then_l", True),
    ("M10 20L30 40ZM50 60L70 80", "Z_then_M", False),
    # 复杂
    ("m-34.6,266.4-10,7.6s10.4-7.6,14-6.4c0,0-6.8,11.2-7.6,16.4", "tiger_style", False),
    ("M0 0L10 10ZM20 20L30 30Z", "multi_subpath", False),
    ("m0 0 10 10 20 20zm5 5 15 15z", "multi_m", False),
]


class TestSvgPathLibraryComparison:
    """与 svg.path 开源库端点对比测试"""

    @pytest.mark.parametrize("d,label,skip_ref", COMPARE_TESTS, ids=[t[1] for t in COMPARE_TESTS])
    def test_endpoint_match(self, d, label, skip_ref):
        if skip_ref:
            # svg.path 不支持，只验证我们能解析
            parsed = Svg(svg=_svg(d))._preparse_paths()
            assert len(parsed) > 0
            assert len(parsed[0]) > 0
        else:
            mismatches = _compare_endpoints(d)
            assert mismatches == 0, f"{label}: {mismatches} endpoint mismatches"

    def test_tiger_svg_all_paths(self):
        """Tiger SVG 全部路径端点对比"""
        tiger_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "examples", "assets", "Ghostscript_Tiger.svg"
        )
        tiger_path = os.path.normpath(tiger_path)
        with open(tiger_path, "r", encoding="utf-8") as f:
            tiger_svg_content = f.read()

        w = Svg(svg=tiger_svg_content)
        all_parsed = w._preparse_paths()

        total_mismatches = 0
        for idx in range(len(all_parsed)):
            d = w._path_data[idx]["d"]
            ref = parse_path(d)
            parsed = all_parsed[idx]

            p_idx = 0
            for seg in ref:
                if isinstance(seg, Arc):
                    ref_end = (seg.end.real, seg.end.imag)
                    c_segs = []
                    while p_idx < len(parsed) and parsed[p_idx][0] == "C":
                        c_segs.append(parsed[p_idx])
                        p_idx += 1
                        our_end = (c_segs[-1][5], c_segs[-1][6])
                        if abs(our_end[0] - ref_end[0]) < 0.1 and abs(our_end[1] - ref_end[1]) < 0.1:
                            break
                    if c_segs:
                        our_end = (c_segs[-1][5], c_segs[-1][6])
                        if abs(our_end[0] - ref_end[0]) > 0.01 or abs(our_end[1] - ref_end[1]) > 0.01:
                            total_mismatches += 1
                elif isinstance(seg, (Move, Line, CubicBezier)):
                    if p_idx < len(parsed):
                        cmd = parsed[p_idx]
                        ref_end = (seg.end.real, seg.end.imag)
                        if cmd[0] in ("M", "L"):
                            our_end = (cmd[1], cmd[2])
                        elif cmd[0] == "C":
                            our_end = (cmd[5], cmd[6])
                        else:
                            p_idx += 1
                            continue
                        if abs(our_end[0] - ref_end[0]) > 0.01 or abs(our_end[1] - ref_end[1]) > 0.01:
                            total_mismatches += 1
                        p_idx += 1
                elif isinstance(seg, Close):
                    if p_idx < len(parsed):
                        p_idx += 1

        assert total_mismatches == 0, f"Tiger SVG has {total_mismatches} endpoint mismatches"
