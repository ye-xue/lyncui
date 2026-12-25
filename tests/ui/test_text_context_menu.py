"""Text / Input / Console 统一文本右键菜单测试。"""

from lyncui.core.events import EventType
from lyncui.ui import Column, Console, Input, Text, Window
from lyncui.ui.navigation.context_menu import ContextMenu


def _manage_menu(window):
    for component in window.overlays:
        if isinstance(component, ContextMenu):
            return component
    return None


def _open_menu(runner, window, component):
    ax, ay = component.get_absolute_position()
    x = int(ax + component.width / 2)
    y = int(ay + component.height / 2)
    runner.dispatch_mouse(EventType.CONTEXT_MENU, x, y, button="right")
    runner.pump_frame()
    menu = _manage_menu(window)
    assert menu is not None
    return menu


def _keys(menu):
    return [item.key for item in menu.items if item.key]


class TestTextContextMenu:
    def test_copy_and_select_all_keep_selection(self, headless_runner, monkeypatch):
        text = Text(text="hello world")
        window = Window(title="T", width=400, height=300, child=text)
        runner = headless_runner(window)
        runner.pump_frame()
        text._select_all()
        assert text.has_selection()

        copied = []
        monkeypatch.setattr(text, "_copy_to_clipboard", lambda: copied.append(1))
        menu = _open_menu(runner, window, text)

        assert _keys(menu) == ["copy", "select_all"]
        assert menu.items[0].disabled is False
        assert text.has_selection(), "菜单打开不应清空文本选区"

        px, py = menu.get_absolute_position()
        runner.click(int(px + 10), int(py + 10))

        assert copied == [1]
        # 整体关闭先播退场：确定性推进动画帧后菜单才落不可见
        for _ in range(20):
            window.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
            if not menu.visible:
                break
        assert menu.visible is False

    def test_copy_disabled_without_selection(self, headless_runner):
        text = Text(text="hello")
        window = Window(title="T", width=400, height=300, child=text)
        runner = headless_runner(window)
        runner.pump_frame()

        menu = _open_menu(runner, window, text)

        assert _keys(menu) == ["copy", "select_all"]
        assert menu.items[0].disabled is True
        assert menu.items[2].disabled is False


class TestTextContextMenuSelectionFocus:
    def test_right_click_other_text_clears_previous_selection(self, headless_runner):
        text_a = Text(text="aaaaaa")
        text_b = Text(text="bbbbbb")
        window = Window(title="T", width=400, height=300, child=Column(children=[text_a, text_b], spacing=10))
        runner = headless_runner(window)
        runner.pump_frame()

        # 模拟在 A 上左键拖拽选择：选区 + 焦点
        text_a._select_all()
        text_a.request_focus()
        assert text_a.has_selection()
        assert window.focus_manager.get_focused() is text_a

        _open_menu(runner, window, text_b)

        assert window.focus_manager.get_focused() is text_b
        assert not text_a.has_selection(), "右键其他文本应清空原文本选区"

    def test_right_click_same_text_keeps_selection(self, headless_runner):
        text = Text(text="hello world")
        window = Window(title="T", width=400, height=300, child=text)
        runner = headless_runner(window)
        runner.pump_frame()

        text._select_all()
        text.request_focus()
        assert text.has_selection()

        _open_menu(runner, window, text)

        assert window.focus_manager.get_focused() is text
        assert text.has_selection(), "右键同一已选中文本应保留选区"


class TestInputContextMenu:
    def test_editable_menu_has_full_commands(self, headless_runner):
        inp = Input(value="hello world")
        window = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(window)
        runner.pump_frame()
        inp._select_all()

        menu = _open_menu(runner, window, inp)

        assert _keys(menu) == ["cut", "copy", "paste", "select_all", "undo", "redo"]
        assert window.focus_manager.get_focused() is inp
        assert inp.has_selection()

    def test_readonly_disables_cut_and_paste(self, headless_runner):
        inp = Input(value="hello", read_only=True)
        window = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(window)
        runner.pump_frame()
        inp._select_all()

        menu = _open_menu(runner, window, inp)

        items = {item.key: item for item in menu.items if item.key}
        assert items["cut"].disabled is True
        assert items["paste"].disabled is True
        assert items["copy"].disabled is False


class TestConsoleContextMenu:
    def test_copy_and_select_all_available(self, headless_runner):
        console = Console()
        console.write("hello console")
        window = Window(title="T", width=400, height=300, child=console)
        runner = headless_runner(window)
        runner.pump_frame()
        console._select_all()

        menu = _open_menu(runner, window, console)

        assert _keys(menu) == ["copy", "select_all"]
        assert console.has_selection()
        assert menu.items[0].disabled is False
