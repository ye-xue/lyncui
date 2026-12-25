"""P0 回归：颜色参数统一接受 ColorLike（Color / hex / rgb / 元组）。

契约（AGENTS §6 / README）：
- 所有组件颜色参数在赋值时归一化为 ``Color``；
- ``effective_xxx`` 始终返回 ``Color``；
- 非法颜色在赋值时抛 ``ValueError``，不进入绘制期；
- 响应式 Signal 仍然可用（归一化在绑定解析后的静态值上执行）。
"""

from typing import Any, Callable, Optional

import pytest

from lyncui import create_signal
from lyncui.core import Color
from lyncui.ui import (
    Alert,
    Avatar,
    Badge,
    Button,
    Chart,
    Checkbox,
    CheckboxGroup,
    Container,
    Divider,
    DotLoading,
    Fullscreen,
    Icon,
    Image,
    ModalMask,
    Progress,
    Radio,
    RadioGroup,
    Rate,
    Select,
    SimpleLoading,
    Slider,
    Spin,
    Statistic,
    Svg,
    Switch,
    Table,
    Tabs,
    Tag,
    Text,
    TimelineItem,
    Tooltip,
)
from lyncui.ui.effects import Background, Border, Disabled, Shadow
from lyncui.ui.feedback import Console, ConsoleLine

_HEX = "#FF5500"
_RGB = "rgb(255, 85, 0)"
_RGBA = "rgba(255, 85, 0, 0.5)"
_TUPLE = (255, 85, 0)
_EXPECTED = Color(255, 85, 0, 255)
_EXPECTED_ALPHA = Color(255, 85, 0, 128)


def _table() -> Table:
    return Table(columns=[], data_source=[])


def _tabs() -> Tabs:
    return Tabs(items=[])


def _select() -> Select:
    return Select(options=[{"label": "A", "value": "a"}])


# (factory, 颜色属性名, 读取最终颜色的属性名或 None)
_COLOR_CASES = [
    (lambda: Badge(count=1), "color", "effective_color"),
    (lambda: Divider(), "color", None),
    (lambda: Progress(percent=10), "stroke_color", "effective_color"),
    (lambda: Progress(percent=10), "rail_color", "effective_track_color"),
    (lambda: Svg(svg=""), "color", "effective_color"),
    (lambda: Icon(text="x"), "color", "effective_color"),
    (lambda: Image(), "placeholder_color", "effective_placeholder_color"),
    (lambda: Chart(), "grid_color", "effective_grid_color"),
    (lambda: Chart(), "background_color", None),
    (_table, "background_color", None),
    (lambda: Checkbox(text="x"), "color", "effective_color"),
    (lambda: CheckboxGroup(children=[]), "color", None),
    (lambda: Radio(text="x", value="a"), "color", "effective_color"),
    (lambda: RadioGroup(children=[]), "color", None),
    (lambda: Rate(), "color", "effective_color"),
    (lambda: Rate(), "void_color", "effective_void_color"),
    (lambda: Slider(), "color", "effective_color"),
    (lambda: Switch(), "active_color", "effective_active_color"),
    (lambda: Switch(), "inactive_color", "effective_inactive_color"),
    (_select, "color", "effective_color"),
    (_tabs, "color", "effective_color"),
    (lambda: Alert(title="x"), "color", "effective_color"),
    (lambda: Tooltip(title="x"), "bg_color", "effective_color"),
    (lambda: Tooltip(title="x"), "text_color", "effective_text_color"),
    (lambda: Spin(), "color", "effective_color"),
    (lambda: SimpleLoading(), "color", "effective_color"),
    (lambda: DotLoading(), "color", "effective_color"),
    (lambda: ModalMask(child=None), "mask_color", "effective_mask_color"),
    (lambda: Fullscreen(child=None), "background_color", "effective_background_color"),
    (lambda: Container(), "bg_color", None),
    (lambda: Container(), "border_color", None),
    (lambda: Background(child=Text("x")), "background_color", None),
    (lambda: Background(child=Text("x")), "border_color", None),
    (lambda: Border(child=Text("x")), "border_color", None),
    (lambda: Shadow(child=Text("x")), "shadow_color", "effective_shadow_color"),
    (lambda: Disabled(child=Text("x")), "mask_color", "effective_mask_color"),
    (lambda: Console(), "bg_color", "effective_bg_color"),
    (lambda: Console(), "border_color", "effective_border_color"),
    (lambda: ConsoleLine("x"), "color", "effective_color"),
    (lambda: Button("x"), "color", None),
    (lambda: Tag("x"), "color", None),
    (lambda: Text("x"), "color", "effective_color"),
    (lambda: Avatar(text="x"), "color", "effective_color"),
    (lambda: Avatar(text="x"), "text_color", "effective_text_color"),
    (lambda: Statistic(title="x", value=1), "value_color", None),
    (lambda: TimelineItem("x"), "color", None),
]


@pytest.mark.parametrize("factory, attr, getter", _COLOR_CASES)
def test_color_params_normalize_to_color(factory: Callable[[], Any], attr: str, getter: Optional[str]):
    obj = factory()
    setattr(obj, attr, _HEX)
    stored = getattr(obj, attr)
    assert isinstance(stored, Color), f"{type(obj).__name__}.{attr} = {stored!r}"
    assert stored == _EXPECTED
    if getter is not None:
        effective = getattr(obj, getter)
        assert isinstance(effective, Color), f"{type(obj).__name__}.{getter} = {effective!r}"


@pytest.mark.parametrize(
    "literal, expected",
    [
        ("#f50", _EXPECTED),
        ("#FF5500", _EXPECTED),
        (_RGB, _EXPECTED),
        (_RGBA, _EXPECTED_ALPHA),
        (_TUPLE, _EXPECTED),
        ([255, 85, 0], _EXPECTED),
    ],
)
def test_color_literal_formats(literal: Any, expected: Color):
    container = Container(color=literal)
    assert container.bg_color == expected


@pytest.mark.parametrize("bad", ["not-a-color", 123, (1, 2), object()])
def test_invalid_color_rejected_at_assignment(bad: Any):
    with pytest.raises(ValueError):
        Rate(color=bad)
    rate = Rate()
    with pytest.raises(ValueError):
        rate.color = bad


def test_semantic_color_names_still_supported():
    assert Button("x", color="success").color is not None
    assert Tag("x", color="success").color is not None
    assert Text("x", color="danger").color == "danger"
    # 颜色字面量与语义名走同一入口
    assert Button("x", color=_RGB).effective_color == _EXPECTED
    assert Tag("x", color=_RGB).effective_color == _EXPECTED
    assert Text("x", color=_RGB).effective_color == _EXPECTED
    # RGB(A) 元组同样可用
    assert Button("x", color=_TUPLE).effective_color == _EXPECTED
    assert Tag("x", color=_TUPLE).effective_color == _EXPECTED
    assert Text("x", color=_TUPLE).effective_color == _EXPECTED
    assert TimelineItem("x", color=_TUPLE).color == _EXPECTED
    assert Statistic(title="x", value=1, value_color=_TUPLE).value_color == _EXPECTED


def test_reactive_color_signal_is_coerced():
    color, set_color = create_signal(_HEX)
    rate = Rate(color=color)
    assert rate.color == _EXPECTED
    set_color(_RGB)
    assert rate.color == _EXPECTED


def test_custom_color_setter_supports_signal():
    color, set_color = create_signal(_HEX)
    icon = Icon(text="x", color=color)
    assert icon.color == _EXPECTED
    set_color("#00FF00")
    assert icon.color == Color.from_hex("#00FF00")


def test_chart_colors_list_coerced():
    chart = Chart(colors=[_HEX, _RGB, _TUPLE])
    assert chart.colors == [_EXPECTED, _EXPECTED, _EXPECTED]
    chart.colors = ["#00FF00"]
    assert chart.colors == [Color.from_hex("#00FF00")]
