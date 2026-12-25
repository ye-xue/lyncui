#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""路由 + 浮层生命周期所有权（owner）演示

浮层的渲染父组件（``OverlayLayer``）与生命周期所有者分离：

- 页面声明的浮层（Modal / Select 下拉 / 命令式 ``show_overlay``）
  以声明组件为 owner，路由切换导致页面卸载时自动销毁；
- shell（导航栏/通知）声明的浮层以 shell 组件为 owner，切换页面后保留；
- 命令式 ``show_overlay`` 默认归窗口（全局浮层），传 ``owner=`` 则为局部浮层。

操作：
1. 在「页面 A」打开页面级 Modal / 下拉框 / 命令式浮层；
2. 点击顶部「全局通知」（shell 级）；
3. 切换到「页面 B」：页面 A 的浮层全部消失，全局通知仍保留。
"""

from lyncui.core import Router
from lyncui.core.logger import logger
from lyncui.theme import theme_manager
from lyncui.ui import (
    Button,
    Column,
    Container,
    Expanded,
    ModalMask,
    Notification,
    NotificationItem,
    RouterView,
    Row,
    Select,
    SizedBox,
    Text,
    Window,
)


class _Surface(Container):
    """浮层面板外观：统一主题表面（不硬编码颜色）。"""

    def __init__(self, child, **kwargs):
        theme = theme_manager.current_theme
        super().__init__(
            width=340,
            padding=20,
            color=theme.bg_container,
            border_radius=theme.border_radius,
            child=child,
            **kwargs,
        )


class _PageModal(ModalMask):
    """页面内声明的 Modal（default_layer="modal"，owner = 声明父组件）。"""

    def __init__(self, **kwargs):
        super().__init__(
            mask_closable=True,
            child=_Surface(
                Column(
                    children=[
                        Text(text="页面级 Modal", font_size=18, strong=True),
                        SizedBox(height=8),
                        Text(text="它由页面 A 声明：切换到页面 B 时自动销毁", color="info"),
                        SizedBox(height=16),
                        Button(text="关闭", type="primary", on_click=lambda e: self.hide()),
                    ],
                    spacing=0,
                )
            ),
            **kwargs,
        )


class _ImperativeModal(ModalMask):
    """命令式页面浮层：show_overlay(owner=页面) 显式声明归属。"""

    def __init__(self, **kwargs):
        super().__init__(
            mask_closable=True,
            child=_Surface(
                Column(
                    children=[
                        Text(text="命令式浮层", font_size=18, strong=True),
                        SizedBox(height=8),
                        Text(text="window.show_overlay(modal, owner=self)\n"
                            "owner 卸载时随页面一起销毁", color="info"),
                        SizedBox(height=16),
                        Button(text="关闭", type="primary", on_click=lambda e: self.hide()),
                    ],
                    spacing=0,
                )
            ),
            **kwargs,
        )


class PageA(Column):
    """页面 A：持有三种页面级浮层。"""

    def __init__(self, **kwargs):
        self.page_modal = _PageModal()
        self.imperative_modal = _ImperativeModal()
        self.select = Select(options=[{"label": '选项一', "value": '选项一'}, {"label": '选项二', "value": '选项二'}, {"label": '选项三', "value": '选项三'}])
        super().__init__(
            children=[
                Text(text="页面 A", font_size=24, strong=True),
                SizedBox(height=8),
                Text(text="以下浮层都属于本页面：路由切换后不会残留", color="info"),
                SizedBox(height=20),
                Row(
                    children=[
                        Button(text="打开页面 Modal", type="primary", on_click=lambda e: self.page_modal.show()),
                        SizedBox(width=10),
                        Button(
                            text="打开命令式浮层",
                            type="default",
                            on_click=self._show_imperative_overlay,
                        ),
                    ]
                ),
                SizedBox(height=20),
                Text(text="页面级 Select（下拉框 owner = Select 自身）"),
                SizedBox(height=8),
                self.select,
                SizedBox(height=24),
                Text(text="点击顶部导航切换到页面 B，再回到本页观察浮层已被清理。", color="info"),
                # Modal 作为普通子组件声明：show() 时惰性 adopt 到 modal 层（初始不可见）
                self.page_modal,
            ],
            padding=30,
            spacing=10,
        )

    def _show_imperative_overlay(self, event):
        window = self.get_root_window()
        if window is not None:
            window.show_overlay(self.imperative_modal, layer="modal", owner=self)


class PageB(Column):
    """页面 B：无页面级浮层，用于观察页面 A 的浮层已被销毁。"""

    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="页面 B", font_size=24, strong=True),
                SizedBox(height=8),
                Text(text="页面 A 的 Modal、下拉框、命令式浮层已在切换时自动销毁；\n"
                    "顶部的全局通知（shell 拥有）不受影响。", color="info"),
            ],
            padding=30,
            spacing=10,
        )


class Shell(Column):
    """应用外壳：导航与全局通知由 shell 声明，跨路由存活。"""

    def __init__(self, router, **kwargs):
        self.router = router
        self.notification = Notification()
        super().__init__(
            children=[
                Row(
                    children=[
                        Button(text="页面 A", on_click=lambda e: router.push("/a")),
                        SizedBox(width=8),
                        Button(text="页面 B", on_click=lambda e: router.push("/b")),
                        SizedBox(width=24),
                        Button(color='success', variant='solid', text="全局通知", on_click=lambda e: self.notification.add_item(
                                NotificationItem(
                                    "全局通知",
                                    "由 shell 声明，切换页面后仍然存在",
                                    type="success",
                                )
                            )),
                    ]
                ),
                Expanded(child=Container(padding=0, child=RouterView())),
                # Notification 是 shell 的子组件：owner = shell，路由切换不影响它
                self.notification,
            ],
            spacing=12,
        )


def create_demo_window():
    router = Router(
        routes=[
            {"path": "/a", "component": PageA},
            {"path": "/b", "component": PageB},
        ],
        initial="/a",
    )
    window = Window(
        title="路由 + 浮层生命周期所有权",
        width=900,
        height=600,
        child=Shell(router),
        router=router,
    )
    return window


def main():
    logger.info("演示：页面级浮层随路由销毁，shell 级浮层跨路由保留")
    create_demo_window().run()


if __name__ == "__main__":
    main()
