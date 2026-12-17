from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Modal, Window
from tiny_gui.ui.display.icons import ExclamationCircle
from tiny_gui.ui.enums import ModalType
from tiny_gui.ui.feedback._type_style import icon_for_type


class TestModal:
    def test_confirm_and_warning_share_antd_icon(self):
        """antd Modal.method 默认图标：confirm 与 warning 同为感叹号圆形。"""
        assert icon_for_type(ModalType.CONFIRM) is ExclamationCircle
        assert icon_for_type(ModalType.WARNING) is ExclamationCircle

    def test_default(self):
        d = Modal()
        assert d.title == ""
        assert d.visible is False

    def test_with_title(self):
        d = Modal(title="确认操作")
        assert d.title == "确认操作"

    def test_with_content(self):
        d = Modal(title="提示", content="确认继续吗？")
        assert d.content == "确认继续吗？"

    def test_dialog_type(self):
        d = Modal(title="提示", type="confirm")
        assert d.type == ModalType.CONFIRM

    def test_show(self):
        d = Modal(title="测试")
        d.show()
        assert d.visible is True

    def test_close(self):
        d = Modal(title="测试")
        d.show()
        d.hide()
        assert d.visible is False

    def test_close_button_hover_and_metrics(self):
        from tiny_gui.ui._metrics import modal_metrics, resolve_component_tokens

        metrics = modal_metrics()
        assert (metrics["close_size"], metrics["close_box_size"]) == (16, 32)
        d = Modal(title="测试", content="内容")
        button = d._close_button
        assert button is not None
        assert button.get_preferred_size() == (32, 32)
        assert button.size == 16

        tokens = resolve_component_tokens("Modal")
        assert button.effective_color == tokens["close"]
        assert button.effective_hover_color == tokens["close_hover"]
        assert button.effective_active_color == tokens["close_pressed"]
        assert button.hover_background == tokens["close_bg"]
        assert button.active_background == tokens["close_bg_active"]
        button._hovered = True
        assert button._resolve_visual() == (tokens["close_bg"], tokens["close_hover"])
        button._pressed = True
        assert button._resolve_visual() == (tokens["close_bg_active"], tokens["close_pressed"])
        button._hovered = False
        button._pressed = False
        assert button._resolve_visual() == (None, tokens["close"])

    def test_no_footer_has_no_content_gap(self):
        with_footer = Modal(title="t", content="c")
        assert with_footer._modal_body._children[3].preferred_height == 12
        without_footer = Modal(title="t", content="c", footer=None)
        assert len(without_footer._modal_body._children) == 3

    def test_layout(self):
        d = Modal(title="测试", content="内容")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_modal_painted_once_when_registered_in_overlay(self, headless_runner):
        """回归（O4.1 单组件）：Modal 自身是 modal 层条目，内容只绘制一次。"""
        win = Window(title="t", width=400, height=300)
        dialog = Modal(title="提示", content="内容")
        win.add_child(dialog)

        runner = headless_runner(win)
        runner.pump_frame()
        dialog.show()
        runner.pump_frame()

        # 固定动画为完成态，消除帧间进度抖动对绘制断言的影响
        dialog._anim_ctrl.stop()
        dialog._anim_ctrl._elapsed = dialog._anim_ctrl._duration
        dialog.request_repaint()

        ctx = runner.pump_frame()
        assert dialog in list(win.overlays)
        assert ctx.texts().count("提示") == 1

    def test_mask_is_translucent_not_opaque_black(self, headless_runner):
        """回归：mask.a 已是 0-255，不能再乘 255（否则遮罩变不透明黑）。"""
        from types import SimpleNamespace

        win = Window(title="mask", width=400, height=300)
        dialog = Modal(title="提示", content="内容")
        dialog.show()

        runner = headless_runner(win)
        runner.pump_frame()
        # 固定动画进度为完成态（1.0），只验证遮罩 alpha 公式
        dialog._anim_tween = SimpleNamespace(value=1.0)
        dialog.request_repaint()

        ctx = runner.pump_frame()
        mask_rects = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle"
            and call.get("fill") is not None
            and call["fill"].a > 0
            and call["rect"].width >= win.width
            and call["rect"].height >= win.height
        ]
        assert mask_rects, "Modal 应绘制全窗遮罩"
        expected_alpha = theme_manager.current_theme.bg_mask.a
        assert mask_rects[0]["fill"].a == expected_alpha
        assert mask_rects[0]["fill"].a < 255
