#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
TimePicker 时间选择器组件完整功能演示
展示时间列选择、12 小时制、步长、不同尺寸等效果
"""

from lyncui.ui import Column, ComponentSize, ListView, Row, SizedBox, Text, TimePicker, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="TimePicker 时间选择器组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示时间列选择、12 小时制、步长、不同尺寸等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础时间选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击打开时间列面板选择；也可聚焦后直接键入 HH:mm:ss 并回车（支持输入法），失焦自动提交", color="info", font_size=12),
            SizedBox(height=15),
            TimePicker(placeholder="请选择时间"),
            SizedBox(height=30),
            Text(text="2  带默认值的时间选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 value 设置默认时间（HH:mm:ss）", color="info", font_size=12),
            SizedBox(height=15),
            TimePicker(value="09:30:00"),
            SizedBox(height=30),
            Text(text="3  仅时分 / 12 小时制（format 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text='format="HH:mm" 显示时/分两列；format="hh:mm A" 显示 12 小时制 + AM/PM 列', color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Text(text="HH:mm:"),
                            SizedBox(width=10),
                            TimePicker(value="13:45", format="HH:mm"),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="hh:mm A:"),
                            SizedBox(width=10),
                            TimePicker(value="13:45", format="hh:mm A"),
                        ]
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  步长（hour_step / minute_step）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="按步长生成候选值，便于整点/刻钟等快捷选择", color="info", font_size=12),
            SizedBox(height=15),
            TimePicker(value="00:00:00", hour_step=1, minute_step=15),
            SizedBox(height=30),
            Text(text="5  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（height/font_size）；面板列宽/行高固定对齐 antd", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Text(text="Small:", font_size=12),
                            SizedBox(width=10),
                            TimePicker(value="08:00:00", size="small"),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="Medium:"),
                            SizedBox(width=10),
                            TimePicker(value="08:00:00"),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="Large:"),
                            SizedBox(width=10),
                            TimePicker(value="08:00:00", size=ComponentSize.LARGE),
                        ]
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  确认与此刻（need_confirm / show_now）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="need_confirm=True 点“确定”提交；show_now=False 隐藏“此刻”", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    TimePicker(value="09:30:00", need_confirm=True),
                    SizedBox(height=10),
                    TimePicker(value="09:30:00", show_now=False),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="上班打卡 / 会议开始时间 / 提醒时间", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="上班时间：", font_size=14, strong=True),
                    SizedBox(height=8),
                    TimePicker(value="09:00:00"),
                    SizedBox(height=15),
                    Text(text="会议开始：", font_size=14, strong=True),
                    SizedBox(height=8),
                    TimePicker(value="14:30:00"),
                    SizedBox(height=15),
                    Text(text="提醒时间：", font_size=14, strong=True),
                    SizedBox(height=8),
                    TimePicker(placeholder="任意时间"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="8  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用时间选择器，无法打开面板", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="禁用的时间选择器："),
                    SizedBox(height=8),
                    TimePicker(placeholder="已被禁用，无法选择", disabled=True),
                    SizedBox(height=15),
                    Text(text="带默认值的禁用时间选择器："),
                    SizedBox(height=8),
                    TimePicker(value="18:00:00", disabled=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="TimePicker 时间选择器组件完整演示",
        width=800,
        height=820,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("TimePicker 时间选择器组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础时间选择")
    print("  2. 带默认值的时间选择")
    print("  3. 仅时分 / 12 小时制")
    print("  4. 步长（hour_step / minute_step）")
    print("  5. 不同尺寸 - small/medium/large")
    print("  6. 实际应用场景")
    print("  7. 禁用状态 - 不可打开面板")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
