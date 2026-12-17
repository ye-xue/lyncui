"""Button loading 态测试。"""

from tiny_gui import create_signal
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import BoxConstraints, Button, Row, Window


def _mount(button, width=320, height=120):
    win = Window(title="t", width=width, height=height, children=[button])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestButtonLoading:
    def test_loading_shows_spinner_and_blocks_click(self):
        clicks = []
        button = Button(text="提交", type="primary", loading=True, on_click=lambda e: clicks.append(True))
        _, runner = _mount(button)
        try:
            assert button.loading is True
            assert button._loading_icon is not None
            assert button._loading_icon.spinning is True
            x, y = button.get_absolute_position()
            runner.click(int(x + button.width / 2), int(y + button.height / 2))
            assert clicks == []
        finally:
            runner.teardown()

    def test_loading_off_restores_clicks(self):
        clicks = []
        button = Button(text="提交", loading=True, on_click=lambda e: clicks.append(True))
        _, runner = _mount(button)
        try:
            button.loading = False
            runner.pump_frame()
            assert button.loading is False
            assert button._loading_icon.spinning is False
            x, y = button.get_absolute_position()
            runner.click(int(x + button.width / 2), int(y + button.height / 2))
            assert clicks == [True]
        finally:
            runner.teardown()

    def test_shared_loading_restarts_reused_spinners(self, headless_runner):
        loading, set_loading = create_signal(False)
        clicks = []
        buttons = [
            Button(text=text, loading=loading, on_click=lambda event: clicks.append(event.current_target))
            for text in ("提交订单", "提交订单（失败）")
        ]
        win = Window(width=400, height=120, child=Row(children=buttons))
        runner = headless_runner(win)
        runner.pump_frame()
        icons = None

        for _ in range(3):
            set_loading(True)
            runner.pump_frame()
            current_icons = [button._loading_icon for button in buttons]
            if icons is None:
                icons = current_icons
            assert current_icons == icons
            assert all(icon.is_animation_active() for icon in icons)
            # 批次 1 新增：按钮 loading 图标 0.3s 入场过渡期间会短暂注册过渡 controller，
            # 推进至过渡结束后只剩 spinner 动画（“loading 时仅 spinner 常驻”语义不变）。
            for _ in range(30):
                if win.animation_manager.get_active_count() <= 2:
                    break
                win.animation_manager._process_frame(1 / 60)
            assert win.animation_manager.get_active_count() == 2
            before = [icon.animation_frame for icon in icons]
            win.animation_manager._process_frame(1 / 60)
            assert all(icon.animation_frame != frame for icon, frame in zip(icons, before))

            for button in buttons:
                x, y = button.get_absolute_position()
                runner.click(int(x + button.width / 2), int(y + button.height / 2))
            assert clicks == []

            set_loading(False)
            runner.pump_frame()
            assert all(not icon.is_animation_active() for icon in icons)
            assert win.animation_manager.get_active_count() == 0
            before = [icon.animation_frame for icon in icons]
            win.animation_manager._process_frame(1 / 60)
            assert [icon.animation_frame for icon in icons] == before

        set_loading(True)
        runner.teardown()
        assert all(not icon.is_animation_active() for icon in icons)
        assert win.animation_manager.get_active_count() == 0

    def test_width_stable_while_loading(self):
        button = Button(text="提交订单", loading=True)
        _, runner = _mount(button)
        try:
            first_width = button.width
            runner.pump_frame()
            runner.pump_frame()
            assert button.width == first_width
        finally:
            runner.teardown()

    def test_loading_does_not_change_disabled_source(self):
        button = Button(text="提交", loading=True)
        assert button.disabled is False
        assert button.enabled is True
        assert button._is_interaction_blocked() is True

    def test_loading_icon_only_uses_square_control_box(self):
        """loading 且无文字同样属于 icon-only：方形 controlHeight 盒，不额外留尾部间距。"""
        button = Button(text="", variant="text", loading=True)
        expected = button.effective_height
        assert button.get_preferred_size() == (expected, expected)
        button.layout(BoxConstraints.loose(400, 160))
        assert (button.width, button.height) == (expected, expected)
