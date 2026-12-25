#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Image 图片组件完整功能演示
展示图片加载、填充模式、圆角、字节流数据加载等效果
"""

import struct

from lyncui.core import Color
from lyncui.ui import Column, Container, Image, ListView, PreviewGroup, Row, SizedBox, Text, Window
from lyncui.ui.enums import ImageFit


def create_demo_window():
    content = Column(
        children=[
            Text(text="Image 图片组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示图片加载、填充模式、圆角等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  图片占位效果", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="设置固定尺寸的图片占位", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="图片占位\n150x150", color="info", font_size=12)),
                    ),
                    SizedBox(width=20),
                    Container(
                        width=200,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="图片占位\n200x150", color="info", font_size=12)),
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  不同填充模式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ImageFit 控制图片在容器中的填充方式", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="fill 模式", color="info", font_size=12)),
                    ),
                    SizedBox(width=15),
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="contain 模式", color="info", font_size=12)),
                    ),
                    SizedBox(width=15),
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="cover 模式", color="info", font_size=12)),
                    ),
                ]
            ),
            SizedBox(height=10),
            Text(text="说明：请使用实际图片路径替换 src 参数来测试", type="warning", font_size=12),
            SizedBox(height=30),
            Text(text="3  圆角图片", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 radius 参数设置圆角", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=75,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="圆形\nradius=75", color="info", font_size=12)),
                    ),
                    SizedBox(width=20),
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=16,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="圆角\nradius=16", color="info", font_size=12)),
                    ),
                    SizedBox(width=20),
                    Container(
                        width=150,
                        height=150,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="小圆角\nradius=4", color="info", font_size=12)),
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  图片透明度", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 opacity 控制图片透明度", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Container(
                        width=120,
                        height=120,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="opacity=1.0", color="info", font_size=12)),
                    ),
                    SizedBox(width=15),
                    Container(
                        width=120,
                        height=120,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="opacity=0.7", color="info", font_size=12)),
                    ),
                    SizedBox(width=15),
                    Container(
                        width=120,
                        height=120,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=8,
                        border_color=Color.from_hex("#DCDFE6"),
                        border_width=1,
                        child=Center(child=Text(text="opacity=0.4", color="info", font_size=12)),
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  字节流数据加载", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 bytes 类型数据直接加载图片，无需文件路径", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Image(
                        src=_make_checkerboard(150, 150, 15),
                        width=150,
                        height=150,
                        fit=ImageFit.FILL,
                        radius=8,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=_make_gradient(150, 150),
                        width=150,
                        height=150,
                        fit=ImageFit.CONTAIN,
                        radius=8,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=_make_checkerboard(90, 120, 10),
                        width=150,
                        height=150,
                        fit=ImageFit.COVER,
                        radius=8,
                    ),
                ]
            ),
            SizedBox(height=10),
            Text(text="说明：棋盘格与渐变色图片完全由字节流生成，无需外部文件", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="6  字节流 + 圆角/透明度", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="字节流图片与圆角、透明度组合使用", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Image(
                        src=_make_checkerboard(120, 120, 12),
                        width=120,
                        height=120,
                        fit=ImageFit.FILL,
                        radius=60,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=_make_gradient(120, 120),
                        width=120,
                        height=120,
                        fit=ImageFit.FILL,
                        radius=16,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=_make_checkerboard(120, 120, 15),
                        width=120,
                        height=120,
                        fit=ImageFit.FILL,
                        opacity=0.4,
                        radius=8,
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  预览 / 多图预览 / 加载失败回退", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击预览大图；PreviewGroup 支持上一张/下一张；fallback 在加载失败时显示", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Image(
                        src=_make_checkerboard(120, 90, 12),
                        width=120,
                        height=90,
                        fit=ImageFit.COVER,
                        radius=8,
                        preview=True,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=_make_gradient(120, 90),
                        width=120,
                        height=90,
                        fit=ImageFit.COVER,
                        radius=8,
                        preview=True,
                    ),
                    SizedBox(width=15),
                    Image(
                        src=b"broken-image",
                        fallback=_make_gradient(120, 90),
                        width=120,
                        height=90,
                        radius=8,
                        on_error=lambda src: None,
                    ),
                ]
            ),
            SizedBox(height=20),
            PreviewGroup(
                sources=[_make_checkerboard(120, 90, 12), _make_gradient(120, 90), _make_checkerboard(90, 90, 9)],
                width=120,
                height=90,
                spacing=10,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Image 图片组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


def Center(child=None):
    from lyncui.ui import Center as Ctr

    return Ctr(child=child)


def _make_checkerboard(width, height, cell_size, color1=(50, 130, 220), color2=(255, 255, 255)):
    row_padded = (width * 3 + 3) // 4 * 4
    pixel_data = bytearray()
    for y in range(height):
        row = bytearray()
        for x in range(width):
            cx, cy = x // cell_size, y // cell_size
            r, g, b = color1 if (cx + cy) % 2 == 0 else color2
            row.extend([b, g, r])
        row.extend(b"\x00" * (row_padded - width * 3))
        pixel_data = row + pixel_data
    file_size = 14 + 40 + len(pixel_data)
    header = struct.pack("<HIHHI", 0x4D42, file_size, 0, 0, 14 + 40)
    info = struct.pack("<IIIHHIIIIII", 40, width, height, 1, 24, 0, len(pixel_data), 2835, 2835, 0, 0)
    return bytes(header + info + pixel_data)


def _make_gradient(width, height, color_left=(50, 130, 220), color_right=(255, 120, 50)):
    row_padded = (width * 3 + 3) // 4 * 4
    pixel_data = bytearray()
    for y in range(height):
        row = bytearray()
        for x in range(width):
            t = x / max(width - 1, 1)
            r = int(color_left[0] + (color_right[0] - color_left[0]) * t)
            g = int(color_left[1] + (color_right[1] - color_left[1]) * t)
            b = int(color_left[2] + (color_right[2] - color_left[2]) * t)
            row.extend([b, g, r])
        row.extend(b"\x00" * (row_padded - width * 3))
        pixel_data = row + pixel_data
    file_size = 14 + 40 + len(pixel_data)
    header = struct.pack("<HIHHI", 0x4D42, file_size, 0, 0, 14 + 40)
    info = struct.pack("<IIIHHIIIIII", 40, width, height, 1, 24, 0, len(pixel_data), 2835, 2835, 0, 0)
    return bytes(header + info + pixel_data)


if __name__ == "__main__":
    print("=" * 70)
    print("Image 图片组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 图片占位效果 - 固定尺寸")
    print("  2. 不同填充模式 - fill/contain/cover")
    print("  3. 圆角图片 - 圆形/圆角/小圆角")
    print("  4. 图片透明度控制")
    print("  5. 字节流数据加载 - 棋盘格/渐变色")
    print("  6. 字节流 + 圆角/透明度组合")
    print("  7. 预览 / 多图预览 / 加载失败回退")
    print()
    print("注意：请使用实际图片路径替换 src 参数来测试文件加载")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
