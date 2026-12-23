"""Dropdown 根面板 / 级联子面板复用 MenuPanel 的统一视觉与交互回归。"""

import time

import pytest

from tests.ui._focus_ring_helpers import ring_calls
from tiny_gui import Window
from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Button, Dropdown, MenuItem, Text
from tiny_gui.ui._metrics import dropdown_metrics, menu_metrics
from tiny_gui.ui.navigation._menu_panel import MenuPanel


def _settle(win, runner, frames=20):
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _mount(dropdown, width=500, height=320):
    win = Window(title="dropdown-sharing", width=width, height=320, children=[dropdown])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _trigger_point(dropdown):
    x, y = dropdown.child.get_absolute_position()
    return int(x + dropdown.child.width / 2), int(y + dropdown.child.height / 2)


def _items():
    return [
        MenuItem("edit", "编辑"),
        MenuItem("copy", "复制", shortcut="Ctrl+C", icon="copy"),
        MenuItem("delete", "删除", divided=True, danger=True),
        MenuItem("disabled", "不可用", disabled=True),
        MenuItem("more", "更多", children=[MenuItem("move", "移动"), MenuItem("share", "分享")]),
    ]


def _row_point(panel, index):
    x, y = panel.get_absolute_position()
    return int(x + 12), int(y + panel.row_top(index) + panel.item_height / 2)


def test_root_is_the_shared_menu_panel_and_is_reused_after_exit():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items())
    win, runner = _mount(dropdown)
    try:
        assert dropdown._panel is None
        runner.click(*_trigger_point(dropdown))
        runner.pump_frame()
        root = dropdown._panel
        assert type(root) is MenuPanel
        assert root.logical_parent is dropdown
        assert root.visible is True
        assert [type(child) for child in root.logical_children] == []
        assert root.items == dropdown.menu
        assert root.width == dropdown.menu_width == 160
        assert root.overlay_dismiss_on_outside_click is True
        assert root in [entry.component for entry in win.overlay_host._records.entries]
        assert win.focus_manager.get_focused_component() is root

        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        assert dropdown.open is False
        assert root.visible is False
        assert dropdown._panel is root
        assert root not in [entry.component for entry in win.overlay_host._records.entries]
        assert root not in win.overlay_host.layers[0]._children

        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        assert dropdown.open is True
        assert dropdown._panel is root
        assert root.visible is True
        assert [entry.component for entry in win.overlay_host._records.entries].count(root) == 1
        assert win.focus_manager.get_focused_component() is root
    finally:
        runner.teardown()


def test_cascade_children_are_plain_menu_panels_without_embedded_menu():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items())
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        runner.move_mouse(*_row_point(root, 4))
        runner.pump_frame()
        assert len(dropdown._controller.panels) == 2
        sub = dropdown._controller.deepest_panel
        assert type(sub) is MenuPanel and sub is not root
        assert sub.parent_item.key == "more"
        assert all(type(panel) is MenuPanel for panel in dropdown._controller.panels)
        assert [item.key for item in sub.items] == ["move", "share"]
        sub_x, sub_y = sub.get_absolute_position()
        assert sub_x >= root.get_absolute_position()[0] + root.width
        assert sub_y >= 0
        # 两者都是 overlay_host 顶层层的独立条目，不是根面板的子节点。
        assert root.logical_children == [] and sub.logical_parent is dropdown
        host = win.overlay_host
        assert sub.parent is host.layer_for(root)
        assert sub in list(host.layers[0]._children or []) or sub.parent is not None
        assert [entry.component for entry in host._records.entries].count(sub) == 1
    finally:
        runner.teardown()


def test_dropdown_uses_antd_compact_menu_geometry():
    """antd Dropdown 独立 32px 紧凑菜单：行高 32、面板留白 4、行间距 0、item 圆角 4。"""
    metrics = dropdown_metrics()
    menu = menu_metrics()
    assert metrics["item_height"] == 32
    assert metrics["item_margin_y"] == 0
    assert metrics["panel_pad_y"] == 4
    assert metrics["item_pad_x"] == 12
    assert metrics["hover_inset"] == 4
    assert metrics["item_border_radius"] == 4
    assert metrics["panel_border_radius"] == 8
    assert metrics["divider_height"] == 9
    assert metrics["item_height"] < menu["item_height"] == 40
    assert metrics["item_margin_y"] < menu["item_margin_y"] == 4


def test_hover_row_painting_matches_dropdown_geometry_and_radius():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items())
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        win.focus_manager.note_input("pointer")
        runner.move_mouse(*_row_point(root, 1))
        ctx = runner.pump_frame()
        metrics = dropdown_metrics()
        tokens = root._tokens()
        rows = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle"
            and abs(call["rect"].width - (root.width - 2 * metrics["hover_inset"])) < 0.01
            and abs(call["rect"].height - metrics["item_height"]) < 0.01
        ]
        hover = [call for call in rows if call["fill"] == tokens["item_hover_bg"]]
        assert hover, "Dropdown 行 hover 应使用 MenuPanel 的 hover token"
        assert hover[0]["radius"] == tokens["item_border_radius"] == theme_manager.current_theme.border_radius_sm
        assert hover[0]["rect"].x == metrics["hover_inset"]
        assert hover[0]["rect"].y == root.row_top(1)
        # 行间距 / 行高 / 面板表面 / 圆角全部来自独立 dropdown 几何。
        assert root.content_height == pytest.approx(
            2 * metrics["panel_pad_y"]
            + len(root.items) * metrics["item_height"]
            + (len(root.items) - 1) * metrics["item_margin_y"]
        )
        surfaces = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle"
            and abs(call["rect"].width - root.width) < 0.01
            and abs(call["rect"].height - root.height) < 0.01
            and call.get("fill") is not None
        ]
        assert surfaces and surfaces[0]["fill"] == theme_manager.current_theme.bg_elevated
        assert surfaces[0]["radius"] == tokens["panel_border_radius"] == theme_manager.current_theme.border_radius_lg
        assert surfaces[0]["border"] is None
    finally:
        runner.teardown()


def test_keyboard_focus_supports_dividers_shortcuts_and_danger_contrast():
    dropdown = Dropdown(
        child=Button(text="操作"),
        menu=_items(),
        on_select=lambda key, item: None,
    )
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        win.focus_manager.note_input("pointer")
        runner.press_key(40)  # edit → copy（含 icon + shortcut）
        assert root.hovered_index == 1
        ctx = runner.pump_frame()
        calls = [call for call in ctx.calls if call["method"] == "draw_text"]
        by_text = {call["text"]: call for call in calls}
        assert "Ctrl+C" in by_text, "快捷键应使用与 MenuPanel 相同的绘制"
        assert by_text["Ctrl+C"]["color"] == root._tokens()["shortcut"]
        assert "不可用" in by_text
        assert by_text["不可用"]["color"] == root._tokens()["item_disabled_color"]
        assert "删除" in by_text
        assert by_text["删除"]["color"] == root._tokens()["item_danger_color"]
        # 键盘操作进入 keyboard 模态并绘制集中式焦点环。
        assert win.focus_manager.is_focus_visible() is True
        assert len(ring_calls(ctx.calls)) == 1
        runner.press_key(40)  # delete（跳过独立分割线项）
        runner.press_key(40)  # disabled 被跳过 → more
        assert root.hovered_index == 4
        runner.press_key(40)  # 回绕 edit
        assert root.hovered_index == 0
    finally:
        runner.teardown()


def test_pointer_hover_does_not_move_keyboard_focus_ring():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items())
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        win.focus_manager.note_input("keyboard")
        runner.press_key(40)
        ctx = runner.pump_frame()
        before = ring_calls(ctx.calls)
        assert len(before) == 1
        first_ring_y = before[0]["rect"].y
        # 鼠标移动到另一行（键盘焦点仍在 copy）：hover 高亮跟指针，焦点环不跟指针。
        runner.move_mouse(*_row_point(root, 1))
        ctx = runner.pump_frame()
        assert root.hovered_index == 1
        assert dropdown._focus_key == "copy"
        # hover 命中已聚焦行时保留键盘焦点环（不误把 pointer 移到别行时的旧画带过来）。
        rings = ring_calls(ctx.calls)
        assert len(rings) == 1
        assert rings[0]["rect"].y == pytest.approx(first_ring_y)
        assert root._tokens()["item_hover_bg"] in [c.get("fill") for c in ctx.calls if c["method"] == "draw_rectangle"]
        runner.press_key(40)
        ctx = runner.pump_frame()
        # 下一键仍从真实键盘焦点行继续（copy → delete，跳过 disabled），并恢复键盘焦点环。
        assert dropdown._focus_key == "delete"
        rings = ring_calls(ctx.calls)
        assert len(rings) == 1
        row_delta = root.row_top(2) - root.row_top(1)
        # divided 行顶部给分割线让出 1px，焦点环贴在剩余的背景面上。
        assert rings[0]["rect"].y > first_ring_y + row_delta
        assert rings[0]["rect"].y <= first_ring_y + row_delta + 1.0
    finally:
        runner.teardown()


def test_dropdown_tokens_are_enabled_by_default_and_overridden_independently():
    from tiny_gui.core import Color
    from tiny_gui.ui._metrics import resolve_component_tokens

    original = theme_manager.current_theme.name
    try:
        default = Dropdown(child=Text("T"), menu=_items())
        panel = default._build_root_panel()
        default._panel = panel
        # 未覆盖时绘制 token = 独立 dropdown 几何（antd 32px）+ Dropdown 色板（同 Menu 默认色）。
        assert panel._tokens() == dict(resolve_component_tokens("Dropdown"))
        assert panel._tokens()["item_height"] == dropdown_metrics()["item_height"] == 32
        assert resolve_component_tokens("Menu")["item_height"] == 40
        name = "_dd_shared_menu_panel_test"
        theme_manager.register(
            Theme(
                SeedTokens(
                    name=name,
                    components={
                        "Menu": {
                            "panel_bg": "#101010",
                            "item_hover_bg": "#111111",
                            "item_height": 48,
                        },
                        "Dropdown": {"panel_bg": "#202020", "border_radius": 12},
                    },
                )
            )
        )
        theme_manager.set_theme(name)
        tokens = panel._tokens()
        assert tokens["panel_bg"] == Color.from_hex("#202020")
        # 没写的 Dropdown 颜色键继承 Menu 的覆盖（独立覆盖仅对显式键生效）。
        assert tokens["item_hover_bg"] == Color.from_hex("#111111")
        assert tokens["panel_border_radius"] == 12
        # 几何独立：Menu.item_height 覆盖不串改 Dropdown 面板（仍为 antd 32px）。
        assert tokens["item_height"] == 32
        assert resolve_component_tokens("Menu")["panel_bg"] != tokens["panel_bg"]
        assert resolve_component_tokens("Dropdown")["panel_bg"] == tokens["panel_bg"]
        assert resolve_component_tokens("Dropdown")["panel_border_radius"] == 12
        assert resolve_component_tokens("Dropdown")["item_height"] == 32
        panel.preferred_width = 240.0
        assert panel.get_preferred_size()[0] == 240.0
    finally:
        theme_manager.set_theme(original)


def test_scroll_resets_on_reopen_and_wheel_scrolls_instead_of_closing():
    items = [MenuItem(f"i{i}", f"项 {i}") for i in range(30)]
    dropdown = Dropdown(child=Button(text="操作"), menu=items)
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        assert root.max_scroll > 0
        px, py = root.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, int(px + 10), int(py + 20), wheel_delta=-120)
        runner.pump_frame()
        assert root.scroll_offset > 0
        assert dropdown.open is True
        for _ in range(12):
            runner.press_key(40)
        runner.pump_frame()
        entry = dropdown._focus_entry()
        assert dropdown._focus_key == "i12" and entry is not None
        _, _, row_y, _, row_h = entry
        assert row_y >= root.scroll_offset
        assert row_y + row_h <= root.scroll_offset + root.height
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        assert dropdown._panel is root and root.scroll_offset == 0.0
        assert root.hovered_index == -1
        assert dropdown._focus_key == "i0"
        assert root.ensure_visible(12) is True
        assert root.scroll_offset > 0
    finally:
        runner.teardown()


def test_keyboard_submenu_and_escape_are_controller_driven():
    selected = []
    titles = []
    dropdown = Dropdown(
        child=Button(text="操作"),
        menu=[MenuItem("new", "新建"), MenuItem("more", "更多", children=[MenuItem("copy", "复制"), MenuItem("move", "移动")]), MenuItem("last", "最后")],
        on_select=lambda key, item: selected.append((key, item.label)),
        on_title_click=titles.append,
    )
    win, runner = _mount(dropdown)
    try:
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        runner.press_key(40)
        runner.press_key(39)
        runner.pump_frame()
        assert len(dropdown._controller.panels) == 2
        assert titles and titles[-1]["key"] == "more" and titles[-1]["event"] is None
        assert dropdown._focus_key == "copy"
        runner.press_key(40)
        assert dropdown._focus_key == "move"
        runner.press_key(37)
        assert len(dropdown._controller.panels) == 1
        assert dropdown._focus_key == "more"
        runner.press_key(39)
        runner.press_key(27)
        assert len(dropdown._controller.panels) == 1 and dropdown.open is True
        runner.press_key(27)
        assert dropdown.open is False and dropdown._controller.panels == ()
        _settle(win, runner)
        # 重开时从顶部、无泄漏的旧焦点开始，Enter 选新项。
        runner.click(*_trigger_point(dropdown))
        _settle(win, runner)
        runner.press_key(13)
        _settle(win, runner)
        assert selected == [("new", "新建")]
        assert dropdown.open is False
    finally:
        runner.teardown()


def test_controlled_parent_keeps_open_and_hover_only_ignores_clicks():
    requests = []
    dropdown = Dropdown(
        child=Button(text="操作"),
        menu=[MenuItem("a", "A"), MenuItem("b", "B", children=[MenuItem("x", "X")])],
        open=True,
        on_open_change=requests.append,
        trigger="hover",
    )
    win, runner = _mount(dropdown)
    try:
        _settle(win, runner)
        root = dropdown._panel
        assert root is not None and root.visible
        runner.click(*_trigger_point(dropdown))
        assert requests == []
        assert dropdown.open is True and root.visible is True
        win.focus_manager.request_focus(root)
        runner.pump_frame()
        root.hovered_index = 1
        dropdown.menu_on_panel_hover(root, root.items[1])
        assert len(dropdown._controller.panels) == 2
        # 受控父层未更新 open 时，根面板与级联的显示状态保持不变。
        dropdown._request_open(False)
        assert requests == [False]
        assert dropdown.open is True and root.visible is True
        assert len(dropdown._controller.panels) == 2
    finally:
        runner.teardown()


def test_hover_trigger_stays_open_moving_from_trigger_to_panel_and_closes_after_delay():
    dropdown = Dropdown(child=Button(text="悬停"), menu=_items(), trigger="hover")
    win, runner = _mount(dropdown)
    try:
        runner.move_mouse(*_trigger_point(dropdown))
        _settle(win, runner)
        root = dropdown._panel
        assert dropdown.open is True
        runner.move_mouse(*_row_point(root, 2))
        runner.pump_frame()
        assert dropdown.open is True and dropdown._close_timer_id is None
        assert root.hovered_index == 2
        runner.move_mouse(450, 280)
        runner.pump_frame()
        assert dropdown._close_timer_id is not None
        dropdown._close_after_delay()
        _settle(win, runner)
        assert dropdown.open is False and root.visible is False
        assert dropdown._controller.panels == ()
    finally:
        runner.teardown()
