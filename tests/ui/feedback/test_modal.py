from unittest.mock import MagicMock

from lyncui.core.animation import AnimationFrame
from lyncui.ui import BoxConstraints, ModalMask, Text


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


class TestModal:
    def test_default(self):
        m = ModalMask()
        assert m.visible is False

    def test_with_child(self):
        child = Text(text="模态内容")
        m = ModalMask(child=child)
        assert len(m.children) > 0

    def test_show(self):
        m = ModalMask()
        m.show()
        assert m.visible is True

    def test_close(self):
        m = ModalMask()
        m.show()
        m.hide()
        assert m.visible is False

    def test_layout(self):
        m = ModalMask()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = m.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_show_starts_fade_in_animation(self):
        root = _MockRoot()
        m = ModalMask(mask_opacity=0.5)
        m.parent = root
        m.show()
        assert m._anim_ctrl.is_running is True
        assert root.animation_manager.register.called
        assert m.visible is True

    def test_hide_starts_fade_out_animation(self):
        root = _MockRoot()
        m = ModalMask()
        m.parent = root
        m.show()
        m.hide()
        assert m._anim_ctrl.is_animation_active() is True  # 淡出中仍视为可见
        assert m.visible is True
        # 无窗口环境时直接跳变隐藏
        m2 = ModalMask()
        m2.show()
        m2.hide()
        assert m2.visible is False

    def test_render_uses_interpolated_opacity(self):
        root = _MockRoot()
        m = ModalMask(mask_opacity=0.5, child=Text(text="内容"))
        m.parent = root
        m.show()
        m._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.125))
        progress = m._anim_tween.value
        assert 0 < progress < 1
        ctx = MagicMock()
        m.width, m.height = 500, 400
        m.render(ctx)
        ctx.set_opacity.assert_called_once_with(progress)

    def test_render_completed_full_opacity(self):
        m = ModalMask(mask_opacity=0.5, child=Text(text="内容"))
        m.show()
        ctx = MagicMock()
        m.width, m.height = 500, 400
        m.render(ctx)
        ctx.set_opacity.assert_not_called()
