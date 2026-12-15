"""Loading 类组件（Spin / SimpleLoading / DotLoading）遮罩圆角继承测试。

回归：Spin 覆盖圆角子组件（如 Button）时遮罩四角是直角，与背景元素形状不一致；
遮罩圆角应继承被覆盖子组件的实际圆角（与 Effects.Disabled 同源）。
"""

import pytest

from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import theme_manager
from tiny_gui.ui.core import BoxConstraints, Component
from tiny_gui.ui.display.button import Button
from tiny_gui.ui.feedback.loading import Spin
from tiny_gui.ui.feedback.simple_loading import DotLoading, SimpleLoading


class _MockChild(Component):
    """无圆角属性的普通子组件（模拟基础内容）"""

    def __init__(self, w: float = 100.0, h: float = 40.0):
        super().__init__()
        self._pref = (w, h)

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(*self._pref)
        self.width, self.height = w, h
        return (w, h)

    def paint(self, context):
        pass


def _mask_calls(component):
    component.layout(BoxConstraints(0, 500, 0, 500))
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return [
        call
        for call in ctx.calls
        if call["method"] == "draw_rectangle" and call.get("fill") == component._mask_color()
    ]


@pytest.mark.parametrize("factory", [Spin, SimpleLoading, DotLoading])
class TestLoadingMaskRadius:
    def test_inherits_explicit_child_radius(self, factory):
        child = Button(text="提交", border_radius=10)
        overlay = factory(child=child, spinning=True)
        calls = _mask_calls(overlay)
        assert len(calls) == 1
        assert calls[0]["radius"] == 10.0

    def test_inherits_effective_radius_for_round_button(self, factory):
        child = Button(text="提交", shape="round")
        overlay = factory(child=child, spinning=True)
        calls = _mask_calls(overlay)
        assert len(calls) == 1
        assert calls[0]["radius"] == float(child.effective_border_radius)
        assert calls[0]["radius"] > 0

    def test_child_without_radius_falls_back_to_theme(self, factory):
        theme = theme_manager.current_theme
        overlay = factory(child=_MockChild(), spinning=True)
        calls = _mask_calls(overlay)
        assert len(calls) == 1
        assert calls[0]["radius"] == float(theme.border_radius)
