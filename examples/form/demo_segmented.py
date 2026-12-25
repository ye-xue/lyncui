#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Segmented 分段控制器组件完整演示
展示基础切换、block 撑满、带图标、禁用项与受控用法
"""

from lyncui import create_signal
from lyncui.ui import (
    Column,
    ListView,
    Row,
    Segmented,
    SegmentedOption,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.display.icons import Appstore, Bars, UnorderedList


def create_demo_window():
    view, set_view = create_signal("list")
    range_value, set_range_value = create_signal("week")

    content = Column(
        children=[
            Text(text="Segmented 分段控制器组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="轻量的互斥视图切换：日/周/月、列表/卡片", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础用法", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击未选中项切换，滑块 0.2 秒滑动动画", color="info", font_size=12),
            SizedBox(height=15),
            Segmented(options=["日", "周", "月"], value="周"),
            SizedBox(height=30),
            Text(text="2  三种尺寸", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size=small / medium / large", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Segmented(options=["小", "尺寸"], size="small"),
                    Segmented(options=["中", "尺寸"], size="medium"),
                    Segmented(options=["大", "尺寸"], size="large"),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="3  带图标", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="SegmentedOption(icon=...) 在文字前显示图标", color="info", font_size=12),
            SizedBox(height=15),
            Segmented(
                options=[
                    SegmentedOption(label="列表", value="list", icon=UnorderedList(size=14)),
                    SegmentedOption(label="看板", value="board", icon=Appstore(size=14)),
                    SegmentedOption(label="报表", value="chart", icon=Bars(size=14)),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  block 撑满与禁用项", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="block=True 每项等宽；单项 disabled 不可点击、键盘导航跳过", color="info", font_size=12),
            SizedBox(height=15),
            Segmented(
                options=[
                    SegmentedOption(label="日", value="day"),
                    SegmentedOption(label="周", value="week"),
                    SegmentedOption(label="月", value="month"),
                    SegmentedOption(label="年（暂不可用）", value="year", disabled=True),
                ],
                value=range_value,
                on_change=set_range_value,
                block=True,
            ),
            SizedBox(height=30),
            Text(text="5  受控用法", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="value 绑定信号，on_change 写回信号（程序赋值不触发 on_change）", color="info", font_size=12),
            SizedBox(height=15),
            Segmented(
                options=[
                    SegmentedOption(label="列表视图", value="list"),
                    SegmentedOption(label="卡片视图", value="board"),
                ],
                value=view,
                on_change=set_view,
            ),
            SizedBox(height=10),
            Text(text="当前视图：", color="info"),
            Text(text=view, font_size=14),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Segmented 分段控制器组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Segmented 分段控制器组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础用法")
    print("  2. 三种尺寸")
    print("  3. 带图标")
    print("  4. block 撑满与禁用项")
    print("  5. 受控用法")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
