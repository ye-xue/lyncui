"""E5：demo_index 的「修改第一项」不得产生重复 key。"""

import logging
import re

from examples.control_flow import demo_index
from lyncui.platform.headless import HeadlessRunner


def _find_button(root, text):
    stack = [root]
    while stack:
        node = stack.pop()
        if getattr(node, "text", None) == text and callable(getattr(node, "on_click", None)):
            return node
        stack.extend(getattr(node, "_children", []))
    return None


def _texts(root):
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(getattr(node, "text", None), str):
            yield node.text
        stack.extend(getattr(node, "_children", []))


def test_update_first_keeps_keys_unique(caplog):
    window = demo_index.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()

    try:
        with caplog.at_level(logging.WARNING, logger="lyncui"):

            def click(text):
                button = _find_button(window, text)
                assert button is not None, f"button {text!r} not found"
                button.on_click(None)
                runner.pump_frame()

            click("修改第一项")
            click("左移一位（移动）")
            click("修改第一项")

        assert not [r for r in caplog.records if "重复 key" in r.getMessage()]

        texts = list(_texts(window))
        rows = [t for t in texts if re.match(r"^\d+\. ", t)]
        assert len(rows) == 8, f"Index + For 各 4 行，实际 {rows}"
        assert sum(1 for t in texts if "★ 更新" in t) == 4
    finally:
        window.overlay_host.clear()
        window.unmount()
        runner.teardown()
