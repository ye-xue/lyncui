"""
图表组件模块
包含用于数据可视化的图表组件

参考 Chart.js 接口设计，支持 8 种图表类型：
    Chart(type=ChartType.LINE, data=[10, 20, 30], labels=["A", "B", "C"])
    Chart(type="line", data=[10, 20, 30], labels=["A", "B", "C"])
    Chart(type=ChartType.BAR, data=[10, 20, 30], labels=["A", "B", "C"])
    Chart(type=ChartType.PIE, data=[30, 20, 50], labels=["A", "B", "C"])
    Chart(type=ChartType.DOUGHNUT, data=[30, 20, 50], labels=["A", "B", "C"])
    Chart(type=ChartType.RADAR, data=[30, 20, 50], labels=["A", "B", "C"])
    Chart(type=ChartType.POLAR_AREA, data=[30, 20, 50], labels=["A", "B", "C"])
    Chart(type=ChartType.SCATTER, datasets=[{"data": [{"x": 1, "y": 2}]}])
    Chart(type=ChartType.BUBBLE, datasets=[{"data": [{"x": 1, "y": 2, "r": 5}]}])
"""

from ..enums import ChartType
from .chart import (
    CHART_BAR,
    CHART_BUBBLE,
    CHART_DOUGHNUT,
    CHART_LINE,
    CHART_PIE,
    CHART_POLAR_AREA,
    CHART_RADAR,
    CHART_SCATTER,
    Chart,
)

__all__ = [
    "Chart",
    "ChartType",
    "CHART_LINE",
    "CHART_BAR",
    "CHART_PIE",
    "CHART_DOUGHNUT",
    "CHART_RADAR",
    "CHART_POLAR_AREA",
    "CHART_SCATTER",
    "CHART_BUBBLE",
]
