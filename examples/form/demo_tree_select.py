#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
TreeSelect 树选择组件完整功能演示
展示组织单选、权限多选、复选框级联、搜索、懒加载与清除
"""

from lyncui import create_signal
from lyncui.ui import (
    Column,
    ListView,
    SizedBox,
    Text,
    TreeSelect,
    Window,
)
from lyncui.ui.display.tree import TreeNode

ORG = [
    TreeNode(
        title="华东大区",
        key="east",
        children=[
            TreeNode(title="上海办事处", key="sh"),
            TreeNode(title="杭州办事处", key="hz"),
        ],
    ),
    TreeNode(
        title="华南大区",
        key="south",
        children=[
            TreeNode(title="广州办事处", key="gz"),
            TreeNode(title="深圳办事处", key="sz"),
        ],
    ),
]

PERMISSIONS = [
    TreeNode(
        title="系统管理",
        key="system",
        children=[
            TreeNode(title="用户管理", key="user"),
            TreeNode(title="角色管理", key="role"),
        ],
    ),
    TreeNode(
        title="业务数据",
        key="biz",
        children=[
            TreeNode(title="订单查询", key="order"),
            TreeNode(title="报表导出", key="export"),
        ],
    ),
]

LAZY_ORGS = [
    TreeNode(title="集团总部", key="hq"),
    TreeNode(title="区域分公司", key="branch"),
]


def _load_children(node):
    return [
        TreeNode(title=f"{node.title} - 部门{i}", key=f"{node.key}-{i}")
        for i in range(1, 4)
    ]


def create_demo_window():
    result_text, set_result_text = create_signal("（尚未选择）")

    def on_org_change(value, nodes):
        if value:
            set_result_text(next((n.title for n in nodes), str(value)))
        else:
            set_result_text("（已清空）")

    content = Column(
        children=[
            Text(text="TreeSelect 树选择组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="组织架构 / 权限 / 分类的单选、多选与搜索", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  组织单选", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击节点选中并关闭；触发器显示节点标题", color="info", font_size=12),
            SizedBox(height=15),
            TreeSelect(
                tree_data=ORG,
                default_expand_all=True,
                allow_clear=True,
                placeholder="请选择办事处",
                on_change=on_org_change,
            ),
            SizedBox(height=10),
            Text(text=result_text(), color="info"),
            SizedBox(height=30),
            Text(text="2  权限多选（无复选框）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="multiple=True：点击节点切换选中，面板保持打开，触发器 Tag 展示", color="info", font_size=12),
            SizedBox(height=15),
            TreeSelect(
                tree_data=PERMISSIONS,
                multiple=True,
                default_expand_all=True,
                max_tag_count=2,
                allow_clear=True,
                value=["user", "order"],
                placeholder="请选择权限",
            ),
            SizedBox(height=30),
            Text(text="3  复选框级联", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="checkable=True：隐含多选，父子勾选联动", color="info", font_size=12),
            SizedBox(height=15),
            TreeSelect(
                tree_data=PERMISSIONS,
                checkable=True,
                default_expand_all=True,
                placeholder="请勾选权限",
                value=["user", "role"],
            ),
            SizedBox(height=30),
            Text(text="4  搜索", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_search=True：树内搜索，保留匹配节点的祖先路径", color="info", font_size=12),
            SizedBox(height=15),
            TreeSelect(tree_data=ORG, show_search=True, default_expand_all=True, placeholder="搜索办事处"),
            SizedBox(height=30),
            Text(text="5  懒加载", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="load_data：展开未加载节点时获取子级", color="info", font_size=12),
            SizedBox(height=15),
            TreeSelect(tree_data=LAZY_ORGS, load_data=_load_children, placeholder="请选择部门"),
            SizedBox(height=30),
            Text(text="6  禁用与状态", font_size=18, strong=True),
            SizedBox(height=15),
            TreeSelect(tree_data=ORG, default_expand_all=True, value="sh", disabled=True),
            SizedBox(height=12),
            TreeSelect(tree_data=ORG, status="error", placeholder="错误状态"),
            SizedBox(height=12),
            TreeSelect(tree_data=ORG, status="warning", placeholder="警告状态"),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="TreeSelect 树选择组件完整演示",
        width=900,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("TreeSelect 树选择组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 组织单选")
    print("  2. 权限多选（无复选框）")
    print("  3. 复选框级联")
    print("  4. 搜索")
    print("  5. 懒加载")
    print("  6. 禁用与状态")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
