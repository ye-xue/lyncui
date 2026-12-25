#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Slider 滑块组件完整功能演示
展示基础滑块、范围、步长、禁用、自定义颜色等效果
"""

from lyncui.core import create_memo, create_signal
from lyncui.ui import Column, ComponentSize, ListView, SizedBox, Slider, Text, Window


def create_demo_window():
    # 1 基础滑块：信号 + 派生文本，拖动时实时刷新界面上的值
    basic1, set_basic1 = create_signal(50)
    basic2, set_basic2 = create_signal(30)
    basic1_text = create_memo(lambda: f"值: {basic1():.0f} (0-100)")
    basic2_text = create_memo(lambda: f"值: {basic2():.0f} (0-100)")

    # 2 自定义范围
    ranged1, set_ranged1 = create_signal(120)
    ranged2, set_ranged2 = create_signal(3)
    ranged1_text = create_memo(lambda: f"范围 0-200，值: {ranged1():.0f}")
    ranged2_text = create_memo(lambda: f"范围 0-10，值: {ranged2():.0f}")

    # 3 带步长
    stepped1, set_stepped1 = create_signal(50)
    stepped2, set_stepped2 = create_signal(0.5)
    stepped1_text = create_memo(lambda: f"步长 10 (0-100)，值: {stepped1():.0f}")
    stepped2_text = create_memo(lambda: f"步长 0.1 (0-1)，值: {stepped2():.1f}")

    content = Column(
        children=[
            Text(text="Slider 滑块组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础滑块、范围、步长、禁用等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础滑块", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="拖拽或点击调整数值，下方文本实时显示当前值", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text=basic1_text),
                    Slider(min=0, max=100, value=basic1, on_change=set_basic1),
                    SizedBox(height=15),
                    Text(text=basic2_text),
                    Slider(min=0, max=100, value=basic2, on_change=set_basic2),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="2  自定义范围", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="自定义最小值和最大值", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text=ranged1_text),
                    Slider(min=0, max=200, value=ranged1, on_change=set_ranged1),
                    SizedBox(height=15),
                    Text(text=ranged2_text),
                    Slider(min=0, max=10, value=ranged2, on_change=set_ranged2),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  带步长的滑块", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="step 控制最小变化单位", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text=stepped1_text),
                    Slider(min=0, max=100, value=stepped1, step=10, on_change=set_stepped1),
                    SizedBox(height=15),
                    Text(text=stepped2_text),
                    Slider(min=0, max=1, value=stepped2, step=0.1, on_change=set_stepped2),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用滑块（拖动无响应）", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="已禁用"),
                    Slider(min=0, max=100, value=60, disabled=True),
                    SizedBox(height=15),
                    Text(text="已禁用（带值）"),
                    Slider(min=0, max=100, value=80, disabled=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（slider_rail_size/slider_handle_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small (size=small)"),
                    Slider(min=0, max=100, value=50, size="small"),
                    SizedBox(height=15),
                    Text(text="Medium（默认档）"),
                    Slider(min=0, max=100, value=50),
                    SizedBox(height=15),
                    Text(text="Large (size=large)"),
                    Slider(min=0, max=100, value=50, size=ComponentSize.LARGE),
                    SizedBox(height=15),
                    Text(text="Large + track_height=8 / thumb_size=22（具体值覆盖）"),
                    Slider(min=0, max=100, value=50, size="large", track_height=8, thumb_size=22),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  区间双滑块 + 刻度标记", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="range=True 使用 (start, end) 值；marks 显示刻度与标签", color="info", font_size=12),
            SizedBox(height=15),
            Slider(
                range=True,
                value=(20, 80),
                show_value=True,
                marks={0: "0", 25: "25", 50: "50", 75: "75", 100: "100"},
                on_change=lambda value: print(f"区间: {value}"),
            ),
            SizedBox(height=15),
            Slider(
                value=60,
                show_value=True,
                marks={0: "低", 50: "中", 100: "高"},
                on_change=lambda value: print(f"档位: {value}"),
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Slider 滑块组件完整演示",
        width=800,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Slider 滑块组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础滑块 - 拖拽调整数值，文本实时更新")
    print("  2. 自定义范围")
    print("  3. 带步长的滑块")
    print("  4. 禁用状态")
    print("  5. 不同尺寸")
    print("  6. 区间双滑块 + 刻度标记 - range / marks")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
