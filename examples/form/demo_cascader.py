#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Cascader 级联选择组件完整功能演示
展示省市区三级、多选分类、搜索、懒加载与任意层级选择
"""

from lyncui import create_signal
from lyncui.ui import (
    Cascader,
    Column,
    ListView,
    SizedBox,
    Text,
    Window,
)

REGIONS = [
    {
        "value": "zj",
        "label": "浙江",
        "children": [
            {
                "value": "hz",
                "label": "杭州",
                "children": [
                    {"value": "xh", "label": "西湖区", "is_leaf": True},
                    {"value": "yh", "label": "余杭区", "is_leaf": True},
                ],
            },
            {
                "value": "nb",
                "label": "宁波",
                "children": [
                    {"value": "hs", "label": "海曙区", "is_leaf": True},
                    {"value": "bl", "label": "北仑区", "is_leaf": True},
                ],
            },
        ],
    },
    {
        "value": "js",
        "label": "江苏",
        "children": [
            {
                "value": "nj",
                "label": "南京",
                "children": [
                    {"value": "gl", "label": "鼓楼区", "is_leaf": True},
                    {"value": "xw", "label": "玄武区", "is_leaf": True},
                ],
            },
            {
                "value": "sz",
                "label": "苏州",
                "children": [
                    {"value": "gs", "label": "姑苏区", "is_leaf": True},
                ],
            },
        ],
    },
]

CATEGORIES = [
    {
        "value": "digital",
        "label": "数码",
        "children": [
            {"value": "phone", "label": "手机", "is_leaf": True},
            {"value": "laptop", "label": "笔记本", "is_leaf": True},
            {"value": "audio", "label": "音频", "is_leaf": True},
        ],
    },
    {
        "value": "home",
        "label": "家居",
        "children": [
            {"value": "desk", "label": "桌椅", "is_leaf": True},
            {"value": "light", "label": "灯具", "is_leaf": True},
        ],
    },
]

LAZY_ROOTS = [
    {"value": "org", "label": "华东大区"},
    {"value": "org2", "label": "华南大区"},
]


def _load_departments(selected):
    root = selected[-1].label if selected else ""
    return [
        {"value": f"{selected[-1].value}-sub{i}", "label": f"{root} - 部门 {i}", "is_leaf": True}
        for i in range(1, 4)
    ]


def create_demo_window():
    result_text, set_result_text = create_signal("（尚未选择）")

    def on_region_change(value, options):
        if value:
            set_result_text("/".join(opt.label for opt in options))
        else:
            set_result_text("（已清空）")

    content = Column(
        children=[
            Text(text="Cascader 级联选择组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="省市区 / 多级分类的逐级选择", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  省市区三级", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="单选：点击叶子后写值并关闭；触发器显示完整路径", color="info", font_size=12),
            SizedBox(height=15),
            Cascader(options=REGIONS, placeholder="请选择省/市/区", on_change=on_region_change),
            SizedBox(height=10),
            Text(text=result_text(), color="info"),
            SizedBox(height=30),
            Text(text="2  多选分类", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="multiple=True：叶子前显示复选框，触发器中 Tag 展示，max_tag_count 折叠为 +N", color="info", font_size=12),
            SizedBox(height=15),
            Cascader(
                options=CATEGORIES,
                multiple=True,
                max_tag_count=2,
                allow_clear=True,
                value=[["digital", "phone"], ["home", "desk"]],
            ),
            SizedBox(height=30),
            Text(text="3  搜索", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_search=True：输入关键字后平铺匹配路径", color="info", font_size=12),
            SizedBox(height=15),
            Cascader(options=REGIONS, show_search=True, placeholder="搜索城市或区县"),
            SizedBox(height=30),
            Text(text="4  懒加载", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="load_data：展开未加载节点时异步获取子级（模拟 0.3 秒）", color="info", font_size=12),
            SizedBox(height=15),
            Cascader(options=LAZY_ROOTS, load_data=_load_departments, placeholder="请选择部门"),
            SizedBox(height=30),
            Text(text="5  任意层级可选", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="change_on_select=True：点击非叶子层级也立即写值", color="info", font_size=12),
            SizedBox(height=15),
            Cascader(options=REGIONS, change_on_select=True, placeholder="可选择任意层级"),
            SizedBox(height=30),
            Text(text="6  禁用与状态", font_size=18, strong=True),
            SizedBox(height=15),
            Cascader(options=REGIONS, disabled=True, value=["zj", "hz"]),
            SizedBox(height=12),
            Cascader(options=REGIONS, status="error", placeholder="错误状态"),
            SizedBox(height=12),
            Cascader(options=REGIONS, status="warning", placeholder="警告状态"),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Cascader 级联选择组件完整演示",
        width=900,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Cascader 级联选择组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 省市区三级")
    print("  2. 多选分类")
    print("  3. 搜索")
    print("  4. 懒加载")
    print("  5. 任意层级可选")
    print("  6. 禁用与状态")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
