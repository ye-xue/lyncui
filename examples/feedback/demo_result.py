#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Result 结果页组件完整功能演示
展示成功 / 失败 / 警告 / 信息 / 403 / 404 / 500 与操作区
"""

from lyncui.ui import (
    Button,
    Column,
    Container,
    ListView,
    Result,
    SizedBox,
    Text,
    Window,
)


def create_demo_window():
    content = Column(
        children=[
            Text(text="Result 结果页组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="操作完成、异常、权限不足与 HTTP 状态的标准结果页", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  成功 / 信息", font_size=18, strong=True),
            SizedBox(height=15),
            Container(
                color=None,
                border_color=None,
                child=Column(
                    children=[
                        Result(
                            status="success",
                            title="提交成功",
                            sub_title="工单已进入处理队列，预计 2 小时内响应。",
                            extra=[
                                Button(text="查看详情", type="primary"),
                                Button(text="返回列表"),
                            ],
                        ),
                        Result(
                            status="info",
                            title="版本更新",
                            sub_title="系统将于今晚 23:00 进行维护升级。",
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            Text(text="2  失败 / 警告", font_size=18, strong=True),
            SizedBox(height=15),
            Result(
                status="error",
                title="提交失败",
                sub_title="网络异常，请检查连接后重试。",
                extra=[Button(text="重试", type="primary")],
            ),
            SizedBox(height=20),
            Result(
                status="warning",
                title="权限不足",
                sub_title="当前账号没有访问该资源的权限。",
                children=[Text(text="如需开通权限，请联系系统管理员（admin@example.com）。", color="info")],
            ),
            SizedBox(height=30),
            Text(text="3  HTTP 状态码", font_size=18, strong=True),
            SizedBox(height=15),
            Result(
                status="404",
                title="页面不存在",
                sub_title="您访问的页面可能已被移除或地址有误。",
                extra=[Button(text="返回首页", type="primary")],
            ),
            SizedBox(height=20),
            Result(
                status="403",
                title="无访问权限",
                sub_title="请确认账号权限或重新登录。",
            ),
            SizedBox(height=20),
            Result(
                status="500",
                title="服务器开小差了",
                sub_title="请稍后重试，或联系运维团队。",
                extra=[Button(text="刷新重试")],
            ),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Result 结果页组件完整演示",
        width=900,
        height=1200,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Result 结果页组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 成功 / 信息")
    print("  2. 失败 / 警告")
    print("  3. HTTP 状态码（403 / 404 / 500）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
