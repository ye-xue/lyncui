"""TreeSelect 空态回归（F-SEL-01）：空树下拉面板高度塌成 8px 且无空态。

修复后：``TreeSelect`` 把空态视图传给内部 ``Tree``（``_empty_state.create_empty_view``），
空树（含搜索无匹配）显示「暂无数据」，面板高度不低于 120（``Tree.get_preferred_size``
的空态下限）。``empty=`` 可自定义空态视图。
"""

import time

from lyncui.ui import Empty, Padding, TreeSelect, Window
from lyncui.ui._metrics import tree_select_metrics
from lyncui.ui.display.tree import TreeNode

EMPTY_TEXT = "暂无数据"

DATA = [
    TreeNode(
        title="根",
        key="root",
        children=[
            TreeNode(title="子A", key="a"),
            TreeNode(title="子B", key="b"),
        ],
    ),
]

MIN_EMPTY_PANEL_HEIGHT = 120.0


def _make(headless_runner, ts, *, width=500, height=400, x=20, y=20):
    holder = Padding(padding=(x, y, 0, 0), child=ts)
    window = Window(title="ts", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _settle_panel(win, runner, frames: int = 10):
    """确定性推进面板入场动画，让尺寸断言处于稳定 pose。"""
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _open(ts, runner, window, frames: int = 0):
    ts.open = True
    runner.pump_frame()
    _settle_panel(window, runner)
    for _ in range(frames):
        runner.pump_frame()


class TestTreeSelectEmptyState:
    def test_empty_tree_panel_shows_default_empty_state(self, headless_runner):
        ts = TreeSelect()
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)

        assert ts._tree is not None
        assert ts._tree._empty is not None
        assert ts._tree._empty.visible is True
        texts = runner.context.texts()
        assert EMPTY_TEXT in texts

    def test_empty_tree_panel_height_at_least_120(self, headless_runner):
        ts = TreeSelect()
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)

        panel = ts._panel
        assert panel is not None
        assert panel.height >= MIN_EMPTY_PANEL_HEIGHT
        # 非 8px 回归护栏：空态面板不再只有 panel_padding 的高度
        metrics = tree_select_metrics()
        assert panel.height > 2 * metrics["panel_padding_v"]
        assert panel.height <= metrics["max_height"]

    def test_non_empty_tree_hides_empty_state(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)

        assert ts._tree is not None
        assert ts._tree._empty is not None
        assert ts._tree._empty.visible is False
        texts = runner.context.texts()
        assert "根" in texts
        assert EMPTY_TEXT not in texts

    def test_custom_empty_view(self, headless_runner):
        ts = TreeSelect(empty=Empty(description="没有可选节点"))
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)

        texts = runner.context.texts()
        assert "没有可选节点" in texts
        assert EMPTY_TEXT not in texts

    def test_empty_property_runtime_update(self, headless_runner):
        ts = TreeSelect()
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)
        assert EMPTY_TEXT in runner.context.texts()

        ts.empty = Empty(description="运行时自定义")
        runner.pump_frame()
        _settle_panel(window, runner)
        texts = runner.context.texts()
        assert "运行时自定义" in texts
        assert EMPTY_TEXT not in texts
        assert ts._panel is not None
        assert ts._panel.height >= MIN_EMPTY_PANEL_HEIGHT

    def test_search_no_match_shows_empty_state(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, show_search=True, default_expand_all=True)
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)
        assert ts._tree is not None

        ts._tree.search_value = "不存在的关键字"
        runner.pump_frame()
        _settle_panel(window, runner)

        assert ts._tree._visible_nodes() == []
        assert ts._tree._empty is not None
        assert ts._tree._empty.visible is True
        assert EMPTY_TEXT in runner.context.texts()
        assert ts._panel is not None
        assert ts._panel.height >= MIN_EMPTY_PANEL_HEIGHT

    def test_reopen_keeps_empty_state(self, headless_runner):
        """关闭后重开：空态仍可见，面板高度保持 ≥120。"""
        ts = TreeSelect()
        window, runner = _make(headless_runner, ts)
        _open(ts, runner, window)
        assert EMPTY_TEXT in runner.context.texts()

        ts.open = False
        runner.pump_frame()
        _settle_panel(window, runner)
        ts.open = True
        runner.pump_frame()
        _settle_panel(window, runner)

        assert ts._is_open is True
        assert EMPTY_TEXT in runner.context.texts()
        assert ts._panel is not None
        assert ts._panel.height >= MIN_EMPTY_PANEL_HEIGHT
