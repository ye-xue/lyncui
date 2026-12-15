"""E10b：demo_list_view 的 ScrollController 与独立 Scrollbar 手动同步。"""

import pytest

from examples.layouts import demo_list_view
from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Button, Text


def _find_by_key(root, value):
    stack = [root]
    while stack:
        node = stack.pop()
        key = getattr(node, "key", None)
        if key is not None and getattr(key, "value", None) == value:
            return node
        stack.extend(getattr(node, "_children", []))
    return None


def _find_button(root, text):
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, Button) and node.text == text:
            return node
        stack.extend(getattr(node, "_children", []))
    return None


def _find_texts(root):
    stack = [root]
    texts = []
    while stack:
        node = stack.pop()
        if isinstance(node, Text) and isinstance(node.text, str):
            texts.append(node.text)
        stack.extend(getattr(node, "_children", []))
    return texts


@pytest.fixture
def demo_window():
    window = demo_list_view.create_demo_window()
    # 拉高视口，让滚动示例章节整体可见（内容总高约 4000）
    runner = HeadlessRunner(window, height=4200)
    runner.setup()
    runner.pump_frame()

    def click(text):
        button = _find_button(window, text)
        assert button is not None, f"button {text!r} not found"
        button.on_click(None)
        runner.pump_frame()

    yield window, runner, click

    window.overlay_host.clear()
    window.unmount()
    runner.teardown()


def test_scroll_controller_jump_and_on_scroll(demo_window):
    window, _, click = demo_window
    scroll_list = _find_by_key(window, "demo_scroll_controller_list")
    assert scroll_list is not None
    assert scroll_list.max_scroll > 360

    click("jump_to(200)")
    assert scroll_list.scroll_offset == 200
    assert "on_scroll 回调收到 offset = 200" in _find_texts(window)

    click("scroll_to_end()")
    assert scroll_list.scroll_offset == scroll_list.max_scroll

    click("jump_to(0)")
    assert scroll_list.scroll_offset == 0
    assert "on_scroll 回调收到 offset = 0" in _find_texts(window)


def test_manual_scrollbar_syncs_programmatic_and_wheel_scroll(demo_window):
    window, runner, click = demo_window
    manual_list = _find_by_key(window, "demo_manual_list")
    manual_bar = _find_by_key(window, "demo_manual_scrollbar")
    assert manual_list is not None and manual_bar is not None

    # 手动同步的四个状态（初始值由演示提供，滚动后由代码更新）
    assert manual_bar.viewport_size == 180
    assert manual_bar.max_scroll == 456
    assert manual_bar.content_size == 636
    # 滚动条宽度取主题 metrics，轨道与滑块同粗（回归：曾被 SizedBox 宽度撑成轨道更宽）
    assert manual_bar.width == manual_bar.fixed_size
    assert manual_bar.thumb_rect.width == manual_bar.fixed_size

    click("独立滚动条：滚到 120")
    assert manual_list.scroll_offset == 120
    assert manual_bar.scroll_offset == 120
    assert manual_bar.thumb_rect.height > 0

    click("独立滚动条：回顶部")
    assert manual_list.scroll_offset == 0
    assert manual_bar.scroll_offset == 0

    # 滚轮滚动：ListView 发出 SCROLL 事件，演示用手动同步更新滚动条（每格 40px）
    x, y = manual_list.get_absolute_position()
    runner.dispatch_mouse(
        EventType.MOUSE_WHEEL,
        int(x + manual_list.width / 2),
        int(y + manual_list.height / 2),
        wheel_delta=-120,
    )
    runner.pump_frame()
    assert manual_list.scroll_offset == 40
    assert manual_bar.scroll_offset == 40
