"""Dialog / Modal 遮罩基座 characterization（B3）

先记录抽取 ``_modal_surface`` 前的行为基线：

- 遮罩 alpha 随动画进度缩放（Dialog 用主题 bg_mask；Modal 的 mask_opacity 为显式覆盖，None 用颜色自带 alpha）；
- 面板居中（含窗口 resize 重新居中）；
- 遮罩点击消费 / 关闭配置（Dialog 内联模式不处理）；
- ``find_component_at``：面板外返回自身（遮罩）、面板内下沉到子组件；
- ``hit_test`` 行为（Modal 可见即 True，Dialog 恒 False）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Modal, ModalMask
from lyncui.ui.core import Component

pytestmark = pytest.mark.characterization


class _Fixed(Component):
    def __init__(self, width: float = 100.0, height: float = 50.0, **kwargs):
        super().__init__(**kwargs)
        self._fixed_width = width
        self._fixed_height = height

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(self._fixed_width, self._fixed_height)
        return (self.width, self.height)

    def render(self, context):
        return


class _Mouse:
    def __init__(self, x: float, y: float):
        self.x, self.y = x, y


class _Event:
    def __init__(self, x: float, y: float):
        self.mouse = _Mouse(x, y)
        self.local_x, self.local_y = x, y
        self.stopped = False

    @property
    def is_handled(self):
        return False

    def prevent_default(self):
        pass

    def stop_propagation(self):
        self.stopped = True


def _mask_alpha(ctx, width: float, height: float) -> int:
    for call in ctx.draw_rectangle.call_args_list:
        rect = call.args[0]
        fill = call.kwargs.get("fill_color")
        if (
            rect.x == 0
            and rect.y == 0
            and abs(rect.width - width) < 1e-6
            and abs(rect.height - height) < 1e-6
            and fill is not None
            and fill.a > 0
        ):
            return int(fill.a)
    raise AssertionError("未找到遮罩绘制")


class TestMaskAlpha:
    def test_dialog_mask_scales_with_animation_progress(self):
        dialog = Modal(title="t", content="c")
        dialog.show()
        dialog.width, dialog.height = 400, 300
        bg_mask = theme_manager.current_theme.bg_mask

        for progress in (0.25, 0.5, 1.0):
            dialog._anim_tween = SimpleNamespace(value=progress)
            ctx = MagicMock()
            dialog.render(ctx)
            assert _mask_alpha(ctx, 400, 300) == int(bg_mask.a * progress)

    def test_modal_default_mask_scales_with_animation_progress(self):
        modal = ModalMask(child=_Fixed())
        modal.show()
        modal.width, modal.height = 400, 300
        bg_mask = theme_manager.current_theme.bg_mask

        for progress in (0.25, 0.5, 1.0):
            modal._anim_tween = SimpleNamespace(value=progress)
            ctx = MagicMock()
            modal.render(ctx)
            assert _mask_alpha(ctx, 400, 300) == int(bg_mask.a * progress)

    def test_modal_custom_mask_uses_opacity_times_progress(self):
        modal = ModalMask(child=_Fixed(), mask_color=Color.from_rgb(0, 0, 0), mask_opacity=0.6)
        modal.show()
        modal.width, modal.height = 400, 300
        modal._anim_tween = SimpleNamespace(value=0.5)
        ctx = MagicMock()
        modal.render(ctx)
        assert _mask_alpha(ctx, 400, 300) == int(0.6 * 255 * 0.5)

    def test_modal_theme_mask_opacity_override(self):
        modal = ModalMask(child=_Fixed(), mask_opacity=0.2)
        modal.show()
        modal.width, modal.height = 400, 300
        modal._anim_tween = SimpleNamespace(value=1.0)
        ctx = MagicMock()
        modal.render(ctx)
        assert _mask_alpha(ctx, 400, 300) == int(0.2 * 255)

    def test_modal_custom_mask_without_opacity_uses_color_alpha(self):
        color = Color.from_rgb(0, 0, 0).with_alpha(100)
        modal = ModalMask(child=_Fixed(), mask_color=color)
        modal.show()
        modal.width, modal.height = 400, 300
        modal._anim_tween = SimpleNamespace(value=1.0)
        ctx = MagicMock()
        modal.render(ctx)
        assert _mask_alpha(ctx, 400, 300) == 100

    def test_modal_fades_child_with_progress(self):
        modal = ModalMask(child=_Fixed())
        modal.show()
        modal.width, modal.height = 400, 300
        modal._anim_tween = SimpleNamespace(value=0.5)
        ctx = MagicMock()
        modal.render(ctx)
        ctx.set_opacity.assert_called_once_with(0.5)


class TestCenteredPanel:
    def test_modal_centers_child_and_recenters_on_resize(self):
        child = _Fixed(100, 60)
        modal = ModalMask(child=child)
        modal.show()

        modal.layout(BoxConstraints.loose(400, 300))
        assert (modal.width, modal.height) == (400, 300)
        assert (child.offset_x, child.offset_y) == (150, 120)

        modal.layout(BoxConstraints.loose(600, 500))
        assert (child.offset_x, child.offset_y) == (250, 220)

    def test_dialog_centers_panel_and_recenters_on_resize(self):
        dialog = Modal(title="t", content="c")
        dialog.show()

        dialog.layout(BoxConstraints.loose(400, 300))
        container = dialog._modal_container
        assert (dialog.width, dialog.height) == (400, 300)
        assert abs(container.offset_x - (400 - container.width) / 2) < 1e-6
        assert abs(container.offset_y - (300 - container.height) / 2) < 1e-6

        dialog.layout(BoxConstraints.loose(600, 500))
        assert abs(container.offset_x - (600 - container.width) / 2) < 1e-6
        assert abs(container.offset_y - (500 - container.height) / 2) < 1e-6


class TestPanelHit:
    def test_modal_mask_returns_self_panel_returns_child(self):
        child = _Fixed(80, 40)
        modal = ModalMask(child=child)
        modal.show()  # 无窗口环境：直接可见
        modal.layout(BoxConstraints.loose(400, 300))

        assert modal.find_component_at(2, 2) is modal
        assert (
            modal.find_component_at(child.offset_x + 10, child.offset_y + 10) is child
        )

    def test_dialog_mask_returns_self_panel_returns_descendant(self):
        dialog = Modal(title="t", content="c")
        dialog.show()
        dialog.layout(BoxConstraints.loose(400, 300))
        container = dialog._modal_container

        assert dialog.find_component_at(2, 2) is dialog
        hit = dialog.find_component_at(
            container.offset_x + container.width / 2,
            container.offset_y + container.height / 2,
        )
        assert hit is not None and hit is not dialog

    def test_hit_test_semantics(self):
        modal = ModalMask()
        assert modal.hit_test(1, 1) is False
        modal.show()
        assert modal.hit_test(1, 1) is True

        dialog = Modal(title="t")
        assert dialog.hit_test(1, 1) is False
        dialog.hide()
        assert dialog.hit_test(1, 1) is False


class TestMaskPress:
    def test_modal_mask_press_consumes_and_honors_close_config(self):
        modal = ModalMask()
        modal.show()
        event = _Event(5, 5)
        modal._handle_mouse_down(event)
        assert event.stopped is True
        assert modal.visible is True

        closing = ModalMask(mask_closable=True)
        closing.show()
        event = _Event(5, 5)
        closing._handle_mouse_down(event)
        assert event.stopped is True
        assert closing.visible is False

        clicked = []
        callback_modal = ModalMask(mask_closable=True, on_mask_click=lambda event: clicked.append(1))
        callback_modal.show()
        callback_modal._handle_mouse_down(_Event(5, 5))
        assert clicked == [1]
        assert callback_modal.visible is True  # 回调接管关闭策略

    def test_modal_panel_press_is_not_consumed(self):
        child = _Fixed(80, 40)
        modal = ModalMask(child=child)
        modal.show()
        modal.layout(BoxConstraints.loose(400, 300))

        event = _Event(child.offset_x + 10, child.offset_y + 10)
        modal._handle_mouse_down(event)
        assert event.stopped is False

    def test_dialog_mask_press_consumes_and_honors_close_config(self):
        dialog = Modal(title="t", content="c")
        dialog.show()
        dialog.layout(BoxConstraints.loose(400, 300))
        event = _Event(2, 2)
        dialog._handle_mouse_down(event)
        assert event.stopped is True
        assert dialog.visible is True

        closing = Modal(title="t", content="c", mask_closable=True)
        closing.show()
        closing.layout(BoxConstraints.loose(400, 300))
        event = _Event(2, 2)
        closing._handle_mouse_down(event)
        assert event.stopped is True
        assert closing.visible is False

    def test_dialog_panel_press_is_not_consumed(self):
        dialog = Modal(title="t", content="c")
        dialog.show()
        dialog.layout(BoxConstraints.loose(400, 300))
        container = dialog._modal_container

        event = _Event(container.offset_x + 5, container.offset_y + 5)
        dialog._handle_mouse_down(event)
        assert event.stopped is False

    def test_inline_dialog_ignores_mask_press(self):
        dialog = Modal(layer=None, title="内联", content="内容")
        dialog.show()
        dialog.layout(BoxConstraints.loose(400, 300))

        event = _Event(2, 2)
        dialog._handle_mouse_down(event)
        assert event.stopped is False
