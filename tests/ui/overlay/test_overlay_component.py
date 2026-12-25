"""``OverlayComponent`` 基类契约（O5.2 / B1）

- 显隐语义：``open`` / ``show`` / ``hide``（``close`` / ``toggle`` / ``is_open`` 已删除）；
- 放置身份只由 ``default_layer`` / 显式 ``layer=`` 决定（不再有类属性魔法）；
- 宿主驱动显隐走 ``_set_overlay_visible``（``_on_show`` / ``_on_hide`` 各一次）；
- 旧基类名 / 旧类属性已删除。
"""

import pytest

from lyncui.core import create_signal
from lyncui.ui import (
    BoxConstraints,
    Column,
    Container,
    Drawer,
    Fullscreen,
    Message,
    Modal,
    Notification,
    OverlayComponent,
    Window,
)


class _Panel(OverlayComponent):
    default_layer = "tooltip"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._visible = False  # 浮层默认隐藏，show() 才 adopt
        self.events = []
        self.width = 20
        self.height = 20

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(20, 20)
        return (self.width, self.height)

    def render(self, context):
        return

    def _on_show(self):
        self.events.append("show")

    def _on_hide(self):
        self.events.append("hide")


def _make_window(headless_runner, child=None):
    win = Window(title="overlay-component", width=300, height=200, child=child)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestLayerDeclaration:
    def test_default_layers_are_class_declared(self):
        assert OverlayComponent.default_layer is None
        assert Modal.default_layer == "modal"
        assert Message.default_layer == "message"
        assert Notification.default_layer == "notification"
        assert Fullscreen.default_layer == "fullscreen"
        assert Drawer.default_layer is None  # 内联内容

    def test_no_legacy_class_attribute(self):
        for cls in (OverlayComponent, Modal, Message, Notification, Fullscreen, Drawer):
            assert not hasattr(cls, "_overlay_layer_name")

    def test_legacy_base_import_fails(self):
        with pytest.raises(ImportError):
            from lyncui.ui.feedback._overlay_base import _OverlayComponentBase  # noqa: F401


class TestVisibilitySemantics:
    def test_show_hide_and_lazy_adoption(self, headless_runner):
        panel = _Panel()
        win, runner = _make_window(headless_runner, Column(children=[panel]))
        assert win.overlay_host.layer_for(panel) is None

        panel.show()
        runner.pump_frame()
        assert panel.visible is True
        assert win.overlay_host.layer_for(panel).name == "tooltip"
        assert panel.events == ["show"]

        panel.hide()
        runner.pump_frame()
        assert panel.visible is False
        assert panel.events == ["show", "hide"]

    def test_show_hide_idempotent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Panel()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        panel.show()  # 幂等：不重复触发 _on_show
        assert panel.events == ["show"]

        panel.hide()
        assert panel.visible is False
        panel.show()
        assert panel.visible is True

    def test_close_toggle_is_open_removed(self, headless_runner):
        panel = _Panel()
        _make_window(headless_runner, Column(children=[panel]))
        for name in ("close", "toggle", "is_open"):
            assert not hasattr(panel, name), f"OverlayComponent 不应再有 {name}"

    def test_message_close_renamed(self):
        from lyncui.ui import Message
        from lyncui.ui.services.message import MessageService

        # C1b：关闭消息是服务策略；视图不再提供 close_message
        assert hasattr(MessageService, "destroy")
        assert not hasattr(Message, "close_message")
        assert not hasattr(Message, "close")

    def test_open_property_declared_inline(self):
        panel = _Panel()  # 未挂载：只记录目标可见性
        assert panel.open is False
        panel.open = True
        assert panel.visible is True
        panel.open = False
        assert panel.visible is False

    def test_open_signal_drives_mounted_component(self, headless_runner):
        open_sig, set_open = create_signal(False)
        panel = _Panel()
        setattr(panel, "open", open_sig)
        win, runner = _make_window(headless_runner, Column(children=[panel]))
        assert panel.visible is False

        set_open(True)
        runner.pump_frame()
        assert panel.visible is True
        assert win.overlay_host.layer_for(panel) is not None

        set_open(False)
        runner.pump_frame()
        assert panel.visible is False


class TestHostDrivenVisibility:
    def test_host_show_uses_set_overlay_visible_once(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Panel()

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        assert panel.events == ["show"]

        win.overlay_host.release(panel)
        runner.pump_frame()
        assert panel.events == ["show", "hide"]
        assert panel.visible is False

        win.overlay_host.adopt(panel, layer="tooltip", show=True)
        runner.pump_frame()
        assert panel.events == ["show", "hide", "show"]

    def test_non_overlay_component_still_supported(self, headless_runner):
        win, runner = _make_window(headless_runner)
        plain = Container(width=20, height=20)

        win.show_overlay(plain, layer="popover")
        runner.pump_frame()
        assert plain.visible is True
        assert win.overlay_host.layer_for(plain).name == "popover"

        win.overlay_host.release(plain)
        runner.pump_frame()
        assert plain.visible is False
