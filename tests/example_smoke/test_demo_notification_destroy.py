"""demo_notification：destroy 最近一条可连续销毁多条活动通知。"""

import pytest

from examples.feedback import demo_notification
from lyncui.platform.headless import HeadlessRunner


def _find_button(root, text):
    stack = [root]
    while stack:
        node = stack.pop()
        if getattr(node, "text", None) == text and callable(getattr(node, "on_click", None)):
            return node
        stack.extend(getattr(node, "_children", []))
    return None


@pytest.fixture
def demo_window():
    window = demo_notification.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()

    def click(text):
        button = _find_button(window, text)
        assert button is not None, f"button {text!r} not found"
        button.on_click(None)
        runner.pump_frame()

    yield window, click

    window.overlay_host.clear()
    window.unmount()
    runner.teardown()


def test_destroy_latest_notification_repeatedly(demo_window):
    window, click = demo_window
    for _ in range(3):
        click("成功")
    assert len(window.notification.items) == 3

    click("destroy 最近一条")
    assert len(window.notification.items) == 2
    click("destroy 最近一条")
    assert len(window.notification.items) == 1
    click("destroy 最近一条")
    assert window.notification.items == []

    click("destroy 最近一条")
    assert window.notification.items == []
