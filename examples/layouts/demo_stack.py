#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Stack + Positioned 堆叠布局示例

演示内容：
1. 基础堆叠 - 多个子组件重叠放置
2. Positioned 精确定位 - top/left/right/bottom
3. 对齐方式 - 9种对齐模式
4. 裁剪行为 - clip_behavior 控制溢出裁剪
"""

from tiny_gui.core import Color
from tiny_gui.ui import Button, Column, Container, ListView, Positioned, Row, SizedBox, Stack, Text, Window
from tiny_gui.ui.enums import StackFit


def create_demo_window():
    content = Column(
        children=[
            Text(text="Stack + Positioned 堆叠布局演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="Z 轴堆叠子组件，精确控制每个组件的位置", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础堆叠 - 多个子组件叠放", font_size=18, strong=True),
            SizedBox(height=10),
            Stack(
                children=[
                    Container(width=200, height=200, color=Color.from_hex("#409EFF"), border_radius=8),
                    Container(width=150, height=150, color=Color.from_hex("#67C23A"), border_radius=8),
                    Container(width=100, height=100, color=Color.from_hex("#E6A23C"), border_radius=8),
                ],
                alignment="center",
            ),
            SizedBox(height=10),
            Text(text="三个彩色方块依次叠加，后添加的在上层", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="2  Positioned 精确定位", font_size=18, strong=True),
            SizedBox(height=10),
            Stack(
                children=[
                    Container(
                        width=300, height=200, color=Color.from_hex("#F0F0F0"), border_radius=8, border_color=Color.from_hex("#DCDFE6"), border_width=1
                    ),
                    Positioned(
                        child=Container(width=60, height=60, color=Color.from_hex("#409EFF"), border_radius=4),
                        top=10,
                        left=10,
                    ),
                    Positioned(
                        child=Container(width=60, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
                        top=10,
                        right=10,
                    ),
                    Positioned(
                        child=Container(width=60, height=60, color=Color.from_hex("#E6A23C"), border_radius=4),
                        bottom=10,
                        left=10,
                    ),
                    Positioned(
                        child=Container(width=60, height=60, color=Color.from_hex("#F56C6C"), border_radius=4),
                        bottom=10,
                        right=10,
                    ),
                    Positioned(
                        child=Container(
                            width=80,
                            height=40,
                            color=Color.from_hex("#909399"),
                            border_radius=4,
                            child=Text(text="居中", font_size=14, color="primary"),
                        ),
                        top=80,
                        left=110,
                    ),
                ],
                alignment="top_left",
            ),
            SizedBox(height=10),
            Text(text="Positioned 通过 top/left/right/bottom 精确控制每个角的位置", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="3  对齐方式演示", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="9 种对齐方式控制非定位子组件的排列", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            _make_alignment_demo("top_left"),
                            SizedBox(width=10),
                            _make_alignment_demo("top_center"),
                            SizedBox(width=10),
                            _make_alignment_demo("top_right"),
                        ],
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            _make_alignment_demo("center_left"),
                            SizedBox(width=10),
                            _make_alignment_demo("center"),
                            SizedBox(width=10),
                            _make_alignment_demo("center_right"),
                        ],
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            _make_alignment_demo("bottom_left"),
                            SizedBox(width=10),
                            _make_alignment_demo("bottom_center"),
                            SizedBox(width=10),
                            _make_alignment_demo("bottom_right"),
                        ],
                    ),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Text(text="4  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="徽标（Badge）效果 - 右上角小红点", color="info", font_size=12),
            SizedBox(height=15),
            Stack(
                children=[
                    Button(text="消息", type="primary"),
                    Positioned(
                        child=Container(width=16, height=16, color=Color.from_hex("#F56C6C"), border_radius=8),
                        top=-4,
                        right=-4,
                    ),
                ],
                alignment="center",
            ),
            SizedBox(height=20),
            Text(text="自定义 Tooltip 效果", color="info", font_size=12),
            SizedBox(height=15),
            Stack(
                children=[
                    Button(color='success', variant='solid', text="Hover 我"),
                    Positioned(
                        child=Container(
                            padding=8,
                            color=Color.from_hex("#303133"),
                            border_radius=4,
                            child=Text(text="Tooltip 提示文字", font_size=12, color="primary"),
                        ),
                        top=-40,
                        left=10,
                    ),
                ],
                alignment="center",
            ),
            SizedBox(height=30),
            # ===== 5. fit 参数 =====
            Text(text="5  fit 尺寸策略", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="fit 控制非定位子组件的尺寸约束方式", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="StackFit.LOOSE（默认）", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=120,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Stack(
                                    children=[
                                        Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                    ],
                                    fit=StackFit.LOOSE,
                                    alignment="center",
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="子组件保持自身尺寸", color="info", font_size=12),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="StackFit.EXPAND", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=200,
                                height=120,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Stack(
                                    children=[
                                        Container(color=Color.from_hex("#67C23A"), border_radius=4),
                                    ],
                                    fit=StackFit.EXPAND,
                                    alignment="center",
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="子组件强制填满 Stack", color="info", font_size=12),
                        ],
                        spacing=0,
                    ),
                ],
            ),
            SizedBox(height=30),
            # ===== 6. clip_content 裁剪行为 =====
            Text(text="6  clip_content 裁剪行为（默认不裁，需要时再裁）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="clip_content=True 时裁剪超出 Stack 边界的子组件；默认 False 不裁剪", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="clip_content=False（默认）", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=150,
                                height=80,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Stack(
                                    children=[
                                        Positioned(
                                            child=Container(width=80, height=80, color=Color.from_hex("#409EFF"), border_radius=4),
                                            top=0,
                                            left=100,
                                        ),
                                    ],
                                    clip_content=False,
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="超出部分可见", color="info", font_size=12),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="clip_content=True", font_size=12),
                            SizedBox(height=5),
                            Container(
                                width=150,
                                height=80,
                                color=Color.from_hex("#F0F0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                                child=Stack(
                                    children=[
                                        Positioned(
                                            child=Container(width=80, height=80, color=Color.from_hex("#67C23A"), border_radius=4),
                                            top=0,
                                            left=100,
                                        ),
                                    ],
                                    clip_content=True,
                                ),
                            ),
                            SizedBox(height=5),
                            Text(text="超出部分被裁剪", color="info", font_size=12),
                        ],
                        spacing=0,
                    ),
                ],
            ),
            SizedBox(height=30),
            # ===== 7. Positioned width/height =====
            Text(text="7  Positioned 固定尺寸", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Positioned 的 width/height 参数可强制指定子组件尺寸", color="info", font_size=12),
            SizedBox(height=15),
            Stack(
                children=[
                    Container(
                        width=300, height=150, color=Color.from_hex("#F0F0F0"), border_radius=8, border_color=Color.from_hex("#DCDFE6"), border_width=1
                    ),
                    Positioned(
                        child=Container(
                            color=Color.from_hex("#409EFF"),
                            border_radius=4,
                            child=Text(text="w=100 h=40", font_size=12, color="primary"),
                        ),
                        top=10,
                        left=10,
                        width=100,
                        height=40,
                    ),
                    Positioned(
                        child=Container(
                            color=Color.from_hex("#67C23A"),
                            border_radius=4,
                            child=Text(text="w=150 h=50", font_size=12, color="primary"),
                        ),
                        top=60,
                        left=80,
                        width=150,
                        height=50,
                    ),
                    Positioned(
                        child=Container(
                            color=Color.from_hex("#E6A23C"), border_radius=4, child=Text(text="w=80 h=30", font_size=12, color="primary")
                        ),
                        bottom=10,
                        right=10,
                        width=80,
                        height=30,
                    ),
                ],
            ),
        ],
        spacing=0,
    )

    window = Window(
        title="Stack + Positioned 堆叠布局演示",
        width=800,
        height=1100,
        children=[ListView(padding=20, child=content)],
    )
    return window


def _make_alignment_demo(alignment: str):
    return Stack(
        children=[
            Container(width=120, height=80, color=Color.from_hex("#ECF5FF"), border_color=Color.from_hex("#DCDFE6"), border_width=1, border_radius=4),
            Container(width=30, height=20, color=Color.from_hex("#409EFF"), border_radius=2),
        ],
        alignment=alignment,
    )


if __name__ == "__main__":
    print("=" * 60)
    print("Stack + Positioned 堆叠布局演示")
    print("=" * 60)
    print()
    print("  1. 基础堆叠 - Z 轴叠放")
    print("  2. Positioned 精确定位")
    print("  3. 9 种对齐方式")
    print("  4. 实际应用场景（徽标、Tooltip）")
    print("  5. fit 尺寸策略 (LOOSE / EXPAND)")
    print("  6. clip_content 裁剪行为")
    print("  7. Positioned 固定尺寸 (width/height)")
    print()
    print("=" * 60)

    window = create_demo_window()
    window.run()
