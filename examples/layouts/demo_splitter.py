#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Splitter 分割面板组件演示
展示水平 / 垂直分割、像素 / 百分比初始尺寸、min_size / max_size、
拖拽调整、折叠箭头（常显 / 悬停 / 隐藏三种模式）、嵌套 Splitter 与尺寸回调。
"""

from lyncui.core import Color, create_signal
from lyncui.ui import (
    Column,
    Container,
    Expanded,
    Splitter,
    SplitterPanel,
    Text,
    Window,
)


def _section(title: str, lines, bg: str) -> Container:
    return Container(
        color=Color.from_hex(bg),
        padding=14,
        child=Column(
            cross_axis_align="start",
            spacing=6,
            children=[Text(text=title, strong=True, font_size=16)]
            + [Text(text=line, color="info", font_size=12) for line in lines],
        ),
    )


def create_demo_window():
    status, set_status = create_signal("拖拽分割条调整面板尺寸；悬停分割条可显示折叠按钮")

    def on_outer_resize(sizes):
        set_status("外层尺寸: " + ", ".join(f"{round(size)}px" for size in sizes))

    def on_inner_resize(sizes):
        set_status("内层尺寸: " + ", ".join(f"{round(size)}px" for size in sizes))

    left_panel = SplitterPanel(
        child=_section(
            "资源管理器",
            ["左栏可拖拽调整宽度", "折叠按钮常显（show_collapsible_icon=True）", "折叠时忽略 min_size"],
            "#FAFAFA",
        ),
        default_size=220,
        min=160,
        max=340,
        collapsible=True,
        show_collapsible_icon=True,
    )

    console_panel = SplitterPanel(
        child=_section(
            "控制台",
            ["垂直分割条上下拖拽", "折叠按钮悬停显示（默认 auto）", "初始尺寸 160px"],
            "#F0F5FF",
        ),
        default_size=160,
        min=80,
        max=280,
        collapsible=True,
    )

    inner_splitter = Splitter(
        orientation="vertical",
        children=[
            SplitterPanel(
                child=_section(
                    "编辑区",
                    ["中间列由内层垂直 Splitter 组成", "上方编辑区自动占据剩余空间"],
                    "#FFFFFF",
                ),
            ),
            console_panel,
        ],
        on_resize=on_inner_resize,
    )

    right_panel = SplitterPanel(
        child=_section(
            "属性",
            ["右侧面板初始 230px", "max=360，最小 180px", "折叠按钮默认悬停显示"],
            "#FAFAFA",
        ),
        default_size=230,
        min=180,
        max=360,
        collapsible=True,
    )

    outer_splitter = Splitter(
        children=[
            left_panel,
            SplitterPanel(child=inner_splitter, collapsible=True),
            right_panel,
        ],
        on_resize=on_outer_resize,
        on_collapse=lambda collapsed, sizes: set_status(
            "折叠状态: " + ", ".join("折叠" if flag else "展开" for flag in collapsed)
        ),
    )

    header = Container(
        color=Color.from_hex("#F5F5F5"),
        padding=(14, 10, 14, 10),
        child=Column(
            cross_axis_align="start",
            spacing=3,
            children=[
                Text(text="Splitter 分割面板演示", font_size=20, strong=True),
                Text(text=status, color="info", font_size=12),
            ],
        ),
    )

    root = Column(
        cross_axis_align="stretch",
        spacing=0,
        children=[
            header,
            Expanded(child=outer_splitter),
        ],
    )

    return Window(
        title="Splitter 分割面板演示",
        width=1000,
        height=680,
        children=[root],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("Splitter 分割面板演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 水平 Splitter：左栏 / 编辑区 / 右栏")
    print("  2. 垂直 Splitter：编辑区 / 控制台（嵌套）")
    print("  3. 拖拽分割条调整尺寸，状态栏实时显示像素尺寸")
    print("  4. 分割条折叠按钮：常显 / 悬停显示 / 隐藏（show_collapsible_icon）")
    print("  5. 多个折叠面板相邻时，按钮可正确展开对应面板")
    print("  6. default_size / min_size / max_size 约束")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
