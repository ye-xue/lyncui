#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Row 水平布局组件完整功能演示
展示水平排列、主轴对齐（6种）、交叉轴对齐（4种）、主轴尺寸策略、间距、内边距等效果
"""

from lyncui.core import Color
from lyncui.ui import Button, Column, Container, ListView, Row, SizedBox, Text, Window
from lyncui.ui.enums import ContainerAlignment, CrossAxisAlignment, MainAxisAlignment, MainAxisSize


def _make_block(width: int, height: int, color: str):
    """辅助：创建彩色方块"""
    return Container(width=width, height=height, color=color, border_radius=4)


def _make_hbox_demo(label: str, **hbox_kwargs):
    """辅助：创建带标签的 Row 演示块"""
    children = hbox_kwargs.pop(
        "children",
        [
            _make_block(50, 30, Color.from_hex("#409EFF")),
            _make_block(50, 30, Color.from_hex("#67C23A")),
            _make_block(50, 30, Color.from_hex("#E6A23C")),
        ],
    )
    return Column(
        children=[
            Text(text=label, font_size=12),
            SizedBox(height=5),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=children,
                    main_axis_size=MainAxisSize.MAX,
                    **hbox_kwargs,
                ),
            ),
        ],
        spacing=0,
    )


def create_demo_window():
    content = Column(
        children=[
            Text(text="Row 水平布局组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示水平排列、主轴对齐、交叉轴对齐、主轴尺寸、间距、内边距等效果", color="info", font_size=14),
            SizedBox(height=30),
            # =============================================================
            Text(text="1  基础水平排列", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="子组件从左到右水平排列", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        _make_block(60, 40, Color.from_hex("#409EFF")),
                        _make_block(80, 40, Color.from_hex("#67C23A")),
                        _make_block(60, 40, Color.from_hex("#E6A23C")),
                    ],
                ),
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="2  主轴对齐方式（6种）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="main_axis_align 控制水平方向对齐，需配合 main_axis_size=MAX", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=5,
                children=[
                    _make_hbox_demo("MainAxisAlignment.START（默认）", main_axis_align=MainAxisAlignment.START),
                    SizedBox(height=5),
                    _make_hbox_demo("MainAxisAlignment.CENTER", main_axis_align=MainAxisAlignment.CENTER),
                    SizedBox(height=5),
                    _make_hbox_demo("MainAxisAlignment.END", main_axis_align=MainAxisAlignment.END),
                    SizedBox(height=5),
                    _make_hbox_demo(
                        "MainAxisAlignment.SPACE_BETWEEN（两端对齐，中间均分）",
                        main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    SizedBox(height=5),
                    _make_hbox_demo(
                        "MainAxisAlignment.SPACE_AROUND（每个子组件两侧间距相等）",
                        main_axis_align=MainAxisAlignment.SPACE_AROUND,
                    ),
                    SizedBox(height=5),
                    _make_hbox_demo(
                        "MainAxisAlignment.SPACE_EVENLY（所有间隙均等）", main_axis_align=MainAxisAlignment.SPACE_EVENLY
                    ),
                ],
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="3  交叉轴对齐（4种）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="cross_axis_align 控制垂直方向对齐（子组件高度不同时效果明显）", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=5,
                children=[
                    Text(text="CrossAxisAlignment.START（顶部对齐）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(50, 50, Color.from_hex("#409EFF")),
                                _make_block(50, 30, Color.from_hex("#67C23A")),
                                _make_block(50, 40, Color.from_hex("#E6A23C")),
                            ],
                            cross_axis_align=CrossAxisAlignment.START,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="CrossAxisAlignment.CENTER（居中，默认）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(50, 50, Color.from_hex("#409EFF")),
                                _make_block(50, 30, Color.from_hex("#67C23A")),
                                _make_block(50, 40, Color.from_hex("#E6A23C")),
                            ],
                            cross_axis_align=CrossAxisAlignment.CENTER,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="CrossAxisAlignment.END（底部对齐）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(50, 50, Color.from_hex("#409EFF")),
                                _make_block(50, 30, Color.from_hex("#67C23A")),
                                _make_block(50, 40, Color.from_hex("#E6A23C")),
                            ],
                            cross_axis_align=CrossAxisAlignment.END,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="CrossAxisAlignment.STRETCH（拉伸填满交叉轴）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(50, 30, Color.from_hex("#409EFF")),
                                _make_block(50, 20, Color.from_hex("#67C23A")),
                                _make_block(50, 25, Color.from_hex("#E6A23C")),
                            ],
                            cross_axis_align=CrossAxisAlignment.STRETCH,
                        ),
                    ),
                ],
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="4  主轴尺寸策略", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="main_axis_size 控制 Row 是否填满父容器宽度", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=5,
                children=[
                    Text(text="MainAxisSize.MAX（填满父容器，默认）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Container(
                            color=Color.from_hex("#E8F4FD"),
                            border_radius=4,
                            alignment=ContainerAlignment.TOP_LEFT,
                            child=Row(
                                children=[
                                    _make_block(50, 30, Color.from_hex("#409EFF")),
                                    _make_block(50, 30, Color.from_hex("#67C23A")),
                                    _make_block(50, 30, Color.from_hex("#E6A23C")),
                                ],
                                main_axis_size=MainAxisSize.MAX,
                                main_axis_align=MainAxisAlignment.CENTER,
                            ),
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="MainAxisSize.MIN（适应内容宽度）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Container(
                            color=Color.from_hex("#E8F4FD"),
                            border_radius=4,
                            alignment=ContainerAlignment.TOP_LEFT,
                            child=Row(
                                children=[
                                    _make_block(50, 30, Color.from_hex("#409EFF")),
                                    _make_block(50, 30, Color.from_hex("#67C23A")),
                                    _make_block(50, 30, Color.from_hex("#E6A23C")),
                                ],
                                main_axis_size=MainAxisSize.MIN,
                                main_axis_align=MainAxisAlignment.START,
                            ),
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="蓝色区域为 Row 实际大小：MAX 填满父容器宽度，MIN 仅包裹子组件", color="info", font_size=12),
                ],
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="5  间距控制", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="spacing 控制子组件之间的间距", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=5,
                children=[
                    Text(text="spacing=0（无间距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                                _make_block(40, 30, Color.from_hex("#F56C6C")),
                            ],
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="spacing=10（常用间距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                                _make_block(40, 30, Color.from_hex("#F56C6C")),
                            ],
                            spacing=10,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="spacing=30（大间距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                                _make_block(40, 30, Color.from_hex("#F56C6C")),
                            ],
                            spacing=30,
                        ),
                    ),
                ],
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="6  内边距控制", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="padding 控制 Row 内部内容与边界的距离", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=5,
                children=[
                    Text(text="padding=0（无内边距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        color=Color.from_hex("#E8E8E8"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                            ],
                            padding=0,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="padding=10（常用内边距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        color=Color.from_hex("#E8E8E8"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                            ],
                            padding=10,
                        ),
                    ),
                    SizedBox(height=5),
                    Text(text="padding=30（大内边距）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        color=Color.from_hex("#E8E8E8"),
                        border_radius=4,
                        child=Row(
                            children=[
                                _make_block(40, 30, Color.from_hex("#409EFF")),
                                _make_block(40, 30, Color.from_hex("#67C23A")),
                                _make_block(40, 30, Color.from_hex("#E6A23C")),
                            ],
                            padding=30,
                        ),
                    ),
                ],
            ),
            SizedBox(height=30),
            # =============================================================
            Text(text="7  实际应用 - 按钮工具栏", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="模拟编辑器工具栏，组合多种对齐和间距", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    spacing=10,
                    children=[
                        Text(text="文本编辑器 - document.txt", font_size=14, strong=True),
                        SizedBox(height=5),
                        Container(
                            padding=8,
                            color=Color.from_hex("#F5F7FA"),
                            border_radius=4,
                            child=Row(
                                children=[
                                    SizedBox(height=28, child=Button(text="新建", type="primary")),
                                    SizedBox(height=28, child=Button(text="打开")),
                                    SizedBox(height=28, child=Button(color='success', variant='solid', text="保存")),
                                ],
                                spacing=6,
                            ),
                        ),
                        Container(
                            padding=8,
                            color=Color.from_hex("#F5F7FA"),
                            border_radius=4,
                            child=Row(
                                children=[
                                    SizedBox(height=28, child=Button(text="撤销")),
                                    SizedBox(height=28, child=Button(text="重做")),
                                ],
                                spacing=6,
                            ),
                        ),
                        Container(
                            padding=8,
                            color=Color.from_hex("#F5F7FA"),
                            border_radius=4,
                            child=Row(
                                children=[
                                    SizedBox(height=28, child=Button(text="加粗")),
                                    SizedBox(height=28, child=Button(text="斜体")),
                                    SizedBox(height=28, child=Button(text="下划线")),
                                    SizedBox(width=10),
                                    SizedBox(height=28, child=Button(text="左对齐")),
                                    SizedBox(height=28, child=Button(text="居中")),
                                    SizedBox(height=28, child=Button(text="右对齐")),
                                ],
                                spacing=4,
                            ),
                        ),
                    ],
                ),
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Row 水平布局组件完整演示",
        width=800,
        height=1200,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Row 水平布局组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础水平排列")
    print("  2. 主轴对齐方式（6种：START/CENTER/END/SPACE_BETWEEN/SPACE_AROUND/SPACE_EVENLY）")
    print("  3. 交叉轴对齐（4种：START/CENTER/END/STRETCH）")
    print("  4. 主轴尺寸策略（MIN/MAX）")
    print("  5. 间距控制（spacing）")
    print("  6. 内边距控制（padding）")
    print("  7. 实际应用 - 按钮工具栏")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
