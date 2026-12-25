#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Descriptions 描述列表组件完整功能演示
展示基础用法、带边框、纵向布局、跨列、响应式列数与自定义内容
"""

from lyncui.ui import (
    Button,
    Column,
    Descriptions,
    DescriptionsItem,
    ListView,
    Row,
    SizedBox,
    Tag,
    Text,
    Window,
)


def create_demo_window():
    content = Column(
        children=[
            Text(text="Descriptions 描述列表组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="详情页 / 抽屉的标准字段化展示", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础用法", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="默认三列、水平布局，字符串标签自动加冒号", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                items=[
                    DescriptionsItem(key="name", label="姓名", children="张三"),
                    DescriptionsItem(key="phone", label="电话", children="13800000000"),
                    DescriptionsItem(key="email", label="邮箱", children="zhangsan@example.com"),
                    DescriptionsItem(key="dept", label="部门", children="研发中心"),
                    DescriptionsItem(key="role", label="岗位", children="前端工程师"),
                    DescriptionsItem(key="status", label="状态", children="在职"),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  标题与操作区", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="title 左对齐，extra 右对齐", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                title="用户信息",
                extra=Row(children=[Button(text="编辑"), Button(text="更多")], spacing=8),
                items=[
                    DescriptionsItem(key="id", label="用户 ID", children="U-10086"),
                    DescriptionsItem(key="created", label="创建时间", children="2026-01-01 09:30"),
                    DescriptionsItem(key="login", label="最近登录", children="2026-11-15 18:20"),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  带边框表格样式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="bordered=True：标签单元格 fill_secondary 底色，内容区 bg_container", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                bordered=True,
                items=[
                    DescriptionsItem(key="order", label="订单号", children="SO-20261115-001"),
                    DescriptionsItem(key="amount", label="金额", children="¥ 12,800.00"),
                    DescriptionsItem(key="channel", label="渠道", children="企业直采"),
                    DescriptionsItem(key="address", label="收货地址", children="上海市浦东新区世纪大道 100 号", span=2),
                    DescriptionsItem(key="note", label="备注", children="工作日送货"),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  纵向布局", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="layout=\"vertical\"：标签在上、内容在下", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                layout="vertical",
                bordered=True,
                column=2,
                items=[
                    DescriptionsItem(key="project", label="项目名称", children="桌面管理台重构"),
                    DescriptionsItem(key="owner", label="负责人", children="李四"),
                    DescriptionsItem(key="progress", label="进度", children="开发中"),
                    DescriptionsItem(key="deadline", label="截止日期", children="2026-12-31"),
                ],
            ),
            SizedBox(height=30),
            Text(text="5  跨列与响应式列数", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="span 跨列；column 传 dict 时按窗口断点取列数（xs 1 列 / sm 2 列 / md 3 列）", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                bordered=True,
                column={"xs": 1, "sm": 2, "md": 3},
                items=[
                    DescriptionsItem(key="a", label="基础信息", children="编号 A-01"),
                    DescriptionsItem(key="b", label="类型", children="设备"),
                    DescriptionsItem(key="c", label="状态", children="在线"),
                    DescriptionsItem(key="d", label="详细说明", children="放置于 3 楼机房，双路供电，UPS 覆盖。", span=2),
                    DescriptionsItem(key="e", label="维护人", children="王五"),
                ],
            ),
            SizedBox(height=30),
            Text(text="6  自定义内容组件", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="label / children 可以是任意组件", color="info", font_size=12),
            SizedBox(height=15),
            Descriptions(
                bordered=True,
                items=[
                    DescriptionsItem(
                        key="tags",
                        label=Text(text="标签", strong=True),
                        children=Row(
                            children=[
                                Tag(text="重点客户", color="danger"),
                                Tag(text="已续约", color="success"),
                                Tag(text="华东区", color="primary"),
                            ],
                            spacing=8,
                        ),
                    ),
                    DescriptionsItem(
                        key="actions",
                        label="操作",
                        children=Button(text="查看详情", type="primary"),
                    ),
                ],
            ),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Descriptions 描述列表组件完整演示",
        width=900,
        height=1100,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Descriptions 描述列表组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础用法")
    print("  2. 标题与操作区")
    print("  3. 带边框表格样式")
    print("  4. 纵向布局")
    print("  5. 跨列与响应式列数")
    print("  6. 自定义内容组件")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
