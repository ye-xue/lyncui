"""Select P1-5：clear 图标 / 多选 chip 关闭命中区扩到 ≥24×24。

视觉尺寸保持不变；命中矩形以中心外扩。chip 关闭命中水平平移进该 chip
矩形、垂直钳制到触发器内，不侵入相邻 chip。
"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import BoxConstraints, Select, SizedBox, Window


def _single_clear_select():
    select = Select(options=[{"label": "a", "value": "a"}], value="a", allow_clear=True)
    select.layout(BoxConstraints(0, 300, 0, 300))
    select._hovered = True
    return select


def _mount_multiple():
    select = Select(
        options=[{"label": "alpha", "value": "alpha"}, {"label": "beta", "value": "beta"}],
        mode="multiple",
        value=["alpha", "beta"],
    )
    window = Window(
        title="select-hit-area",
        width=420,
        height=320,
        children=[SizedBox(width=360, child=select)],
    )
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return select, window, runner


def _dispose(window, runner):
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


def test_clear_hit_rect_is_at_least_24():
    select = _single_clear_select()
    x, y, size = select._clear_icon_rect()
    hit = select._clear_hit_rect()
    assert hit[2] >= 24 and hit[3] >= 24

    center_x = x + size / 2
    assert select._hit_clear_icon(center_x, y - 4) is True
    # 旧 ±2（18×18）口径不会命中 y-4
    assert not (x - 2 <= center_x <= x + size + 2 and y - 2 <= y - 4 <= y + size + 2)
    # 扩展命中之外仍不命中
    assert select._hit_clear_icon(center_x, y - 7) is False


def test_chip_close_hit_rect_expands_within_chip():
    select, window, runner = _mount_multiple()
    try:
        mv = select._multi_view
        assert mv is not None and len(mv._chips) >= 2
        chip = mv._chips[0]
        chip_x, chip_w = chip[1], chip[3]
        hit = mv.close_hit_rect(0)
        assert hit[2] >= 24 and hit[3] >= 24
        assert hit[0] >= chip_x - 1e-9
        assert hit[0] + hit[2] <= chip_x + chip_w + 1e-9
        assert hit[1] >= 0
        assert hit[1] + hit[3] <= mv.height + 1e-9
    finally:
        _dispose(window, runner)


def test_chip_close_hit_accepts_outside_old_slack_and_rejects_neighbor_chip():
    select, window, runner = _mount_multiple()
    try:
        mv = select._multi_view
        assert mv is not None and len(mv._chips) >= 2
        close_x, close_y, size = mv.close_rect(0)
        center_y = close_y + size / 2
        # 旧 ±3 口径之外（x-5 < x-3），新扩展矩形之内
        assert mv.hit_close(close_x - 5, center_y) == 0

        next_chip = mv._chips[1]
        next_text_x = next_chip[1] + 3
        assert mv.hit_close(next_text_x, center_y) == -1
    finally:
        _dispose(window, runner)
