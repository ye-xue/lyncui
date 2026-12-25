#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Form.List 动态字段完整功能演示
展示联系人动态增删、规格明细（InputNumber + Select）、行移动与列表级校验
"""

from lyncui import create_signal
from lyncui.ui import (
    Button,
    Column,
    Form,
    FormItem,
    FormList,
    Input,
    InputNumber,
    ListView,
    Row,
    Select,
    SizedBox,
    Text,
    Window,
)


def create_demo_window():
    result_text, set_result_text = create_signal("（尚未提交）")

    def contacts_builder(fields, ops):
        rows = []
        for field in fields:
            rows.append(
                Row(
                    children=[
                        FormItem(
                            name=field.name_path + ("name",),
                            label=f"联系人 {field.index + 1}",
                            rules=[{"required": True, "message": "请输入联系人姓名"}],
                            child=Input(placeholder="姓名"),
                        ),
                        FormItem(
                            name=field.name_path + ("phone",),
                            label="电话",
                            child=Input(placeholder="手机号"),
                        ),
                        FormItem(
                            label=" ",
                            child=Row(
                                children=[
                                    Button(
                                        text="上移",
                                        size="small",
                                        on_click=lambda e, i=field.index: ops.move(i, max(0, i - 1)),
                                    ),
                                    Button(
                                        text="删除",
                                        size="small",
                                        color="danger",
                                        on_click=lambda e, i=field.index: ops.remove(i),
                                    ),
                                ],
                                spacing=8,
                                main_axis_size="min",
                            ),
                        ),
                    ],
                    spacing=12,
                    cross_axis_align="start",
                )
            )
        rows.append(Button(text="新增联系人", type="primary", on_click=lambda e: ops.add()))
        return Column(children=rows, spacing=12)

    def specs_builder(fields, ops):
        rows = []
        for field in fields:
            rows.append(
                Row(
                    children=[
                        FormItem(
                            name=field.name_path + ("sku",),
                            label=f"规格 {field.index + 1}",
                            rules=[{"required": True, "message": "请选择规格"}],
                            child=Select(
                                options=[
                                    {"label": "S", "value": "S"},
                                    {"label": "M", "value": "M"},
                                    {"label": "L", "value": "L"},
                                    {"label": "XL", "value": "XL"},
                                ],
                                placeholder="规格",
                            ),
                        ),
                        FormItem(
                            name=field.name_path + ("count",),
                            label="数量",
                            rules=[{"min": 1, "message": "数量至少为 1"}],
                            child=InputNumber(value=1, min=0, max=99),
                        ),
                        FormItem(
                            label=" ",
                            child=Button(
                                text="删除",
                                size="small",
                                on_click=lambda e, i=field.index: ops.remove(i),
                            ),
                        ),
                    ],
                    spacing=12,
                    cross_axis_align="start",
                )
            )
        rows.append(Button(text="新增规格", on_click=lambda e: ops.add()))
        return Column(children=rows, spacing=12)

    def on_finish(values):
        set_result_text(f"提交成功：{values}")

    def on_finish_failed(errors):
        set_result_text(f"校验失败：{errors}")

    form = Form(
        initial_values={"users": [{"name": "张三", "phone": "13800000000"}]},
        on_finish=on_finish,
        on_finish_failed=on_finish_failed,
        children=[
            Text(text="1 联系人（动态增删 / 上移 / 列表级最少一行）", font_size=16, strong=True),
            FormList(
                name="users",
                builder=contacts_builder,
                rules=[{"min": 1, "message": "至少保留一位联系人"}],
            ),
            SizedBox(height=20),
            Text(text="2 规格明细（InputNumber + Select）", font_size=16, strong=True),
            FormList(
                name="specs",
                builder=specs_builder,
                initial_value=[{"sku": "M", "count": 2}],
            ),
            SizedBox(height=16),
            Row(
                children=[
                    Button(
                        text="提交表单",
                        type="primary",
                        on_click=lambda e: form.submit(),
                    ),
                    Text(text=result_text, color="info"),
                ],
                spacing=16,
            ),
        ],
        spacing=16,
    )

    content = Column(
        children=[
            Text(text="Form.List 动态字段完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="动态增删 / 移动行，列表级规则与 NamePath 嵌套字段", color="info", font_size=14),
            SizedBox(height=20),
            form,
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Form.List 动态字段完整演示",
        width=900,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Form.List 动态字段完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 联系人动态增删 / 上移 / 最少一行")
    print("  2. 规格明细（InputNumber + Select）")
    print("  3. 提交表单（字段 + 列表级校验）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
