#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PerformanceOverlay 实时性能浮层演示。

展示：
- ``window.perf_overlay.show() / hide() / toggle()`` 服务入口
- 四角停靠切换
- FPS 波动图 / 帧间隔 / 绘制耗时 / 卡顿计数
- 低帧率与卡顿场景下的观测方式
"""

import time

from lyncui import create_memo, create_signal
from lyncui.ui import Button, Column, Row, SizedBox, Spin, Text, Window


def create_demo_window():
    spinning, set_spinning = create_signal(False)
    spin_label = create_memo(lambda: "停止动画" if spinning() else "开始动画")

    def set_corner(corner: str):
        overlay = window.perf_overlay.show()
        overlay.corner = corner

    def simulate_jank():
        # 故意阻塞 UI 线程 80ms：浮层下一帧即可看到 FPS 下探与 JANK 计数
        deadline = time.perf_counter() + 0.08
        while time.perf_counter() < deadline:
            pass

    content = Column(
        children=[
            Text(text="PerformanceOverlay 实时性能浮层", font_size=24, strong=True),
            SizedBox(height=6),
            Text(
                text="观测当前窗口的 FPS 波动、帧间隔、绘制耗时与卡顿次数",
                color="info",
                font_size=14,
            ),
            Text(
                text="首次显示（尚无采样）时 FPS 显示 --（空态）；随后逐帧更新实时样本",
                color="info",
                font_size=12,
            ),
            SizedBox(height=24),
            Text(text="1  显隐控制", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="window.perf_overlay 是窗口级服务：懒创建、单实例复用",
                color="info",
                font_size=12,
            ),
            SizedBox(height=12),
            Row(
                children=[
                    Button(
                        text="显示",
                        type="primary",
                        on_click=lambda e: window.perf_overlay.show(),
                    ),
                    SizedBox(width=8),
                    Button(
                        text="隐藏",
                        on_click=lambda e: window.perf_overlay.hide(),
                    ),
                    SizedBox(width=8),
                    Button(
                        text="切换",
                        on_click=lambda e: window.perf_overlay.toggle(),
                    ),
                ]
            ),
            SizedBox(height=24),
            Text(text="2  停靠角", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="浮层默认停在右上角；切换角落后随窗口 resize 自动跟随",
                color="info",
                font_size=12,
            ),
            SizedBox(height=12),
            Row(
                children=[
                    Button(text="左上", on_click=lambda e: set_corner("topLeft")),
                    SizedBox(width=8),
                    Button(text="右上", on_click=lambda e: set_corner("topRight")),
                    SizedBox(width=8),
                    Button(text="左下", on_click=lambda e: set_corner("bottomLeft")),
                    SizedBox(width=8),
                    Button(text="右下", on_click=lambda e: set_corner("bottomRight")),
                ]
            ),
            SizedBox(height=24),
            Text(text="3  制造波动", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="打开浮层后：切换动画 → 观察持续 60 FPS；模拟卡顿 → 观察 FPS 下探",
                color="info",
                font_size=12,
            ),
            SizedBox(height=12),
            Row(
                children=[
                    Button(
                        text=spin_label,
                        on_click=lambda e: set_spinning(not spinning()),
                    ),
                    SizedBox(width=8),
                    Button(text="模拟 80ms 卡顿", on_click=lambda e: simulate_jank()),
                ]
            ),
            SizedBox(height=16),
            Spin(spinning=spinning, size=28),
            SizedBox(height=24),
            Text(
                text="提示：浮层可见期间会驱动连续帧（分层渲染下只重绘浮层自身）；"
                "隐藏后帧循环自动空闲。",
                color="info",
                font_size=12,
            ),
        ],
        spacing=6,
    )

    window = Window(
        title="PerformanceOverlay 实时性能浮层演示",
        width=760,
        height=560,
        child=content,
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("PerformanceOverlay 实时性能浮层演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. window.perf_overlay.show / hide / toggle")
    print("  2. 四角停靠切换")
    print("  3. FPS 波动图 / FRAME / CPU / P95 / JANK")
    print()
    print("=" * 70)
    print()

    create_demo_window().run()
