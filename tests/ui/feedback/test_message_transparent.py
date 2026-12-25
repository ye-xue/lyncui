"""
测试 Message 视图完全透明，子组件自己负责 hit_test
"""

from lyncui.ui import MessageItem, Window
from lyncui.ui.display import Button, Text
from lyncui.ui.feedback import Message
from lyncui.ui.layouts import Column, Row, SizedBox


def test_message_transparent_container():
    """测试Message组件作为透明容器"""

    message = Message(spacing=10)

    click_count = 0

    def show_messages():
        nonlocal click_count
        click_count += 1

        for _ in range(3):
            message.append_item(MessageItem("操作成功！这是一条成功消息"))

    window = Window(
        title="测试Message透明容器",
        width=1200,
        height=700,
        children=[
            Column(
                children=[
                    Text(text="反馈组件测试", font_size=20),
                    SizedBox(height=20),
                    Text(text="1. Message 消息提示", font_size=16, color="primary"),
                    SizedBox(height=15),
                    Row(
                        children=[
                            Button(color='success', variant='solid', text="成功消息", on_click=show_messages),
                            SizedBox(width=15),
                            Button(color='warning', variant='solid', text="警告消息", on_click=lambda e=None: message.append_item(MessageItem("操作警告！", type="warning"))),
                            SizedBox(width=15),
                            Button(color='danger', variant='solid', text="错误消息", on_click=lambda e=None: message.append_item(MessageItem("操作失败！", type="error"))),
                            SizedBox(width=15),
                            Button(
                                text="信息消息",
                                on_click=lambda e=None: message.append_item(MessageItem("操作信息！")),
                                type="primary",
                            ),
                        ]
                    ),
                ]
            ),
            message,
        ],
    )

    assert window is not None
    assert window.title == "测试Message透明容器"
    assert message.items == []
    assert len(window.children) == 2
