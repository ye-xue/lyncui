#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Align / Center 对齐布局组件完整演示

演示内容：
1. 基本对齐 - 9种对齐方式
2. 与 Container 对比 - Align vs Container(alignment=...)
3. 实际应用 - 页面居中布局
4. width_factor / height_factor
5. Center - Align 的居中便捷子类
"""

from lyncui.core import Color
from lyncui.ui import (
    Align,
    Button,
    Center,
    Column,
    Container,
    Expanded,
    ListView,
    Row,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.enums import ContainerAlignment


def _make_align_demo(alignment: str, label: str):
    """创建一个对齐演示块"""
    return Column(
        children=[
            Text(text=label, font_size=12),
            SizedBox(height=5),
            Container(
                width=130,
                height=80,
                color=Color.from_hex("#F5F7FA"),
                border_radius=4,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Align(
                    alignment=alignment,
                    child=Container(width=40, height=25, color=Color.from_hex("#409EFF"), border_radius=4),
                ),
            ),
        ],
        spacing=0,
    )


def create_demo_window():
    content = Column(
        children=[
            Text(text="Align 对齐布局组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="将子组件按指定方式对齐到可用空间中", color="info", font_size=14),
            SizedBox(height=30),
            # ===== 1. 9种对齐方式 =====
            Text(text="1  9种对齐方式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="alignment 参数控制子组件在可用空间中的位置", color="info", font_size=12),
            SizedBox(height=15),
            # 第一行：top
            Text(text="顶部对齐", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    _make_align_demo("top_left", "top_left"),
                    SizedBox(width=10),
                    _make_align_demo("top_center", "top_center"),
                    SizedBox(width=10),
                    _make_align_demo("top_right", "top_right"),
                ],
            ),
            SizedBox(height=15),
            # 第二行：center
            Text(text="居中对齐", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    _make_align_demo("center_left", "center_left"),
                    SizedBox(width=10),
                    _make_align_demo("center", "center"),
                    SizedBox(width=10),
                    _make_align_demo("center_right", "center_right"),
                ],
            ),
            SizedBox(height=15),
            # 第三行：bottom
            Text(text="底部对齐", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    _make_align_demo("bottom_left", "bottom_left"),
                    SizedBox(width=10),
                    _make_align_demo("bottom_center", "bottom_center"),
                    SizedBox(width=10),
                    _make_align_demo("bottom_right", "bottom_right"),
                ],
            ),
            SizedBox(height=30),
            # ===== 2. 与 Container 对比 =====
            Text(text="2  Align vs Container(alignment=...)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Align 是专用对齐组件，Container 也有 alignment 参数，效果类似", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="Align(alignment='center')", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=100,
                                color=Color.from_hex("#F5F7FA"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Align(
                                    alignment="center",
                                    child=Container(width=60, height=30, color=Color.from_hex("#409EFF"), border_radius=4),
                                ),
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="Container(alignment='center')", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=100,
                                color=Color.from_hex("#F5F7FA"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                alignment=ContainerAlignment.CENTER,
                                child=Container(width=60, height=30, color=Color.from_hex("#67C23A"), border_radius=4),
                            ),
                        ],
                        spacing=0,
                    ),
                ],
            ),
            SizedBox(height=10),
            Text(text="Align 更轻量，适合仅需对齐的场景；Container 功能更全（背景色、边框等）", color="info", font_size=12),
            SizedBox(height=30),
            # ===== 3. 实际应用 =====
            Text(text="3  实际应用", font_size=18, strong=True),
            SizedBox(height=10),
            # 3a. 页面居中
            Text(text="页面内容居中", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                width=500,
                height=200,
                color=Color.from_hex("#F0F0F0"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Align(
                    alignment="center",
                    child=Container(
                        padding=20,
                        color=Color.from_hex("#FFFFFF"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Column(
                            children=[
                                Text(text="登录页面", font_size=18, strong=True),
                                SizedBox(height=10),
                                Text(text="使用 Align 将登录框居中显示", color="info", font_size=12),
                            ],
                            spacing=0,
                        ),
                    ),
                ),
            ),
            SizedBox(height=15),
            # 3b. 右下角按钮
            Text(text="右下角操作按钮", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                width=500,
                height=120,
                color=Color.from_hex("#F0F0F0"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                padding=10,
                child=Align(
                    alignment="bottom_right",
                    child=Container(
                        padding=8,
                        color=Color.from_hex("#409EFF"),
                        border_radius=4,
                        alignment=ContainerAlignment.TOP_LEFT,
                        child=Text(text="下一步", font_size=14, color="primary"),
                    ),
                ),
            ),
            SizedBox(height=15),
            # 3c. 左上角标题
            Text(text="左上角标题 + 右下角状态", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                width=500,
                height=100,
                color=Color.from_hex("#F0F0F0"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Align(
                            alignment="top_left",
                            child=Container(
                                padding=8,
                                color=Color.from_hex("#67C23A"),
                                border_radius=4,
                                alignment=ContainerAlignment.TOP_LEFT,
                                child=Text(text="标题", font_size=14, strong=True, color="primary"),
                            ),
                        ),
                        Expanded(
                            child=Align(
                                alignment="bottom_right",
                                child=Container(
                                    padding=6,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                    alignment=ContainerAlignment.TOP_LEFT,
                                    child=Text(text="在线", font_size=12, color="primary"),
                                ),
                            ),
                        ),
                    ],
                    spacing=0,
                    padding=10,
                ),
            ),
            SizedBox(height=30),
            # ===== 4. width_factor / height_factor =====
            Text(text="4  width_factor / height_factor", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="width_factor/height_factor 控制 Align 自身的尺寸为子组件尺寸的倍数", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="width_factor=1.5，height_factor=1.5", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Align(
                                    alignment="center",
                                    width_factor=1.5,
                                    height_factor=1.5,
                                    child=Container(width=80, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="Align 尺寸 = 120×60", color="info", font_size=12),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="width_factor=2，height_factor=1", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Align(
                                    alignment="center",
                                    width_factor=2,
                                    child=Container(width=80, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="Align 尺寸 = 160×40", color="info", font_size=12),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ],
            ),
            SizedBox(height=5),
            Text(text="注意：使用 width_factor/height_factor 时，Align 的父容器不能限制其尺寸（如包裹在 Column 中）", color="info", font_size=12),
            SizedBox(height=30),
            # ===== 5. Center =====
            Text(text="5  Center（Align 的居中便捷子类）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Center(child=...) 等价于 Align(alignment='center')，在水平和垂直方向同时居中", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="基础居中", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=100,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Center(
                                    child=Container(
                                        width=100,
                                        height=50,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                ),
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="居中按钮", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=100,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Center(child=Button(text="居中按钮", type="primary")),
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="整体居中一组组件", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=100,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Center(
                                    child=Column(
                                        children=[
                                            Text(text="标题文本", font_size=14, strong=True),
                                            SizedBox(height=5),
                                            Text(text="描述文本内容", color="info", font_size=12),
                                        ],
                                        spacing=0,
                                        cross_axis_align="center",
                                    ),
                                ),
                            ),
                        ],
                        spacing=0,
                    ),
                ],
            ),
            SizedBox(height=15),
            Text(text="Center 在 Row/Column 中混合使用：只影响 Center 自己的子组件", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(width=80, height=60, color=Color.from_hex("#409EFF"), border_radius=4),
                        SizedBox(width=10),
                        Center(
                            child=Container(width=100, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        ),
                        SizedBox(width=10),
                        Container(width=80, height=60, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="绿色方块在 Row 的交叉轴方向居中，其他方块顶部对齐", color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=0,
    )

    window = Window(
        title="Align / Center 对齐布局组件完整演示",
        width=700,
        height=1300,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 60)
    print("Align / Center 对齐布局组件完整演示")
    print("=" * 60)
    print()
    print("  1. 9种对齐方式")
    print("  2. Align vs Container(alignment=...)")
    print("  3. 实际应用")
    print("  4. width_factor / height_factor")
    print("  5. Center - Align 的居中便捷子类")
    print()
    print("=" * 60)

    window = create_demo_window()
    window.run()
