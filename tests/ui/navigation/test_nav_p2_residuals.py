"""P2 收尾 C：导航残余项回归（F-NAV-23 / F-NAV-24 / F-NAV-27 / F-NAV-28）。

Pagination：
- F-NAV-28：``total == 0`` 且无附属内容时整个组件不可见（布局 0×0，不绘制页码
  「1」与箭头）；显式配置 ``show_total`` / ``show_size_changer`` 时保留容器，
  但页码行仍不存在；
- F-NAV-24：禁用箭头用 ``theme.text_disabled``（antd textDisabled，非
  ``text_tertiary``）；组件级 ``disabled=True`` 时活跃页码保留 ``primary`` 语义色
  （AGENTS §6：disabled 只禁交互、不覆盖语义色），其余页码中性化；
- F-NAV-23：small 档字号已提升到 ``font_size_sm``（antd 最小正文 12），不再用
  ``font_size_xs``。

Steps：
- F-NAV-27：仅可点击（存在 ``on_change``）且未禁用的步骤 hover 时标题转
  ``primary`` 作为可见反馈；无回调 / 禁用不显示；hover 不改变布局尺寸。

渲染断言统一用 ``HeadlessGraphicsContext``（直接 layout + paint，不依赖真实窗口）。
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Pagination, Steps
from lyncui.ui.navigation.steps import StepItem


def _paint(component, width=700, height=140):
    """按宽松约束布局并绘制组件，返回记录用的 headless graphics context。"""
    ctx = HeadlessGraphicsContext()
    component.layout(BoxConstraints.loose(width, height))
    component.paint(ctx)
    return ctx


def _draw_calls(ctx):
    """所有实际绘制调用（排除 save / translate / restore 等状态调用）。"""
    return [call for call in ctx.calls if str(call["method"]).startswith("draw_")]


def _text_call(ctx, text):
    for call in ctx.calls:
        if call["method"] == "draw_text" and call["text"] == text:
            return call
    raise AssertionError(f"未绘制文本 {text!r}；实际绘制文本: {ctx.texts()}")


def _text_color(ctx, text):
    return _text_call(ctx, text)["color"]


def _text_weight(ctx, text):
    return _text_call(ctx, text)["font"].weight


def _arrow_color(component, key: str):
    """上一页 / 下一页矢量箭头的生效颜色（`paint_glyph_cached` 把颜色写回字形）。"""
    return component._glyph_cache._glyphs[("arrow", key)].color


def _mouse_move(component, x: float, y: float):
    event = MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x, y))
    event.target = component
    event.current_target = component
    return event


class TestPaginationEmpty:
    """F-NAV-28：total=0 的空数据语义。"""

    def test_total_zero_without_accessories_is_hidden(self):
        pagination = Pagination()
        assert pagination.get_preferred_size() == (0.0, 0.0)
        ctx = _paint(pagination)
        assert (pagination.width, pagination.height) == (0.0, 0.0)
        assert _draw_calls(ctx) == []
        assert ctx.texts() == []
        # 页码行几何也不存在（命中 / 焦点 / 键盘都不会响应）
        assert pagination._get_pager_rects() == []

    def test_total_zero_does_not_draw_page_one_or_arrows(self):
        ctx = _paint(Pagination(total=0, page_size=10))
        assert "1" not in ctx.texts()
        assert ctx.method_count("draw_text") == 0
        assert ctx.method_count("draw_path") == 0

    def test_simple_mode_alone_is_still_hidden_on_empty_data(self):
        """simple 只是页码行的布局变体，不是独立附属内容：空数据同样隐藏。

        （否则只能渲染误导性的「1 / 1」页码；show_total / 每页条数 / 跳页等真正的
        附属内容才保留容器。）
        """
        pagination = Pagination(total=0, simple=True)
        _paint(pagination)
        assert (pagination.width, pagination.height) == (0.0, 0.0)

    def test_show_total_keeps_container_without_pagers(self):
        pagination = Pagination(total=0, show_total=lambda total, rng: f"{total} items")
        ctx = _paint(pagination)
        assert pagination.width > 0
        assert pagination.height == pagination.effective_btn_size
        assert "0 items" in ctx.texts()
        # 只保留总数文本，不绘制页码 / 箭头 / 按钮边框
        assert "1" not in ctx.texts()
        assert ctx.method_count("draw_rectangle") == 0
        assert ctx.method_count("draw_path") == 0
        assert pagination._get_pager_rects() == []

    def test_show_size_changer_keeps_container_without_pagers(self):
        pagination = Pagination(total=0, show_size_changer=True)
        _paint(pagination)
        assert pagination._size_rect is not None
        # 无前导分页行 / 无总数文本：附属控件从 0 开始，宽度即控件宽度
        assert pagination._size_rect[0] == 0.0
        assert pagination.width == pagination._size_rect[2]
        assert pagination._get_pager_rects() == []

    def test_total_recovers_visibility_at_runtime(self):
        pagination = Pagination()
        _paint(pagination)
        assert (pagination.width, pagination.height) == (0.0, 0.0)

        pagination.total = 100
        ctx = _paint(pagination)
        assert pagination.width > 0
        assert pagination.height == pagination.effective_btn_size
        assert "1" in ctx.texts()
        assert len(pagination._get_pager_rects()) > 0


class TestPaginationDisabledColors:
    """F-NAV-24：禁用箭头用 textDisabled；组件 disabled 时活跃页码保留 primary。"""

    def test_disabled_arrows_use_text_disabled_token(self):
        theme = theme_manager.current_theme
        # 语义令牌本身要区分：textDisabled ≠ textTertiary（否则断言无意义）
        assert theme.text_disabled != theme.text_tertiary

        pagination = Pagination(total=100, page_size=10, current=2, disabled=True)
        _paint(pagination)
        assert _arrow_color(pagination, "prev") == theme.text_disabled
        assert _arrow_color(pagination, "next") == theme.text_disabled
        assert _arrow_color(pagination, "prev") != theme.text_tertiary

    def test_disabled_active_page_keeps_primary_semantic_color(self):
        theme = theme_manager.current_theme
        pagination = Pagination(total=100, page_size=10, current=2, disabled=True)
        ctx = _paint(pagination)

        # AGENTS §6：disabled 只禁交互、不覆盖语义色 → 活跃页码仍是 primary + 加粗
        assert _text_color(ctx, "2") == theme.primary
        assert _text_weight(ctx, "2") == 600
        # 其它页码 / 省略号中性化
        assert _text_color(ctx, "1") == theme.text_disabled
        assert _text_color(ctx, "3") == theme.text_disabled

    def test_enabled_active_page_still_primary(self):
        theme = theme_manager.current_theme
        pagination = Pagination(total=100, page_size=10, current=2)
        ctx = _paint(pagination)
        assert _text_color(ctx, "2") == theme.primary
        assert _text_color(ctx, "1") == theme.text

    def test_simple_disabled_label_keeps_primary_and_arrows_disabled_token(self):
        theme = theme_manager.current_theme
        pagination = Pagination(total=100, page_size=10, current=2, simple=True, disabled=True)
        ctx = _paint(pagination, width=400, height=80)

        # 简洁模式的中间文本即当前页指示：disabled 下仍保留 primary 语义色
        assert _text_color(ctx, "2 / 10") == theme.primary
        assert _arrow_color(pagination, "prev") == theme.text_disabled
        assert _arrow_color(pagination, "next") == theme.text_disabled


class TestPaginationSmallFont:
    """F-NAV-23 / antd：small 档字号 font_size_sm(12)，默认档 font_size_base(14)。"""

    def test_small_tier_font_uses_sm_token(self):
        theme = theme_manager.current_theme
        small = Pagination(total=100, size="small")
        medium = Pagination(total=100)
        assert small.effective_font_size == theme.font_size_sm
        assert medium.effective_font_size == theme.font_size_base
        # 旧实现退回 font_size_xs（10px）造成低于 antd 最小正文；回归护栏见下方不等式
        assert small.effective_font_size > theme.font_size_xs


def _steps(**kwargs):
    return Steps(items=[StepItem("one"), StepItem("two"), StepItem("three")], **kwargs)


class TestStepsHover:
    """F-NAV-27：仅可点击且未禁用的步骤 hover 时标题转 primary。"""

    def test_clickable_hover_turns_title_primary(self):
        theme = theme_manager.current_theme
        steps = _steps(on_change=lambda index: None)

        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.text

        steps._hovered_step = 1
        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.primary
        assert _text_color(ctx, "one") == theme.text
        assert _text_color(ctx, "three") == theme.text

    def test_hover_without_on_change_has_no_visual_feedback(self):
        theme = theme_manager.current_theme
        steps = _steps()
        steps._hovered_step = 1
        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.text

    def test_disabled_hover_has_no_visual_feedback(self):
        theme = theme_manager.current_theme
        steps = _steps(on_change=lambda index: None, disabled=True)
        steps._hovered_step = 1
        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.text

    def test_mouse_move_sets_hover_and_repaints_primary(self):
        theme = theme_manager.current_theme
        steps = _steps(on_change=lambda index: None)
        steps.layout(BoxConstraints.loose(600, 80))
        assert steps.width == 480.0  # 3 步 × 160

        # 第 2 步（局部 x ∈ [160, 320)）
        steps._handle_mouse_move(_mouse_move(steps, 240, 10))
        assert steps._hovered_step == 1
        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.primary

        # 移出步骤区（超过最后一步 → 无 hover）
        steps._handle_mouse_move(_mouse_move(steps, 520, 10))
        assert steps._hovered_step == -1
        ctx = _paint(steps, width=600, height=80)
        assert _text_color(ctx, "two") == theme.text

    def test_vertical_hover_turns_title_primary(self):
        theme = theme_manager.current_theme
        steps = Steps(
            items=[StepItem("one"), StepItem("two"), StepItem("three")],
            orientation="vertical",
            on_change=lambda index: None,
        )
        steps._hovered_step = 1
        ctx = _paint(steps, width=300, height=400)
        assert (steps.width, steps.height) == (200.0, 240.0)
        assert _text_color(ctx, "two") == theme.primary

    def test_hover_does_not_change_layout(self):
        steps = _steps(on_change=lambda index: None)
        steps.layout(BoxConstraints.loose(600, 80))
        width_before, height_before = steps.width, steps.height
        pref_before = steps.get_preferred_size()

        steps._hovered_step = 2
        _paint(steps, width=600, height=80)
        assert (steps.width, steps.height) == (width_before, height_before)
        assert steps.get_preferred_size() == pref_before
