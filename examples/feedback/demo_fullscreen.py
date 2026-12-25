#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Fullscreen 全屏组件完整功能演示
展示基础用法、响应式绑定、回调与窗口服务等效果
"""

from lyncui import create_memo, create_signal
from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.feedback.fullscreen import Fullscreen


def create_demo_window():
    # ---- 1. 基础用法 ----
    basic_fs = Fullscreen(
        child=Column(
            children=[
                Text(text="全屏模式", font_size=24, strong=True),
                SizedBox(height=20),
                Text(text="按 ESC 或点击下方按钮退出全屏", font_size=16),
                SizedBox(height=30),
                Button(text="退出全屏", type="primary", on_click=lambda e: basic_fs.exit()),
            ],
            cross_axis_align="center",
        ),
    )

    # ---- 2. 响应式绑定 ----
    active, set_active = create_signal(False)
    active_text = create_memo(lambda: f"全屏状态: {'激活' if active() else '未激活'}")
    reactive_fs = Fullscreen(
        child=Column(
            children=[
                Text(text="响应式全屏", font_size=24, strong=True),
                SizedBox(height=20),
                Text(text=active_text),
                SizedBox(height=30),
                Button(text="退出全屏", type="primary", on_click=lambda e: set_active(False)),
            ],
            cross_axis_align="center",
        ),
        active=active,
    )

    # ---- 3. 回调演示 ----
    callback_fs = Fullscreen(
        child=Column(
            children=[
                Text(text="回调全屏", font_size=24, strong=True),
                SizedBox(height=20),
                Text(text="查看控制台输出", font_size=16),
                SizedBox(height=30),
                Button(text="退出全屏", type="primary", on_click=lambda e: callback_fs.exit()),
            ],
            cross_axis_align="center",
        ),
        on_enter=lambda: print("[Fullscreen] 进入全屏"),
        on_exit=lambda: print("[Fullscreen] 退出全屏"),
    )

    def service_content():
        return Column(
            children=[
                Text(text="window.fullscreen 服务全屏", font_size=24, strong=True),
                SizedBox(height=20),
                Text(text="单实例复用；exit() 后可再次 enter()", font_size=16),
                SizedBox(height=30),
                Button(text="退出全屏", type="primary", on_click=lambda e: window.fullscreen.exit()),
            ],
            cross_axis_align="center",
        )

    content = Column(
        children=[
            Text(text="Fullscreen 全屏组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示全屏功能、响应式绑定和回调", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础全屏", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击按钮进入全屏，按 ESC 退出", color="info", font_size=12),
            SizedBox(height=15),
            Button(text="进入全屏", type="primary", on_click=lambda e: basic_fs.enter()),
            SizedBox(height=30),
            Text(text="2  响应式绑定", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="active 参数支持 Signal 响应式绑定", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="激活全屏", type="primary", on_click=lambda e: set_active(True)),
                    SizedBox(width=10),
                    Button(text="退出全屏", type="default", on_click=lambda e: set_active(False)),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  回调钩子", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="on_enter / on_exit 回调（查看控制台输出）", color="info", font_size=12),
            SizedBox(height=15),
            Button(text="进入全屏 (带回调)", type="primary", on_click=lambda e: callback_fs.enter()),
            SizedBox(height=30),
            Text(text="4  窗口服务", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="window.fullscreen.enter/exit：单实例复用，无需预先创建组件", color="info", font_size=12),
            SizedBox(height=15),
            Button(type='primary', variant='filled', text="通过服务进入全屏", on_click=lambda e: window.fullscreen.enter(child=service_content())),
            SizedBox(height=30),
            Text(text="💡 提示：点击按钮体验全屏效果，按 ESC 退出", color="info", font_size=12),
            SizedBox(height=10),
        ],
        spacing=10,
    )

    window = Window(
        title="Fullscreen 全屏组件完整演示",
        width=800,
        height=500,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    window.add_child(basic_fs)
    window.add_child(reactive_fs)
    window.add_child(callback_fs)
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Fullscreen 全屏组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础全屏 - enter / exit / ESC")
    print("  2. 响应式绑定 - active 参数支持 Signal")
    print("  3. 回调钩子 - on_enter / on_exit")
    print("  4. 窗口服务 - window.fullscreen.enter / exit")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
