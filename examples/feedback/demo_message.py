#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Message 消息提示组件完整功能演示
展示成功/警告/错误/信息四种类型、自动消失、自定义时长、关闭按钮、手动关闭等效果
"""

import asyncio

from lyncui import create_signal
from lyncui.core import run_in_background
from lyncui.ui import Button, Column, Divider, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    # 0.8：全局消息用窗口服务（免挂树、跨页面）；闭包在点击时读取 window
    msg = None

    loading, set_loading = create_signal(False)

    async def fake_request(fail: bool):
        await asyncio.sleep(0.9)
        if fail:
            raise RuntimeError("模拟网络错误")

    def finish(win, success: bool):
        set_loading(False)
        if success:
            win.message.success("提交成功", key="submit", duration=2)
        else:
            win.message.error("提交失败，请重试", key="submit", duration=3)

    def submit(event, fail: bool = False):
        win = event.current_target.get_root_window()
        if win is None or loading():
            return
        set_loading(True)
        win.message.loading("正在提交订单...", key="submit", duration=0)
        run_in_background(
            fn=lambda: asyncio.run(fake_request(fail)),
            on_complete=lambda _result: finish(win, True),
            on_error=lambda _exc: finish(win, False),
            event_loop=win.event_loop,
        )

    def test_manual_close(event):
        """测试手动关闭消息：显示10秒但在2秒后通过代码关闭"""
        msg_id = msg.info(
            "这条消息将在2秒后被代码手动关闭",
            duration=10,
            closable=True,
            on_close=lambda: print("on_close: 消息已移除"),
        )

        import time

        run_in_background(
            fn=lambda: time.sleep(2),
            on_complete=lambda _: msg.destroy(msg_id),
        )

    content = Column(
        children=[
            Text(text="Message 消息提示组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示成功/警告/错误/信息四种类型", color="info", font_size=14),
            SizedBox(height=4),
            Text(text="全部消息通过 window.message 服务创建（窗口级、跨页面，免挂树）", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="1  基础消息类型", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击按钮显示不同类型的消息", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='success', variant='solid', text="成功消息", on_click=lambda e: msg.open("操作成功！", type="success")),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', text="警告消息", on_click=lambda e: msg.open("请注意风险！", type="warning")),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="错误消息", on_click=lambda e: msg.open("操作失败！", type="error")),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', text="信息消息", on_click=lambda e: msg.open("这是一条信息", type="info")),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  快捷方法", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="使用 success/error/warning/info 快捷方法", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='success', variant='solid', text="success()", on_click=lambda e: msg.success("成功快捷方法！")),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', text="warning()", on_click=lambda e: msg.warning("警告快捷方法！")),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="error()", on_click=lambda e: msg.error("错误快捷方法！")),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', text="info()", on_click=lambda e: msg.info("信息快捷方法！")),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  自定义时长", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 duration 控制显示时长（秒，0 表示不自动关闭），每条消息可独立设置", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(type='primary', variant='filled', text="2秒消失", on_click=lambda e: msg.open("2秒后消失", duration=2)),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="5秒消失", on_click=lambda e: msg.open("5秒后消失", duration=5)),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="10秒消失", on_click=lambda e: msg.open("10秒后消失", duration=10)),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  带关闭按钮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="closable=True 显示手动关闭按钮，支持独立关闭", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="可关闭消息", type="primary", on_click=lambda e: msg.open("点击 × 关闭", closable=True)),
                    SizedBox(width=10),
                    Button(
                        text="批量消息",
                        type="primary",
                        on_click=lambda e: [
                            msg.success("消息 1"),
                            msg.warning("消息 2"),
                            msg.error("消息 3"),
                        ],
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  自定义时长 + 关闭按钮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="每条消息可同时设置独立时长和关闭按钮", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='warning', variant='solid', text="5秒 + 关闭", on_click=lambda e: msg.warning("5秒后消失，也可手动关闭", duration=5, closable=True)),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="8秒 + 关闭", on_click=lambda e: msg.error("8秒后消失，也可手动关闭", duration=8, closable=True)),
                ]
            ),
            SizedBox(height=30),
            Text(text="6  代码手动关闭消息", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 open() 返回的 msg_id 调用 destroy(msg_id) 手动关闭；on_close 在移除后回调", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='info', variant='solid', text="显示10秒（2秒后手动关闭）", on_click=test_manual_close),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  超长文本与换行", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="支持 \\n 手动换行和超长内容自动换行", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(
                        text="手动换行(\\n)",
                        type="primary",
                        on_click=lambda e: msg.info(
                            "第一行：消息提示组件\n第二行：支持手动换行符\n第三行：每行独立显示",
                            duration=5,
                            closable=True,
                        ),
                    ),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(color='success', variant='solid', text="超长内容自动换行", on_click=lambda e: msg.success(
                            "这是一段很长的消息文本用来演示自动换行功能当内容超过最大宽度限制时文本会自动折行显示不会超出消息框的边界",
                            duration=6,
                            closable=True,
                        )),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(color='warning', variant='solid', text="换行符+超长内容", on_click=lambda e: msg.warning(
                            "手动换行第一行\n这是一段很长的消息文本用来演示手动换行和自动换行混合使用的效果当内容超过最大宽度时会自动折行",
                            duration=6,
                            closable=True,
                        )),
                ]
            ),
            SizedBox(height=30),
            Text(text="8  请求态：window.message.loading + key 原地更新", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="loading() 返回的条目用 key 更新为 success/error（不新增条目）；按钮 loading 期间禁用点击", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="提交订单", type="primary", loading=loading, on_click=lambda e: submit(e)),
                    SizedBox(width=10),
                    Button(
                        text="提交订单（失败）",
                        variant="filled",
                        loading=loading,
                        on_click=lambda e: submit(e, fail=True),
                    ),
                ]
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=10),
            Text(text="💡 提示：消息显示在窗口顶部中央，最多同时显示5条", color="info", font_size=12),
            SizedBox(height=10),
        ],
        spacing=10,
    )

    window = Window(
        title="Message 消息提示组件完整演示",
        width=800,
        height=750,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    msg = window.message  # 0.8 服务：条目由宿主 message 层承载
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Message 消息提示组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础消息类型 - success/warning/error/info")
    print("  2. 快捷方法 - success() / warning() / error() / info()")
    print("  3. 自定义时长 - 每条消息独立设置销毁时间")
    print("  4. 带关闭按钮 - closable=True 显示独立关闭按钮")
    print("  5. 自定义时长 + 关闭按钮 - 同时使用两个特性")
    print("  6. 代码手动关闭 - 通过 destroy(msg_id) 手动关闭")
    print("  7. 超长文本与换行 - 支持 \\n 换行和自动换行")
    print("  8. 请求态 - window.message.loading + key 更新为 success/error，Button.loading 防重复提交")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
