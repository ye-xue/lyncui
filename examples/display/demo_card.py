#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Card 卡片组件完整功能演示
展示标题、副标题、外观变体、自定义内容等效果
"""

from lyncui.core import Color
from lyncui.ui import Button, Card, Column, Container, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Card 卡片组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示标题、副标题、外观变体、自定义内容等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础卡片", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="带标题和内容的简单卡片", color="info", font_size=12),
            SizedBox(height=15),
            Card(
                title="基础卡片",
                child=Text(text="这是卡片内容区域，可以放置任意组件"),
            ),
            SizedBox(height=30),
            Text(text="2  带副标题的卡片", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 subtitle 添加副标题", color="info", font_size=12),
            SizedBox(height=15),
            Card(
                title="用户信息",
                subtitle="基本信息",
                child=Column(
                    children=[
                        Text(text="姓名：张三"),
                        Text(text="年龄：25"),
                        Text(text="职业：工程师"),
                    ],
                    spacing=5,
                ),
            ),
            SizedBox(height=30),
            Text(text="3  卡片外观（variant）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="variant=outlined 画边框（默认）/ borderless 不画边框", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Card(
                        title="outlined",
                        child=Text(text="带边框的卡片"),
                    ),
                    SizedBox(width=20),
                    Card(
                        title="borderless",
                        variant="borderless",
                        child=Text(text="无边框的卡片"),
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  卡片内容区域", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="卡片中可以放置任意组件", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Card(
                        title="操作卡片",
                        child=Column(
                            children=[
                                Text(text="确认执行此操作吗？"),
                                SizedBox(height=15),
                                Row(
                                    children=[
                                        Button(type='default', variant='filled', text="取消"),
                                        SizedBox(width=10),
                                        Button(text="确认", type="primary"),
                                    ]
                                ),
                            ],
                            spacing=0,
                        ),
                    ),
                    SizedBox(width=20),
                    Card(
                        title="统计卡片",
                        child=Column(
                            children=[
                                Text(text="今日访问", color="info", font_size=12),
                                SizedBox(height=5),
                                Text(text="1,234", font_size=24, strong=True, color="primary"),
                                SizedBox(height=5),
                                Text(text="较昨日增长 12%", type="success", font_size=12),
                            ],
                            spacing=0,
                        ),
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  封面 / extra / actions / hoverable / loading", font_size=18, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Container(
                        width=360,
                        child=Card(
                            cover=Container(
                                height=80,
                                color=Color.from_hex("#E6F4FF"),
                                alignment="center",
                                child=Text(text="封面区域", color="primary", strong=True),
                            ),
                            title="完整卡片",
                            subtitle="cover + extra + actions",
                            extra=Button(text="更多", size="small", variant="text"),
                            children=[Text(text="卡片内容第一行"), Text(text="卡片内容第二行", color="info", font_size=12)],
                            actions=[Button(text="编辑", variant="text", size="small"), Button(text="删除", variant="text", size="small")],
                        ),
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Card(
                                title="悬停高亮",
                                child=Text(text="hoverable=True"),
                                hoverable=True,
                            ),
                            SizedBox(height=16),
                            Card(
                                title="加载中",
                                child=Text(text="loading=True 显示遮罩"),
                                loading=True,
                            ),
                        ],
                        spacing=0,
                    ),
                ]
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Card 卡片组件完整演示",
        width=800,
        height=700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Card 卡片组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础卡片 - 标题和内容")
    print("  2. 带副标题的卡片 - subtitle")
    print("  3. 卡片外观 - variant=outlined / borderless")
    print("  4. 卡片内容区域 - 放置任意组件")
    print("  5. 封面 / extra / actions / hoverable / loading")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
