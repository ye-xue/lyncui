#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Alert 警告横幅组件完整功能演示
展示成功/警告/危险/信息四种类型、标题描述、可关闭等效果
"""

from lyncui.ui import Alert, Button, Column, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Alert 警告横幅组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示成功/警告/危险/信息四种类型", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础警告", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="四种预设类型的警告横幅", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Alert(title="成功提示", description="操作已成功完成", type="success"),
                    Alert(title="警告提示", description="请注意此项操作的风险", type="warning"),
                    Alert(title="错误提示", description="操作执行失败，请重试", type="error"),
                    Alert(title="信息提示", description="这是一条信息说明", type="info"),
                ],
                spacing=20,
            ),
            SizedBox(height=30),
            Text(text="2  可关闭的警告", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="closable=True 显示关闭按钮", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Alert(
                        title="可关闭的成功提示", description="点击右侧 × 关闭", type="success", closable=True
                    ),
                    Alert(
                        title="可关闭的警告提示", description="点击右侧 × 关闭", type="warning", closable=True
                    ),
                    Alert(
                        title="可关闭的错误提示", description="点击右侧 × 关闭", type="error", closable=True
                    ),
                ],
                spacing=20,
            ),
            SizedBox(height=30),
            Text(text="3  仅标题的警告", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="不设置 description 仅显示标题", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Alert(title="仅标题 - 成功", type="success"),
                    Alert(title="仅标题 - 警告", type="warning"),
                    Alert(title="仅标题 - 危险", type="error"),
                    Alert(title="仅标题 - 信息", type="info"),
                ],
                spacing=20,
            ),
            SizedBox(height=30),
            Text(text="4  居中显示", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="center=True 居中文字", color="info", font_size=12),
            SizedBox(height=15),
            Alert(title="居中显示的成功提示", description="文字居中显示效果", type="success", center=True),
            SizedBox(height=10),
            Alert(title="居中警告信息", description="请谨慎操作", type="warning", center=True),
            SizedBox(height=30),
            Text(text="5  图标 / 横幅 / 操作", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_icon 显示类型图标；banner 铺满宽度；action 放右侧操作组件", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Alert(title="带图标的提示", description="show_icon=True 显示类型图标", type="info", show_icon=True),
                    Alert(title="横幅模式", description="banner=True 无圆角、铺满宽度", type="warning", banner=True),
                    Alert(
                        title="带操作的提示",
                        description="action 在右侧放置操作组件",
                        type="success",
                        action=Button(text="查看", variant="text", size="small"),
                    ),
                ],
                spacing=20,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Alert 警告横幅组件完整演示",
        width=800,
        height=1100,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Alert 警告横幅组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础警告 - 四种类型")
    print("  2. 可关闭的警告")
    print("  3. 仅标题的警告")
    print("  4. 居中显示")
    print("  5. 图标 / 横幅 / 操作 - show_icon / banner / action")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
