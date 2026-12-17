#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""CloseButton 通用关闭按钮演示：行内 / 带背景 / 禁用 / 自定义回调。"""

from tiny_gui.core import Color
from tiny_gui.theme import theme_manager
from tiny_gui.ui import CloseButton, Column, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    theme = theme_manager.current_theme
    status = Text(text="点击任意关闭按钮触发回调", color="info")

    def make_handler(label: str):
        def _handle(event):
            status.text = f"已触发关闭回调：{label}"

        return _handle

    content = Column(
        children=[
            Text(text="CloseButton 通用关闭按钮", font_size=22, strong=True),
            SizedBox(height=6),
            Text(
                text="统一视觉、焦点环、≥24 命中与 Enter / Space 键盘激活，各组件共用。",
                color="info",
                font_size=12,
            ),
            SizedBox(height=20),
            Text(text="1  行内样式（Alert / Message / Tag 口径）", font_size=16, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    CloseButton(size=14, on_click=make_handler("默认")),
                    SizedBox(width=16),
                    CloseButton(
                        size=14,
                        color="#ff4d4f",
                        hover_color="#d9363e",
                        active_color="#a8071a",
                        on_click=make_handler("危险色"),
                    ),
                    SizedBox(width=16),
                    CloseButton(size=14, disabled=True, on_click=make_handler("禁用")),
                ]
            ),
            SizedBox(height=24),
            Text(text="2  组件盒样式（Modal / Drawer / Notification 口径）", font_size=16, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    CloseButton(
                        size=16,
                        box_size=32,
                        hover_background=theme.fill_secondary,
                        active_background=theme.fill,
                        radius=4,
                        on_click=make_handler("32×32 组件盒"),
                    ),
                    SizedBox(width=16),
                    CloseButton(
                        size=12,
                        box_size=24,
                        hover_background=theme.fill_secondary,
                        active_background=theme.fill,
                        radius=4,
                        on_click=make_handler("24×24 组件盒"),
                    ),
                    SizedBox(width=16),
                    CloseButton(
                        size=16,
                        box_size=32,
                        color=Color.from_hex("#1677ff"),
                        hover_color=Color.from_hex("#4096ff"),
                        active_color=Color.from_hex("#0958d9"),
                        hover_background=Color.from_hex("#e6f4ff"),
                        active_background=Color.from_hex("#bae0ff"),
                        radius=8,
                        on_click=make_handler("主题色组件盒"),
                    ),
                ]
            ),
            SizedBox(height=24),
            status,
        ],
        spacing=8,
    )
    return Window(
        title="CloseButton 通用关闭按钮演示",
        width=640,
        height=420,
        children=[ListView(padding=20, child=content)],
    )


if __name__ == "__main__":
    window = create_demo_window()
    window.run()
