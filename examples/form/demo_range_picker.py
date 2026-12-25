#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
RangePicker 日期区间选择演示
展示双月历同面板选择、disabled_date、presets 与 allow_clear
"""

from datetime import date, timedelta

from lyncui import create_signal
from lyncui.ui import Button, Column, Form, FormItem, ListView, RangePicker, SizedBox, Text, Window


def create_demo_window():
    result, set_result = create_signal("尚未选择区间")

    def report(start: str, end: str):
        set_result(f"已选择：{start or '空'} ~ {end or '空'}")

    today = date.today()
    default_range = (str(today.replace(day=1)), str(today))

    def days_ago(days: int) -> date:
        return today - timedelta(days=days)

    basic_picker = RangePicker(
        value=default_range,
        placeholder=("开始日期", "结束日期"),
        on_change=report,
        presets=[
            {"label": "最近 7 天", "value": (days_ago(6), today)},
            {"label": "最近 30 天", "value": (days_ago(29), today)},
            {"label": "本月", "value": (today.replace(day=1), today)},
        ],
    )

    weekend_picker = RangePicker(
        disabled_date=lambda day: day.weekday() >= 5,
        placeholder=("开始日期（工作日）", "结束日期（工作日）"),
        on_change=report,
    )

    form = Form(
        initial_values={"period": ("", "")},
        on_finish=lambda values: set_result(f"提交成功：{values['period']}"),
        on_finish_failed=lambda errors: set_result(f"校验失败：{errors}"),
        children=[
            FormItem(
                name="period",
                label="统计周期",
                rules=[{"required": True, "message": "请选择统计周期"}],
                child=RangePicker(presets=[{"label": "本月", "value": (today.replace(day=1), today)}]),
            ),
            Button(text="校验并提交", type="primary", on_click=lambda e: form.submit()),
        ],
    )

    content = Column(
        children=[
            Text(text="RangePicker 日期区间选择", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="双月历同面板 / 预设区间 / 禁用日期 / 可清空 / Form 集成", color="info", font_size=14),
            SizedBox(height=24),
            Text(text="1  基础区间选择（presets + allow_clear）", font_size=18, strong=True),
            SizedBox(height=12),
            basic_picker,
            SizedBox(height=10),
            Text(text=result, color="info", font_size=12),
            SizedBox(height=30),
            Text(text="2  禁用周末（disabled_date）", font_size=18, strong=True),
            SizedBox(height=12),
            weekend_picker,
            SizedBox(height=30),
            Text(text="3  Form 集成（required 校验 + 值收集）", font_size=18, strong=True),
            SizedBox(height=12),
            form,
            SizedBox(height=10),
            Text(text=result, color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=8,
        cross_axis_align="stretch",
    )

    window = Window(
        title="RangePicker 日期区间选择",
        width=820,
        height=760,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("RangePicker 日期区间选择演示")
    print("=" * 70)
    print("演示内容：")
    print("  1. 双月历同面板选择区间，presets 预设与清空")
    print("  2. disabled_date 禁用周末")
    print("  3. Form / FormItem 集成：required 校验与值收集")
    print("=" * 70)
    create_demo_window().run()
