#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Container 通用容器组件完整功能演示
展示背景色、边框、圆角、内边距、固定尺寸等效果；
同时覆盖 Padding 的四边设置/嵌套与 SizedBox 的间距/约束用法。
"""

from lyncui.core import Color
from lyncui.ui import (
    Button,
    Column,
    Container,
    LinearGradient,
    ListView,
    Padding,
    RadialGradient,
    Row,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.core import BoxConstraints
from lyncui.ui.enums import ContainerAlignment


def create_demo_window():
    content = Column(
        children=[
            Text(text="Container 通用容器组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示背景色、边框、圆角、内边距等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  背景色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 color 设置背景颜色", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(width=80, height=80, color=Color.from_hex("#409EFF"), border_radius=4),
                    SizedBox(width=10),
                    Container(width=80, height=80, color=Color.from_hex("#67C23A"), border_radius=4),
                    SizedBox(width=10),
                    Container(width=80, height=80, color=Color.from_hex("#E6A23C"), border_radius=4),
                    SizedBox(width=10),
                    Container(width=80, height=80, color=Color.from_hex("#F56C6C"), border_radius=4),
                    SizedBox(width=10),
                    Container(width=80, height=80, color=Color.from_hex("#909399"), border_radius=4),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  边框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="border_color 和 border_width 控制边框", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=100, height=80, color=Color.from_hex("#F0F0F0"), border_color=Color.from_hex("#409EFF"), border_width=2, border_radius=4
                    ),
                    SizedBox(width=15),
                    Container(
                        width=100, height=80, color=Color.from_hex("#F0F0F0"), border_color=Color.from_hex("#67C23A"), border_width=3, border_radius=4
                    ),
                    SizedBox(width=15),
                    Container(
                        width=100, height=80, color=Color.from_hex("#F0F0F0"), border_color=Color.from_hex("#E6A23C"), border_width=1, border_radius=4
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  圆角", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="border_radius 控制圆角大小", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(width=80, height=80, color=Color.from_hex("#409EFF"), border_radius=4),
                    SizedBox(width=15),
                    Container(width=80, height=80, color=Color.from_hex("#67C23A"), border_radius=16),
                    SizedBox(width=15),
                    Container(width=80, height=80, color=Color.from_hex("#E6A23C"), border_radius=40),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  内边距", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="padding 控制容器内边距", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=20,
                color=Color.from_hex("#F0F0F0"),
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                border_radius=4,
                child=Container(width=100, height=50, color=Color.from_hex("#409EFF"), border_radius=4),
            ),
            SizedBox(height=5),
            Text(text="灰色容器 padding=20，内部蓝色方块", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="四边分别设置：padding=(left, top, right, bottom)", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                padding=(10, 20, 30, 40),
                color=Color.from_hex("#F0F0F0"),
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                border_radius=4,
                child=Container(width=200, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
            ),
            SizedBox(height=5),
            Text(text="padding=(10, 20, 30, 40) 按左/上/右/下分别生效", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="嵌套 Padding：多层内边距叠加", font_size=14, strong=True),
            SizedBox(height=8),
            Padding(
                padding=15,
                child=Container(
                    color=Color.from_hex("#F0F0F0"),
                    border_color=Color.from_hex("#DCDFE6"),
                    border_width=1,
                    border_radius=4,
                    child=Padding(
                        padding=15,
                        child=Container(
                            color=Color.from_hex("#E8F4FD"),
                            border_color=Color.from_hex("#409EFF"),
                            border_width=1,
                            border_radius=4,
                            child=Padding(
                                padding=15,
                                child=Text(text="多层 Padding 嵌套", font_size=14),
                            ),
                        ),
                    ),
                ),
            ),
            SizedBox(height=30),
            Text(text="5  子组件对齐", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="alignment 控制子组件在容器中的位置", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="ContainerAlignment.CENTER（居中）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=300,
                        height=80,
                        color=Color.from_hex("#F0F0F0"),
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        border_radius=4,
                        child=Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        alignment=ContainerAlignment.CENTER,
                    ),
                    SizedBox(height=10),
                    Text(text="ContainerAlignment.TOP_LEFT（左上）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=300,
                        height=80,
                        color=Color.from_hex("#F0F0F0"),
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        border_radius=4,
                        child=Container(width=60, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        alignment=ContainerAlignment.TOP_LEFT,
                    ),
                    SizedBox(height=10),
                    Text(text="ContainerAlignment.BOTTOM_RIGHT（右下）", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=300,
                        height=80,
                        color=Color.from_hex("#F0F0F0"),
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        border_radius=4,
                        child=Container(width=60, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                        alignment=ContainerAlignment.BOTTOM_RIGHT,
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  外边距 (margin)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="margin 控制容器外边距，与 padding 不同，margin 在边框外侧留白", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                color=Color.from_hex("#E6E8EB"),
                border_radius=4,
                child=Column(
                    children=[
                        Text(text="margin=0（无外边距）", font_size=12),
                        SizedBox(height=5),
                        Container(
                            width=200,
                            height=50,
                            color=Color.from_hex("#409EFF"),
                            border_radius=4,
                            margin=0,
                        ),
                        SizedBox(height=15),
                        Text(text="margin=20（四周20px外边距）", font_size=12),
                        SizedBox(height=5),
                        Container(
                            width=200,
                            height=50,
                            color=Color.from_hex("#67C23A"),
                            border_radius=4,
                            margin=20,
                        ),
                        SizedBox(height=15),
                        Text(text="margin=(40, 10, 10, 10)（上右下左分别设置）", font_size=12),
                        SizedBox(height=5),
                        Container(
                            width=200,
                            height=50,
                            color=Color.from_hex("#E6A23C"),
                            border_radius=4,
                            margin=(40, 10, 10, 10),
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            Text(text="7  固定尺寸", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="width/height 设置容器的固定宽高", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=100,
                        height=60,
                        color=Color.from_hex("#409EFF"),
                        border_radius=4,
                        child=Text(text="100x60", font_size=12, color="primary"),
                    ),
                    SizedBox(width=10),
                    Container(
                        width=150,
                        height=80,
                        color=Color.from_hex("#67C23A"),
                        border_radius=4,
                        child=Text(text="150x80", font_size=12, color="primary"),
                    ),
                    SizedBox(width=10),
                    Container(
                        width=80,
                        height=120,
                        color=Color.from_hex("#E6A23C"),
                        border_radius=4,
                        child=Text(text="80x120", font_size=12, color="primary"),
                    ),
                ],
            ),
            SizedBox(height=30),
            # ===== 8. 渐变背景 =====
            Text(text="8  渐变背景 (gradient)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="LinearGradient 水平/垂直/多色/任意角度渐变，RadialGradient 径向渐变", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="LinearGradient(水平)", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=120,
                                height=80,
                                border_radius=8,
                                gradient=LinearGradient(
                                    colors=[Color.from_hex("#409EFF"), Color.from_hex("#67C23A")],
                                    horizontal=True,
                                ),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=15),
                    Column(
                        children=[
                            Text(text="LinearGradient(垂直)", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=120,
                                height=80,
                                border_radius=8,
                                gradient=LinearGradient(
                                    colors=[Color.from_hex("#E6A23C"), Color.from_hex("#F56C6C")],
                                    horizontal=False,
                                ),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=15),
                    Column(
                        children=[
                            Text(text="RadialGradient", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=120,
                                height=80,
                                border_radius=8,
                                gradient=RadialGradient(
                                    center_color=Color.from_hex("#409EFF"),
                                    outer_color=Color.from_hex("#E6A23C"),
                                ),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ],
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="LinearGradient(多色)", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=120,
                                height=80,
                                border_radius=8,
                                gradient=LinearGradient(
                                    colors=[
                                        Color.from_hex("#F56C6C"),
                                        Color.from_hex("#E6A23C"),
                                        Color.from_hex("#67C23A"),
                                    ],
                                    horizontal=True,
                                ),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=15),
                    Column(
                        children=[
                            Text(text="LinearGradient(45°斜向)", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=120,
                                height=80,
                                border_radius=8,
                                gradient=LinearGradient(
                                    colors=[Color.from_hex("#409EFF"), Color.from_hex("#F56C6C")],
                                    angle=45.0,
                                ),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ],
            ),
            SizedBox(height=30),
            # ===== 9. 额外约束 =====
            Text(text="9  额外约束 (constraints)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="constraints 添加额外的 BoxConstraints 限制容器尺寸", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="无约束（自适应子组件）", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=8,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Container(width=200, height=50, color=Color.from_hex("#409EFF"), border_radius=4),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=15),
                    Column(
                        children=[
                            Text(text="constraints=BoxConstraints(max_width=150)", font_size=12),
                            SizedBox(height=5),
                            Container(
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=8,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                constraints=BoxConstraints(max_width=150),
                                child=Container(width=200, height=50, color=Color.from_hex("#67C23A"), border_radius=4),
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ],
            ),
            SizedBox(height=5),
            Text(text="左侧容器宽度自适应子组件（200px）；右侧容器受 max_width=150 约束，实际宽度被限制为 150px", color="info", font_size=12),
            SizedBox(height=30),
            # ===== 10. SizedBox =====
            Text(text="10  SizedBox 固定尺寸盒子", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="SizedBox 占位或包裹子组件：作为间距、约束尺寸、仅固定单边", color="info", font_size=12),
            SizedBox(height=15),
            Text(text="作为间距使用", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Container(width=50, height=50, color=Color.from_hex("#409EFF"), border_radius=4),
                    SizedBox(width=30),
                    Container(width=50, height=50, color=Color.from_hex("#67C23A"), border_radius=4),
                    SizedBox(width=30),
                    Container(width=50, height=50, color=Color.from_hex("#E6A23C"), border_radius=4),
                ]
            ),
            SizedBox(height=5),
            Text(text="水平间距 SizedBox(width=30)；垂直方向同理用 SizedBox(height=...)", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="包裹子组件并限制尺寸", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    SizedBox(
                        width=120,
                        height=80,
                        child=Container(
                            color=Color.from_hex("#409EFF"),
                            border_radius=4,
                            alignment=ContainerAlignment.CENTER,
                            child=Text(text="120x80", font_size=12, color="primary"),
                        ),
                    ),
                    SizedBox(width=15),
                    SizedBox(
                        width=80,
                        height=80,
                        child=Container(
                            color=Color.from_hex("#67C23A"),
                            border_radius=4,
                            alignment=ContainerAlignment.CENTER,
                            child=Text(text="80x80", font_size=12, color="primary"),
                        ),
                    ),
                    SizedBox(width=15),
                    SizedBox(
                        width=100,
                        height=100,
                        child=Container(
                            color=Color.from_hex("#E6A23C"),
                            border_radius=4,
                            alignment=ContainerAlignment.CENTER,
                            child=Text(text="100x100", font_size=12, color="primary"),
                        ),
                    ),
                ]
            ),
            SizedBox(height=20),
            Text(text="约束 Button 尺寸", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    SizedBox(width=200, height=48, child=Button(text="200x48 宽按钮")),
                    SizedBox(width=15),
                    SizedBox(width=100, height=32, child=Button(text="100x32")),
                    SizedBox(width=15),
                    SizedBox(width=80, height=80, child=Button(text="80x80")),
                ]
            ),
            SizedBox(height=20),
            Text(text="仅固定单边", font_size=14, strong=True),
            SizedBox(height=8),
            Column(
                children=[
                    Text(text="仅固定宽度：SizedBox(width=300)"),
                    SizedBox(height=8),
                    SizedBox(
                        width=300,
                        child=Container(height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                    ),
                    SizedBox(height=15),
                    Text(text="仅固定高度：SizedBox(height=60)"),
                    SizedBox(height=8),
                    SizedBox(
                        height=60,
                        child=Container(width=200, color=Color.from_hex("#67C23A"), border_radius=4),
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Container / Padding / SizedBox 容器组件完整演示",
        width=800,
        height=1100,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Container / Padding / SizedBox 容器组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 背景色")
    print("  2. 边框")
    print("  3. 圆角")
    print("  4. 内边距（含四边分别设置、嵌套 Padding）")
    print("  5. 子组件对齐")
    print("  6. 外边距 (margin)")
    print("  7. 固定尺寸")
    print("  8. 渐变背景 (gradient)")
    print("  9. 额外约束 (constraints)")
    print("  10. SizedBox（间距 / 包裹约束 / 单边固定）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
