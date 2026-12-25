#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Text 组件完整功能演示
展示所有文本类型、尺寸和交互效果
"""

from lyncui.ui import Column, ComponentSize, Divider, ListView, Row, SizedBox, Text, Window


def create_demo_window():
    """创建完整的文本演示窗口"""

    # 构建UI
    content = Column(
        children=[
            # ========== 标题 ==========
            Text(text="📝 Text 组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示所有文本类型、尺寸和交互效果", color="info", font_size=14),
            SizedBox(height=30),
            # ========== 第一部分：语义类型 ==========
            Text(text="1️⃣  语义类型（type）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="TextType 四种语义 + 默认正文：default / secondary / success / warning / danger", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Default - 默认正文"),
                    SizedBox(height=8),
                    Text(text="Secondary - 次要说明文本", type="secondary"),
                    SizedBox(height=8),
                    Text(text="Success - 成功状态文本", type="success"),
                    SizedBox(height=8),
                    Text(text="Warning - 警告提示文本", type="warning"),
                    SizedBox(height=8),
                    Text(text="Danger - 危险错误文本", type="danger"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第二部分：自定义颜色 ==========
            Text(text="2️⃣  自定义颜色（color）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="color 参数支持 primary / info / success / warning / danger 或自定义 Color", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Primary - 主要信息文本", color="primary"),
                    SizedBox(height=8),
                    Text(text="Info - 信息说明文本", color="info"),
                    SizedBox(height=8),
                    Text(text="Success - 成功状态文本", color="success"),
                    SizedBox(height=8),
                    Text(text="Warning - 警告提示文本", color="warning"),
                    SizedBox(height=8),
                    Text(text="Danger - 危险错误文本", color="danger"),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第三部分：文本尺寸 ==========
            Text(text="3️⃣  文本尺寸（size）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="size 三档字号由主题 token 驱动（font_size_sm/base/lg），medium 为默认档；具体值 font_size 优先于 size", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="Small 文本 (size=small)", size="small"),
                    SizedBox(height=8),
                    Text(text="Medium 文本（默认档）"),
                    SizedBox(height=8),
                    Text(text="Large 文本 (size=large)", size=ComponentSize.LARGE),
                    SizedBox(height=8),
                    Text(text="Large + font_size=20（具体值覆盖）", size="large", font_size=20),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第四部分：粗体文本 ==========
            Text(text="4️⃣  粗体文本", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 strong 参数控制文本粗细", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="普通文本 (Regular)", strong=False),
                    SizedBox(height=8),
                    Text(text="粗体文本 (Bold)", strong=True),
                    SizedBox(height=8),
                    Text(text="主要粗体文本", color="primary", strong=True),
                    SizedBox(height=8),
                    Text(text="危险粗体文本", color="danger", strong=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第五部分：组合使用 ==========
            Text(text="5️⃣  类型与尺寸组合", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="可以同时指定语义类型（type）或自定义颜色（color）与 size 参数", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="小号主要文本", color="primary", font_size=12),
                    SizedBox(height=8),
                    Text(text="中等成功文本", type="success", font_size=14),
                    SizedBox(height=8),
                    Text(text="大号警告文本", type="warning", font_size=16, strong=True),
                    SizedBox(height=8),
                    Text(text="小号危险文本", color="danger", font_size=12, strong=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第六部分：实际应用场景 ==========
            Text(text="6️⃣  实际应用场景", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="在实际界面中的文本使用示例", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    # 表单标签
                    Row(
                        children=[
                            Text(text="用户名:", strong=True),
                            SizedBox(width=10),
                            Text(text="admin", color="primary"),
                        ]
                    ),
                    SizedBox(height=10),
                    # 状态提示
                    Row(
                        children=[
                            Text(text="● ", type="success", strong=True),
                            Text(text="系统运行正常", type="success"),
                        ]
                    ),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Text(text="● ", type="warning", strong=True),
                            Text(text="磁盘空间不足", type="warning"),
                        ]
                    ),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Text(text="● ", color="danger", strong=True),
                            Text(text="服务连接失败", color="danger"),
                        ]
                    ),
                    SizedBox(height=15),
                    # 帮助信息
                    Text(text="💡 提示：点击按钮可以查看更多详情", color="info", font_size=12),
                    SizedBox(height=10),
                    # 统计信息
                    Row(
                        children=[
                            Text(text="总用户数: "),
                            Text(text="1,234", color="primary", strong=True, font_size=16),
                        ]
                    ),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Text(text="今日活跃: "),
                            Text(text="567", type="success", strong=True, font_size=16),
                        ]
                    ),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第七部分：长文本与自动换行 ==========
            Text(text="7️⃣  长文本与自动换行", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="测试长文本的自动换行和显示效果", color="info", font_size=12),
            SizedBox(height=15),
            # 启用自动换行的长文本
            Text(text="这是一段较长的文本内容，用于测试Text组件在处理长文本时的表现。Text组件支持自动测量文本尺寸，并根据父容器的约束进行布局。您可以选择这段文本来测试复制功能（右键点击选中文本）。", max_width=800, wrap=True, selectable=True),
            SizedBox(height=20),
            # 不换行的长文本（对比）
            Text(text="以下是不换行的效果（wrap=False）：", color="info", font_size=12, strong=True),
            SizedBox(height=10),
            Text(text="这是一段较长的文本内容，用于测试Text组件在不换行模式下的表现。Text组件会保持单行显示。", type="warning", max_width=800, wrap=False, selectable=True),
            SizedBox(height=30),
            # ========== 第八部分：手动换行符支持 ==========
            Text(text="8️⃣  手动换行符（\\n）支持", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="使用 \\n 在文本中插入换行符，支持空行", color="info", font_size=12),
            SizedBox(height=15),
            # 基本换行
            Text(text="基本换行示例：", strong=True, font_size=12),
            SizedBox(height=8),
            Text(text="第一行文本\n第二行文本\n第三行文本", color="primary", max_width=600, wrap=True, selectable=True),
            SizedBox(height=15),
            # 空行示例
            Text(text="空行示例（连续\\n）：", strong=True, font_size=12),
            SizedBox(height=8),
            Text(text="第一段\n\n第二段（上面有一个空行）\n\n\n第三段（上面有两个空行）", type="success", max_width=600, wrap=True, selectable=True),
            SizedBox(height=15),
            # 诗歌格式
            Text(text="诗歌格式示例：", strong=True, font_size=12),
            SizedBox(height=8),
            Text(text="床前明月光，\n疑是地上霜。\n举头望明月，\n低头思故乡。", color="info", max_width=600, wrap=True, strong=True, selectable=True),
            SizedBox(height=30),
            # ========== 第九部分：自定义字体大小 ==========
            Text(text="9️⃣  自定义字体大小", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 font_size 参数覆盖默认尺寸", color="info", font_size=12),
            SizedBox(height=15),
            Column(
                children=[
                    Text(text="10px 小字体", font_size=10),
                    SizedBox(height=5),
                    Text(text="14px 默认字体", font_size=14),
                    SizedBox(height=5),
                    Text(text="18px 中等字体", font_size=18),
                    SizedBox(height=5),
                    Text(text="24px 大字体", font_size=24, strong=True),
                ],
                spacing=5,
            ),
            SizedBox(height=30),
            # ========== 第十部分：禁用选择 ==========
            Text(text="🔟  禁用文本选择", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 selectable=False 禁用选择功能", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Text(text="可选择文本", selectable=True, type="success"),
                    SizedBox(width=30),
                    Text(text="不可选择文本", selectable=False, color="danger"),
                ]
            ),
            SizedBox(height=30),
            # ========== 第十一部分：省略与行高 ==========
            Text(text="11  省略与行高（ellipsis / line_height）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="ellipsis=True 在有限宽度下单行截断并显示 …；line_height 统一多行行高", color="info", font_size=12),
            SizedBox(height=15),
            Text(text="这是一段用于演示省略号截断的很长文本，超出宽度后会在末尾显示省略号。", max_width=220, ellipsis=True),
            SizedBox(height=15),
            Text(
                text="这是一段用于演示行高控制的多行文本。通过 line_height 显式指定行高，"
                     "可以让多行正文的节奏保持一致，便于与相邻组件对齐。",
                max_width=360,
                wrap=True,
                line_height=28,
            ),
            SizedBox(height=30),
            # ========== 底部说明 ==========
            Divider(),
            SizedBox(height=15),
            Text(text="💡 完整功能说明:", color="info", strong=True, font_size=12),
            SizedBox(height=8),
            Text(text="• 类型：TextType 四种语义（secondary/success/warning/danger），默认无类型为正文", font_size=12),
            Text(text="• 颜色：color 参数支持 primary/info/success/warning/danger 或自定义 Color", font_size=12),
            Text(text="• 尺寸：3种标准尺寸（small/medium/large）+ 自定义font_size", font_size=12),
            Text(text="• 样式：strong参数控制粗体；type控制语义色，color控制颜色", font_size=12),
            Text(text="• 换行：wrap=True启用自动换行，max_width控制换行宽度", font_size=12),
            Text(text="• 省略：ellipsis=True在有限宽度下单行截断并显示 …", font_size=12),
            Text(text="• 行高：line_height显式指定多行文本行高", font_size=12),
            Text(text="• 换行符：使用\\n手动换行，连续\\n创建空行", font_size=12),
            Text(text="• 选择：selectable=True启用选择（默认），左键拖拽选择", font_size=12),
            Text(text="• 复制：右键点击 或 Ctrl+C 复制选中文本到剪贴板", font_size=12),
            Text(text="• 响应式：支持Signal和Memo数据绑定", font_size=12),
            SizedBox(height=15),
        ],
        spacing=10,
    )

    # 创建窗口
    window = Window(
        title="Text 组件完整功能演示", width=950, height=1000, child=ListView(child=content, scrollbar_mode="thumb_only")
    )

    return window


if __name__ == "__main__":
    print("=" * 60)
    print("Text 组件完整功能演示")
    print("=" * 60)
    print()
    print("功能特性：")
    print("  * TextType 四种语义（secondary, success, warning, danger）+ 默认正文")
    print("  * color 自定义颜色（primary, info, success, warning, danger, Color）")
    print("  * 3种文本尺寸（small, medium, large）")
    print("  * 粗体/常规文本切换（strong）")
    print("  * 自定义字体大小（font_size参数）")
    print("  * 自动换行（wrap + max_width）")
    print("  * 省略号截断（ellipsis）与行高控制（line_height）")
    print("  * 手动换行符（\\n）支持")
    print("  * 空行支持（连续\\n）")
    print("  * 文本选择与复制功能")
    print("  * 禁用选择（selectable=False）")
    print("  * 响应式文本支持（Signal/Memo）")
    print("  * 基于设计令牌的统一风格")
    print()
    print("使用说明：")
    print("  - 左键拖拽选择文本（支持多行）")
    print("  - 右键点击 或 Ctrl+C 复制选中文本")
    print("  - 滚动鼠标查看完整内容")
    print("  - 使用\\n在文本中插入换行符")
    print("  - 连续\\n创建空行")
    print("=" * 60)
    print()

    window = create_demo_window()
    window.run()
