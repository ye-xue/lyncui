"""E10a：锚定浮层（OverlayPlacement）、外部点击关闭与全局 z 序。"""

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


def _assert_inside_window(window, overlay):
    assert overlay.offset_x >= 0
    assert overlay.offset_y >= 0
    assert overlay.offset_x + overlay.width <= window.width
    assert overlay.offset_y + overlay.height <= window.height


def test_anchored_placement_clamps_inside_window(demo_window):
    window, _, click = demo_window

    click("显示锚定浮层 A（placement）")
    assert len(window.overlays) == 1
    _assert_inside_window(window, window.overlays[0])

    # 四个方向逐个切换：重入 adopt 只更新 placement，不产生第二个条目；clamp 保证不出窗口
    for _ in range(4):
        click("切换锚定方向（top/right/bottom/left）")
        assert len(window.overlays) == 1
        _assert_inside_window(window, window.overlays[0])


def test_z_order_follows_to_front_and_to_back(demo_window):
    window, _, click = demo_window

    click("显示锚定浮层 A（placement）")
    click("显示锚定浮层 B（偏移叠加）")
    first, second = window.overlays
    assert first is not second

    click("浮层 A 置底（to_back）")
    assert window.overlays == (first, second)

    click("浮层 A 置顶（to_front）")
    assert window.overlays == (second, first)


def test_outside_click_dismisses_anchored_overlays(demo_window):
    window, runner, click = demo_window

    click("显示锚定浮层 A（placement）")
    click("显示锚定浮层 B（偏移叠加）")
    assert len(window.overlays) == 2

    # 自顶向下逐个关闭：第一次外点关闭 B，第二次关闭 A
    runner.click(5, 5)
    runner.pump_frame()
    assert [overlay.visible for overlay in window.overlays] == [True, False]

    runner.click(5, 5)
    runner.pump_frame()
    assert all(not overlay.visible for overlay in window.overlays)
