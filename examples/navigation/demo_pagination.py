#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Pagination 分页器组件完整功能演示
展示页码导航、上一页/下一页、每页条数等效果
"""

from lyncui.ui import Column, ComponentSize, ListView, Pagination, Row, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Pagination 分页器组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示页码导航、上一页/下一页、总条数等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础分页", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="简单分页导航", color="info", font_size=12),
            SizedBox(height=15),
            Pagination(total=100, page_size=10),
            SizedBox(height=30),
            Text(text="2  大量数据分页", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="总条数较多时显示页码省略", color="info", font_size=12),
            SizedBox(height=15),
            Pagination(total=500, page_size=10),
            SizedBox(height=30),
            Text(text="3  当前页码高亮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 current 设置当前页", color="info", font_size=12),
            SizedBox(height=15),
            Pagination(total=200, page_size=20, current=5),
            SizedBox(height=30),
            Text(text="4  不显示总条数", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_total=None 隐藏总条数", color="info", font_size=12),
            SizedBox(height=15),
            Pagination(total=150, page_size=10, show_total=None),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（pagination_item_size/font_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small (size=small)"),
                    SizedBox(height=8),
                    Pagination(total=100, page_size=10, size="small"),
                    SizedBox(height=15),
                    Text(text="Medium（默认档）"),
                    SizedBox(height=8),
                    Pagination(total=100, page_size=10),
                    SizedBox(height=15),
                    Text(text="Large (size=large)"),
                    SizedBox(height=8),
                    Pagination(total=100, page_size=10, size=ComponentSize.LARGE),
                    SizedBox(height=15),
                    Text(text="Large + btn_size=36（具体值覆盖）"),
                    SizedBox(height=8),
                    Pagination(total=100, page_size=10, size="large", btn_size=36),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  每页条数 + 快速跳页", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_size_changer 切换每页条数；quick_jumper 输入页码回车跳转", color="info", font_size=12),
            SizedBox(height=15),
            Pagination(
                total=200,
                page_size=10,
                show_size_changer=True,
                quick_jumper=True,
                on_change=lambda page, size: print(f"分页: page={page}, size={size}"),
            ),
            SizedBox(height=30),
            Text(text="7  简洁模式 / 禁用", font_size=18, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Pagination(total=100, page_size=10, current=2, simple=True),
                    SizedBox(width=24),
                    Pagination(total=100, page_size=10, disabled=True),
                ]
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Pagination 分页器组件完整演示",
        width=800,
        height=850,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Pagination 分页器组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础分页")
    print("  2. 大量数据分页（页码省略）")
    print("  3. 当前页码高亮")
    print("  4. 不显示总条数")
    print("  5. 不同尺寸")
    print("  6. 每页条数 + 快速跳页 - show_size_changer / quick_jumper")
    print("  7. 简洁模式 / 禁用 - simple / disabled")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
