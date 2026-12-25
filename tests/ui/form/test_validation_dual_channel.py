"""Input / Select 校验态双通道回归（P1-B：审计 F-IN-04 / F-SEL-06）。

规范依据 GUIDE_design §3.2（error 态「不只靠红色」）与 §3.8（颜色不是唯一信息
通道）：error / warning 校验态必须同时提供「颜色 + 图标」两个通道；图标只占用
既有右侧槽位 / 绘制期叠加，不改变控件布局尺寸；``disabled`` 只禁交互、不覆盖
校验语义色（AGENTS §6）。
"""

from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Input, Select, Text, Window

_OPTIONS = [{"label": "选项一", "value": "a"}, {"label": "选项二", "value": "b"}]


def _mount(headless_runner, *children):
    """把组件挂到 headless Window 并完成首帧布局。"""
    win = Window(width=480, height=240, children=list(children))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _render(component):
    """用 headless 绘制上下文独立渲染组件（局部坐标）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _main_rect_call(ctx, component):
    """取组件自身布局矩形 (0, 0, w, h) 对应的 draw_rectangle 记录。"""
    return next(
        call
        for call in ctx.find_calls("draw_rectangle")
        if call["rect"].x == 0
        and call["rect"].y == 0
        and call["rect"].width == component.width
        and call["rect"].height == component.height
    )


def _colored_calls(ctx, color):
    """所有使用该颜色的绘制调用（fill / border / 文本 / 线条色）。"""
    matched = []
    for call in ctx.calls:
        for key in ("fill", "border", "color"):
            if call.get(key) == color:
                matched.append(call)
                break
    return matched


def _badge_calls(ctx, component, color):
    """校验图标专属绘制：排除控件主矩形（0,0,w,h）的边框/底色。"""
    calls = []
    for call in _colored_calls(ctx, color):
        rect = call.get("rect")
        if (
            rect is not None
            and rect.x == 0
            and rect.y == 0
            and rect.width == component.width
            and rect.height == component.height
        ):
            continue
        calls.append(call)
    return calls


def _has_small_rect(ctx, color):
    """图标圆环：比控件窄得多的矩形（排除主边框）。"""
    return any(
        call["method"] == "draw_rectangle"
        and call["rect"].width < 24
        and call["rect"].height < 24
        and call["border"] == color
        for call in ctx.calls
    )


def _fill_count(ctx, color):
    """图标感叹号：用语义色填充的小矩形数量。"""
    return sum(
        1
        for call in ctx.calls
        if call["method"] == "draw_rectangle" and call["fill"] == color and call["rect"].width < 24
    )


# ==================== Input ====================


class TestInputValidationDualChannel:
    def test_error_draws_color_and_icon(self, headless_runner):
        """status=error：边框语义色 + 圆环/感叹号图标（颜色通道 + 图形通道）。"""
        inp = Input(value="abc", status="error")
        _win, _runner = _mount(headless_runner, inp)
        theme = theme_manager.current_theme
        ctx = _render(inp)

        assert _main_rect_call(ctx, inp)["border"] == theme.error
        assert _has_small_rect(ctx, theme.error)
        assert _fill_count(ctx, theme.error) >= 2
        assert _badge_calls(ctx, inp, theme.error)

    def test_warning_draws_color_and_triangle_icon(self, headless_runner):
        """status=warning：边框语义色 + 三角环/感叹号图标（形状区别于 error）。"""
        inp = Input(value="abc", status="warning")
        _win, _runner = _mount(headless_runner, inp)
        theme = theme_manager.current_theme
        ctx = _render(inp)

        assert _main_rect_call(ctx, inp)["border"] == theme.warning
        polygons = [call for call in ctx.find_calls("draw_polygon") if call["border"] == theme.warning]
        assert polygons, "warning 态应绘制三角形图标（形状通道）"
        assert _fill_count(ctx, theme.warning) >= 2

    def test_no_icon_without_status(self, headless_runner):
        """status=None / 运行期清除状态：无任何校验色 / 图标绘制。"""
        inp = Input(value="abc")
        _win, _runner = _mount(headless_runner, inp)
        theme = theme_manager.current_theme
        ctx = _render(inp)

        assert _colored_calls(ctx, theme.error) == []
        assert _colored_calls(ctx, theme.warning) == []
        assert inp._status_icon_rect() is None

        # 运行期置位 → 清除：图标随状态出现 / 消失
        inp.status = "error"
        assert inp._status_icon_rect() is not None
        inp.status = None
        assert inp._status_icon_rect() is None
        assert _colored_calls(_render(inp), theme.error) == []

    def test_layout_size_unchanged_by_status(self, headless_runner):
        """关键约束：error / warning 图标只占既有槽位，控件布局尺寸不变。"""
        inp = Input(value="abc")
        _win, _runner = _mount(headless_runner, inp)
        constraints = BoxConstraints(0, 500, 0, 500)
        normal = inp.layout(constraints)

        inp.status = "error"
        error = inp.layout(constraints)
        assert error == normal

        inp.status = "warning"
        warning = inp.layout(constraints)
        assert warning == normal

        inp.status = None
        restored = inp.layout(constraints)
        assert restored == normal

    def test_status_icon_occupies_existing_right_slot(self, headless_runner):
        """图标占右侧既有槽位（文本可视区让位），不新增控件宽度。"""
        inp = Input(value="abc")
        _win, _runner = _mount(headless_runner, inp)
        constraints = BoxConstraints(0, 500, 0, 500)
        normal = inp.layout(constraints)
        text_right_normal = inp._text_right()

        inp.status = "error"
        error = inp.layout(constraints)
        assert error == normal
        assert any(kind == "status" for kind, _x, _w in inp._right_slots())
        assert inp._text_right() < text_right_normal
        # 图标几何完全落在控件布局矩形内（不依赖 paint_bounds 外扩）
        x, y, size = inp._status_icon_rect()
        assert 0 <= x and x + size <= inp.width
        assert 0 <= y and y + size <= inp.height

    def test_suffix_and_status_coexist_without_size_change(self, headless_runner):
        """用户 suffix 与校验图标共存时，仍只占既有右侧槽位。"""
        with_suffix = Input(value="abc", suffix=Text("元"))
        _win, _runner = _mount(headless_runner, with_suffix)
        constraints = BoxConstraints(0, 500, 0, 500)
        normal = with_suffix.layout(constraints)

        with_suffix.status = "error"
        error = with_suffix.layout(constraints)
        assert error == normal
        kinds = [kind for kind, _x, _w in with_suffix._right_slots()]
        assert "suffix" in kinds and "status" in kinds

    def test_empty_string_status_means_unset(self, headless_runner):
        """status="" 视为未设置：无边框语义色、无图标（运行期清除同样生效）。"""
        inp = Input(value="abc", status="")
        _win, _runner = _mount(headless_runner, inp)
        theme = theme_manager.current_theme
        assert inp.status is None
        ctx = _render(inp)
        assert _colored_calls(ctx, theme.error) == []
        assert _colored_calls(ctx, theme.warning) == []

        inp.status = "error"
        inp.status = ""
        assert inp.status is None
        assert inp._status_icon_rect() is None

    def test_disabled_error_keeps_semantic_color(self, headless_runner):
        """disabled 只禁交互、不覆盖校验语义色（AGENTS §6）。"""
        inp = Input(value="abc", disabled=True, status="error")
        _win, _runner = _mount(headless_runner, inp)
        theme = theme_manager.current_theme
        ctx = _render(inp)

        assert inp.enabled is False
        assert _main_rect_call(ctx, inp)["border"] == theme.error
        assert _has_small_rect(ctx, theme.error)

    def test_autosize_textarea_height_unchanged(self, headless_runner):
        """多行 auto_size：文本宽度变化会改行数 → 图标改绘制期叠加，高度不变。"""
        textarea = Input(type="textarea", auto_size=True, value="第一行\n第二行")
        _win, _runner = _mount(headless_runner, textarea)
        constraints = BoxConstraints(0, 300, 0, 500)
        normal = textarea.layout(constraints)
        assert textarea._status_slot_visible is False

        textarea.status = "error"
        error = textarea.layout(constraints)
        assert error == normal
        ctx = _render(textarea)
        theme = theme_manager.current_theme
        assert _badge_calls(ctx, textarea, theme.error)


# ==================== Select ====================


class TestSelectValidationDualChannel:
    def test_error_draws_color_and_icon(self, headless_runner):
        """status=error：触发器边框语义色 + 触发器内图标（颜色通道 + 图形通道）。"""
        select = Select(options=_OPTIONS, value="a", status="error")
        _win, _runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme
        ctx = _render(select)

        assert select._trigger is not None
        assert select._trigger.border_color == theme.error
        assert _has_small_rect(ctx, theme.error)
        assert _fill_count(ctx, theme.error) >= 2
        assert _badge_calls(ctx, select, theme.error)

    def test_warning_draws_color_and_triangle_icon(self, headless_runner):
        select = Select(options=_OPTIONS, value="a", status="warning")
        _win, _runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme
        ctx = _render(select)

        assert select._trigger.border_color == theme.warning
        polygons = [call for call in ctx.find_calls("draw_polygon") if call["border"] == theme.warning]
        assert polygons, "warning 态应绘制三角形图标（形状通道）"
        assert _fill_count(ctx, theme.warning) >= 2

    def test_no_icon_without_status(self, headless_runner):
        select = Select(options=_OPTIONS, value="a")
        _win, _runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme
        ctx = _render(select)

        assert _colored_calls(ctx, theme.error) == []
        assert _colored_calls(ctx, theme.warning) == []
        assert select._status_icon_rect() is None

    def test_layout_size_unchanged_by_status(self, headless_runner):
        """关键约束：图标只占触发器内部既有空间，Select / 触发器尺寸不变。"""
        select = Select(options=_OPTIONS, value="a")
        _win, _runner = _mount(headless_runner, select)
        constraints = BoxConstraints(0, 500, 0, 500)
        normal = select.layout(constraints)
        trigger = select._trigger
        trigger_normal = (trigger.width, trigger.height)

        select.status = "error"
        error = select.layout(constraints)
        assert error == normal
        assert (trigger.width, trigger.height) == trigger_normal

        select.status = "warning"
        assert select.layout(constraints) == normal
        select.status = None
        assert select.layout(constraints) == normal
        assert (trigger.width, trigger.height) == trigger_normal

    def test_status_slot_toggles_inside_trigger_without_rebuild(self, headless_runner):
        """图标槽位在触发器内原地显隐：不重建触发器、不改变外部尺寸。"""
        select = Select(options=_OPTIONS, value="a")
        _win, runner = _mount(headless_runner, select)
        trigger = select._trigger
        assert select._status_slot is not None and select._status_gap is not None
        assert select._status_slot.width == 0 and select._status_gap.width == 0

        select.status = "error"
        runner.pump_frame()
        assert select._trigger is trigger  # 原地同步，不重建触发器
        assert select._status_slot.width > 0
        assert select._status_gap.width > 0
        assert (trigger.width, trigger.height) == (select.width, select.effective_height)

        select.status = None
        runner.pump_frame()
        assert select._trigger is trigger
        assert select._status_slot.width == 0 and select._status_gap.width == 0

    def test_empty_string_status_means_unset(self, headless_runner):
        """status="" 视为未设置：无边框语义色、无图标（运行期清除同样生效）。"""
        select = Select(options=_OPTIONS, value="a", status="")
        _win, _runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme
        assert select.status is None
        ctx = _render(select)
        assert _colored_calls(ctx, theme.error) == []
        assert _colored_calls(ctx, theme.warning) == []

        select.status = "error"
        select.status = ""
        assert select.status is None
        assert select._status_icon_rect() is None

    def test_disabled_error_keeps_semantic_color(self, headless_runner):
        """disabled 只禁交互、不覆盖校验语义色（AGENTS §6）。"""
        select = Select(options=_OPTIONS, value="a", disabled=True, status="error")
        _win, _runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme
        ctx = _render(select)

        assert select.enabled is False
        assert select._trigger.border_color == theme.error
        assert _has_small_rect(ctx, theme.error)

    def test_open_dropdown_keeps_status_visual(self, headless_runner):
        """展开下拉不改变校验态：边框语义色与图标保持。"""
        select = Select(options=_OPTIONS, value="a", status="error")
        _win, runner = _mount(headless_runner, select)
        theme = theme_manager.current_theme

        select.open = True
        runner.pump_frame()
        assert select.dropdown_open is True
        ctx = _render(select)
        assert select._trigger.border_color == theme.error
        assert _badge_calls(ctx, select, theme.error)

        select.open = False
        runner.pump_frame()
        ctx = _render(select)
        assert select._trigger.border_color == theme.error
        assert _badge_calls(ctx, select, theme.error)
