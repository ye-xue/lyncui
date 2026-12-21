#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Dropdown 下拉菜单演示
展示点击/悬停触发、危险项/禁用项/分割线、级联子菜单、长列表面板内滚动、
受控 open 与 placement
"""

from tiny_gui import create_signal
from tiny_gui.ui import (
    Button,
    Column,
    Dropdown,
    ListView,
    MenuItem,
    Row,
    SizedBox,
    Text,
    Window,
)


def create_demo_window():
    selected, set_selected = create_signal("尚未选择菜单项")

    def report(key: str):
        set_selected(f"选中的菜单项：{key}")

    items = [
        MenuItem("edit", "编辑"),
        MenuItem("copy", "复制"),
        MenuItem("rename", "重命名"),
        MenuItem("delete", "删除", divided=True, danger=True),
        MenuItem("archive", "归档（禁用）", disabled=True),
    ]

    nested_items = [
        MenuItem("new", "新建"),
        MenuItem(
            "more",
            "更多操作",
            children=[
                MenuItem("copy-link", "复制链接"),
                MenuItem(
                    "export",
                    "导出",
                    children=[
                        MenuItem("export-pdf", "导出 PDF"),
                        MenuItem("export-png", "导出图片"),
                    ],
                ),
                MenuItem("remove", "彻底删除", danger=True),
            ],
        ),
        MenuItem("settings", "设置"),
    ]

    long_items = [
        MenuItem(f"item-{index}", f"菜单项 {index:02d}") for index in range(1, 26)
    ]

    controlled, set_controlled = create_signal(False)
    controlled_dropdown = Dropdown(
        child=Button(text="受控 Dropdown"),
        menu=[
            MenuItem("profile", "个人资料"),
            MenuItem("settings", "设置"),
            MenuItem("logout", "退出登录", divided=True, danger=True),
        ],
        open=controlled,
        on_open_change=set_controlled,
        placement="bottomLeft",
        on_select=lambda key, item: report(key),
    )

    content = Column(
        children=[
            Text(text="Dropdown 下拉菜单", font_size=24, strong=True),
            SizedBox(height=5),
            Text(
                text="触发方式 + danger/disabled/divided + 级联子菜单 + 长列表滚动 + 键盘导航 + 受控 open",
                color="info",
                font_size=14,
            ),
            SizedBox(height=24),
            Text(text="1  点击触发（danger / disabled / divided）", font_size=18, strong=True),
            SizedBox(height=12),
            Row(
                children=[
                    Dropdown(
                        child=Button(text="更多操作"),
                        menu=items,
                        placement="bottomLeft",
                        on_select=lambda key, item: report(key),
                    ),
                    SizedBox(width=12),
                    Dropdown(
                        child=Button(text="右对齐弹出", variant="filled"),
                        menu=items,
                        placement="bottomRight",
                        on_select=lambda key, item: report(key),
                    ),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Text(text="2  悬停触发", font_size=18, strong=True),
            SizedBox(height=12),
            Dropdown(
                child=Button(text="悬停展开菜单"),
                menu=items,
                trigger="hover",
                placement="bottom",
                on_select=lambda key, item: report(key),
            ),
            SizedBox(height=30),
            Text(text="3  受控 open（open / on_open_change）", font_size=18, strong=True),
            SizedBox(height=12),
            Row(
                children=[
                    controlled_dropdown,
                    SizedBox(width=12),
                    Button(text="打开菜单", on_click=lambda e: set_controlled(True)),
                    SizedBox(width=8),
                    Button(text="关闭菜单", on_click=lambda e: set_controlled(False)),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Text(text="4  级联子菜单（悬停父项向右展开）", font_size=18, strong=True),
            SizedBox(height=12),
            Dropdown(
                child=Button(text="更多操作（含子菜单）"),
                menu=nested_items,
                menu_width=180,
                placement="bottomLeft",
                on_select=lambda key, item: report(key),
                on_title_click=lambda info: set_selected(f"点击的子菜单标题：{info['key']}"),
            ),
            SizedBox(height=30),
            Text(text="5  长列表面板内滚动（25 项）", font_size=18, strong=True),
            SizedBox(height=12),
            Dropdown(
                child=Button(text="长列表", variant="filled"),
                menu=long_items,
                placement="bottomLeft",
                on_select=lambda key, item: report(key),
            ),
            SizedBox(height=30),
            Text(text=selected, color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=8,
        cross_axis_align="start",
    )

    window = Window(
        title="Dropdown 下拉菜单",
        width=760,
        height=560,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Dropdown 下拉菜单演示")
    print("=" * 70)
    print("演示内容：")
    print("  1. 点击触发：danger / disabled / divided 菜单项")
    print("  2. 悬停触发（移出后延迟关闭）")
    print("  3. 受控 open + placement")
    print("  4. 级联子菜单：悬停父项向右展开，可多级嵌套")
    print("  5. 长列表：面板高度收敛到锚点可用空间，内部滚动")
    print("  6. 子菜单标题点击：on_title_click 回调（含级联层）")
    print("  7. 键盘：打开后焦点进入菜单，↑↓ 移动、→ 展开、← 收起、")
    print("     Enter 选中、Esc 先收级联再关面板")
    print("=" * 70)
    create_demo_window().run()
