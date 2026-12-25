#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ScrollView 单子滚动视口演示

演示内容：
1. 固定视口垂直滚动 - 长内容自动出现滚动条
2. 水平滚动 - 超宽内容横向滚动（Shift+滚轮）
3. 滚动条模式 - ALWAYS / AUTO / NEVER 对比
4. ScrollController - 程序化滚动与偏移监听
5. 双轴滚动 - scroll_direction="both"，两条滚动条贴同一视口
6. Window 保持不变 - 滚动完全由 ScrollView 负责
"""

from lyncui.core import Color, create_signal
from lyncui.ui import (
    Button,
    Center,
    Column,
    Container,
    Row,
    ScrollbarMode,
    ScrollController,
    ScrollDirection,
    ScrollView,
    SizedBox,
    Text,
    Window,
)

PALETTE = ["#409EFF", "#67C23A", "#E6A23C", "#F56C6C", "#909399", "#79BBFF", "#95D475"]


def _block(text, color, width=None, height=40):
    return Container(
        width=width,
        height=height,
        color=Color.from_hex(color),
        border_radius=4,
        child=Center(child=Text(text=text, font_size=12)),
    )


def _mode_demo(mode, title):
    return Column(
        children=[
            Text(text=title, font_size=12),
            SizedBox(height=6),
            Container(
                width=180,
                height=150,
                color=Color.from_hex("#F5F7FA"),
                border_radius=4,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=ScrollView(
                    padding=8,
                    scrollbar_mode=mode,
                    child=Column(
                        children=[_block(f"行 {i + 1}", PALETTE[i % len(PALETTE)], height=32) for i in range(10)],
                        spacing=6,
                    ),
                ),
            ),
        ],
        spacing=0,
    )


def create_demo_window():
    # ===== 4. ScrollController：程序化滚动 + 偏移监听 =====
    status, set_status = create_signal("offset = 0（尚未滚动）")
    controller = ScrollController()
    controller.on_scroll(lambda offset: set_status(f"ScrollController 收到 offset = {offset:.0f}"))

    # ===== 1. 页面内容：远超窗口高度的 Column =====
    long_rows = Column(
        children=[_block(f"页面内容第 {i + 1} 行", PALETTE[i % len(PALETTE)], height=36) for i in range(14)],
        spacing=6,
    )

    # ===== 2. 水平滚动：超宽 Row =====
    wide_cards = Row(
        children=[_block(f"卡片 {i + 1}", PALETTE[i % len(PALETTE)], width=120, height=80) for i in range(12)],
        spacing=10,
    )

    # ===== 5. 双轴滚动：同一个视口的右缘 + 底缘各一条滚动条 =====
    both_axes = Container(
        height=220,
        color=Color.from_hex("#F5F7FA"),
        border_radius=4,
        border_color=Color.from_hex("#DCDFE6"),
        border_width=1,
        child=ScrollView(
            scroll_direction=ScrollDirection.BOTH,
            scrollbar_mode=ScrollbarMode.ALWAYS,
            padding=8,
            child=Container(
                width=1100,
                height=420,
                color=Color.from_hex("#ECF5FF"),
                border_radius=4,
                child=Center(
                    child=Text(
                        text="宽 1100 x 高 420：滚轮纵向滚动，Shift+滚轮横向滚动；两条滚动条贴在同一个视口",
                        font_size=12,
                    )
                ),
            ),
        ),
    )

    content = Column(
        children=[
            Text(text="ScrollView 单子滚动视口", font_size=24, strong=True),
            SizedBox(height=6),
            Text(text="Window 不变：把页面内容交给 ScrollView，内容超长/超宽时自动滚动并显示滚动条", color="info", font_size=14),
            SizedBox(height=24),
            # 1. 固定视口垂直滚动
            Text(text="1  固定视口垂直滚动", font_size=18, strong=True),
            SizedBox(height=6),
            Text(text="300px 高的视口内放 14 行内容，滚动条常显，滚轮可滚动", color="info", font_size=12),
            SizedBox(height=12),
            Container(
                height=300,
                color=Color.from_hex("#F5F7FA"),
                border_radius=4,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=ScrollView(
                    padding=8,
                    scrollbar_mode=ScrollbarMode.ALWAYS,
                    child=long_rows,
                ),
            ),
            SizedBox(height=5),
            Text(text="整页内容同样在根 ScrollView 中，可继续向下滚动查看后续章节", color="info", font_size=12),
            SizedBox(height=28),
            # 2. 水平滚动
            Text(text="2  水平滚动（超宽内容）", font_size=18, strong=True),
            SizedBox(height=6),
            Text(text='scroll_direction="horizontal"：12 张卡片横向滚动；Shift+滚轮或拖动底部滚动条', color="info", font_size=12),
            SizedBox(height=12),
            Container(
                # 视口高度 = 上下 padding 16 + 卡片高度 80：横向滚动条覆盖在底部 padding 上，
                # 不再留下大块空白（Container 的显式高度会给 ScrollView 紧约束）
                height=96,
                color=Color.from_hex("#F5F7FA"),
                border_radius=4,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=ScrollView(
                    scroll_direction=ScrollDirection.HORIZONTAL,
                    scrollbar_mode=ScrollbarMode.ALWAYS,
                    padding=8,
                    child=wide_cards,
                ),
            ),
            SizedBox(height=28),
            # 3. 滚动条模式
            Text(text="3  滚动条模式（scrollbar_mode）", font_size=18, strong=True),
            SizedBox(height=6),
            Text(text="overlay 滚动条：覆盖在内容上，不挤占布局空间", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                children=[
                    _mode_demo(ScrollbarMode.ALWAYS, "ALWAYS 始终显示"),
                    SizedBox(width=16),
                    _mode_demo(ScrollbarMode.AUTO, "AUTO 滚动时显示"),
                    SizedBox(width=16),
                    _mode_demo(ScrollbarMode.NEVER, "NEVER 不显示"),
                ]
            ),
            SizedBox(height=28),
            # 4. ScrollController
            Text(text="4  ScrollController 程序化滚动", font_size=18, strong=True),
            SizedBox(height=6),
            Text(text="jump_to / scroll_to_start / scroll_to_end / on_scroll", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                children=[
                    Button(text="回顶部", size="small", on_click=lambda e: controller.jump_to(0)),
                    SizedBox(width=8),
                    Button(text="jump_to(300)", size="small", on_click=lambda e: controller.jump_to(300)),
                    SizedBox(width=8),
                    Button(text="滚到底部", size="small", on_click=lambda e: controller.scroll_to_end()),
                ]
            ),
            SizedBox(height=8),
            Text(text=status, color="info", font_size=12),
            SizedBox(height=28),
            # 5. 双轴滚动
            Text(text="5  双轴滚动（scroll_direction='both'）", font_size=18, strong=True),
            SizedBox(height=6),
            Text(text="两条滚动条贴同一个视口的右缘/底缘，右下角自动让位不重叠", color="info", font_size=12),
            SizedBox(height=12),
            both_axes,
            SizedBox(height=28),
            # 6. 说明
            Text(text="6  说明", font_size=18, strong=True),
            SizedBox(height=6),
            Container(
                padding=14,
                color=Color.from_hex("#F5F7FA"),
                border_radius=4,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Text(text="• 视口填满父约束的有限轴；主轴无界时收缩为内容尺寸", font_size=12),
                        SizedBox(height=4),
                        Text(text="• 子组件主轴收到无界约束，交叉轴仍受视口限制", font_size=12),
                        SizedBox(height=4),
                        Text(text="• 滚动偏移直接写入子组件 offset，命中/绘制同步裁剪到视口", font_size=12),
                        SizedBox(height=4),
                        Text(text="• 滚动条为 overlay，不参与布局空间分配", font_size=12),
                        SizedBox(height=4),
                        Text(text="• both 模式下两条滚动条对齐同一视口，右下角互相让位", font_size=12),
                        SizedBox(height=4),
                        Text(text="• 水平滚动支持 Shift+滚轮（垂直滚轮取反为水平增量）", font_size=12),
                        SizedBox(height=4),
                        Text(text="• 需要局部滚动时，用 SizedBox/Container 给 ScrollView 一个有界尺寸", font_size=12),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=20),
        ],
        spacing=10,
    )

    # Window 不变：ScrollView 作为根内容，滚动完全由组件自身处理
    return Window(
        title="ScrollView 单子滚动视口演示",
        width=900,
        height=760,
        children=[
            ScrollView(
                padding=20,
                controller=controller,
                scrollbar_mode=ScrollbarMode.ALWAYS,
                child=content,
            )
        ],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("ScrollView 单子滚动视口演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 固定视口垂直滚动")
    print("  2. 水平滚动（超宽内容，Shift+滚轮）")
    print("  3. 滚动条模式 ALWAYS / AUTO / NEVER")
    print("  4. ScrollController 程序化滚动")
    print("  5. 双轴滚动（scroll_direction='both'）")
    print("  6. 使用说明")
    print()
    print("=" * 70)
    create_demo_window().run()
