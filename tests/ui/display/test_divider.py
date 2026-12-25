from unittest.mock import MagicMock

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Divider, Row, Text
from lyncui.ui.enums import (
    ComponentSize,
    DividerOrientation,
    DividerTitlePlacement,
    DividerVariant,
)


def _theme():
    return theme_manager.current_theme


class TestDivider:
    def test_default_horizontal(self):
        d = Divider()
        assert d.orientation == DividerOrientation.HORIZONTAL
        assert d.title == ""
        assert d.variant.value == "solid"
        assert d.title_placement == DividerTitlePlacement.CENTER
        assert d.plain is False
        assert d.size is None

    def test_with_text(self):
        d = Divider(title="分割线")
        assert d.title == "分割线"

    def test_vertical(self):
        d = Divider(orientation="vertical")
        assert d.orientation == DividerOrientation.VERTICAL

    def test_dashed(self):
        d = Divider(variant="dashed")
        assert d.variant.value == "dashed"

    def test_dotted(self):
        d = Divider(variant="dotted")
        assert d.variant == DividerVariant.DOTTED

    def test_layout_horizontal(self):
        d = Divider()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_vertical(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w > 0
        assert h > 0

    def test_direction_setter(self):
        d = Divider()
        d.orientation = "vertical"
        assert d.orientation == DividerOrientation.VERTICAL
        d.orientation = DividerOrientation.HORIZONTAL
        assert d.orientation == DividerOrientation.HORIZONTAL

    def test_enum_string_conversion(self):
        d = Divider(orientation="horizontal")
        assert d.orientation == DividerOrientation.HORIZONTAL
        d2 = Divider(orientation="vertical")
        assert d2.orientation == DividerOrientation.VERTICAL
        d3 = Divider(title_placement="start")
        assert d3.title_placement == DividerTitlePlacement.START
        d3.title_placement = "end"
        assert d3.title_placement == DividerTitlePlacement.END

    def test_size_enum_conversion(self):
        d = Divider(size="small")
        assert d.size == ComponentSize.SMALL
        d.size = "medium"
        assert d.size == ComponentSize.MEDIUM
        d.size = None
        assert d.size is None


class TestDividerPreferredSize:
    """antd 6 默认间距：水平 24/16，size 覆盖 8/16；垂直 8"""

    def test_horizontal_no_text_height(self):
        d = Divider()
        _, ph = d.get_preferred_size()
        assert d.margin_vertical == 24
        assert ph == _theme().spacing_lg * 2 + d.line_width
        assert ph == 49

    def test_horizontal_with_text_height(self):
        d = Divider(title="分割")
        _, ph = d.get_preferred_size()
        assert d.margin_vertical == 16
        assert ph == _theme().spacing_md * 2 + _theme().line_height_lg
        assert ph == 56

    def test_horizontal_plain_uses_body_line_height(self):
        d = Divider(title="分割", plain=True)
        _, ph = d.get_preferred_size()
        assert ph == _theme().spacing_md * 2 + _theme().line_height_base
        assert ph == 54

    def test_horizontal_margin_differs_by_text(self):
        d_no_text = Divider()
        d_with_text = Divider(title="分割")
        assert d_with_text.margin_vertical < d_no_text.margin_vertical

    def test_size_overrides_horizontal_margins(self):
        assert Divider(size="small").margin_vertical == _theme().spacing_xs == 8
        assert Divider(size="medium").margin_vertical == _theme().spacing_md == 16
        assert Divider(size="large").margin_vertical == _theme().spacing_lg == 24
        assert Divider(size="small", title="标题").margin_vertical == 8
        assert Divider(size="medium", title="标题").margin_vertical == 16
        assert Divider(size="large", title="标题").margin_vertical == 16

    def test_explicit_margin_wins_over_size(self):
        d = Divider(size="small", margin_vertical=30)
        assert d.margin_vertical == 30

    def test_vertical_no_text_width(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        pw, ph = d.get_preferred_size()
        assert d.margin_horizontal == _theme().spacing_xs == 8
        assert pw == 8 * 2 + d.line_width
        assert pw == 17

    def test_vertical_size_does_not_change_margin(self):
        d = Divider(orientation=DividerOrientation.VERTICAL, size="small")
        pw, _ = d.get_preferred_size()
        assert pw == 17

    def test_vertical_no_text_min_height(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        _, ph = d.get_preferred_size()
        # antd：垂直分割线 height = 0.9em（随正文字号）
        assert ph == round(_theme().font_size_base * 0.9)
        assert ph > d.line_width

    def test_vertical_with_text_width(self):
        d = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        pw, _ = d.get_preferred_size()
        assert d.title_padding == _theme().font_size_lg
        assert pw == 8 * 2 + d.title_padding * 2 + _theme().font_size_lg
        assert pw == 64

    def test_vertical_with_text_min_height(self):
        d = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        _, ph = d.get_preferred_size()
        padding = d.title_padding
        text_height = padding * 2 + len("分割") * _theme().font_size_lg
        assert ph == text_height + padding * 4
        assert ph > text_height

    def test_title_padding_default_is_one_em(self):
        assert Divider(title="x").title_padding == _theme().font_size_lg
        assert Divider(title="x", plain=True).title_padding == _theme().font_size_base
        assert Divider(title="x", title_padding=6).title_padding == 6


class TestDividerLayout:
    def test_horizontal_fills_parent_width(self):
        d = Divider()
        w, h = d.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500

    def test_horizontal_height_uses_preferred(self):
        d = Divider()
        _, pref_h = d.get_preferred_size()
        w, h = d.layout(BoxConstraints(0, 500, 0, 500))
        assert h == pref_h

    def test_vertical_fills_parent_height_when_finite(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        w, h = d.layout(BoxConstraints(0, 500, 0, 200))
        assert h == 200

    def test_vertical_width_uses_preferred(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        pw, _ = d.get_preferred_size()
        w, h = d.layout(BoxConstraints(0, 500, 0, 200))
        assert w == pw

    def test_vertical_infinite_height_no_text(self):
        d = Divider(orientation=DividerOrientation.VERTICAL)
        w, h = d.layout(BoxConstraints(0, 500, 0, float("inf")))
        assert w == 17
        assert h == round(_theme().font_size_base * 0.9)  # antd: 0.9em
        assert h > d.line_width

    def test_vertical_infinite_height_with_text(self):
        d = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        _, pref_h = d.get_preferred_size()
        w, h = d.layout(BoxConstraints(0, 500, 0, float("inf")))
        assert h == pref_h

    def test_vertical_with_text_fills_parent_height(self):
        d = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        _, pref_h = d.get_preferred_size()
        w, h = d.layout(BoxConstraints(0, 500, 0, 200))
        assert h == 200
        assert h >= pref_h


class TestDividerVerticalVisibility:
    """回归：Row 处于无界高度链路时垂直分割线必须仍绘制出线条"""

    def test_vertical_no_text_draws_line_in_unbounded_row(self):
        row = Row(children=[Text(text="左"), Divider(orientation=DividerOrientation.VERTICAL), Text(text="右")])
        row.layout(BoxConstraints(0, 500, 0, float("inf")))

        divider = row._children[1]
        ctx = MagicMock()
        divider.render(ctx)

        assert ctx.draw_rectangle.call_count == 1
        rect = ctx.draw_rectangle.call_args.args[0]
        assert rect.height > divider.line_width

    def test_vertical_with_text_draws_top_and_bottom_lines(self):
        divider = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        divider.layout(BoxConstraints(0, 500, 0, float("inf")))

        ctx = MagicMock()
        divider.render(ctx)

        assert ctx.draw_rectangle.call_count == 2
        top_rect, bottom_rect = (call.args[0] for call in ctx.draw_rectangle.call_args_list)
        assert top_rect.height > 0
        assert bottom_rect.height > 0


class TestDividerSetBounds:
    def test_vertical_stretches_to_parent_height(self):
        row = Row(
            children=[
                Text(text="左"),
                Divider(orientation=DividerOrientation.VERTICAL),
                Text(text="右"),
            ],
            spacing=4,
            padding=0,
        )
        row_w, row_h = row.layout(BoxConstraints(0, 500, 0, 500))

        divider = row._children[1]
        assert divider.height == row_h

    def test_horizontal_keeps_own_height(self):
        d = Divider()
        d.layout(BoxConstraints(0, 500, 0, 500))
        original_height = d.height
        d.set_bounds_internal(0, 0, 500, original_height)
        assert d.height == original_height


class TestDividerAntdStyle:
    """视觉规格对齐 antd 6：colorSplit 线色 / heading·plain 标题 / titlePlacement / 线型"""

    def test_default_line_color_uses_border_secondary(self):
        d = Divider()
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        assert ctx.draw_rectangle.call_args.kwargs["fill_color"] == _theme().border_secondary

    def test_color_override(self):
        red = Color.from_hex("#FF0000")
        d = Divider(color=red)
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        assert ctx.draw_rectangle.call_args.kwargs["fill_color"] == red

    def test_heading_title_style(self):
        d = Divider(title="标题")
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        font = ctx.draw_text.call_args.args[2]
        assert font.size == _theme().font_size_lg
        assert font.weight == 500  # antd: -with-text fontWeight 500

    def test_plain_title_style(self):
        d = Divider(title="标题", plain=True)
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        font = ctx.draw_text.call_args.args[2]
        assert font.size == _theme().font_size_base
        assert font.weight == 400

    @staticmethod
    def _rail_widths(placement, title="标题"):
        d = Divider(title=title, title_placement=placement)
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)
        rects = [call.args[0] for call in ctx.draw_rectangle.call_args_list]
        assert len(rects) == 2
        return rects[0].width, rects[1].width, d

    def test_title_placement_center_splits_evenly(self):
        left, right, _ = self._rail_widths("center")
        assert abs(left - right) <= 1

    def test_title_placement_start_short_rail_ratio(self):
        left, right, d = self._rail_widths("start")
        remaining = 500 - (d._text_metrics[0] + d.title_padding * 2)
        assert left < right
        assert abs(left - remaining * 0.05) <= 1

    def test_title_placement_end_short_rail_ratio(self):
        left, right, d = self._rail_widths("end")
        remaining = 500 - (d._text_metrics[0] + d.title_padding * 2)
        assert left > right
        assert abs(right - remaining * 0.05) <= 1

    def test_dashed_line_is_segmented(self):
        d = Divider(variant="dashed")
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        calls = ctx.draw_rectangle.call_args_list
        assert len(calls) > 10
        assert all(call.args[0].height == d.line_width for call in calls)

    def test_dotted_line_uses_dot_pattern(self):
        d = Divider(variant="dotted")
        d.layout(BoxConstraints(0, 500, 0, 100))
        ctx = MagicMock()
        d.render(ctx)

        calls = ctx.draw_rectangle.call_args_list
        assert len(calls) > 100
        assert all(call.args[0].height == 1 for call in calls)


class TestDividerTitleOverflow:
    """F-DA-26：长标题不得画出组件矩形（按可用宽度截断 + 省略号）。"""

    def test_long_title_clamped_within_width(self):
        d = Divider(title="这是一个非常非常长的分割线标题，应该被截断显示省略号")
        d.layout(BoxConstraints.tight(120, 40))
        ctx = MagicMock()
        d.render(ctx)

        text_calls = [call for call in ctx.method_calls if call[0] == "draw_text"]
        assert text_calls
        text, rect = text_calls[0].args[0], text_calls[0].args[1]
        assert rect.x + rect.width <= d.width
        assert text.endswith("…")
        assert text != d.title

    def test_short_title_not_truncated(self):
        d = Divider(title="分组")
        d.layout(BoxConstraints.tight(300, 40))
        ctx = MagicMock()
        d.render(ctx)

        texts = [call.args[0] for call in ctx.method_calls if call[0] == "draw_text"]
        assert texts == ["分组"]
