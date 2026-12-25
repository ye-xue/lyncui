"""E9b 构建矩阵：窗口型演示 headless 构建、2 帧渲染、事件处理与清理。

每例执行：``create_demo_window()`` / ``create_app()`` → ``HeadlessRunner.setup()``
→ 2 帧 → ``event_loop.process_events()`` → teardown → 清空浮层 → unmount。
断言无遗留浮层 / 定时器，且构建期间无错误日志。
"""

import importlib
import logging

import pytest

from lyncui.platform.headless import HeadlessRunner
from tests.example_smoke.demo_manifest import WINDOW_DEMOS


def resolve_factory(module):
    """窗口型演示的工厂入口：``create_demo_window`` 优先，其次 ``create_app``"""
    factory = getattr(module, "create_demo_window", None) or getattr(module, "create_app", None)
    assert factory is not None, f"{module.__name__} 缺少 create_demo_window / create_app"
    return factory


def build_and_pump(module_name):
    """构建并驱动一个演示窗口，返回 (window, runner)"""
    module = importlib.import_module(module_name)
    window = resolve_factory(module)()
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    runner.pump_frame()
    window.event_loop.process_events()
    return window, runner


def dispose(window, runner):
    """按 TODO 顺序清理：teardown → 清空浮层 → unmount"""
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


@pytest.mark.parametrize("module_name", WINDOW_DEMOS)
def test_demo_window_builds(module_name, caplog):
    caplog.clear()
    window, runner = build_and_pump(module_name)
    try:
        assert window.overlay_host is not None
        assert window.children is not None
    finally:
        dispose(window, runner)

    assert window.overlay_host.active_overlay_components() == []
    assert window.timer_manager.get_active_timer_count() == 0

    errors = [
        record
        for record in caplog.records
        if record.levelno >= logging.ERROR and "[BACKGROUND]" not in record.getMessage()
    ]
    assert errors == [], [record.getMessage() for record in errors]
