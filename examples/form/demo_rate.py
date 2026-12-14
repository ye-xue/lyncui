#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Rate 评分组件完整功能演示
展示基础评分、半星、只读、自定义数量等效果
"""

from tiny_gui.ui import Column, ComponentSize, Icon, ListView, Rate, SizedBox, Text, Window
from tiny_gui.ui.display.icons import Heart


def create_demo_window():
    content = Column(
        children=[
            Text(text="Rate 评分组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础评分、半星、只读、自定义数量等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础评分", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击星标进行评分", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="评分：3 星"),
                    Rate(value=3),
                    SizedBox(height=15),
                    Text(text="评分：4 星"),
                    Rate(value=4),
                    SizedBox(height=15),
                    Text(text="评分：0 星（未评分）"),
                    Rate(value=0),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="2  半星评分", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="allow_half=True 支持半星选择", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="评分：3.5 星"),
                    Rate(value=3.5, allow_half=True),
                    SizedBox(height=15),
                    Text(text="评分：2.5 星"),
                    Rate(value=2.5, allow_half=True),
                    SizedBox(height=15),
                    Text(text="评分：4.5 星"),
                    Rate(value=4.5, allow_half=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  只读模式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="read_only=True 仅展示不可修改", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="用户评分：4 星"),
                    Rate(value=4, read_only=True),
                    SizedBox(height=15),
                    Text(text="默认评分：3 星"),
                    Rate(value=3, read_only=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  自定义最大分值", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 max 控制星星数量", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="count=10，评分 7"),
                    Rate(value=7, count=10),
                    SizedBox(height=15),
                    Text(text="count=7，评分 5"),
                    Rate(value=5, count=7),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（rate_star_size/rate_gap）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small (size=small)"),
                    Rate(value=3, size="small"),
                    SizedBox(height=15),
                    Text(text="Medium（默认档）"),
                    Rate(value=3),
                    SizedBox(height=15),
                    Text(text="Large (size=large)"),
                    Rate(value=3, size=ComponentSize.LARGE),
                    SizedBox(height=15),
                    Text(text="Large + star_size=32（具体值覆盖）"),
                    Rate(value=3, size="large", star_size=32),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 仅禁用交互，星色保留（对齐 antd），分值仍清晰可辨", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="禁用评分：3 星"),
                    Rate(value=3, disabled=True),
                    SizedBox(height=15),
                    Text(text="禁用半星评分：2.5 星"),
                    Rate(value=2.5, allow_half=True, disabled=True),
                    SizedBox(height=15),
                    Text(text="禁用 + 只读：4 星"),
                    Rate(value=4, read_only=True, disabled=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="7  自定义图标（antd character 语义）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="character 接受字符或未挂载组件模板（Icon / Svg）；图标颜色与尺寸由 Rate 接管",
                color="info",
                font_size=12,
            ),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Icon 文本图标：♥"),
                    Rate(value=3, character=Icon(text="♥")),
                    SizedBox(height=15),
                    Text(text="Icon 库图标：Heart()，半星"),
                    Rate(value=3.5, allow_half=True, character=Heart()),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Rate 评分组件完整演示",
        width=800,
        height=1000,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Rate 评分组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础评分 - 点击星标")
    print("  2. 半星评分")
    print("  3. 只读模式")
    print("  4. 自定义最大分值")
    print("  5. 不同尺寸")
    print("  6. 禁用状态 - 不可交互（星色保留分值对比）")
    print("  7. 自定义图标 - character 传 Icon / 内置图标组件")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
