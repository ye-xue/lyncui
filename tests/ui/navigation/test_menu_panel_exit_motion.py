"""MenuPanel / ContextMenu 整体关闭退场（审计批次 3，antd zoom-big-fast）。

审计 §2.4：MenuPanel 只有入场 zoom+fade 与单面板 ``animate_close``；整体关闭
（``close_all`` / ContextMenu 外点 / Esc / 选中）此前直接摘层，无退场。批次 3
统一为：**逐面板播放退场 → 全部收尾后摘层 / 落不可见**，退场帧仍绘制收尾帧、
不可交互，且不残留幽灵面板。

覆盖：
- Menu 弹层整体关闭：根面板 + 级联子面板逐面板退场，收尾后才出层；
- ContextMenu 复用同一路径（点击选中 / Esc / 外点 / 滚轮 / 焦点丢失）；
- 退场帧绘制 opacity + scale（antd zoom-big-fast），动画帧只重绘不重排；
- 分层渲染下退场稳定帧只含菜单条目层、不含 BASE_LAYER、mark_all_layers_dirty 不增加；
- 动效关闭（off / reduced）同步摘层（零动画帧）；
- 退场途中重新打开：旧面板收尾销毁、新面板正常显示（无幽灵条目）。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.ui import Button, ContextMenu, Menu, MenuItem, Window
from lyncui.ui.enums import MenuMode
from lyncui.ui.motion import reset_motion_state, set_motion_tier

from .._layered import BASE_LAYER

FRAME = 1.0 / 60.0


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _advance(win, frames: int = 1) -> None:
    """按 60fps 确定性推进动画（不绘制）。"""
    for _ in range(frames):
        win.animation_manager._process_frame(FRAME)


def _advance_settle(win, frames: int = 80) -> None:
    """推进动画直到全部收尾（动画回调内完成摘层 / 可见性落位）。"""
    for _ in range(frames):
        if not win.animation_manager.has_active_animations():
            return
        _advance(win, 1)
    raise AssertionError("退场动画未在预期帧数内收尾")


def _pump(win, runner, frames: int = 1):
    context = None
    for _ in range(frames):
        _advance(win, 1)
        context = runner.pump_frame()
    return context


# ==================== Menu 弹层整体关闭 ====================


def _menu_items():
    return [
        MenuItem("home", "首页"),
        MenuItem("product", "产品", children=[MenuItem("web", "官网")]),
        MenuItem("settings", "设置"),
    ]


def _make_menu(headless_runner, *, width=400, height=300):
    items = _menu_items()
    menu = Menu(items=items, mode=MenuMode.HORIZONTAL)
    win = Window(title="T", width=width, height=height, child=menu)
    runner = headless_runner(win)
    runner.pump_frame()
    return menu, win, runner, items


def _open_popup_settled(menu, win, runner, items):
    menu._open_popup(items[1])
    runner.pump_frame()
    _advance_settle(win)
    runner.pump_frame()
    panel = menu._overlay.root_panel
    assert panel is not None and panel.is_closing is False
    assert panel._anim_tween.value == pytest.approx(1.0)
    return panel


class TestMenuPopupOverallClose:
    def test_close_popup_animates_root_then_disposes(self, headless_runner):
        menu, win, runner, items = _make_menu(headless_runner)
        panel = _open_popup_settled(menu, win, runner, items)
        host = win.overlay_host
        assert host.contains(panel) is True

        menu._close_popup()

        # 控制器立即失效（交互 / open_keys 同步关闭），面板仍在退场（收尾帧仍绘制）
        assert menu.popup_open is False
        assert menu._overlay.panels == ()
        assert panel.is_closing is True
        assert host.contains(panel) is True

        # 退场中途：绘制期 pose 为淡出 + 缩放（zoom-big-fast），绝不提前出层。
        # pump 的 TRANSIENT 阶段会先推进一个微小 delta，因此以绘制时刻的 pose 为准。
        _advance(win, 1)
        context = runner.pump_frame()
        pose = panel._presence.pose
        assert 0.0 < pose.opacity < 1.0
        assert panel.ENTER_SCALE < pose.scale < 1.0
        opacity_calls = [c for c in context.calls if c["method"] == "set_opacity"]
        scale_calls = [c for c in context.calls if c["method"] == "scale"]
        assert opacity_calls and opacity_calls[-1]["opacity"] == pytest.approx(pose.opacity)
        assert scale_calls and scale_calls[-1]["sx"] == pytest.approx(pose.scale)

        # 收起动画结束 → 出层
        _advance_settle(win)
        assert host.contains(panel) is False
        assert getattr(panel, "_overlay_disposed", False) is True
        assert win.animation_manager.has_active_animations() is False

    def test_close_all_animates_each_cascade_panel(self, headless_runner):
        menu, win, runner, items = _make_menu(headless_runner)
        root = _open_popup_settled(menu, win, runner, items)
        # 悬停父项打开级联子面板并等待入场完成
        menu._on_panel_hover(root, items[1].children and items[1])
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not root
        runner.pump_frame()
        _advance_settle(win)
        assert sub._anim_tween.value == pytest.approx(1.0)

        menu._close_popup()

        assert menu._overlay.panels == ()
        assert root.is_closing is True
        assert sub.is_closing is True
        host = win.overlay_host
        assert host.contains(root) and host.contains(sub)

        _advance_settle(win)
        assert host.contains(root) is False
        assert host.contains(sub) is False

    def test_exit_frames_repaint_but_never_request_layout(self, headless_runner):
        menu, win, runner, items = _make_menu(headless_runner)
        panel = _open_popup_settled(menu, win, runner, items)

        layout_calls = []
        repaint_calls = []
        original_layout = win.request_layout_from
        original_repaint = win.request_repaint_from
        win.request_layout_from = lambda comp: layout_calls.append(comp)  # type: ignore[method-assign]
        win.request_repaint_from = lambda comp: repaint_calls.append(comp)  # type: ignore[method-assign]
        try:
            menu._close_popup()
            for _ in range(4):
                _advance(win, 1)
        finally:
            win.request_layout_from = original_layout  # type: ignore[method-assign]
            win.request_repaint_from = original_repaint  # type: ignore[method-assign]

        assert layout_calls == [], "动画帧不得 request_layout（AGENTS §8.7）"
        assert repaint_calls, "动画帧必须逐帧 request_repaint（AGENTS §8.5）"
        assert panel.is_closing is True

    def test_close_all_degrades_synchronously_when_motion_off(self, headless_runner):
        menu, win, runner, items = _make_menu(headless_runner)
        panel = _open_popup_settled(menu, win, runner, items)
        set_motion_tier("off")

        menu._close_popup()

        # 动效关闭：同步落终值 + 立即摘层，零动画帧
        assert panel.is_closing is False
        assert win.overlay_host.contains(panel) is False
        assert win.animation_manager.has_active_animations() is False

    def test_reopen_during_leave_has_no_ghost_panel(self, headless_runner):
        menu, win, runner, items = _make_menu(headless_runner)
        old_panel = _open_popup_settled(menu, win, runner, items)

        menu._close_popup()
        assert old_panel.is_closing is True
        # 退场途中重新打开同一父项：新根面板重建，旧面板在退场收尾后销毁
        menu._open_popup(items[1])
        runner.pump_frame()
        new_panel = menu._overlay.root_panel
        assert new_panel is not None and new_panel is not old_panel

        _advance_settle(win)
        runner.pump_frame()
        assert win.overlay_host.contains(old_panel) is False
        assert win.overlay_host.contains(new_panel) is True
        active = [c for c in win.overlay_host.active_overlay_components() if isinstance(c, type(new_panel))]
        assert active == [new_panel], "同一时刻只应残留当前根面板（无幽灵面板）"


# ==================== ContextMenu 复用同一路径 ====================


def _show_context_menu(window, runner, *, on_select=None, on_close=None, take_focus=True):
    callback = None
    if on_select is not None:
        callback = lambda info: on_select(info["key"])  # noqa: E731 - 展开 info 载荷
    handle = window.context_menu.show(
        [MenuItem("copy", "复制"), MenuItem("paste", "粘贴")],
        x=60,
        y=60,
        on_select=callback,
        on_close=on_close,
        take_focus=take_focus,
    )
    runner.pump_frame()
    _advance_settle(window)
    runner.pump_frame()
    menu = handle.component
    assert isinstance(menu, ContextMenu)
    assert menu.is_closing is False
    return handle, menu


class TestContextMenuOverallClose:
    def test_select_item_animates_then_hides(self, headless_runner):
        selected, closed = [], []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        handle, menu = _show_context_menu(
            window, runner, on_select=selected.append, on_close=lambda: closed.append(1)
        )

        px, py = menu.get_absolute_position()
        runner.click(int(px + 10), int(py + 10))

        assert selected == ["copy"]
        # 关闭动作立即生效（交互 / 焦点释放），但退场动画期间仍可见、on_close 未回调
        assert menu.is_closing is True
        assert menu.visible is True
        assert closed == []
        assert menu.find_component_at(0, 0) is None, "退场期间不可交互"

        _advance(window, 2)
        pose = menu._presence.pose
        assert 0.0 < pose.opacity < 1.0
        assert menu.ENTER_SCALE < pose.scale < 1.0

        _advance_settle(window)
        runner.pump_frame()
        assert menu.visible is False
        assert closed == [1], "关闭回调在退场收尾后恰好触发一次"
        assert menu._overlay.panels == ()
        assert menu.is_closing is False

    def test_escape_close_plays_exit_before_hiding(self, headless_runner):
        closed = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show_context_menu(window, runner, on_close=lambda: closed.append(1))

        runner.press_key(27)  # Escape

        assert menu.is_closing is True
        assert menu.visible is True
        assert closed == []
        _advance_settle(window)
        assert menu.visible is False
        assert closed == [1]

    def test_outside_click_close_plays_exit(self, headless_runner):
        window = Window(title="T", width=400, height=300, child=Button(text="B"))
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show_context_menu(window, runner)

        runner.click(5, 5)  # 按钮 / 空白区（菜单矩形外）
        assert menu.is_closing is True
        _advance_settle(window)
        assert menu.visible is False

    def test_focus_released_immediately_while_animating(self, headless_runner):
        button = Button(text="B")
        window = Window(title="T", width=400, height=300, child=button)
        runner = headless_runner(window)
        runner.pump_frame()
        button.request_focus()
        _handle, menu = _show_context_menu(window, runner)
        assert window.focus_manager.get_focused() is menu

        runner.press_key(27)  # Escape

        # 退场动画进行中焦点已归还（不出现「可见但键盘失效」的中间态）
        assert menu.is_closing is True
        assert window.focus_manager.get_focused() is button

    def test_close_degrades_synchronously_when_motion_off(self, headless_runner):
        closed = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show_context_menu(window, runner, on_close=lambda: closed.append(1))
        set_motion_tier("off")

        runner.press_key(27)  # Escape

        assert menu.visible is False
        assert menu.is_closing is False
        assert closed == [1]
        assert window.animation_manager.has_active_animations() is False

    def test_keyboard_close_during_animating_is_idempotent(self, headless_runner):
        closed = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show_context_menu(window, runner, on_close=lambda: closed.append(1))

        runner.press_key(27)
        runner.press_key(27)  # 退场途中再次 Esc：幂等，不重复回调
        assert menu.is_closing is True
        _advance_settle(window)
        assert closed == [1]

    def test_wheel_close_uses_same_exit_path(self, headless_runner):
        window = Window(title="T", width=400, height=300, child=Button(text="B"))
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show_context_menu(window, runner)

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 5, 5, wheel_delta=-120)

        assert menu.is_closing is True
        _advance_settle(window)
        assert menu.visible is False


# ==================== 分层渲染：退场稳定帧只脏菜单条目层 ====================


class TestMenuPanelExitLayeredFrames:
    def test_menu_popup_close_frames_only_repaint_entry_layer(self, layered_window):
        items = _menu_items()
        menu = Menu(items=items, mode=MenuMode.HORIZONTAL)
        win, runner, renderer = layered_window(child=menu, width=320, height=400)
        runner.pump_frame()

        menu._open_popup(items[1])
        runner.pump_frame()  # 建层 / 布局：允许整窗帧
        _advance_settle(win)
        runner.pump_frame()
        panel = menu._overlay.root_panel
        assert win._needs_layout is False

        renderer.reset_recording()
        menu._close_popup()
        # 首帧：菜单栏高亮 / 结构状态变化标脏 BASE_LAYER（一次性，非逐动画帧义务）；
        # 稳定退场帧只允许菜单条目层。
        _pump(win, runner, frames=1)
        renderer.reset_recording()
        _pump(win, runner, frames=3)

        assert renderer.frames, "退场帧应产生绘制"
        assert all(BASE_LAYER not in frame for frame in renderer.frames), (
            "退场动画稳定帧只应重绘菜单条目层，不得牵连 BASE_LAYER"
        )
        assert any(frame == [panel] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False

    def test_context_menu_close_frames_only_repaint_entry_layer(self, layered_window):
        win, runner, renderer = layered_window(width=400, height=300)
        runner.pump_frame()
        _handle, menu = _show_context_menu(win, runner)
        assert win._needs_layout is False

        renderer.reset_recording()
        runner.press_key(27)  # Escape：走统一的逐面板退场路径
        _pump(win, runner, frames=4)

        assert renderer.frames
        assert all(BASE_LAYER not in frame for frame in renderer.frames)
        assert any(frame == [menu] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False
