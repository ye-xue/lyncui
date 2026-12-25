#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Tag 标签组件完整功能演示
展示预设颜色、外观变体、尺寸、可关闭与组合场景
"""

from lyncui.core import Color
from lyncui.ui import CheckableTag, Column, ComponentSize, ListView, Row, SizedBox, Tag, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Tag 标签组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示预设颜色、外观变体、尺寸、可关闭与组合场景", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础标签颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="六种预设颜色（通过 color 参数）：default / primary / success / warning / danger / info", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Tag(text="Default", color=None),
                    SizedBox(width=10),
                    Tag(text="Primary", color="primary"),
                    SizedBox(width=10),
                    Tag(text="Success", color="success"),
                    SizedBox(width=10),
                    Tag(text="Warning", color="warning"),
                    SizedBox(width=10),
                    Tag(text="Danger", color="danger"),
                    SizedBox(width=10),
                    Tag(text="Info", color="info"),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  外观变体（variant）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="TagVariant 三种外观：filled（默认）/ outlined / solid", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Tag(text="Filled", color="primary", variant="filled"),
                    SizedBox(width=10),
                    Tag(text="Outlined", color="primary", variant="outlined"),
                    SizedBox(width=10),
                    Tag(text="Solid", color="primary", variant="solid"),
                    SizedBox(width=10),
                    Tag(text="Filled", color="danger", variant="filled"),
                    SizedBox(width=10),
                    Tag(text="Outlined", color="danger", variant="outlined"),
                    SizedBox(width=10),
                    Tag(text="Solid", color="danger", variant="solid"),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  可勾选标签（CheckableTag）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="checkable / checked 实现复选标签，点击切换选中态并触发 on_change", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    CheckableTag(text="React", checked=True),
                    SizedBox(width=10),
                    CheckableTag(text="Vue"),
                    SizedBox(width=10),
                    CheckableTag(text="Angular"),
                    SizedBox(width=10),
                    CheckableTag(text="Svelte", on_change=lambda checked: print(f"勾选: {checked}")),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  自定义颜色（Color / 十六进制）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="color 参数也接受 Color 对象或十六进制字符串", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Tag(text="#FF5500", color=Color.from_hex("#FF5500")),
                    SizedBox(width=10),
                    Tag(text="#2DB7F5", color=Color.from_hex("#2DB7F5")),
                    SizedBox(width=10),
                    Tag(text="#87D068", color=Color.from_hex("#87D068")),
                    SizedBox(width=10),
                    Tag(text="#108EE9", color=Color.from_hex("#108EE9")),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（tag_height/font_size/padding_x），medium 为默认档；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Tag(text="Small", color="primary", size="small"),
                    SizedBox(width=10),
                    Tag(text="Medium", color="primary"),
                    SizedBox(width=10),
                    Tag(text="Large", color="primary", size=ComponentSize.LARGE),
                    SizedBox(width=10),
                    # 具体值优先于 size 档位（§17）：档位 large 的字号 + 覆盖高度
                    Tag(text="Large + height=32", color="primary", size="large", height=32),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  可关闭标签", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="closable=True 显示关闭按钮", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Tag(text="可关闭", color="primary", closable=True),
                    SizedBox(width=10),
                    Tag(text="可关闭", color="success", closable=True),
                    SizedBox(width=10),
                    Tag(text="可关闭", color="warning", closable=True),
                    SizedBox(width=10),
                    Tag(text="可关闭", color="danger", closable=True),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  标签组合场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="常见使用场景", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="文章标签：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Tag(text="Python", color="primary"),
                            SizedBox(width=6),
                            Tag(text="GUI", color="success"),
                            SizedBox(width=6),
                            Tag(text="教程", color="warning"),
                            SizedBox(width=6),
                            Tag(text="开源", color="info"),
                        ]
                    ),
                    SizedBox(height=15),
                    Text(text="状态标签：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Tag(text="进行中", color="primary"),
                            SizedBox(width=6),
                            Tag(text="已完成", color="success"),
                            SizedBox(width=6),
                            Tag(text="待审核", color="warning"),
                            SizedBox(width=6),
                            Tag(text="已拒绝", color="danger"),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Tag 标签组件完整演示",
        width=800,
        height=950,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Tag 标签组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础标签颜色 - 六种预设语义颜色")
    print("  2. 外观变体 - filled / outlined / solid")
    print("  3. 可勾选标签 - CheckableTag")
    print("  4. 自定义颜色 - Color / 十六进制")
    print("  5. 不同尺寸 - Small/Medium/Large")
    print("  6. 可关闭标签")
    print("  7. 标签组合场景")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
