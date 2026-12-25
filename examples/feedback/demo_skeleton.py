#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Skeleton 骨架屏组件完整功能演示
展示基础骨架、头像组合、脉冲动画、子组件与加载切换
"""

from lyncui import create_signal
from lyncui.ui import (
    Button,
    Column,
    ListView,
    Row,
    SizedBox,
    Skeleton,
    SkeletonAvatar,
    SkeletonButton,
    SkeletonImage,
    SkeletonInput,
    SkeletonNode,
    Text,
    Window,
)


def create_demo_window():
    loading, set_loading = create_signal(True)

    def toggle_loading(event=None):
        set_loading(not loading())

    real_content = Column(
        children=[
            Text(text="真实内容已加载", font_size=16, strong=True),
            SizedBox(height=8),
            Text(text="骨架屏在加载期间保持占位高度，避免列表布局跳变。", color="info"),
            SizedBox(height=12),
            Row(
                children=[
                    Button(text="刷新", type="primary", on_click=toggle_loading),
                    Button(text="详情"),
                ],
                spacing=8,
            ),
        ],
        spacing=0,
    )

    content = Column(
        children=[
            Text(text="Skeleton 骨架屏组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="首屏加载占位：基础 / 头像组合 / 脉冲动画 / 子组件 / 加载切换", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础骨架", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="默认结构：标题 + 3 行段落", color="info", font_size=12),
            SizedBox(height=15),
            Skeleton(),
            SizedBox(height=30),
            Text(text="2  头像组合", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="avatar=True 头像在左，右侧标题 + 段落", color="info", font_size=12),
            SizedBox(height=15),
            Skeleton(avatar=True),
            SizedBox(height=30),
            Text(text="3  脉冲动画", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="active=True 透明度 1.0 与 0.4 往返（周期约 1.4 秒）", color="info", font_size=12),
            SizedBox(height=15),
            Skeleton(active=True),
            SizedBox(height=30),
            Text(text="4  自定义配置", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="title / paragraph 支持 dict 与配置对象；round=True 全圆角", color="info", font_size=12),
            SizedBox(height=15),
            Skeleton(
                title={"width": 0.3, "height": 20},
                paragraph={"rows": 2, "last_row_width": 0.45},
                avatar={"size": 56, "shape": "square"},
                round=True,
                active=True,
            ),
            SizedBox(height=30),
            Text(text="5  子组件占位", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="SkeletonButton / SkeletonAvatar / SkeletonInput / SkeletonImage / SkeletonNode", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    SkeletonButton(),
                    SkeletonButton(shape="circle"),
                    SkeletonAvatar(size="large"),
                    SkeletonInput(),
                    SkeletonImage(),
                    SkeletonNode(child=Text(text="占位", color="info"), width=96, height=32),
                ],
                spacing=16,
            ),
            SizedBox(height=30),
            Text(text="6  加载切换", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="loading=False 时渲染 child；切换时高度保持稳定", color="info", font_size=12),
            SizedBox(height=15),
            Skeleton(loading=loading, avatar=True, child=real_content, active=True),
            SizedBox(height=10),
            Button(text="切换加载状态", on_click=toggle_loading),
        ],
        spacing=0,
        main_axis_align="start",
    )

    window = Window(
        title="Skeleton 骨架屏组件完整演示",
        width=800,
        height=1000,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Skeleton 骨架屏组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础骨架")
    print("  2. 头像组合")
    print("  3. 脉冲动画")
    print("  4. 自定义配置")
    print("  5. 子组件占位")
    print("  6. 加载切换")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
