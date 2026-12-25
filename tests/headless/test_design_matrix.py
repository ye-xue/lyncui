"""Headless 设计矩阵：组件 × 主题 × 状态（审计 §十一 验收矩阵的自动化替代）。

覆盖四主题（light / dark / light-compact / dark-compact）× 代表组件的
default / disabled / loading / empty / error 状态，以及交互组件的 hover / focus。
断言只到「布局完成 + 产生绘制调用 + 不抛异常」，不替代真机像素级视觉走查。

主题注册使用唯一名称，避免与其它测试模块的 light/dark 注册冲突；每个用例结束
恢复原主题（``restore_theme`` 自动 fixture）。
"""

import itertools
from dataclasses import dataclass
from typing import Callable, Dict, List

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    Alert,
    Avatar,
    Badge,
    Button,
    Card,
    Chart,
    Checkbox,
    Console,
    Divider,
    Empty,
    Input,
    Menu,
    MenuItem,
    Pagination,
    Progress,
    Radio,
    Rate,
    Segmented,
    Select,
    Slider,
    Statistic,
    StepItem,
    Steps,
    Switch,
    Table,
    TableColumn,
    Tag,
    Text,
    Window,
)

_THEME_SEEDS: Dict[str, Dict[str, bool]] = {
    "light": {},
    "dark": {"is_dark": True},
    "light-compact": {"compact": True},
    "dark-compact": {"is_dark": True, "compact": True},
}

_seq = itertools.count()


@pytest.fixture(scope="module")
def matrix_themes() -> Dict[str, str]:
    """注册四套矩阵主题，返回 theme_key → 注册名。"""
    names: Dict[str, str] = {}
    for key, kwargs in _THEME_SEEDS.items():
        name = f"_design_matrix_{key}_{next(_seq)}"
        theme_manager.register(Theme(SeedTokens(name=name, **kwargs)))
        names[key] = name
    return names


@pytest.fixture(autouse=True)
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


@dataclass(frozen=True)
class _Case:
    id: str
    factory: Callable[[], object]


def _columns() -> List[TableColumn]:
    return [TableColumn(data_index="name", title="名称", width=120)]


def _rows() -> List[dict]:
    return [{"key": "1", "name": "张三"}, {"key": "2", "name": "李四"}]


def _table(**kwargs) -> Table:
    return Table(columns=_columns(), data_source=_rows(), **kwargs)


def _console() -> Console:
    console = Console()
    console.write("hello")
    console.write("warning", type="warning")
    return console


_CASES: List[_Case] = [
    _Case("Text", lambda: Text("文本")),
    _Case("Button/default", lambda: Button(text="确定")),
    _Case("Button/disabled", lambda: Button(text="确定", disabled=True)),
    _Case("Button/loading", lambda: Button(text="确定", loading=True)),
    _Case("Tag/closable", lambda: Tag(text="标签", closable=True)),
    _Case("Badge/count", lambda: Badge(count=5)),
    _Case("Avatar/text", lambda: Avatar(text="U")),
    _Case("Card/default", lambda: Card(title="卡片", child=Text("内容"))),
    _Case("Card/loading", lambda: Card(title="卡片", loading=True)),
    _Case("Progress/line", lambda: Progress(percent=50)),
    _Case("Progress/circle", lambda: Progress(percent=50, type="circle")),
    _Case("Statistic", lambda: Statistic(title="总计", value=126560)),
    _Case("Statistic/loading", lambda: Statistic(title="总计", value=126560, loading=True)),
    _Case("Divider", lambda: Divider(title="分组")),
    _Case("Empty", lambda: Empty()),
    _Case("Input/default", lambda: Input(placeholder="输入")),
    _Case("Input/error", lambda: Input(placeholder="输入", status="error")),
    _Case("Input/disabled", lambda: Input(placeholder="输入", disabled=True)),
    _Case(
        "Select/default",
        lambda: Select(options=[{"label": "A", "value": "a"}, {"label": "B", "value": "b"}]),
    ),
    _Case(
        "Select/disabled",
        lambda: Select(options=[{"label": "A", "value": "a"}], disabled=True),
    ),
    _Case("Checkbox/checked", lambda: Checkbox(text="勾选", checked=True)),
    _Case("Checkbox/disabled", lambda: Checkbox(text="勾选", disabled=True)),
    _Case("Radio/checked", lambda: Radio(text="单选", checked=True)),
    _Case("Switch/checked", lambda: Switch(checked=True)),
    _Case("Slider", lambda: Slider(value=40)),
    _Case("Rate", lambda: Rate(value=3)),
    _Case("Segmented", lambda: Segmented(options=["A", "B"], value="A")),
    _Case("Alert/info", lambda: Alert(title="提示信息", type="info")),
    _Case("Alert/error", lambda: Alert(title="加载失败", description="请重试", type="error")),
    _Case("Console/lines", _console),
    _Case("Table/default", _table),
    _Case("Table/empty", lambda: Table(columns=_columns(), data_source=[])),
    _Case("Table/loading", lambda: _table(loading=True)),
    _Case("Table/error", lambda: _table(error="加载失败")),
    _Case("Chart/default", lambda: Chart(type="bar", data=[3, 5, 8], labels=["A", "B", "C"])),
    _Case("Chart/empty", lambda: Chart(type="line", data=[])),
    _Case("Chart/loading", lambda: Chart(type="bar", data=[3, 5, 8], labels=["A", "B", "C"], loading=True)),
    _Case(
        "Chart/error",
        lambda: Chart(type="bar", data=[3, 5, 8], labels=["A", "B", "C"], error="加载失败"),
    ),
    _Case(
        "Steps",
        lambda: Steps(items=[StepItem(title="步骤1"), StepItem(title="步骤2")], current=1),
    ),
    _Case("Pagination", lambda: Pagination(total=100)),
    _Case(
        "Menu",
        lambda: Menu(items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")]),
    ),
]

_INTERACTIVE_FACTORIES: Dict[str, Callable[[], object]] = {
    "Button": lambda: Button(text="确定"),
    "Tag": lambda: Tag(text="标签", closable=True),
    "Input": lambda: Input(placeholder="输入"),
    "Select": lambda: Select(options=[{"label": "A", "value": "a"}, {"label": "B", "value": "b"}]),
    "Card": lambda: Card(title="卡片", child=Text("内容")),
    "Table": _table,
    "Menu": lambda: Menu(items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")]),
}


def _mount(headless_runner, component):
    window = Window(title="matrix", width=480, height=320, child=component)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return window, runner, ctx


def _assert_rendered(component, ctx, label: str) -> None:
    assert component.width > 0 and component.height > 0, f"{label} 未获得有效布局尺寸"
    draws = [call for call in ctx.calls if call["method"].startswith("draw_")]
    assert draws, f"{label} 未产生任何绘制调用"


def _hover(runner, component) -> None:
    component.update_absolute_position(force=True)
    x, y = component.get_absolute_position()
    runner.move_mouse(int(x + component.width / 2), int(y + component.height / 2))


@pytest.mark.parametrize("theme_key", list(_THEME_SEEDS))
@pytest.mark.parametrize("case", _CASES, ids=[case.id for case in _CASES])
def test_component_theme_state_matrix(case, theme_key, matrix_themes, headless_runner):
    """每个「组件状态 × 主题」组合都能完成布局与绘制（无异常、有输出）。"""
    theme_manager.set_theme(matrix_themes[theme_key])
    component = case.factory()
    _window, _runner, ctx = _mount(headless_runner, component)
    _assert_rendered(component, ctx, f"{case.id}/{theme_key}")


@pytest.mark.parametrize("theme_key", list(_THEME_SEEDS))
@pytest.mark.parametrize("interaction", ["hover", "focus"])
@pytest.mark.parametrize("name", sorted(_INTERACTIVE_FACTORIES))
def test_interaction_theme_matrix(name, interaction, theme_key, matrix_themes, headless_runner):
    """交互组件在 hover / focus 与四主题组合下仍可重绘。"""
    theme_manager.set_theme(matrix_themes[theme_key])
    component = _INTERACTIVE_FACTORIES[name]()
    window, runner, _ctx = _mount(headless_runner, component)
    if interaction == "hover":
        _hover(runner, component)
    else:
        window.focus_manager.request_focus(component)
    component.request_repaint()
    ctx = runner.pump_frame()
    _assert_rendered(component, ctx, f"{name}/{interaction}/{theme_key}")
