"""Table 焦点接入回归（审计 F-TB-05 / F-TB-06）。

覆盖：
- ``on_mount`` 注册 FocusManager（此前从不注册，Tab 遍历不可达）、卸载注销；
- 焦点单元格从「2px 实心 primary 色块」改为统一 focus-visible 焦点环；
- 获得焦点时初始化焦点单元格，方向键立即可用；
- ``paint_bounds`` 为焦点环外扩。
"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import Window
from lyncui.ui._focus_ring import FOCUS_RING_SPREAD
from lyncui.ui.display.virtual_table import Table, TableColumn
from tests.ui._focus_ring_helpers import ring_calls

_KEY_CODES = {"ArrowDown": 40, "ArrowUp": 38, "ArrowRight": 39, "ArrowLeft": 37}


def _columns():
    return [
        TableColumn(data_index="name", title="名称", width=120),
        TableColumn(data_index="age", title="年龄", width=80),
        TableColumn(data_index="city", title="城市", width=120),
    ]


def _data():
    return [
        {"key": "1", "name": "张三", "age": 18, "city": "北京"},
        {"key": "2", "name": "李四", "age": 20, "city": "上海"},
        {"key": "3", "name": "王五", "age": 22, "city": "深圳"},
    ]


def _mount(width=520, height=320):
    table = Table(columns=_columns(), data_source=_data())
    window = Window(title="t", width=width, height=height, children=[table])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return table, window, runner


def _ring_calls(ctx):
    """本次绘制中的统一焦点环（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


class TestTableFocusRegistration:
    def test_registers_on_mount_and_unregisters_on_teardown(self):
        table, window, runner = _mount()
        try:
            assert table in window.focus_manager._focusable_components
            assert table in window.focus_manager.focus_order()
            assert table.paint_bounds() == (
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                table.width + FOCUS_RING_SPREAD * 2,
                table.height + FOCUS_RING_SPREAD * 2,
            )
        finally:
            runner.teardown()
        assert table not in window.focus_manager._focusable_components

    def test_focus_in_initializes_focused_cell_for_keyboard(self):
        table, window, runner = _mount()
        try:
            assert table._focused_cell is None
            window.focus_manager.request_focus(table)
            assert table._focused_cell == (0, 0)

            runner.press_key(_KEY_CODES["ArrowDown"])
            assert table._focused_cell == (1, 0), "聚焦后方向键应立即可用"
            runner.press_key(_KEY_CODES["ArrowRight"])
            assert table._focused_cell == (1, 1)
        finally:
            runner.teardown()

    def test_focused_cell_is_not_overwritten(self):
        table, window, runner = _mount()
        try:
            table._focused_cell = (2, 1)
            window.focus_manager.request_focus(table)
            assert table._focused_cell == (2, 1)
        finally:
            runner.teardown()


class TestTableFocusRing:
    def test_focus_cell_uses_unified_ring(self):
        table, window, runner = _mount()
        try:
            window.focus_manager.request_focus(table)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1, "焦点单元格应绘制统一焦点环外环"

            theme = theme_manager.current_theme
            # 统一焦点环附带 1px primary 实色边框；旧的 2px 实心色块已移除
            assert any(
                call.get("method") == "draw_rectangle"
                and call.get("border") == theme.primary
                and call.get("border_width") == 1.0
                and call.get("fill") is None
                for call in ctx.calls
            )
            assert not any(
                call.get("method") == "draw_rectangle"
                and call.get("border") == theme.primary
                and call.get("border_width") == 2
                for call in ctx.calls
            )
        finally:
            runner.teardown()

    def test_no_ring_without_focused_cell(self):
        table, _window, runner = _mount()
        try:
            ctx = runner.pump_frame()
            assert table._focused_cell is None
            assert _ring_calls(ctx) == []
        finally:
            runner.teardown()
