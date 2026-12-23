"""共享 MenuPanel 的溢出滚动条：复用真实 ``Scrollbar`` 的视觉、主题与交互。

覆盖 Menu 弹层 / ContextMenu / Dropdown 共用的 ``MenuPanel``：

- 宽度、最小滑块、颜色/悬停色取 ``Scrollbar`` 规范，不再写死 3px 指示条；
- 默认 ``THUMB_ONLY`` 静止只画滑块；悬停滑块加深（不画轨道）；
- 拖动滑块 / 点击轨道可滚动，且在滚轮和键盘导航之外让三种指针操作都可用；
- 宽/最小滑块/配色随主题与组件覆盖动态变化；紧凑主题自动变窄；
- 滚动条贴右缘并相对面板圆角内缩；未溢出时不绘制、不抢命中；
- 收拢关闭后不残留鼠标捕获 / 悬停高亮。
"""

import time

import pytest

from tiny_gui.core import Color
from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Button, ContextMenu, Dropdown, MenuItem, Window
from tiny_gui.ui._metrics import (
    dropdown_metrics,
    menu_metrics,
    resolve_component_tokens,
    scrollbar_metrics,
)
from tiny_gui.ui.layouts.scrollbar import Scrollbar, compute_thumb_extent


def _items(count=30):
    return [MenuItem(f"item{i}", f"项 {i}") for i in range(count)]


def _settle(win, runner, frames=24):
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0
        runner.pump_frame()


def _mount(dropdown, width=500, height=320):
    win = Window(title="menu-panel-scrollbar", width=width, height=height, children=[dropdown])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _open_dropdown(dropdown, runner, win):
    x, y = dropdown.child.get_absolute_position()
    runner.click(int(x + dropdown.child.width / 2), int(y + dropdown.child.height / 2))
    _settle(win, runner)
    panel = dropdown._panel
    # 现有 Dropdown 打开前的 focus-row 测量可能把初始偏移留在 44px；与本轮
    # 滚动条改造无关，这里显式回到顶部以获得确定的断言起点。
    assert panel is not None and dropdown.open is True
    panel.scroll_offset = 0.0
    runner.pump_frame()
    return panel


def _point(panel, bar=None, *, dx=4, dy=10):
    """窗口坐标点：面板原点 + 可选滚动条局部偏移。"""
    px, py = panel.get_absolute_position()
    bar = panel.scrollbar if bar is None else bar
    return int(px + bar.offset_x + dx), int(py + bar.offset_y + dy)


def _thumb_center(panel, runner):
    bar = panel.scrollbar
    return _point(
        panel,
        bar,
        dx=int(bar.width / 2),
        dy=int(bar.thumb_rect.y + bar.thumb_rect.height / 2),
    )


def _thumb_draws(ctx, width=None):
    """Headless 绘制记录里匹配胶囊宽度的 draw_rectangle（Scrollbar.render）。"""
    return [
        c
        for c in ctx.calls
        if c["method"] == "draw_rectangle"
        and c.get("radius", 0) > 0
        and (width is None or abs(c["rect"].width - width) < 0.01)
    ]


def _scrollbar_tokens():
    return resolve_component_tokens("Scrollbar")


def test_overflow_uses_real_scrollbar_child_with_scroll_spec_geometry():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        assert isinstance(bar, Scrollbar)
        assert bar.parent is panel and bar in panel.children
        # 声明子组件投影不被内部实现细节污染，浮层层只多出面板自身一个条目。
        assert panel.logical_children == []
        assert [entry.component for entry in win.overlay_host._records.entries] == [panel]
        assert bar.mode.value == "thumb_only"
        # 宽度 / 最小滑块读取 Scrollbar metrics，而非旧的硬编码 3 / 24。
        assert bar.fixed_size == float(scrollbar_metrics()["size"]) == 8.0
        assert bar.min_thumb_size == float(scrollbar_metrics()["min_thumb_size"]) == 20.0
        assert bar.width == 8.0 and bar.radius == 4.0
        assert bar.max_scroll == panel.max_scroll and bar.scroll_offset == panel.scroll_offset == 0.0

        ctx = runner.pump_frame()
        thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert len(thumbs) == 1, "THUMB_ONLY 只绘制一个真实滑块"
        thumb = thumbs[0]
        assert thumb["fill"] == _scrollbar_tokens()["thumb"]
        assert thumb["radius"] == bar.radius == 4.0
        expected_h = compute_thumb_extent(float(bar.height), bar.min_thumb_size, panel.height, panel.content_height)
        # Scrollbar.paint 在自身局部坐标绘制：面板平移 + 子组件 offset 后才落位。
        assert thumb["rect"].x == bar.thumb_rect.x == 0.0
        assert thumb["rect"].y == bar.thumb_rect.y == 0.0
        assert bar.offset_x + thumb["rect"].x > 0.0
        assert thumb["rect"].height == pytest.approx(expected_h)
        # 静止时没有轨道绘制（THUMB_ONLY）。
        assert not any(c["method"] == "draw_rectangle" and c.get("fill") == _scrollbar_tokens()["track"] for c in ctx.calls)
        # 不挤占内容宽度 / 不写死旧 3px 位置。
        assert panel.width == 160.0
        assert bar.offset_x == panel.width - bar.fixed_size - menu_metrics()["hover_inset"]
        assert bar.offset_y == panel._tokens()["panel_border_radius"]
        assert bar.offset_y + bar.height == panel.height - panel._tokens()["panel_border_radius"]
    finally:
        runner.teardown()


def test_full_size_thumb_and_hover_color_follow_scrollbar():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        expected_h = compute_thumb_extent(float(bar.height), bar.min_thumb_size, panel.height, panel.content_height)
        assert bar.thumb_rect.height == pytest.approx(expected_h)
        assert bar.thumb_rect.height >= min(bar.height, max(bar.min_thumb_size, bar.height * Scrollbar.MIN_THUMB_RATIO))

        runner.move_mouse(*_thumb_center(panel, runner))
        ctx = runner.pump_frame()
        assert bar.hovered and bar.track_hovered and not bar.is_dragging
        thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert len(thumbs) == 1
        assert thumbs[0]["fill"] == _scrollbar_tokens()["thumb_hover"]
        assert panel.hovered_index == -1
        assert not any(c["method"] == "draw_rectangle" and c.get("fill") == _scrollbar_tokens()["track"] for c in ctx.calls)

        # 移开：恢复静止色。
        runner.move_mouse(10, 10)
        ctx = runner.pump_frame()
        assert not bar.hovered and not bar.track_hovered
        thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert thumbs and thumbs[0]["fill"] == _scrollbar_tokens()["thumb"]
    finally:
        runner.teardown()


def test_short_track_clamps_thumb_to_min_size_and_keeps_wheel_scroll():
    """矮窗口：轨道短于最小滑块时整条填满（不溢出轨道），滚轮仍可滚动。"""
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown, height=64)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        assert bar.height < bar.min_thumb_size
        assert bar.thumb_rect.height == pytest.approx(bar.height)
        assert bar.thumb_rect.y == 0
        assert panel.can_scroll() is True
        # 轨道整条是滑块；滚轮仍可继续滚动并更新内容命中。
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 20), int(py + 20))
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, int(px + 20), int(py + 20), wheel_delta=-120)
        runner.pump_frame()
        assert panel.scroll_offset == 40.0 and bar.scroll_offset == 40.0
        ctx = runner.pump_frame()
        thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert len(thumbs) == 1 and thumbs[0]["rect"].height == pytest.approx(bar.height)
    finally:
        runner.teardown()


def test_drag_stops_and_releases_capture_when_dropdown_closes_programmatically():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        start_x, start_y = _thumb_center(panel, runner)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, start_x, start_y)
        runner.move_mouse(start_x, start_y + 24)
        runner.pump_frame()
        assert bar.is_dragging is True
        assert win.focus_manager.get_mouse_capture() is bar
        during_offset = panel.scroll_offset
        assert during_offset > 0.0

        dropdown._request_open(False)
        assert bar.is_dragging is False
        assert win.focus_manager.get_mouse_capture() is None
        _settle(win, runner)
        assert dropdown.open is False and panel.visible is False
        assert bar.is_dragging is False
        assert win.focus_manager.get_mouse_capture() is None
        assert bar.hovered is False and bar.track_hovered is False
        # 关闭后移动鼠标不再改变偏移，也不会因迟到事件让滚动条卡在拖动态。
        runner.move_mouse(start_x, start_y + 80)
        runner.pump_frame()
        assert panel.scroll_offset == during_offset
        assert bar.is_dragging is False and win.focus_manager.get_mouse_capture() is None
    finally:
        runner.teardown()


def test_hover_on_scrollbar_clears_row_highlight_and_rehover_restores_it():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 20), int(py + 24))
        runner.pump_frame()
        assert panel.hovered_index == 0
        runner.move_mouse(*_thumb_center(panel, runner))
        runner.pump_frame()
        assert bar.hovered is True and panel.hovered_index == -1
        runner.move_mouse(int(px + 20), int(py + 24))
        ctx = runner.pump_frame()
        assert bar.hovered is False and panel.hovered_index == 0
        thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert thumbs and thumbs[0]["fill"] == _scrollbar_tokens()["thumb"]
    finally:
        runner.teardown()


def test_menu_horizontal_popup_uses_same_scrollbar_as_dropdown():
    from tiny_gui.ui import Menu
    from tiny_gui.ui.enums import MenuMode

    items = [MenuItem("more", "更多", children=_items(24))]
    menu = Menu(items=items, mode=MenuMode.HORIZONTAL)
    win = Window(title="menu-scrollbar", width=320, height=240, child=menu)
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    try:
        menu._open_popup(menu._items[0])
        _settle(win, runner)
        panel = menu._overlay.root_panel
        bar = panel.scrollbar
        assert isinstance(bar, Scrollbar) and bar.width == 8.0
        assert bar.disabled is False and bar.height == pytest.approx(panel.height - 2 * 8.0)
        assert bar.offset_x == pytest.approx(panel.width - 8.0 - menu_metrics()["hover_inset"])
        assert panel.logical_children == []
        # 悬停滚动条区域不再高亮行，滚轮仍留在菜单内部滚动。
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + bar.offset_x + 4), int(py + bar.offset_y + int(bar.thumb_rect.y + bar.thumb_rect.height / 2)))
        runner.pump_frame()
        assert bar.hovered is True and panel.hovered_index == -1
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, int(px + bar.offset_x + 4), int(py + bar.offset_y + 30), wheel_delta=-120)
        runner.pump_frame()
        assert panel.scroll_offset == 40.0 and bar.scroll_offset == 40.0
        assert menu.popup_open is True
    finally:
        runner.teardown()


def test_off_thumb_track_gap_and_row_interaction_are_clean():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        # 面板左侧：普通行命中；右侧滚动条区域：命中真实 Scrollbar。
        px, py = panel.get_absolute_position()
        assert win.find_component_at(int(px + 20), int(py + 24)) is panel
        runner.move_mouse(int(px + 20), int(py + 24))
        assert panel.hovered_index == 0 and not bar.hovered
        hit = win.find_component_at(*_thumb_center(panel, runner))
        assert hit is bar
        # 点击滑块不会误选中菜单行。
        runner.click(*_thumb_center(panel, runner))
        assert dropdown.open is True and panel.scroll_offset == 0.0
    finally:
        runner.teardown()


def test_drag_thumb_scrolls_rows_updates_thumb_and_releases_capture():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        runner.move_mouse(*_thumb_center(panel, runner))
        runner.pump_frame()
        start_x, start_y = _thumb_center(panel, runner)

        runner.dispatch_mouse(EventType.MOUSE_DOWN, start_x, start_y)
        assert bar.is_dragging is True
        assert win.focus_manager.get_mouse_capture() is bar
        assert panel.scroll_offset == 0.0
        runner.move_mouse(start_x, start_y + 30)
        runner.pump_frame()
        assert 0.0 < panel.scroll_offset < panel.max_scroll
        assert bar.scroll_offset == panel.scroll_offset
        assert bar.thumb_rect.y > 0.0
        # 行位置随偏移移动（命中 / 绘制同源）：第一屏滚出顶部后不再高亮原首行。
        assert panel.index_at(panel.x + 20, panel.y + 24) != 0
        # 整个拖动过程 Dropdown 保持打开，且没有选中菜单项。
        assert dropdown.open is True
        ctx = runner.pump_frame()
        drag_thumbs = _thumb_draws(ctx, width=bar.fixed_size)
        assert drag_thumbs and drag_thumbs[0]["fill"] == _scrollbar_tokens()["thumb_hover"]

        runner.dispatch_mouse(EventType.MOUSE_UP, start_x, start_y + 30)
        runner.pump_frame()
        assert bar.is_dragging is False
        assert win.focus_manager.get_mouse_capture() is None
        assert dropdown.open is True
        dragged_offset = panel.scroll_offset
        assert dragged_offset > 0.0

        # 拖到最底：内容最后一行完整可达。
        _, resume_y = _thumb_center(panel, runner)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, start_x, resume_y)
        runner.move_mouse(start_x, int(panel.y + panel.height + 100))
        runner.dispatch_mouse(EventType.MOUSE_UP, start_x, int(panel.y + panel.height + 100))
        runner.pump_frame()
        assert panel.scroll_offset == panel.max_scroll
        assert not (bar.is_dragging or win.focus_manager.get_mouse_capture() is not None)
        assert bar.thumb_rect.y + bar.thumb_rect.height <= bar.height + 0.01
    finally:
        runner.teardown()


def test_track_click_jumps_to_position_and_keeps_menu_open():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        x = _point(panel, bar, dx=int(bar.width / 2), dy=0)[0]
        bottom_y = int(panel.y + bar.offset_y + bar.height - 2)
        assert bottom_y > int(panel.y + bar.offset_y + bar.thumb_rect.y + bar.thumb_rect.height)
        runner.click(x, bottom_y)
        runner.pump_frame()
        assert panel.scroll_offset > panel.max_scroll * 0.9
        assert dropdown.open is True and panel.visible is True
        assert bar.is_dragging is False
        assert bar.scroll_offset == panel.scroll_offset

        # 顶部轨道：回到顶部
        runner.click(x, int(panel.y + bar.offset_y))
        runner.pump_frame()
        assert panel.scroll_offset == 0.0
        assert bar.thumb_rect.y == 0
        assert dropdown.open is True
    finally:
        runner.teardown()


def test_wheel_and_keyboard_still_work_and_sync_thumb():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 20), int(py + 20))
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, int(px + 20), int(py + 20), wheel_delta=-120)
        runner.pump_frame()
        assert panel.scroll_offset == 40.0 and bar.scroll_offset == 40.0
        assert bar.thumb_rect.y > 0
        assert dropdown.open is True
        before_thumb_y = bar.thumb_rect.y
        for _ in range(12):
            runner.press_key(40)
        runner.pump_frame()
        assert panel.scroll_offset > 40.0 and bar.thumb_rect.y > before_thumb_y
        row_top = panel.row_top(panel.hovered_index) - panel.scroll_offset
        assert 0 <= row_top < panel.height
    finally:
        runner.teardown()


def test_reopen_resets_thumb_to_top_and_reuses_scrollbar():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        panel.scroll_offset = 300.0
        runner.pump_frame()
        assert bar.thumb_rect.y > 0
        # 关闭再开：复用同一个面板与滚动条，滑块回顶。
        x, y = dropdown.child.get_absolute_position()
        runner.click(int(x + dropdown.child.width / 2), int(y + dropdown.child.height / 2))
        _settle(win, runner)
        assert dropdown.open is False and panel.visible is False
        runner.click(int(x + dropdown.child.width / 2), int(y + dropdown.child.height / 2))
        _settle(win, runner)
        assert dropdown._panel is panel and dropdown._panel.scrollbar is bar
        assert panel.scroll_offset == 0.0 and bar.scroll_offset == 0.0
        assert bar.thumb_rect.y == 0
        assert bar.is_dragging is False and not bar.hovered
    finally:
        runner.teardown()


def test_no_overflow_has_no_visual_or_hit_area():
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(2))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        assert panel.max_scroll == 0.0 and bar.disabled is True
        assert bar.thumb_rect.width == 0 and bar.thumb_rect.height == 0
        assert bar.scroll_offset == 0.0
        ctx = runner.pump_frame()
        assert not _thumb_draws(ctx, width=bar.fixed_size)
        # 面板右缘命中回面板（不产生 8px 死区）。
        px, py = panel.get_absolute_position()
        assert win.find_component_at(int(px + panel.width - 2), int(py + 20)) is panel
        runner.move_mouse(int(px + panel.width - 2), int(py + 20))
        assert bar.hovered is False and panel.hovered_index == 0
    finally:
        runner.teardown()


def test_scrollbar_tokens_and_layout_follow_theme_and_overrides():
    original = theme_manager.current_theme.name
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        theme_name = "_menu_panel_scrollbar_tokens"
        theme_manager.register(
            Theme(
                SeedTokens(
                    name=theme_name,
                    components={
                        "Scrollbar": {
                            "size": 12,
                            "min_thumb_size": 40,
                            "thumb": "#112233",
                            "thumb_hover": "#445566",
                        },
                        # 改 Menu.panel_border 不应再改变滚动条颜色；Dropdown 面板圆角
                        # 走独立 dropdown schema（不再继承 Menu 的几何覆盖）。
                        "Menu": {"panel_border": "#abcdef"},
                        "Dropdown": {"panel_border_radius": 14},
                    },
                )
            )
        )
        theme_manager.set_theme(theme_name)
        runner.pump_frame()
        tokens = _scrollbar_tokens()
        assert bar.fixed_size == 12.0 and bar.min_thumb_size == 40.0
        assert bar.width == 12.0 and bar.height == panel.height - 2 * 14.0
        assert bar.offset_x == panel.width - 12.0 - dropdown_metrics()["hover_inset"]
        assert bar.offset_y == 14.0
        ctx = runner.pump_frame()
        draws = _thumb_draws(ctx, width=12.0)
        assert draws and draws[0]["fill"] == tokens["thumb"] == Color.from_hex("#112233")
        assert draws[0]["radius"] == 6.0
        runner.move_mouse(*_thumb_center(panel, runner))
        ctx = runner.pump_frame()
        draws = _thumb_draws(ctx, width=12.0)
        assert draws and draws[0]["fill"] == tokens["thumb_hover"] == Color.from_hex("#445566")
        assert not any(c["method"] == "draw_rectangle" and c.get("fill") == Color.from_hex("#abcdef") for c in ctx.calls)
    finally:
        theme_manager.set_theme(original)
        runner.teardown()


def test_dark_theme_updates_scrollbar_colors_live():
    original = theme_manager.current_theme.name
    dropdown = Dropdown(child=Button(text="操作"), menu=_items(30))
    win, runner = _mount(dropdown)
    try:
        panel = _open_dropdown(dropdown, runner, win)
        bar = panel.scrollbar
        assert bar._get_thumb_color() == resolve_component_tokens("Scrollbar")["thumb"]
        theme_manager.set_theme("dark")
        ctx = runner.pump_frame()
        dark = resolve_component_tokens("Scrollbar")
        draws = _thumb_draws(ctx, width=bar.fixed_size)
        assert draws and draws[0]["fill"] == dark["thumb"]
        assert bar._get_thumb_color() == dark["thumb"]
        assert bar.offset_x + bar.width <= panel.width
    finally:
        theme_manager.set_theme(original)
        runner.teardown()


def test_context_menu_long_list_has_real_draggable_scrollbar():
    win = Window(title="ctx-scrollbar", width=400, height=300)
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    try:
        handle = win.context_menu.show(_items(24), x=20, y=20, take_focus=False)
        _settle(win, runner)
        panel = handle.component
        assert isinstance(panel, ContextMenu) and panel.can_scroll()
        bar = panel.scrollbar
        assert isinstance(bar, Scrollbar) and bar.mode.value == "thumb_only"
        assert bar.width == 8.0 and bar.thumb_rect.height >= bar.min_thumb_size
        x, y = _thumb_center(panel, runner)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.move_mouse(x, y + 28)
        runner.pump_frame()
        assert panel.visible is True and panel.scroll_offset > 0.0
        assert bar.scroll_offset == panel.scroll_offset
        runner.dispatch_mouse(EventType.MOUSE_UP, x, y + 28)
        runner.pump_frame()
        assert bar.is_dragging is False and win.focus_manager.get_mouse_capture() is None
        assert panel.visible is True
    finally:
        runner.teardown()
