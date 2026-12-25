#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Statistic 统计数值组件完整功能演示
展示基础指标卡、前后缀、精度、倒计时与 loading 骨架占位
"""

import time

from lyncui import create_signal
from lyncui.ui import (
    Button,
    Column,
    ListView,
    Row,
    SizedBox,
    Statistic,
    StatisticCountdown,
    Text,
    Window,
)


def create_demo_window():
    loading, set_loading = create_signal(False)

    def toggle_loading(event=None):
        set_loading(not loading())

    content = Column(
        children=[
            Text(text="Statistic 统计数值组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="仪表盘指标卡：格式化数值 / 前后缀 / 精度 / 倒计时 / 加载占位", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础指标卡", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="默认 precision=0，千分位分组", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Statistic(title="总销售额", value=1265600),
                    Statistic(title="访问量", value=88462),
                    Statistic(title="订单数", value=9527),
                ],
                spacing=48,
            ),
            SizedBox(height=30),
            Text(text="2  前后缀与精度", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="prefix / suffix 支持字符串与组件；precision 控制小数位", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Statistic(title="账户余额", value=126560.5, precision=2, prefix="¥"),
                    Statistic(title="同比增长", value=12.34, precision=1, suffix="%"),
                    Statistic(title="转化率", value="89.5%", precision=1, suffix="(本月)"),
                ],
                spacing=48,
            ),
            SizedBox(height=30),
            Text(text="3  倒计时", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="每秒更新，归零停止并回调 on_finish 一次", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    StatisticCountdown(
                        title="限时活动",
                        deadline=time.time() + 3661,
                        format="HH:mm:ss",
                        suffix="后结束",
                    ),
                    StatisticCountdown(
                        title="倒计时（天）",
                        deadline=time.time() + 90061,
                        format="D 天 HH:mm:ss",
                    ),
                ],
                spacing=48,
            ),
            SizedBox(height=30),
            Text(text="4  loading 骨架占位", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="loading=True 用 Skeleton 占位，保留高度避免布局跳变", color="info", font_size=12),
            SizedBox(height=15),
            Statistic(title="实时成交额", value=32680.25, precision=2, prefix="¥", loading=loading),
            SizedBox(height=12),
            Button(text="切换加载状态", on_click=toggle_loading),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Statistic 统计数值组件完整演示",
        width=900,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Statistic 统计数值组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础指标卡")
    print("  2. 前后缀与精度")
    print("  3. 倒计时")
    print("  4. loading 骨架占位")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
