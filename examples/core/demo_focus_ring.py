#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""focus-visible 焦点可见性演示（审计 P1-A / P1-B 收口）。

- Tab / Shift+Tab 在控件间移动，聚焦件显示统一焦点环（2px 10% primary 外环 + 1px primary 边框）；
- Enter / Space 激活按钮 / 勾选 / 开关 / 评分；Rate / Segmented 支持 ←/→；
- 「打开对话框」按钮：Modal 打开后焦点自动进入关闭件，ESC 关闭并把焦点归还给打开按钮；
- 本 demo 同时作为 ``tests/example_smoke`` 的窗口冒烟用例。
"""

from lyncui.ui import (
    Button,
    Checkbox,
    Column,
    ListView,
    Modal,
    Rate,
    Row,
    Segmented,
    Select,
    SizedBox,
    Switch,
    Text,
    Window,
)


def create_demo_window():
    rate_label = Text(text="评分：3", font_size=13)

    def on_rate(value):
        rate_label.text = f"评分：{value:g}"

    dialog = Modal(
        title="焦点协议演示",
        content="打开后焦点自动进入关闭件；按 ESC 或点击「关闭」后，焦点归还给打开它的按钮。",
    )

    select = Select(
        options=[{"label": "选项 A", "value": "a"}, {"label": "选项 B", "value": "b"}],
        placeholder="选择一项（键盘可操作）",
    )

    content = Column(
        children=[
            Text(text="focus-visible 焦点环与键盘操作", font_size=22, strong=True),
            SizedBox(height=6),
            Text(
                text="Tab / Shift+Tab 移动焦点；Enter / Space 激活；Rate / Segmented 用 ←/→。",
                font_size=13,
            ),
            SizedBox(height=18),
            Text(text="1  按钮（焦点环 + Enter / Space）", font_size=15, strong=True),
            SizedBox(height=8),
            Row(
                spacing=12,
                children=[
                    Button(text="主要按钮", type="primary"),
                    Button(text="默认按钮"),
                    Button(text="禁用按钮", disabled=True),
                ],
            ),
            SizedBox(height=18),
            Text(text="2  选择控件（Space 切换 / ←→ 调值）", font_size=15, strong=True),
            SizedBox(height=8),
            Row(
                spacing=16,
                children=[
                    Checkbox(text="复选框", checked=True),
                    Switch(checked=True),
                    Rate(value=3, on_change=on_rate),
                    rate_label,
                ],
            ),
            SizedBox(height=10),
            Segmented(options=["日", "周", "月"], value="周"),
            SizedBox(height=10),
            select,
            SizedBox(height=18),
            Text(text="3  浮层焦点协议（初始焦点 / ESC / 关闭归还）", font_size=15, strong=True),
            SizedBox(height=8),
            Row(
                spacing=12,
                children=[
                    Button(text="打开对话框", type="primary", on_click=lambda event: dialog.show()),
                ],
            ),
            SizedBox(height=18),
            Text(
                text="提示：打开对话框后按 ESC 关闭，焦点会回到「打开对话框」按钮。",
                font_size=12,
            ),
        ],
        spacing=0,
    )

    return Window(
        title="focus-visible 焦点环演示",
        width=760,
        height=560,
        children=[ListView(padding=24, child=content)],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("focus-visible 焦点环与键盘操作演示")
    print("=" * 70)
    create_demo_window().run()
