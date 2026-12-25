#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Svg 组件功能演示 - 经典 Ghostscript Tiger SVG

支持：
- 滚动条浏览内容
- Ctrl+= 放大 / Ctrl+- 缩小 / Ctrl+0 重置
- Ctrl+滚轮 放大/缩小
"""

import os

from lyncui import create_signal
from lyncui.core import Color
from lyncui.ui import (
    Actions,
    Column,
    Icon,
    ListView,
    Row,
    Shortcut,
    Shortcuts,
    SizedBox,
    Svg,
    Text,
    Window,
)


def _svg(d, **attrs):
    """构造简单 SVG 字符串"""
    parts = [f'{k}="{v}"' for k, v in attrs.items()]
    attr_str = (" " + " ".join(parts)) if parts else ""
    return f'<svg viewBox="0 0 24 24"{attr_str}><path d="{d}"/></svg>'


def _load_tiger_svg() -> str:
    """加载本地 Ghostscript Tiger SVG 文件"""
    svg_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "Ghostscript_Tiger.svg")
    if os.path.exists(svg_path):
        with open(svg_path, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def create_demo_window():
    tiger_svg = _load_tiger_svg()

    scale_text, set_scale_text = create_signal("缩放: 1.0x")

    content = Column(
        children=[
            Row(
                children=[
                    Text(text="Svg 组件演示", font_size=24, strong=True),
                    SizedBox(width=20),
                    Text(scale_text, font_size=14, color=Color.from_hex("#999")),
                    SizedBox(width=10),
                    Text(text="Ctrl+=/-/0 缩放 | Ctrl+滚轮缩放", font_size=12, color=Color.from_hex("#bbb")),
                ],
                spacing=0,
            ),
            SizedBox(height=5),
            Text(text="支持完整 SVG 渲染：viewBox、多路径、每路径 fill/stroke 样式、transform 变换", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  简单 SVG 路径", font_size=18, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    SizedBox(width=48, height=48, child=Svg(svg=_svg("M12 2L2 22h20L12 2z"), color=Color.from_hex("#1890ff"))),
                    SizedBox(
                        width=48,
                        height=48,
                        child=Svg(
                            svg='<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16" fill="none" stroke="#ff4d4f" stroke-width="2" stroke-linecap="round"/></svg>'
                        ),
                    ),
                    SizedBox(
                        width=48,
                        height=48,
                        child=Svg(
                            svg='<svg viewBox="0 0 24 24"><path d="M20 6L9 17l-5-5" fill="none" stroke="#52c41a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
                        ),
                    ),
                    SizedBox(
                        width=48,
                        height=48,
                        child=Svg(
                            svg='<svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12" fill="none" stroke="#ff4d4f" stroke-width="2" stroke-linecap="round"/></svg>'
                        ),
                    ),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="2  多路径 + 独立样式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="每个 <path> 可从 <g> 继承不同的 fill/stroke 样式", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    SizedBox(
                        width=100,
                        height=100,
                        child=Svg(
                            svg="""<svg viewBox="0 0 100 100">
                        <g fill="#ff6b6b" stroke="#c0392b" stroke-width="2">
                            <path d="M50 10 L90 90 L10 90 Z"/>
                        </g>
                        <g fill="#4ecdc4" stroke="#16a085" stroke-width="2">
                            <path d="M50 25 L75 75 L25 75 Z"/>
                        </g>
                    </svg>"""
                        ),
                    ),
                    SizedBox(width=20),
                    SizedBox(
                        width=100,
                        height=100,
                        child=Svg(
                            svg="""<svg viewBox="0 0 100 100">
                        <g fill="none" stroke="#e74c3c" stroke-width="3">
                            <path d="M10 50 A40 40 0 0 1 90 50"/>
                        </g>
                        <g fill="none" stroke="#3498db" stroke-width="3">
                            <path d="M90 50 A40 40 0 0 1 10 50"/>
                        </g>
                        <g fill="#f1c40f" stroke="#f39c12" stroke-width="2">
                            <path d="M50 30 L55 45 L70 45 L58 55 L62 70 L50 60 L38 70 L42 55 L30 45 L45 45 Z"/>
                        </g>
                    </svg>"""
                        ),
                    ),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="3  经典 Ghostscript Tiger", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text='使用 <g transform="matrix(...)"> 变换 + 每路径独立 fill/stroke 样式，共 200+ 路径', color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    SizedBox(width=300, height=300, child=Svg(svg=tiger_svg)),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="Tiger SVG 特性：", font_size=14, strong=True),
                            SizedBox(height=8),
                            Text(text="- viewBox: 0 0 900 900", font_size=12),
                            Text(text="- 200+ 独立路径", font_size=12),
                            Text(text="- 每路径 fill/stroke 样式", font_size=12),
                            Text(text="- matrix() 变换", font_size=12),
                            Text(text="- Bezier 曲线", font_size=12),
                            SizedBox(height=15),
                            Text(text="作为 Icon 子组件：", font_size=14, strong=True),
                            SizedBox(height=8),
                            Icon(svg=tiger_svg, size=48, color=Color.from_hex("#ff7d00")),
                            SizedBox(height=8),
                            Text(text="Icon(svg=tiger_svg, size=48)", font_size=12, color=Color.from_hex("#999")),
                        ],
                        spacing=4,
                    ),
                ],
                spacing=16,
            ),
        ],
        padding=30,
        spacing=10,
    )

    # 缩放操作
    def zoom_in():
        win.scale_factor = min(win.scale_factor * 1.2, 5.0)
        set_scale_text(f"缩放: {win.scale_factor:.1f}x")

    def zoom_out():
        win.scale_factor = max(win.scale_factor / 1.2, 0.2)
        set_scale_text(f"缩放: {win.scale_factor:.1f}x")

    def zoom_reset():
        win.scale_factor = 1.0
        set_scale_text("缩放: 1.0x")

    # 使用快捷键系统绑定 Ctrl+= / Ctrl+- / Ctrl+0 / Ctrl+滚轮
    shortcuts = Shortcuts(
        shortcuts={
            Shortcut(key="ctrl+="): "zoom_in",
            Shortcut(key="ctrl+-"): "zoom_out",
            Shortcut(key="ctrl+0"): "zoom_reset",
            Shortcut(ctrl=True, mouse="wheel_up"): "zoom_in",
            Shortcut(ctrl=True, mouse="wheel_down"): "zoom_out",
        },
        child=ListView(
            child=content,
            scrollbar_mode="auto",
            padding=0,
        ),
    )

    actions = Actions(
        actions={
            "zoom_in": zoom_in,
            "zoom_out": zoom_out,
            "zoom_reset": zoom_reset,
        },
        child=shortcuts,
    )

    win = Window(
        title="SVG 渲染演示 - Ghostscript Tiger",
        width=900,
        height=700,
        child=actions,
    )

    return win


if __name__ == "__main__":
    create_demo_window().run()
