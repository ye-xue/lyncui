#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Column 垂直布局组件完整功能演示
展示垂直排列、主轴对齐、交叉轴对齐、间距等效果
"""

from lyncui.core import Color
from lyncui.ui import (
    Column,
    Container,
    ListView,
    Row,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.enums import (
    ContainerAlignment,
    CrossAxisAlignment,
    MainAxisAlignment,
    MainAxisSize,
)


def create_demo_window():
    content = Column(
        children=[
            Text(text="Column 垂直布局组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示垂直排列、主轴对齐、交叉轴对齐等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础垂直排列", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="子组件从上到下垂直排列", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Container(width=200, height=30, color=Color.from_hex("#409EFF"), border_radius=4),
                        SizedBox(height=8),
                        Container(width=200, height=30, color=Color.from_hex("#67C23A"), border_radius=4),
                        SizedBox(height=8),
                        Container(width=200, height=30, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                ),
            ),
            SizedBox(height=30),
            Text(text="2  主轴对齐方式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="main_axis_align 控制垂直方向对齐，需配合 Container(height=...) 提供固定高度空间", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="MainAxisAlignment.START（默认）—— 顶部对齐", font_size=12),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.START,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="MainAxisAlignment.CENTER —— 居中", font_size=12),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.CENTER,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="MainAxisAlignment.END —— 底部对齐", font_size=12),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.END,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Text(
                        text="MainAxisAlignment.SPACE_BETWEEN —— 两端对齐，中间均分",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Text(
                        text="MainAxisAlignment.SPACE_AROUND —— 环绕均分（两端有半间距）",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.SPACE_AROUND,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Text(
                        text="MainAxisAlignment.SPACE_EVENLY —— 均匀分布（间距相等）",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(
                                    width=150,
                                    height=35,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=80,
                                    height=35,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                ),
                                Container(
                                    width=120,
                                    height=35,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                ),
                            ],
                            main_axis_align=MainAxisAlignment.SPACE_EVENLY,
                            main_axis_size=MainAxisSize.MAX,
                            padding=0,
                            spacing=0,
                        ),
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  交叉轴对齐", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="cross_axis_align 控制水平方向对齐；Column 需撑满宽度（SizedBox(width=inf)）才能看出居中/右对齐效果",
                color="info",
                font_size=12,
            ),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="CrossAxisAlignment.START（左对齐）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        # 让 Column 撑满灰底宽度，交叉轴对齐才相对整行生效
                        child=SizedBox(
                            width=float("inf"),
                            child=Column(
                                children=[
                                    Container(
                                        width=150,
                                        height=30,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=100,
                                        height=30,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=180,
                                        height=30,
                                        color=Color.from_hex("#E6A23C"),
                                        border_radius=4,
                                    ),
                                ],
                                cross_axis_align=CrossAxisAlignment.START,
                            ),
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="CrossAxisAlignment.CENTER（居中）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=SizedBox(
                            width=float("inf"),
                            child=Column(
                                children=[
                                    Container(
                                        width=150,
                                        height=30,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=100,
                                        height=30,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=180,
                                        height=30,
                                        color=Color.from_hex("#E6A23C"),
                                        border_radius=4,
                                    ),
                                ],
                                cross_axis_align=CrossAxisAlignment.CENTER,
                            ),
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="CrossAxisAlignment.END（右对齐）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=SizedBox(
                            width=float("inf"),
                            child=Column(
                                children=[
                                    Container(
                                        width=150,
                                        height=30,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=100,
                                        height=30,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=180,
                                        height=30,
                                        color=Color.from_hex("#E6A23C"),
                                        border_radius=4,
                                    ),
                                ],
                                cross_axis_align=CrossAxisAlignment.END,
                            ),
                        ),
                    ),
                    SizedBox(height=10),
                    Text(
                        text="CrossAxisAlignment.STRETCH（拉伸填满交叉轴）",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Column(
                            children=[
                                Container(height=30, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(height=30, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(height=30, color=Color.from_hex("#E6A23C"), border_radius=4),
                            ],
                            cross_axis_align=CrossAxisAlignment.STRETCH,
                        ),
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  间距控制", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 spacing 控制子组件间距", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Container(width=150, height=25, color=Color.from_hex("#409EFF"), border_radius=4),
                        Container(width=150, height=25, color=Color.from_hex("#67C23A"), border_radius=4),
                        Container(width=150, height=25, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                    spacing=20,
                ),
            ),
            SizedBox(height=30),
            Text(text="5  主轴尺寸策略 (main_axis_size)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="main_axis_size 控制 Column 在垂直方向是否占满可用空间", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(
                        text="MainAxisSize.MAX（默认）—— 占满垂直方向所有可用空间",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        height=300,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Container(
                            color=Color.from_hex("#E8F4FD"),
                            border_radius=4,
                            alignment=ContainerAlignment.TOP_LEFT,
                            child=Column(
                                children=[
                                    Container(
                                        width=150,
                                        height=35,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=80,
                                        height=35,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                ],
                                main_axis_size=MainAxisSize.MAX,
                                main_axis_align=MainAxisAlignment.CENTER,
                                cross_axis_align=CrossAxisAlignment.START,
                                padding=0,
                                spacing=0,
                            ),
                        ),
                    ),
                    SizedBox(height=10),
                    Text(
                        text="MainAxisSize.MIN —— 仅占子组件所需的最小高度",
                        font_size=12,
                    ),
                    SizedBox(height=5),
                    Container(
                        height=300,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Container(
                            color=Color.from_hex("#E8F4FD"),
                            border_radius=4,
                            alignment=ContainerAlignment.TOP_LEFT,
                            child=Column(
                                children=[
                                    Container(
                                        width=150,
                                        height=35,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                    Container(
                                        width=80,
                                        height=35,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                ],
                                main_axis_size=MainAxisSize.MIN,
                                cross_axis_align=CrossAxisAlignment.START,
                                padding=0,
                                spacing=0,
                            ),
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="蓝色区域为 Column 实际大小：MAX 填满（280px），MIN 仅包裹子组件（70px）", color="info", font_size=12),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  内边距 (padding)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="padding 为 Column 内部添加统一的内边距", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="padding=0（默认）", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Column(
                                    children=[
                                        Container(
                                            width=120,
                                            height=30,
                                            color=Color.from_hex("#409EFF"),
                                            border_radius=4,
                                        ),
                                        Container(
                                            width=120,
                                            height=30,
                                            color=Color.from_hex("#67C23A"),
                                            border_radius=4,
                                        ),
                                    ],
                                    padding=0,
                                    spacing=0,
                                ),
                            ),
                        ],
                        spacing=5,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="padding=20", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Column(
                                    children=[
                                        Container(
                                            width=120,
                                            height=30,
                                            color=Color.from_hex("#409EFF"),
                                            border_radius=4,
                                        ),
                                        Container(
                                            width=120,
                                            height=30,
                                            color=Color.from_hex("#67C23A"),
                                            border_radius=4,
                                        ),
                                    ],
                                    padding=20,
                                    spacing=0,
                                ),
                            ),
                        ],
                        spacing=5,
                    ),
                ],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Column 垂直布局组件完整演示",
        width=800,
        height=1600,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Column 垂直布局组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础垂直排列")
    print("  2. 主轴对齐方式")
    print("  3. 交叉轴对齐")
    print("  4. 间距控制")
    print("  5. 主轴尺寸策略 (main_axis_size)")
    print("  6. 内边距 (padding)")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
