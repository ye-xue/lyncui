"""E3：demo_overlay_host 的生命周期点击序列（close 复用 / dispose 终态重建）。"""

import pytest

from examples.feedback import demo_overlay_host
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
    window = demo_overlay_host.create_demo_window()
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


def test_show_dispose_show_recreates_instance(demo_window):
    window, click = demo_window

    click("显示非模态提示（barrier=False）")
    first = window.overlays
    assert len(first) == 1

    click("销毁当前浮层（dispose）")
    assert window.overlays == ()

    # dispose 是终态：再次显示必须创建新实例，不得抛 RuntimeError
    click("显示非模态提示（barrier=False）")
    second = window.overlays
    assert len(second) == 1
    assert second[0] is not first[0]


def test_show_close_show_reuses_instance(demo_window):
    window, click = demo_window

    click("显示模态浮层（barrier=True）")
    first = window.overlays
    assert len(first) == 1

    click("关闭当前浮层（close）")
    assert window.overlays == ()

    click("显示模态浮层（barrier=True）")
    second = window.overlays
    assert len(second) == 1
    assert second[0] is first[0]
