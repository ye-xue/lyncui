"""Console disabled 交互闸门测试（P1-B：disabled 只禁交互、保留静态展示）。

依据审计 docs/AUDIT_design_2026-11-30.md F-CON-04（``console.py`` disabled 未闸门
选择 / 复制 / 右键菜单）与 AGENTS §6：``disabled`` 只禁交互（文本选择、Ctrl+C、
右键菜单、拖动），不覆盖语义色——日志内容 / 级别色照常绘制（不灰化）。

覆盖：
- disabled 下鼠标按下 / 拖动不建立选择，也不抢焦点；
- disabled 下 Ctrl+C 不触发复制（即使存在残留选区）；
- disabled 下右键不弹上下文菜单；
- disabled 下程序化全选被忽略，运行期置 disabled 清理选区 / 高亮 / 光标；
- disabled 日志照常绘制且语义色不变；
- disabled 时鼠标光标保持 ARROW（不 HAND）。
"""

from lyncui.core.events import EventType
from lyncui.platform.headless import HeadlessRunner
from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import Window
from lyncui.ui.feedback.console import Console
from lyncui.ui.navigation.context_menu import ContextMenu

# ==================== 辅助 ====================


def _make_console():
    console = Console()
    console.write("hello console")
    console.danger("boom")
    console.success("ok")
    return console


def _mount(console, *, width=400, height=300):
    window = Window(title="console-disabled", width=width, height=height, child=console)
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return console, window, runner


def _manage_menu(window):
    for component in window.overlays:
        if isinstance(component, ContextMenu):
            return component
    return None


def _press_ctrl_c(runner):
    """Ctrl+C（key_code 67 = 'C'）。"""
    runner.press_key(67, ctrl=True)


def _text_colors(ctx):
    return [call["color"] for call in ctx.calls if call["method"] == "draw_text"]


# ==================== 选择闸门 ====================


def test_disabled_mouse_press_and_drag_do_not_select(headless_runner):
    console = _make_console()
    console, window, runner = _mount(console)
    console.disabled = True

    runner.dispatch_mouse(EventType.MOUSE_DOWN, 20, 12)
    assert console.selection_start == -1
    assert console.selection_end == -1
    assert console._is_dragging is False
    assert window.focus_manager.get_focused() is not console

    runner.dispatch_mouse(EventType.MOUSE_MOVE, 200, 12)
    runner.dispatch_mouse(EventType.MOUSE_UP, 200, 12)
    assert console.has_selection() is False
    assert console.selection_end == -1


def test_enabled_mouse_drag_selects_text(headless_runner):
    """启用时行为不变：按下 + 拖动 + 释放建立选区并请求焦点。"""
    console = _make_console()
    console, window, runner = _mount(console)

    runner.dispatch_mouse(EventType.MOUSE_DOWN, 20, 12)
    assert console._is_dragging is True
    assert console.selection_start != -1
    assert window.focus_manager.get_focused() is console

    runner.dispatch_mouse(EventType.MOUSE_MOVE, 200, 12)
    runner.dispatch_mouse(EventType.MOUSE_UP, 200, 12)
    assert console.has_selection() is True


def test_disabled_programmatic_select_all_is_ignored(headless_runner):
    console = _make_console()
    console, window, runner = _mount(console)
    console.disabled = True

    console._select_all()
    assert console.has_selection() is False


# ==================== 复制闸门 ====================


def test_disabled_ctrl_c_does_not_copy(headless_runner, monkeypatch):
    console = _make_console()
    console, window, runner = _mount(console)
    console.disabled = True
    # 直接构造残留选区，确保「不复制」来自键盘闸门而非无选区
    flat_len = len(console._get_flat_text())
    console.selection_start = 0
    console.selection_end = flat_len
    assert console.has_selection() is True

    copied = []
    monkeypatch.setattr(console, "_copy_to_clipboard", lambda: copied.append(1))
    window.focus_manager.request_focus(console)
    _press_ctrl_c(runner)
    assert copied == []


def test_enabled_ctrl_c_copies_selection(headless_runner, monkeypatch):
    """启用时行为不变：Ctrl+C 走复制路径。"""
    console = _make_console()
    console, window, runner = _mount(console)

    copied = []
    monkeypatch.setattr(console, "_copy_to_clipboard", lambda: copied.append(1))
    window.focus_manager.request_focus(console)
    console._select_all()
    assert console.has_selection() is True

    _press_ctrl_c(runner)
    assert copied == [1]


# ==================== 右键菜单闸门 ====================


def test_disabled_context_menu_not_shown(headless_runner):
    console = _make_console()
    console, window, runner = _mount(console)
    console.disabled = True

    runner.dispatch_mouse(EventType.CONTEXT_MENU, 80, 30, button="right")
    runner.pump_frame()
    assert _manage_menu(window) is None
    assert not window.overlays


def test_enabled_context_menu_shown(headless_runner):
    """启用时行为不变：右键弹出复制 / 全选菜单。"""
    console = _make_console()
    console, window, runner = _mount(console)

    runner.dispatch_mouse(EventType.CONTEXT_MENU, 80, 30, button="right")
    menu = _manage_menu(window)
    assert menu is not None
    assert [item.key for item in menu.items if item.key] == ["copy", "select_all"]


# ==================== 运行期禁用清理 / 渲染 ====================


def test_runtime_disable_clears_selection_and_highlight(headless_runner):
    console = _make_console()
    console, window, runner = _mount(console)
    console._select_all()
    assert console.has_selection() is True

    enabled_ctx = runner.pump_frame()
    selection_color = theme_manager.current_theme.text_selection_bg
    assert any(
        call["method"] == "draw_rectangle" and call["fill"] == selection_color
        for call in enabled_ctx.calls
    )

    console.disabled = True
    assert console.has_selection() is False
    assert console._is_dragging is False

    # 即使绕过 setter 直接残留选区，disabled 渲染也不得绘制选择高亮
    console.selection_start = 0
    console.selection_end = len(console._get_flat_text())
    disabled_ctx = runner.pump_frame()
    assert not any(
        call["method"] == "draw_rectangle" and call["fill"] == selection_color
        for call in disabled_ctx.calls
    )


def test_disabled_logs_still_render_with_semantic_colors(headless_runner):
    """disabled 只禁交互：日志内容与级别色照常绘制，不被灰化。"""
    console = _make_console()
    console, window, runner = _mount(console)
    enabled_ctx = runner.pump_frame()
    enabled_texts = enabled_ctx.texts()
    enabled_colors = _text_colors(enabled_ctx)

    console.disabled = True
    disabled_ctx = runner.pump_frame()

    assert disabled_ctx.texts() == enabled_texts
    assert _text_colors(disabled_ctx) == enabled_colors
    assert "hello console" in disabled_ctx.texts()
    assert "boom" in disabled_ctx.texts()
    # 级别色仍取主题语义 token（danger → error、success → success），未被灰化
    assert theme_manager.current_theme.error in enabled_colors
    assert theme_manager.current_theme.success in enabled_colors


def test_disabled_cursor_stays_arrow(headless_runner):
    console = _make_console()
    console, window, runner = _mount(console)

    runner.headless_window.set_cursor(CursorType.HAND)
    console.disabled = True
    runner.move_mouse(120, 60)
    assert runner.headless_window.cursor == CursorType.ARROW
    assert runner.headless_window.cursor != CursorType.HAND
