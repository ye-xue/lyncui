#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Flexible + Expanded + Spacer 弹性布局示例

演示内容：
1. Expanded - 子组件填满剩余空间（fit='tight'）
2. Flexible - 子组件在分配空间内保持自身尺寸（fit='loose'）
3. Spacer - 弹性空白间距
4. flex 比例分配 - 多个弹性子组件按比例分配空间
5. 混合使用 - 弹性元素与非弹性元素组合
6. Spacer 的 Column 用法与最小尺寸（min_size）
"""

from lyncui.core import Color
from lyncui.ui import (
    Button,
    Column,
    Container,
    Divider,
    Expanded,
    Flexible,
    ListView,
    Row,
    SizedBox,
    Spacer,
    Text,
    Window,
)


def create_demo_window():
    content = Column(
        children=[
            Text(text="Flexible / Expanded / Spacer 弹性布局演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="在 Row/Column 中按比例分配主轴方向的剩余空间", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  Expanded - 填满剩余空间", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Expanded(fit='tight') 强制子组件拉伸填满分配的空间", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        SizedBox(width=10),
                        Expanded(
                            child=Container(height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        ),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="左侧 60px 固定宽度，右侧 Expanded 占据剩余所有空间", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="2  flex 比例分配", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="多个 Expanded 按 flex 比例分配剩余空间", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Text(text="flex 比例 1:2:1", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Expanded(
                                    flex=1,
                                    child=Container(height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                ),
                                SizedBox(width=10),
                                Expanded(
                                    flex=2,
                                    child=Container(height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                ),
                                SizedBox(width=10),
                                Expanded(
                                    flex=1,
                                    child=Container(height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                                ),
                            ],
                        ),
                        SizedBox(height=15),
                        Text(text="flex 比例 3:1", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Expanded(
                                    flex=3,
                                    child=Container(height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                ),
                                SizedBox(width=10),
                                Expanded(
                                    flex=1,
                                    child=Container(height=40, color=Color.from_hex("#F56C6C"), border_radius=4),
                                ),
                            ],
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            Text(text="3  Flexible vs Expanded 对比", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Flexible(fit='loose') 允许子组件保持自身尺寸，Expanded(fit='tight') 强制填满", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Text(text="Flexible (fit='loose') - 保持子组件自身宽度", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    width=60,
                                    height=40,
                                    color=Color.from_hex("#DCDFE6"),
                                    border_radius=4,
                                ),
                                SizedBox(width=10),
                                Flexible(
                                    child=Container(
                                        width=120,
                                        height=40,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                ),
                                SizedBox(width=10),
                                Flexible(
                                    child=Container(
                                        width=80,
                                        height=40,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                ),
                            ],
                        ),
                        SizedBox(height=20),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="Expanded (fit='tight') - 强制拉伸填满", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    width=60,
                                    height=40,
                                    color=Color.from_hex("#DCDFE6"),
                                    border_radius=4,
                                ),
                                SizedBox(width=10),
                                Expanded(
                                    child=Container(height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                                ),
                                SizedBox(width=10),
                                Expanded(
                                    child=Container(height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                                ),
                            ],
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=10),
            Text(text="Flexible 的子组件保持自身尺寸 (120px, 80px)；Expanded 的子组件平均分配空间", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="4  Spacer - 弹性间距", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Spacer 相当于 Expanded(SizedBox())，在元素之间创造弹性空白", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(width=80, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        Spacer(flex=1),
                        Container(width=80, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        Spacer(flex=2),
                        Container(width=80, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="Spacer(flex=1) 和 Spacer(flex=2) 按比例撑开三个方块，实现弹性间距", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="Spacer 基本使用：左侧固定，Spacer 占据中间，右侧固定", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(width=60, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        Spacer(),
                        Container(width=80, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="Spacer() 默认 flex=1，把右侧方块推到最右", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="Spacer 在 Column 中使用：垂直方向弹性分配", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                height=200,
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Container(height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        Spacer(),
                        Container(height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        Spacer(flex=2),
                        Container(height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                    main_axis_size="max",
                ),
            ),
            SizedBox(height=10),
            Text(text="三个容器之间有两个 Spacer，比例 1:2", color="info", font_size=12),
            SizedBox(height=20),
            Text(text="Spacer 最小尺寸 (min_size)", font_size=14, strong=True),
            SizedBox(height=8),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(width=50, height=40, color=Color.from_hex("#409EFF"), border_radius=4),
                        Spacer(min_size=30),
                        Container(width=50, height=40, color=Color.from_hex("#67C23A"), border_radius=4),
                        Spacer(min_size=30),
                        Container(width=50, height=40, color=Color.from_hex("#E6A23C"), border_radius=4),
                    ],
                ),
            ),
            SizedBox(height=10),
            Text(text="min_size 设置 Spacer 的最小尺寸：剩余空间不足时仍至少保留 30px", color="info", font_size=12),
            SizedBox(height=30),
            Text(text="5  混合布局 - 实际应用", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="搜索栏：占位框 + Spacer + 按钮", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Container(
                            width=200,
                            height=36,
                            color=Color.from_hex("#FFFFFF"),
                            border_radius=4,
                            border_color=Color.from_hex("#DCDFE6"),
                            border_width=1,
                        ),
                        Spacer(),
                        Button(text="搜索", type="primary"),
                        SizedBox(width=10),
                        Button(text="重置"),
                    ],
                ),
            ),
            SizedBox(height=20),
            Text(text="底部操作栏：左侧按钮组 + Spacer + 右侧主操作", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Row(
                    children=[
                        Button(text="全选"),
                        SizedBox(width=10),
                        Button(color='danger', variant='solid', text="删除"),
                        Spacer(),
                        Button(text="确定", type="primary"),
                        SizedBox(width=10),
                        Button(text="取消"),
                    ],
                ),
            ),
            SizedBox(height=30),
            Text(text="6  Flexible(fit='tight') - 交叉轴填满", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Column 中使用 Flexible(fit='tight') 时，子组件宽度会强制填满父组件；Row 中则高度强制填满", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=10,
                color=Color.from_hex("#F0F0F0"),
                border_radius=4,
                child=Column(
                    children=[
                        Text(text="Column + Flexible(fit='tight') - 宽度填满父组件", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    width=60,
                                    height=50,
                                    color=Color.from_hex("#DCDFE6"),
                                    border_radius=4,
                                ),
                                SizedBox(width=10),
                                Flexible(
                                    fit="tight",
                                    child=Container(
                                        height=50,
                                        color=Color.from_hex("#409EFF"),
                                        border_radius=4,
                                    ),
                                ),
                            ],
                        ),
                        SizedBox(height=10),
                        Text(text="蓝色区域宽度填满了 Row 剩余空间（对比下方 loose 版本）", color="info", font_size=12),
                        SizedBox(height=20),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="Column + Flexible(fit='loose') - 宽度保持自身尺寸", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    width=60,
                                    height=50,
                                    color=Color.from_hex("#DCDFE6"),
                                    border_radius=4,
                                ),
                                SizedBox(width=10),
                                Flexible(
                                    fit="loose",
                                    child=Container(
                                        width=120,
                                        height=50,
                                        color=Color.from_hex("#67C23A"),
                                        border_radius=4,
                                    ),
                                ),
                            ],
                        ),
                        SizedBox(height=10),
                        Text(text="绿色区域保持 120px 自身宽度，不会拉伸填满（对比上方 fill 版本）", color="info", font_size=12),
                        SizedBox(height=20),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="Row + Flexible(fit='tight') - 高度填满父组件", font_size=14, strong=True),
                        SizedBox(height=10),
                        Column(
                            cross_axis_align="center",
                            children=[
                                SizedBox(
                                    height=80,
                                    child=Row(
                                        children=[
                                            Container(
                                                width=80,
                                                height=30,
                                                color=Color.from_hex("#DCDFE6"),
                                                border_radius=4,
                                            ),
                                            SizedBox(width=10),
                                            Flexible(
                                                fit="tight",
                                                child=Container(
                                                    width=120,
                                                    color=Color.from_hex("#E6A23C"),
                                                    border_radius=4,
                                                ),
                                            ),
                                        ],
                                    ),
                                ),
                            ],
                        ),
                        SizedBox(height=10),
                        Text(text="黄色区域高度强制填满父 Row 的 80px（对比下方 loose 版本）", color="info", font_size=12),
                        SizedBox(height=20),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="Row + Flexible(fit='loose') - 高度保持自身尺寸", font_size=14, strong=True),
                        SizedBox(height=10),
                        Column(
                            cross_axis_align="center",
                            children=[
                                SizedBox(
                                    height=80,
                                    child=Row(
                                        children=[
                                            Container(
                                                width=80,
                                                height=30,
                                                color=Color.from_hex("#DCDFE6"),
                                                border_radius=4,
                                            ),
                                            SizedBox(width=10),
                                            Flexible(
                                                fit="loose",
                                                child=Container(
                                                    width=120,
                                                    height=30,
                                                    color=Color.from_hex("#F56C6C"),
                                                    border_radius=4,
                                                ),
                                            ),
                                        ],
                                    ),
                                ),
                            ],
                        ),
                        SizedBox(height=10),
                        Text(text="红色区域保持 30px 自身高度，不会拉伸填满（对比上方 fill 版本）", color="info", font_size=12),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            Text(text="7  测试布局", font_size=18, strong=True),
            SizedBox(height=10),
            Container(
                height=600,
                width=600,
                child=Column(
                    spacing=10,
                    padding=10,
                    children=[
                        Row(
                            children=[
                                Button(text="搜索", type="primary"),
                                Button(text="重置"),
                            ],
                            padding=0,
                            spacing=10,
                        ),
                        Expanded(
                            child=Container(
                                color=Color.from_hex("#FFFFFF"),
                                border_radius=4,
                                border_color=Color.from_hex("#DCDFE6"),
                                border_width=1,
                            )
                        ),
                    ],
                ),
            ),
        ],
        spacing=0,
    )

    window = Window(
        title="Flexible / Expanded / Spacer 弹性布局演示",
        width=800,
        height=1100,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 60)
    print("Flexible / Expanded / Spacer 弹性布局演示")
    print("=" * 60)
    print()
    print("  1. Expanded - 填满剩余空间")
    print("  2. flex 比例分配 (1:2:1, 3:1)")
    print("  3. Flexible vs Expanded 对比")
    print("  4. Spacer 弹性间距")
    print("  5. 混合布局 - 实际应用")
    print("  6. Flexible(fit='tight') - 交叉轴填满")
    print("  7. 测试布局")
    print()
    print("=" * 60)

    window = create_demo_window()
    window.run()
