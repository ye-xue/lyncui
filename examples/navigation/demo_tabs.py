#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Tabs 选项卡组件完整功能演示
展示多个标签页切换、禁用标签、自定义大小等效果
"""

from lyncui.ui import Button, Column, ComponentSize, Container, ListView, Row, SizedBox, TabItem, Tabs, Text, Window
from lyncui.ui.display.icons import Search, Setting


def create_demo_window():
    content = Column(
        children=[
            Text(text="Tabs 选项卡组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示多个标签页切换、禁用标签、自定义大小等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础选项卡", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击标签切换内容", color="info", font_size=12),
            SizedBox(height=15),
            Tabs(
                items=[
                    TabItem("首页", "首页", children=Text(text="首页内容区域")),
                    TabItem("设置", "设置", children=Text(text="设置内容区域")),
                    TabItem("关于", "关于", children=Text(text="关于内容区域")),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  丰富内容选项卡", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="标签页内容可以是任意组件", color="info", font_size=12),
            SizedBox(height=15),
            Tabs(
                items=[
                    TabItem(
                        "个人信息",
                        "个人信息",
                        children=Column(
                            children=[
                                Text(text="姓名：张三"),
                                Text(text="年龄：25"),
                                Text(text="邮箱：zhangsan@example.com"),
                            ],
                            spacing=5,
                        ),
                    ),
                    TabItem(
                        "统计信息",
                        "统计信息",
                        children=Column(
                            children=[
                                Text(text="访问量：1,234"),
                                Text(text="下载量：567"),
                                Text(text="活跃度：89%"),
                            ],
                            spacing=5,
                        ),
                    ),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  禁用标签", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用标签点击", color="info", font_size=12),
            SizedBox(height=15),
            Tabs(
                items=[
                    TabItem("可用标签", "可用标签", children=Text(text="这个标签可用")),
                    TabItem("禁用标签", "禁用标签", children=Text(text="这个标签不可用"), disabled=True),
                    TabItem("另一个可用", "另一个可用", children=Text(text="这个标签也可用")),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（tabs_tab_height/font_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small (size=small)"),
                    SizedBox(height=8),
                    Tabs(
                        items=[
                            TabItem("标签 A", "标签 A", children=Text(text="内容 A")),
                            TabItem("标签 B", "标签 B", children=Text(text="内容 B")),
                            TabItem("标签 C", "标签 C", children=Text(text="内容 C")),
                        ],
                        size="small",
                    ),
                    SizedBox(height=15),
                    Text(text="Medium（默认档）"),
                    SizedBox(height=8),
                    Tabs(
                        items=[
                            TabItem("标签 A", "标签 A", children=Text(text="内容 A")),
                            TabItem("标签 B", "标签 B", children=Text(text="内容 B")),
                            TabItem("标签 C", "标签 C", children=Text(text="内容 C")),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="Large (size=large)"),
                    SizedBox(height=8),
                    Tabs(
                        items=[
                            TabItem("标签 A", "标签 A", children=Text(text="内容 A")),
                            TabItem("标签 B", "标签 B", children=Text(text="内容 B")),
                            TabItem("标签 C", "标签 C", children=Text(text="内容 C")),
                        ],
                        size=ComponentSize.LARGE,
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  可关闭标签（TabItem.closable / on_edit）", font_size=18, strong=True),
            SizedBox(height=10),
            Tabs(
                items=[
                    TabItem("one", "标签一", children=Text(text="标签一内容"), closable=True),
                    TabItem("two", "标签二", children=Text(text="标签二内容"), closable=True),
                    TabItem("three", "标签三（不可关闭）", children=Text(text="标签三内容")),
                ],
                on_edit=lambda key, action: print(f"编辑标签: {action} / {key}"),
            ),
            SizedBox(height=30),
            Text(text="6  图标 + 卡片式（TabItem.icon / type=card / tab_bar_extra_content）", font_size=18, strong=True),
            SizedBox(height=10),
            Tabs(
                type="card",
                items=[
                    TabItem("search", "搜索", children=Text(text="搜索内容"), icon=Search(size=14)),
                    TabItem("settings", "设置", children=Text(text="设置内容"), icon=Setting(size=14)),
                ],
                tab_bar_extra_content=Row(
                    children=[
                        Button(text="操作", size="small", variant="text"),
                    ]
                ),
            ),
            SizedBox(height=30),
            Text(text="7  竖向标签（tab_position=left / right / bottom）", font_size=18, strong=True),
            SizedBox(height=10),
            Container(
                height=180,
                child=Tabs(
                    tab_position="left",
                    items=[
                        TabItem("a", "左侧 A", children=Text(text="左侧内容 A")),
                        TabItem("b", "左侧 B", children=Text(text="左侧内容 B")),
                    ],
                ),
            ),
            SizedBox(height=10),
            Container(
                height=180,
                child=Tabs(
                    tab_position="right",
                    items=[
                        TabItem("a", "右侧 A", children=Text(text="右侧内容 A")),
                        TabItem("b", "右侧 B", children=Text(text="右侧内容 B")),
                    ],
                ),
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Tabs 选项卡组件完整演示",
        width=800,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Tabs 选项卡组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础选项卡")
    print("  2. 丰富内容选项卡")
    print("  3. 禁用标签")
    print("  4. 不同尺寸")
    print("  5. 可关闭标签 - TabItem.closable / on_edit")
    print("  6. 图标 + 卡片式 + tab_bar_extra_content")
    print("  7. 竖向标签 - tab_position=left / right / bottom")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
