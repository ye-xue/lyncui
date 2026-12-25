"""导航 P2 几何 / 状态 / 主题回归（F-NAV-20 / 21 / 22 / 25，task-42）。

- **Steps（F-NAV-20）**：两位数步骤数字按实测文本宽度绘制（最小 ``number_size``
  占位，不裁剪）；图标槽 20 / 圆点直径 32 迁入 ``steps_metrics()``。
- **Steps（F-NAV-21）**：finished / active(process) / waiting 三态视觉 token 区分——
  finished 主色实心 + ✓、active 主色描边 + 主色数字（不填充）、waiting 中性
  ``fill_secondary`` / ``text_secondary``。
- **Breadcrumb（F-NAV-22）**：链接 ``text_secondary`` / 悬停 ``text`` / 末项 ``text`` /
  分隔符 ``text_tertiary``；行高走 ``line_height_sm`` 主题 token；长路径窄宽度折叠为
  ``...`` 省略提示（可点击展开），链接与省略项命中 ≥24（复用 ``_hit_area``）。
- **Tabs（F-NAV-25）**：整体 ``disabled`` 不显示手型光标；card 未激活底
  ``fill_tertiary``；line 模式不再逐标题绘制 ``bg_container`` 条带。

渲染断言统一用 ``HeadlessGraphicsContext``（直接 layout + paint / render 单组件）。
"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Breadcrumb, Container, Steps, Tabs, Text, Window
from lyncui.ui._hit_area import HIT_MIN_SIZE
from lyncui.ui._metrics import breadcrumb_metrics, steps_metrics
from lyncui.ui.navigation.breadcrumb import BreadcrumbItem
from lyncui.ui.navigation.steps import StepItem
from lyncui.ui.navigation.tabs import TabItem

# ==================== 通用辅助 ====================


def _render(component, width=700, height=160):
    """按宽松约束布局并绘制组件，返回 headless graphics context。"""
    ctx = HeadlessGraphicsContext()
    component.layout(BoxConstraints.loose(width, height))
    component.paint(ctx)
    return ctx


def _text_call(ctx, text):
    for call in ctx.calls:
        if call["method"] == "draw_text" and call["text"] == text:
            return call
    raise AssertionError(f"未绘制文本 {text!r}；实际绘制文本: {ctx.texts()}")


def _text_rect(ctx, text):
    return _text_call(ctx, text)["rect"]


def _text_color(ctx, text):
    return _text_call(ctx, text)["color"]


def _ellipse_calls(ctx):
    return [call for call in ctx.calls if call["method"] == "draw_ellipse"]


def _arc_calls(ctx):
    return [call for call in ctx.calls if call["method"] == "draw_arc"]


def _rect_fills(ctx):
    return [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]


def _iter_texts(component):
    for child in component.all_children:
        if isinstance(child, Text):
            yield child
        yield from _iter_texts(child)


def _steps(n=3, current=0, **kwargs):
    items = [StepItem(title=f"s{i}") for i in range(n)]
    return Steps(items=items, current=current, **kwargs)


def _breadcrumb(items=None, **kwargs):
    items = items or [
        BreadcrumbItem("Homepage", "/"),
        BreadcrumbItem("Users", "/users"),
        BreadcrumbItem("Detail"),
    ]
    return Breadcrumb(items=items, on_click=lambda item, event: None, **kwargs)


def _long_breadcrumb():
    return _breadcrumb(
        [
            BreadcrumbItem("Homepage", "/"),
            BreadcrumbItem("Users", "/users"),
            BreadcrumbItem("Settings", "/settings"),
            BreadcrumbItem("Profile", "/profile"),
            BreadcrumbItem("Detail"),
        ]
    )


def _tabs(**kwargs):
    return Tabs(
        items=[TabItem("a", "标签A"), TabItem("b", "标签B"), TabItem("c", "标签C")],
        **kwargs,
    )


# ==================== Steps F-NAV-20 几何 ====================


class TestStepsGeometry:
    def test_two_digit_step_number_is_not_clipped(self):
        """两位数数字按实测宽度绘制：宽度 > 单数字最小占位 8（不裁剪）。"""
        steps = _steps(n=12)
        ctx = _render(steps, 12 * 160, 120)

        one = _text_rect(ctx, "1")
        ten = _text_rect(ctx, "10")
        min_slot = float(steps_metrics()["number_size"])

        assert one.width == pytest.approx(min_slot)
        assert ten.width > one.width
        assert ten.width > min_slot
        # 两位数仍以步骤圆心居中（不偏移）
        step_w = steps.width / len(steps.items)
        assert ten.x + ten.width / 2 == pytest.approx(step_w * 9 + step_w / 2)

    def test_icon_slot_width_comes_from_metrics(self):
        metrics = steps_metrics()
        assert metrics["icon_slot"] == 20
        steps = Steps(
            items=[
                StepItem(title="a", icon="*"),
                StepItem(title="b"),
                StepItem(title="c"),
            ],
            current=1,
        )
        ctx = _render(steps, 480, 120)
        icon = _text_rect(ctx, "*")
        step_w = steps.width / len(steps.items)
        assert icon.width == pytest.approx(float(metrics["icon_slot"]))
        assert icon.x + icon.width / 2 == pytest.approx(step_w / 2)

    def test_circle_diameter_is_antd_32(self):
        """圆点 28 → 32（antd iconSize）；焦点 / 命中几何同源。"""
        assert steps_metrics()["circle_radius"] == 16
        steps = _steps()
        rect = steps._step_circle_rect(0)
        assert rect is not None
        assert (rect[2], rect[3]) == (32.0, 32.0)

        ctx = _render(steps, 480, 120)
        ellipses = _ellipse_calls(ctx)
        assert ellipses
        assert all(call["rect"].width == pytest.approx(32.0) for call in ellipses)
        assert all(call["rect"].height == pytest.approx(32.0) for call in ellipses)


# ==================== Steps F-NAV-21 三态视觉区分 ====================


class TestStepsStatusVisuals:
    """antd 6.7.2 Steps 默认 `variant="filled"`（es/steps/style/status.js:190-239）：
    三种状态都是**实心浅底 + 语义色内容**（浅底 = primaryBg / errorBg / fillTertiary），
    不再有描边圆环，完成态也不再是「主色实心 + 白勾」。"""

    def test_three_statuses_use_distinct_tokens(self):
        theme = theme_manager.current_theme
        steps = _steps(current=1)
        ctx = _render(steps, 480, 140)

        ellipses = _ellipse_calls(ctx)
        # 三种状态全部走实心填充（无描边弧线）
        assert _arc_calls(ctx) == []
        # finished（第 1 步）：colorPrimaryBg 浅底
        assert ellipses[0]["fill"] == theme.primary_bg
        # active（第 2 步）：同样是 colorPrimaryBg 浅底
        assert ellipses[1]["fill"] == theme.primary_bg
        # waiting（第 3 步）：colorFillTertiary
        assert ellipses[2]["fill"] == theme.fill_tertiary
        # 数字：active 主色 / waiting 次级文字 / finished 改画对勾（无数字）
        assert _text_color(ctx, "2") == theme.primary
        assert _text_color(ctx, "3") == theme.text_secondary
        assert all(call["text"] != "1" for call in ctx.calls if call["method"] == "draw_text")
        # 完成态对勾用 colorPrimary（与浅底同色系），不再用白色
        assert any(
            call["method"] == "draw_line" and call["color"] == theme.primary for call in ctx.calls
        )

    def test_finished_check_uses_primary_on_primary_bg_fill(self):
        theme = theme_manager.current_theme
        steps = _steps(current=1)
        ctx = _render(steps, 480, 140)
        finished_fill = _ellipse_calls(ctx)[0]["fill"]
        checks = [call for call in ctx.calls if call["method"] == "draw_line" and call["color"] == theme.primary]
        assert finished_fill == theme.primary_bg
        assert len(checks) >= 2  # 对勾两段（可能叠加连接线）

    def test_vertical_orientation_shares_status_visuals(self):
        theme = theme_manager.current_theme
        steps = Steps(
            items=[StepItem(title="s0"), StepItem(title="s1"), StepItem(title="s2")],
            current=1,
            orientation="vertical",
        )
        ctx = _render(steps, 300, 320)
        ellipses = _ellipse_calls(ctx)
        assert _arc_calls(ctx) == []
        assert ellipses[0]["fill"] == theme.primary_bg
        assert ellipses[1]["fill"] == theme.primary_bg
        assert ellipses[2]["fill"] == theme.fill_tertiary
        assert _text_color(ctx, "2") == theme.primary
        assert _text_color(ctx, "3") == theme.text_secondary


# ==================== Breadcrumb F-NAV-22 颜色 / 行高 ====================


class TestBreadcrumbColors:
    def test_link_last_and_separator_tokens(self):
        theme = theme_manager.current_theme
        crumb = _breadcrumb()
        crumb.layout(BoxConstraints(0, 800, 0, 60))
        by_text = {text.text: text for text in _iter_texts(crumb)}
        # antd Breadcrumb：链接 colorTextSecondary / 末项 colorText / 分隔符 colorTextTertiary
        assert by_text["Homepage"].effective_color == theme.text_secondary
        assert by_text["Detail"].effective_color == theme.text
        assert by_text["/"].effective_color == theme.text_tertiary

    def test_link_hover_switches_to_text_token(self):
        theme = theme_manager.current_theme
        crumb = _breadcrumb()
        crumb.layout(BoxConstraints(0, 800, 0, 60))
        link = crumb._links[0]
        assert link._label.effective_color == theme.text_secondary
        link._handle_mouse_enter()
        assert link._label.effective_color == theme.text
        link._handle_mouse_leave()
        assert link._label.effective_color == theme.text_secondary

    def test_hover_sets_hand_cursor(self, headless_runner):
        theme = theme_manager.current_theme
        crumb = _breadcrumb()
        window = Window(title="breadcrumb", width=640, height=120, children=[crumb])
        runner = headless_runner(window)
        try:
            runner.pump_frame()
            link = crumb._links[0]
            abs_x, abs_y = link.get_absolute_position()
            runner.move_mouse(int(abs_x + link.width / 2), int(abs_y + link.height / 2))
            runner.pump_frame()
            assert runner.headless_window.cursor == CursorType.HAND
            assert link._label.effective_color == theme.text
        finally:
            runner.teardown()


class TestBreadcrumbLineHeightToken:
    def test_line_height_reads_theme_token_in_layout(self):
        theme = theme_manager.current_theme
        metrics = breadcrumb_metrics()
        assert metrics["line_height"] == theme.line_height_sm
        crumb = _breadcrumb()
        crumb.layout(BoxConstraints(0, 800, 0, 60))
        assert crumb.height >= float(metrics["line_height"])
        assert crumb.get_preferred_size()[1] >= float(metrics["line_height"])


# ==================== Breadcrumb F-NAV-22 折叠省略 / 命中 ====================


class TestBreadcrumbFolding:
    def test_long_path_folds_to_ellipsis_when_narrow(self):
        crumb = _long_breadcrumb()
        crumb.layout(BoxConstraints(0, 120, 0, 40))
        assert crumb._folded is True

        ctx = HeadlessGraphicsContext()
        crumb.render(ctx)
        texts = ctx.texts()
        assert "..." in texts
        assert "Homepage" in texts
        # 中间项被折叠省略
        assert "Users" not in texts
        assert "Settings" not in texts

    def test_wide_path_stays_expanded(self):
        crumb = _long_breadcrumb()
        crumb.layout(BoxConstraints(0, 1000, 0, 40))
        assert crumb._folded is False
        ctx = HeadlessGraphicsContext()
        crumb.render(ctx)
        texts = ctx.texts()
        assert "Users" in texts
        assert "Settings" in texts
        assert "..." not in texts

    def test_ellipsis_click_expands_path(self, headless_runner):
        crumb = _long_breadcrumb()
        box = Container(child=crumb, width=120)
        window = Window(title="breadcrumb", width=640, height=120, children=[box])
        runner = headless_runner(window)
        try:
            runner.pump_frame()
            assert crumb._folded is True
            ellipsis = crumb._ellipsis_nodes[1]
            abs_x, abs_y = ellipsis.get_absolute_position()
            runner.click(
                int(abs_x + ellipsis.width / 2),
                int(abs_y + ellipsis.height / 2),
            )
            runner.pump_frame()
            assert crumb._expanded is True
            assert crumb._folded is False
            ctx = runner.pump_frame()
            assert "Settings" in ctx.texts()
        finally:
            runner.teardown()

    def test_link_and_ellipsis_hit_areas_at_least_24(self):
        crumb = _long_breadcrumb()
        crumb.layout(BoxConstraints(0, 120, 0, 40))
        link = crumb._links[0]
        ellipsis = crumb._ellipsis_nodes[1]

        assert link.height < HIT_MIN_SIZE
        hit = crumb.find_component_at(
            link.offset_x + link.width / 2,
            link.offset_y + link.height + 1,
        )
        assert hit is link

        assert ellipsis.height < HIT_MIN_SIZE
        hit = crumb.find_component_at(
            ellipsis.offset_x + ellipsis.width / 2,
            ellipsis.offset_y + ellipsis.height + 1,
        )
        assert hit is ellipsis


# ==================== Tabs F-NAV-25 光标 / 表面 ====================


class TestTabsDisabledCursor:
    def _hover_first_title(self, runner, tabs):
        runner.pump_frame()
        title = tabs._tab_titles[0]
        abs_x, abs_y = title.get_absolute_position()
        runner.move_mouse(int(abs_x + 4), int(abs_y + 4))
        runner.pump_frame()

    def test_enabled_tabs_show_hand_then_disabled_arrow(self, headless_runner):
        tabs = _tabs()
        window = Window(title="tabs", width=480, height=240, children=[tabs])
        runner = headless_runner(window)
        try:
            self._hover_first_title(runner, tabs)
            assert runner.headless_window.cursor == CursorType.HAND

            tabs.disabled = True
            runner.pump_frame()
            runner.move_mouse(int(tabs.x + 5), int(tabs.y + 5))
            runner.pump_frame()
            assert runner.headless_window.cursor == CursorType.ARROW
        finally:
            runner.teardown()

    def test_tabs_disabled_in_constructor_uses_arrow(self, headless_runner):
        tabs = _tabs(disabled=True)
        window = Window(title="tabs", width=480, height=240, children=[tabs])
        runner = headless_runner(window)
        try:
            self._hover_first_title(runner, tabs)
            assert runner.headless_window.cursor == CursorType.ARROW
            assert all(not title._hovered for title in tabs._tab_titles)
        finally:
            runner.teardown()


class TestTabsSurfaces:
    def test_inactive_card_uses_fill_quaternary(self):
        theme = theme_manager.current_theme
        tabs = _tabs(type="card", active_key="a")
        tabs.layout(BoxConstraints(0, 480, 0, 240))

        inactive = tabs._tab_titles[1]
        ctx = HeadlessGraphicsContext()
        inactive.render(ctx)
        fills = _rect_fills(ctx)
        # antd：cardBg = colorFillAlter（= fill_quaternary 2%）
        assert theme.fill_quaternary in fills
        assert theme.fill_secondary not in fills

        active = tabs._tab_titles[0]
        active_ctx = HeadlessGraphicsContext()
        active.render(active_ctx)
        assert theme.bg_container in _rect_fills(active_ctx)

    def test_line_mode_draws_no_title_background_strip(self):
        theme = theme_manager.current_theme
        tabs = _tabs()
        tabs.layout(BoxConstraints(0, 480, 0, 240))

        ctx = HeadlessGraphicsContext()
        tabs.render(ctx)
        assert theme.bg_container not in _rect_fills(ctx)
        # 指示条仍由 ink bar 绘制（line 外观保留）
        assert theme.primary in _rect_fills(ctx)
