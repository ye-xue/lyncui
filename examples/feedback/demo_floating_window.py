#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""FloatingWindow 演示：两个独立非模态浮窗、内容交互、拖动、缩放与最大化。"""

from tiny_gui.ui import Button, Column, Container, FloatingWindow, Input, Row, SizedBox, Text, Window


def create_demo_window():
    notes = Input(placeholder="可以在浮窗内输入和选择文字")
    status = Text("待命")
    clicked = []

    def page_action(event):
        clicked.append(event.target)
        status.text = f"页面按钮已点击 {len(clicked)} 次"

    inspector = FloatingWindow(
        title="检查器",
        bounds=(28, 92, 360, 260),
        min_width=260,
        min_height=180,
        child=Column(
            children=[
                Text("拖动标题栏移动，拖四边或四角缩放；点最大化按钮或双击空白标题栏可占满客户区。", wrap=True),
                SizedBox(height=12),
                notes,
                SizedBox(height=12),
                Button(text="恢复默认位置", on_click=lambda e: reset_inspector()),
            ],
            spacing=8,
        ),
        footer=Text("非模态：下层页面照常交互", font_size=12),
    )
    preview = FloatingWindow(
        title="快捷设置",
        bounds=(430, 150, 300, 220),
        double_click_maximize=False,  # 仅保留按钮入口；双击空白标题栏不切换
        child=Column(
            children=[
                Text("关闭只隐藏，内容状态和位置会保留。", wrap=True),
                SizedBox(height=12),
                Button(text="隐藏当前浮窗", on_click=lambda e: preview.hide()),
            ],
            spacing=8,
        ),
    )

    def reset_inspector():
        inspector.bounds = (28, 92, 360, 260)

    def show_inspector():
        inspector.show()

    def show_preview():
        preview.show()

    page = Container(
        padding=24,
        child=Column(
            children=[
                Text("窗口内非模态浮窗", font_size=22, strong=True),
                SizedBox(height=8),
                Text("下层页面不被遮罩；点击页面按钮可打开或重新置顶浮窗。", wrap=True),
                SizedBox(height=18),
                Row(
                    children=[
                        Button(text="打开检查器", type="primary", on_click=lambda e: show_inspector()),
                        SizedBox(width=12),
                        Button(text="打开快捷设置", on_click=lambda e: show_preview()),
                    ]
                ),
                SizedBox(height=28),
                Button(text="下层页面按钮：依然可以点击", on_click=page_action),
                status,
            ],
            spacing=10,
        ),
    )
    window = Window(title="FloatingWindow · 非模态浮窗", width=820, height=560, children=[page])
    window.add_child(inspector)
    window.add_child(preview)
    inspector.show()
    preview.show()
    return window


if __name__ == "__main__":
    create_demo_window().run()
