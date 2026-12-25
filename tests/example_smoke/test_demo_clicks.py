"""E9c 点击 smoke：每个可见按钮在全新窗口状态中点击一次。

每次点击前重新构建窗口并重新枚举按钮，避免上一轮点击改变组件树后点到
过期行（例如 store 结构变化后旧行闭包持有失效代理）。视口按该演示最靠下
的按钮放大，尽量让折叠区外的按钮也能被点击。

背景线程的 ``[BACKGROUND]`` 错误日志是异步且跨用例泄漏的已知来源
（demo_background / demo_badge 等刻意演示失败），不归因到当前按钮；
demo_shortcuts 的按钮会打开真实系统文件对话框，headless 下阻塞，不参与点击。
"""

import importlib
import logging

import pytest

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button
from tests.example_smoke.demo_manifest import CLICK_DEMOS
from tests.example_smoke.test_demo_build import dispose, resolve_factory

pytestmark = pytest.mark.demo_click_smoke

_MAX_VIEWPORT_WIDTH = 4200
_MAX_VIEWPORT_HEIGHT = 4200


def _is_visible_chain(component):
    while component is not None:
        if not component.visible:
            return False
        component = component.parent
    return True


def visible_buttons(root):
    """按树序遍历当前可见且启用的按钮"""
    result = []

    def walk(component):
        if isinstance(component, Button) and component.enabled and _is_visible_chain(component):
            result.append(component)
        for child in component.all_children:
            walk(child)

    walk(root)
    return result


def _build(factory, width=0, height=0):
    window = factory()
    kwargs = {}
    if width > window.width:
        kwargs["width"] = int(width)
    if height > window.height:
        kwargs["height"] = int(height)
    runner = HeadlessRunner(window, **kwargs)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _viewport_for(factory):
    """按按钮的最大右下边界计算视口（足够大以露出折叠区内容）"""
    window, runner = _build(factory)
    try:
        buttons = visible_buttons(window)
        width = max((b.get_absolute_position()[0] + b.width for b in buttons), default=0) + 20
        height = max((b.get_absolute_position()[1] + b.height for b in buttons), default=0) + 20
    finally:
        dispose(window, runner)
    return min(int(width), _MAX_VIEWPORT_WIDTH), min(int(height), _MAX_VIEWPORT_HEIGHT)


def _click_button_at(factory, index, width, height):
    window, runner = _build(factory, width, height)
    try:
        buttons = visible_buttons(window)
        assert index < len(buttons), "同一构造下按钮数量应稳定"
        button = buttons[index]
        x, y = button.get_absolute_position()
        x, y = int(x + button.width / 2), int(y + button.height / 2)
        if not (0 <= x < window.width and 0 <= y < window.height):
            return button, False
        runner.click(x, y)
        window.event_loop.process_events()
        runner.pump_frame()
        return button, True
    finally:
        dispose(window, runner)


def _unexpected_records(caplog):
    return [
        record
        for record in caplog.records
        if record.levelno >= logging.WARNING and "[BACKGROUND]" not in record.getMessage()
    ]


@pytest.mark.parametrize("module_name", CLICK_DEMOS)
def test_every_button_click_is_safe(module_name, caplog):
    factory = resolve_factory(importlib.import_module(module_name))
    width, height = _viewport_for(factory)

    window, runner = _build(factory, width, height)
    try:
        button_count = len(visible_buttons(window))
    finally:
        dispose(window, runner)

    for index in range(button_count):
        caplog.clear()
        button, clicked = _click_button_at(factory, index, width, height)
        if not clicked:
            continue
        records = _unexpected_records(caplog)
        assert records == [], (
            f"{module_name} 第 {index} 个按钮 {button.text!r} 点击后出现异常日志："
            f"{[record.getMessage() for record in records]}"
        )
