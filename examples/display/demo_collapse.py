#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Collapse 折叠面板组件完整功能演示
展示基础折叠、手风琴模式、禁用面板、自定义展开图标等效果
"""

from lyncui.ui import Collapse, CollapseItem, Column, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Collapse 折叠面板组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础折叠、手风琴模式、禁用面板、自定义展开图标等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础折叠面板", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="多个面板可同时展开", color="info", font_size=12),
            SizedBox(height=15),
            Collapse(
                items=[
                    CollapseItem("面板标题 1", "p1", children=Text(text="这是面板 1 的内容区域")),
                    CollapseItem("面板标题 2", "p2", children=Text(text="这是面板 2 的内容区域")),
                    CollapseItem("面板标题 3", "p3", children=Text(text="这是面板 3 的内容区域")),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  手风琴模式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="accordion=True 同时只展开一个面板", color="info", font_size=12),
            SizedBox(height=15),
            Collapse(
                items=[
                    CollapseItem("步骤 1", "s1", children=Text(text="第一步的内容说明")),
                    CollapseItem("步骤 2", "s2", children=Text(text="第二步的内容说明")),
                    CollapseItem("步骤 3", "s3", children=Text(text="第三步的内容说明")),
                ],
                accordion=True,
            ),
            SizedBox(height=30),
            Text(text="3  禁用面板", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用指定面板", color="info", font_size=12),
            SizedBox(height=15),
            Collapse(
                items=[
                    CollapseItem("可用面板", "d1", children=Text(text="这个面板可以正常展开")),
                    CollapseItem("禁用面板", "d2", children=Text(text="这个面板不可用"), disabled=True),
                    CollapseItem("另一个可用面板", "d3", children=Text(text="这个面板也可以正常展开")),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  自定义展开图标（expand_icon）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="expand_icon 接收回调 fn(expanded) -> 组件，替换默认箭头", color="info", font_size=12),
            SizedBox(height=15),
            Collapse(
                active_key=["a"],
                expand_icon=lambda expanded: Text(text="-" if expanded else "+", color="primary"),
                items=[
                    CollapseItem("自定义展开图标", "a", children=Text(text="当前是展开状态")),
                    CollapseItem("第二个面板", "b", children=Text(text="面板内容")),
                ],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Collapse 折叠面板组件完整演示",
        width=800,
        height=700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Collapse 折叠面板组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础折叠面板 - 多面板同时展开")
    print("  2. 手风琴模式 - 同时只展开一个")
    print("  3. 禁用面板 - 不可操作的面板")
    print("  4. 自定义展开图标 - expand_icon 回调")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
