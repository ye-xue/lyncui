#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Checkbox 复选框组件完整功能演示
展示选中/未选中、半选状态、禁用、自定义标签、CheckboxGroup 组管理与全选联动等效果
"""

from lyncui.ui import Checkbox, CheckboxGroup, Column, ComponentSize, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Checkbox 复选框组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示选中/未选中、半选、禁用、CheckboxGroup 组管理与全选联动等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础复选框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="选中和未选中状态", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Checkbox(text="未选中", checked=False),
                    SizedBox(height=8),
                    Checkbox(text="已选中", checked=True),
                    SizedBox(height=8),
                    Checkbox(text="半选状态", indeterminate=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="2  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用复选框", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Checkbox(text="禁用未选中", checked=False, disabled=True),
                    SizedBox(height=8),
                    Checkbox(text="禁用已选中", checked=True, disabled=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（checkbox_size/font_size）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Checkbox(text="Small (size=small)", checked=True, size="small"),
                    SizedBox(height=8),
                    Checkbox(text="Medium（默认档）", checked=True),
                    SizedBox(height=8),
                    Checkbox(text="Large (size=large)", checked=True, size=ComponentSize.LARGE),
                    SizedBox(height=8),
                    # 具体值优先于 size 档位（§17）：档位 small + 覆盖方框尺寸
                    Checkbox(text="Small + box_size=18", checked=True, size="small", box_size=18),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  CheckboxGroup 组管理", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="value 为选中值列表，on_change 返回列表；子 Checkbox 通过 value 标识选项", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="兴趣爱好（初始选中：阅读、运动）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        value=["阅读", "运动"],
                        children=[
                            Checkbox(text="阅读", value="阅读"),
                            SizedBox(height=5),
                            Checkbox(text="音乐", value="音乐"),
                            SizedBox(height=5),
                            Checkbox(text="运动", value="运动"),
                            SizedBox(height=5),
                            Checkbox(text="旅行", value="旅行"),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="组级样式级联（size=large，子项可覆盖）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        size="large",
                        value=["b"],
                        children=[
                            Checkbox(text="继承组级 large", value="a"),
                            SizedBox(height=5),
                            # 子项 size 优先于组级（§17 档位链：自身 > 组）
                            Checkbox(text="子项覆盖为 small", value="b", size="small"),
                            SizedBox(height=5),
                            Checkbox(text="组级 large + box_size 覆盖", value="c", box_size=24),
                        ],
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  全选/半选联动（show_select_all）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="组自动在首位插入托管全选项，同步选中/半选/未选三态；点击全选即全选或清空", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="部分选中（全选项显示半选）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        value=["选项 A"],
                        show_select_all=True,
                        children=[
                            Checkbox(text="选项 A", value="选项 A"),
                            SizedBox(height=5),
                            Checkbox(text="选项 B", value="选项 B"),
                            SizedBox(height=5),
                            Checkbox(text="选项 C", value="选项 C"),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="全部选中（全选项显示勾选）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        value=["选项 A", "选项 B", "选项 C"],
                        show_select_all=True,
                        children=[
                            Checkbox(text="选项 A", value="选项 A"),
                            SizedBox(height=5),
                            Checkbox(text="选项 B", value="选项 B"),
                            SizedBox(height=5),
                            Checkbox(text="选项 C", value="选项 C"),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="全选 + 禁用子项：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        show_select_all=True,
                        select_all_label="全选（含禁用项）",
                        children=[
                            Checkbox(text="可用选项", value="可用选项"),
                            SizedBox(height=5),
                            Checkbox(text="禁用选项", value="禁用选项", disabled=True),
                        ],
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="常见多选场景", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="选择权限：", font_size=14, strong=True),
                    SizedBox(height=8),
                    CheckboxGroup(
                        value=["read"],
                        show_select_all=True,
                        select_all_label="全部权限",
                        children=[
                            Checkbox(text="查看权限", value="read"),
                            SizedBox(height=5),
                            Checkbox(text="编辑权限", value="write"),
                            SizedBox(height=5),
                            Checkbox(text="删除权限", value="delete"),
                            SizedBox(height=5),
                            Checkbox(text="管理权限", value="admin", disabled=True),
                        ],
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="options 数组快速构建", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="CheckboxGroup(options=[...])：字符串或 {label, value, checked, disabled} 字典", color="info", font_size=12),
            SizedBox(height=12),
            CheckboxGroup(value=["b"], options=["选项 A", "选项 B", "选项 C"]),
            SizedBox(height=12),
            CheckboxGroup(
                options=[
                    {"label": "已选中", "value": "checked", "checked": True},
                    {"label": "普通", "value": "normal"},
                    {"label": "禁用", "value": "disabled", "disabled": True},
                ]
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Checkbox 复选框组件完整演示",
        width=800,
        height=1100,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Checkbox 复选框组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础复选框 - 选中/未选中/半选")
    print("  2. 禁用状态")
    print("  3. 不同尺寸")
    print("  4. CheckboxGroup 组管理 - 值列表 + 样式级联")
    print("  5. 全选/半选联动 - show_select_all")
    print("  6. 实际应用场景")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
