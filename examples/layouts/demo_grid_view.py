#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
GridView 网格布局完整演示

演示内容：
1. 固定列数 - columns 参数
2. 自适应列数 - max_cross_axis_extent 参数
3. 间距控制 - spacing / run_spacing
4. 对齐方式 - main_axis_align / cross_axis_align
5. LayoutBuilder + GridView 响应式
6. 实际应用 - 卡片网格
"""

from lyncui.core import Color
from lyncui.ui import (
    Column,
    Container,
    GridView,
    LayoutBuilder,
    ListView,
    Row,
    SizedBox,
    Text,
    Window,
)


def _make_card(title, desc, color):
    """创建一个示例卡片"""
    return Container(
        padding=15,
        color=Color.from_hex("#FFFFFF"),
        border_radius=8,
        border_color=Color.from_hex("#DCDFE6"),
        border_width=1,
        child=Column(
            children=[
                Container(width=20, height=6, color=color, border_radius=3),
                SizedBox(height=10),
                Text(text=title, font_size=14, strong=True),
                SizedBox(height=5),
                Text(text=desc, font_size=12, color="info"),
            ],
            spacing=0,
        ),
    )


def _resolve_width(constraints):
    """LayoutBuilder 辅助：获取实际可用宽度"""
    w = constraints.max_width
    if w == float("inf"):
        return 800
    return w


def _make_color_block(color, height=60):
    """创建一个纯色块"""
    return Container(
        height=height,
        color=color,
        border_radius=4,
        border_color=Color.from_hex("#DCDFE6"),
        border_width=1,
    )


def create_demo_window():
    content = Column(
        children=[
            Text(text="GridView 网格布局完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="将子组件按网格排列，支持固定列数和自适应列数", color="info", font_size=14),
            SizedBox(height=30),
            # ===== 1. 固定列数 =====
            Text(text="1  固定列数 (columns)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="columns=2", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=2,
                    spacing=10,
                    run_spacing=10,
                    children=[
                        _make_color_block(Color.from_hex("#ECF5FF"), 50),
                        _make_color_block(Color.from_hex("#F0F9EB"), 50),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="columns=3", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=10,
                    run_spacing=10,
                    children=[
                        _make_color_block(Color.from_hex("#ECF5FF"), 50),
                        _make_color_block(Color.from_hex("#F0F9EB"), 50),
                        _make_color_block(Color.from_hex("#FDF6EC"), 50),
                        _make_color_block(Color.from_hex("#FEF0F0"), 50),
                        _make_color_block(Color.from_hex("#F4F4F5"), 50),
                        _make_color_block(Color.from_hex("#ECF5FF"), 50),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="columns=4", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=4,
                    spacing=8,
                    run_spacing=8,
                    children=[
                        _make_color_block(Color.from_hex("#409EFF"), 40),
                        _make_color_block(Color.from_hex("#67C23A"), 40),
                        _make_color_block(Color.from_hex("#E6A23C"), 40),
                        _make_color_block(Color.from_hex("#F56C6C"), 40),
                        _make_color_block(Color.from_hex("#909399"), 40),
                        _make_color_block(Color.from_hex("#409EFF"), 40),
                        _make_color_block(Color.from_hex("#67C23A"), 40),
                        _make_color_block(Color.from_hex("#E6A23C"), 40),
                    ],
                ),
            ),
            SizedBox(height=30),
            # ===== 2. 自适应列数 =====
            Text(text="2  自适应列数 (max_cross_axis_extent)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="列数 = (可用宽度 + spacing) / (max_cross_axis_extent + spacing)", color="info", font_size=12),
            SizedBox(height=5),
            Text(text="拖拽窗口边缘观察列数自动变化", color="info", font_size=12),
            SizedBox(height=15),
            Text(text="max_cross_axis_extent=200（每格最大200px）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    max_cross_axis_extent=200,
                    spacing=10,
                    run_spacing=10,
                    children=[
                        _make_card(f"卡片 {i + 1}", f"第{i + 1}项", c)
                        for i, c in enumerate(
                            [
                                Color.from_hex("#409EFF"),
                                Color.from_hex("#67C23A"),
                                Color.from_hex("#E6A23C"),
                                Color.from_hex("#F56C6C"),
                                Color.from_hex("#909399"),
                                Color.from_hex("#409EFF"),
                                Color.from_hex("#67C23A"),
                                Color.from_hex("#E6A23C"),
                                Color.from_hex("#F56C6C"),
                            ]
                        )
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="max_cross_axis_extent=120（每格最大120px，列数更多）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    max_cross_axis_extent=120,
                    spacing=8,
                    run_spacing=8,
                    children=[
                        _make_color_block(c, 50)
                        for c in [
                            Color.from_hex("#409EFF"),
                            Color.from_hex("#67C23A"),
                            Color.from_hex("#E6A23C"),
                            Color.from_hex("#F56C6C"),
                            Color.from_hex("#909399"),
                            Color.from_hex("#409EFF"),
                            Color.from_hex("#67C23A"),
                            Color.from_hex("#E6A23C"),
                            Color.from_hex("#F56C6C"),
                            Color.from_hex("#909399"),
                        ]
                    ],
                ),
            ),
            SizedBox(height=30),
            # ===== 3. 间距控制 =====
            Text(text="3  间距控制 (spacing / run_spacing)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="spacing=4, run_spacing=4（紧凑间距）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=4,
                    spacing=4,
                    run_spacing=4,
                    children=[
                        _make_color_block(c, 40)
                        for c in [
                            Color.from_hex("#409EFF"),
                            Color.from_hex("#67C23A"),
                            Color.from_hex("#E6A23C"),
                            Color.from_hex("#F56C6C"),
                            Color.from_hex("#909399"),
                            Color.from_hex("#409EFF"),
                            Color.from_hex("#67C23A"),
                            Color.from_hex("#E6A23C"),
                        ]
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="spacing=20, run_spacing=16（宽松间距）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=20,
                    run_spacing=16,
                    children=[
                        _make_color_block(c, 50)
                        for c in [Color.from_hex("#409EFF"), Color.from_hex("#67C23A"), Color.from_hex("#E6A23C"), Color.from_hex("#F56C6C"), Color.from_hex("#909399"), Color.from_hex("#409EFF")]
                    ],
                ),
            ),
            SizedBox(height=30),
            # ===== 4. main_axis_align 主轴对齐 =====
            Text(text="4  主轴对齐 (main_axis_align)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="main_axis_align 控制每行内子组件的水平排列方式", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="main_axis_align='start'（默认）—— 左对齐", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=500,
                        padding=10,
                        color=Color.from_hex("#F5F7FA"),
                        border_radius=8,
                        child=GridView(
                            columns=3,
                            spacing=10,
                            run_spacing=10,
                            main_axis_align="start",
                            children=[
                                Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                            ],
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="main_axis_align='center' —— 居中", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=500,
                        padding=10,
                        color=Color.from_hex("#F5F7FA"),
                        border_radius=8,
                        child=GridView(
                            columns=3,
                            spacing=10,
                            run_spacing=10,
                            main_axis_align="center",
                            children=[
                                Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                            ],
                        ),
                    ),
                    SizedBox(height=10),
                    Text(text="main_axis_align='end' —— 右对齐", font_size=12),
                    SizedBox(height=5),
                    Container(
                        width=500,
                        padding=10,
                        color=Color.from_hex("#F5F7FA"),
                        border_radius=8,
                        child=GridView(
                            columns=3,
                            spacing=10,
                            run_spacing=10,
                            main_axis_align="end",
                            children=[
                                Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=60, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                            ],
                        ),
                    ),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            # ===== 5. cross_axis_align 交叉轴对齐 =====
            Text(text="5  交叉轴对齐 (cross_axis_align)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="cross_axis_align='start'（顶部对齐，默认）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=10,
                    run_spacing=10,
                    cross_axis_align="start",
                    children=[
                        Container(
                            height=40,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="h=40", font_size=12, color="primary"),
                        ),
                        Container(
                            height=60,
                            color=Color.from_hex("#F0F9EB"),
                            border_radius=4,
                            border_color=Color.from_hex("#C2E7B0"),
                            border_width=1,
                            child=Text(text="h=60", font_size=12, type="success"),
                        ),
                        Container(
                            height=30,
                            color=Color.from_hex("#FDF6EC"),
                            border_radius=4,
                            border_color=Color.from_hex("#F5DAB1"),
                            border_width=1,
                            child=Text(text="h=30", font_size=12, type="warning"),
                        ),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="cross_axis_align='center'（不同高度子组件垂直居中）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=10,
                    run_spacing=10,
                    cross_axis_align="center",
                    children=[
                        Container(
                            height=40,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="h=40", font_size=12, color="primary"),
                        ),
                        Container(
                            height=60,
                            color=Color.from_hex("#F0F9EB"),
                            border_radius=4,
                            border_color=Color.from_hex("#C2E7B0"),
                            border_width=1,
                            child=Text(text="h=60", font_size=12, type="success"),
                        ),
                        Container(
                            height=30,
                            color=Color.from_hex("#FDF6EC"),
                            border_radius=4,
                            border_color=Color.from_hex("#F5DAB1"),
                            border_width=1,
                            child=Text(text="h=30", font_size=12, type="warning"),
                        ),
                        Container(
                            height=50,
                            color=Color.from_hex("#FEF0F0"),
                            border_radius=4,
                            border_color=Color.from_hex("#FDE2E2"),
                            border_width=1,
                            child=Text(text="h=50", font_size=12, color="danger"),
                        ),
                        Container(
                            height=35,
                            color=Color.from_hex("#F4F4F5"),
                            border_radius=4,
                            border_color=Color.from_hex("#D3D4D6"),
                            border_width=1,
                            child=Text(text="h=35", font_size=12),
                        ),
                        Container(
                            height=55,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="h=55", font_size=12, color="primary"),
                        ),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="cross_axis_align='end'（底部对齐）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=10,
                    run_spacing=10,
                    cross_axis_align="end",
                    children=[
                        Container(
                            height=40,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="h=40", font_size=12, color="primary"),
                        ),
                        Container(
                            height=60,
                            color=Color.from_hex("#F0F9EB"),
                            border_radius=4,
                            border_color=Color.from_hex("#C2E7B0"),
                            border_width=1,
                            child=Text(text="h=60", font_size=12, type="success"),
                        ),
                        Container(
                            height=30,
                            color=Color.from_hex("#FDF6EC"),
                            border_radius=4,
                            border_color=Color.from_hex("#F5DAB1"),
                            border_width=1,
                            child=Text(text="h=30", font_size=12, type="warning"),
                        ),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="cross_axis_align='stretch'（拉伸填满交叉轴高度）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    columns=3,
                    spacing=10,
                    run_spacing=10,
                    cross_axis_align="stretch",
                    children=[
                        Container(
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="stretch 1", font_size=12, color="primary"),
                        ),
                        Container(
                            color=Color.from_hex("#F0F9EB"),
                            border_radius=4,
                            border_color=Color.from_hex("#C2E7B0"),
                            border_width=1,
                            child=Text(text="stretch 2", font_size=12, type="success"),
                        ),
                        Container(
                            color=Color.from_hex("#FDF6EC"),
                            border_radius=4,
                            border_color=Color.from_hex("#F5DAB1"),
                            border_width=1,
                            child=Text(text="stretch 3", font_size=12, type="warning"),
                        ),
                    ],
                ),
            ),
            SizedBox(height=30),
            # ===== 6. LayoutBuilder + GridView 响应式 =====
            Text(text="6  LayoutBuilder + GridView 响应式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="根据窗口宽度动态调整 max_cross_axis_extent，拖拽窗口观察变化", color="info", font_size=12),
            SizedBox(height=15),
            LayoutBuilder(
                builder=lambda constraints: Container(
                    padding=10,
                    color=Color.from_hex("#F5F7FA"),
                    border_radius=8,
                    child=GridView(
                        max_cross_axis_extent=180 if _resolve_width(constraints) >= 600 else 130,
                        spacing=10,
                        run_spacing=10,
                        children=[
                            _make_card(f"响应式 {i + 1}", "拖拽窗口", c)
                            for i, c in enumerate(
                                [
                                    Color.from_hex("#409EFF"),
                                    Color.from_hex("#67C23A"),
                                    Color.from_hex("#E6A23C"),
                                    Color.from_hex("#F56C6C"),
                                    Color.from_hex("#909399"),
                                    Color.from_hex("#409EFF"),
                                    Color.from_hex("#67C23A"),
                                    Color.from_hex("#E6A23C"),
                                ]
                            )
                        ],
                    ),
                ),
            ),
            SizedBox(height=30),
            # ===== 7. 实际应用 - 卡片网格 =====
            Text(text="7  实际应用 - 卡片网格", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="max_cross_axis_extent=160，自适应列数的卡片布局", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                child=GridView(
                    max_cross_axis_extent=160,
                    spacing=12,
                    run_spacing=12,
                    children=[
                        _make_card(
                            ["仪表盘", "用户管理", "订单列表", "数据分析", "系统设置", "消息中心"][i],
                            ["概览与统计", "增删改查", "订单与物流", "图表与报表", "配置与权限", "通知与提醒"][i],
                            c,
                        )
                        for i, c in enumerate([Color.from_hex("#409EFF"), Color.from_hex("#67C23A"), Color.from_hex("#E6A23C"), Color.from_hex("#F56C6C"), Color.from_hex("#909399"), Color.from_hex("#409EFF")])
                    ],
                ),
            ),
            SizedBox(height=30),
            # ===== 参数总结 =====
            Text(text="参数总结", font_size=18, strong=True),
            SizedBox(height=10),
            Container(
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#409EFF"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="columns=N                    → 固定 N 列", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#67C23A"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="max_cross_axis_extent  → 自适应列数", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#E6A23C"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="spacing / run_spacing   → 水平/垂直间距", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#F56C6C"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="cross_axis_align           → 垂直对齐 (start/center/end)", font_size=14),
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
        title="GridView 网格布局完整演示",
        width=800,
        height=1200,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 60)
    print("GridView 网格布局完整演示")
    print("=" * 60)
    print()
    print("  1. 固定列数 (columns)")
    print("  2. 自适应列数 (max_cross_axis_extent)")
    print("  3. 间距控制 (spacing / run_spacing)")
    print("  4. 主轴对齐 (main_axis_align)")
    print("  5. 交叉轴对齐 (cross_axis_align)")
    print("  6. LayoutBuilder + GridView 响应式")
    print("  7. 实际应用 - 卡片网格")
    print()
    print("  提示：拖拽窗口边缘观察自适应列数变化")
    print("=" * 60)

    window = create_demo_window()
    window.run()
