#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Carousel 轮播图组件完整功能演示
展示自动播放、指示器、切换箭头等效果
"""

from lyncui.core import Color
from lyncui.ui import Carousel, Column, Container, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Carousel 轮播图组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示自动播放、指示器、切换箭头等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础轮播 - 自动播放", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="自动轮播切换，默认间隔 3 秒", color="info", font_size=12),
            SizedBox(height=15),
            Carousel(
                children=[
                    Container(width=600, height=200, color=Color.from_hex("#409EFF"), child=CenterContent("轮播 1", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#67C23A"), child=CenterContent("轮播 2", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#E6A23C"), child=CenterContent("轮播 3", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#F56C6C"), child=CenterContent("轮播 4", "#ffffff")),
                ],
                autoplay=True,
                interval=3.0,
            ),
            SizedBox(height=30),
            Text(text="2  关闭自动播放", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="autoplay=False 手动切换", color="info", font_size=12),
            SizedBox(height=15),
            Carousel(
                children=[
                    Container(width=600, height=200, color=Color.from_hex("#909399"), child=CenterContent("手动切换 1", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#9B59B6"), child=CenterContent("手动切换 2", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#2ECC71"), child=CenterContent("手动切换 3", "#ffffff")),
                ],
                autoplay=False,
            ),
            SizedBox(height=30),
            Text(text="3  隐藏指示器和箭头", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="dots=False, arrows=False 隐藏指示器和箭头", color="info", font_size=12),
            SizedBox(height=15),
            Carousel(
                children=[
                    Container(width=600, height=200, color=Color.from_hex("#3498DB"), child=CenterContent("无指示器 1", "#ffffff")),
                    Container(width=600, height=200, color=Color.from_hex("#E74C3C"), child=CenterContent("无指示器 2", "#ffffff")),
                ],
                dots=False,
                arrows=False,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Carousel 轮播图组件完整演示",
        width=800,
        height=700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


def CenterContent(text, color):
    from lyncui.ui import Center

    return Center(child=Text(text=text, font_size=24, strong=True))


if __name__ == "__main__":
    print("=" * 70)
    print("Carousel 轮播图组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础轮播 - 自动播放")
    print("  2. 关闭自动播放 - 手动切换")
    print("  3. 隐藏指示器和箭头")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
