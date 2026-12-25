#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Notification 通知提醒框组件完整功能演示
展示四种类型、六种位置、标题描述、自动关闭，以及
window.notification.open/success/info/warning/error 服务式创建等效果
"""

from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.feedback import NotificationItem


def create_demo_window():
    # 0.8：全局通知用窗口服务；闭包在点击时读取 window
    notif = None

    # ---- 服务式创建：success/info/warning/error 一行创建条目，destroy 管理生命周期 ----
    def notify_success(event):
        notif.success(
            "构建完成",
            "产物已写入 dist/",
            duration=5,
            on_close=lambda: print("notification on_close: 通知已移除"),
        )

    def notify_warning(event):
        notif.warning(
            "磁盘空间不足",
            "剩余空间低于 10%，请及时清理",
            duration=8,
        )

    def notify_info(event):
        notif.info("提示", "四类 severity 方法共享队列与自动关闭策略")

    def notify_error(event):
        notif.error("发布失败", "构建产物校验未通过，请查看日志")

    def close_last_notification(event):
        items = notif.items
        if items:
            notif.destroy(items[-1])

    def clear_notifications(event):
        notif.destroy()

    # ---- 位置：切换共享通知视图的 placement（取值对齐 antd）----
    def notify_at(placement: str):
        def handler(event):
            notif.view.placement = placement
            notif.open(
                title=f"placement = {placement}",
                description="通知已切换到该位置",
                duration=4,
            )

        return handler

    content = Column(
        children=[
            Text(text="Notification 通知提醒框组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示四种类型、六种位置、标题描述、自动关闭等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础通知类型", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="四种预设类型", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='success', variant='solid', text="成功", on_click=lambda e: notif.add_item(
                            NotificationItem("成功通知", "操作已成功完成", type="success")
                        )),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', text="警告", on_click=lambda e: notif.add_item(
                            NotificationItem("警告通知", "请注意此项操作的风险", type="warning")
                        )),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="错误", on_click=lambda e: notif.add_item(
                            NotificationItem("错误通知", "操作执行失败，请重试", type="error")
                        )),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', text="信息", on_click=lambda e: notif.add_item(
                            NotificationItem("信息通知", "这是一条信息通知", type="info")
                        )),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  自定义时长", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 duration 控制显示时长（秒）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(type='primary', variant='filled', text="3秒", on_click=lambda e: notif.add_item(NotificationItem("短时通知", "3 秒后自动关闭", duration=3))),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="8秒", on_click=lambda e: notif.add_item(NotificationItem("长时通知", "8 秒后自动关闭", duration=8))),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  批量通知", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="连续添加多条通知（超过 3 条折叠，悬停展开并暂停计时）", color="info", font_size=12),
            SizedBox(height=15),
            Button(
                text="发送批量通知",
                type="primary",
                on_click=lambda e: [
                    notif.add_item(NotificationItem("消息 1", "第一条通知", type="success")),
                    notif.add_item(NotificationItem("消息 2", "第二条通知", type="warning")),
                    notif.add_item(NotificationItem("消息 3", "第三条通知", type="info")),
                ],
            ),
            SizedBox(height=30),
            Text(text="4  服务式创建（window.notification.success/info/warning/error）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="severity 方法一行创建并返回条目；destroy(item) / destroy() 管理生命周期", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='success', variant='solid', text="success", on_click=notify_success),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', text="warning", on_click=notify_warning),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', text="info", on_click=notify_info),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="error", on_click=notify_error),
                    SizedBox(width=10),
                    Button(text="destroy 最近一条", on_click=close_last_notification),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="destroy 全部", on_click=clear_notifications),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  通知位置（placement，对齐 antd 六种取值）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="切换共享通知视图的位置后再弹出通知", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="top", on_click=notify_at("top")),
                    SizedBox(width=10),
                    Button(text="topLeft", on_click=notify_at("topLeft")),
                    SizedBox(width=10),
                    Button(text="topRight", on_click=notify_at("topRight")),
                    SizedBox(width=10),
                    Button(text="bottom", on_click=notify_at("bottom")),
                    SizedBox(width=10),
                    Button(text="bottomLeft", on_click=notify_at("bottomLeft")),
                    SizedBox(width=10),
                    Button(text="bottomRight", on_click=notify_at("bottomRight")),
                ]
            ),
            SizedBox(height=30),
            Text(text="💡 提示：悬停展开时自动关闭计时暂停，移出后按剩余时间继续（对齐 antd pauseOnHover）", color="info", font_size=12),
            SizedBox(height=10),
        ],
        spacing=10,
    )

    window = Window(
        title="Notification 通知提醒框组件完整演示",
        width=800,
        height=450,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    notif = window.notification  # 0.8 服务：条目由宿主 notification 层承载
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Notification 通知提醒框组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础通知类型 - success/warning/error/info")
    print("  2. 自定义时长")
    print("  3. 批量通知")
    print("  4. 服务式创建 - success/info/warning/error / destroy")
    print("  5. 通知位置 - top/topLeft/topRight/bottom/bottomLeft/bottomRight")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
