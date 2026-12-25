"""demo_context_menu：右键打开 → 选中项回调契约（info dict）回归。

历史问题：demo 的 ``on_select`` 把回调参数当 key 用（``ITEM_LABELS.get(dict)``），
点菜单项后控制台刷 ``unhashable type: 'dict'``，且「最近选择」不更新。
"""

import importlib
import logging

from lyncui.core.events import EventType


def _walk(component):
    yield component
    for child in component.all_children:
        yield from _walk(child)


def _find_context_area(root):
    """demo 中绑定 ``on_context_menu`` 的区域（右键入口）。"""
    for comp in _walk(root):
        if type(comp).__name__ == "Container" and getattr(comp, "_event_callbacks", {}).get(
            EventType.CONTEXT_MENU
        ):
            return comp
    raise AssertionError("demo 中未找到绑定 on_context_menu 的区域")


def test_demo_context_menu_select_reports_label(headless_runner, caplog):
    module = importlib.import_module("examples.navigation.demo_context_menu")
    window = module.create_demo_window()
    runner = headless_runner(window)
    runner.pump_frame()

    # 右键打开菜单（headless 无平台消息，直接派发 CONTEXT_MENU）
    area = _find_context_area(window)
    ax, ay = area.get_absolute_position()
    runner.dispatch_mouse(
        EventType.CONTEXT_MENU, int(ax + area.width / 2), int(ay + area.height / 2), button="right"
    )
    runner.pump_frame()

    menu = window.context_menu._menus[-1]
    mx, my = menu.get_absolute_position()
    assert menu.width > 0 and menu.height > 0

    caplog.clear()
    runner.click(int(mx + 12), int(my + 12))
    # 整体关闭先播 antd zoom-big-fast 退场：确定性推进动画帧直到收尾，
    # 再断言逻辑不可见与回调结果（pump_frame 的 delta 依赖墙钟，单帧不够）。
    for _ in range(20):
        window.animation_manager._process_frame(1 / 60)
        ctx = runner.pump_frame()
        if not menu.visible:
            break

    errors = [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]
    assert errors == [], errors
    assert menu.visible is False
    assert "最近选择：查看详情" in ctx.texts()
