"""P0-2: 布局约束闭合——任意组件 layout 返回值必须落在父约束内"""

import pytest

from lyncui.ui import (
    BoxConstraints,
    Button,
    Column,
    Component,
    Container,
    Divider,
    Row,
    SizedBox,
    Stack,
    Tag,
    Text,
)
from lyncui.ui.enums import DividerOrientation
from lyncui.ui.layouts.scrollbar import Scrollbar


def _make_components():
    return [
        Text(text="一段较长的测试文本"),
        Button(text="OK"),
        Tag(text="tag"),
        Divider(),
        Divider(orientation=DividerOrientation.VERTICAL, title="中"),
        SizedBox(width=400, height=300),
        SizedBox(width=400, height=300, child=Text(text="x")),
        Stack(children=[Text(text="x")]),
        Row(children=[Text(text="a"), Text(text="b")]),
        Column(children=[Text(text="a"), Text(text="b")]),
        Container(padding=4, child=Text(text="c")),
        Scrollbar(content_size=100, viewport_size=50, max_scroll=50),
    ]


_COMPONENTS = _make_components()
_IDS = [type(c).__name__ + str(i) for i, c in enumerate(_COMPONENTS)]

_CONSTRAINTS = [
    pytest.param(BoxConstraints(0, 200, 0, 150), id="loose-200x150"),
    pytest.param(BoxConstraints(50, 200, 40, 150), id="min-50x40"),
    pytest.param(BoxConstraints.tight(200, 150), id="tight-200x150"),
]


@pytest.mark.parametrize("constraints", _CONSTRAINTS)
@pytest.mark.parametrize("component", _COMPONENTS, ids=_IDS)
def test_layout_result_within_constraints(component, constraints):
    """任意组件在约束下返回值/自身尺寸都不越界"""
    w, h = component.layout(constraints)

    assert constraints.min_width <= w <= constraints.max_width, f"{type(component).__name__} width {w} 越界"
    assert constraints.min_height <= h <= constraints.max_height, f"{type(component).__name__} height {h} 越界"
    assert component.width == w
    assert component.height == h


class _ProbeChild(Component):
    """记录收到的子约束"""

    def __init__(self):
        super().__init__()
        self.received = None

    def layout(self, constraints):
        self.received = constraints
        w, h = constraints.constrain(10, 10)
        self.width = w
        self.height = h
        return (w, h)


def test_sized_box_child_constraints_clamped_to_parent():
    """SizedBox 固定尺寸超出父约束时，子组件收到的约束与父约束一致（tight 到 200x150）"""
    probe = _ProbeChild()
    sb = SizedBox(width=400, height=300, child=probe)
    sb.layout(BoxConstraints(0, 200, 0, 150))

    assert probe.received is not None
    assert probe.received.max_width <= 200
    assert probe.received.max_height <= 150
    assert probe.received.min_width == probe.received.max_width == 200
    assert probe.received.min_height == probe.received.max_height == 150


def test_sized_box_child_constraints_when_parent_tighter_than_child():
    """父约束比 SizedBox 尺寸更紧时，固定尺寸被 clamp 到父约束（tight 40x30）"""
    probe = _ProbeChild()
    sb = SizedBox(width=100, height=50, child=probe)
    sb.layout(BoxConstraints(0, 40, 0, 30))

    assert probe.received.min_width == probe.received.max_width == 40
    assert probe.received.min_height == probe.received.max_height == 30
