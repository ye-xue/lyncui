from unittest.mock import MagicMock

from tiny_gui.ui import BoxConstraints, Drawer
from tiny_gui.ui.enums import DrawerPlacement


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class TestDrawer:
    def test_default(self):
        d = Drawer()
        assert d.visible is False
        assert d.placement == DrawerPlacement.RIGHT

    def test_direction(self):
        d = Drawer(placement="left")
        assert d.placement == DrawerPlacement.LEFT

    def test_with_title(self):
        d = Drawer(title="抽屉")
        assert d.title == "抽屉"

    def test_show(self):
        d = Drawer(title="测试")
        d.show()
        assert d.visible is True

    def test_close(self):
        d = Drawer(title="测试")
        d.show()
        d.hide()
        assert d.visible is False

    def test_layout(self):
        d = Drawer(title="测试")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_show_starts_slide_in_animation(self):
        root = _MockRoot()
        d = Drawer(title="测试", placement="right")
        d.parent = root
        d.show()
        assert d._anim_ctrl.is_running is True
        assert root.animation_manager.register.called
        assert d.visible is True

    def test_hide_without_window_snaps(self):
        d = Drawer(title="测试")
        d.show()
        d.hide()
        assert d.visible is False


class TestDrawerSizeAndHeader:
    def test_default_size(self):
        d = Drawer()
        assert d.size == "default"
        assert d.effective_size == 378

    def test_large_size(self):
        d = Drawer(size="large")
        assert d.effective_size == 736

    def test_custom_size(self):
        d = Drawer(size=520)
        assert d.size == 520.0
        assert d.effective_size == 520.0

    def test_invalid_size_rejected(self):
        import pytest

        with pytest.raises(ValueError):
            Drawer(size="huge")
        with pytest.raises(ValueError):
            Drawer(size=-1)

    def test_layout_uses_size_for_horizontal_drawer(self):
        d = Drawer(size="large", open=True)
        d.layout(BoxConstraints(0, 1000, 0, 800))
        assert d._panel_width == 736
        assert d._panel_height == 800

    def test_layout_uses_size_for_vertical_drawer(self):
        d = Drawer(size=300, placement="top", open=True)
        d.layout(BoxConstraints(0, 1000, 0, 800))
        assert d._panel_height == 300
        assert d._panel_width == 1000

    def test_closable_false_removes_close_hit(self):
        d = Drawer(closable=False, open=True)
        d.layout(BoxConstraints(0, 500, 0, 500))
        assert d._close_button_rect()  # 几何仍可计算
        d.closable = False
        assert d._hit_close(0, 0) is False

    def test_size_runtime_update(self):
        d = Drawer(open=True)
        d.layout(BoxConstraints(0, 1000, 0, 800))
        assert d._panel_width == 378
        d.size = "large"
        d.layout(BoxConstraints(0, 1000, 0, 800))
        assert d._panel_width == 736

    def test_antd_header_body_and_close_metrics(self):
        """antd：header 56、body 四边 24、close 24 盒 + gap 8。"""
        from tiny_gui.ui import Text
        from tiny_gui.ui._metrics import drawer_metrics

        metrics = drawer_metrics()
        assert metrics["header_height"] == 56
        assert metrics["padding_h"] == metrics["padding_v"] == 24
        assert metrics["close_size"] == 24
        assert metrics["close_gap"] == 8

        body = Text("BODY")
        d = Drawer(title="T", child=body, open=True)
        d.layout(BoxConstraints(0, 600, 0, 400))
        assert body.offset_y == metrics["header_height"] + metrics["padding_v"]
        assert d._close_button_rect()[2] == 24


class TestDrawerCloseButtonAndSlots:
    @staticmethod
    def _mount(headless_runner, drawer, width=600, height=400):
        from tiny_gui.ui import Window

        win = Window(title="drawer", width=width, height=height, child=drawer)
        runner = headless_runner(win)
        runner.pump_frame()
        return win, runner

    def test_close_button_click_hides(self, headless_runner):
        d = Drawer(title="设置", open=True)
        win, runner = self._mount(headless_runner, d)
        try:
            ax, ay = d.get_absolute_position()
            bx, by, size = d._close_button_rect()
            runner.click(int(ax + bx + size / 2), int(ay + by + size / 2))
            assert d._visible is False
        finally:
            runner.teardown()

    def test_close_button_pressed_active_then_release_hides(self, headless_runner):
        """antd 关闭件：按下进入 active 底（fill），释放同命中才关闭。"""
        from tiny_gui.core.events import EventType
        from tiny_gui.ui._metrics import resolve_component_tokens

        d = Drawer(title="设置", open=True)
        _win, runner = self._mount(headless_runner, d)
        try:
            ax, ay = d.get_absolute_position()
            bx, by, size = d._close_button_rect()
            x, y = int(ax + bx + size / 2), int(ay + by + size / 2)
            runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
            close = d._close_button
            assert close is not None
            assert close._pressed is True
            assert d._visible is True
            tokens = resolve_component_tokens("Drawer")
            assert tokens["close_bg"] != tokens["close_bg_active"]
            ctx = runner.pump_frame()
            active = [
                call
                for call in ctx.calls
                if call["method"] == "draw_rectangle"
                and call.get("fill") == tokens["close_bg_active"]
                and call["rect"].width == size
            ]
            assert active

            runner.dispatch_mouse(EventType.MOUSE_UP, x, y)
            assert close._pressed is False
            assert d._visible is False
        finally:
            runner.teardown()

    def test_close_button_release_outside_cancels(self, headless_runner):
        from tiny_gui.core.events import EventType

        d = Drawer(title="设置", open=True)
        _win, runner = self._mount(headless_runner, d)
        try:
            ax, ay = d.get_absolute_position()
            bx, by, size = d._close_button_rect()
            x, y = int(ax + bx + size / 2), int(ay + by + size / 2)
            runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
            close = d._close_button
            assert close is not None
            assert close._pressed is True
            runner.dispatch_mouse(EventType.MOUSE_UP, x - 100, y)
            assert close._pressed is False
            assert d._visible is True
        finally:
            runner.teardown()

    def test_extra_and_footer_rendered(self, headless_runner):
        from tiny_gui.ui import Text

        d = Drawer(
            title="设置",
            child=Text("BODY"),
            extra=Text("EXTRA"),
            footer=Text("FOOTER"),
            open=True,
        )
        win, runner = self._mount(headless_runner, d)
        try:
            ctx = runner.pump_frame()
            texts = ctx.texts()
            assert "设置" in texts
            assert "EXTRA" in texts
            assert "BODY" in texts
            assert "FOOTER" in texts
        finally:
            runner.teardown()

    def test_footer_reduces_content_height(self, headless_runner):
        from tiny_gui.ui import Text
        from tiny_gui.ui._metrics import drawer_metrics

        body = Text("BODY")
        d = Drawer(child=body, footer=Text("FOOTER"), open=True)
        win, runner = self._mount(headless_runner, d)
        try:
            metrics = drawer_metrics()
            without_footer = (
                d._panel_height - metrics["header_height"] - metrics["padding_v"] * 2
            )
            assert body.height <= without_footer
            assert d._footer_area_height() > 0
        finally:
            runner.teardown()
