#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Radio 单选按钮组件完整功能演示
展示 RadioGroup 互斥选择、禁用、自定义颜色等效果
"""

from lyncui.ui import Column, ComponentSize, ListView, Radio, RadioButton, RadioGroup, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Radio 单选按钮组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示 RadioGroup 互斥选择、禁用等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础单选组", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="RadioGroup 作为容器，Radio 作为子组件", color="info", font_size=12),
            SizedBox(height=15),
            RadioGroup(
                value="a",
                children=[
                    Radio(text="选项 A", value="a"),
                    SizedBox(height=8),
                    Radio(text="选项 B", value="b"),
                    SizedBox(height=8),
                    Radio(text="选项 C", value="c"),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  带禁用选项的单选组", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用指定选项", color="info", font_size=12),
            SizedBox(height=15),
            RadioGroup(
                value="x1",
                children=[
                    Radio(text="选项 1（可用）", value="x1"),
                    SizedBox(height=8),
                    Radio(text="选项 2（禁用）", value="x2", disabled=True),
                    SizedBox(height=8),
                    Radio(text="选项 3（可用）", value="x3"),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  不同尺寸", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="font_size 调整文字，dot_size 调整指示器，也可从 RadioGroup 统一设置", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="仅调整 font_size：", font_size=14, strong=True),
                    SizedBox(height=5),
                    RadioGroup(
                        value="s",
                        children=[
                            Radio(text="小字号 (Small)", value="s", font_size=12),
                            SizedBox(height=5),
                            Radio(text="默认字号", value="d"),
                            SizedBox(height=5),
                            Radio(text="大字号 (Large)", value="l", font_size=18),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="仅调整 dot_size：", font_size=14, strong=True),
                    SizedBox(height=5),
                    RadioGroup(
                        value="dd",
                        children=[
                            Radio(text="小圆点 (Small)", value="ss", dot_size=12),
                            SizedBox(height=5),
                            Radio(text="默认圆点", value="dd"),
                            SizedBox(height=5),
                            Radio(text="大圆点 (Large)", value="ll", dot_size=24),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="同时调整 font_size + dot_size：", font_size=14, strong=True),
                    SizedBox(height=5),
                    RadioGroup(
                        value="def",
                        children=[
                            Radio(text="迷你组合 (Mini)", value="mini", font_size=12, dot_size=10),
                            SizedBox(height=5),
                            Radio(text="默认组合", value="def"),
                            SizedBox(height=5),
                            Radio(text="超大组合 (Large)", value="big", font_size=20, dot_size=28),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="从 RadioGroup 级联默认值：", font_size=14, strong=True),
                    SizedBox(height=5),
                    RadioGroup(
                        value="md",
                        dot_size=20,
                        font_size=16,
                        children=[
                            Radio(text="中等圆点+大字号 (Group 级联)", value="md"),
                            SizedBox(height=5),
                            Radio(text="子组件覆盖 font_size", value="ov", font_size=12),
                            SizedBox(height=5),
                            Radio(text="子组件覆盖 dot_size", value="ov2", dot_size=28),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="size 三档（Radio 自身 size）：", font_size=14, strong=True),
                    SizedBox(height=5),
                    Column(
                        children=[
                            Radio(text="Small (size=small)", value="sz_s", size="small"),
                            SizedBox(height=5),
                            Radio(text="Medium（默认档）", value="sz_d"),
                            SizedBox(height=5),
                            Radio(text="Large (size=large)", value="sz_l", size=ComponentSize.LARGE),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="RadioGroup 组级 size 级联（子组件可覆盖）：", font_size=14, strong=True),
                    SizedBox(height=5),
                    RadioGroup(
                        value="gs1",
                        size="large",
                        children=[
                            Radio(text="组级 size=large 继承", value="gs1"),
                            SizedBox(height=5),
                            # 子组件 size 优先于组级（§17 档位链：自身 > 组）
                            Radio(text="子组件覆盖为 small", value="gs2", size="small"),
                            SizedBox(height=5),
                            Radio(text="组级 large + dot_size 覆盖", value="gs3", dot_size=24),
                        ],
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="常见选择场景", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="性别选择：", font_size=14, strong=True),
                    SizedBox(height=8),
                    RadioGroup(
                        value="male",
                        children=[
                            Radio(text="男", value="male"),
                            SizedBox(height=5),
                            Radio(text="女", value="female"),
                        ],
                    ),
                    SizedBox(height=15),
                    Text(text="支付方式：", font_size=14, strong=True),
                    SizedBox(height=8),
                    RadioGroup(
                        value="wxpay",
                        children=[
                            Radio(text="微信支付", value="wxpay"),
                            SizedBox(height=5),
                            Radio(text="支付宝", value="alipay"),
                            SizedBox(height=5),
                            Radio(text="银行卡", value="card"),
                        ],
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="options 数组 + 按钮式单选", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="RadioGroup(options=[...])；option_type=button 或 RadioButton 呈现分段按钮", color="info", font_size=12),
            SizedBox(height=12),
            RadioGroup(
                value="b",
                options=[
                    {"label": "选项 A", "value": "a"},
                    {"label": "选项 B", "value": "b"},
                    {"label": "选项 C", "value": "c", "disabled": True},
                ],
            ),
            SizedBox(height=12),
            RadioGroup(value="a", option_type="button", spacing=0, options=["按钮 A", "按钮 B", "按钮 C"]),
            SizedBox(height=12),
            RadioGroup(
                value="x",
                spacing=0,
                children=[RadioButton(text="自定义 X", value="x"), RadioButton(text="自定义 Y", value="y")],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Radio 单选按钮组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Radio 单选按钮组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础单选组 - RadioGroup 互斥选择")
    print("  2. 带禁用选项的单选组")
    print("  3. 不同尺寸（含 RadioGroup 级联默认值）")
    print("  4. 实际应用场景")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
