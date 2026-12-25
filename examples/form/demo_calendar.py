#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Calendar / TimePanel 公开组件演示

展示内联月历与时间列面板的 value / on_change 友好 API。
"""

from datetime import date, time

from lyncui.ui import (
    Calendar,
    Column,
    ListView,
    Row,
    SizedBox,
    Text,
    TimePanel,
    Window,
)


def create_demo_window():
    date_label = Text(text="选中日期：2024-06-15")

    def on_date_change(value: date):
        date_label.text = f"选中日期：{value:%Y-%m-%d}"

    calendar = Calendar(value=date(2024, 6, 15), on_change=on_date_change)

    time_label = Text(text="选中时间：13:45:00")

    def on_time_change(value: time):
        time_label.text = f"选中时间：{value:%H:%M:%S}"

    time_panel = TimePanel(value=time(13, 45, 0), format="HH:mm:ss", on_change=on_time_change)

    content = Column(
        children=[
            Text(text="Calendar / TimePanel 公开组件演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="两者都可独立使用：Calendar 支持 min_date / max_date，TimePanel 支持 format 与步长", color="info", font_size=14),
            SizedBox(height=20),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="1  内联月历", font_size=18, strong=True),
                            SizedBox(height=10),
                            calendar,
                            SizedBox(height=8),
                            date_label,
                        ]
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="2  时间列", font_size=18, strong=True),
                            SizedBox(height=10),
                            time_panel,
                            SizedBox(height=8),
                            time_label,
                        ]
                    ),
                ]
            ),
        ]
    )

    return Window(
        title="Calendar / TimePanel 演示",
        width=760,
        height=560,
        children=[ListView(padding=20, child=content)],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("-> Calendar / TimePanel 公开组件演示")
    print("=" * 70)
    create_demo_window().run()
