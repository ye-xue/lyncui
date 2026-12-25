"""Table P1：size / expandable / 右冻结 / rowClassName / onRow 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Table, TableColumn, Text, Window


def _rows(count=12):
    return [
        {"key": str(i), "name": f"row-{i}", "age": i, "status": "bad" if i % 3 == 0 else "ok"}
        for i in range(count)
    ]


def _columns():
    return [
        TableColumn("name", "Name", width=140),
        TableColumn("age", "Age", width=80, sorter=True),
        TableColumn("status", "Status", width=120),
    ]


def _mount(table, width=700, height=480):
    win = Window(title="t", width=width, height=height, children=[table])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestTableSize:
    def test_size_presets(self):
        small = Table(columns=_columns(), data_source=_rows(), size="small")
        assert (small.row_height, small.header_height) == (32.0, 36.0)
        medium = Table(columns=_columns(), data_source=_rows())
        assert (medium.row_height, medium.header_height) == (40.0, 44.0)
        large = Table(columns=_columns(), data_source=_rows(), size="large")
        assert (large.row_height, large.header_height) == (48.0, 52.0)

    def test_explicit_heights_survive_size_change(self):
        table = Table(columns=_columns(), data_source=_rows(), row_height=36, size="small")
        table.size = "large"
        assert table.row_height == 36.0
        assert table.header_height == 52.0  # 未显式指定 → 跟随 size

    def test_size_change_updates_defaults(self):
        table = Table(columns=_columns(), data_source=_rows())
        table.size = "small"
        assert table.row_height == 32.0
        assert table.header_height == 36.0


class TestTableExpandable:
    def test_toggle_and_callbacks(self):
        expands = []
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            expandable=True,
            expand_render=lambda record, idx: Text(text=f"detail-{record['name']}"),
            expand_height=60,
            on_expand=lambda expanded, record: expands.append((expanded, record.get("name"))),
        )
        _, runner = _mount(table)
        try:
            assert table.expanded_row_keys == set()
            base = table._get_row_base_height(0)
            table.toggle_row_expand_at(0)
            runner.pump_frame()
            assert table.expanded_row_keys == {"0"}
            assert table.effective_row_height_at(0) == base + 60
            assert expands == [(True, "row-0")]

            ctx = runner.pump_frame()
            assert "detail-row-0" in ctx.texts()

            table.toggle_row_expand("0")
            runner.pump_frame()
            assert table.expanded_row_keys == set()
            assert expands[-1] == (False, "row-0")
            assert table.effective_row_height_at(0) == base
        finally:
            runner.teardown()

    def test_caret_click_toggles(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
        )
        _, runner = _mount(table)
        try:
            runner.click(6, int(table.header_height + table.row_height / 2))
            runner.pump_frame()
            assert table.expanded_row_keys == {"0"}
            runner.click(6, int(table.header_height + table.row_height / 2))
            runner.pump_frame()
            assert table.expanded_row_keys == set()
        finally:
            runner.teardown()

    def test_collapsed_caret_points_right(self):
        from unittest.mock import MagicMock

        from lyncui.ui import BoxConstraints

        table = Table(
            columns=_columns(),
            data_source=_rows(),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
        )
        table.layout(BoxConstraints.tight(300, 200))
        ctx = MagicMock()
        table._render_expand_carets(ctx)
        assert ctx.draw_polygon.called
        points = ctx.draw_polygon.call_args.args[0]
        xs = [p[0] for p in points]
        assert xs.count(min(xs)) == 2, f"折叠态箭头左侧应为竖直边: {points}"
        assert max(xs) > min(xs)

    def test_carets_clipped_to_body_viewport(self):
        from lyncui.ui import BoxConstraints

        from ._spy_context import SpyContext

        table = Table(
            columns=_columns(),
            data_source=_rows(60),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
            expand_height=48,
        )
        table.layout(BoxConstraints.tight(300, 240))
        ctx = SpyContext()
        table._render_expand_carets(ctx)
        methods = [c["method"] for c in ctx.calls]
        assert "save_clip" in methods and "restore_clip" in methods
        clip = next(c for c in ctx.calls if c["method"] == "clip_rect")
        body = table._body_clip()
        # 裁剪区 = body 垂直范围 ∩ 首列热区（14px），不再画到表格外
        assert clip["y"] == body[1]
        assert clip["h"] == body[3]
        assert clip["x"] >= 0
        assert clip["x"] + clip["w"] <= table.width
        assert clip["w"] == 14
        assert methods.index("clip_rect") < methods.index("draw_polygon") < methods.index("restore_clip")

    def test_caret_geometry_follows_first_column_scroll(self):
        from lyncui.ui import BoxConstraints

        from ._spy_context import SpyContext

        table = Table(
            columns=[TableColumn("name", "Name", width=200), TableColumn("age", "Age", width=200)],
            data_source=_rows(60),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
        )
        table.layout(BoxConstraints.tight(300, 240))
        table._on_h_scrollbar_scroll(6)
        geometry = table._expand_caret_geometry()
        assert geometry is not None
        first_x, left, right = geometry
        assert first_x == -6
        assert (left, right) == (0.0, 8.0)
        ctx = SpyContext()
        table._render_expand_carets(ctx)
        clip = next(c for c in ctx.calls if c["method"] == "clip_rect")
        assert (clip["x"], clip["w"]) == (0, 8)
        points = next(c["points"] for c in ctx.calls if c["method"] == "draw_polygon")
        assert min(p[0] for p in points) == -2  # 三角随首列左移

    def test_carets_hidden_when_first_column_scrolled_out(self):
        from lyncui.ui import BoxConstraints

        from ._spy_context import SpyContext

        table = Table(
            columns=[TableColumn("name", "Name", width=100), TableColumn("age", "Age", width=200)],
            data_source=_rows(60),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
        )
        table.layout(BoxConstraints.tight(300, 240))
        table._on_h_scrollbar_scroll(150)
        assert table._expand_caret_geometry() is None
        ctx = SpyContext()
        table._render_expand_carets(ctx)
        assert ctx.method_count("draw_polygon") == 0

    def test_caret_hot_zone_follows_horizontal_scroll(self):
        table = Table(
            columns=[TableColumn("name", "Name", width=200), TableColumn("age", "Age", width=200)],
            data_source=_rows(60),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
        )
        _, runner = _mount(table, width=300, height=480)
        try:
            table._on_h_scrollbar_scroll(6)
            runner.pump_frame()
            row_y = int(table.header_height + table.row_height / 2)
            # 热区内（首列左边界起 14px，被视口裁到 8px）点击可切换
            runner.click(5, row_y)
            runner.pump_frame()
            assert table.expanded_row_keys == {"0"}
            # 热区外的 x=10 不再触发（三角已随首列左移出该点）
            runner.click(10, row_y)
            runner.pump_frame()
            assert table.expanded_row_keys == {"0"}
        finally:
            runner.teardown()

    def test_expand_detail_follows_wheel_scroll(self):
        from lyncui.core.events import EventType

        table = Table(
            columns=_columns(),
            data_source=_rows(60),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
            expand_height=48,
        )
        _, runner = _mount(table)
        try:
            table.toggle_row_expand("0")
            runner.pump_frame()
            before = table._expand_components["0"].offset_y
            runner.dispatch_mouse(EventType.MOUSE_WHEEL, 100, 100, wheel_delta=-120)
            runner.pump_frame()
            assert table.scroll_offset > 0
            # 展开详情是 layout 阶段定位的子组件，滚动后必须重排跟随（不能停在旧坐标）
            expected = (
                table._header_height
                + table._get_row_y_position(0)
                - table.scroll_offset
                + table._get_row_base_height(0)
            )
            assert table._expand_components["0"].offset_y == expected
            assert table._expand_components["0"].offset_y != before
        finally:
            runner.teardown()

    def test_initial_expanded_keys(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            expandable=True,
            expand_render=lambda record, idx: Text(text="detail"),
            expanded_row_keys={"1"},
        )
        _, runner = _mount(table)
        try:
            assert table.effective_row_height_at(1) > table.effective_row_height_at(0)
        finally:
            runner.teardown()

    def test_expand_disabled_without_config(self):
        table = Table(columns=_columns(), data_source=_rows())
        table.toggle_row_expand_at(0)
        assert table.expanded_row_keys == set()


class TestTableRightFrozen:
    def test_last_columns_pinned_to_right(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            right_frozen_col_count=1,
            frozen_col_count=1,
        )
        _, runner = _mount(table)
        try:
            widths = table._get_col_widths(table.width - table._v_scrollbar_width)
            starts = table._col_x_starts(widths)
            expected = table.width - table._v_scrollbar_width - widths[-1]
            assert abs(starts[-1] - expected) < 0.5
            # 首列固定在 0
            assert starts[0] == 0
        finally:
            runner.teardown()

    def test_horizontal_scroll_excludes_right_frozen(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            right_frozen_col_count=1,
        )
        table.preferred_width = 260
        _, runner = _mount(table, width=260)
        try:
            widths = table._get_col_widths(table.width - table._v_scrollbar_width)
            non_frozen = sum(widths[:-1])
            expected = max(0, non_frozen - (table.width - table._v_scrollbar_width - widths[-1]))
            assert table._h_max_scroll == expected
        finally:
            runner.teardown()

    def test_render_with_right_frozen(self):
        table = Table(columns=_columns(), data_source=_rows(), right_frozen_col_count=1)
        _, runner = _mount(table)
        try:
            ctx = runner.pump_frame()
            assert "row-0" in ctx.texts()
        finally:
            runner.teardown()


class TestTableRowHooks:
    def test_row_class_name_dict_style(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_class_name=lambda record, idx: {"bg_color": "#FFF1F0"} if record["status"] == "bad" else None,
        )
        assert table._row_style(0, _rows()[0]) == {"bg_color": "#FFF1F0"}
        assert table._row_style(1, _rows()[1]) == {}

    def test_row_class_name_named_class(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_class_name=lambda record, idx: "bad-row" if record["status"] == "bad" else None,
            row_classes={"bad-row": {"bg_color": "#FFF1F0"}},
        )
        assert table._row_style(0, _rows()[0]) == {"bg_color": "#FFF1F0"}

    def test_on_row_click(self):
        clicks = []
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            on_row=lambda record, idx: {"on_click": lambda event: clicks.append((idx, record["name"]))},
        )
        _, runner = _mount(table)
        try:
            runner.click(60, int(table.header_height + table.row_height / 2))
            assert clicks == [(0, "row-0")]
        finally:
            runner.teardown()

    def test_on_row_exception_ignored(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            on_row=lambda record, idx: {"on_click": lambda event: (_ for _ in ()).throw(RuntimeError("boom"))},
        )
        _, runner = _mount(table)
        try:
            runner.click(60, int(table.header_height + table.row_height / 2))
        finally:
            runner.teardown()

    def test_on_row_error_returns_empty(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            on_row=lambda record, idx: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        assert table._row_event_handlers(_rows()[0], 0) == {}
