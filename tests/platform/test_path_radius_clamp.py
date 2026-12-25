"""Path 圆角半径钳制回归（低风险防御，F-PRIM-15 收尾项）。

背景：圆角矩形半径超过短边的一半（``min(w, h) / 2``）时，弧段会在短边方向
翻转 / 自交，Direct2D 几何出现异常（小尺寸组件配大圆角）。两后端 ``add_rect``
统一先钳到短边一半：合法半径与直角原样保留（视觉零变化），超界值给出
可预期的胶囊 / 圆角几何。

覆盖：
- headless ``HeadlessPath.add_rect`` 记录钳制后的半径（超界 → 短边一半）；
- 合法半径（0 / 小于等于上限）原样记录，避免正常圆角被改写；
- 退化矩形（0 宽 / 高）与浮点上限；
- D2D 后端辅助函数同口径；D2D 工厂可用时验证 ``D2DPath.add_rect`` 真实路径
  不再抛错（无法创建 COM 几何时只做辅助函数级断言并说明）。
"""

import sys

import pytest

from lyncui.core import Rect
from lyncui.platform.headless import HeadlessGraphicsContext, HeadlessPath
from lyncui.platform.headless.context import clamp_rect_radius as headless_clamp


def _recorded_radius(rect: Rect, radius: float):
    path = HeadlessPath()
    path.add_rect(rect, radius)
    op = path.ops[-1]
    assert op["op"] == "add_rect"
    assert op["rect"] is rect
    return op["radius"]


class TestHeadlessPathClamp:
    def test_oversized_radius_clamped_to_half_short_edge(self):
        assert _recorded_radius(Rect(0, 0, 100, 50), 40) == 25.0
        assert _recorded_radius(Rect(0, 0, 10, 10), 99) == 5.0

    def test_legal_radius_unchanged(self):
        # 恰好等于上限 / 普通圆角 / 直角：原样记录，视觉零变化
        assert _recorded_radius(Rect(0, 0, 100, 50), 25) == 25
        assert _recorded_radius(Rect(0, 0, 100, 50), 2.5) == 2.5
        assert _recorded_radius(Rect(0, 0, 100, 50), 0) == 0

    def test_float_limit_uses_half_short_edge(self):
        # 短边 7 → 上限 3.5，保留浮点精度
        assert _recorded_radius(Rect(0, 0, 11, 7), 10) == 3.5

    def test_degenerate_rect_clamps_to_zero(self):
        assert _recorded_radius(Rect(0, 0, 0, 50), 10) == 0.0
        assert _recorded_radius(Rect(0, 0, 100, 0), 10) == 0.0

    def test_context_created_path_uses_same_clamp(self):
        ctx = HeadlessGraphicsContext()
        path = ctx.create_path()
        path.add_rect(Rect(0, 0, 20, 40), 100)
        assert path.ops[-1]["radius"] == 10.0

    def test_helper_matches_recorded_value(self):
        assert headless_clamp(100, 50, 40) == 25.0
        assert headless_clamp(100, 50, 25) == 25
        assert headless_clamp(7, 11, 10) == 3.5
        assert headless_clamp(0, 50, 10) == 0.0
        # radius <= 0 视为直角：保持原值（后端按直角绘制）
        assert headless_clamp(10, 10, 0) == 0
        assert headless_clamp(10, 10, -1) == -1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Direct2D only")
class TestD2DPathClamp:
    """D2D 后端同口径：辅助函数可独立测试，COM 工厂可用时再验证真实路径。"""

    @pytest.fixture(autouse=True)
    def d2d_path_module(self):
        # 仅在 win32 且 D2D 绑定可导入时可测；导入失败按环境不可用跳过
        try:
            from lyncui.platform.windows import d2d_path
        except Exception as exc:  # pragma: no cover - 环境不可用分支
            pytest.skip(f"D2D 绑定不可导入：{exc}")
        return d2d_path

    def test_helper_matches_headless_contract(self, d2d_path_module):
        clamp = d2d_path_module.clamp_rect_radius
        assert clamp(100, 50, 40) == 25.0
        assert clamp(10, 10, 99) == 5.0
        assert clamp(100, 50, 25) == 25
        assert clamp(11, 7, 10) == 3.5
        assert clamp(0, 50, 10) == 0.0
        assert clamp(10, 10, 0) == 0
        assert clamp(10, 10, -1) == -1

    def test_helper_parity_with_headless(self, d2d_path_module):
        cases = [(100, 50, 40), (10, 10, 99), (11, 7, 10), (0, 50, 10), (100, 50, 2.5)]
        for width, height, radius in cases:
            assert d2d_path_module.clamp_rect_radius(width, height, radius) == headless_clamp(
                width, height, radius
            ), (width, height, radius)

    def test_add_rect_oversized_radius_builds_without_error(self, d2d_path_module):
        """COM 工厂可用时：超界半径真实走 D2DPath.add_rect 不再几何异常。"""
        from lyncui.platform.windows import d2d_renderer as d2d

        if not d2d.initialize_direct2d():
            pytest.skip("Direct2D / DirectWrite 不可用")
        path = d2d_path_module.D2DPath()
        try:
            path.add_rect(Rect(0, 0, 10, 10), 99)
            path.close()
        finally:
            path.dispose()
