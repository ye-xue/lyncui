"""字重体系收口（P1-A）：内部强调统一 400 / 600，用户显式加粗才 700。

审计 §4.2 / §十 P1-A#4；§12.3 决策① 已确认：

- ``Text.strong`` 映射 600（内部强调）；
- 新增 ``Text.bold`` 映射 700（用户显式加粗，与 strong 同真时 bold 优先）；
- 组件内部强调（Avatar / Badge / Progress / Tabs / Steps / Pagination / Divider）
  不再产生 700，且字重不随主题切换变化、字号仍动态读主题 token。

字重规则：``700 if bold else (600 if strong else 400)``。
"""

import itertools
from unittest.mock import MagicMock

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    Avatar,
    Badge,
    BoxConstraints,
    Divider,
    Pagination,
    Progress,
    StepItem,
    Steps,
    TabItem,
    Tabs,
    Text,
)
from lyncui.ui.attributes import ReactiveAttr

#: 组件内部强调允许的字重集合（用户显式 bold 的 700 不在此列）
_INTERNAL_WEIGHTS = {400, 500, 600}

_seq = itertools.count()


def _ctx() -> MagicMock:
    """记录 draw_text 的 MagicMock context（measure_text 按字号估算）。"""
    ctx = MagicMock()
    ctx.measure_text.side_effect = lambda text, font: (len(str(text)) * font.size * 0.6, float(font.size))
    return ctx


def _fonts(ctx):
    """捕获本帧所有 draw_text 的 Font（text, rect, font, color 位置参数）。"""
    return [call.args[2] if len(call.args) > 2 else call.kwargs["font"] for call in ctx.draw_text.call_args_list]


def _font_of(ctx, text: str):
    """按绘制文本取 Font。"""
    for call in ctx.draw_text.call_args_list:
        if call.args and call.args[0] == text:
            return call.args[2]
    drawn = [call.args[0] for call in ctx.draw_text.call_args_list if call.args]
    raise AssertionError(f"未绘制文本 {text!r}；本帧绘制文本：{drawn}")


def _render(component, *, width: float = 480.0, height: float = 240.0):
    """独立布局 + 渲染（无窗口，走组件降级测量路径），返回捕获 context。"""
    component.layout(BoxConstraints(0, width, 0, height))
    ctx = _ctx()
    component.render(ctx)
    return ctx


def _render_text(text: Text) -> int:
    """渲染单行 Text 并返回其 Font 字重。"""
    ctx = _render(text)
    fonts = _fonts(ctx)
    assert len(fonts) == 1
    return fonts[0].weight


def _assert_no_user_bold(ctx, label: str):
    """组件内部强调不得出现 700。"""
    weights = {font.weight for font in _fonts(ctx)}
    assert weights <= _INTERNAL_WEIGHTS, f"{label} 内部出现 700：捕获字重 {sorted(weights)}"


class TestTextFontWeight:
    """Text 字重规则（strong=600 / bold=700 / bold 优先）。"""

    def test_default_is_regular_400(self):
        assert _render_text(Text(text="x")) == 400

    def test_strong_maps_to_600(self):
        assert _render_text(Text(text="x", strong=True)) == 600

    def test_bold_maps_to_700(self):
        assert _render_text(Text(text="x", bold=True)) == 700

    def test_bold_wins_over_strong(self):
        assert _render_text(Text(text="x", strong=True, bold=True)) == 700

    def test_bold_is_declarative_layout_attr(self):
        """bold 必须是 reactive_attr 声明式属性（不得手写 property）。"""
        descriptor = Text.__dict__["bold"]
        assert isinstance(descriptor, ReactiveAttr)
        assert descriptor._invalidates == "layout"

    def test_runtime_setter_updates_weight(self):
        t = Text(text="x")
        assert _render_text(t) == 400
        t.strong = True
        assert _render_text(t) == 600
        t.bold = True
        assert _render_text(t) == 700
        t.bold = False
        assert _render_text(t) == 600
        t.strong = False
        assert _render_text(t) == 400


class TestComponentInternalEmphasis:
    """组件内部强调统一 600，不得产生 700。"""

    def test_avatar_char_600(self):
        ctx = _render(Avatar(text="A"))
        assert _font_of(ctx, "A").weight == 600
        _assert_no_user_bold(ctx, "Avatar")

    def test_badge_count_400(self):
        # antd Badge textFontWeight = 'normal'(400)
        ctx = _render(Badge(count=5))
        assert _font_of(ctx, "5").weight == 400
        _assert_no_user_bold(ctx, "Badge")

    def test_progress_circle_info_600(self):
        ctx = _render(Progress(percent=50, type="circle"))
        assert _font_of(ctx, "50%").weight == 600
        _assert_no_user_bold(ctx, "Progress")

    def test_tabs_active_label_normal_weight(self):
        # antd：选中 tab 只改颜色（itemSelectedColor），不改字重
        tabs = Tabs(
            items=[TabItem("a", "标签A"), TabItem("b", "标签B")],
            active_key="a",
        )
        ctx = _render(tabs)
        assert _font_of(ctx, "标签A").weight == 400
        assert _font_of(ctx, "标签B").weight == 400
        _assert_no_user_bold(ctx, "Tabs")

    def test_steps_number_600(self):
        steps = Steps(
            items=[StepItem("步骤1", "描述1"), StepItem("步骤2", "描述2"), StepItem("步骤3", "描述3")],
            current=0,
        )
        ctx = _render(steps)
        assert _font_of(ctx, "1").weight == 600
        _assert_no_user_bold(ctx, "Steps")

    def test_pagination_active_pager_600(self):
        pagination = Pagination(total=100, current=2)
        ctx = _render(pagination)
        assert _font_of(ctx, "2").weight == 600
        assert _font_of(ctx, "1").weight == 400
        _assert_no_user_bold(ctx, "Pagination")

    def test_divider_title_500(self):
        # antd Divider -with-text fontWeight = 500
        ctx = _render(Divider(title="标题"))
        assert _font_of(ctx, "标题").weight == 500
        _assert_no_user_bold(ctx, "Divider")

    def test_divider_plain_title_400(self):
        ctx = _render(Divider(title="标题", plain=True))
        assert _font_of(ctx, "标题").weight == 400
        _assert_no_user_bold(ctx, "Divider(plain)")


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


def _register_theme(**seed_kwargs) -> str:
    name = f"_font_weight_theme_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    return name


def _text_font(t: Text):
    ctx = _render(t)
    fonts = _fonts(ctx)
    assert len(fonts) == 1
    return fonts[0]


class TestThemeDrivenWeight:
    """主题 / compact 下：字号动态跟随 token，字重保持 600 / 700。"""

    def test_text_strong_font_size_follows_seed(self, restore_theme):
        t = Text(text="x", strong=True)
        font = _text_font(t)
        assert font.size == theme_manager.current_theme.font_size_base
        assert font.weight == 600

        theme_manager.set_theme(_register_theme(font_size_base=18))
        font = _text_font(t)
        assert font.size == 18
        assert font.weight == 600

    def test_text_bold_under_compact(self, restore_theme):
        theme_manager.set_theme(_register_theme(compact=True))
        t = Text(text="x", bold=True)
        font = _text_font(t)
        compact = theme_manager.current_theme
        assert font.size == compact.font_size_base == 12
        assert font.weight == 700

    def test_steps_number_follows_compact(self, restore_theme):
        steps = Steps(items=[StepItem("步骤1", "描述1"), StepItem("步骤2", "描述2")], current=0)
        light_base = theme_manager.current_theme.font_size_base
        ctx = _render(steps)
        # antd `iconFontSize: fontSize`（14），随主题字号派生
        assert _font_of(ctx, "1").size == light_base
        assert _font_of(ctx, "1").weight == 600

        theme_manager.set_theme(_register_theme(compact=True))
        compact = theme_manager.current_theme
        ctx = _render(steps)
        assert _font_of(ctx, "1").size == compact.font_size_base
        assert _font_of(ctx, "1").weight == 600
        assert compact.font_size_base != light_base

    def test_divider_title_follows_compact(self, restore_theme):
        divider = Divider(title="标题")
        light_lg = theme_manager.current_theme.font_size_lg
        ctx = _render(divider)
        assert _font_of(ctx, "标题").size == light_lg
        assert _font_of(ctx, "标题").weight == 500

        theme_manager.set_theme(_register_theme(compact=True))
        compact = theme_manager.current_theme
        ctx = _render(divider)
        assert _font_of(ctx, "标题").size == compact.font_size_lg
        assert _font_of(ctx, "标题").weight == 500
