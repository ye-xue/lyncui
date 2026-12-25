#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
响应式设计综合演示

演示内容：
1. Window.on_resize 回调 - 窗口尺寸变化时触发
2. MediaQuery.of() - 获取窗口尺寸、断点信息
3. LayoutBuilder - 根据约束动态切换布局
4. on_window_resize 钩子 - 组件级 resize 通知
"""

from lyncui.core import Color, create_signal
from lyncui.ui import (
    Column,
    Container,
    Expanded,
    LayoutBuilder,
    ListView,
    MediaQuery,
    MediaQueryData,
    Row,
    SizedBox,
    Text,
    Window,
)


def create_demo_window():
    # 响应式状态
    width_text, set_width_text = create_signal("--")
    height_text, set_height_text = create_signal("--")
    breakpoint_text, set_breakpoint_text = create_signal("--")
    resize_count, set_resize_count = create_signal(0)
    mq_size_text, set_mq_size_text = create_signal("--")
    device_label, set_device_label = create_signal("--")

    def on_resize(new_w, new_h, old_w, old_h):
        """Window 级别的 resize 回调"""
        set_width_text(str(new_w))
        set_height_text(str(new_h))
        set_resize_count(resize_count() + 1)
        # 回调没有组件上下文，无法调用 MediaQuery.of；这里用 MediaQueryData
        # 手动构造快照演示断点计算（面板内改用 MediaQuery.of 读取窗口同步的数据）
        data = MediaQueryData(new_w, new_h)
        set_breakpoint_text(data.breakpoint)

    # ===== 区域1: 尺寸信息面板 =====
    info_panel = Container(
        padding=15,
        color=Color.from_hex("#F0F9EB"),
        border_radius=8,
        border_color=Color.from_hex("#E1F3D8"),
        border_width=1,
        child=Column(
            children=[
                Text(text="窗口尺寸信息", font_size=16, strong=True),
                SizedBox(height=10),
                Row(
                    children=[
                        Text(text="宽度：", font_size=14),
                        Text(text=width_text, font_size=14, strong=True, color="primary"),
                        Text(text=" px", font_size=14),
                        SizedBox(width=20),
                        Text(text="高度：", font_size=14),
                        Text(text=height_text, font_size=14, strong=True, color="primary"),
                        Text(text=" px", font_size=14),
                    ],
                ),
                SizedBox(height=8),
                Row(
                    children=[
                        Text(text="当前断点：", font_size=14),
                        Text(text=breakpoint_text, font_size=14, strong=True, type="success"),
                        SizedBox(width=20),
                        Text(text="resize 次数：", font_size=14),
                        Text(text=resize_count, font_size=14, strong=True, type="warning"),
                    ],
                ),
            ],
            spacing=0,
        ),
    )

    # ===== 区域2: LayoutBuilder 响应式布局 =====
    def build_responsive_layout(constraints):
        """根据约束宽度切换布局"""
        w = constraints.max_width
        if w == float("inf"):
            w = 800

        if w >= 768:
            # 桌面布局：三列
            return Row(
                children=[
                    Expanded(
                        child=Container(
                            height=120,
                            padding=15,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=8,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Column(
                                children=[
                                    Text(text="桌面布局", font_size=16, strong=True, color="primary"),
                                    SizedBox(height=5),
                                    Text(text="宽度 >= 768px", font_size=12, color="info"),
                                    SizedBox(height=5),
                                    Text(text="三列并排显示", font_size=12, color="info"),
                                ],
                                spacing=0,
                            ),
                        ),
                    ),
                    SizedBox(width=10),
                    Expanded(
                        child=Container(
                            height=120,
                            padding=15,
                            color=Color.from_hex("#F0F9EB"),
                            border_radius=8,
                            border_color=Color.from_hex("#C2E7B0"),
                            border_width=1,
                            child=Column(
                                children=[
                                    Text(text="LayoutBuilder", font_size=16, strong=True, type="success"),
                                    SizedBox(height=5),
                                    Text(text="自动检测宽度", font_size=12, color="info"),
                                    SizedBox(height=5),
                                    Text(text="动态切换布局", font_size=12, color="info"),
                                ],
                                spacing=0,
                            ),
                        ),
                    ),
                    SizedBox(width=10),
                    Expanded(
                        child=Container(
                            height=120,
                            padding=15,
                            color=Color.from_hex("#FDF6EC"),
                            border_radius=8,
                            border_color=Color.from_hex("#F5DAB1"),
                            border_width=1,
                            child=Column(
                                children=[
                                    Text(text="响应式", font_size=16, strong=True, type="warning"),
                                    SizedBox(height=5),
                                    Text(text="拖拽窗口边缘", font_size=12, color="info"),
                                    SizedBox(height=5),
                                    Text(text="观察布局变化", font_size=12, color="info"),
                                ],
                                spacing=0,
                            ),
                        ),
                    ),
                ],
            )
        elif w >= 500:
            # 平板布局：两列
            return Column(
                children=[
                    Row(
                        children=[
                            Expanded(
                                child=Container(
                                    height=100,
                                    padding=15,
                                    color=Color.from_hex("#ECF5FF"),
                                    border_radius=8,
                                    border_color=Color.from_hex("#B3D8FF"),
                                    border_width=1,
                                    child=Column(
                                        children=[
                                            Text(text="平板布局", font_size=16, strong=True, color="primary"),
                                            SizedBox(height=5),
                                            Text(text="500~768px 两列", font_size=12, color="info"),
                                        ],
                                        spacing=0,
                                    ),
                                ),
                            ),
                            SizedBox(width=10),
                            Expanded(
                                child=Container(
                                    height=100,
                                    padding=15,
                                    color=Color.from_hex("#F0F9EB"),
                                    border_radius=8,
                                    border_color=Color.from_hex("#C2E7B0"),
                                    border_width=1,
                                    child=Column(
                                        children=[
                                            Text(text="LayoutBuilder", font_size=16, strong=True, type="success"),
                                            SizedBox(height=5),
                                            Text(text="自动适配", font_size=12, color="info"),
                                        ],
                                        spacing=0,
                                    ),
                                ),
                            ),
                        ],
                    ),
                    SizedBox(height=10),
                    Container(
                        height=80,
                        padding=15,
                        color=Color.from_hex("#FDF6EC"),
                        border_radius=8,
                        border_color=Color.from_hex("#F5DAB1"),
                        border_width=1,
                        child=Text(text="第三列独占一行", font_size=14, strong=True, type="warning"),
                    ),
                ],
                spacing=0,
            )
        else:
            # 手机布局：单列
            return Column(
                children=[
                    Container(
                        height=80,
                        padding=15,
                        color=Color.from_hex("#ECF5FF"),
                        border_radius=8,
                        border_color=Color.from_hex("#B3D8FF"),
                        border_width=1,
                        child=Column(
                            children=[
                                Text(text="手机布局", font_size=16, strong=True, color="primary"),
                                SizedBox(height=3),
                                Text(text="< 500px 单列", font_size=12, color="info"),
                            ],
                            spacing=0,
                        ),
                    ),
                    SizedBox(height=10),
                    Container(
                        height=80,
                        padding=15,
                        color=Color.from_hex("#F0F9EB"),
                        border_radius=8,
                        border_color=Color.from_hex("#C2E7B0"),
                        border_width=1,
                        child=Text(text="每列独占一行", font_size=14, strong=True, type="success"),
                    ),
                    SizedBox(height=10),
                    Container(
                        height=80,
                        padding=15,
                        color=Color.from_hex("#FDF6EC"),
                        border_radius=8,
                        border_color=Color.from_hex("#F5DAB1"),
                        border_width=1,
                        child=Text(text="拖拽窗口观察变化", font_size=14, strong=True, type="warning"),
                    ),
                ],
                spacing=0,
            )

    # ===== 区域3: MediaQuery 查询示例 =====
    def _device_label(data: MediaQueryData) -> str:
        if data.is_mobile:
            return "Mobile"
        if data.is_tablet:
            return "Tablet"
        if data.is_large_desktop:
            return "Large Desktop"
        return "Desktop"

    def _sync_from_media_query(panel):
        """经 MediaQuery.of() 读取窗口同步的尺寸快照（on_mount / resize 均调用）"""
        data = MediaQuery.of(panel)
        set_mq_size_text(f"{data.width} × {data.height} px")
        set_device_label(_device_label(data))

    class MediaQueryPanel(Column):
        """演示 on_window_resize 钩子 + MediaQuery.of()"""

        def on_mount(self):
            super().on_mount()
            _sync_from_media_query(self)

        def on_window_resize(self, new_w, new_h, old_w, old_h):
            """组件级 resize 钩子：Window 已先同步 MediaQueryData"""
            _sync_from_media_query(self)

    media_query_panel = MediaQueryPanel(
        children=[
            Text(text="MediaQuery 查询", font_size=18, strong=True),
            SizedBox(height=10),
            Row(
                children=[
                    Container(
                        padding=8,
                        color=Color.from_hex("#FDF6EC"),
                        border_radius=4,
                        border_color=Color.from_hex("#FAECD8"),
                        border_width=1,
                        child=Row(
                            children=[
                                Text(text="设备类型：", font_size=14),
                                Text(text=device_label, font_size=14, strong=True, type="warning"),
                            ],
                        ),
                    ),
                    SizedBox(width=15),
                    Container(
                        padding=8,
                        color=Color.from_hex("#F0F9EB"),
                        border_radius=4,
                        border_color=Color.from_hex("#E1F3D8"),
                        border_width=1,
                        child=Row(
                            children=[
                                Text(text="MediaQuery 尺寸：", font_size=14),
                                Text(text=mq_size_text, font_size=14, strong=True, type="success"),
                            ],
                        ),
                    ),
                    SizedBox(width=15),
                    Container(
                        padding=8,
                        color=Color.from_hex("#FEF0F0"),
                        border_radius=4,
                        border_color=Color.from_hex("#FDE2E2"),
                        border_width=1,
                        child=Text(text="拖拽窗口 → 自动更新", font_size=14, color="danger"),
                    ),
                ],
            ),
        ],
    )

    # ===== 组装 =====
    content = Column(
        children=[
            Text(text="响应式设计综合演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="拖拽窗口边缘观察布局自动切换", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  窗口尺寸信息 (on_resize)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Window(on_resize=callback) 窗口尺寸变化时触发回调", color="info", font_size=12),
            SizedBox(height=15),
            info_panel,
            SizedBox(height=30),
            Text(text="2  LayoutBuilder 响应式布局", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="根据约束宽度自动切换：桌面(3列) → 平板(2列) → 手机(1列)", color="info", font_size=12),
            SizedBox(height=15),
            LayoutBuilder(builder=build_responsive_layout),
            SizedBox(height=30),
            Text(text="3  MediaQuery 上下文查询", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="组件通过 MediaQuery.of() 获取尺寸信息，通过 on_window_resize 感知变化", color="info", font_size=12),
            SizedBox(height=15),
            media_query_panel,
            SizedBox(height=30),
            Text(text="4  断点参考", font_size=18, strong=True),
            SizedBox(height=10),
            Container(
                padding=12,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=Column(
                    children=[
                        Row(
                            children=[
                                Container(width=16, height=16, color=Color.from_hex("#F56C6C"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="xs  < 768px   Mobile", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=16, height=16, color=Color.from_hex("#E6A23C"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="sm  768~992px  Tablet Portrait", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=16, height=16, color=Color.from_hex("#409EFF"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="md  992~1200px Desktop", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=16, height=16, color=Color.from_hex("#67C23A"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="lg/xl  >= 1200px  Large Desktop", font_size=14),
                            ]
                        ),
                    ],
                    spacing=0,
                ),
            ),
        ],
        spacing=0,
    )

    window = Window(
        title="响应式设计综合演示",
        width=900,
        height=900,
        on_resize=on_resize,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 60)
    print("响应式设计综合演示")
    print("=" * 60)
    print()
    print("  1. on_resize - 窗口尺寸变化回调")
    print("  2. LayoutBuilder - 根据约束动态切换布局")
    print("  3. MediaQuery.of() - 获取尺寸/断点信息")
    print("  4. on_window_resize - 组件级 resize 钩子")
    print()
    print("  提示：拖拽窗口边缘观察布局自动切换")
    print("=" * 60)

    window = create_demo_window()
    window.run()
