#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Avatar 头像组件完整功能演示
展示文字头像、尺寸、圆形/方形等效果
"""

from lyncui.core import Color
from lyncui.ui import Avatar, Column, ComponentSize, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Avatar 头像组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示文字头像、尺寸和样式效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础文字头像", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="显示文字首字作为头像", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="张三"),
                    SizedBox(width=15),
                    Avatar(text="李四", color=Color.from_hex("#67C23A")),
                    SizedBox(width=15),
                    Avatar(text="王五", color=Color.from_hex("#E6A23C")),
                    SizedBox(width=15),
                    Avatar(text="赵六", color=Color.from_hex("#F56C6C")),
                    SizedBox(width=15),
                    Avatar(text="孙七", color=Color.from_hex("#909399")),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  头像尺寸", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 size 参数控制头像大小", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="S", size=32),
                    SizedBox(width=15),
                    Avatar(text="M"),
                    SizedBox(width=15),
                    Avatar(text="L", size=48),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  方形头像", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text='通过 shape="square" 设置为方形', color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="方", shape="square"),
                    SizedBox(width=15),
                    Avatar(text="形", color=Color.from_hex("#67C23A"), shape="square"),
                    SizedBox(width=15),
                    Avatar(text="头", color=Color.from_hex("#E6A23C"), shape="square"),
                    SizedBox(width=15),
                    Avatar(text="像", color=Color.from_hex("#F56C6C"), shape="square"),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  自定义颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="自定义背景色和文字颜色", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="红", color=Color.from_hex("#F56C6C"), text_color=Color.from_hex("#ffffff")),
                    SizedBox(width=15),
                    Avatar(text="蓝", color=Color.from_hex("#409EFF"), text_color=Color.from_hex("#ffffff")),
                    SizedBox(width=15),
                    Avatar(text="绿", color=Color.from_hex("#67C23A"), text_color=Color.from_hex("#ffffff")),
                    SizedBox(width=15),
                    Avatar(text="紫", color=Color.from_hex("#9B59B6"), text_color=Color.from_hex("#ffffff")),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="数值 size 为像素尺寸（具体值优先）；size 三档由主题 token 驱动（avatar_size 24/32/40）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="S", size="small"),
                    SizedBox(width=15),
                    Avatar(text="M"),
                    SizedBox(width=15),
                    Avatar(text="L", size=ComponentSize.LARGE),
                    SizedBox(width=15),
                    # 数值 size 即具体值，优先于档位
                    Avatar(text="P", size=48, color=Color.from_hex("#E6A23C")),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  组合展示", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="不同尺寸和样式的组合", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Avatar(text="U", color=Color.from_hex("#409EFF"), size=32),
                    SizedBox(width=10),
                    Avatar(text="S", color=Color.from_hex("#67C23A"), shape="square", size=32),
                    SizedBox(width=10),
                    Avatar(text="E", color=Color.from_hex("#E6A23C")),
                    SizedBox(width=10),
                    Avatar(text="R", color=Color.from_hex("#F56C6C"), shape="square"),
                    SizedBox(width=10),
                    Avatar(text="小", color=Color.from_hex("#909399"), size=48),
                    SizedBox(width=10),
                    Avatar(text="大", color=Color.from_hex("#9B59B6"), shape="square", size=48),
                ]
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Avatar 头像组件完整演示",
        width=800,
        height=700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Avatar 头像组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础文字头像 - 显示文字首字")
    print("  2. 头像尺寸 - 数值 size（像素尺寸）")
    print("  3. 方形头像 - shape=square")
    print("  4. 自定义颜色 - 背景色和文字颜色")
    print("  5. 不同尺寸 - size 三档（small/medium/large）")
    print("  6. 组合展示 - 不同样式组合")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
