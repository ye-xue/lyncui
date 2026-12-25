"""ListView 行视觉（行高 / 分割线 / hover）与 GridView gutter / 单元格内边距 / 自动减列。

覆盖审计残余项：

- F-PRIM-10：ListView 行高 32/40/48、分割线 ``border_secondary``、hover ``fill_secondary``。
- F-PRIM-08：GridView gutter 16、单元格内边距、窄宽自动减列。

约束：既有默认行为（Flutter 自由布局 / GridView 零内边距）保持向后兼容，
行视觉仅在显式 ``size`` / ``row_height`` / ``divided`` 时启用；GridView 内边距
仅在显式 ``cell_padding`` 时生效（见实现 docstring 与任务偏离说明）。
"""

from lyncui.core.events import EventType
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Column, Component, GridView, ListView, Text, Window
from lyncui.ui._metrics import table_metrics
from lyncui.ui.enums import ComponentSize


class _FixedChild(Component):
    """首选尺寸固定的测试子项（受约束时收缩）。"""

    def __init__(self, width=50, height=30):
        super().__init__()
        self._pref_w = width
        self._pref_h = height

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


def _row_height_calls(ctx, color, *, height=1.0):
    """绘制调用中填充色 == color 且高度 == height 的矩形（行分割线）。"""
    return [
        c
        for c in ctx.find_calls("draw_rectangle")
        if c["fill"] == color and c["rect"].height == height
    ]


# ============================================================================
# ListView：行高
# ============================================================================


class TestListViewRowHeight:
    def test_three_tiers_match_metrics(self):
        # 审计要求 32 / 40 / 48；来源为既有 table_metrics(size)["row_height"]
        assert ListView(size="small").effective_row_height == float(
            table_metrics(ComponentSize.SMALL)["row_height"]
        )
        assert ListView(size="medium").effective_row_height == 40.0
        assert ListView(size="large").effective_row_height == 48.0
        assert ListView(size="small").effective_row_height == 32.0

    def test_row_mode_disabled_by_default(self):
        lv = ListView()
        assert lv.row_mode is False
        assert lv.size is ComponentSize.MEDIUM
        assert lv.effective_row_height == 40.0  # medium 档位值（布局不启用）

    def test_size_enables_row_height_in_layout(self):
        children = [_FixedChild(80, 10) for _ in range(3)]
        lv = ListView(children=children, size="small", padding=0, spacing=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 500))
        assert [c.height for c in children] == [32.0, 32.0, 32.0]
        assert [c.offset_y for c in children] == [0.0, 32.0, 64.0]
        assert lv._content_size == 96.0

    def test_medium_and_large_layout(self):
        medium = [_FixedChild(80, 1) for _ in range(2)]
        ListView(children=medium, size="medium", padding=0, spacing=0).layout(
            BoxConstraints(0, 300, 0, 500)
        )
        assert medium[1].offset_y == 40.0

        large = [_FixedChild(80, 1) for _ in range(2)]
        ListView(children=large, size="large", padding=0, spacing=0).layout(
            BoxConstraints(0, 300, 0, 500)
        )
        assert large[1].offset_y == 48.0

    def test_explicit_row_height_override(self):
        children = [_FixedChild(80, 1) for _ in range(2)]
        lv = ListView(children=children, row_height=50, padding=0, spacing=0)
        lv.layout(BoxConstraints(0, 300, 0, 500))
        assert lv.row_mode is True
        assert lv.effective_row_height == 50.0
        assert children[1].offset_y == 50.0

    def test_horizontal_row_mode_uses_main_axis_extent(self):
        child = _FixedChild(10, 20)
        lv = ListView(
            children=[child],
            size="small",
            scroll_direction="horizontal",
            padding=0,
            spacing=0,
            scrollbar_mode="never",
        )
        lv.layout(BoxConstraints(0, 300, 0, 300))
        assert child.width == 32.0

    def test_default_layout_unchanged(self):
        child = _FixedChild(50, 30)
        lv = ListView(children=[child], padding=0, spacing=0)
        lv.layout(BoxConstraints(0, 300, 0, 500))
        assert child.height == 30.0  # 默认仍按子项首选尺寸排列
        assert lv._content_size == 30.0


# ============================================================================
# ListView：分割线
# ============================================================================


class TestListViewDividers:
    def _make(self, headless_runner, lv, width=300, height=200):
        win = Window(title="t", width=width, height=height, child=lv)
        runner = headless_runner(win)
        runner.pump_frame()
        return runner

    def test_dividers_drawn_between_rows(self, headless_runner):
        lv = ListView(
            children=[Component() for _ in range(3)],
            size="medium",
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv)
        theme = theme_manager.current_theme
        ctx = runner.pump_frame()
        dividers = _row_height_calls(ctx, theme.border_secondary)
        assert len(dividers) == 2
        assert [c["rect"].y for c in dividers] == [40.0, 80.0]
        assert all(c["rect"].width == 300.0 for c in dividers)

    def test_divided_opt_in_on_free_layout(self, headless_runner):
        # 非行模式：显式 divided=True 也可按实际子项几何绘制分割线
        lv = ListView(children=[Component() for _ in range(3)], divided=True, padding=0, scrollbar_mode="never")
        runner = self._make(headless_runner, lv)
        theme = theme_manager.current_theme
        ctx = runner.pump_frame()
        dividers = _row_height_calls(ctx, theme.border_secondary)
        assert [c["rect"].y for c in dividers] == [30.0, 60.0]

    def test_dividers_off_by_default(self, headless_runner):
        lv = ListView(children=[Component() for _ in range(3)], padding=0, scrollbar_mode="never")
        runner = self._make(headless_runner, lv)
        theme = theme_manager.current_theme
        ctx = runner.pump_frame()
        assert _row_height_calls(ctx, theme.border_secondary) == []


# ============================================================================
# ListView：行 hover
# ============================================================================


class TestListViewHover:
    def _make(self, headless_runner, lv, width=300, height=200):
        win = Window(title="t", width=width, height=height, child=lv)
        runner = headless_runner(win)
        runner.pump_frame()
        return runner

    def _hover_calls(self, ctx):
        theme = theme_manager.current_theme
        return [c for c in ctx.find_calls("draw_rectangle") if c["fill"] == theme.fill_secondary]

    def test_hover_draws_fill_secondary_on_hovered_row(self, headless_runner):
        lv = ListView(
            children=[Component() for _ in range(3)],
            size="medium",
            divided=False,
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv)
        runner.move_mouse(50, 50)  # 第 2 行（y 40..80）
        ctx = runner.pump_frame()
        hovers = self._hover_calls(ctx)
        assert hovers, "hover 行应绘制 fill_secondary 背景"
        hover = hovers[-1]["rect"]
        assert hover.y == 40.0
        assert hover.height == 40.0
        assert hover.width == 300.0

    def test_hover_cleared_on_leave(self, headless_runner):
        lv = ListView(
            children=[Component() for _ in range(3)],
            size="medium",
            divided=False,
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv)
        runner.move_mouse(50, 50)
        assert self._hover_calls(runner.pump_frame())

        lv._handle_hover_leave(None)
        assert lv._hover_pos is None
        assert self._hover_calls(runner.pump_frame()) == []

    def test_disabled_does_not_hover_and_clears_residual(self, headless_runner):
        lv = ListView(
            children=[Component() for _ in range(3)],
            size="medium",
            divided=False,
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv)
        runner.move_mouse(50, 50)
        assert self._hover_calls(runner.pump_frame())

        lv.disabled = True
        runner.pump_frame()
        assert lv._hover_pos is None
        runner.move_mouse(50, 50)  # disabled 时移动不产生 hover
        assert self._hover_calls(runner.pump_frame()) == []

    def test_hover_tracks_scrolled_row(self, headless_runner):
        # 滚动后同一局部坐标应命中新的行（渲染期按最新 bounds 解析）
        lv = ListView(
            children=[Component() for _ in range(10)],
            size="medium",
            divided=False,
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv, height=100)
        runner.move_mouse(50, 10)  # 第 1 行
        first = self._hover_calls(runner.pump_frame())[-1]["rect"]
        assert first.y == 0.0

        lv.scroll_offset = 40
        lv.layout(BoxConstraints(0, 300, 0, 100))
        runner.pump_frame()
        second = self._hover_calls(runner.pump_frame())[-1]["rect"]
        # 滚动 40 后 y=10 落在原第 2 行（新 offset_y=0）
        assert second.y == 0.0 and second.height == 40.0

    # ── 回归：页面滚动容器不得整页高亮（demo_chart 等所有演示的浅灰背景）──

    def test_free_layout_page_scroller_does_not_hover(self, headless_runner):
        """自由布局（无 size / row_height）默认不绘制行 hover。

        单个 ``child`` 就是「一行」，若照常高亮会把整页刷成 ``fill_secondary``。
        """
        page = Column(children=[Text(text=f"line {i}") for i in range(20)], spacing=10)
        lv = ListView(padding=20, child=page, scrollbar_mode="never")
        runner = self._make(headless_runner, lv, height=200)

        runner.move_mouse(50, 120)
        assert self._hover_calls(runner.pump_frame()) == []
        # 未启用时连坐标都不记录，避免鼠标移动触发整层重绘
        assert lv._hover_pos is None

    def test_free_layout_hoverable_opt_in_still_hovers(self, headless_runner):
        """自由布局显式 ``hoverable=True`` 仍按子项矩形高亮（向后兼容）。"""
        lv = ListView(
            children=[_FixedChild(100, 50), _FixedChild(100, 50)],
            hoverable=True,
            divided=False,
            padding=0,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv, height=200)

        runner.move_mouse(50, 70)  # 第 2 个 child（y 50..100）
        hover = self._hover_calls(runner.pump_frame())[-1]["rect"]
        assert hover.y == 50.0 and hover.height == 50.0

    def test_hoverable_none_follows_row_mode(self):
        """``hoverable=None``（默认）跟随行模式；显式值与 disabled 覆盖之。"""
        assert ListView(children=[Component()]).effective_hoverable is False
        assert ListView(children=[Component()], size="small").effective_hoverable is True
        assert ListView(children=[Component()], row_height=30).effective_hoverable is True
        assert ListView(children=[Component()], size="small", hoverable=False).effective_hoverable is False
        assert ListView(children=[Component()], hoverable=True).effective_hoverable is True
        assert ListView(children=[Component()], size="small", disabled=True).effective_hoverable is False

    def test_hover_state_cleared_when_row_mode_removed(self, headless_runner):
        lv = ListView(
            children=[Component() for _ in range(3)],
            size="medium",
            divided=False,
            scrollbar_mode="never",
        )
        runner = self._make(headless_runner, lv)
        runner.move_mouse(50, 50)
        assert self._hover_calls(runner.pump_frame())

        lv.size = None  # 退出行模式 → 悬停态清零，下一帧无 hover 绘制
        assert lv._hover_pos is None
        assert self._hover_calls(runner.pump_frame()) == []


# ============================================================================
# ListView：滚动 / 命中语义不因行模式改变
# ============================================================================


class TestListViewRowModeScrollHit:
    def test_scroll_and_hit_unchanged(self):
        children = [_FixedChild(100, 1) for _ in range(10)]
        lv = ListView(children=children, size="medium", padding=0, spacing=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert lv._content_size == 400.0
        assert lv.max_scroll == 200.0

        lv.scroll_offset = 50
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert children[0].offset_y == -50.0
        assert children[1].offset_y == -10.0
        # 局部 y=10 命中第 2 行（滚动后位置上移）
        assert lv.find_component_at(10, 10) is children[1]

    def test_hit_semantics_unchanged_without_row_mode(self):
        child = _FixedChild(100, 50)
        lv = ListView(children=[child], padding=0, spacing=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert lv.find_component_at(10, 10) is child
        assert lv.find_component_at(10, 100) is lv


# ============================================================================
# GridView：gutter
# ============================================================================


class TestGridViewGutter:
    def test_default_gutter_is_16(self):
        assert GridView().gutter == 16.0
        assert GridView().effective_column_spacing == 16.0

    def test_gutter_uses_theme_spacing_token(self):
        theme = theme_manager.current_theme
        assert GridView().gutter == float(theme.spacing_md)

    def test_explicit_gutter_wins_over_spacing(self):
        gv = GridView(gutter=20, spacing=10)
        assert gv.gutter == 20.0
        assert gv.effective_column_spacing == 20.0

    def test_spacing_remains_column_gap_alias(self):
        gv = GridView(spacing=10)
        assert gv.gutter == 10.0
        assert gv.spacing == 10

    def test_default_gutter_affects_layout(self):
        c1 = _FixedChild(50, 20)
        c2 = _FixedChild(50, 20)
        gv = GridView(children=[c1, c2], columns=2, run_spacing=0)
        gv.layout(BoxConstraints(0, 500, 0, 500))
        cell = (500 - 16) / 2
        assert c2.offset_x == cell + 16
        assert c1.offset_x == 0

    def test_explicit_gutter_affects_layout(self):
        c1 = _FixedChild(50, 20)
        c2 = _FixedChild(50, 20)
        gv = GridView(children=[c1, c2], columns=2, gutter=20, run_spacing=0)
        gv.layout(BoxConstraints(0, 500, 0, 500))
        cell = (500 - 20) / 2
        assert c2.offset_x == cell + 20

    def test_gutter_negative_rejected(self):
        gv = GridView(gutter=10)
        gv.gutter = -5
        assert gv.gutter == 0.0  # 非负钳制，不抛错


# ============================================================================
# GridView：自动减列
# ============================================================================


class TestGridViewAutoColumns:
    def test_auto_columns_shrink_on_narrow_width(self):
        children = [_FixedChild(20, 20) for _ in range(4)]
        gv = GridView(children=children, min_cell_width=120, gutter=16, run_spacing=0)
        gv.layout(BoxConstraints(0, 300, 0, 500))
        assert gv.columns == 2
        assert gv._calc_columns(300) == 2
        assert gv._calc_columns(500) == 3
        # 2 列布局：第 3 项换行
        assert children[2].offset_y > children[0].offset_y

    def test_auto_columns_layout_within_bounds(self):
        children = [_FixedChild(20, 20) for _ in range(5)]
        gv = GridView(children=children, min_cell_width=120, gutter=16, run_spacing=0)
        gv.layout(BoxConstraints(0, 300, 0, 500))
        for child in children:
            assert child.offset_x >= 0.0
            assert child.offset_x + child.width <= gv.width + 1e-6
            assert child.offset_y + child.height <= gv.height + 1e-6

    def test_explicit_columns_not_auto_adjusted(self):
        children = [_FixedChild(20, 20) for _ in range(4)]
        gv = GridView(children=children, columns=3, min_cell_width=120, gutter=16, run_spacing=0)
        gv.layout(BoxConstraints(0, 300, 0, 500))
        assert gv.columns == 3
        # 显式 3 列：前 3 项同一行，第 4 项换行
        assert children[0].offset_y == children[1].offset_y == children[2].offset_y == 0.0
        assert children[3].offset_y > 0.0

    def test_default_min_cell_width_derives_from_theme(self):
        theme = theme_manager.current_theme
        assert GridView().effective_min_cell_width == float(theme.height_large) * 3
        assert GridView().effective_min_cell_width == 120.0


# ============================================================================
# GridView：单元格内边距
# ============================================================================


class TestGridViewCellPadding:
    def test_default_cell_padding_zero_keeps_legacy_geometry(self):
        assert GridView().effective_cell_padding == 0.0
        child = _FixedChild(50, 20)
        gv = GridView(children=[child], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert child.offset_x == 0.0
        assert child.offset_y == 0.0

    def test_cell_padding_uses_spacing_token(self):
        pad = float(theme_manager.current_theme.spacing_sm)
        c1 = _FixedChild(50, 20)
        c2 = _FixedChild(50, 20)
        gv = GridView(
            children=[c1, c2],
            columns=2,
            spacing=0,
            run_spacing=0,
            cell_padding=pad,
        )
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert gv.effective_cell_padding == pad
        assert c1.offset_x == pad
        assert c1.offset_y == pad
        # 行高 = 内容 + 2 × 内边距
        assert gv.height == 20 + 2 * pad
        # 第二列内容盒从 cell_width + pad 开始
        assert c2.offset_x == 400 / 2 + pad

    def test_cell_padding_layout_within_bounds(self):
        pad = float(theme_manager.current_theme.spacing_sm)
        children = [_FixedChild(20, 20) for _ in range(5)]
        gv = GridView(
            children=children,
            min_cell_width=120,
            gutter=16,
            run_spacing=0,
            cell_padding=pad,
        )
        gv.layout(BoxConstraints(0, 300, 0, 500))
        for child in children:
            assert child.offset_x >= 0.0
            assert child.offset_x + child.width <= gv.width + 1e-6
            assert child.offset_y + child.height <= gv.height + 1e-6

    def test_cell_padding_negative_clamped(self):
        gv = GridView(cell_padding=8)
        gv.cell_padding = -4
        assert gv.effective_cell_padding == 0.0


# ============================================================================
# GridView：虚拟滚动模式下的 gutter / 内边距不破坏既有几何
# ============================================================================


class TestGridViewVirtualGeometry:
    def test_virtual_grid_uses_gutter_columns(self):
        items = [_FixedChild(10, 10) for _ in range(10)]
        gv = GridView(
            children=items,
            columns=2,
            gutter=20,
            run_spacing=0,
            item_extent=40,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))
        row0 = [c for c in items[:2]]
        assert row0[1].offset_x == (400 - 20) / 2 + 20
        assert row0[0].offset_y == row0[1].offset_y == 0.0

    def test_virtual_grid_cell_padding_insets_child(self):
        pad = 8
        items = [_FixedChild(10, 10) for _ in range(4)]
        gv = GridView(
            children=items,
            columns=2,
            spacing=0,
            run_spacing=0,
            cell_padding=pad,
            item_extent=40,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))
        assert items[0].offset_x == pad
        assert items[0].offset_y == pad
        assert items[0].height == 40 - 2 * pad


# ============================================================================
# 事件类型冒烟：hover 监听不吞事件（滚动仍可达）
# ============================================================================


def test_listview_still_scrolls_with_row_visuals(headless_runner):
    lv = ListView(
        children=[Component() for _ in range(20)],
        size="medium",
        scrollbar_mode="never",
        padding=0,
    )
    win = Window(title="t", width=300, height=100, child=lv)
    runner = headless_runner(win)
    runner.pump_frame()
    assert lv.max_scroll > 0
    runner.dispatch_mouse(EventType.MOUSE_WHEEL, 50, 50, wheel_delta=-120)
    runner.pump_frame()
    assert lv.scroll_offset > 0
