#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Divider 分割线组件完整功能演示（对齐 Ant Design 6）

覆盖：基础 / 带标题（heading 与 plain）/ 标题位置 / 间距档位 /
      线型 solid·dashed·dotted / 垂直分割线 / 线宽。
"""

from lyncui.ui import Column, Divider, ListView, Row, SizedBox, Text, Window


def _section_title(text):
    return Text(text=text, font_size=18, strong=True)


def _caption(text):
    return Text(text=text, color="info", font_size=12)


def _nav_row():
    return Row(
        children=[
            Text(text="首页"),
            Divider(orientation="vertical"),
            Text(text="关于我们"),
            Divider(orientation="vertical"),
            Text(text="产品中心"),
            Divider(orientation="vertical"),
            Text(text="联系我们"),
        ]
    )


def create_demo_window():
    content = Column(
        children=[
            Text(text="Divider 分割线组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            _caption("默认样式对齐 Ant Design 6：colorSplit 线色 / 1em 标题留白 / antd 间距"),
            SizedBox(height=30),

            _section_title("1  基础分割线"),
            SizedBox(height=10),
            _caption("默认水平分割线（上下间距 24，标题 16px / 500）"),
            SizedBox(height=15),
            Text(text="上方内容"),
            Divider(),
            Text(text="下方内容"),
            SizedBox(height=30),

            _section_title("2  带标题的分割线"),
            SizedBox(height=10),
            _caption("title 使用 heading 样式；plain=True 切换为正文样式"),
            SizedBox(height=15),
            Text(text="第一部分内容"),
            Divider(title="分割线"),
            Text(text="第二部分内容"),
            Divider(title="普通正文标题", plain=True),
            Text(text="第三部分内容"),
            SizedBox(height=30),

            _section_title("3  标题位置"),
            SizedBox(height=10),
            _caption('title_placement="start" / "center" / "end" 对齐 antd titlePlacement'),
            SizedBox(height=15),
            Divider(title="左侧标题", title_placement="start"),
            Divider(title="居中标题"),
            Divider(title="右侧标题", title_placement="end"),
            SizedBox(height=30),

            _section_title("4  间距档位"),
            SizedBox(height=10),
            _caption('size="small" / "medium" / "large" 仅作用于水平分割线（large 同默认）'),
            SizedBox(height=15),
            Divider(size="small"),
            Text(text="small"),
            Divider(size="medium"),
            Text(text="medium"),
            Divider(size="large"),
            Text(text="large"),
            SizedBox(height=30),

            _section_title("5  线型"),
            SizedBox(height=10),
            _caption('variant="solid" / "dashed" / "dotted"'),
            SizedBox(height=15),
            Divider(title="实线", variant="solid"),
            Divider(title="虚线", variant="dashed"),
            Divider(title="点线", variant="dotted"),
            SizedBox(height=30),

            _section_title("6  垂直分割线"),
            SizedBox(height=10),
            _caption("orientation=VERTICAL 在 Row 中撑满可用高度"),
            SizedBox(height=15),
            _nav_row(),
            SizedBox(height=6),
            _nav_row(),
            SizedBox(height=30),

            _section_title("7  垂直分割线带文字"),
            SizedBox(height=10),
            _caption("垂直分割线支持 title，文字竖直排列（原生扩展）"),
            SizedBox(height=15),
            Row(
                children=[
                    Column(children=[Text(text="菜单项 1"), Text(text="菜单项 2"), Text(text="菜单项 3")], spacing=6),
                    Divider(orientation="vertical", title="分割"),
                    Column(children=[Text(text="选项 A"), Text(text="选项 B"), Text(text="选项 C")], spacing=6),
                ],
                padding=0,
            ),
            SizedBox(height=8),
            Row(
                children=[
                    Column(children=[Text(text="功能一"), Text(text="功能二"), Text(text="功能三")], spacing=6),
                    Divider(orientation="vertical", title="间隔", variant="dashed"),
                    Column(children=[Text(text="设置 1"), Text(text="设置 2"), Text(text="设置 3")], spacing=6),
                ],
                padding=0,
            ),
            SizedBox(height=30),

            _section_title("8  自定义线宽"),
            SizedBox(height=10),
            _caption("通过 line_width 控制粗细（原生扩展，antd 固定 1px）"),
            SizedBox(height=15),
            Text(text="细分割线 (1px)"),
            Divider(line_width=1),
            Text(text="中分割线 (2px)"),
            Divider(line_width=2),
            Text(text="粗分割线 (3px)"),
            Divider(line_width=3),
            SizedBox(height=20),
        ],
        spacing=10,
    )

    window = Window(
        title="Divider 分割线组件完整演示",
        width=800,
        height=800,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Divider 分割线组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础分割线")
    print("  2. 带标题（heading / plain）")
    print("  3. 标题位置 start / center / end")
    print("  4. 间距档位 small / medium / large")
    print("  5. 线型 solid / dashed / dotted")
    print("  6. 垂直分割线")
    print("  7. 垂直分割线带文字")
    print("  8. 自定义线宽")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
