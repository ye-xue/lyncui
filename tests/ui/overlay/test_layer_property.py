"""``Component.layer`` 放置策略（O2.1）

- ``layer`` 未设置 → ``default_layer`` → ``None``（内联）；
- 显式 ``layer=None`` 强制内联（覆盖 ``default_layer``）；
- 已采用的浮层改 ``layer`` 时重新采用到新命名层；
- 无 ``layer`` 的普通组件行为零变化。
"""

from lyncui.ui import BoxConstraints, Component, Modal, Text, Window


class _Box(Component):
    def __init__(self, preferred=(40, 20), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return


class _DefaultLayerBox(_Box):
    default_layer = "tooltip"


def _make_window(headless_runner, content=None):
    win = Window(title="layer-prop", width=320, height=240, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestLayerResolution:
    def test_plain_component_defaults_to_inline(self):
        component = _Box()
        assert component.layer is None
        assert component.default_layer is None
        assert component.effective_layer is None

    def test_explicit_layer_wins(self):
        component = _Box(layer="popover")
        assert component.layer == "popover"
        assert component.effective_layer == "popover"

    def test_default_layer_used_when_not_set(self):
        component = _DefaultLayerBox()
        assert component.layer is None
        assert component.default_layer == "tooltip"
        assert component.effective_layer == "tooltip"

    def test_explicit_none_overrides_default_layer(self):
        component = _DefaultLayerBox(layer=None)
        assert component.layer is None
        assert component.effective_layer is None  # 强制内联

    def test_layer_setter_validates_type(self):
        component = _Box()
        try:
            component.layer = 3  # type: ignore[assignment]
        except TypeError:
            pass
        else:  # pragma: no cover
            raise AssertionError("layer 必须是字符串或 None")

    def test_layer_is_reactive_attr_compatible(self):
        # 构造器 kwargs 走 property setter（响应式包装），普通值直接生效
        component = _Box(layer="modal")
        assert component.layer == "modal"


class TestOverlayComponentLayer:
    def test_modal_effective_layer_via_legacy_name(self):
        assert Modal().effective_layer == "modal"

    def test_modal_explicit_inline(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal = Modal(layer=None, child=Text("inline"))
        win.add_child(modal)
        modal.show()
        runner.pump_frame()

        assert modal.effective_layer is None
        assert win.overlay_host.layer_for(modal) is None
        assert modal.visible is True

    def test_modal_layer_change_readopts(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal = Modal(child=Text("content"))
        win.add_child(modal)
        modal.show()
        runner.pump_frame()
        assert win.overlay_host.layer_for(modal).name == "modal"

        modal.layer = "popover"
        runner.pump_frame()

        layer = win.overlay_host.layer_for(modal)
        assert layer is not None and layer.name == "popover"
        assert win.overlay_host._get_entry(modal).layer_name == "popover"
        assert win.overlay_host._entry_count == 1
