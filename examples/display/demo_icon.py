#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Icon 图标组件功能演示
"""

from tiny_gui.core import Color
from tiny_gui.ui import Column, Icon, ListView, Row, SizedBox, Text, Window
from tiny_gui.ui.display import icons as _icons
from tiny_gui.ui.display.icons import Bell, Heart, Home, Mail, Search, Setting, Star, User


def _svg(d, **attrs):
    parts = [f'{k}="{v}"' for k, v in attrs.items()]
    attr_str = (" " + " ".join(parts)) if parts else ""
    return f'<svg viewBox="0 0 24 24"{attr_str}><path d="{d}"/></svg>'


def create_demo_window():
    content = Column(
        children=[
            Text(text="Icon 图标组件演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="支持文本图标（emoji）和标准 SVG 内容，自动解析 viewBox 及 stroke 属性", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  文本图标", font_size=18, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Icon(text="🏠", size=32, color=Color.from_hex("#1890ff")),
                    Icon(text="📅", size=32, color=Color.from_hex("#ff4d4f")),
                    Icon(text="⚙", size=32, color=Color.from_hex("#52c41a")),
                    Icon(text="⭐", size=32, color=Color.from_hex("#faad14")),
                    Icon(text="🔍", size=32, color=Color.from_hex("#1890ff")),
                    Icon(text="📧", size=32, color=Color.from_hex("#722ed1")),
                    Icon(text="📁", size=32, color=Color.from_hex("#13c2c2")),
                    Icon(text="❤", size=32, color=Color.from_hex("#ff4d4f")),
                ],
                spacing=12,
            ),
            SizedBox(height=30),
            Text(text="2  标准 SVG 内容", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="传入 SVG 字符串，自动解析 viewBox、path 及 stroke 属性", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Icon(svg=_svg("M12 2L2 22h20L12 2z"), size=32, color=Color.from_hex("#1890ff")),
                    Icon(svg=_svg("M4 6h16M4 12h16M4 18h16"), size=32, color=Color.from_hex("#ff4d4f")),
                    Icon(svg=_svg("M20 6L9 17l-5-5"), size=32, color=Color.from_hex("#52c41a")),
                    Icon(svg=_svg("M18 6L6 18M6 6l12 12"), size=32, color=Color.from_hex("#ff4d4f")),
                ],
                spacing=12,
            ),
            SizedBox(height=30),
            Text(text="3  图标库", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text=f"{len(_icons.__all__)} 个 Ant Design Outlined 图标，按类名直接导入使用", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Home(size=32, color=Color.from_hex("#1890ff")),
                    Search(size=32, color=Color.from_hex("#722ed1")),
                    User(size=32, color=Color.from_hex("#52c41a")),
                    Heart(size=32, color=Color.from_hex("#ff4d4f")),
                    Star(size=32, color=Color.from_hex("#faad14")),
                    Setting(size=32, color=Color.from_hex("#666")),
                    Bell(size=32, color=Color.from_hex("#13c2c2")),
                    Mail(size=32, color=Color.from_hex("#1890ff")),
                ],
                spacing=12,
            ),
            SizedBox(height=30),
            Text(text="4  不同尺寸与颜色", font_size=18, strong=True),
            SizedBox(height=15),
            Row(
                children=[
                    Star(size=16, color=Color.from_hex("#faad14")),
                    Star(size=20, color=Color.from_hex("#faad14")),
                    Star(size=24, color=Color.from_hex("#faad14")),
                    Star(size=28, color=Color.from_hex("#faad14")),
                    Star(size=32, color=Color.from_hex("#faad14")),
                    Star(size=36, color=Color.from_hex("#faad14")),
                    Star(size=40, color=Color.from_hex("#faad14")),
                ],
                spacing=8,
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Heart(size=28, color=Color.from_hex("#ff4d4f")),
                    Heart(size=28, color=Color.from_hex("#faad14")),
                    Heart(size=28, color=Color.from_hex("#52c41a")),
                    Heart(size=28, color=Color.from_hex("#1890ff")),
                    Heart(size=28, color=Color.from_hex("#722ed1")),
                ],
                spacing=8,
            ),
            SizedBox(height=30),
            Text(text="5  SVG 带 stroke 属性", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="SVG 中的 stroke-width/linecap/linejoin 自动解析", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Icon(
                        svg='<svg viewBox="0 0 24 24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>',
                        size=40,
                        color=Color.from_hex("#1890ff"),
                    ),
                    SizedBox(width=16),
                    Icon(
                        svg='<svg viewBox="0 0 512 512"><path d="M128 64l384 192-384 192z"/></svg>',
                        size=40,
                        color=Color.from_hex("#52c41a"),
                    ),
                    SizedBox(width=16),
                    Icon(
                        svg='<svg viewBox="0 0 512 512"><path d="M432 128L256 304 176 224l-48 48 128 128 224-224z"/></svg>',
                        size=40,
                        color=Color.from_hex("#ff4d4f"),
                    ),
                ],
                spacing=12,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    return Window(
        title="Icon 图标组件演示",
        width=820,
        height=900,
        children=[ListView(padding=20, child=content)],
    )


if __name__ == "__main__":
    create_demo_window().run()
