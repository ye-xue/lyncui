"""Console P2 残余项回归（AUDIT_design_2026-11-30 §4）：

- F-CON-06：``mono=True`` 等宽字体 + 终端底 ``bg_code`` 表面色（测量与绘制同源）；
- F-CON-07：复制成功轻提示 Message（``show_copy_feedback`` 可关闭；无窗口仅日志）；
- F-CON-11：内部滚动条视觉 8px，命中外扩到 ≥12（拖动 / 轨道点击 / 悬停），
  视觉与布局不变。
"""

from lyncui.core import Font
from lyncui.core.events import EventType
from lyncui.theme import theme_manager
from lyncui.ui import Window
from lyncui.ui._metrics import console_metrics, scrollbar_metrics
from lyncui.ui.enums import ConsoleType, MessageType
from lyncui.ui.feedback.console import Console

# ==================== 辅助 ====================


class _StubClipboard:
    """平台剪贴板桩：记录写入文本，可模拟成功 / 失败。"""

    def __init__(self, result: bool = True):
        self.result = result
        self.copied: list = []

    def set_text(self, text: str) -> bool:
        self.copied.append(text)
        return self.result


class _StubSystem:
    def __init__(self, clipboard: _StubClipboard):
        self.clipboard = clipboard


def _mount(headless_runner, console, *, width: int = 420, height: int = 240):
    window = Window(title="console-p2", width=width, height=height, child=console)
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _fill(console, runner, count: int = 120):
    for i in range(count):
        console.write(text=f"log line {i}")
    runner.pump_frame()


def _draw_fonts(ctx):
    return [call["font"] for call in ctx.calls if call["method"] == "draw_text"]


def _patch_clipboard(monkeypatch, result: bool = True) -> _StubClipboard:
    clipboard = _StubClipboard(result=result)
    monkeypatch.setattr("lyncui.platform.get_system", lambda: _StubSystem(clipboard))
    return clipboard


# ==================== F-CON-07 · 复制成功轻提示 ====================


def test_copy_success_shows_message_feedback(headless_runner, monkeypatch):
    console = Console()
    console.write("alpha beta gamma")
    window, runner = _mount(headless_runner, console)
    console._select_all()

    clipboard = _patch_clipboard(monkeypatch)
    console._copy_to_clipboard()
    runner.pump_frame()

    assert clipboard.copied == ["alpha beta gamma"]
    active = window.message.active_messages
    assert len(active) == 1
    assert active[0].content == "已复制"
    assert active[0].type == MessageType.SUCCESS


def test_repeated_copy_reuses_single_feedback_message(headless_runner, monkeypatch):
    """连续复制复用同一条轻提示（同 key 原地刷新），不堆叠 Message。"""
    console = Console()
    console.write("alpha beta")
    window, runner = _mount(headless_runner, console)
    console._select_all()

    clipboard = _patch_clipboard(monkeypatch)
    console._copy_to_clipboard()
    console._copy_to_clipboard()
    runner.pump_frame()

    assert len(clipboard.copied) == 2
    assert len(window.message.active_messages) == 1


def test_copy_feedback_can_be_disabled(headless_runner, monkeypatch):
    console = Console(show_copy_feedback=False)
    console.write("alpha")
    window, runner = _mount(headless_runner, console)
    console._select_all()

    clipboard = _patch_clipboard(monkeypatch)
    console._copy_to_clipboard()
    runner.pump_frame()

    # 复制行为不变，只是不弹轻提示
    assert clipboard.copied == ["alpha"]
    assert window.message.active_messages == []


def test_copy_failure_does_not_show_success_message(headless_runner, monkeypatch):
    console = Console()
    console.write("bravo")
    window, runner = _mount(headless_runner, console)
    console._select_all()

    clipboard = _patch_clipboard(monkeypatch, result=False)
    console._copy_to_clipboard()
    runner.pump_frame()

    assert clipboard.copied == ["bravo"]
    assert window.message.active_messages == []


def test_copy_without_window_logs_only(monkeypatch):
    """未挂载（无窗口）：复制照常执行，轻提示静默降级且不抛错。"""
    console = Console()
    console.write("charlie")
    console._select_all()

    clipboard = _patch_clipboard(monkeypatch)
    console._copy_to_clipboard()  # 不得抛错

    assert clipboard.copied == ["charlie"]


def test_copy_feedback_defaults_on():
    assert Console().show_copy_feedback is True


# ==================== F-CON-06 · 等宽字体 / 终端语义 ====================


def test_mono_true_uses_platform_monospace_font(headless_runner):
    console = Console(mono=True)
    console.write("hello")
    window, runner = _mount(headless_runner, console)
    ctx = runner.pump_frame()

    fonts = _draw_fonts(ctx)
    assert fonts
    assert all(font.family == "Consolas" for font in fonts)
    assert console._mono_font_family() == "Consolas"


def test_non_mono_console_keeps_theme_font_family(headless_runner):
    console = Console()
    console.write("hello")
    window, runner = _mount(headless_runner, console)
    ctx = runner.pump_frame()

    fonts = _draw_fonts(ctx)
    assert fonts
    assert all(font.family == Font(size=12).family for font in fonts)
    assert all(font.family != "Consolas" for font in fonts)


def test_mono_uses_bg_code_terminal_surface():
    mono = Console(mono=True)
    plain = Console()
    theme = theme_manager.current_theme
    assert mono.effective_bg_color == theme.bg_code
    assert plain.effective_bg_color == theme.bg_container
    # 显式 bg_color 覆盖优先于 mono 语义默认
    assert Console(mono=True, bg_color=theme.bg_container).effective_bg_color == theme.bg_container


def test_mono_family_prefers_theme_token(monkeypatch):
    theme = theme_manager.current_theme
    monkeypatch.setattr(theme, "font_family_mono", "Cascadia Mono", raising=False)
    console = Console(mono=True)
    assert console._mono_font_family() == "Cascadia Mono"


def test_mono_toggle_invalidates_metrics_and_draws_mono(headless_runner):
    console = Console()
    console.write("x" * 400)
    window, runner = _mount(headless_runner, console)
    assert console._metrics

    console.mono = True
    # 字体族参与折行 / 行高测量：切换后必须失效度量缓存并在下一帧重建
    assert console._metrics == []
    assert console._layout_lines == []

    ctx = runner.pump_frame()
    fonts = _draw_fonts(ctx)
    assert fonts
    assert all(font.family == "Consolas" for font in fonts)
    assert console._metrics


def test_mono_applies_to_write_lines(headless_runner):
    from lyncui.ui.feedback.console import ConsoleLine

    console = Console(mono=True)
    console.write_lines([ConsoleLine(text="first"), ConsoleLine(text="second")])
    window, runner = _mount(headless_runner, console)
    ctx = runner.pump_frame()
    fonts = _draw_fonts(ctx)
    assert len(fonts) >= 2
    assert all(font.family == "Consolas" for font in fonts)


# ==================== F-CON-11 · 滚动条外扩热区 ====================


def test_scrollbar_hit_rect_expands_visual_width_to_at_least_24(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None

    hit_x, hit_y, hit_w, hit_h = console._scrollbar_hit_rect()
    assert hit_w >= 24.0
    assert hit_h == scrollbar.height
    assert hit_x <= scrollbar.offset_x
    assert hit_x + hit_w >= scrollbar.offset_x + scrollbar.width

    # 视觉 / 布局不变：轨道宽度仍是 scrollbar token，右贴边（含 scrollbar_gap），
    # 滑块视觉宽度仍是 fixed_size
    assert scrollbar.width == scrollbar_metrics()["size"]
    assert scrollbar.offset_x == console.width - scrollbar.width - console_metrics()["scrollbar_gap"]
    assert scrollbar.thumb_rect.width == scrollbar.fixed_size


def test_scrollbar_expanded_band_drags_thumb(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None

    console._on_scrollbar_scroll(console.max_scroll * 0.5)
    runner.pump_frame()
    before = console.scroll_offset

    thumb = scrollbar.thumb_rect
    press_x = int(scrollbar.offset_x) - 1  # 外扩带内、视觉轨道外
    press_y = int(scrollbar.offset_y + thumb.y + thumb.height / 2)
    assert 0 <= press_x < int(scrollbar.offset_x)

    runner.dispatch_mouse(EventType.MOUSE_DOWN, press_x, press_y)
    # 外扩带由 Scrollbar 自身接管（命中区 ≥24，视觉轨道仍 8）
    assert scrollbar.is_dragging is True
    assert window.focus_manager.get_mouse_capture() is scrollbar

    runner.move_mouse(press_x, press_y + 12)
    assert console.scroll_offset != before

    runner.dispatch_mouse(EventType.MOUSE_UP, press_x, press_y + 12)
    assert scrollbar.is_dragging is False
    assert window.focus_manager.get_mouse_capture() is None


def test_scrollbar_expanded_band_click_does_not_start_text_selection(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None

    press_x = int(scrollbar.offset_x) - 1
    press_y = int(scrollbar.offset_y + scrollbar.thumb_rect.y + scrollbar.thumb_rect.height / 2)
    runner.dispatch_mouse(EventType.MOUSE_DOWN, press_x, press_y)

    # 外扩带按下已由 Scrollbar 接管：进入拖动态，且同一次按下不开始文本选择
    assert scrollbar.is_dragging is True
    assert console._is_dragging is False
    assert console.selection_start == -1
    assert console.has_selection() is False
    runner.dispatch_mouse(EventType.MOUSE_UP, press_x, press_y)


def test_scrollbar_expanded_band_hover_highlights_thumb(headless_runner):
    """外扩带悬停与真实轨道同源：滑块用 hover 色；移出后恢复。"""
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None

    console._on_scrollbar_scroll(console.max_scroll * 0.5)
    runner.pump_frame()

    band_x = int(scrollbar.offset_x) - 1
    thumb_y = int(scrollbar.offset_y + scrollbar.thumb_rect.y + scrollbar.thumb_rect.height / 2)
    runner.move_mouse(band_x, thumb_y)
    assert scrollbar.hovered is True

    runner.move_mouse(20, thumb_y)
    assert scrollbar.hovered is False


def test_scrollbar_expanded_band_track_click_jumps(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None

    console._on_scrollbar_scroll(console.max_scroll * 0.5)
    runner.pump_frame()
    before = console.scroll_offset

    # 外扩带内、滑块外的轨道位置：点击应跳转（与 Scrollbar 轨道点击语义一致）
    press_x = int(scrollbar.offset_x) - 1
    press_y = int(scrollbar.offset_y) + 4
    assert press_y < int(scrollbar.offset_y + scrollbar.thumb_rect.y)
    runner.dispatch_mouse(EventType.MOUSE_DOWN, press_x, press_y)
    runner.dispatch_mouse(EventType.MOUSE_UP, press_x, press_y)

    assert console.scroll_offset != before
    assert console._scrollbar_hit_dragging is False
    assert console.has_selection() is False


def test_disabled_console_ignores_expanded_band(headless_runner):
    console = Console()
    window, runner = _mount(headless_runner, console)
    _fill(console, runner)
    scrollbar = console.scrollbar
    assert scrollbar is not None
    console.disabled = True

    console._on_scrollbar_scroll(console.max_scroll * 0.5)
    runner.pump_frame()
    before = console.scroll_offset

    press_x = int(scrollbar.offset_x) - 1
    press_y = int(scrollbar.offset_y + scrollbar.thumb_rect.y + scrollbar.thumb_rect.height / 2)
    runner.dispatch_mouse(EventType.MOUSE_DOWN, press_x, press_y)
    runner.move_mouse(press_x, press_y + 12)
    runner.dispatch_mouse(EventType.MOUSE_UP, press_x, press_y + 12)

    assert console._scrollbar_hit_dragging is False
    assert window.focus_manager.get_mouse_capture() is None
    assert console.scroll_offset == before


def test_scrollbar_mode_never_keeps_no_hit_area():
    console = Console(scrollbar_mode="never")
    assert console.scrollbar is None
    assert console._scrollbar_hit_rect() == (0.0, 0.0, 0.0, 0.0)


def test_mono_preserves_semantic_log_colors(headless_runner):
    """mono 只换字体 / 表面色：日志级别语义色仍取主题 token，不被覆盖。"""
    console = Console(mono=True)
    console.success("ok")
    console.danger("boom")
    window, runner = _mount(headless_runner, console)
    ctx = runner.pump_frame()

    colors = [call["color"] for call in ctx.calls if call["method"] == "draw_text"]
    assert theme_manager.current_theme.success in colors
    assert theme_manager.current_theme.error in colors
    assert all(line.type is not ConsoleType.DEFAULT for line in console.lines)
