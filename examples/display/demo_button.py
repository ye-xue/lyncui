#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Button 组件完整功能演示
展示 type / color / variant / shape / size 五个维度、danger、禁用与组合用法
"""


# 添加src目录到路径

from lyncui.ui import Button, Column, ComponentSize, Container, ListView, Row, SizedBox, Text, Window
from lyncui.ui.display.icons import Download, Search


def create_demo_window():
    """创建完整的按钮演示窗口"""

    # 构建UI
    content = Column(
        children=[
            # ========== 标题 ==========
            Text(text="🎨 Button 组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="type / color / variant / shape / size 五个维度的完整用法", color="info", font_size=14),
            SizedBox(height=30),
            # ========== 第一部分：按钮类型 ==========
            Text(text="1  按钮类型（type）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ButtonType 五种语义简写：default / primary / dashed / text / link", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="Default", type="default"),
                    SizedBox(width=10),
                    Button(text="Primary", type="primary"),
                    SizedBox(width=10),
                    Button(text="Dashed", type="dashed"),
                    SizedBox(width=10),
                    Button(text="Text", type="text"),
                    SizedBox(width=10),
                    Button(text="Link", type="link"),
                ],
                spacing=10,
            ),
            SizedBox(height=10),
            Text(text="提供 href 时自动采用链接外观，点击用默认浏览器打开：", color="info", font_size=12),
            SizedBox(height=8),
            Button(text="访问官网", href="https://example.com"),
            SizedBox(height=30),
            # ========== 第二部分：语义颜色 ==========
            Text(text="2  语义颜色（color）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ButtonColor 六种预设颜色：default / primary / success / warning / danger / info", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='default', variant='solid', text="Default"),
                    SizedBox(width=10),
                    Button(color='primary', variant='solid', text="Primary"),
                    SizedBox(width=10),
                    Button(color='success', variant='solid', text="Success"),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', text="Warning"),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', text="Danger"),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', text="Info"),
                ]
            ),
            SizedBox(height=30),
            # ========== 第三部分：外观变体 ==========
            Text(text="3  外观变体（variant）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ButtonVariant 六种外观：outlined / solid / filled / text / dashed / link", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(color='primary', variant='outlined', text="Outlined"),
                    SizedBox(width=10),
                    Button(color='primary', variant='solid', text="Solid"),
                    SizedBox(width=10),
                    Button(color='primary', variant='filled', text="Filled"),
                    SizedBox(width=10),
                    Button(color='primary', variant='text', text="Text"),
                    SizedBox(width=10),
                    Button(color='primary', variant='dashed', text="Dashed"),
                    SizedBox(width=10),
                    Button(color='primary', variant='link', text="Link"),
                ]
            ),
            SizedBox(height=10),
            Text(text="filled 为浅色背景，悬停时加深；text 为无边框无背景；dashed 为虚线描边", color="info", font_size=12),
            SizedBox(height=30),
            # ========== 第四部分：按钮尺寸 ==========
            Text(text="4  按钮尺寸（size）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档由主题 token 驱动（height/font_size/padding_x），medium 为默认档；具体值优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Text(text="三档标准尺寸：", font_size=14, strong=True),
            SizedBox(height=5),
            Text(text="Small: height=24, font_size=12, padding_x=8", color="info", font_size=12),
            Text(text="Medium: height=32, font_size=14, padding_x=12", color="info", font_size=12),
            Text(text="Large: height=40, font_size=16, padding_x=16", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                spacing=10,
                children=[
                    Button(text="Small", type="primary", size="small"),
                    Button(text="Medium", type="primary"),
                    Button(text="Large", type="primary", size=ComponentSize.LARGE),
                    # 具体值优先于 size 档位（§17）：档位 large 的字号/内边距 + 覆盖高度 48
                    Button(text="Large + height=48", type="primary", size="large", height=48),
                ],
            ),
            SizedBox(height=10),
            Text(text="不同尺寸与类型的对比：", font_size=14, strong=True),
            SizedBox(height=5),
            Row(
                spacing=5,
                children=[
                    Button(text="S", size="small"),
                    Button(text="S", type="primary", size="small"),
                    Button(color='success', variant='solid', text="S", size="small"),
                    Button(color='danger', variant='solid', text="S", size="small"),
                    SizedBox(width=10),
                    Button(text="M"),
                    Button(text="M", type="primary"),
                    Button(color='success', variant='solid', text="M"),
                    Button(color='danger', variant='solid', text="M"),
                    SizedBox(width=10),
                    Button(text="L", size="large"),
                    Button(text="L", type="primary", size="large"),
                    Button(color='success', variant='solid', text="L", size="large"),
                    Button(color='danger', variant='solid', text="L", size="large"),
                ],
            ),
            SizedBox(height=30),
            # ========== 第五部分：形状 ==========
            Text(text="5  按钮形状（shape）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ButtonShape 三种形状：default / round（胶囊）/ circle（圆形图标按钮）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(type='default', shape='default', text="Default"),
                    SizedBox(width=10),
                    Button(type='primary', shape='round', text="Round"),
                    SizedBox(width=10),
                    Button(color='success', variant='solid', shape='round', text="Round"),
                    SizedBox(width=10),
                    Button(color='warning', variant='solid', shape='round', text="Round"),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', shape='round', text="Round"),
                    SizedBox(width=10),
                    Button(color='info', variant='solid', shape='round', text="Round"),
                    SizedBox(width=10),
                    Button(text="", icon=Search(size=16), type="primary", shape="circle"),
                ]
            ),
            SizedBox(height=30),
            # ========== 第六部分：危险按钮 ==========
            Text(text="6  danger 危险按钮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="danger=True 使用错误色；与显式 color 不能同时设置", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="Default Danger", danger=True),
                    SizedBox(width=10),
                    Button(text="Solid Danger", danger=True, variant='solid'),
                    SizedBox(width=10),
                    Button(text="Filled Danger", danger=True, variant='filled'),
                    SizedBox(width=10),
                    Button(text="Text Danger", danger=True, variant='text'),
                ]
            ),
            SizedBox(height=30),
            # ========== 第七部分：禁用状态 ==========
            Text(text="7  禁用状态", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="按钮不可用时的视觉反馈", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="普通禁用", type="primary", disabled=True),
                    SizedBox(width=10),
                    Button(type='primary', variant='filled', text="浅色禁用", disabled=True),
                    SizedBox(width=10),
                    Button(type='primary', variant='text', text="文本禁用", disabled=True),
                    SizedBox(width=10),
                    Button(type='primary', shape='round', text="圆角禁用", disabled=True),
                ]
            ),
            SizedBox(height=30),
            # ========== 第八部分：加载状态 ==========
            Text(text="8  加载状态（loading）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="loading=True 显示旋转指示器并禁用点击，用于避免重复提交", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="提交中", type="primary", loading=True),
                    SizedBox(width=10),
                    Button(text="加载中", loading=True),
                    SizedBox(width=10),
                    Button(text="加载中", variant='filled', loading=True),
                    SizedBox(width=10),
                    Button(text="加载中", danger=True, loading=True),
                ]
            ),
            SizedBox(height=30),
            # ========== 第九部分：组合使用 ==========
            Text(text="9  组合使用", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="多个参数可以组合使用，创造丰富的视觉效果", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(type='primary', variant='filled', shape='round', text="浅色+圆角"),
                    SizedBox(width=10),
                    Button(type='primary', variant='text', shape='round', text="文本+圆角"),
                    SizedBox(width=10),
                    Button(color='success', variant='filled', text="小尺寸+浅色", size="small"),
                    SizedBox(width=10),
                    Button(color='danger', variant='solid', shape='round', text="大尺寸+圆角", size="large"),
                ]
            ),
            SizedBox(height=30),
            # ========== 第十部分：多按钮组合 ==========
            Text(text="10  多按钮组合（Multiple Buttons）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="推荐 1 个主按钮 + n 个次按钮；超过 3 个操作可收进 Dropdown", color="info", font_size=12),
            SizedBox(height=15),
            # 对话框底部按钮
            Text(text="对话框操作：", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(type='default', variant='filled', text="取消"),
                    SizedBox(width=10),
                    Button(text="确认", type="primary"),
                ]
            ),
            SizedBox(height=15),
            # 工具栏
            Text(text="工具栏：", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(type='primary', variant='text', text="保存"),
                    SizedBox(width=5),
                    Button(type='primary', variant='text', text="编辑"),
                    SizedBox(width=5),
                    Button(color='danger', variant='text', text="删除"),
                    SizedBox(width=5),
                    Button(color='info', variant='text', text="分享"),
                ]
            ),
            SizedBox(height=15),
            # 表单操作
            Text(text="表单操作：", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(type='default', variant='filled', shape='round', text="重置"),
                    SizedBox(width=10),
                    Button(type='primary', shape='round', text="提交"),
                ]
            ),
            SizedBox(height=15),
            # 危险操作
            Text(text="危险操作：", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(type='default', variant='filled', text="取消"),
                    SizedBox(width=10),
                    Button(danger=True, variant='solid', text="删除"),
                ]
            ),
            SizedBox(height=30),
            # ========== 11. 图标 / 块级 / 链接 ==========
            Text(text="11  图标 / 块级 / 链接按钮", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="icon 插槽、block 撑满宽度、href 链接按钮（点击用默认浏览器打开）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="搜索", icon=Search(size=14), type="primary"),
                    SizedBox(width=10),
                    Button(text="下载", icon=Download(size=14), variant="filled"),
                    SizedBox(width=10),
                    Button(text="访问官网", href="https://example.com"),
                ]
            ),
            SizedBox(height=10),
            Container(width=420, child=Button(text="块级按钮（block=True）", block=True, type="primary")),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    # 创建窗口
    window = Window(
        title="Button 组件完整演示",
        width=1000,
        height=1250,
        children=[
            ListView(padding=20, child=content),
        ],
    )

    return window


if __name__ == "__main__":
    print("=" * 70)
    print("-> Button 组件完整演示")
    print("=" * 70)
    print()
    print(" 演示内容：")
    print("  1. 按钮类型 - type 五种：default / primary / dashed / text / link")
    print("  2. 语义颜色 - color 六种：default / primary / success / warning / danger / info")
    print("  3. 外观变体 - variant 六种：outlined / solid / filled / text / dashed / link")
    print("  4. 按钮尺寸 - size 三档（small / medium / large），具体值优先于 size")
    print("  5. 按钮形状 - shape：default / round / circle")
    print("  6. danger 危险按钮 - 错误色语义")
    print("  7. 禁用状态 - 不可用时的视觉反馈")
    print("  8. 加载状态 - loading=True 防重复提交")
    print("  9. 组合使用 - 多参数组合创造丰富效果")
    print(" 10. 多按钮组合 - 1 个主按钮 + n 个次按钮")
    print(" 11. 图标 / 块级 / 链接按钮 - icon / block / href")
    print()
    print("-> 交互说明：")
    print("  * 鼠标悬停：查看悬停效果")
    print("  * 鼠标按下：查看按下效果")
    print("  * 观察对比：不同样式的视觉差异")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
