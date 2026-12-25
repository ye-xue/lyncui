#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Breadcrumb 面包屑导航组件完整功能演示
展示基础路径、自定义分隔符、点击导航等效果
"""

from lyncui.ui import Breadcrumb, BreadcrumbItem, Column, ListView, SizedBox, Text, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Breadcrumb 面包屑导航组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础路径、自定义分隔符、点击导航等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础面包屑", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="显示当前页面的路径层级", color="info", font_size=12),
            SizedBox(height=15),
            Breadcrumb(
                items=[
                    BreadcrumbItem("首页", "/home"),
                    BreadcrumbItem("用户管理", "/users"),
                    BreadcrumbItem("用户详情"),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  二级路径", font_size=18, strong=True),
            SizedBox(height=10),
            SizedBox(height=15),
            Breadcrumb(
                items=[
                    BreadcrumbItem("首页", "/"),
                    BreadcrumbItem("产品中心", "/products"),
                    BreadcrumbItem("产品列表"),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  自定义分隔符", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 separator 自定义分隔符", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="使用 > 分隔符：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Breadcrumb(
                        items=[
                            BreadcrumbItem("首页", "/"),
                            BreadcrumbItem("设置", "/settings"),
                            BreadcrumbItem("安全"),
                        ],
                        separator=">",
                    ),
                    SizedBox(height=15),
                    Text(text="使用 → 分隔符：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Breadcrumb(
                        items=[
                            BreadcrumbItem("首页", "/"),
                            BreadcrumbItem("文章", "/posts"),
                            BreadcrumbItem("详情"),
                        ],
                        separator="→",
                    ),
                    SizedBox(height=15),
                    Text(text="使用 · 分隔符：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Breadcrumb(
                        items=[
                            BreadcrumbItem("首页", "/"),
                            BreadcrumbItem("分类", "/categories"),
                            BreadcrumbItem("技术"),
                        ],
                        separator="·",
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="4  长路径导航", font_size=18, strong=True),
            SizedBox(height=10),
            SizedBox(height=15),
            Breadcrumb(
                items=[
                    BreadcrumbItem("首页", "/"),
                    BreadcrumbItem("文档", "/docs"),
                    BreadcrumbItem("开发指南", "/docs/guide"),
                    BreadcrumbItem("组件", "/docs/guide/components"),
                    BreadcrumbItem("Breadcrumb"),
                ],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Breadcrumb 面包屑导航组件完整演示",
        width=800,
        height=650,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Breadcrumb 面包屑导航组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础面包屑 - 路径层级")
    print("  2. 二级路径")
    print("  3. 自定义分隔符")
    print("  4. 长路径导航")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
