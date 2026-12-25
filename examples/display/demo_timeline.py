#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Timeline 时间线组件完整功能演示
展示基础时间线、自定义类型、时间戳等效果
"""

from lyncui.ui import Column, ListView, SizedBox, Text, Timeline, TimelineItem, Window


def create_demo_window():
    content = Column(
        children=[
            Text(text="Timeline 时间线组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基础时间线、自定义类型、时间戳等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础时间线", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="按时间顺序展示事件流", color="info", font_size=12),
            SizedBox(height=15),
            Timeline(
                items=[
                    TimelineItem("创建项目", "初始化项目结构和配置", "2024-01-01"),
                    TimelineItem("开发功能", "完成核心模块开发", "2024-01-15"),
                    TimelineItem("测试阶段", "进行单元测试和集成测试", "2024-02-01"),
                    TimelineItem("发布上线", "v1.0 正式发布", "2024-02-15"),
                ],
            ),
            SizedBox(height=30),
            Text(text="2  自定义节点类型", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 type 控制节点颜色", color="info", font_size=12),
            SizedBox(height=15),
            Timeline(
                items=[
                    TimelineItem("订单已创建", "您的订单已成功提交", "2024-03-01 10:00", color="primary"),
                    TimelineItem("订单已确认", "商家已确认订单", "2024-03-01 11:30", color="success"),
                    TimelineItem("配送中", "订单正在配送途中", "2024-03-01 14:00", color="warning"),
                    TimelineItem("已签收", "订单已被签收", "2024-03-01 16:30", color="danger"),
                ],
            ),
            SizedBox(height=30),
            Text(text="3  隐藏时间戳", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_timestamp=False 隐藏时间", color="info", font_size=12),
            SizedBox(height=15),
            Timeline(
                items=[
                    TimelineItem("项目立项", "确定项目目标和范围"),
                    TimelineItem("需求分析", "完成需求文档"),
                    TimelineItem("设计评审", "通过设计评审"),
                    TimelineItem("开发完成", "所有功能开发完毕"),
                ],
                show_timestamp=False,
            ),
            SizedBox(height=30),
            Text(text="4  混合类型时间线", font_size=18, strong=True),
            SizedBox(height=10),
            SizedBox(height=15),
            Timeline(
                items=[
                    TimelineItem("注册账号", "成功注册新用户", color="success"),
                    TimelineItem("实名认证", "等待用户提交资料", color="warning"),
                    TimelineItem("审核不通过", "资料不符合要求", color="danger"),
                    TimelineItem("重新提交", "已重新提交审核", color="info"),
                    TimelineItem("认证通过", "实名认证已完成", color="success"),
                ],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Timeline 时间线组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Timeline 时间线组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础时间线 - 事件流展示")
    print("  2. 自定义节点类型 - 不同颜色")
    print("  3. 隐藏时间戳")
    print("  4. 混合类型时间线")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
