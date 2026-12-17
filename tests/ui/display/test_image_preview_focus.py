"""Image / PreviewGroup 预览浮层焦点协议测试（F-DB-07）。

覆盖：
- 预览打开后焦点进入浮层内首个可聚焦控制件（Button）；
- 控制件可 Tab 到达、Enter / Space 等价点击（上一张 / 下一张 / 关闭）；
- 关闭（关闭按钮 / ESC）后焦点归还给打开前的组件；
- 多图预览 ←/→ 键盘切换。
"""

import base64
from typing import Iterator

from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Button, CloseButton, Column, Image, PreviewGroup, Text, Window
from tiny_gui.ui.display.image import _PreviewActionButton

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
ENTER_KEY = 13
ESC_KEY = 27
ARROW_LEFT_KEY = 37
ARROW_RIGHT_KEY = 39


def _mount(root, width=600, height=420):
    win = Window(title="t", width=width, height=height, children=[root])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _walk(component) -> Iterator[object]:
    yield component
    for child in list(component._children):
        yield from _walk(child)


def _find_control(root, key: str):
    for component in _walk(root):
        if (
            isinstance(component, (_PreviewActionButton, CloseButton))
            and component.key is not None
            and component.key.value == key
        ):
            return component
    return None


def _overlay_texts(mask):
    return [component.text for component in _walk(mask) if isinstance(component, Text)]


def _is_inside(component, root) -> bool:
    node = component
    while node is not None:
        if node is root:
            return True
        node = getattr(node, "parent", None)
    return False


def _open_preview_from_image(win, runner, content_btn, image):
    win.focus_manager.request_focus(content_btn)
    runner.click(
        int(image.x + image.width / 2), int(image.y + image.height / 2)
    )
    runner.pump_frame()
    assert len(win.overlays) == 1
    return win.overlays[-1]


def _focused_overlay_controls(win):
    return [
        component
        for component in win.focus_manager.focus_order()
            if isinstance(component, (_PreviewActionButton, CloseButton))
    ]


class TestImagePreviewFocus:
    def test_focus_enters_preview_on_open(self):
        content_btn = Button(text="content")
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(Column(children=[content_btn, image], spacing=4))
        try:
            mask = _open_preview_from_image(win, runner, content_btn, image)

            focused = win.focus_manager.get_focused()
            assert focused is not None
            assert _is_inside(focused, mask)
            assert isinstance(focused, (_PreviewActionButton, CloseButton))
        finally:
            runner.teardown()

    def test_close_button_keyboard_enter_closes_and_returns_focus(self):
        content_btn = Button(text="content")
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(Column(children=[content_btn, image], spacing=4))
        try:
            mask = _open_preview_from_image(win, runner, content_btn, image)
            close_btn = _find_control(mask, "preview-close")
            assert close_btn is not None
            assert close_btn in win.focus_manager.focus_order()

            win.focus_manager.request_focus(close_btn)
            runner.dispatch_key(EventType.KEY_DOWN, ENTER_KEY)
            runner.pump_frame()

            assert win.overlays == ()
            assert win.overlay_host.contains(mask) is False
            assert win.focus_manager.get_focused() is content_btn
        finally:
            runner.teardown()

    def test_escape_closes_and_returns_focus(self):
        content_btn = Button(text="content")
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(Column(children=[content_btn, image], spacing=4))
        try:
            mask = _open_preview_from_image(win, runner, content_btn, image)
            focused = win.focus_manager.get_focused()
            assert focused is not None and _is_inside(focused, mask)

            runner.dispatch_key(EventType.KEY_DOWN, ESC_KEY)
            runner.pump_frame()

            assert win.overlays == ()
            assert win.focus_manager.get_focused() is content_btn
        finally:
            runner.teardown()


class TestPreviewGroupKeyboard:
    def _open(self, headless_runner):
        content_btn = Button(text="content")
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        win = Window(
            title="t",
            width=600,
            height=420,
            children=[Column(children=[content_btn, group], spacing=4)],
        )
        runner = headless_runner(win)
        runner.pump_frame()

        win.focus_manager.request_focus(content_btn)
        group_x, group_y = group.get_absolute_position()
        runner.click(int(group_x + 20), int(group_y + 20))
        runner.pump_frame()
        assert len(win.overlays) == 1
        return win, runner, content_btn, win.overlays[-1]

    def test_preview_controls_in_focus_order(self, headless_runner):
        win, runner, content_btn, mask = self._open(headless_runner)
        controls = _focused_overlay_controls(win)
        # 首张的上一张禁用（antd disabled button 不进入 Tab 顺序）
        assert _find_control(mask, "preview-prev") not in controls
        assert _find_control(mask, "preview-next") in controls
        assert _find_control(mask, "preview-close") in controls

    def test_next_button_enter_switches_and_arrows_navigate(self, headless_runner):
        win, runner, content_btn, mask = self._open(headless_runner)
        assert _overlay_texts(mask) == ["1 / 2"]

        next_btn = _find_control(mask, "preview-next")
        prev_btn = _find_control(mask, "preview-prev")
        assert next_btn is not None and prev_btn is not None
        assert next_btn.enabled and not prev_btn.enabled

        win.focus_manager.request_focus(next_btn)
        runner.dispatch_key(EventType.KEY_DOWN, ENTER_KEY)
        runner.pump_frame()
        assert _overlay_texts(mask) == ["2 / 2"]
        assert not next_btn.enabled and prev_btn.enabled

        # ← 键经冒泡交给预览浮层：回到第一张
        runner.dispatch_key(EventType.KEY_DOWN, ARROW_LEFT_KEY)
        runner.pump_frame()
        assert _overlay_texts(mask) == ["1 / 2"]

        runner.dispatch_key(EventType.KEY_DOWN, ARROW_RIGHT_KEY)
        runner.pump_frame()
        assert _overlay_texts(mask) == ["2 / 2"]

        # 末张再 → / 首张再 ← 不循环（antd onActive 边界忽略）
        runner.dispatch_key(EventType.KEY_DOWN, ARROW_RIGHT_KEY)
        runner.pump_frame()
        assert _overlay_texts(mask) == ["2 / 2"]
        runner.dispatch_key(EventType.KEY_DOWN, ARROW_LEFT_KEY)
        runner.pump_frame()
        runner.dispatch_key(EventType.KEY_DOWN, ARROW_LEFT_KEY)
        runner.pump_frame()
        assert _overlay_texts(mask) == ["1 / 2"]

    def test_escape_closes_group_preview_and_returns_focus(self, headless_runner):
        win, runner, content_btn, mask = self._open(headless_runner)
        runner.dispatch_key(EventType.KEY_DOWN, ESC_KEY)
        runner.pump_frame()

        assert win.overlays == ()
        assert win.focus_manager.get_focused() is content_btn
