"""Select 空态回归（F-SEL-01）：空 options / 搜索无匹配 / 自定义空态 / show_empty。

审计证据：空 options 打开下拉面板高度 0、无任何空态。修复后：
- 无选项时下拉面板显示标准空态（``_empty_state.create_empty_view``），高度 > 0；
- 「搜索有词但无匹配」保留既有单行「无匹配结果」，不切换为空态；
- ``empty=`` 可自定义空态视图，``show_empty=False`` 可关闭空态。
"""

import time

from lyncui.ui import Empty, Select, Window
from lyncui.ui._metrics import select_metrics

EMPTY_TEXT = "暂无数据"
NO_MATCH_TEXT = "无匹配结果"


def _opts(*labels):
    return [{"label": label, "value": label} for label in labels]


def _settle_panel(win, runner, frames: int = 10):
    """确定性推进面板入场动画，让交互与绘制断言处于稳定 pose。"""
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _open(headless_runner, select, *, width=400, height=300):
    window = Window(title="T", width=width, height=height, children=[select])
    runner = headless_runner(window)
    runner.pump_frame()
    select._open_dropdown()
    runner.pump_frame()
    _settle_panel(window, runner)
    return window, runner


def _texts(runner):
    return runner.context.texts()


class TestSelectEmptyState:
    def test_empty_options_render_default_empty_state(self, headless_runner):
        select = Select()
        _window, runner = _open(headless_runner, select)

        assert select.dropdown_open is True
        assert EMPTY_TEXT in _texts(runner)
        overlay = select._overlay
        assert overlay is not None
        assert overlay._options_list is not None
        assert overlay._options_list.empty is not None
        # 空态视图可见且铺满 ListView（居中由 Empty/ListView._layout_empty 承担）
        empty_view = overlay._options_list.empty
        assert empty_view.visible is True
        assert empty_view.width > 0
        assert empty_view.height > 0

    def test_empty_dropdown_height_positive(self, headless_runner):
        select = Select()
        _window, runner = _open(headless_runner, select)

        height = select._get_dropdown_height()
        assert height > 0
        assert height >= select.effective_item_height
        panel = select._overlay._dropdown_panel
        assert panel is not None
        assert panel.height == height
        # 滚动条不显示（空态无滚动内容）
        assert select._overlay._options_list.max_scroll == 0

    def test_empty_height_uses_empty_padding_tokens(self, headless_runner):
        select = Select(size="large")
        _window, runner = _open(headless_runner, select)

        metrics = select_metrics(select.size)
        assert select._get_dropdown_height() >= select.effective_item_height
        assert metrics["empty_padding"] >= 0
        # 高度由空态视图自然高度 + 上下 empty_padding 推导（而非任意常量）
        empty_view = select._overlay._options_list.empty
        assert empty_view is not None
        _w, pref_h = empty_view.get_preferred_size()
        assert select._get_dropdown_height() >= pref_h + 2 * metrics["empty_padding"]
        assert select._get_dropdown_height() >= select.effective_item_height

    def test_options_present_hides_empty_state(self, headless_runner):
        select = Select(options=_opts("A", "B"))
        _window, runner = _open(headless_runner, select)

        texts = _texts(runner)
        assert "A" in texts
        assert EMPTY_TEXT not in texts
        assert select._overlay._options_list.empty is None
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert select._get_dropdown_height() == 2 * select.effective_item_height + panel_pad * 2

    def test_custom_empty_view(self, headless_runner):
        select = Select(empty=Empty(description="没有可选值"))
        _window, runner = _open(headless_runner, select)

        texts = _texts(runner)
        assert "没有可选值" in texts
        assert EMPTY_TEXT not in texts

    def test_search_no_match_keeps_single_row(self, headless_runner):
        select = Select(options=_opts("apple", "banana"), show_search=True)
        _window, runner = _open(headless_runner, select)

        select._on_filter_input_change("无匹配关键字")
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)

        texts = _texts(runner)
        assert NO_MATCH_TEXT in texts
        assert EMPTY_TEXT not in texts
        assert select._overlay._options_list.empty is None
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert select._get_dropdown_height() == (
            select._get_filter_height() + select.effective_item_height + panel_pad * 2
        )

    def test_show_empty_false_renders_no_empty_text(self, headless_runner):
        select = Select(show_empty=False)
        _window, runner = _open(headless_runner, select)

        texts = _texts(runner)
        assert EMPTY_TEXT not in texts
        assert select._overlay._options_list.empty is None
        # 关闭空态也保留安全高度，避免再次出现 0 高下拉
        assert select._get_dropdown_height() > 0
        assert select._get_dropdown_height() >= select.effective_item_height

    def test_empty_property_runtime_update(self, headless_runner):
        select = Select()
        _window, runner = _open(headless_runner, select)

        select.empty = Empty(description="运行时自定义")
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)
        assert "运行时自定义" in _texts(runner)

        select.show_empty = False
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)
        assert "运行时自定义" not in _texts(runner)
        assert select._get_dropdown_height() > 0

    def test_empty_options_does_not_open_with_stale_old_options(self, headless_runner):
        """运行期清空 options：空态替代旧选项行，旧行不再渲染。"""
        select = Select(options=_opts("A", "B"))
        _window, runner = _open(headless_runner, select)
        assert "A" in _texts(runner)

        select.options = []
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)

        texts = _texts(runner)
        assert "A" not in texts
        assert EMPTY_TEXT in texts
        assert select._overlay._option_rows == []

    def test_reopen_keeps_empty_state(self, headless_runner):
        """关闭后重开：空态视图重建且仍居中可见（复用实例不得残留旧父组件状态）"""
        select = Select()
        _window, runner = _open(headless_runner, select)

        select._close_dropdown()
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)

        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(select.get_root_window(), runner)

        assert select.dropdown_open is True
        assert EMPTY_TEXT in _texts(runner)
        empty_view = select._overlay._options_list.empty
        assert empty_view is not None
        assert empty_view.visible is True
        assert select._get_dropdown_height() > 0
