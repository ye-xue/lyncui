#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Badge 徽标组件完整功能演示
展示数字徽标、小红点、自定义颜色等效果
"""

from lyncui.core import Color
from lyncui.ui import Badge, Button, Column, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Badge 徽标组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示数字徽标、小红点、自定义颜色等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  数字徽标", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="在子组件右上角显示数字", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(count=5, child=Button(type='primary', variant='filled', text="消息")),
                    SizedBox(width=30),
                    Badge(count=12, child=Button(color='success', variant='filled', text="评论")),
                    SizedBox(width=30),
                    Badge(count=99, child=Button(color='warning', variant='filled', text="通知")),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  数字上限", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="超过 max 值显示为 max+", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(count=100, overflow_count=99, child=Button(type='primary', variant='filled', text="邮件")),
                    SizedBox(width=30),
                    Badge(count=200, overflow_count=99, child=Button(color='danger', variant='filled', text="待办")),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  小红点模式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="dot=True 仅显示小红点，不显示数字", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(dot=True, child=Button(type='primary', variant='text', text="首页")),
                    SizedBox(width=30),
                    Badge(dot=True, child=Button(type='primary', variant='text', text="动态")),
                    SizedBox(width=30),
                    Badge(dot=True, child=Button(type='primary', variant='text', text="设置")),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  隐藏徽标", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="hidden=True 隐藏徽标", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(count=5, child=Button(type='primary', variant='filled', text="显示")),
                    SizedBox(width=30),
                    Badge(count=5, hidden=True, child=Button(color='info', variant='filled', text="隐藏")),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  自定义颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="自定义徽标背景色", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(count=5, color=Color.from_hex("#409EFF"), child=Button(type='primary', variant='filled', text="蓝色")),
                    SizedBox(width=30),
                    Badge(count=5, color=Color.from_hex("#67C23A"), child=Button(color='success', variant='filled', text="绿色")),
                    SizedBox(width=30),
                    Badge(count=5, color=Color.from_hex("#E6A23C"), child=Button(color='warning', variant='filled', text="橙色")),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  状态点（status）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="无子组件时显示状态点 + 文本：success / processing / default / error / warning", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Badge(status="success", text="成功"),
                    SizedBox(width=24),
                    Badge(status="processing", text="进行中"),
                    SizedBox(width=24),
                    Badge(status="default", text="默认"),
                    SizedBox(width=24),
                    Badge(status="error", text="错误"),
                    SizedBox(width=24),
                    Badge(status="warning", text="警告"),
                ]
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Badge 徽标组件完整演示",
        width=800,
        height=750,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Badge 徽标组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 数字徽标 - 右上角数字显示")
    print("  2. 数字上限 - 超过 max 显示 max+")
    print("  3. 小红点模式 - 仅显示小圆点")
    print("  4. 隐藏徽标 - 控制显示隐藏")
    print("  5. 自定义颜色 - 徽标背景色")
    print("  6. 状态点 - Badge.status + text")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
