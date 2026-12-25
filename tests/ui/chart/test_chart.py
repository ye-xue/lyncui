"""
Chart 组件完整参数测试
覆盖全部 23 个构造参数 + datasets 子参数 + 所有 setter + 边界条件
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.core.events import EventType, MouseInputEvent
from lyncui.ui import (
    CHART_BAR,
    CHART_BUBBLE,
    CHART_DOUGHNUT,
    CHART_LINE,
    CHART_PIE,
    CHART_POLAR_AREA,
    CHART_RADAR,
    CHART_SCATTER,
    BoxConstraints,
    Chart,
    ChartType,
)
from lyncui.ui._metrics import chart_metrics

# ==================== 1. type — 8 种图表类型 ====================


class TestType:
    def test_default(self):
        assert Chart().type == ChartType.LINE

    @pytest.mark.parametrize(
        "t, const",
        [
            ("line", ChartType.LINE),
            ("bar", ChartType.BAR),
            ("pie", ChartType.PIE),
            ("doughnut", ChartType.DOUGHNUT),
            ("radar", ChartType.RADAR),
            ("polarArea", ChartType.POLAR_AREA),
            ("scatter", ChartType.SCATTER),
            ("bubble", ChartType.BUBBLE),
        ],
    )
    def test_all_types(self, t, const):
        c = Chart(type=t)
        assert c.type == const

    @pytest.mark.parametrize(
        "t, const",
        [
            ("line", ChartType.LINE),
            ("bar", ChartType.BAR),
            ("pie", ChartType.PIE),
            ("doughnut", ChartType.DOUGHNUT),
            ("radar", ChartType.RADAR),
            ("polarArea", ChartType.POLAR_AREA),
            ("scatter", ChartType.SCATTER),
            ("bubble", ChartType.BUBBLE),
        ],
    )
    def test_type_setter(self, t, const):
        c = Chart()
        c.type = t
        assert c.type == const

    def test_type_constants(self):
        """确保常量是 ChartType 枚举值"""
        assert CHART_LINE == ChartType.LINE
        assert CHART_BAR == ChartType.BAR
        assert CHART_PIE == ChartType.PIE
        assert CHART_DOUGHNUT == ChartType.DOUGHNUT
        assert CHART_RADAR == ChartType.RADAR
        assert CHART_POLAR_AREA == ChartType.POLAR_AREA
        assert CHART_SCATTER == ChartType.SCATTER
        assert CHART_BUBBLE == ChartType.BUBBLE


# ==================== 2. data (简单模式) ====================


class TestData:
    def test_default(self):
        assert Chart().data is None

    def test_simple_data(self):
        c = Chart(type="line", data=[10, 20, 30])
        assert c.data == [10, 20, 30]
        assert len(c.datasets) == 1
        assert c.datasets[0]["data"] == [10, 20, 30]

    def test_data_setter(self):
        c = Chart()
        c.data = [1, 2, 3]
        assert c.data == [1, 2, 3]
        assert len(c.datasets) == 1

    def test_empty_list(self):
        c = Chart(data=[])
        assert c.data == []

    def test_float_values(self):
        c = Chart(data=[1.5, 2.7, 3.9])
        assert c.data == [1.5, 2.7, 3.9]

    def test_negative_values(self):
        c = Chart(data=[-10, 20, -30])
        assert c.data == [-10, 20, -30]

    def test_single_value(self):
        c = Chart(data=[42])
        assert c.data == [42]
        assert len(c.datasets[0]["data"]) == 1

    def test_large_values(self):
        c = Chart(data=[1000, 2000, 3000])
        assert c.data == [1000, 2000, 3000]


# ==================== 3. datasets (完整模式) ====================


class TestDatasets:
    def test_default(self):
        assert Chart().datasets == []

    def test_single_dataset(self):
        c = Chart(datasets=[{"label": "A", "data": [10, 20]}])
        assert len(c.datasets) == 1
        assert c.datasets[0]["label"] == "A"

    def test_multi_dataset(self):
        c = Chart(
            datasets=[
                {"label": "A", "data": [10, 20]},
                {"label": "B", "data": [5, 15]},
            ]
        )
        assert len(c.datasets) == 2

    def test_setter(self):
        c = Chart()
        c.datasets = [{"label": "X", "data": [1]}]
        assert len(c.datasets) == 1

    def test_setter_none(self):
        c = Chart(datasets=[{"label": "A", "data": [1]}])
        c.datasets = None
        assert c.datasets == []

    def test_dataset_with_color(self):
        c = Chart(datasets=[{"label": "A", "data": [10], "color": "#FF0000"}])
        assert c.datasets[0]["color"] == "#FF0000"

    def test_override_simple_data(self):
        """datasets 存在时 data 不覆盖"""
        c = Chart(data=[1, 2, 3], datasets=[{"label": "custom", "data": [4, 5]}])
        assert c.datasets[0]["label"] == "custom"


# ==================== 4. labels ====================


class TestLabels:
    def test_default(self):
        assert Chart().labels == []

    def test_set(self):
        c = Chart(labels=["A", "B", "C"])
        assert c.labels == ["A", "B", "C"]

    def test_setter(self):
        c = Chart()
        c.labels = ["X", "Y"]
        assert c.labels == ["X", "Y"]

    def test_none(self):
        c = Chart(labels=None)
        assert c.labels == []

    def test_empty(self):
        c = Chart(labels=[])
        assert c.labels == []

    def test_single(self):
        c = Chart(labels=["Only"])
        assert c.labels == ["Only"]

    def test_long_labels(self):
        c = Chart(labels=["January", "February", "March", "April"])
        assert len(c.labels) == 4


# ==================== 5. colors — 色板 ====================


class TestColors:
    def test_default(self):
        c = Chart()
        assert len(c.colors) > 0
        assert isinstance(c.colors[0], Color)

    def test_custom(self):
        c = Chart(colors=[Color.from_hex("#FF0000"), Color.from_hex("#00FF00"), Color.from_hex("#0000FF")])
        assert c.colors == [Color.from_hex("#FF0000"), Color.from_hex("#00FF00"), Color.from_hex("#0000FF")]

    def test_setter(self):
        c = Chart()
        c.colors = [Color.from_hex("#111"), Color.from_hex("#222")]
        assert c.colors == [Color.from_hex("#111"), Color.from_hex("#222")]

    def test_none_resets_default(self):
        c = Chart(colors=[Color.from_hex("#AAA")])
        c.colors = None
        assert len(c.colors) > 0

    def test_single_color(self):
        c = Chart(colors=[Color.from_hex("#409EFF")])
        assert c.colors == [Color.from_hex("#409EFF")]


# ==================== 6. fill — 填充 ====================


class TestFill:
    def test_default(self):
        assert Chart().fill is False

    def test_true(self):
        assert Chart(fill=True).fill is True

    def test_setter(self):
        c = Chart()
        c.fill = True
        assert c.fill is True

    def test_line_type(self):
        assert Chart(type="line", fill=True).fill is True

    def test_bar_type(self):
        """fill 在 bar 上无意义但允许设置"""
        assert Chart(type="bar", fill=True).fill is True


# ==================== 7. smooth — 平滑曲线 ====================


class TestSmooth:
    def test_default(self):
        assert Chart().smooth is False

    def test_true(self):
        assert Chart(smooth=True).smooth is True

    def test_setter(self):
        c = Chart()
        c.smooth = True
        assert c.smooth is True


# ==================== 8. show_dots — 折线图数据点 ====================


class TestShowDots:
    def test_default(self):
        assert Chart().show_dots is True

    def test_false(self):
        assert Chart(show_dots=False).show_dots is False

    def test_setter(self):
        c = Chart()
        c.show_dots = False
        assert c.show_dots is False


# ==================== 9. show_values — 数值标签 ====================


class TestShowValues:
    def test_default(self):
        assert Chart().show_values is False

    def test_true(self):
        assert Chart(show_values=True).show_values is True

    def test_setter(self):
        c = Chart()
        c.show_values = True
        assert c.show_values is True

    def test_line_with_values(self):
        c = Chart(type="line", data=[10, 20], show_values=True)
        assert c.show_values is True

    def test_bar_with_values(self):
        c = Chart(type="bar", data=[10, 20], show_values=True)
        assert c.show_values is True


# ==================== 10. show_grid — 网格线 ====================


class TestShowGrid:
    def test_default(self):
        assert Chart().show_grid is True

    def test_false(self):
        assert Chart(show_grid=False).show_grid is False

    def test_setter(self):
        c = Chart()
        c.show_grid = False
        assert c.show_grid is False


# ==================== 11. show_labels — 饼图标签 ====================


class TestShowLabels:
    def test_default(self):
        assert Chart().show_labels is True

    def test_false(self):
        assert Chart(show_labels=False).show_labels is False

    def test_setter(self):
        c = Chart()
        c.show_labels = False
        assert c.show_labels is False


# ==================== 12. show_percent — 饼图百分比 ====================


class TestShowPercent:
    def test_default(self):
        assert Chart().show_percent is True

    def test_false(self):
        assert Chart(show_percent=False).show_percent is False

    def test_setter(self):
        c = Chart()
        c.show_percent = False
        assert c.show_percent is False


# ==================== 13. line_width — 折线宽度 ====================


class TestLineWidth:
    def test_default(self):
        assert Chart().line_width == 2.0

    def test_thin(self):
        assert Chart(line_width=0.5).line_width == 0.5

    def test_thick(self):
        assert Chart(line_width=5.0).line_width == 5.0

    def test_int(self):
        assert Chart(line_width=3).line_width == 3

    def test_setter(self):
        c = Chart()
        c.line_width = 4.0
        assert c.line_width == 4.0


# ==================== 14. bar_radius — 柱状图圆角 ====================


class TestBarRadius:
    def test_default(self):
        assert Chart().bar_radius == 2.0

    def test_zero(self):
        assert Chart(bar_radius=0).bar_radius == 0

    def test_large(self):
        assert Chart(bar_radius=10.0).bar_radius == 10.0

    def test_setter(self):
        c = Chart()
        c.bar_radius = 5.0
        assert c.bar_radius == 5.0


# ==================== 15. inner_radius_ratio — 环形图内径比 ====================


class TestInnerRadiusRatio:
    def test_default(self):
        assert Chart().inner_radius_ratio == 0.5

    def test_small(self):
        assert Chart(inner_radius_ratio=0.1).inner_radius_ratio == 0.1

    def test_large(self):
        assert Chart(inner_radius_ratio=0.9).inner_radius_ratio == 0.9

    def test_setter(self):
        c = Chart()
        c.inner_radius_ratio = 0.7
        assert c.inner_radius_ratio == 0.7


# ==================== 16. grid_color — 网格颜色 ====================


class TestGridColor:
    def test_default(self):
        from lyncui.theme import theme_manager

        assert Chart().effective_grid_color == theme_manager.current_theme.border_secondary

    def test_custom(self):
        assert Chart(grid_color=Color.from_hex("#FF0000")).grid_color == Color.from_hex("#FF0000")

    def test_setter(self):
        c = Chart()
        c.grid_color = Color.from_hex("#000000")
        assert c.grid_color == Color.from_hex("#000000")


# ==================== 17. reference_lines — 参考线 ====================


class TestReferenceLines:
    def test_default(self):
        assert Chart().reference_lines == []

    def test_single(self):
        ref = [{"value": 50, "label": "目标", "color": "#F00", "style": "dashed"}]
        c = Chart(reference_lines=ref)
        assert len(c.reference_lines) == 1
        assert c.reference_lines[0]["value"] == 50
        assert c.reference_lines[0]["label"] == "目标"
        assert c.reference_lines[0]["color"] == "#F00"
        assert c.reference_lines[0]["style"] == "dashed"

    def test_multi(self):
        ref = [{"value": 30}, {"value": 60, "style": "solid"}]
        c = Chart(reference_lines=ref)
        assert len(c.reference_lines) == 2
        assert c.reference_lines[1]["value"] == 60

    def test_setter(self):
        c = Chart()
        c.reference_lines = [{"value": 10}]
        assert len(c.reference_lines) == 1

    def test_setter_none(self):
        c = Chart(reference_lines=[{"value": 5}])
        c.reference_lines = None
        assert c.reference_lines == []

    def test_minimal_ref(self):
        """只有 value 也是合法的"""
        c = Chart(reference_lines=[{"value": 42}])
        assert c.reference_lines[0]["value"] == 42

    def test_line_with_refs(self):
        c = Chart(type="line", data=[10, 20], reference_lines=[{"value": 15}])
        assert len(c.reference_lines) == 1

    def test_bar_with_refs(self):
        c = Chart(type="bar", data=[10, 20], reference_lines=[{"value": 15}])
        assert len(c.reference_lines) == 1


# ==================== 18. tooltip — 悬停提示 ====================


class TestTooltip:
    def test_default(self):
        assert Chart().tooltip is True

    def test_disabled(self):
        assert Chart(tooltip=False).tooltip is False

    def test_setter(self):
        c = Chart()
        c.tooltip = False
        assert c.tooltip is False

    def test_initial_state(self):
        c = Chart(data=[10, 20, 30])
        assert c._tooltip_visible is False
        assert c._tooltip_text == ""
        assert c._hover_point is None
        assert c._hover_bar is None
        assert c._hover_slice is None


# ==================== 19. legend — 图例 ====================


class TestLegend:
    def test_default(self):
        assert Chart().legend is True

    def test_disabled(self):
        assert Chart(legend=False).legend is False

    def test_setter(self):
        c = Chart()
        c.legend = False
        assert c.legend is False


# ==================== 20. subtitle — 副标题 ====================


class TestSubtitle:
    def test_default(self):
        assert Chart().subtitle == ""

    def test_set(self):
        assert Chart(subtitle="趋势图").subtitle == "趋势图"

    def test_setter(self):
        c = Chart()
        c.subtitle = "新标题"
        assert c.subtitle == "新标题"

    def test_empty(self):
        c = Chart(subtitle="")
        assert c.subtitle == ""

    def test_long(self):
        s = "A very long subtitle that describes the chart"
        assert Chart(subtitle=s).subtitle == s


# ==================== 19a. title — 标题 ====================


class TestTitle:
    def test_default(self):
        assert Chart().title == ""

    def test_set(self):
        assert Chart(title="销售趋势").title == "销售趋势"

    def test_setter(self):
        c = Chart()
        c.title = "新标题"
        assert c.title == "新标题"

    def test_empty(self):
        c = Chart(title="")
        assert c.title == ""

    def test_none(self):
        c = Chart(title=None)
        assert c.title == ""

    def test_long(self):
        s = "A very long title that describes the chart"
        assert Chart(title=s).title == s

    def test_with_subtitle(self):
        c = Chart(title="主标题", subtitle="副标题")
        assert c.title == "主标题"
        assert c.subtitle == "副标题"

    def test_title_offset(self):
        c = Chart(title="标题")
        assert c._title_offset() == chart_metrics()["title_height"]
        c.title = ""
        assert c._title_offset() == 0

    def test_no_title_offset(self):
        c = Chart()
        assert c._title_offset() == 0


# ==================== 20a. background_color — 图表背景色 ====================


class TestBackgroundColor:
    def test_default(self):
        assert Chart().background_color is None

    def test_set(self):
        assert Chart(background_color=Color.from_hex("#F5F7FA")).background_color == Color.from_hex("#F5F7FA")

    def test_setter(self):
        c = Chart()
        c.background_color = Color.from_hex("#FFF3E0")
        assert c.background_color == Color.from_hex("#FFF3E0")

    def test_empty(self):
        c = Chart(background_color=None)
        assert c.background_color is None

    def test_line_with_bg(self):
        c = Chart(type="line", data=[10, 20], background_color=Color.from_hex("#F0F0F0"))
        assert c.background_color == Color.from_hex("#F0F0F0")

    def test_pie_with_bg(self):
        c = Chart(type="pie", data=[10, 20], background_color=Color.from_hex("#FFE0B2"))
        assert c.background_color == Color.from_hex("#FFE0B2")


# ==================== 21. stacked — 堆叠柱状图 ====================


class TestStacked:
    def test_default(self):
        assert Chart().stacked is False

    def test_true(self):
        assert Chart(stacked=True).stacked is True

    def test_setter(self):
        c = Chart()
        c.stacked = True
        assert c.stacked is True

    def test_bar_stacked(self):
        c = Chart(type="bar", stacked=True, datasets=[{"data": [10, 20]}, {"data": [5, 15]}])
        assert c.stacked is True


# ==================== 22. index_axis — 水平/垂直柱状图 ====================


class TestIndexAxis:
    def test_default(self):
        from lyncui.ui import ChartIndexAxis

        assert Chart().index_axis is ChartIndexAxis.X

    def test_y(self):
        from lyncui.ui import ChartIndexAxis

        assert Chart(index_axis="y").index_axis is ChartIndexAxis.Y

    def test_setter(self):
        from lyncui.ui import ChartIndexAxis

        c = Chart()
        c.index_axis = "y"
        assert c.index_axis is ChartIndexAxis.Y

    def test_back_to_x(self):
        from lyncui.ui import ChartIndexAxis

        c = Chart(index_axis="y")
        c.index_axis = "x"
        assert c.index_axis is ChartIndexAxis.X


# ==================== 23. scales — 自定义坐标轴 ====================


class TestScales:
    def test_default(self):
        assert Chart().scales == {}

    def test_y_only(self):
        c = Chart(scales={"y": {"min": 0, "max": 100}})
        assert c.scales == {"y": {"min": 0, "max": 100}}

    def test_xy(self):
        c = Chart(scales={"x": {"min": 0, "max": 50}, "y": {"min": 10, "max": 90}})
        assert c.scales["x"]["min"] == 0
        assert c.scales["y"]["max"] == 90

    def test_r(self):
        """雷达图 r 轴"""
        c = Chart(scales={"r": {"min": 0, "max": 100}})
        assert c.scales["r"]["max"] == 100

    def test_setter(self):
        c = Chart()
        c.scales = {"y": {"min": -10, "max": 110}}
        assert c.scales["y"]["min"] == -10

    def test_setter_none(self):
        c = Chart(scales={"y": {"min": 0}})
        c.scales = None
        assert c.scales == {}

    def test_get_scale_config_exists(self):
        c = Chart(scales={"y": {"min": 0, "max": 100}})
        assert c._get_scale_config("y") == {"min": 0, "max": 100}

    def test_get_scale_config_missing(self):
        c = Chart(scales={"y": {"min": 0}})
        assert c._get_scale_config("x") == {}

    def test_get_scale_config_r(self):
        c = Chart(scales={"r": {"min": 0, "max": 100}})
        assert c._get_scale_config("r") == {"min": 0, "max": 100}

    def test_min_only(self):
        c = Chart(scales={"y": {"min": 0}})
        assert c._get_scale_config("y") == {"min": 0}

    def test_max_only(self):
        c = Chart(scales={"y": {"max": 200}})
        assert c._get_scale_config("y") == {"max": 200}


# ==================== datasets 子参数 ====================


class TestDatasetPointColors:
    def test_none(self):
        c = Chart(datasets=[{"data": [10, 20]}])
        assert c._get_point_color(0, 0) is None

    def test_custom(self):
        c = Chart(datasets=[{"data": [10, 20, 30], "point_colors": [None, Color.from_hex("#F00"), None]}])
        assert c._get_point_color(0, 1) == Color.from_hex("#F00")
        assert c._get_point_color(0, 0) is None
        assert c._get_point_color(0, 2) is None

    def test_out_of_range(self):
        c = Chart(datasets=[{"data": [10], "point_colors": [Color.from_hex("#F00")]}])
        assert c._get_point_color(0, 99) is None

    def test_empty_list(self):
        c = Chart(datasets=[{"data": [10, 20], "point_colors": []}])
        assert c._get_point_color(0, 0) is None

    def test_all_custom(self):
        c = Chart(datasets=[{"data": [1, 2, 3], "point_colors": [Color.from_hex("#AAAAAA"), Color.from_hex("#BBBBBB"), Color.from_hex("#CCCCCC")]}])
        assert c._get_point_color(0, 0) == Color.from_hex("#AAAAAA")
        assert c._get_point_color(0, 1) == Color.from_hex("#BBBBBB")


class TestDatasetBarColors:
    def test_none(self):
        c = Chart(type="bar", datasets=[{"data": [10, 20]}])
        assert c._get_bar_color(0, 0) is None

    def test_custom(self):
        c = Chart(type="bar", datasets=[{"data": [10, 20], "bar_colors": [None, Color.from_hex("#F00")]}])
        assert c._get_bar_color(0, 1) == Color.from_hex("#F00")

    def test_out_of_range(self):
        c = Chart(type="bar", datasets=[{"data": [10], "bar_colors": [Color.from_hex("#F00")]}])
        assert c._get_bar_color(0, 99) is None


class TestDatasetSliceColors:
    def test_all_custom(self):
        c = Chart(type="pie", datasets=[{"data": [1, 2, 3], "slice_color": [Color.from_hex("#AAAAAA"), Color.from_hex("#BBBBBB"), Color.from_hex("#CCCCCC")]}])
        assert c._get_slice_color(0) == Color.from_hex("#AAAAAA")
        assert c._get_slice_color(1) == Color.from_hex("#BBBBBB")
        assert c._get_slice_color(2) == Color.from_hex("#CCCCCC")

    def test_fallback(self):
        """无 slice_color 时回退到 colors 色板"""
        c = Chart(type="pie", data=[10, 20, 30])
        color = c._get_slice_color(0)
        assert isinstance(color, Color)

    def test_empty_slice_colors(self):
        c = Chart(type="pie", datasets=[{"data": [10], "slice_color": []}])
        assert isinstance(c._get_slice_color(0), Color)

    def test_some_custom(self):
        c = Chart(type="pie", datasets=[{"data": [10, 20], "slice_color": [None, Color.from_hex("#F00")]}])
        assert isinstance(c._get_slice_color(0), Color)  # fallback
        assert c._get_slice_color(1) == Color.from_hex("#F00")


# ==================== 内部方法 ====================


class TestInternalMethods:
    def test_get_series_data_simple(self):
        c = Chart(data=[10, 20, 30])
        assert c._get_series_data() == [[10, 20, 30]]

    def test_get_series_data_multi(self):
        c = Chart(datasets=[{"data": [1, 2]}, {"data": [3, 4]}])
        assert c._get_series_data() == [[1, 2], [3, 4]]

    def test_get_series_data_empty(self):
        c = Chart()
        assert c._get_series_data() == []

    def test_get_series_color_default(self):
        c = Chart(data=[10, 20])
        color = c._get_series_color(0)
        assert isinstance(color, Color)

    def test_get_series_color_custom(self):
        c = Chart(datasets=[{"data": [10], "color": Color.from_hex("#FF0000")}])
        assert c._get_series_color(0) == Color.from_hex("#FF0000")

    def test_get_series_color_cycle(self):
        c = Chart(colors=[Color.from_hex("#AAAAAA"), Color.from_hex("#BBBBBB")], datasets=[{"data": [1]}, {"data": [2]}, {"data": [3]}])
        assert c._get_series_color(2) == Color.from_hex("#AAAAAA")  # 循环

    def test_get_series_name(self):
        c = Chart(datasets=[{"label": "收入", "data": [10]}])
        assert c._get_series_name(0) == "收入"

    def test_get_series_name_empty(self):
        c = Chart(datasets=[{"data": [10]}])
        assert c._get_series_name(0) == ""

    def test_rebuild_datasets_from_data(self):
        c = Chart(data=[1, 2, 3])
        assert len(c.datasets) == 1
        assert c.datasets[0]["data"] == [1, 2, 3]

    def test_rebuild_datasets_no_data(self):
        c = Chart()
        assert c.datasets == []

    def test_rebuild_datasets_no_override(self):
        c = Chart(data=[1, 2], datasets=[{"label": "X", "data": [3, 4]}])
        assert c.datasets[0]["label"] == "X"

    def test_nice_ticks(self):
        c = Chart(data=[10, 20])
        ticks = c._nice_ticks(0, 100)
        assert len(ticks) > 0
        assert ticks[0] <= 0
        assert ticks[-1] >= 100

    def test_nice_ticks_same_min_max(self):
        c = Chart(data=[10])
        ticks = c._nice_ticks(50, 50)
        assert ticks == [50]

    def test_nice_ticks_negative(self):
        c = Chart(data=[10])
        ticks = c._nice_ticks(-50, 50)
        assert len(ticks) > 0

    def test_get_value_range(self):
        c = Chart(data=[10, 20, 30])
        min_v, max_v = c._get_value_range([[10, 20, 30]])
        assert min_v < 10
        assert max_v > 30

    def test_get_value_range_include_zero(self):
        c = Chart(data=[10, 20])
        min_v, max_v = c._get_value_range([[10, 20]], include_zero=True)
        assert min_v <= 0

    def test_get_value_range_empty(self):
        c = Chart()
        min_v, max_v = c._get_value_range([[]])
        assert max_v > min_v

    def test_calc_points(self):
        c = Chart(data=[10, 20, 30])
        pts = c._calc_points([10, 20, 30], 0, 0, 300, 200, 0, 100, 3)
        assert len(pts) == 3
        for px, py in pts:
            assert 0 <= px <= 300
            assert 0 <= py <= 200

    def test_calc_points_single(self):
        c = Chart(data=[10])
        pts = c._calc_points([10], 0, 0, 100, 100, 0, 100, 1)
        assert len(pts) == 1
        assert pts[0][0] == 50  # 居中

    def test_get_series_data_scatter_format(self):
        c = Chart(
            type="scatter",
            datasets=[
                {"data": [{"x": 1, "y": 2}, {"x": 3, "y": 4}]},
                {"data": [{"x": 5, "y": 6}]},
            ],
        )
        xy = c._get_series_data()
        assert len(xy) == 2
        assert xy[0][0] == {"x": 1, "y": 2}

    def test_get_plot_area_line(self):
        c = Chart(type="line", data=[1, 2, 3], labels=["A", "B", "C"])
        c.width, c.height = 400, 250
        ticks = c._nice_ticks(*c._get_value_range(c._get_series_data()))
        yaw = c._calc_label_width([c._format_tick(t) for t in ticks])
        rm = c._calc_label_half_width(c._labels)
        px, py, pw, ph = c._get_plot_area(yaw, rm)
        assert px == yaw
        assert pw == 400 - yaw - rm
        assert py == c.y + chart_metrics()["axis_top_margin"]
        assert ph == 250 - chart_metrics()["axis_top_margin"] - chart_metrics()["legend_height"] - chart_metrics()["x_axis_height"]

    def test_get_plot_area_pie(self):
        c = Chart(type="pie", data=[1, 2, 3])
        c.width, c.height = 280, 280
        px, py, pw, ph = c._get_plot_area()
        assert px == c.x
        assert py == c.y
        assert ph == 280 - chart_metrics()["legend_height"]

    def test_get_plot_area_no_legend_no_title(self):
        c = Chart(type="line", data=[1, 2, 3], legend=False)
        c.width, c.height = 400, 250
        ticks = c._nice_ticks(*c._get_value_range(c._get_series_data()))
        yaw = c._calc_label_width([c._format_tick(t) for t in ticks])
        px, py, pw, ph = c._get_plot_area(yaw)
        assert px == yaw
        assert py == c.y + chart_metrics()["axis_top_margin"]
        assert ph == 250 - chart_metrics()["axis_top_margin"] - chart_metrics()["x_axis_height"]

    def test_get_plot_area_pie_no_legend(self):
        c = Chart(type="pie", data=[1, 2, 3], legend=False)
        c.width, c.height = 300, 300
        px, py, pw, ph = c._get_plot_area()
        assert px == 0
        assert py == 0
        assert pw == 300
        assert ph == 300

    def test_has_axes(self):
        assert Chart(type="line")._has_axes() is True
        assert Chart(type="bar")._has_axes() is True
        assert Chart(type="scatter")._has_axes() is True
        assert Chart(type="pie")._has_axes() is False
        assert Chart(type="doughnut")._has_axes() is False
        assert Chart(type="radar")._has_axes() is False

    def test_format_tick(self):
        assert Chart._format_tick(0.0) == "0"
        assert Chart._format_tick(1.0) == "1"
        assert Chart._format_tick(1.5) == "1.5"
        assert Chart._format_tick(100.0) == "100"

    def test_calc_label_width(self):
        assert Chart._calc_label_width([]) == 0
        assert Chart._calc_label_width(["0", "1", "2"]) == 1 * chart_metrics()["char_width"] + chart_metrics()["y_label_gap"]
        assert Chart._calc_label_width(["10", "100", "1000"]) == 4 * chart_metrics()["char_width"] + chart_metrics()["y_label_gap"]

    def test_calc_label_half_width(self):
        assert Chart._calc_label_half_width([]) == 0
        assert Chart._calc_label_half_width(["A", "BB"]) == 2 * chart_metrics()["char_width"] / 2
        assert Chart._calc_label_half_width(["ABC"]) == 3 * chart_metrics()["char_width"] / 2


# ==================== 布局 (Responsive) ====================


class TestLayout:
    @pytest.mark.parametrize(
        "chart_type, expected_w, expected_h",
        [
            ("line", 400, 250),
            ("bar", 400, 250),
            ("scatter", 400, 250),
            ("bubble", 400, 250),
        ],
    )
    def test_preferred_size_standard(self, chart_type, expected_w, expected_h):
        c = Chart(type=chart_type)
        w, h = c.get_preferred_size()
        assert w == expected_w
        assert h == expected_h

    @pytest.mark.parametrize("chart_type", ["pie", "doughnut", "radar", "polarArea"])
    def test_preferred_size_square(self, chart_type):
        c = Chart(type=chart_type)
        w, h = c.get_preferred_size()
        assert w == 280
        assert h == 280

    def test_layout_within_constraints(self):
        c = Chart(type="line", data=[10, 20])
        w, h = c.layout(BoxConstraints(0, 300, 0, 200))
        assert w == 300
        assert h == 200

    def test_layout_large_constraints(self):
        c = Chart(type="line", data=[10, 20])
        w, h = c.layout(BoxConstraints(0, 800, 0, 600))
        assert w == 400
        assert h == 250

    def test_layout_minimal_constraints(self):
        c = Chart(type="line", data=[10, 20])
        w, h = c.layout(BoxConstraints(10, 100, 10, 100))
        assert w >= 10
        assert h >= 10

    @pytest.mark.parametrize("chart_type", ["line", "bar", "pie", "scatter", "radar"])
    def test_all_types_layout(self, chart_type):
        c = Chart(type=chart_type, data=[10, 20, 30], labels=["A", "B", "C"])
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w > 0
        assert h > 0


# ==================== 缓存 ====================


class TestCache:
    def test_cached_points_initial(self):
        c = Chart()
        assert c._cached_points == {}

    def test_cached_bars_initial(self):
        c = Chart()
        assert c._cached_bars == {}

    def test_cached_pie_slices_initial(self):
        c = Chart()
        assert c._cached_pie_slices == {}

    def test_cached_radar_points_initial(self):
        c = Chart(type="radar")
        assert c._cached_radar_points == {}

    def test_cached_scatter_points_initial(self):
        c = Chart(type="scatter")
        assert c._cached_scatter_points == {}

    def test_cached_bubble_points_initial(self):
        c = Chart(type="bubble")
        assert c._cached_bubble_points == {}


# ==================== 事件注册 ====================


class TestEvents:
    def test_chart_can_be_created(self):
        """图表可正常创建（内部注册 mouse_move/mouse_leave）"""
        c = Chart(data=[10, 20, 30])
        assert c.type == CHART_LINE
        assert c._tooltip_visible is False

    def test_chart_with_tooltip_ready(self):
        """图表 tooltip 状态初始化正确"""
        c = Chart(data=[10, 20], tooltip=True)
        assert c.tooltip is True
        assert c._hover_point is None
        assert c._hover_bar is None
        assert c._hover_slice is None

    @staticmethod
    def _make_measure_ctx():
        """构造可渲染 Chart 的图形上下文 mock"""
        ctx = MagicMock()
        ctx.measure_text = lambda text, font: (len(str(text)) * 7, 12)
        ctx.create_path.return_value = MagicMock()
        return ctx

    def _make_mouse_move(self, x: float, y: float) -> MouseInputEvent:
        return MouseInputEvent(EventType.MOUSE_MOVE, SimpleNamespace(x=x, y=y))

    @staticmethod
    def _dispatch_to(chart: Chart, evt: MouseInputEvent) -> MouseInputEvent:
        """模拟分发系统目标阶段：设置 current_target 以提供 local_x/local_y"""
        evt.current_target = chart
        return evt

    def test_tooltip_hit_local_coordinate(self):
        """局部坐标迁移后：鼠标位于数据点（窗口坐标）时 tooltip 应命中

        回归：渲染缓存 _cached_* 为局部坐标，_on_mouse_move 依赖
        event.local_x/local_y（经 current_target 换算）。直接调用 handler
        时需模拟分发系统设置 current_target（真实分发由 window 完成）。
        """
        c = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
        c.layout(BoxConstraints(min_width=0, max_width=600, min_height=0, max_height=300))
        c.offset_x = 120.0
        c.offset_y = 80.0

        c.paint(self._make_measure_ctx())
        assert len(c._cached_points) > 0

        (si, pi), (px, py) = list(c._cached_points.items())[0]
        abs_x, abs_y = c.get_absolute_position()

        # 鼠标落在数据点上（窗口绝对坐标）
        c._on_mouse_move(self._dispatch_to(c, self._make_mouse_move(abs_x + px, abs_y + py)))
        assert c._tooltip_visible, "鼠标在数据点上应命中 tooltip"
        assert c._tooltip_text

        # 鼠标远离数据点应隐藏
        c._on_mouse_move(self._dispatch_to(c, self._make_mouse_move(abs_x - 200, abs_y - 200)))
        assert not c._tooltip_visible, "鼠标远离数据点应隐藏 tooltip"

    def test_tooltip_follows_mouse(self):
        """tooltip 跟随鼠标：命中区域内移动时锚点 = 指针窗口坐标"""
        c = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
        c.layout(BoxConstraints(min_width=0, max_width=600, min_height=0, max_height=300))
        c.offset_x = 120.0
        c.offset_y = 80.0
        c.paint(self._make_measure_ctx())

        (si, pi), (px, py) = list(c._cached_points.items())[0]
        abs_x, abs_y = c.get_absolute_position()

        c._on_mouse_move(self._dispatch_to(c, self._make_mouse_move(abs_x + px, abs_y + py)))
        assert c._tooltip_visible
        assert c._chart_tooltip._arrow_target_x == pytest.approx(abs_x + px)
        assert c._chart_tooltip._arrow_target_y == pytest.approx(abs_y + py)

        # 命中半径内移动：锚点跟随指针，而非停留在数据点
        mx, my = abs_x + px + 3, abs_y + py - 2
        c._on_mouse_move(self._dispatch_to(c, self._make_mouse_move(mx, my)))
        assert c._tooltip_visible
        assert c._chart_tooltip._arrow_target_x == pytest.approx(mx)
        assert c._chart_tooltip._arrow_target_y == pytest.approx(my)

    def test_bar_tooltip_follows_mouse(self):
        """柱状图 tooltip 跟随鼠标（不再固定在柱顶中心）"""
        c = Chart(type=CHART_BAR, data=[10, 20, 30], labels=["A", "B", "C"])
        c.layout(BoxConstraints(min_width=0, max_width=600, min_height=0, max_height=300))
        c.paint(self._make_measure_ctx())
        assert c._cached_bars

        (si, gi), (bx, by, bw, bh) = list(c._cached_bars.items())[0]
        mx, my = bx + bw * 0.25, by + bh * 0.5
        c._on_mouse_move(self._dispatch_to(c, self._make_mouse_move(mx, my)))
        assert c._tooltip_visible
        assert c._chart_tooltip._arrow_target_x == pytest.approx(mx)
        assert c._chart_tooltip._arrow_target_y == pytest.approx(my)


# ==================== 边界条件 ====================


class TestEdgeCases:
    def test_all_params_combined(self):
        """测试所有参数同时传入不报错"""
        c = Chart(
            type=CHART_LINE,
            data=[10, 20, 30, 40, 50],
            datasets=[
                {
                    "label": "系列1",
                    "data": [10, 20, 30, 40, 50],
                    "color": Color.from_hex("#409EFF"),
                    "point_colors": [None, Color.from_hex("#F56C6C"), None, None, Color.from_hex("#67C23A")],
                },
            ],
            labels=["A", "B", "C", "D", "E"],
            colors=[Color.from_hex("#FF0000"), Color.from_hex("#00FF00"), Color.from_hex("#0000FF")],
            fill=True,
            smooth=True,
            show_dots=True,
            show_values=True,
            show_grid=True,
            show_labels=True,
            show_percent=True,
            line_width=2.5,
            bar_radius=3.0,
            inner_radius_ratio=0.6,
            grid_color=Color.from_hex("#DDDDDD"),
            reference_lines=[{"value": 30, "label": "avg", "color": "#E6A23C", "style": "dashed"}],
            tooltip=True,
            legend=True,
            subtitle="Test Chart",
            background_color=Color.from_hex("#F5F7FA"),
            stacked=False,
            index_axis="x",
            scales={"y": {"min": 0, "max": 100}},
        )
        assert c.type == CHART_LINE
        assert c.fill is True
        assert c.line_width == 2.5
        assert c.subtitle == "Test Chart"
        assert c.background_color == Color.from_hex("#F5F7FA")

    def test_empty_chart_no_error(self):
        """纯空 Chart 不应报错"""
        c = Chart()
        assert c.type == CHART_LINE
        assert c.datasets == []

    def test_no_labels(self):
        c = Chart(data=[10, 20, 30])
        assert c.labels == []

    def test_fewer_labels_than_data(self):
        c = Chart(data=[10, 20, 30], labels=["A"])
        assert len(c.labels) == 1

    def test_more_labels_than_data(self):
        """labels 比 data 长时，缺少 data 的位置不画图形"""
        c = Chart(type="line", data=[10, 20], labels=["A", "B", "C", "D"])
        assert len(c.labels) == 4
        assert len(c._get_series_data()[0]) == 2
        # layout 不应报错
        c.layout(BoxConstraints(0, 400, 0, 250))

    def test_more_labels_than_data_bar(self):
        """柱状图 labels 比 data 长"""
        c = Chart(type="bar", data=[60, 45], labels=["A", "B", "C", "D"])
        assert len(c.labels) == 4
        c.layout(BoxConstraints(0, 400, 0, 250))

    def test_more_labels_than_data_radar(self):
        """雷达图 labels 比 data 长"""
        c = Chart(type="radar", datasets=[{"data": [80, 60], "color": "#409EFF"}], labels=["A", "B", "C", "D", "E"])
        assert len(c.labels) == 5
        c.layout(BoxConstraints(0, 280, 0, 280))

    def test_scatter_data_format(self):
        """散点图数据格式 {x, y}"""
        c = Chart(type="scatter", datasets=[{"data": [{"x": 1, "y": 2}]}])
        xy = c._get_series_data()
        assert xy[0][0] == {"x": 1, "y": 2}

    def test_bubble_data_format(self):
        """气泡图数据格式 {x, y, r}"""
        c = Chart(type="bubble", datasets=[{"data": [{"x": 1, "y": 2, "r": 5}]}])
        xy = c._get_series_data()
        assert xy[0][0]["r"] == 5

    def test_type_change_triggers_layout(self):
        """切换类型触发重新布局"""
        c = Chart(type="line")
        w1, h1 = c.get_preferred_size()
        c.type = "pie"
        w2, h2 = c.get_preferred_size()
        assert w1 != w2
        assert h1 != h2


# ==================== 主题切换：默认配色重新派生 ====================


class TestChartThemeSwitch:
    def test_default_colors_follow_theme(self):
        """默认配色是构建时快照：切主题后必须重新派生"""
        from lyncui.theme import SeedTokens, Theme, theme_manager

        c = Chart(data=[1, 2, 3])
        c.mount()
        original = theme_manager.current_theme.name
        name = "_chart_theme_test"
        theme_manager.register(Theme(SeedTokens(name=name, color_primary="#FF0000")))
        try:
            theme_manager.set_theme(name)
            assert c.colors[0] == Color.from_hex("#FF0000")
        finally:
            theme_manager.set_theme(original)
            c.unmount()

    def test_mount_after_theme_switch_derives_new_colors(self):
        """构造后切主题再挂载：on_mount 补算默认配色（T4.4）。"""
        from lyncui.theme import SeedTokens, Theme, theme_manager

        c = Chart(data=[1, 2, 3])
        original = theme_manager.current_theme.name
        name = "_chart_theme_mount_test"
        theme_manager.register(Theme(SeedTokens(name=name, color_primary="#00FF00")))
        try:
            theme_manager.set_theme(name)
            c.mount()
            assert c.colors[0] == Color.from_hex("#00FF00")
        finally:
            c.unmount()
            theme_manager.set_theme(original)

    def test_explicit_colors_survive_theme_switch(self):
        """用户显式传入的配色不随主题切换被重置"""
        from lyncui.theme import theme_manager

        custom = [Color.from_hex("#123456")]
        c = Chart(data=[1, 2, 3], colors=custom)
        c.mount()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme("dark")
            assert c.colors == custom
        finally:
            theme_manager.set_theme(original)
            c.unmount()
