"""P1 回归：ThemeScope 子树主题作用域。

覆盖：渲染 / 布局 / 挂载 / 事件回调读作用域主题、全局主题不受影响、
嵌套作用域、运行期换主题、按注册名引用、动态 add_child、浮层子树继承。
"""

from typing import Any, List

import pytest

from lyncui import create_signal
from lyncui.core import Color
from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import Button, Column, Overlay, Show, Text, ThemeScope, Window

BRAND_PRIMARY = "rgb(114, 46, 209)"


def _theme(name: str, primary: str = BRAND_PRIMARY) -> Theme:
    return Theme(SeedTokens(name=name, color_primary=primary))


class ThemeProbe(Text):
    """记录 mount / layout / render 时读到的主题名。"""

    def __init__(self, seen: List[Any], text: str = "probe", **kwargs):
        super().__init__(text=text, **kwargs)
        self._seen = seen

    def on_mount(self):
        super().on_mount()
        self._seen.append(("mount", theme_manager.current_theme.name))

    def layout(self, constraints):
        self._seen.append(("layout", theme_manager.current_theme.name))
        return super().layout(constraints)

    def render(self, context):
        self._seen.append(("render", theme_manager.current_theme.name))
        super().render(context)


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


@pytest.fixture
def run():
    runners = []

    def _make(window: Window) -> HeadlessRunner:
        runner = HeadlessRunner(window)
        runner.setup()
        runners.append(runner)
        return runner

    yield _make
    for runner in reversed(runners):
        runner.teardown()


def _fills(runner: HeadlessRunner) -> List[Color]:
    ctx = runner.pump_frame()
    return [call["fill"] for call in ctx.calls if call.get("fill") is not None]


def test_scope_render_uses_scoped_theme_and_leaves_global(run, restore_theme):
    brand = _theme("brand_render")
    global_btn = Button("G", type="primary")
    scoped_btn = Button("S", type="primary")
    root = Column(children=[global_btn, ThemeScope(theme=brand, child=lambda: scoped_btn)])

    runner = run(Window(title="scope", width=320, height=200, child=root))
    fills = _fills(runner)

    assert theme_manager.current_theme.primary in fills
    assert brand.primary in fills
    assert theme_manager.current_theme.name != brand.name


def test_scope_mount_layout_render_read_scoped_theme(run, restore_theme):
    brand = _theme("brand_lifecycle")
    seen: List[Any] = []
    scope = ThemeScope(theme=brand, child=lambda: ThemeProbe(seen))
    runner = run(Window(title="scope", width=200, height=100, child=scope))
    _fills(runner)

    assert ("mount", brand.name) in seen
    assert ("layout", brand.name) in seen
    assert ("render", brand.name) in seen
    assert all(name == brand.name for _, name in seen)


def test_scope_does_not_mutate_global_theme(run, restore_theme):
    brand = _theme("brand_global")
    global_name = theme_manager.current_theme.name
    scope = ThemeScope(theme=brand, child=lambda: Text("x"))
    run(Window(title="scope", width=200, height=100, child=scope))
    assert theme_manager.current_theme.name == global_name


def test_scope_builder_runs_in_scope(run, restore_theme):
    brand = _theme("brand_builder")
    seen: List[str] = []

    def build():
        seen.append(theme_manager.current_theme.name)
        return Text("x")

    scope = ThemeScope(theme=brand, child=build)
    run(Window(title="scope", width=200, height=100, child=scope))
    assert seen and seen[-1] == brand.name


def test_nested_scope_inner_wins(run, restore_theme):
    outer = _theme("outer_scope", "rgb(17, 34, 51)")
    inner = _theme("inner_scope", "rgb(68, 85, 102)")
    seen: List[Any] = []
    inner_scope = ThemeScope(theme=inner, child=lambda: ThemeProbe(seen, text="inner"))
    outer_scope = ThemeScope(
        theme=outer,
        child=lambda: Column(children=[ThemeProbe(seen, text="outer"), inner_scope]),
    )
    run(Window(title="scope", width=240, height=120, child=outer_scope))

    mount_names = [name for kind, name in seen if kind == "mount"]
    assert mount_names == [outer.name, inner.name]


def test_dynamic_add_child_inherits_scope(run, restore_theme):
    brand = _theme("brand_dynamic")
    seen: List[Any] = []
    scope = ThemeScope(theme=brand, child=lambda: Column(children=[]))
    run(Window(title="scope", width=200, height=100, child=scope))

    column = scope.children[0]
    assert isinstance(column, Column)
    column.add_child(ThemeProbe(seen))
    assert ("mount", brand.name) in seen


def test_event_handler_runs_in_scope(run, restore_theme):
    brand = _theme("brand_event")
    seen: List[str] = []
    button = Button("S", on_click=lambda event: seen.append(theme_manager.current_theme.name))
    scope = ThemeScope(theme=brand, child=lambda: button)
    runner = run(Window(title="scope", width=200, height=120, child=scope))
    runner.pump_frame()

    runner.click(20, 20)
    assert seen == [brand.name]


def test_global_theme_switch_keeps_scoped_theme(run, restore_theme):
    brand = _theme("brand_switch")
    global_btn = Button("G", type="primary")
    scoped_btn = Button("S", type="primary")
    root = Column(children=[global_btn, ThemeScope(theme=brand, child=lambda: scoped_btn)])
    runner = run(Window(title="scope", width=320, height=200, child=root))
    runner.pump_frame()

    theme_manager.set_theme("dark")
    dark_primary = theme_manager.current_theme.primary
    fills = _fills(runner)

    assert brand.primary in fills
    assert dark_primary in fills
    assert theme_manager.current_theme.name == "dark"

    theme_manager.set_theme("light")
    fills = _fills(runner)
    assert brand.primary in fills


def test_scope_accepts_registered_theme_name(run, restore_theme):
    brand = _theme("brand_named")
    theme_manager.register(brand)
    seen: List[Any] = []
    scope = ThemeScope(theme="brand_named", child=lambda: ThemeProbe(seen))
    run(Window(title="scope", width=200, height=100, child=scope))
    assert ("mount", "brand_named") in seen


def test_theme_setter_rebuilds_subtree(run, restore_theme):
    first = _theme("brand_a", "rgb(10, 20, 30)")
    second = _theme("brand_b", "rgb(40, 50, 60)")
    seen: List[Any] = []
    scope = ThemeScope(theme=first, child=lambda: ThemeProbe(seen))
    runner = run(Window(title="scope", width=200, height=100, child=scope))
    runner.pump_frame()

    seen.clear()
    scope.theme = second
    runner.pump_frame()
    assert ("mount", second.name) in seen
    assert all(name == second.name for _, name in seen)


def test_scope_child_none_hides(run, restore_theme):
    brand = _theme("brand_empty")
    scope = ThemeScope(theme=brand)
    scope.mount()
    assert scope.visible is False
    assert scope.children == []


def test_invalid_theme_rejected():
    with pytest.raises(TypeError):
        ThemeScope(theme=123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not registered"):
        ThemeScope(theme="missing-theme")


def test_overlay_subtree_inherits_scope(run, restore_theme):
    brand = _theme("brand_overlay")
    seen: List[Any] = []
    scope = ThemeScope(
        theme=brand,
        child=lambda: Overlay(child=ThemeProbe(seen), layer="modal"),
    )
    runner = run(Window(title="scope", width=240, height=160, child=scope))
    runner.pump_frame()
    assert ("mount", brand.name) in seen


class ThemeInitProbe(Text):
    """构造期读取主题：验证 Show / For 晚到 builder 也在作用域内。"""

    def __init__(self, seen: List[Any], **kwargs):
        super().__init__(text="probe", **kwargs)
        seen.append(("init", theme_manager.current_theme.name))


def test_show_late_rebuild_builder_runs_in_scope(run, restore_theme):
    brand = _theme("brand_show")
    visible, set_visible = create_signal(False)
    seen: List[Any] = []
    show = Show(when=visible, builder=lambda: ThemeInitProbe(seen))
    scope = ThemeScope(theme=brand, child=lambda: show)
    runner = run(Window(title="scope", width=200, height=100, child=scope))
    runner.pump_frame()
    assert seen == []

    set_visible(True)
    runner.pump_frame()
    assert ("init", brand.name) in seen
