#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
加载动画组件完整功能演示
展示 Spin、SimpleLoading、DotLoading 的独立使用、包裹子组件、不同尺寸、
tip / delay 提示，以及 window.loading 窗口级 Loading 服务（引用计数 / 整窗遮罩）等效果
"""

from lyncui import create_memo, create_signal
from lyncui.core import Color
from lyncui.ui import (
    Button,
    Column,
    Container,
    DotLoading,
    ListView,
    MotionTier,
    Row,
    SimpleLoading,
    SizedBox,
    Spin,
    Text,
    Window,
    motion_tier,
)


def create_demo_window():
    loading_signal, set_loading = create_signal(False)

    # 0.8：窗口级 loading 用服务（免挂树、引用计数）；闭包在点击时读取服务
    window_loading = None
    service_status, set_service_status = create_signal("window.loading 引用计数：0（已隐藏，阻塞）")

    def _sync_loading_status():
        state = "显示中" if window_loading.is_visible else "已隐藏"
        view = window_loading.view
        mode = "非阻塞" if view is not None and not view.blocking else "阻塞"
        set_service_status(f"window.loading 引用计数：{window_loading.count}（{state}，{mode}）")

    def show_loading(text=None, blocking=True):
        if text is None:
            window_loading.show(blocking=blocking)
        else:
            window_loading.show(text, blocking=blocking)
        _sync_loading_status()

    def show_loading_briefly(text=None):
        # 默认阻塞会拦住整个界面，演示用定时关闭避免把窗口锁死
        show_loading(text)
        window.timer_manager.set_timer(hide_loading, 1500)

    def hide_loading(event=None):
        window_loading.hide()
        _sync_loading_status()

    def demo_reference_count(event):
        # 计数演示用非阻塞，保证后续 hide 按钮仍可点击
        window_loading.show("第一次 show", blocking=False)
        window_loading.show("第二次 show", blocking=False)
        window_loading.hide()
        _sync_loading_status()

    def hide_all_loading(event):
        while window_loading.count > 0:
            window_loading.hide()
        _sync_loading_status()

    content = Column(
        children=[
            Text(text="Spin 加载动画组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示独立使用、包裹子组件、不同尺寸等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  独立 Spin", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="独立使用的加载动画", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="size=20", font_size=12),
                            SizedBox(height=5),
                            Spin(size=20),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=30),
                    Column(
                        children=[
                            Text(text="size=30", font_size=12),
                            SizedBox(height=5),
                            Spin(size=30),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=30),
                    Column(
                        children=[
                            Text(text="size=40", font_size=12),
                            SizedBox(height=5),
                            Spin(size=40),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="2  包裹子组件", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Spin 包裹按钮，loading 时显示遮罩", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="加载中状态：", font_size=12),
                            SizedBox(height=8),
                            Spin(
                                child=Button(text="提交", type="primary"),
                                spinning=True,
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="正常状态：", font_size=12),
                            SizedBox(height=8),
                            Spin(
                                child=Button(text="提交", type="primary"),
                                spinning=False,
                            ),
                        ],
                        spacing=0,
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  自定义颜色", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 color 参数自定义动画颜色", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Spin(size=30, color=Color.from_hex("#409EFF")),
                    SizedBox(width=20),
                    Spin(size=30, color=Color.from_hex("#67C23A")),
                    SizedBox(width=20),
                    Spin(size=30, color=Color.from_hex("#E6A23C")),
                    SizedBox(width=20),
                    Spin(size=30, color=Color.from_hex("#F56C6C")),
                ]
            ),
            SizedBox(height=30),
            Text(text="4  不同透明度遮罩", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="overlay_opacity 控制遮罩透明度", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="opacity=0.3", font_size=12),
                            SizedBox(height=5),
                            Spin(
                                child=Container(width=80, height=60, color=Color.from_hex("#409EFF"), border_radius=4),
                                spinning=True,
                                overlay_opacity=0.3,
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="opacity=0.5", font_size=12),
                            SizedBox(height=5),
                            Spin(
                                child=Container(width=80, height=60, color=Color.from_hex("#409EFF"), border_radius=4),
                                spinning=True,
                                overlay_opacity=0.5,
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="opacity=0.8", font_size=12),
                            SizedBox(height=5),
                            Spin(
                                child=Container(width=80, height=60, color=Color.from_hex("#409EFF"), border_radius=4),
                                spinning=True,
                                overlay_opacity=0.8,
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="5  响应式切换 loading 状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击按钮切换 loading，演示响应式数据绑定", color="info", font_size=12),
            SizedBox(height=6),
            Text(
                text=create_memo(
                    lambda: "动效档位：reduced（系统已关闭动画）——加载指示器仍旋转，装饰过渡关闭"
                    if motion_tier() is MotionTier.REDUCED
                    else (
                        "动效档位：off —— 加载指示器静态（省电档）"
                        if motion_tier() is MotionTier.OFF
                        else "动效档位：full —— 全部动画播放"
                    )
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Spin(
                        child=Button(
                            text="点击切换加载状态", type="primary", on_click=lambda e: set_loading(not loading_signal())
                        ),
                        spinning=loading_signal,
                    ),
                    SizedBox(width=30),
                    Column(
                        children=[
                            Text(text="当前状态：", font_size=12),
                            SizedBox(height=4),
                            Text(text=create_memo(lambda: f"{' 加载中' if loading_signal() else ' 正常'}"), font_size=12, strong=True),
                        ],
                        spacing=2,
                    ),
                ],
                cross_axis_align="center",
            ),
            SizedBox(height=30),
            Text(text="6  不同加载指示器", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Spin / SimpleLoading / DotLoading 三种风格对比", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="Spin", font_size=14, strong=True),
                            SizedBox(height=4),
                            Text(text="旋转圆弧", font_size=12, color="info"),
                            SizedBox(height=8),
                            Spin(size=30, color=Color.from_hex("#409EFF")),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="SimpleLoading", font_size=14, strong=True),
                            SizedBox(height=4),
                            Text(text="闪烁方块", font_size=12, color="info"),
                            SizedBox(height=8),
                            SimpleLoading(size=30, color=Color.from_hex("#67C23A")),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="DotLoading", font_size=14, strong=True),
                            SizedBox(height=4),
                            Text(text="点阵闪烁", font_size=12, color="info"),
                            SizedBox(height=8),
                            DotLoading(size=48, color=Color.from_hex("#E6A23C")),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ]
            ),
            SizedBox(height=20),
            Text(text="不同颜色", font_size=14, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="Spin", font_size=12),
                            SizedBox(height=5),
                            Row(
                                children=[
                                    Spin(size=20, color=Color.from_hex("#409EFF")),
                                    SizedBox(width=8),
                                    Spin(size=20, color=Color.from_hex("#67C23A")),
                                    SizedBox(width=8),
                                    Spin(size=20, color=Color.from_hex("#F56C6C")),
                                ]
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="SimpleLoading", font_size=12),
                            SizedBox(height=5),
                            Row(
                                children=[
                                    SimpleLoading(size=20, color=Color.from_hex("#409EFF")),
                                    SizedBox(width=8),
                                    SimpleLoading(size=20, color=Color.from_hex("#67C23A")),
                                    SizedBox(width=8),
                                    SimpleLoading(size=20, color=Color.from_hex("#F56C6C")),
                                ]
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="DotLoading", font_size=12),
                            SizedBox(height=5),
                            Row(
                                children=[
                                    DotLoading(size=48, color=Color.from_hex("#409EFF")),
                                    SizedBox(width=8),
                                    DotLoading(size=48, color=Color.from_hex("#67C23A")),
                                    SizedBox(width=8),
                                    DotLoading(size=48, color=Color.from_hex("#F56C6C")),
                                ]
                            ),
                        ],
                        spacing=0,
                        cross_axis_align="center",
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="7  SimpleLoading & DotLoading 包裹子组件", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="SimpleLoading 和 DotLoading 支持与 Spin 一致的 child + loading 模式", color="info", font_size=12),
            SizedBox(height=15),
            Text(text="SimpleLoading 包裹容器", font_size=14, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="加载中：", font_size=12),
                            SizedBox(height=8),
                            SimpleLoading(
                                child=Container(width=80, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
                                spinning=True,
                                size=20,
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="正常状态：", font_size=12),
                            SizedBox(height=8),
                            SimpleLoading(
                                child=Container(width=80, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
                                spinning=False,
                                size=20,
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="opacity=0.3：", font_size=12),
                            SizedBox(height=8),
                            SimpleLoading(
                                child=Container(width=80, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
                                spinning=True,
                                overlay_opacity=0.3,
                                size=20,
                            ),
                        ],
                        spacing=0,
                    ),
                ]
            ),
            SizedBox(height=20),
            Text(text="DotLoading 包裹按钮", font_size=14, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Column(
                        children=[
                            Text(text="加载中：", font_size=12),
                            SizedBox(height=8),
                            DotLoading(
                                child=Button(text="提交", type="primary"),
                                spinning=True,
                                color=Color.from_hex("#E6A23C"),
                                size=40,
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="正常状态：", font_size=12),
                            SizedBox(height=8),
                            DotLoading(
                                child=Button(text="提交", type="primary"),
                                spinning=False,
                                color=Color.from_hex("#E6A23C"),
                                size=40,
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=40),
                    Column(
                        children=[
                            Text(text="opacity=0.7：", font_size=12),
                            SizedBox(height=8),
                            DotLoading(
                                child=Button(text="提交", type="primary"),
                                spinning=True,
                                overlay_opacity=0.7,
                                color=Color.from_hex("#E6A23C"),
                                size=40,
                            ),
                        ],
                        spacing=0,
                    ),
                ]
            ),
            SizedBox(height=30),
            Text(text="8  Spin tip 与延迟显示（delay）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="tip 在指示器旁显示提示文字；delay 秒数内先不显示，避免快速加载闪烁", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Spin(tip="加载中..."),
                    SizedBox(width=24),
                    Spin(tip="延迟 2 秒后显示", delay=2.0),
                ]
            ),
            SizedBox(height=30),
            Text(text="9  窗口 Loading 服务（window.loading，默认阻塞）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="服务是窗口级 facade：引用计数，多次 show 需同样次数 hide；默认阻塞交互（遮罩拦截鼠标/焦点），blocking=False 可放行", color="info", font_size=12),
            SizedBox(height=8),
            Text(text="局部加载直接用上方 Spin / SimpleLoading / DotLoading；整窗遮罩用 window.loading", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(
                        text="show 加载中…（阻塞 1.5s）",
                        type="primary",
                        on_click=lambda e: show_loading_briefly("加载中…"),
                    ),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="show 无文本（阻塞 1.5s）", on_click=lambda e: show_loading_briefly()),
                    SizedBox(width=10),
                    Button(text="hide", on_click=hide_loading),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="show 非阻塞（可点击底层）", on_click=lambda e: show_loading(blocking=False)),
                    SizedBox(width=10),
                    Button(text="show×2 → hide×1（仍显示）", on_click=demo_reference_count),
                    SizedBox(width=10),
                    Button(text="hide 全部（计数归零）", on_click=hide_all_loading),
                ]
            ),
            SizedBox(height=10),
            Text(text=service_status, color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="加载动画组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    window_loading = window.loading  # 0.8 服务：整窗遮罩由 loading 命名层承载
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("加载动画组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 独立 Spin - 不同尺寸")
    print("  2. 包裹子组件 - 加载遮罩")
    print("  3. 自定义颜色")
    print("  4. 不同透明度遮罩")
    print("  5. 响应式切换 loading 状态")
    print("  6. 不同加载指示器 - Spin / SimpleLoading / DotLoading")
    print("  7. SimpleLoading & DotLoading 包裹子组件")
    print("  8. Spin tip / delay - 提示文字与延迟显示")
    print("  9. 窗口 Loading 服务 - window.loading.show/hide（引用计数，默认阻塞）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
