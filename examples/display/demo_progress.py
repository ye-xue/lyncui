#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Progress 进度条组件完整功能演示
展示线性进度条、环形进度条、不确定进度、自定义颜色等效果
"""

from lyncui.core import Color
from lyncui.ui import Column, ComponentSize, ListView, Progress, Row, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Progress 进度条组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示线性进度条、环形进度条、自定义颜色等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础线性进度条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="显示百分比进度", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="完成度 0%"),
                    Progress(percent=0),
                    SizedBox(height=10),
                    Text(text="完成度 25%"),
                    Progress(percent=25),
                    SizedBox(height=10),
                    Text(text="完成度 50%"),
                    Progress(percent=50),
                    SizedBox(height=10),
                    Text(text="完成度 75%"),
                    Progress(percent=75),
                    SizedBox(height=10),
                    Text(text="完成度 100%"),
                    Progress(percent=100),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="2  带百分比文字的进度条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_text=True 显示百分比文字", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Progress(percent=30, show_info=True),
                    SizedBox(height=10),
                    Progress(percent=60, show_info=True),
                    SizedBox(height=10),
                    Progress(percent=90, show_info=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（progress_bar_height/progress_circle_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small (size=small)", font_size=12),
                    Progress(percent=50, size="small"),
                    SizedBox(height=10),
                    Text(text="Medium（默认档）", font_size=12),
                    Progress(percent=50),
                    SizedBox(height=10),
                    Text(text="Large (size=large)", font_size=12),
                    Progress(percent=50, size=ComponentSize.LARGE),
                    SizedBox(height=10),
                    Text(text="Large + bar_height=14（具体值覆盖）", font_size=12),
                    Progress(percent=50, size="large", bar_height=14),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  自定义颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 color 和 track_color 自定义颜色", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Progress(percent=60, stroke_color=Color.from_hex("#409EFF"), show_info=True),
                    SizedBox(height=10),
                    Progress(percent=60, stroke_color=Color.from_hex("#67C23A"), show_info=True),
                    SizedBox(height=10),
                    Progress(percent=60, stroke_color=Color.from_hex("#E6A23C"), show_info=True),
                    SizedBox(height=10),
                    Progress(percent=60, stroke_color=Color.from_hex("#F56C6C"), show_info=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  环形进度条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="type=\"circle\" 切换为环形模式", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Progress(percent=25, type="circle", show_info=True),
                    SizedBox(width=20),
                    Progress(percent=50, type="circle", show_info=True),
                    SizedBox(width=20),
                    Progress(percent=75, type="circle", show_info=True),
                    SizedBox(width=20),
                    Progress(percent=100, type="circle", show_info=True),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  环形进度条 - 不同尺寸和颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档联动环形尺寸；circle_size 具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Progress(percent=60, type="circle", show_info=True, size="small", stroke_color=Color.from_hex("#409EFF")),
                    SizedBox(width=20),
                    Progress(percent=60, type="circle", show_info=True, stroke_color=Color.from_hex("#67C23A")),
                    SizedBox(width=20),
                    Progress(percent=60, type="circle", show_info=True, size="large", stroke_color=Color.from_hex("#E6A23C")),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  Dashboard 与 format", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="type='dashboard' 缺口圆环；format 自定义文案，line/circle/dashboard 通用", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Progress(percent=70, type="dashboard", show_info=True),
                    SizedBox(width=20),
                    Progress(
                        percent=45,
                        type="dashboard",
                        status="success",
                        format=lambda p: f"{p:.0f} 分",
                    ),
                    SizedBox(width=20),
                    Progress(percent=60, type="circle", format=lambda p: f"{p:.0f} 分"),
                    SizedBox(width=20),
                    Progress(percent=80, format=lambda p: "进行中"),
                ]
            ),
            SizedBox(height=30),
            Text(text="8  indeterminate 不确定进度", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="indeterminate=True 循环动画表示进行中（仅线性模式）", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Progress(indeterminate=True, show_info=False),
                    SizedBox(height=10),
                    Progress(indeterminate=True, show_info=False, size="large"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Progress 进度条组件完整演示",
        width=800,
        height=1250,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Progress 进度条组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础线性进度条 - 不同百分比")
    print("  2. 带百分比文字的进度条")
    print("  3. 不同尺寸的进度条")
    print("  4. 自定义颜色")
    print("  5. 环形进度条")
    print("  6. 环形进度条 - 尺寸和颜色")
    print("  7. Dashboard 与 format 自定义文案")
    print("  8. indeterminate 不确定进度")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
