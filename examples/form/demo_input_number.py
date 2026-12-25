#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
InputNumber 数字输入框演示
展示步进器、min/max/step/precision、formatter/parser、前后缀与尺寸
"""

from lyncui import create_signal
from lyncui.ui import Column, InputNumber, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    result, set_result = create_signal("尚未修改")

    def report(label):
        def handler(value):
            set_result(f"{label}: {value}")

        return handler

    content = Column(
        children=[
            Text(text="InputNumber 数字输入框", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="步进器 / min-max-step / precision / formatter-parser / prefix-suffix", color="info", font_size=14),
            SizedBox(height=24),
            Text(text="1  基础步进（min=0, max=10, step=1）", font_size=18, strong=True),
            SizedBox(height=12),
            InputNumber(value=3, min=0, max=10, on_change=report("基础")),
            SizedBox(height=30),
            Text(text="2  小数精度（precision=2, step=0.01）", font_size=18, strong=True),
            SizedBox(height=12),
            InputNumber(value=1.25, min=0, max=100, step=0.01, precision=2, on_change=report("小数")),
            SizedBox(height=30),
            Text(text="3  金额（formatter 千分位 + parser 去分隔符）", font_size=18, strong=True),
            SizedBox(height=12),
            InputNumber(
                value=1234.5,
                min=0,
                max=1000000,
                step=100,
                precision=2,
                prefix=Text(text="¥", color="info"),
                suffix=Text(text="元", color="info"),
                formatter=lambda text: f"{float(text):,.2f}",
                parser=lambda text: text.replace(",", ""),
                on_change=report("金额"),
            ),
            SizedBox(height=30),
            Text(text="4  尺寸与外观（对齐 Input 的 size / variant）", font_size=18, strong=True),
            SizedBox(height=12),
            Row(
                children=[
                    InputNumber(value=1, size="small"),
                    SizedBox(width=12),
                    InputNumber(value=2),
                    SizedBox(width=12),
                    InputNumber(value=3, size="large"),
                    SizedBox(width=12),
                    InputNumber(value=4, variant="borderless"),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Text(text="5  禁用 / 只读 / 无步进按钮", font_size=18, strong=True),
            SizedBox(height=12),
            Row(
                children=[
                    InputNumber(value=5, disabled=True),
                    SizedBox(width=12),
                    InputNumber(value=6, read_only=True),
                    SizedBox(width=12),
                    InputNumber(value=7, controls=False),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Text(text=result, color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=8,
        cross_axis_align="stretch",
    )

    window = Window(
        title="InputNumber 数字输入框",
        width=720,
        height=720,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("InputNumber 数字输入框演示")
    print("=" * 70)
    print("演示内容：")
    print("  1. 步进器 + min/max/step")
    print("  2. 小数精度 precision")
    print("  3. formatter/parser 千分位与金额")
    print("  4. size / variant / prefix / suffix")
    print("  5. disabled / read_only / controls=False")
    print("=" * 70)
    create_demo_window().run()
