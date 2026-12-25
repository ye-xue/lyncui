#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Transfer 穿梭框组件完整功能演示
展示双栏穿梭选择、搜索过滤、全选等效果
"""

from lyncui.ui import Column, ListView, SizedBox, Text, Transfer, TransferItem, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Transfer 穿梭框组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示双栏穿梭选择、搜索过滤、全选等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础穿梭框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="左右双栏选择数据", color="info", font_size=12),
            SizedBox(height=15),
            Transfer(
                data_source=[
                    TransferItem("1", "选项 1"),
                    TransferItem("2", "选项 2"),
                    TransferItem("3", "选项 3"),
                    TransferItem("4", "选项 4"),
                    TransferItem("5", "选项 5"),
                ],
                target_keys=["2", "4"],
            ),
            SizedBox(height=30),
            Text(text="2  自定义标题", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 titles 自定义左右栏标题", color="info", font_size=12),
            SizedBox(height=15),
            Transfer(
                data_source=[
                    TransferItem("a", "北京"),
                    TransferItem("b", "上海"),
                    TransferItem("c", "广州"),
                    TransferItem("d", "深圳"),
                    TransferItem("e", "杭州"),
                ],
                target_keys=["a", "c"],
                titles=("可选城市", "已选城市"),
            ),
            SizedBox(height=30),
            Text(text="3  带禁用项的穿梭框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用指定项", color="info", font_size=12),
            SizedBox(height=15),
            Transfer(
                data_source=[
                    TransferItem("1", "可用选项"),
                    TransferItem("2", "禁用选项", disabled=True),
                    TransferItem("3", "可用选项"),
                    TransferItem("4", "禁用选项", disabled=True),
                    TransferItem("5", "可用选项"),
                ],
                target_keys=["1"],
            ),
            SizedBox(height=30),
            Text(text="4  多数据穿梭框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="展示更多数据项", color="info", font_size=12),
            SizedBox(height=15),
            Transfer(
                data_source=[TransferItem(str(i), f"数据项 {i}") for i in range(1, 11)],
                target_keys=["1", "3", "5", "7", "9"],
                titles=("全部数据", "已选数据"),
            ),
            SizedBox(height=30),
            Text(text="5  禁用穿梭框", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用整个穿梭框，无法交互", color="info", font_size=12),
            SizedBox(height=15),
            Transfer(
                data_source=[
                    TransferItem("1", "选项 A"),
                    TransferItem("2", "选项 B"),
                    TransferItem("3", "选项 C"),
                    TransferItem("4", "选项 D"),
                ],
                target_keys=["1", "3"],
                disabled=True,
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Transfer 穿梭框组件完整演示",
        width=800,
        height=1000,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Transfer 穿梭框组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础穿梭框")
    print("  2. 自定义标题")
    print("  3. 带禁用项的穿梭框")
    print("  4. 多数据穿梭框")
    print("  5. 禁用穿梭框 - disabled=True 整体禁用")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
