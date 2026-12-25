#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Steps 步骤条组件完整功能演示
展示水平/垂直方向、当前步骤、各种状态等效果
"""

from lyncui.ui import Button, Column, ListView, Row, SizedBox, StepItem, Steps, Text, Window


def create_demo_window():
    # 用于按钮操作的交互式步骤条
    interactive_steps = Steps(
        items=[
            StepItem("第一步", "填写基本信息"),
            StepItem("第二步", "验证身份信息"),
            StepItem("第三步", "设置偏好选项"),
            StepItem("第四步", "完成注册"),
        ],
        current=0,
    )

    content = Column(
        children=[
            Text(text="Steps 步骤条组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示水平/垂直方向、当前步骤、各种状态等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  水平步骤条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="默认水平方向，当前停留在第 2 步", color="info", font_size=12),
            SizedBox(height=15),
            Steps(
                items=[
                    StepItem("步骤 1", "创建项目"),
                    StepItem("步骤 2", "配置信息"),
                    StepItem("步骤 3", "完成创建"),
                ],
                current=1,
            ),
            SizedBox(height=30),
            Text(text="2  不同当前步骤", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 current 控制当前进度", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="current=0（初始状态）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Steps(
                        items=[
                            StepItem("注册", "填写注册信息"),
                            StepItem("验证", "邮箱验证"),
                            StepItem("完成", "注册成功"),
                        ],
                        current=0,
                    ),
                    SizedBox(height=15),
                    Text(text="current=2（最后一步）：", font_size=14, strong=True),
                    SizedBox(height=8),
                    Steps(
                        items=[
                            StepItem("下单", "提交订单"),
                            StepItem("支付", "完成支付"),
                            StepItem("完成", "订单完成"),
                        ],
                        current=2,
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            Text(text="3  垂直步骤条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="orientation=VERTICAL 垂直排列", color="info", font_size=12),
            SizedBox(height=15),
            Steps(
                items=[
                    StepItem("需求分析", "确定项目需求和范围"),
                    StepItem("设计开发", "进行系统设计和编码"),
                    StepItem("测试部署", "测试并部署上线"),
                    StepItem("运维监控", "持续运维和监控"),
                ],
                current=1,
                orientation="vertical",
            ),
            SizedBox(height=30),
            Text(text="4  带图标的步骤", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 icon 添加图标", color="info", font_size=12),
            SizedBox(height=15),
            Steps(
                items=[
                    StepItem("购物车", "查看购物车商品", icon="🛒"),
                    StepItem("确认订单", "确认订单信息", icon="📝"),
                    StepItem("支付", "完成支付", icon="💳"),
                    StepItem("完成", "下单成功", icon="✅"),
                ],
                current=2,
            ),
            SizedBox(height=30),
            Text(text="5  按钮控制步骤条", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 next()/prev()/reset() 方法程序化控制步骤", color="info", font_size=12),
            SizedBox(height=15),
            interactive_steps,
            SizedBox(height=10),
            Row(
                children=[
                    Button(type='default', variant='filled', text="上一步", on_click=lambda e: interactive_steps.prev()),
                    SizedBox(width=10),
                    Button(text="下一步", type="primary", on_click=lambda e: interactive_steps.next()),
                    SizedBox(width=10),
                    Button(color='warning', variant='filled', text="重新开始", on_click=lambda e: interactive_steps.reset()),
                ],
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Steps 步骤条组件完整演示",
        width=800,
        height=850,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Steps 步骤条组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 水平步骤条")
    print("  2. 不同当前步骤")
    print("  3. 垂直步骤条")
    print("  4. 带图标的步骤")
    print("  5. 按钮控制步骤条")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
