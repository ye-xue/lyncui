"""浮层菜单滚动条不得截断已展开的级联子菜单。

真实 ``Scrollbar`` 的热区比视觉滑块宽，覆盖了面板右侧一条区域。回归场景：
指针先悬停带子菜单的目录项，子面板展开；随后水平移向子面板，跨越右侧滚动条热区。
共享 ``MenuPanel`` 必须保留子面板（实例不重建、不进入退场），且指针离开滚动条后行
高亮恢复正常；真正发生滚动时仍截断与旧行脱位的更深级联。
"""

import time

import pytest

from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Button, ContextMenu, Dropdown, Menu, MenuItem, Window
from tiny_gui.ui.enums import MenuMode

FRAME = 1.0 / 60.0


class _ManualTimers:
    """可观测、不自行触发的定时器替身（避免真实时间影响鼠标轨迹断言）。"""

    def __init__(self):
        self._next_id = 1000
        self.pending: dict = {}

    def set_timer(self, callback, interval_ms, priority=None):
        self._next_id += 1
        self.pending[self._next_id] = (callback, interval_ms)
        return self._next_id

    def kill_timer(self, timer_id):
        self.pending.pop(timer_id, None)


def _manual_timers(monkeypatch, win):
    timers = _ManualTimers()
    monkeypatch.setattr(win.timer_manager, "set_timer", timers.set_timer)
    monkeypatch.setattr(win.timer_manager, "kill_timer", timers.kill_timer)
    return timers


def _settle(win, runner, frames=24):
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0
        runner.pump_frame()


def _mount(child, width, height):
    win = Window(title="menu-scrollbar-cascade", width=width, height=height, children=[child])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _runner_for(win):
    runner = HeadlessRunner(win)
    runner.setup()
    return runner


def _row_point(panel, index, local_x=24):
    """行中心窗口坐标；local_x 是相对面板左缘的横向位置。"""
    px, py = panel.get_absolute_position()
    row_y = panel.row_top(index) - panel.scroll_offset + panel._row_height(panel.items[index]) / 2
    return int(px + local_x), int(py + row_y)


def _move_to_row(panel, runner, index, local_x=24):
    runner.move_mouse(*_row_point(panel, index, local_x))
    runner.pump_frame()


def _sweep_over_scrollbar(win, runner, controller, panel, sub, row_index):
    """从面板行内逐像素滑过右侧滚动条热区、面板间隙，进入子面板内部。

    每一步都断言原 ``sub`` 仍是活动级联末端、未进入退场；并确认轨迹确实经过真实
    命中的 ``Scrollbar``（不是绕过问题的假路径）。返回轨迹中段命中的滚动条。
    """
    bar = panel.scrollbar
    px, _py = panel.get_absolute_position()
    sx, _sy = sub.get_absolute_position()
    _mx, row_y = _row_point(panel, row_index, 24)
    start_x = px + 24
    end_x = sx + 20
    assert end_x > px + panel.width and bar.width > 0
    hit_bar = None
    for x in range(int(start_x), int(end_x) + 1):
        hit = win.find_component_at(x, row_y)
        runner.move_mouse(x, row_y)
        runner.pump_frame()
        if hit is bar:
            hit_bar = bar
            assert bar.track_hovered is True
            assert panel.hovered_index == -1
        assert controller.deepest_panel is sub
        assert sub.is_closing is False
    assert hit_bar is not None, "轨迹必须穿过面板右侧的真实滚动条热区"
    assert win.find_component_at(int(end_x), row_y) is sub
    return hit_bar


@pytest.mark.parametrize("trigger", ["click", "hover"])
def test_dropdown_hovering_scrollbar_keeps_submenu_reachable(monkeypatch, trigger):
    selected = []
    items = [MenuItem(f"item{i}", f"Item {i}") for i in range(24)]
    items[2] = MenuItem(
        "more", "More", children=[MenuItem("copy", "Copy"), MenuItem("share", "Share")]
    )
    dropdown = Dropdown(
        child=Button(text="Actions"),
        menu=items,
        trigger=trigger,
        on_select=lambda key, item: selected.append(key),
    )
    win, runner = _mount(dropdown, 600, 400)
    timers = _manual_timers(monkeypatch, win)
    try:
        tx, ty = dropdown.child.get_absolute_position()
        if trigger == "click":
            runner.click(int(tx + dropdown.child.width / 2), int(ty + dropdown.child.height / 2))
        else:
            runner.move_mouse(int(tx + dropdown.child.width / 2), int(ty + dropdown.child.height / 2))
        _settle(win, runner)
        assert dropdown.open is True
        root = dropdown._panel
        controller = dropdown._controller
        assert root is not None and controller is not None and root.can_scroll()
        root.scroll_offset = 0.0
        runner.pump_frame()

        _move_to_row(root, runner, 2)
        sub = controller.deepest_panel
        assert len(controller.panels) == 2 and sub is not root
        assert sub.parent_item is items[2] and root.hovered_index == 2

        bar = root.scrollbar
        runner.move_mouse(*_row_point(root, 2, int(bar.offset_x + bar.width / 2)))
        runner.pump_frame()
        assert root.hovered_index == -1 and bar.track_hovered is True
        assert controller.panels == (root, sub) and sub.is_closing is False

        # 回到行内：同实例子面板仍在，父行高亮恢复。
        _move_to_row(root, runner, 2, int(bar.offset_x - 24))
        assert root.hovered_index == 2 and controller.panels == (root, sub)
        assert sub.is_closing is False

        _sweep_over_scrollbar(win, runner, controller, root, sub, 2)
        assert root.hovered_index == -1 and sub.hovered_index == 0
        assert dropdown.open is True and dropdown._close_timer_id is None

        # 进入子面板后继续移动到目标子项并点击：命中的是原级联实例。
        _move_to_row(sub, runner, 1)
        assert sub.hovered_index == 1 and controller.deepest_panel is sub
        runner.click(*_row_point(sub, 1))
        runner.pump_frame()
        assert selected == ["share"]
        assert dropdown.open is False
        _settle(win, runner)
        assert root.visible is False
        assert timers.pending == {}, "关闭后不应残留会在稍后误触发的延迟关闭定时器"
    finally:
        runner.teardown()


def test_menu_popup_hovering_scrollbar_keeps_submenu_reachable(monkeypatch):
    selected = []
    children = [MenuItem(f"item{i}", f"Item {i}") for i in range(24)]
    children[2] = MenuItem(
        "more", "More", children=[MenuItem("copy", "Copy"), MenuItem("paste", "Paste")]
    )
    menu = Menu(
        items=[MenuItem("products", "Products", children=children)],
        mode=MenuMode.HORIZONTAL,
        on_select=lambda info: selected.append(info["key"]),
    )
    win, runner = _mount(menu, 700, 400)
    timers = _manual_timers(monkeypatch, win)
    try:
        # 真实悬停水平菜单项，打开共享 MenuPanel 根弹层。
        runner.move_mouse(int(menu.x + 16), int(menu.y + menu.height / 2))
        _settle(win, runner)
        assert menu.popup_open is True
        controller = menu._overlay
        root = controller.root_panel
        assert root is not None and root.parent is not menu
        root.scroll_offset = 0.0
        runner.pump_frame()
        assert root.can_scroll() is True

        _move_to_row(root, runner, 2)
        sub = controller.deepest_panel
        assert len(controller.panels) == 2 and sub is not root
        assert sub.parent_item is children[2] and root.hovered_index == 2

        _sweep_over_scrollbar(win, runner, controller, root, sub, 2)
        assert menu.popup_open is True
        assert root.hovered_index == -1 and sub.hovered_index == 0
        assert controller._auto_close_timer_id is None
        assert not any(interval == 250 for _cb, interval in timers.pending.values())

        _move_to_row(sub, runner, 1)
        runner.click(*_row_point(sub, 1))
        runner.pump_frame()
        assert selected == ["paste"]
        assert menu.active_key == "paste" and menu.popup_open is False
        _settle(win, runner)
        assert len(controller.panels) == 0
    finally:
        runner.teardown()


def test_context_menu_hovering_scrollbar_keeps_submenu_reachable(monkeypatch):
    selected = []
    items = [MenuItem(f"item{i}", f"Item {i}") for i in range(24)]
    items[2] = MenuItem(
        "more", "More", children=[MenuItem("copy", "Copy"), MenuItem("share", "Share")]
    )
    win = Window(title="context-scrollbar-cascade", width=640, height=400)
    runner = _runner_for(win)
    timers = _manual_timers(monkeypatch, win)
    try:
        runner.pump_frame()
        handle = win.context_menu.show(
            items, x=20, y=20, take_focus=False, on_select=lambda info: selected.append(info["key"])
        )
        _settle(win, runner)
        root = handle.component
        assert isinstance(root, ContextMenu) and root.can_scroll() is True
        controller = root._overlay
        root.scroll_offset = 0.0
        runner.pump_frame()

        _move_to_row(root, runner, 2)
        sub = controller.deepest_panel
        assert len(controller.panels) == 2 and sub is not root
        assert sub.parent_item is items[2] and root.hovered_index == 2

        _sweep_over_scrollbar(win, runner, controller, root, sub, 2)
        assert root.visible is True and root.is_closing is False
        assert root.hovered_index == -1 and sub.hovered_index == 0
        assert controller._auto_close_timer_id is None
        assert not any(interval == 250 for _cb, interval in timers.pending.values())

        _move_to_row(sub, runner, 1)
        runner.click(*_row_point(sub, 1))
        runner.pump_frame()
        assert selected == ["share"]
        assert root.is_closing is True
        _settle(win, runner)
        assert root.visible is False and controller.panels == ()
        assert handle.is_open is False
    finally:
        runner.teardown()


def test_nested_submenu_scrollbar_preserves_grandchild(monkeypatch):
    selected = []
    aunts = [MenuItem(f"sub{i}", f"Sub {i}") for i in range(18)]
    grandchildren = [MenuItem("pdf", "PDF"), MenuItem("png", "PNG")]
    aunts[1] = MenuItem("deep", "Deep", children=grandchildren)
    items = [MenuItem(f"item{i}", f"Item {i}") for i in range(16)]
    items[1] = MenuItem("more", "More", children=aunts)
    dropdown = Dropdown(
        child=Button(text="Actions"),
        menu=items,
        on_select=lambda key, item: selected.append(key),
    )
    win, runner = _mount(dropdown, 760, 420)
    timers = _manual_timers(monkeypatch, win)
    try:
        tx, ty = dropdown.child.get_absolute_position()
        runner.click(int(tx + dropdown.child.width / 2), int(ty + dropdown.child.height / 2))
        _settle(win, runner)
        assert dropdown.open is True
        root = dropdown._panel
        controller = dropdown._controller
        assert root is not None and controller is not None
        root.scroll_offset = 0.0
        runner.pump_frame()

        _move_to_row(root, runner, 1)
        sub = controller.deepest_panel
        assert len(controller.panels) == 2 and sub.parent_item is items[1]
        _sweep_over_scrollbar(win, runner, controller, root, sub, 1)

        # 第二层子面板本身也溢出并含子目录：进入它的行，打开第三层。
        assert sub.can_scroll() is True and sub.scrollbar.width > 0
        _move_to_row(sub, runner, 1)
        grandchild = controller.deepest_panel
        assert len(controller.panels) == 3 and grandchild.parent_item is aunts[1]
        assert sub.hovered_index == 1 and grandchild is not sub

        # 横穿第二层自己的滚动条热区与间隙，第三层必须保持可达。
        _sweep_over_scrollbar(win, runner, controller, sub, grandchild, 1)
        assert len(controller.panels) == 3
        assert sub.hovered_index == -1 and grandchild.hovered_index == 0
        assert dropdown._close_timer_id is None

        _move_to_row(grandchild, runner, 1)
        assert grandchild.hovered_index == 1
        runner.click(*_row_point(grandchild, 1))
        runner.pump_frame()
        assert selected == ["png"] and dropdown.open is False
        _settle(win, runner)
        assert root.visible is False
        assert timers.pending == {}, "关闭后不残留需要触发的级联或延迟关闭定时器"
    finally:
        runner.teardown()


def test_dragging_root_scrollbar_still_retracts_submenu(monkeypatch):
    """实际滚动使父行离开原位置：旧级联仍应收起，面板保持打开。"""
    items = [MenuItem(f"item{i}", f"Item {i}") for i in range(24)]
    items[2] = MenuItem(
        "more", "More", children=[MenuItem("copy", "Copy"), MenuItem("share", "Share")]
    )
    dropdown = Dropdown(child=Button(text="Actions"), menu=items)
    win, runner = _mount(dropdown, 600, 400)
    _manual_timers(monkeypatch, win)
    try:
        tx, ty = dropdown.child.get_absolute_position()
        runner.click(int(tx + dropdown.child.width / 2), int(ty + dropdown.child.height / 2))
        _settle(win, runner)
        root = dropdown._panel
        controller = dropdown._controller
        assert root is not None and controller is not None
        root.scroll_offset = 0.0
        runner.pump_frame()

        _move_to_row(root, runner, 2)
        sub = controller.deepest_panel
        assert len(controller.panels) == 2

        bar = root.scrollbar
        px, py = root.get_absolute_position()
        grab_x = int(px + bar.offset_x + bar.width / 2)
        grab_y = int(py + bar.offset_y + bar.thumb_rect.y + bar.thumb_rect.height / 2)
        runner.move_mouse(grab_x, grab_y)
        runner.pump_frame()
        # 仅停在滚动条上不会收起；按住拖动、偏移实际变化后才截断。
        assert controller.panels == (root, sub) and sub.is_closing is False
        runner.dispatch_mouse(EventType.MOUSE_DOWN, grab_x, grab_y)
        assert bar.is_dragging is True and win.focus_manager.get_mouse_capture() is bar
        runner.move_mouse(grab_x, grab_y + 28)
        runner.pump_frame()
        assert root.scroll_offset > 0.0
        assert bar.scroll_offset == root.scroll_offset
        assert controller.panels == (root,)
        assert controller.deepest_panel is root
        assert sub.is_closing is True and dropdown.open is True

        runner.dispatch_mouse(EventType.MOUSE_UP, grab_x, grab_y + 28)
        runner.pump_frame()
        assert bar.is_dragging is False and win.focus_manager.get_mouse_capture() is None
        assert dropdown.open is True and root.visible is True
        _settle(win, runner)
        assert getattr(sub, "_overlay_disposed", False) is True
    finally:
        runner.teardown()
