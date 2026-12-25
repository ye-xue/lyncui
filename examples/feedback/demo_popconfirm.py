#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Popconfirm 气泡确认框组件完整演示
展示基础删除确认、危险操作、异步确认、四方向放置与悬浮触发
"""

import asyncio

from lyncui import create_signal
from lyncui.ui import (
    Button,
    Column,
    ListView,
    Popconfirm,
    Row,
    SizedBox,
    Text,
    Window,
)


def create_demo_window():
    result_text, set_result_text = create_signal("（尚未操作）")
    async_text, set_async_text = create_signal("（尚未开始）")

    def on_delete(event=None):
        set_result_text("已删除记录 #1024")

    async def async_delete(event=None):
        set_async_text("提交中…")
        await asyncio.sleep(1.5)
        set_async_text("异步确认完成，记录已删除")

    content = Column(
        children=[
            Text(text="Popconfirm 气泡确认框组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="轻量二次确认：替代 Modal.confirm 与手拼 Popover + Button", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础删除确认", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击触发器打开，外部点击 / ESC 关闭", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Popconfirm(
                        title="确认删除该记录？",
                        description="删除后不可恢复，请谨慎操作。",
                        child=Button(text="删除"),
                        on_confirm=on_delete,
                    ),
                    Text(text=result_text(), color="info"),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="2  危险操作", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text='ok_type="danger" 红色确认按钮，默认图标切换为警告', color="info", font_size=12),
            SizedBox(height=15),
            Popconfirm(
                title="确定停用该账号？",
                description="停用后该账号将无法登录系统。",
                ok_text="停用",
                cancel_text="再想想",
                ok_type="danger",
                child=Button(text="停用账号", color="danger"),
                on_confirm=on_delete,
            ),
            SizedBox(height=30),
            Text(text="3  异步确认", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="on_confirm 返回 awaitable：确认按钮 loading，成功后自动关闭", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Popconfirm(
                        title="确认提交并删除？",
                        description="模拟 1.5 秒异步请求。",
                        ok_text="提交删除",
                        ok_type="danger",
                        child=Button(text="异步删除", type="primary"),
                        on_confirm=async_delete,
                    ),
                    Text(text=async_text(), color="info"),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="4  四方向放置", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="placement=top / bottom / left / right，边缘自动翻转", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Popconfirm(title="上方", placement="top", child=Button(text="Top")),
                    Popconfirm(title="下方", placement="bottom", child=Button(text="Bottom")),
                    Popconfirm(title="左侧", placement="left", child=Button(text="Left")),
                    Popconfirm(title="右侧", placement="right", child=Button(text="Right")),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="5  悬浮触发 / 仅确认按钮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text='trigger="hover" 悬浮打开；show_cancel=False 仅保留确认', color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Popconfirm(
                        title="悬浮确认？",
                        trigger="hover",
                        child=Button(text="悬浮查看"),
                        on_confirm=on_delete,
                    ),
                    Popconfirm(
                        title="确认归档？",
                        show_cancel=False,
                        child=Button(text="归档"),
                        on_confirm=on_delete,
                    ),
                ],
                spacing=16,
            ),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Popconfirm 气泡确认框组件完整演示",
        width=900,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Popconfirm 气泡确认框组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础删除确认")
    print("  2. 危险操作")
    print("  3. 异步确认")
    print("  4. 四方向放置")
    print("  5. 悬浮触发 / 仅确认按钮")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
