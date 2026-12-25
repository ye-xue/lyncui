#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Chart 图表组件完整参数演示
参考 Chart.js 接口设计，覆盖所有构造参数
"""

from lyncui.core import Color
from lyncui.ui import (
    CHART_BAR,
    CHART_BUBBLE,
    CHART_DOUGHNUT,
    CHART_LINE,
    CHART_PIE,
    CHART_POLAR_AREA,
    CHART_RADAR,
    CHART_SCATTER,
    Chart,
    Column,
    Divider,
    ListView,
    Row,
    SizedBox,
    Text,
    Window,
)

SECTION = {"font_size": 18, "strong": True}
HINT = {"color": "info", "font_size": 12}
GAP = 10


def demo():
    """演示内容 - 按参数维度组织"""
    return Column(
        children=[
            # ========== 标题 ==========
            Text(text="Chart 参数演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="覆盖全部 25 个构造参数 + datasets 子参数", color="info", font_size=12),
            SizedBox(height=30),
            # ========== 1. type: 8 种图表类型 ==========
            Text(text="1. type — 8 种图表类型", **SECTION),
            SizedBox(height=15),
            Text(text="line", **HINT),
            Chart(
                type=CHART_LINE,
                data=[10, 35, 20, 45, 30, 55, 40],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            ),
            SizedBox(height=15),
            Text(text="bar", **HINT),
            Chart(
                type=CHART_BAR,
                data=[85, 65, 92, 78, 56, 88],
                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="pie", **HINT),
                            Chart(
                                type=CHART_PIE,
                                data=[35, 25, 20, 12, 8],
                                labels=["React", "Vue", "Angular", "Svelte", "Other"],
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="doughnut", **HINT),
                            Chart(
                                type=CHART_DOUGHNUT,
                                data=[40, 30, 15, 15],
                                labels=["Desktop", "Mobile", "Tablet", "Other"],
                                inner_radius_ratio=0.5,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="radar", **HINT),
                            Chart(
                                type=CHART_RADAR,
                                datasets=[
                                    {"label": "A", "data": [90, 70, 85, 60, 80], "color": Color.from_hex("#409EFF")},
                                    {"label": "B", "data": [65, 85, 70, 90, 60], "color": Color.from_hex("#67C23A")},
                                ],
                                labels=["指标1", "指标2", "指标3", "指标4", "指标5"],
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="polarArea", **HINT),
                            Chart(
                                type=CHART_POLAR_AREA,
                                data=[30, 50, 20, 40, 35],
                                labels=["A", "B", "C", "D", "E"],
                                colors=[Color.from_hex("#FF6384"), Color.from_hex("#36A2EB"), Color.from_hex("#FFCE56"), Color.from_hex("#999999"), Color.from_hex("#4BC0C0")],
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="scatter", **HINT),
                            Chart(
                                type=CHART_SCATTER,
                                datasets=[
                                    {
                                        "label": "G1",
                                        "data": [
                                            {"x": 10, "y": 20},
                                            {"x": 20, "y": 35},
                                            {"x": 30, "y": 45},
                                            {"x": 40, "y": 50},
                                        ],
                                        "color": Color.from_hex("#409EFF"),
                                    },
                                    {
                                        "label": "G2",
                                        "data": [{"x": 12, "y": 35}, {"x": 22, "y": 50}, {"x": 33, "y": 60}],
                                        "color": Color.from_hex("#F56C6C"),
                                    },
                                ],
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="bubble", **HINT),
                            Chart(
                                type=CHART_BUBBLE,
                                datasets=[
                                    {
                                        "label": "P1",
                                        "data": [
                                            {"x": 20, "y": 30, "r": 15},
                                            {"x": 40, "y": 10, "r": 10},
                                            {"x": 30, "y": 22, "r": 20},
                                            {"x": 50, "y": 42, "r": 12},
                                        ],
                                        "color": Color.from_hex("#409EFF"),
                                    }
                                ],
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 2. data (简单模式) / datasets (完整模式) ==========
            Text(text="2. data (简单) vs datasets (完整)", **SECTION),
            SizedBox(height=15),
            Text(text="data=[10, 20, 30] — 自动转为 datasets[0]", **HINT),
            Chart(type=CHART_LINE, data=[10, 20, 30], labels=["A", "B", "C"]),
            SizedBox(height=15),
            Text(text='datasets=[{"label": "收入", "data": [...]}, {"label": "支出", "data": [...]}]', **HINT),
            Chart(
                type=CHART_LINE,
                datasets=[
                    {"label": "收入", "data": [30, 45, 35, 55, 40, 65, 50], "color": Color.from_hex("#409EFF")},
                    {"label": "支出", "data": [20, 30, 25, 40, 35, 45, 30], "color": Color.from_hex("#F56C6C")},
                ],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 3. labels ==========
            Text(text="3. labels — X轴/扇形标签", **SECTION),
            SizedBox(height=15),
            Text(text='labels=["1月", "2月", "3月", "4月", "5月", "6月"]', **HINT),
            Chart(
                type=CHART_LINE, data=[100, 200, 150, 300, 250, 400], labels=["1月", "2月", "3月", "4月", "5月", "6月"]
            ),
            SizedBox(height=15),
            Text(text="labels 比 data 长 — 缺少 data 的位置不画图形", **HINT),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="折线图", **HINT),
                            Chart(type=CHART_LINE, data=[30, 50, 40], labels=["1月", "2月", "3月", "4月", "5月"]),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="柱状图", **HINT),
                            Chart(type=CHART_BAR, data=[60, 45], labels=["React", "Vue", "Angular", "Svelte"]),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="雷达图", **HINT),
                            Chart(
                                type=CHART_RADAR,
                                datasets=[{"label": "A", "data": [80, 60, 90], "color": Color.from_hex("#409EFF")}],
                                labels=["指标1", "指标2", "指标3", "指标4", "指标5"],
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 4. colors — 色板 ==========
            Text(text="4. colors — 自定义色板", **SECTION),
            SizedBox(height=15),
            Text(text='colors=["#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0", "#9966FF"]', **HINT),
            Chart(
                type=CHART_PIE,
                data=[30, 25, 20, 15, 10],
                labels=["Red", "Blue", "Yellow", "Teal", "Purple"],
                colors=[Color.from_hex("#FF6384"), Color.from_hex("#36A2EB"), Color.from_hex("#FFCE56"), Color.from_hex("#4BC0C0"), Color.from_hex("#9966FF")],
            ),
            SizedBox(height=15),
            Text(text="datasets[].color 优先级高于 colors 色板", **HINT),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {"label": "系列1", "data": [80, 60, 90], "color": Color.from_hex("#409EFF")},
                    {"label": "系列2", "data": [50, 70, 65], "color": Color.from_hex("#67C23A")},
                ],
                labels=["Q1", "Q2", "Q3"],
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 5. fill — 填充 ==========
            Text(text="5. fill — 折线图/雷达图填充", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="fill=False", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 25, 50, 35, 60],
                                labels=["A", "B", "C", "D", "E", "F"],
                                fill=False,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="fill=True", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 25, 50, 35, 60],
                                labels=["A", "B", "C", "D", "E", "F"],
                                fill=True,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Text(text="雷达图 fill=True", **HINT),
            Chart(
                type=CHART_RADAR,
                datasets=[{"label": "A", "data": [80, 60, 90, 70, 85], "color": Color.from_hex("#E6A23C")}],
                labels=["质量", "价格", "服务", "设计", "品牌"],
                fill=True,
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 6. smooth — 平滑曲线 ==========
            Text(text="6. smooth — 平滑曲线", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="smooth=False", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[10, 50, 20, 60, 30, 55],
                                labels=["A", "B", "C", "D", "E", "F"],
                                smooth=False,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="smooth=True", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[10, 50, 20, 60, 30, 55],
                                labels=["A", "B", "C", "D", "E", "F"],
                                smooth=True,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 7. show_dots — 折线图数据点 ==========
            Text(text="7. show_dots — 折线图数据点", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="show_dots=True", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 55, 35, 50],
                                labels=["A", "B", "C", "D", "E", "F"],
                                show_dots=True,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="show_dots=False", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 55, 35, 50],
                                labels=["A", "B", "C", "D", "E", "F"],
                                show_dots=False,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 8. show_values — 数值标签 ==========
            Text(text="8. show_values — 数值标签", **SECTION),
            SizedBox(height=15),
            Text(text="柱状图 show_values=True", **HINT),
            Chart(
                type=CHART_BAR,
                data=[85, 65, 92, 78, 56, 88],
                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
                show_values=True,
            ),
            SizedBox(height=15),
            Text(text="折线图 show_values=True", **HINT),
            Chart(
                type=CHART_LINE,
                data=[30, 45, 35, 55, 40, 65, 50],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                show_values=True,
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 9. show_grid — 网格 ==========
            Text(text="9. show_grid — 网格线", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="show_grid=True", **HINT),
                            Chart(type=CHART_LINE, data=[20, 40, 25, 55], labels=["A", "B", "C", "D"], show_grid=True),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="show_grid=False", **HINT),
                            Chart(type=CHART_LINE, data=[20, 40, 25, 55], labels=["A", "B", "C", "D"], show_grid=False),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 10. show_labels — 饼图标签 ==========
            Text(text="10. show_labels — 饼图/环形图标签", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="show_labels=True", **HINT),
                            Chart(
                                type=CHART_DOUGHNUT,
                                data=[35, 25, 20, 12, 8],
                                labels=["React", "Vue", "Angular", "Svelte", "Other"],
                                show_labels=True,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="show_labels=False", **HINT),
                            Chart(
                                type=CHART_DOUGHNUT,
                                data=[35, 25, 20, 12, 8],
                                labels=["React", "Vue", "Angular", "Svelte", "Other"],
                                show_labels=False,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 11. show_percent — 饼图百分比 ==========
            Text(text="11. show_percent — 饼图百分比显示", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="show_percent=True", **HINT),
                            Chart(
                                type=CHART_PIE, data=[45, 30, 15, 10], labels=["A", "B", "C", "D"], show_percent=True
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="show_percent=False", **HINT),
                            Chart(
                                type=CHART_PIE, data=[45, 30, 15, 10], labels=["A", "B", "C", "D"], show_percent=False
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 12. line_width — 线宽 ==========
            Text(text="12. line_width — 折线宽度", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="line_width=1.0", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 25, 50, 35],
                                labels=["A", "B", "C", "D", "E"],
                                line_width=1.0,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="line_width=4.0", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 25, 50, 35],
                                labels=["A", "B", "C", "D", "E"],
                                line_width=4.0,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 13. bar_radius — 柱状图圆角 ==========
            Text(text="13. bar_radius — 柱状图圆角", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="bar_radius=0", **HINT),
                            Chart(type=CHART_BAR, data=[80, 60, 90, 70], labels=["A", "B", "C", "D"], bar_radius=0),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="bar_radius=6.0", **HINT),
                            Chart(type=CHART_BAR, data=[80, 60, 90, 70], labels=["A", "B", "C", "D"], bar_radius=6.0),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 14. inner_radius_ratio — 环形图内径 ==========
            Text(text="14. inner_radius_ratio — 环形图内径比", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="inner_radius_ratio=0.3", **HINT),
                            Chart(
                                type=CHART_DOUGHNUT,
                                data=[45, 30, 15, 10],
                                labels=["A", "B", "C", "D"],
                                inner_radius_ratio=0.3,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="inner_radius_ratio=0.7", **HINT),
                            Chart(
                                type=CHART_DOUGHNUT,
                                data=[45, 30, 15, 10],
                                labels=["A", "B", "C", "D"],
                                inner_radius_ratio=0.7,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 15. grid_color — 网格颜色 ==========
            Text(text="15. grid_color — 网格颜色", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text='grid_color=Color.from_hex("#EBEEF5") (默认)', **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 50],
                                labels=["A", "B", "C", "D"],
                                grid_color=Color.from_hex("#EBEEF5"),
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text='grid_color=Color.from_hex("#E6A23C")', **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 50],
                                labels=["A", "B", "C", "D"],
                                grid_color=Color.from_hex("#E6A23C"),
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 16. reference_lines — 控制线/参考线 ==========
            Text(text="16. reference_lines — 控制线/参考线", **SECTION),
            SizedBox(height=15),
            Text(text="多系列折线图 + 多条控制线", **HINT),
            Chart(
                type=CHART_LINE,
                datasets=[
                    {"label": "收入", "data": [30, 45, 35, 55, 40, 65, 50], "color": Color.from_hex("#409EFF")},
                    {"label": "支出", "data": [20, 30, 25, 40, 35, 45, 30], "color": Color.from_hex("#F56C6C")},
                ],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                reference_lines=[
                    {"value": 50, "label": "目标值", "color": Color.from_hex("#E6A23C"), "style": "dashed"},
                    {"value": 20, "label": "最低线", "color": Color.from_hex("#67C23A"), "style": "solid"},
                ],
            ),
            SizedBox(height=15),
            Text(text="柱状图 + 控制线", **HINT),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {"label": "分数", "data": [80, 60, 90, 70, 50, 85], "color": Color.from_hex("#409EFF")},
                ],
                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
                reference_lines=[
                    {"value": 80, "label": "合格线", "color": Color.from_hex("#F56C6C"), "style": "dashed"},
                    {"value": 60, "label": "基线", "color": Color.from_hex("#909399"), "style": "solid"},
                ],
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 17. tooltip — 悬停提示 ==========
            Text(text="17. tooltip — 鼠标悬停提示 (悬停图表查看)", **SECTION),
            SizedBox(height=15),
            Text(text="tooltip=True (悬停数据点/柱子/扇形查看)", **HINT),
            Chart(
                type=CHART_LINE,
                data=[30, 45, 35, 55, 40, 65, 50],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                tooltip=True,
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 18. legend — 图例 ==========
            Text(text="18. legend — 图例", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="legend=True", **HINT),
                            Chart(
                                type=CHART_LINE,
                                datasets=[
                                    {"label": "收入", "data": [30, 45, 35, 55], "color": Color.from_hex("#409EFF")},
                                    {"label": "支出", "data": [20, 30, 25, 40], "color": Color.from_hex("#F56C6C")},
                                ],
                                labels=["Q1", "Q2", "Q3", "Q4"],
                                legend=True,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="legend=False", **HINT),
                            Chart(
                                type=CHART_LINE,
                                datasets=[
                                    {"label": "收入", "data": [30, 45, 35, 55], "color": Color.from_hex("#409EFF")},
                                    {"label": "支出", "data": [20, 30, 25, 40], "color": Color.from_hex("#F56C6C")},
                                ],
                                labels=["Q1", "Q2", "Q3", "Q4"],
                                legend=False,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 19. title / subtitle — 标题 / 副标题 ==========
            Text(text="19. title / subtitle — 标题 / 副标题", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text='title="" legend=True', **HINT),
                            Chart(type=CHART_LINE, data=[20, 40, 30, 50], labels=["A", "B", "C", "D"]),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text='title="销售趋势"', **HINT),
                            Chart(
                                type=CHART_LINE, data=[20, 40, 30, 50], labels=["A", "B", "C", "D"], title="销售趋势"
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="title + subtitle", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 50],
                                labels=["A", "B", "C", "D"],
                                title="销售趋势",
                                subtitle="Q1 数据",
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="title + legend=False", **HINT),
                            Chart(
                                type=CHART_LINE,
                                datasets=[
                                    {"label": "收入", "data": [30, 45, 35, 55], "color": Color.from_hex("#409EFF")},
                                    {"label": "支出", "data": [20, 30, 25, 40], "color": Color.from_hex("#F56C6C")},
                                ],
                                labels=["Q1", "Q2", "Q3", "Q4"],
                                title="收支对比",
                                legend=False,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 20. stacked — 堆叠柱状图 ==========
            Text(text="20. stacked — 堆叠柱状图", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="stacked=False (分组)", **HINT),
                            Chart(
                                type=CHART_BAR,
                                datasets=[
                                    {"label": "Q1", "data": [30, 40, 25, 50], "color": Color.from_hex("#409EFF")},
                                    {"label": "Q2", "data": [20, 35, 30, 25], "color": Color.from_hex("#67C23A")},
                                ],
                                labels=["A", "B", "C", "D"],
                                stacked=False,
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="stacked=True (堆叠)", **HINT),
                            Chart(
                                type=CHART_BAR,
                                datasets=[
                                    {"label": "Q1", "data": [30, 40, 25, 50], "color": Color.from_hex("#409EFF")},
                                    {"label": "Q2", "data": [20, 35, 30, 25], "color": Color.from_hex("#67C23A")},
                                ],
                                labels=["A", "B", "C", "D"],
                                stacked=True,
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Text(text="堆叠 + 多系列 + 数值标签", **HINT),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {"label": "Q1", "data": [30, 40, 25, 50], "color": Color.from_hex("#409EFF")},
                    {"label": "Q2", "data": [20, 35, 30, 25], "color": Color.from_hex("#67C23A")},
                    {"label": "Q3", "data": [15, 25, 20, 30], "color": Color.from_hex("#E6A23C")},
                ],
                labels=["React", "Vue", "Angular", "Svelte"],
                stacked=True,
                show_values=True,
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 21. index_axis — 水平柱状图 ==========
            Text(text="21. index_axis — 水平柱状图", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text='index_axis="x" (垂直)', **HINT),
                            Chart(
                                type=CHART_BAR,
                                data=[85, 65, 92, 78, 56, 88],
                                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
                                index_axis="x",
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text='index_axis="y" (水平)', **HINT),
                            Chart(
                                type=CHART_BAR,
                                data=[85, 65, 92, 78, 56, 88],
                                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
                                index_axis="y",
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Text(text="水平 + 多系列", **HINT),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {"label": "2023", "data": [80, 60, 90], "color": Color.from_hex("#409EFF")},
                    {"label": "2024", "data": [85, 65, 95], "color": Color.from_hex("#67C23A")},
                ],
                labels=["A", "B", "C"],
                index_axis="y",
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 22. scales — 自定义坐标轴范围 ==========
            Text(text="22. scales — 自定义坐标轴范围", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="scales 未设置 (自动)", **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[30, 45, 35, 55, 40, 65, 50],
                                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text='scales={"y": {"min": 0, "max": 100}}', **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[30, 45, 35, 55, 40, 65, 50],
                                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                                scales={"y": {"min": 0, "max": 100}},
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Text(text='scales={"x": {"min": 0, "max": 60}, "y": {"min": 0, "max": 80}} — 散点图', **HINT),
            Chart(
                type=CHART_SCATTER,
                datasets=[
                    {
                        "label": "G1",
                        "data": [{"x": 10, "y": 20}, {"x": 20, "y": 35}, {"x": 30, "y": 45}, {"x": 40, "y": 50}],
                        "color": Color.from_hex("#409EFF"),
                    }
                ],
                scales={"x": {"min": 0, "max": 60}, "y": {"min": 0, "max": 80}},
            ),
            SizedBox(height=15),
            Text(text='scales={"r": {"min": 0, "max": 100}} — 雷达图', **HINT),
            Chart(
                type=CHART_RADAR,
                datasets=[{"label": "A", "data": [80, 60, 90], "color": Color.from_hex("#E6A23C")}],
                labels=["Q", "W", "E"],
                scales={"r": {"min": 0, "max": 100}},
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 23. datasets 子参数 ==========
            Text(text="23. datasets 子参数 — 单独颜色", **SECTION),
            SizedBox(height=15),
            Text(text="point_colors — 折线图单独数据点颜色", **HINT),
            Chart(
                type=CHART_LINE,
                datasets=[
                    {
                        "label": "销量",
                        "data": [20, 45, 30, 60, 25, 55, 40],
                        "color": Color.from_hex("#409EFF"),
                        "point_colors": [None, None, None, Color.from_hex("#F56C6C"), None, Color.from_hex("#67C23A"), None],
                    }
                ],
                labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                show_values=True,
            ),
            SizedBox(height=15),
            Text(text="bar_colors — 柱状图单独柱子颜色", **HINT),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {
                        "label": "分数",
                        "data": [85, 45, 92, 78, 30, 88],
                        "color": Color.from_hex("#409EFF"),
                        "bar_colors": [None, Color.from_hex("#F56C6C"), None, None, Color.from_hex("#F56C6C"), None],
                    }
                ],
                labels=["React", "Vue", "Angular", "Svelte", "Solid", "Qwik"],
                show_values=True,
            ),
            SizedBox(height=15),
            Text(text="slice_colors — 饼图单独扇形颜色", **HINT),
            Chart(
                type=CHART_PIE,
                datasets=[
                    {
                        "data": [35, 25, 20, 12, 8],
                        "slice_colors": [Color.from_hex("#409EFF"), Color.from_hex("#F56C6C"), Color.from_hex("#67C23A"), Color.from_hex("#E6A23C"), Color.from_hex("#909399")],
                    }
                ],
                labels=["React", "Vue", "Angular", "Svelte", "Other"],
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 24. background_color — 图表背景色 ==========
            Text(text="24. background_color — 图表背景色", **SECTION),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text='background_color="" (无背景)', **HINT),
                            Chart(type=CHART_LINE, data=[20, 40, 30, 50], labels=["A", "B", "C", "D"]),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text='background_color=Color.from_hex("#F5F7FA")', **HINT),
                            Chart(
                                type=CHART_LINE,
                                data=[20, 40, 30, 50],
                                labels=["A", "B", "C", "D"],
                                background_color=Color.from_hex("#F5F7FA"),
                            ),
                        ],
                        spacing=5,
                    ),
                ]
            ),
            SizedBox(height=15),
            Text(text='background_color=Color.from_hex("#FFF3E0") — 饼图背景', **HINT),
            Chart(
                type=CHART_PIE,
                data=[35, 25, 20, 12, 8],
                labels=["React", "Vue", "Angular", "Svelte", "Other"],
                background_color=Color.from_hex("#FFF3E0"),
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            # ========== 组合示例 ==========
            Text(text="组合示例 — 全参数展示", **SECTION),
            SizedBox(height=15),
            Text(
                text="折线图：fill + smooth + show_dots + show_values + reference_lines + subtitle + legend + scales + background_color",
                **HINT,
            ),
            Chart(
                type=CHART_LINE,
                datasets=[
                    {"label": "营收", "data": [30, 55, 40, 70, 50, 85, 60], "color": Color.from_hex("#409EFF")},
                    {"label": "成本", "data": [20, 35, 25, 45, 30, 50, 35], "color": Color.from_hex("#F56C6C")},
                ],
                labels=["1月", "2月", "3月", "4月", "5月", "6月", "7月"],
                fill=True,
                smooth=True,
                show_dots=True,
                show_values=True,
                line_width=2.5,
                grid_color=Color.from_hex("#E0E3E9"),
                reference_lines=[{"value": 70, "label": "目标", "color": Color.from_hex("#E6A23C"), "style": "dashed"}],
                subtitle="上半年财务数据",
                background_color=Color.from_hex("#F8F9FA"),
                legend=True,
                tooltip=True,
                scales={"y": {"min": 0, "max": 100}},
            ),
            SizedBox(height=15),
            Text(
                text="柱状图：stacked + show_values + bar_radius + reference_lines + subtitle + background_color",
                **HINT,
            ),
            Chart(
                type=CHART_BAR,
                datasets=[
                    {"label": "H1", "data": [40, 35, 50, 45], "color": Color.from_hex("#409EFF")},
                    {"label": "H2", "data": [30, 40, 25, 35], "color": Color.from_hex("#67C23A")},
                ],
                labels=["Q1", "Q2", "Q3", "Q4"],
                stacked=True,
                show_values=True,
                bar_radius=4.0,
                reference_lines=[{"value": 80, "label": "年目标", "color": Color.from_hex("#F56C6C"), "style": "dashed"}],
                subtitle="年度销售数据",
                background_color=Color.from_hex("#F5F7FA"),
                legend=True,
            ),
            SizedBox(height=30),
        ],
        spacing=GAP,
    )


def create_demo_window():
    window = Window(
        title="Chart 参数演示 — 覆盖全部 25 个构造参数",
        width=1000,
        height=2000,
        children=[ListView(padding=20, child=demo())],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Chart 参数演示 — 全部 25 个构造参数覆盖")
    print("=" * 70)
    print()
    print("参数列表:")
    for i, p in enumerate(
        [
            "1. type (8种)",
            "2. data / datasets",
            "3. labels",
            "4. colors",
            "5. fill",
            "6. smooth",
            "7. show_dots",
            "8. show_values",
            "9. show_grid",
            "10. show_labels",
            "11. show_percent",
            "12. line_width",
            "13. bar_radius",
            "14. inner_radius_ratio",
            "15. grid_color",
            "16. reference_lines",
            "17. tooltip",
            "18. legend",
            "19. subtitle",
            "20. background_color",
            "21. stacked",
            "22. index_axis",
            "23. scales",
            "24. datasets 子参数",
        ],
        1,
    ):
        print(f"  {p}")
    print()
    print("datasets 子参数:")
    print("  - label: 系列名称")
    print("  - data: 数据数组")
    print("  - color: 系列颜色")
    print("  - point_colors: 单独数据点颜色")
    print("  - bar_colors: 单独柱子颜色")
    print("  - slice_colors: 单独扇形颜色")
    print()
    print("=" * 70)
    window = create_demo_window()
    window.run()
