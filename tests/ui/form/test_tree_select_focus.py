"""TreeSelect 焦点可见性回归（审计 P1-6，GUIDE_design §3.2 / §3.8）。

覆盖：

- 挂载后进入 ``FocusManager`` / Tab 焦点链，卸载 / teardown 后注销；
- ``request_focus`` 后绘制统一焦点环（2px 10% 外环 + 1px 语义色边框），
  ``clear_focus`` 后不再绘制；
- ``paint_bounds()`` 按 :data:`FOCUS_RING_SPREAD` 外扩绘图边界；
- error / warning 状态焦点环保留语义色；
- disabled 由 ``FocusManager`` 拒绝聚焦，不绘制焦点环。

headless 测试：绘制记录用 ``HeadlessGraphicsContext``，焦点环检测复用
``tests/ui/_focus_ring_helpers.py``。
"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import TreeSelect, Window
from lyncui.ui._focus_ring import FOCUS_RING_ALPHA, FOCUS_RING_SPREAD
from lyncui.ui.display.tree import TreeNode
from tests.ui._focus_ring_helpers import assert_ring_rect, ring_calls

_TREE_DATA = [
    TreeNode(
        title="根",
        key="root",
        children=[TreeNode(title="子A", key="a"), TreeNode(title="子B", key="b")],
    ),
    TreeNode(title="独立", key="solo"),
]


def _mount(headless_runner, tree_select, *, width=360, height=220):
    window = Window(title="T", width=width, height=height, child=tree_select)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window


def _render(component):
    """独立 headless 绘制上下文渲染（局部坐标，便于断言焦点环几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


class TestTreeSelectFocusRegistration:
    def test_mount_registers_and_teardown_unregisters(self, headless_runner):
        tree_select = TreeSelect(tree_data=_TREE_DATA)
        runner, window = _mount(headless_runner, tree_select)

        assert tree_select in window.focus_manager._focusable_components
        assert tree_select in window.focus_manager.focus_order()

        runner.teardown()
        assert tree_select not in window.focus_manager._focusable_components


class TestTreeSelectFocusRing:
    def test_ring_visible_only_when_focused(self, headless_runner):
        tree_select = TreeSelect(tree_data=_TREE_DATA)
        runner, window = _mount(headless_runner, tree_select)
        try:
            assert ring_calls(runner.pump_frame().calls) == []

            window.focus_manager.request_focus(tree_select)
            rings = ring_calls(runner.pump_frame().calls)
            assert len(rings) == 1
            ring = rings[0]
            color = ring["fill"] if ring.get("fill") is not None else ring["border"]
            assert color.a == FOCUS_RING_ALPHA
            # 外边界 = 组件布局矩形外扩 FOCUS_RING_SPREAD
            assert_ring_rect(
                ring,
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                tree_select.width + FOCUS_RING_SPREAD * 2,
                tree_select.height + FOCUS_RING_SPREAD * 2,
            )

            window.focus_manager.clear_focus()
            assert ring_calls(runner.pump_frame().calls) == []
        finally:
            runner.teardown()

    def test_paint_bounds_expands_for_focus_ring(self):
        tree_select = TreeSelect(tree_data=_TREE_DATA)
        tree_select.width, tree_select.height = 220, 32
        assert tree_select.paint_bounds() == pytest.approx(
            (
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                220 + FOCUS_RING_SPREAD * 2,
                32 + FOCUS_RING_SPREAD * 2,
            )
        )

    @pytest.mark.parametrize("status", ["error", "warning"])
    def test_status_ring_uses_semantic_color(self, headless_runner, status):
        """焦点环不得覆盖 error / warning 语义色。"""
        tree_select = TreeSelect(tree_data=_TREE_DATA, status=status)
        _runner, window = _mount(headless_runner, tree_select)

        window.focus_manager.request_focus(tree_select)
        rings = ring_calls(_render(tree_select).calls)
        assert len(rings) == 1
        ring = rings[0]
        color = ring["fill"] if ring.get("fill") is not None else ring["border"]
        theme = theme_manager.current_theme
        expected = theme.error if status == "error" else theme.warning
        assert color.a == FOCUS_RING_ALPHA
        assert color.to_rgb() == expected.to_rgb()

    def test_disabled_is_not_focusable_and_draws_no_ring(self, headless_runner):
        tree_select = TreeSelect(tree_data=_TREE_DATA, disabled=True)
        _runner, window = _mount(headless_runner, tree_select)

        window.focus_manager.request_focus(tree_select)  # FocusManager 拒绝禁用组件
        assert window.focus_manager.has_focus(tree_select) is False
        assert ring_calls(_render(tree_select).calls) == []
