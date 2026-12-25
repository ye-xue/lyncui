"""
Disabled 禁用包装组件演示

Disabled 组件将子组件包裹在禁用状态中：
- 禁用时鼠标移入显示禁止光标
- 禁用时在子组件上方绘制灰色半透明遮罩
- 支持响应式数据动态切换启用/禁用状态

演示内容：
  1. 静态禁用 - 直接设置 disabled=True
  2. 响应式禁用 - 通过 Signal 动态切换
  3. 包裹不同类型的组件
"""

from lyncui.core import create_memo, create_signal
from lyncui.ui import Button, Column, Input, ListView, Row, SizedBox, Text, Window
from lyncui.ui.effects import Disabled


def create_demo_window():
    is_disabled, set_disabled = create_signal(True)
    btn_text = create_memo(lambda: "启用组件" if is_disabled() else "禁用组件")

    content = Column(
        children=[
            Text(text="Disabled 禁用包装组件演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="禁用时鼠标移入显示禁止光标，子组件上方有灰色半透明遮罩", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  静态禁用", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="直接设置 disabled=True，子组件始终处于禁用状态", color="info", font_size=12),
            SizedBox(height=15),
            Disabled(
                disabled=True,
                child=Button(text="这个按钮被禁用了", on_click=lambda e: print("不会触发")),
            ),
            SizedBox(height=30),
            Text(text="2  响应式禁用", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="通过 Signal 动态切换启用/禁用状态", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(
                        text=btn_text,
                        on_click=lambda e: set_disabled(not is_disabled()),
                    ),
                ]
            ),
            SizedBox(height=10),
            Disabled(
                disabled=is_disabled,
                child=Button(text="响应式禁用按钮", on_click=lambda e: print("按钮被点击了！")),
            ),
            SizedBox(height=30),
            Text(text="3  包裹不同组件", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Disabled 可以包裹任何组件", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Disabled(
                        disabled=True,
                        child=Button(text="禁用按钮"),
                    ),
                    SizedBox(width=10),
                    Disabled(
                        disabled=True,
                        child=Input(value="禁用输入框"),
                    ),
                ]
            ),
            SizedBox(height=10),
            Disabled(
                disabled=True,
                child=Column(
                    children=[
                        Text(text="整块内容被禁用", font_size=16),
                        SizedBox(height=5),
                        Button(text="不可点击"),
                    ]
                ),
            ),
        ],
        spacing=10,
    )

    window = Window(
        title="Disabled 禁用包装组件演示",
        width=800,
        height=700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    window = create_demo_window()
    window.run()
