#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Switch 开关组件完整功能演示
展示开关切换、标签、禁用、加载、尺寸等效果
"""

from lyncui.ui import Column, ComponentSize, ListView, Row, SizedBox, Switch, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Switch 开关组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示开关切换、标签、禁用、加载、尺寸等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础开关", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击切换开/关状态", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Switch(checked=True),
                            SizedBox(width=15),
                            Text(text="已开启", type="success"),
                        ]
                    ),
                    SizedBox(height=15),
                    Row(
                        children=[
                            Switch(checked=False),
                            SizedBox(width=15),
                            Text(text="已关闭", color="info"),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="2  带标签的开关", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 label 参数添加文字标签", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Switch(checked=True, text="启用通知"),
                    SizedBox(height=15),
                    Switch(checked=False, text="自动更新"),
                    SizedBox(height=15),
                    Switch(checked=True, text="深色模式"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  带文字标签的开关", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="active_text / inactive_text 显示状态文字", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Switch(checked=True, checked_children="开", un_checked_children="关"),
                    SizedBox(height=15),
                    Switch(checked=False, checked_children="ONON", un_checked_children="OFF"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用开关", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Switch(checked=True, text="已禁用（开启）", disabled=True),
                    SizedBox(height=15),
                    Switch(checked=False, text="已禁用（关闭）", disabled=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  加载状态（loading）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="loading=True 显示加载指示并禁止切换", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Switch(checked=True, loading=True),
                            SizedBox(width=15),
                            Text(text="加载中（开启）", font_size=12),
                        ]
                    ),
                    SizedBox(height=15),
                    Row(
                        children=[
                            Switch(checked=False, loading=True),
                            SizedBox(width=15),
                            Text(text="加载中（关闭）", font_size=12),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（switch_width/height/thumb_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Switch(checked=True, size="small"),
                            SizedBox(width=15),
                            Text(text="Small", font_size=12),
                        ]
                    ),
                    SizedBox(height=15),
                    Row(
                        children=[
                            Switch(checked=True),
                            SizedBox(width=15),
                            Text(text="Medium"),
                        ]
                    ),
                    SizedBox(height=15),
                    Row(
                        children=[
                            Switch(checked=True, size=ComponentSize.LARGE),
                            SizedBox(width=15),
                            Text(text="Large"),
                        ]
                    ),
                    SizedBox(height=15),
                    Row(
                        children=[
                            # 具体值优先于 size 档位（§17）：档位 large 的轨道 + 覆盖滑块
                            Switch(checked=True, size="large", thumb_size=20),
                            SizedBox(width=15),
                            Text(text="Large + thumb_size=20", font_size=12),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Switch 开关组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Switch 开关组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础开关 - 开/关状态")
    print("  2. 带标签的开关")
    print("  3. 带文字标签的开关")
    print("  4. 禁用状态")
    print("  5. 加载状态 - loading 时禁止切换")
    print("  6. 不同尺寸")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
