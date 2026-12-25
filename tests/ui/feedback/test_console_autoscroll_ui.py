"""Console 表面圆角 + 自动滚动暂停可见状态（「跳到最新」按钮）回归。

覆盖 ``docs/AUDIT_design_2026-11-30.md``：

- F-CON-08：表面圆角取表面档 ``theme.border_radius_lg``（默认 8），不再用控件档
  ``theme.border_radius``（6）；显式 ``border_radius`` 仍然优先；
- F-CON-10：用户上滚暂停自动滚动时，右下角显示「跳到最新」轻量胶囊按钮
  （主题 token 配色、命中 ≥24、不改变 Console 布局与选择语义）；点击后滚到底部
  并恢复自动滚动，暂停 / 恢复以按钮显隐作为可见反馈。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.theme import theme_manager
from lyncui.ui import Window
from lyncui.ui._hit_area import HIT_MIN_SIZE
from lyncui.ui.feedback.console import Console
from tests.ui._focus_ring_helpers import ring_calls

#: 「跳到最新」按钮文案（与 Console 内部常量一致）
JUMP_LABEL = "跳到最新"


# ==================== 辅助 ====================


def _mount(headless_runner, console, *, width: int = 420, height: int = 240):
    window = Window(title="console-jump", width=width, height=height, child=console)
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _fill(console, runner, count: int = 120):
    for index in range(count):
        console.write(text=f"log line {index}")
    runner.pump_frame()


def _border_calls(ctx):
    return [
        call
        for call in ctx.calls
        if call["method"] == "draw_rectangle" and call["border"] is not None
    ]


def _jump_button(console):
    return console._jump_button


def _scroll_up(runner):
    runner.dispatch_mouse(EventType.MOUSE_WHEEL, 24, 24, wheel_delta=120)


def _button_center(console) -> tuple:
    button = _jump_button(console)
    return (
        int(button.offset_x + button.width / 2.0),
        int(button.offset_y + button.height / 2.0),
    )


# ==================== F-CON-08 · 表面圆角 ====================


def test_console_default_radius_is_surface_token(headless_runner):
    """默认圆角取表面档 ``border_radius_lg``，绘制与 ``effective_border_radius`` 同源。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    console.write("line")
    ctx = runner.pump_frame()

    theme = theme_manager.current_theme
    assert theme.border_radius_lg != theme.border_radius
    assert console.effective_border_radius == theme.border_radius_lg
    borders = _border_calls(ctx)
    assert len(borders) == 1
    assert borders[0]["radius"] == theme.border_radius_lg


def test_console_explicit_radius_overrides_surface_token(headless_runner):
    """显式 ``border_radius`` 优先于表面档 token（含 0）。"""
    console = Console(border_radius=12)
    window, runner = _mount(headless_runner, console)
    console.write("line")
    ctx = runner.pump_frame()
    assert console.effective_border_radius == 12
    assert _border_calls(ctx)[0]["radius"] == 12

    console.border_radius = 0
    ctx = runner.pump_frame()
    assert console.effective_border_radius == 0
    assert _border_calls(ctx)[0]["radius"] == 0


# ==================== F-CON-10 · 暂停自动滚动时的可见状态 ====================


def test_jump_button_hidden_while_auto_scrolling(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)

    assert console.max_scroll > 0
    assert console._auto_scroll is True
    assert _jump_button(console).visible is False
    assert JUMP_LABEL not in runner.pump_frame().texts()


def test_scroll_up_shows_jump_button_at_bottom_right(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)

    _scroll_up(runner)
    assert console._auto_scroll is False
    ctx = runner.pump_frame()

    button = _jump_button(console)
    assert button.visible is True
    assert JUMP_LABEL in ctx.texts()

    theme = theme_manager.current_theme
    inset = float(theme.spacing_xs)
    scrollbar_width = console.scrollbar.fixed_size if console.scrollbar else 0.0
    # 右下角停靠：内容区（滚动条左侧）内缩主题 spacing token
    assert button.offset_x + button.width == pytest.approx(
        console.width - scrollbar_width - inset
    )
    assert button.offset_y + button.height == pytest.approx(console.height - inset)
    assert button.offset_x >= 0 and button.offset_y >= 0


def test_jump_button_hit_area_at_least_24(headless_runner):
    """视觉矩形中心外扩到 ≥24，命中覆盖视觉（视觉 / 命中分离，AGENTS §18）。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()

    button = _jump_button(console)
    hit_x, hit_y, hit_w, hit_h = button._hit_rect()
    assert hit_w >= HIT_MIN_SIZE
    assert hit_h >= HIT_MIN_SIZE
    assert button.height >= HIT_MIN_SIZE
    assert hit_x <= 0.0 <= hit_x + hit_w
    assert hit_y <= 0.0 <= hit_y + hit_h
    # 命中矩形覆盖视觉矩形（按钮中心可点）
    assert hit_x + hit_w >= button.width
    assert hit_y + hit_h >= button.height


def test_jump_button_click_scrolls_to_bottom_and_resumes(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()
    assert _jump_button(console).visible is True

    center_x, center_y = _button_center(console)
    runner.click(center_x, center_y)

    assert console.scroll_offset == console.max_scroll
    assert console._auto_scroll is True
    assert console._user_scrolled is False
    ctx = runner.pump_frame()
    assert _jump_button(console).visible is False
    assert JUMP_LABEL not in ctx.texts()


def test_jump_button_click_does_not_start_text_selection(headless_runner):
    """按钮点击只跳转，不改变 Console 的选择语义（不开始拖选）。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()

    center_x, center_y = _button_center(console)
    runner.click(center_x, center_y)

    assert console.selection_start == -1
    assert console.selection_end == -1
    assert console._is_dragging is False
    assert console.has_selection() is False


def test_wheel_down_to_bottom_hides_jump_button(headless_runner):
    """手动滚回底部同样恢复自动滚动（按钮消失），不依赖点击按钮。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()
    assert _jump_button(console).visible is True

    runner.dispatch_mouse(EventType.MOUSE_WHEEL, 24, 24, wheel_delta=-100000)
    assert console._auto_scroll is True
    runner.pump_frame()
    assert _jump_button(console).visible is False


def test_jump_button_visibility_does_not_change_layout(headless_runner):
    """按钮是浮层定位：显隐不改变 Console 尺寸 / 滚动条几何 / 内容布局。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)

    def snapshot():
        scrollbar = console.scrollbar
        assert scrollbar is not None
        return (
            console.width,
            console.height,
            scrollbar.offset_x,
            scrollbar.offset_y,
            scrollbar.width,
            scrollbar.height,
            console.max_scroll,
            console.get_preferred_size(),
        )

    before = snapshot()
    _scroll_up(runner)
    runner.pump_frame()
    assert _jump_button(console).visible is True
    assert snapshot() == before


def test_jump_button_hover_uses_theme_tokens(headless_runner):
    """hover 视觉复用主题 token：底走 ``fill_tertiary``，文案走 ``primary``。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()

    center_x, center_y = _button_center(console)
    runner.move_mouse(center_x, center_y)
    ctx = runner.pump_frame()

    button = _jump_button(console)
    theme = theme_manager.current_theme
    assert button._hovered is True
    assert any(
        call["method"] == "draw_rectangle" and call["fill"] == theme.fill_tertiary
        for call in ctx.calls
    )
    assert any(
        call["method"] == "draw_text" and call["color"] == theme.primary
        for call in ctx.calls
    )

    # 移出后恢复常态（hover 状态不残留）
    runner.move_mouse(8, 8)
    runner.pump_frame()
    assert button._hovered is False


def test_jump_button_keyboard_activation(headless_runner):
    """Tab 可达 + Enter 激活（焦点环复用统一设施），激活后回到底部并隐藏。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()

    button = _jump_button(console)
    window.focus_manager.request_focus(button)
    assert window.focus_manager.get_focused() is button
    ctx = runner.pump_frame()
    assert ring_calls(ctx.calls)

    runner.press_key(13)  # Enter
    assert console.scroll_offset == console.max_scroll
    assert console._auto_scroll is True
    runner.pump_frame()
    assert button.visible is False
    # 隐藏时焦点归还 Console，不留在不可见按钮上
    assert window.focus_manager.get_focused() is console


def test_disabled_console_hides_jump_button(headless_runner):
    """disabled 只禁交互：暂停自动滚动后置为禁用，按钮必须隐藏且不响应。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    _scroll_up(runner)
    runner.pump_frame()
    button = _jump_button(console)
    assert button.visible is True

    console.disabled = True
    ctx = runner.pump_frame()
    assert button.visible is False
    assert JUMP_LABEL not in ctx.texts()
