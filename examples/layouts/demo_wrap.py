#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Wrap 自动换行布局完整演示

演示内容：
1. 基础换行 - 子组件超出宽度自动换行
2. spacing / run_spacing - 水平与垂直间距
3. 主轴对齐 - alignment (start/center/end/spaceBetween/spaceAround/spaceEvenly)
4. 交叉轴对齐 - cross_axis_align (start/center/end)
5. Flexible / Expanded - 弹性子组件按比例分配空间
6. 混合布局 - 固定宽度 + 弹性宽度子项
7. 实际应用 - 响应式标签栏 / 博客标签
"""

from lyncui.core import Color
from lyncui.ui import (
    Column,
    Container,
    Divider,
    Expanded,
    Flexible,
    ListView,
    SizedBox,
    Text,
    Window,
    Wrap,
)
from lyncui.ui.enums import RunAlignment, WrapDirection


def _make_tag(text: str, color: str):
    """创建一个彩色色块标签"""
    return Container(
        width=20,
        height=20,
        padding=4,
        margin=2,
        color=Color.from_hex(color),
        border_radius=4,
    )


def create_demo_window():
    content = Column(
        children=[
            Text(text="Wrap 自动换行布局完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="子组件超出可用宽度时自动换行，支持对齐、间距、弹性布局", color="info", font_size=14),
            SizedBox(height=30),
            # ===== 1. 基础换行 =====
            Text(text="1  基础换行", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="默认 start 对齐，超出宽度自动换行", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag("标签 1", "#409EFF"),
                        _make_tag("标签 2", "#67C23A"),
                        _make_tag("标签 3", "#E6A23C"),
                        _make_tag("标签 4", "#F56C6C"),
                        _make_tag("标签 5", "#909399"),
                        _make_tag("标签 6", "#409EFF"),
                        _make_tag("标签 7", "#67C23A"),
                        _make_tag("标签 8", "#E6A23C"),
                        _make_tag("标签 9", "#F56C6C"),
                        _make_tag("标签 10", "#909399"),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=30),
            # ===== 2. spacing / run_spacing =====
            Text(text="2  间距控制", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="spacing=4, run_spacing=4（紧凑间距）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag(f"T{i}", c)
                        for i, c in enumerate(
                            ["#409EFF", "#67C23A", "#E6A23C", "#F56C6C", "#909399", "#409EFF", "#67C23A"]
                        )
                    ],
                    spacing=4,
                    run_spacing=4,
                ),
            ),
            SizedBox(height=10),
            Text(text="spacing=20, run_spacing=16（宽松间距）", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag(f"T{i}", c)
                        for i, c in enumerate(
                            ["#409EFF", "#67C23A", "#E6A23C", "#F56C6C", "#909399", "#409EFF", "#67C23A"]
                        )
                    ],
                    spacing=20,
                    run_spacing=16,
                ),
            ),
            SizedBox(height=30),
            # ===== 3. 主轴对齐方式 =====
            Text(text="3  主轴对齐 (alignment)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="center 对齐", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag("短标签", "#409EFF"),
                        _make_tag("中等长度标签", "#67C23A"),
                        _make_tag("长标签内容示例", "#E6A23C"),
                        _make_tag("短", "#F56C6C"),
                        _make_tag("另一个中等标签", "#909399"),
                        _make_tag("末标签", "#409EFF"),
                    ],
                    spacing=8,
                    run_spacing=8,
                    alignment="center",
                ),
            ),
            SizedBox(height=10),
            Text(text="end 对齐", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag("短标签", "#409EFF"),
                        _make_tag("中等长度标签", "#67C23A"),
                        _make_tag("长标签内容示例", "#E6A23C"),
                        _make_tag("短", "#F56C6C"),
                        _make_tag("另一个中等标签", "#909399"),
                        _make_tag("末标签", "#409EFF"),
                    ],
                    spacing=8,
                    run_spacing=8,
                    alignment="end",
                ),
            ),
            SizedBox(height=10),
            Text(text="spaceEvenly 对齐", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        _make_tag("短标签", "#409EFF"),
                        _make_tag("中等长度标签", "#67C23A"),
                        _make_tag("长标签内容示例", "#E6A23C"),
                        _make_tag("短", "#F56C6C"),
                        _make_tag("另一个中等标签", "#909399"),
                    ],
                    spacing=8,
                    run_spacing=8,
                    alignment="space_evenly",
                ),
            ),
            SizedBox(height=30),
            # ===== 4. 交叉轴对齐方式 =====
            Text(text="4  交叉轴对齐 (cross_axis_align)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="不同行高的标签组，交叉轴 center 对齐", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(width=20, height=30, padding=4, color=Color.from_hex("#409EFF"), border_radius=4),
                        Container(width=22, height=40, padding=4, color=Color.from_hex("#67C23A"), border_radius=4),
                        Container(width=26, height=24, padding=4, color=Color.from_hex("#E6A23C"), border_radius=4),
                        Container(width=20, height=36, padding=4, color=Color.from_hex("#F56C6C"), border_radius=4),
                        Container(width=20, height=28, padding=4, color=Color.from_hex("#909399"), border_radius=4),
                        Container(width=24, height=44, padding=4, color=Color.from_hex("#409EFF"), border_radius=4),
                        Container(width=28, height=32, padding=4, color=Color.from_hex("#67C23A"), border_radius=4),
                        Container(width=24, height=26, padding=4, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                    spacing=8,
                    run_spacing=8,
                    cross_axis_align="center",
                ),
            ),
            SizedBox(height=10),
            Text(text="交叉轴 end 对齐", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(width=20, height=30, padding=4, color=Color.from_hex("#409EFF"), border_radius=4),
                        Container(width=22, height=40, padding=4, color=Color.from_hex("#67C23A"), border_radius=4),
                        Container(width=24, height=24, padding=4, color=Color.from_hex("#E6A23C"), border_radius=4),
                        Container(width=20, height=36, padding=4, color=Color.from_hex("#F56C6C"), border_radius=4),
                        Container(width=20, height=28, padding=4, color=Color.from_hex("#909399"), border_radius=4),
                    ],
                    spacing=8,
                    run_spacing=8,
                    cross_axis_align="end",
                ),
            ),
            SizedBox(height=30),
            # ===== 5. Flexible / Expanded =====
            Text(text="5  Flexible / Expanded 弹性子组件", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Expanded - 填满行内剩余空间", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(
                            width=80,
                            height=40,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="固定80", font_size=12, color="primary"),
                        ),
                        SizedBox(width=8),
                        Expanded(
                            child=Container(
                                height=40,
                                color=Color.from_hex("#F0F9EB"),
                                border_radius=4,
                                border_color=Color.from_hex("#C2E7B0"),
                                border_width=1,
                                child=Text(text="Expanded 填满", font_size=12, type="success"),
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=10),
            Text(text="Flexible - 按 flex 比例分配空间 (1:2:1)", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#ECF5FF"),
                                border_radius=4,
                                border_color=Color.from_hex("#B3D8FF"),
                                border_width=1,
                                child=Text(text="flex=1", font_size=12, color="primary"),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=2,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#F0F9EB"),
                                border_radius=4,
                                border_color=Color.from_hex("#C2E7B0"),
                                border_width=1,
                                child=Text(text="flex=2", font_size=12, type="success"),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#FDF6EC"),
                                border_radius=4,
                                border_color=Color.from_hex("#F5DAB1"),
                                border_width=1,
                                child=Text(text="flex=1", font_size=12, type="warning"),
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=10),
            Text(text="Flexible - 比例 3:2:1", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Flexible(
                            flex=3,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#FEF0F0"),
                                border_radius=4,
                                border_color=Color.from_hex("#FDE2E2"),
                                border_width=1,
                                child=Text(text="flex=3 (3/6)", font_size=12, color="danger"),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=2,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#F4F4F5"),
                                border_radius=4,
                                border_color=Color.from_hex("#D3D4D6"),
                                border_width=1,
                                child=Text(text="flex=2 (2/6)", font_size=12),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#ECF5FF"),
                                border_radius=4,
                                border_color=Color.from_hex("#B3D8FF"),
                                border_width=1,
                                child=Text(text="flex=1", font_size=12, color="primary"),
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=30),
            # ===== 6. 混合布局 =====
            Text(text="6  混合布局：固定 + 弹性", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="固定宽度子项 + Flexible 子项混合排列", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(
                            width=100,
                            height=40,
                            color=Color.from_hex("#ECF5FF"),
                            border_radius=4,
                            border_color=Color.from_hex("#B3D8FF"),
                            border_width=1,
                            child=Text(text="固定100", font_size=12, color="primary"),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#F0F9EB"),
                                border_radius=4,
                                border_color=Color.from_hex("#C2E7B0"),
                                border_width=1,
                                child=Text(text="flex=1", font_size=12, type="success"),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#FDF6EC"),
                                border_radius=4,
                                border_color=Color.from_hex("#F5DAB1"),
                                border_width=1,
                                child=Text(text="flex=1", font_size=12, type="warning"),
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=10),
            Text(text="换行后 Flexible 重新分配空间：", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                width=300,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(
                            width=120,
                            height=40,
                            color=Color.from_hex("#FEF0F0"),
                            border_radius=4,
                            border_color=Color.from_hex("#FDE2E2"),
                            border_width=1,
                            child=Text(text="固定120", font_size=12, color="danger"),
                        ),
                        SizedBox(width=8),
                        Container(
                            width=120,
                            height=40,
                            color=Color.from_hex("#F4F4F5"),
                            border_radius=4,
                            border_color=Color.from_hex("#D3D4D6"),
                            border_width=1,
                            child=Text(text="固定120", font_size=12),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=1,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#ECF5FF"),
                                border_radius=4,
                                border_color=Color.from_hex("#B3D8FF"),
                                border_width=1,
                                child=Text(text="flex=1 (换行)", font_size=12, color="primary"),
                            ),
                        ),
                        SizedBox(width=8),
                        Flexible(
                            flex=2,
                            child=Container(
                                height=40,
                                color=Color.from_hex("#F0F9EB"),
                                border_radius=4,
                                border_color=Color.from_hex("#C2E7B0"),
                                border_width=1,
                                child=Text(text="flex=2 (换行)", font_size=12, type="success"),
                            ),
                        ),
                    ],
                    spacing=8,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=30),
            # ===== 7. 垂直换行 =====
            Text(text="7  垂直换行方向 (direction=VERTICAL)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="direction 控制排列方向，VERTICAL 时子组件从上到下排列，超出换列", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                height=300,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Wrap(
                    children=[
                        Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=60, color=Color.from_hex("#67C23A"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=50, color=Color.from_hex("#E6A23C"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=35, color=Color.from_hex("#F56C6C"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=55, color=Color.from_hex("#909399"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=45, color=Color.from_hex("#409EFF"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        SizedBox(height=6),
                        Container(width=60, height=50, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                    direction=WrapDirection.VERTICAL,
                    spacing=6,
                    run_spacing=8,
                ),
            ),
            SizedBox(height=5),
            Text(text="子组件垂直排列，超出容器高度后自动换列，适用于纵向标签列表等场景", color="info", font_size=12),
            SizedBox(height=30),
            # ===== 8. run_alignment 行对齐 =====
            Text(text="8  行对齐方式 (run_alignment)", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="run_alignment 控制多行/多列在交叉轴方向的对齐方式", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                spacing=10,
                children=[
                    Text(text="RunAlignment.START（默认） — 行从顶部开始排列", font_size=12),
                    SizedBox(height=3),
                    Container(
                        width=500,
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Wrap(
                            children=[
                                Container(width=140, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#909399"), border_radius=4),
                            ],
                            spacing=8,
                            run_spacing=8,
                            run_alignment=RunAlignment.START,
                        ),
                    ),
                    Text(text="RunAlignment.CENTER — 行垂直居中", font_size=12),
                    SizedBox(height=3),
                    Container(
                        width=500,
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Wrap(
                            children=[
                                Container(width=140, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#909399"), border_radius=4),
                            ],
                            spacing=8,
                            run_spacing=8,
                            run_alignment=RunAlignment.CENTER,
                        ),
                    ),
                    Text(text="RunAlignment.END — 行底部对齐", font_size=12),
                    SizedBox(height=3),
                    Container(
                        width=500,
                        height=160,
                        padding=10,
                        color=Color.from_hex("#F0F0F0"),
                        border_radius=4,
                        child=Wrap(
                            children=[
                                Container(width=140, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                                Container(width=140, height=40, color=Color.from_hex("#909399"), border_radius=4),
                            ],
                            spacing=8,
                            run_spacing=8,
                            run_alignment=RunAlignment.END,
                        ),
                    ),
                ],
            ),
            SizedBox(height=30),
            # ===== 9. 实际应用 =====
            Text(text="9  实际应用", font_size=18, strong=True),
            SizedBox(height=10),
            # 9a. 博客标签
            Text(text="博客文章标签", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                width=500,
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Text(text="文章标题：Python GUI 框架开发实践", font_size=16, strong=True),
                        SizedBox(height=10),
                        Text(text="发布于 2026-05-08  |  阅读 1024 次", color="info", font_size=12),
                        SizedBox(height=15),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="标签：", font_size=14, strong=True),
                        SizedBox(height=8),
                        Wrap(
                            children=[
                                _make_tag("Python", "#409EFF"),
                                _make_tag("GUI", "#67C23A"),
                                _make_tag("桌面开发", "#E6A23C"),
                                _make_tag("Flutter", "#F56C6C"),
                                _make_tag("开源项目", "#909399"),
                                _make_tag("设计模式", "#409EFF"),
                            ],
                            spacing=6,
                            run_spacing=6,
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=15),
            # 9b. 响应式标签栏
            Text(text="响应式导航标签栏", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                width=500,
                padding=10,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Wrap(
                    children=[
                        Container(
                            padding=8,
                            color=Color.from_hex("#409EFF"),
                            border_radius=4,
                            child=Text(text="首页", font_size=14, color="primary"),
                        ),
                        SizedBox(width=6),
                        Container(
                            padding=8,
                            color=Color.from_hex("#DCDFE6"),
                            border_radius=4,
                            child=Text(text="产品", font_size=14),
                        ),
                        SizedBox(width=6),
                        Container(
                            padding=8,
                            color=Color.from_hex("#DCDFE6"),
                            border_radius=4,
                            child=Text(text="关于", font_size=14),
                        ),
                        SizedBox(width=6),
                        Expanded(
                            child=Container(
                                padding=8,
                                color=Color.from_hex("#F5F7FA"),
                                border_radius=4,
                                child=Text(text="搜索栏...", font_size=14, color="info"),
                            ),
                        ),
                    ],
                    spacing=6,
                    run_spacing=6,
                ),
            ),
        ],
        spacing=0,
    )

    window = Window(
        title="Wrap 自动换行布局完整演示",
        width=700,
        height=1200,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 60)
    print("Wrap 自动换行布局完整演示")
    print("=" * 60)
    print()
    print("  1. 基础换行")
    print("  2. 间距控制 (spacing / run_spacing)")
    print("  3. 主轴对齐 (alignment)")
    print("  4. 交叉轴对齐 (cross_axis_align)")
    print("  5. Flexible / Expanded 弹性子组件")
    print("  6. 混合布局：固定 + 弹性")
    print("  7. 垂直换行方向 (direction=VERTICAL)")
    print("  8. 行对齐方式 (run_alignment)")
    print("  9. 实际应用")
    print()
    print("=" * 60)

    window = create_demo_window()
    window.run()
