"""Tabs P1-3：窄宽 / 长标签标题截断，不压相邻标签（GUIDE_design §3.4 / §3.6）。

等分兜底算法不变；标题按实际可用宽度截断并追加省略号，绘制宽度取截断后
测量宽度。宽松宽度下零视觉变化。
"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext, HeadlessRunner
from lyncui.ui import TabItem, Tabs, Text, Window
from lyncui.ui._metrics import tabs_metrics

_LONG_LABELS = [
    "这是一个很长很长的标签",
    "另一个非常非常长的标签",
    "第三个同样很长的标签",
]


def _build(width=260, tab_position="top"):
    items = [TabItem(label, label, children=Text(label)) for label in _LONG_LABELS]
    tabs = Tabs(items=items, tab_position=tab_position)
    window = Window(title="tabs-overflow", width=width, height=320, children=[tabs])
    runner = HeadlessRunner(window)
    runner.setup()
    ctx = runner.pump_frame()
    return tabs, window, runner, ctx


def _dispose(window, runner):
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


def _available_width(title) -> float:
    """标题文字可用宽度（与实现同口径：关闭槽 / 内边距 / 图标 + 间距之外）。"""
    icon_w = title._icon_size()[0]
    icon_gap = float(tabs_metrics(title._tabs_ref.size)["icon_gap"]) if title._icon is not None else 0.0
    return title.width - title._close_slot() - 2 * title._padding_x - icon_w - icon_gap


def _render_title(title):
    context = HeadlessGraphicsContext()
    title.render(context)
    return context, [call for call in context.calls if call["method"] == "draw_text"]


def test_narrow_tabs_truncate_titles_with_ellipsis():
    tabs, window, runner, ctx = _build()
    try:
        assert any(text.endswith("…") for text in ctx.texts())
        # 等分兜底算法不变：各标题矩形等宽
        widths = {round(tabs._title_rects[i][2]) for i in range(len(_LONG_LABELS))}
        assert len(widths) == 1
    finally:
        _dispose(window, runner)


def test_each_title_draw_stays_within_available_width():
    tabs, window, runner, _ctx = _build()
    try:
        truncated = False
        for title in tabs._tab_titles:
            available = _available_width(title)
            context, labels = _render_title(title)
            assert len(labels) <= 1
            if not labels:
                # 放不下任何文本（含省略号）时零绘制（标题字号 14，省略号宽 14）
                assert available <= 14.0
                continue
            call = labels[0]
            measured, _ = context.measure_text(call["text"], call["font"])
            assert call["rect"].width == pytest.approx(measured)
            assert call["rect"].width <= available + 1e-6
            truncated = truncated or call["text"].endswith("…")
        assert truncated
    finally:
        _dispose(window, runner)


def test_vertical_tabs_also_truncate():
    tabs, window, runner, _ctx = _build(width=200, tab_position="left")
    try:
        rendered = [
            labels[0]["text"] for _context, labels in (_render_title(title) for title in tabs._tab_titles) if labels
        ]
        assert any(text.endswith("…") for text in rendered)
    finally:
        _dispose(window, runner)


def test_wide_tabs_keep_full_titles():
    tabs, window, runner, ctx = _build(width=900)
    try:
        rendered = [
            labels[0]["text"] for _context, labels in (_render_title(title) for title in tabs._tab_titles) if labels
        ]
        assert rendered == _LONG_LABELS
        assert not any(text.endswith("…") for text in ctx.texts())
    finally:
        _dispose(window, runner)
