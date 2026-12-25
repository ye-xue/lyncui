#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Select 下拉选择组件完整功能演示
展示基础选择、禁用选项、占位文本、不同尺寸等效果
"""

from lyncui import create_signal
from lyncui.ui import Button, Column, ComponentSize, ListView, Row, Select, SelectOption, SizedBox, Text, Window


def _build_remote_select(remote_users):
    user_select = Select(options=[], show_search=True, placeholder="输入姓名搜索")

    def search(query: str):
        matched = [name for name in remote_users if query.lower() in name.lower()]
        user_select.options = [SelectOption(name, name) for name in matched] if query else []

    user_select.on_search = search
    return user_select


def _build_controlled_select():
    open_state, set_open = create_signal(False)
    select = Select(
        options=[{"label": '选项 A', "value": 'a'}, {"label": '选项 B', "value": 'b'}],
        open=open_state,
        on_open_change=set_open,
        placeholder="受控开关",
    )
    return Row(
        children=[
            select,
            SizedBox(width=12),
            Button(text="打开", on_click=lambda e: set_open(True)),
            SizedBox(width=8),
            Button(text="关闭", on_click=lambda e: set_open(False)),
        ],
        spacing=0,
    )


def create_demo_window():
    focus_select = Select(
        options=[{"label": "选项 A", "value": "a"}, {"label": "选项 B", "value": "b"}],
        placeholder="点击按钮聚焦",
    )
    content = Column(
        children=[
            Text(text="Select 下拉选择组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础选择、禁用选项、占位文本、不同尺寸等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础下拉选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击展开选项列表", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[
                    SelectOption("选项 A", "a"),
                    SelectOption("选项 B", "b"),
                    SelectOption("选项 C", "c"),
                ],
                placeholder="请选择一个选项",
            ),
            SizedBox(height=30),
            Text(text="2  简单列表选项", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="直接使用字符串列表", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '苹果', "value": '苹果'}, {"label": '香蕉', "value": '香蕉'}, {"label": '橘子', "value": '橘子'}, {"label": '西瓜', "value": '西瓜'}, {"label": '草莓', "value": '草莓'}],
                placeholder="请选择水果",
            ),
            SizedBox(height=30),
            Text(text="3  禁用选项", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用指定选项", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[
                    SelectOption("可用选项", "a"),
                    SelectOption("禁用选项", "b", disabled=True),
                    SelectOption("另一个可用选项", "c"),
                    SelectOption("已禁用", "d", disabled=True),
                ],
                placeholder="请选择",
            ),
            SizedBox(height=30),
            Text(text="4  不同尺寸（size 参数）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档尺寸由主题 token 驱动（height/font_size/option_height）；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Row(
                        children=[
                            Text(text="Small:", font_size=12),
                            SizedBox(width=10),
                            Select(options=[{"label": '小尺寸', "value": '小尺寸'}], size="small"),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="Medium:"),
                            SizedBox(width=10),
                            Select(options=[{"label": '默认尺寸', "value": '默认尺寸'}]),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="Large:"),
                            SizedBox(width=10),
                            Select(options=[{"label": '大尺寸', "value": '大尺寸'}], size=ComponentSize.LARGE),
                        ]
                    ),
                    SizedBox(height=10),
                    Row(
                        children=[
                            Text(text="覆盖:"),
                            SizedBox(width=10),
                            # 具体值优先于 size 档位（§17）：档位 large 的字号 + 覆盖高度 48
                            Select(options=[{"label": 'Large + height=48', "value": 'Large + height=48'}], size="large", height=48),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="5  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="常见下拉选择场景", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="选择城市：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Select(
                        options=[{"label": '北京', "value": '北京'}, {"label": '上海', "value": '上海'}, {"label": '广州', "value": '广州'}, {"label": '深圳', "value": '深圳'}, {"label": '杭州', "value": '杭州'}],
                        placeholder="请选择城市",
                    ),
                    SizedBox(height=15),
                    Text(text="选择日期：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Select(
                        options=[{"label": '2024-01', "value": '2024-01'}, {"label": '2024-02', "value": '2024-02'}, {"label": '2024-03', "value": '2024-03'}, {"label": '2024-04', "value": '2024-04'}],
                        placeholder="请选择月份",
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="6  可搜索过滤", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_search=True 启用输入文字过滤功能", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '北京', "value": '北京'}, {"label": '上海', "value": '上海'}, {"label": '广州', "value": '广州'}, {"label": '深圳', "value": '深圳'}, {"label": '杭州', "value": '杭州'}, {"label": '南京', "value": '南京'}, {"label": '成都', "value": '成都'}, {"label": '武汉', "value": '武汉'}, {"label": '西安', "value": '西安'}, {"label": '重庆', "value": '重庆'}, {"label": '长沙', "value": '长沙'}, {"label": '郑州', "value": '郑州'}, {"label": '苏州', "value": '苏州'}, {"label": '天津', "value": '天津'}, {"label": '青岛', "value": '青岛'}, {"label": '大连', "value": '大连'}, {"label": '厦门', "value": '厦门'}, {"label": '福州', "value": '福州'}, {"label": '合肥', "value": '合肥'}, {"label": '昆明', "value": '昆明'}],
                placeholder="输入关键字过滤城市...",
                show_search=True,
            ),
            SizedBox(height=30),
            Text(text="7  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用整个下拉选择器，无法点击展开", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="禁用的下拉选择器："),
                    SizedBox(height=8),
                    Select(
                        options=[{"label": '选项 A', "value": '选项 A'}, {"label": '选项 B', "value": '选项 B'}, {"label": '选项 C', "value": '选项 C'}],
                        placeholder="已被禁用，无法选择",
                        disabled=True,
                    ),
                    SizedBox(height=15),
                    Text(text="禁用 + 可搜索过滤："),
                    SizedBox(height=8),
                    Select(
                        options=[{"label": '选项 A', "value": '选项 A'}, {"label": '选项 B', "value": '选项 B'}, {"label": '选项 C', "value": '选项 C'}],
                        value="选项 B",
                        placeholder="禁用且不可搜索",
                        show_search=True,
                        disabled=True,
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 7b. 焦点与键盘 ==========
            Text(text="7b 焦点与键盘", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击按钮聚焦选择器；也可反复按 Tab 键移动焦点", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    focus_select,
                    SizedBox(width=12),
                    Button(text="聚焦选择器", on_click=lambda e: focus_select.request_focus()),
                ]
            ),
            SizedBox(height=30),
            Text(text="8  长列表滚动选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="选项超过 max_visible_items（默认 6）时面板固定高度，滚动条 + 滚轮 + 键盘上下键可选全部选项", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": f"城市 {i:02d}", "value": f"城市 {i:02d}"} for i in range(1, 21)],
                placeholder="滚动查看 20 个城市",
            ),
            SizedBox(height=15),
            Select(
                options=[{"label": f"选项 {i}", "value": f"选项 {i}"} for i in range(1, 31)],
                placeholder="max_visible_items=4 的紧凑视口（30 项）",
                max_visible_items=4,
            ),
            SizedBox(height=30),
            Text(text="9  长文本选项（省略号 + 悬停提示）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="选项/选中值超出宽度时单行截断显示「…」，鼠标悬停显示完整文本（对齐 antd 默认行为）", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '中华人民共和国北京市海淀区中关村大街一号院', "value": '中华人民共和国北京市海淀区中关村大街一号院'}, {"label": '上海市浦东新区世纪大道某某某某号大厦', "value": '上海市浦东新区世纪大道某某某某号大厦'}, {"label": '广东省深圳市南山区科技园某某路某某号', "value": '广东省深圳市南山区科技园某某路某某号'}, {"label": '短选项', "value": '短选项'}],
                placeholder="悬停查看完整文本",
            ),
            SizedBox(height=30),
            Text(text="10  多选（mode=\"multiple\"）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="选中值以标签展示；标签带 × 关闭按钮（点击删除该项）；再次点击选项取消选中；退格删除最后一个标签；max_tag_count 限制标签数", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '苹果', "value": 'apple'}, {"label": '香蕉', "value": 'banana'}, {"label": '橘子', "value": 'orange'}, {"label": '西瓜', "value": 'watermelon'}, {"label": '草莓', "value": 'strawberry'}],
                value=["apple", "banana"],
                mode="multiple",
                placeholder="请选择水果（可多选）",
                max_tag_count=3,
                allow_clear=True,
            ),
            SizedBox(height=30),
            Text(text="11  标签模式（mode=\"tags\"，可搜索创建）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="输入关键字后回车创建新标签；已有选项直接选择；标签带 × 关闭按钮", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": 'Python', "value": 'Python'}, {"label": 'Rust', "value": 'Rust'}, {"label": 'Go', "value": 'Go'}],
                mode="tags",
                show_search=True,
                allow_clear=True,
                placeholder="选择或输入标签",
            ),
            SizedBox(height=30),
            Text(text="12  单选清空（allow_clear）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="有值时悬停显示清空按钮", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '选项 A', "value": 'a'}, {"label": '选项 B', "value": 'b'}],
                value="a",
                allow_clear=True,
            ),
            SizedBox(height=30),
            Text(text="13  选项分组（嵌套 options）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="{label, options} 嵌套分组：组标题为小号灰色文本、组内选项左侧缩进（对齐 antd 层级），不可选、键盘导航跳过、空组不渲染", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[
                    {"label": "水果", "options": [
                        {"label": '苹果', "value": 'apple'},
                        {"label": '香蕉', "value": 'banana'},
                    ]},
                    {"label": "蔬菜", "options": [
                        {"label": '白菜', "value": 'cabbage'},
                        {"label": '萝卜', "value": 'radish'},
                    ]},
                ],
                placeholder="按分组选择",
            ),
            SizedBox(height=30),
            Text(text="14  远程搜索（on_search）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="输入关键字后 250ms 防抖触发 on_search，外部更新 options", color="info", font_size=12),
            SizedBox(height=15),
            _build_remote_select(remote_users=[f"用户{i:02d}" for i in range(1, 21)]),
            SizedBox(height=30),
            Text(text="15  自定义选项渲染（option_render）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="option_render(option, selected) 返回任意组件", color="info", font_size=12),
            SizedBox(height=15),
            Select(
                options=[{"label": '标准版', "value": 'basic'}, {"label": '专业版', "value": 'pro'}, {"label": '企业版', "value": 'enterprise'}],
                placeholder="选择版本",
                option_render=lambda option, selected: Row(
                    children=[
                        Text(text="★" if selected else "·", color="primary" if selected else "info"),
                        SizedBox(width=6),
                        Text(text=option.label),
                    ],
                    spacing=0,
                    main_axis_size="min",
                ),
            ),
            SizedBox(height=30),
            Text(text="16  受控 open", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="open=signal + on_open_change：开合由外部状态驱动", color="info", font_size=12),
            SizedBox(height=15),
            _build_controlled_select(),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Select 下拉选择组件完整演示",
        width=800,
        height=920,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Select 下拉选择组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础下拉选择")
    print("  2. 简单列表选项")
    print("  3. 禁用选项")
    print("  4. 不同尺寸")
    print("  5. 实际应用场景")
    print("  6. 可搜索过滤（show_search=True）")
    print("  7. 禁用状态 - disabled=True 整体禁用")
    print("  7b. 焦点与键盘 - request_focus / Tab")
    print("  8. 长列表滚动选择 - 滚动条 / 滚轮 / 键盘上下键")
    print("  9. 长文本选项 - 省略号截断 + 悬停显示完整文本")
    print(" 10. 多选 mode=multiple - 标签展示 / 点击 × 删除 / 退格删除 / max_tag_count")
    print(" 11. 标签模式 mode=tags - 搜索并回车创建标签（可点击 × 删除）")
    print(" 12. 单选清空 allow_clear")
    print(" 13. 选项分组（嵌套 options）")
    print(" 14. 远程搜索 on_search（250ms 防抖）")
    print(" 15. 自定义选项渲染 option_render")
    print(" 16. 受控 open（open / on_open_change）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
