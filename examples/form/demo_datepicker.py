#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
DatePicker 日期选择器组件完整功能演示
展示日期选择、年月切换、选中高亮等效果
"""

from lyncui.ui import Column, DatePicker, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="DatePicker 日期选择器组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示日期选择、年月切换、选中高亮等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础日期选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击打开日历面板选择；也可直接键入 YYYY-MM-DD 后回车（支持输入法）", color="info", font_size=12),
            SizedBox(height=15),
            DatePicker(
                placeholder="选择日期",
            ),
            SizedBox(height=30),
            Text(text="2  带默认值的日期选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 value 设置默认选中日期", color="info", font_size=12),
            SizedBox(height=15),
            DatePicker(
                value="2024-06-15",
                placeholder="选择日期",
            ),
            SizedBox(height=30),
            Text(text="3  日期时间选择（show_time=True）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="并入原 DateTimePicker：左侧月历 + 右侧时间列；默认需点“确定”提交", color="info", font_size=12),
            SizedBox(height=15),
            DatePicker(
                show_time=True,
                value="2024-06-15 13:45:30",
                placeholder="请选择日期时间",
            ),
            SizedBox(height=15),
            Text(text="need_confirm=False：日期 / 时间点选即时提交", color="info", font_size=12),
            SizedBox(height=8),
            DatePicker(
                show_time=True,
                need_confirm=False,
                placeholder="点选即时提交",
            ),
            SizedBox(height=30),
            Text(text="4  自定义占位文本", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 placeholder 自定义提示文字", color="info", font_size=12),
            SizedBox(height=15),
            DatePicker(
                placeholder="请选择出生日期",
            ),
            SizedBox(height=30),
            Text(text="5  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="常见日期选择场景", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="出生日期：", font_size=14, strong=True),
                    SizedBox(height=8),
                    DatePicker(
                        placeholder="选择出生日期",
                    ),
                    SizedBox(height=15),
                    Text(text="入职日期：", font_size=14, strong=True),
                    SizedBox(height=8),
                    DatePicker(
                        placeholder="选择入职日期",
                    ),
                    SizedBox(height=15),
                    Text(text="会议日期：", font_size=14, strong=True),
                    SizedBox(height=8),
                    DatePicker(
                        placeholder="选择会议日期",
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用日期选择器，无法打开面板", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="禁用的日期选择器："),
                    SizedBox(height=8),
                    DatePicker(
                        placeholder="已被禁用，无法选择",
                        disabled=True,
                    ),
                    SizedBox(height=15),
                    Text(text="带默认值的禁用日期选择器："),
                    SizedBox(height=8),
                    DatePicker(
                        value="2024-06-15",
                        disabled=True,
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="7  清空按钮（allow_clear）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="有值时 hover / 展开面板显示清空按钮；点击写回空字符串并触发 on_change", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="allow_clear=True（默认）"),
                    SizedBox(height=8),
                    DatePicker(value="2024-06-15", allow_clear=True),
                    SizedBox(height=15),
                    Text(text="allow_clear=False"),
                    SizedBox(height=8),
                    DatePicker(value="2024-06-15", allow_clear=False),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="DatePicker 日期选择器组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("DatePicker 日期选择器组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础日期选择")
    print("  2. 带默认值的日期选择")
    print("  3. 自定义占位文本")
    print("  4. 实际应用场景")
    print("  5. 禁用状态 - 不可点击选择")
    print("  6. 清空按钮 - allow_clear")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
