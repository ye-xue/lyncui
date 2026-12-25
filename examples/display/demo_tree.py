#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Tree 树形控件组件完整功能演示
展示基础树、展开折叠、节点选中等效果
"""

import asyncio

from lyncui.ui import Column, Container, ListView, SizedBox, Text, Tree, TreeNode, Window


def N(title, children=None, disabled=False):
    return TreeNode(title, key=title, children=children, disabled=disabled)


async def _load_remote_children(node):
    await asyncio.sleep(0.4)
    return [N("远程子项 A"), N("远程子项 B")]


def create_demo_window():
    content = Column(
        children=[
            Text(text="Tree 树形控件组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础树、展开折叠、节点选中等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础树形结构", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="展示层级结构数据", color="info", font_size=12),
            SizedBox(height=15),
            Tree(
                tree_data=[
                    N(
                        "根节点 1",
                        children=[
                            N("子节点 1-1"),
                            N(
                                "子节点 1-2",
                                children=[
                                    N("子节点 1-2-1"),
                                    N("子节点 1-2-2"),
                                ],
                            ),
                            N("子节点 1-3"),
                        ],
                    ),
                    N(
                        "根节点 2",
                        children=[
                            N("子节点 2-1"),
                            N("子节点 2-2"),
                        ],
                    ),
                    N("根节点 3"),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  带禁用节点的树", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled=True 禁用指定节点", color="info", font_size=12),
            SizedBox(height=15),
            Tree(
                tree_data=[
                    N(
                        "可用节点",
                        children=[
                            N("子节点 A"),
                            N("禁用节点", disabled=True),
                            N("子节点 B"),
                        ],
                    ),
                    N("另一个可用节点"),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  大数据量树", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="支持滚动浏览与展开折叠，适合较大规模的层级数据", color="info", font_size=12),
            SizedBox(height=15),
            Tree(
                tree_data=[
                    N("部门 A", children=[N(f"员工 {i}") for i in range(1, 6)]),
                    N("部门 B", children=[N(f"员工 {i}") for i in range(6, 11)]),
                    N("部门 C", children=[N(f"员工 {i}") for i in range(11, 16)]),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  文件目录结构示例", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="模拟文件目录", color="info", font_size=12),
            SizedBox(height=15),
            Tree(
                indent=24,
                tree_data=[
                    N(
                        "src",
                        children=[
                            N(
                                "components",
                                children=[
                                    N("Button.tsx"),
                                    N("Card.tsx"),
                                    N("Table.tsx"),
                                ],
                            ),
                            N(
                                "utils",
                                children=[
                                    N("helpers.ts"),
                                    N("validators.ts"),
                                ],
                            ),
                            N("App.tsx"),
                            N("main.tsx"),
                        ],
                    ),
                    N(
                        "public",
                        children=[
                            N("index.html"),
                            N("favicon.ico"),
                        ],
                    ),
                    N("package.json"),
                ],
            ),
            SizedBox(height=30),
            Text(text="5  勾选 + 搜索（checkable / show_search）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="父子联动勾选（父节点半选），搜索时保留匹配节点的祖先路径", color="info", font_size=12),
            SizedBox(height=12),
            Container(
                height=240,
                child=Tree(
                    checkable=True,
                    show_search=True,
                    expanded_keys=["水果"],
                    tree_data=[
                        N("水果", children=[N("苹果"), N("香蕉"), N("橘子")]),
                        N("蔬菜", children=[N("白菜"), N("萝卜")]),
                    ],
                    on_check=lambda keys, info: print(f"勾选: {keys}"),
                ),
            ),
            SizedBox(height=30),
            Text(text="6  异步加载（load_data）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="首次展开无子节点的条目时调用 load_data（支持返回列表或 awaitable）", color="info", font_size=12),
            SizedBox(height=12),
            Container(
                height=200,
                child=Tree(
                    tree_data=[N("远程数据"), N("本地数据", children=[N("子项")])],
                    load_data=_load_remote_children,
                    expanded_keys=["本地数据"],
                ),
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Tree 树形控件组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Tree 树形控件组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础树形结构")
    print("  2. 带禁用节点的树")
    print("  3. 大数据量树 - 滚动浏览")
    print("  4. 文件目录结构示例")
    print("  5. 勾选 + 搜索 - checkable / show_search")
    print("  6. 异步加载 - load_data")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
