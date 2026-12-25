"""测试 Console 组件"""

import pytest

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui import Component
from lyncui.ui.enums import ConsoleType
from lyncui.ui.feedback.console import Console, ConsoleLine

# ==================== ConsoleLine ====================


def test_console_line_defaults():
    line = ConsoleLine(text="hello")
    assert line.text == "hello"
    assert line.type is None
    assert line.color is None
    assert line.bold is False
    # font_size 默认 None，渲染时从主题解析 font_size_sm
    assert line.font_size is None


def test_console_line_custom():
    line = ConsoleLine(text="warning", type=ConsoleType.WARNING, color=Color.from_hex("#E6A23C"), bold=True, font_size=16)
    assert line.text == "warning"
    assert line.type == ConsoleType.WARNING
    assert line.color == Color.from_hex("#E6A23C")
    assert line.bold is True
    assert line.font_size == 16


def test_console_line_effective_color_default():
    line = ConsoleLine(text="test")
    color = line.effective_color
    assert color is not None


def test_console_line_effective_color_custom():
    line = ConsoleLine(text="test", color=Color.from_hex("#FF0000"))
    assert line.effective_color == Color.from_hex("#FF0000")


def test_console_line_effective_color_from_type():
    line = ConsoleLine(text="test", type=ConsoleType.PRIMARY)
    color = line.effective_color
    assert color is not None
    assert color != "#FF0000"


def test_console_line_danger_maps_to_error_token():
    line = ConsoleLine(text="test", type=ConsoleType.DANGER)
    assert line.effective_color == theme_manager.current_theme.error


def test_console_shortcut_methods_set_types():
    c = Console()
    c.default("d")
    c.primary("p")
    c.success("s")
    c.warning("w")
    c.danger("e")
    c.info("i")
    assert [line.type for line in c.lines] == [
        ConsoleType.DEFAULT,
        ConsoleType.PRIMARY,
        ConsoleType.SUCCESS,
        ConsoleType.WARNING,
        ConsoleType.DANGER,
        ConsoleType.INFO,
    ]


def test_console_write_rejects_legacy_error_type():
    c = Console()
    with pytest.raises(ValueError):
        c.write("legacy", type="error")


def test_console_line_effective_font():
    font = ConsoleLine(text="test").effective_font
    assert font is not None
    assert font.size == theme_manager.current_theme.font_size_sm  # font_size_sm
    assert font.weight == 400


def test_console_line_effective_font_bold():
    font = ConsoleLine(text="test", bold=True).effective_font
    assert font.weight == 700


# ==================== Console ====================


def test_console_defaults():
    c = Console()
    assert c.visible is True


def test_console_write():
    c = Console()
    c.write("hello")
    assert len(c.lines) == 1


def test_console_write_multiple():
    c = Console()
    c.write("line1")
    c.write("line2")
    c.write("line3")
    assert len(c.lines) == 3


def test_console_write_with_type():
    c = Console()
    c.write("danger", type="danger")
    assert len(c.lines) == 1


def test_console_write_color():
    c = Console()
    c.write("colored", color=Color.from_hex("#FF0000"))
    assert len(c.lines) == 1


def test_console_clear():
    c = Console()
    c.write("line1")
    c.write("line2")
    assert len(c.lines) == 2
    c.clear()
    assert len(c.lines) == 0


def test_console_is_component():
    c = Console()
    assert isinstance(c, Component)


# ==================== Layout ====================


def test_console_get_preferred_size():
    c = Console()
    w, h = c.get_preferred_size()
    assert w > 0
    assert h > 0


def test_console_get_preferred_size_with_content():
    c = Console()
    c.write("hello")
    w, h = c.get_preferred_size()
    assert w > 0
    assert h > 0


# ==================== 滚动行为（headless）====================


def _make_console_window():
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-scroll", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return console, window, runner


def _fill_console(console, runner, count=40):
    for i in range(count):
        console.write(text=f"line {i}")
    runner.pump_frame()


def _dispose(window, runner):
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


def test_console_scroll_to_bottom_rebuilds_layout():
    console, window, runner = _make_console_window()
    try:
        _fill_console(console, runner)
        assert console.max_scroll > 0

        console._on_scrollbar_scroll(0)
        assert console._layout_lines[0].y == pytest.approx(console.padding_y)
        assert console._auto_scroll is False

        console.scroll_to_bottom()
        assert console.scroll_offset == console.max_scroll
        assert console._auto_scroll is True
        # 虚拟化后 _layout_lines 只含可见行：首行不再是缓冲首行，
        # 但缓冲末行必须精确贴住视口底边（padding_y + viewport 高度）。
        assert console._layout_lines[0].line_index > 0
        last_index = len(console.lines) - 1
        last = [wl for wl in console._layout_lines if wl.line_index == last_index][-1]
        # 行高 + 行距才是该行占用的尾部空间
        assert last.y + last.height + console.line_spacing == pytest.approx(console.height - console.padding_y)
    finally:
        _dispose(window, runner)


def test_console_wheel_to_bottom_resumes_auto_scroll():
    from lyncui.core.events import EventType

    console, window, runner = _make_console_window()
    try:
        _fill_console(console, runner)

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 10, 10, wheel_delta=120)
        assert console._auto_scroll is False

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 10, 10, wheel_delta=-100000)
        assert console.scroll_offset == console.max_scroll
        assert console._auto_scroll is True

        console.write(text="new line")
        runner.pump_frame()
        assert console.scroll_offset == console.max_scroll
    finally:
        _dispose(window, runner)


# ==================== 虚拟化：度量缓存 / 增量追加 / 可见区物化 ====================


def _make_large_console(count: int, max_lines=None):
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console(max_lines=max_lines)
    window = Window(title="console-virtual", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    for i in range(count):
        console.write(text=f"line {i}")
    runner.pump_frame()
    return console, window, runner


def test_console_metrics_cover_all_lines():
    console, window, runner = _make_large_console(300)
    try:
        assert len(console.lines) == 300
        assert len(console._metrics) == 300
        assert len(console._heights) == 300
        # 内容总高来自行高索引，且与 max_scroll + 视口高一致
        assert console._content_height == pytest.approx(console._heights.total)
        viewport_h = console.height - console.padding_y * 2
        assert console._content_height == pytest.approx(console.max_scroll + viewport_h)
    finally:
        _dispose(window, runner)


def test_console_append_only_wraps_the_new_line(monkeypatch):
    console, window, runner = _make_large_console(50)
    try:
        calls = []
        original = console._append_metrics

        def counting(renderer, lines, width, spacing):
            calls.extend(line.display_text for line in lines)
            return original(renderer, lines, width, spacing)

        monkeypatch.setattr(console, "_append_metrics", counting)
        console.write(text="only this one")
        runner.pump_frame()
        assert calls == ["only this one"]
    finally:
        _dispose(window, runner)


def test_console_scroll_materializes_only_visible_lines():
    console, window, runner = _make_large_console(1000)
    try:
        assert len(console.lines) == 1000
        # 160 高窗口约 10 行可见 + 上下各 1 行 overscan
        assert len(console._layout_lines) < 40
        console._on_scrollbar_scroll(console.max_scroll * 0.5)
        assert len(console._layout_lines) < 40
        assert console._layout_lines[0].line_index > 0
    finally:
        _dispose(window, runner)


def test_console_scroll_does_not_rewrap(monkeypatch):
    console, window, runner = _make_large_console(200)
    try:
        calls = []
        original = console._append_metrics
        monkeypatch.setattr(
            console,
            "_append_metrics",
            lambda renderer, lines, width, spacing: (
                calls.extend(line.display_text for line in lines),
                original(renderer, lines, width, spacing),
            )[1],
        )
        console._on_scrollbar_scroll(console.max_scroll * 0.25)
        console._build_layout_lines()
        assert calls == []
    finally:
        _dispose(window, runner)


def test_console_max_lines_trims_metrics_in_sync():
    console, window, runner = _make_large_console(150, max_lines=100)
    try:
        assert len(console.lines) == 100
        assert len(console._metrics) == 100
        assert len(console._heights) == 100
        assert len(console._flat) == 101
        assert console.lines[0].display_text == "line 50"
        assert console._content_height == pytest.approx(console._heights.total)
    finally:
        _dispose(window, runner)


def test_console_hit_test_maps_scrolled_line():
    console, window, runner = _make_large_console(200)
    try:
        console._on_scrollbar_scroll(console.max_scroll * 0.5)
        target = console._layout_lines[3]
        flat_offset = console._flat[target.line_index] - console._flat[0]
        y = target.y - console.padding_y + target.height / 2
        assert console._get_char_index_from_xy(-1, y) == flat_offset
    finally:
        _dispose(window, runner)


def test_console_cumulative_wrap_matches_token_wrap():
    """累积宽度折行（快路径）必须与逐 token 测量折行逐段一致。"""
    from lyncui.core import Font
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-wrap", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        renderer = console._get_renderer()
        font = Font(size=12)
        width = console._get_content_width()
        samples = [
            "",
            "   ",
            "hello world this is a long ascii log line with many tokens 12345",
            "连接远端服务失败 err=0x8007 已重试 3 次，等待 5 秒后再试",
            "连接远端服务失败错误码已重试三次等待五秒后继续推送数据到下游节点",
            "A" * 200,
            "中文" * 60,
            "line1\nline2\n\nline4",
            "[00123] GET /api/v1/users/42 200 12.3ms",
        ]
        for text in samples:
            assert console._wrap_line(renderer, text, font, width) == console._wrap_text(
                renderer, text, font, width
            ), text
    finally:
        _dispose(window, runner)


# ==================== 估算高度 + 可见行精确升级 ====================


def test_height_index_prefix_and_locate():
    from lyncui.ui.feedback.console import _HeightIndex

    index = _HeightIndex()
    assert len(index) == 0 and index.total == 0.0
    for _ in range(40):
        index.append(14.0)
    assert index.total == pytest.approx(560.0)
    assert [index.prefix(i) for i in (0, 1, 2, 39, 40)] == pytest.approx(
        [0.0, 14.0, 28.0, 546.0, 560.0]
    )
    assert [index.index_at(y) for y in (0, 13, 14, 406, 560, 999)] == [0, 0, 1, 29, 39, 39]

    index.update(5, 28.0)
    assert index.total == pytest.approx(574.0)
    assert index.prefix(6) == pytest.approx(98.0)
    assert index.index_at(84) == 5

    rebuilt = _HeightIndex([14.0] * 1000)
    assert rebuilt.total == pytest.approx(14000.0)
    assert rebuilt.prefix(1000) == pytest.approx(14000.0)
    assert rebuilt.index_at(7000) == 500


def test_console_bulk_load_estimates_then_upgrades_visible():
    console, window, runner = _make_large_console(2000)
    try:
        assert len(console._metrics) == 2000
        estimated = [m for m in console._metrics if not m.exact]
        assert len(estimated) > 0  # 超量只估算
        # 可见行必须是精确度量（否则绘制会错位）
        for wrapped in console._layout_lines:
            assert console._metrics[wrapped.line_index].exact

        # 滚动到中部：新进入视口的估算行被升级，总高随之修正
        console._on_scrollbar_scroll(console.max_scroll * 0.5)
        still_estimated = sum(1 for m in console._metrics if not m.exact)
        assert still_estimated < len(estimated)
        # 前缀和必须与逐行高度一致（Fenwick 与 metrics 不脱节）
        assert console._heights.total == pytest.approx(sum(m.height for m in console._metrics))
    finally:
        _dispose(window, runner)


def test_console_large_buffer_append_only_touches_new_line(monkeypatch):
    console, window, runner = _make_large_console(2000)
    try:
        calls = []
        original = console._append_metrics

        def counting(renderer, lines, width, spacing):
            calls.extend(line.display_text for line in lines)
            return original(renderer, lines, width, spacing)

        monkeypatch.setattr(console, "_append_metrics", counting)
        console.write(text="only this one")
        runner.pump_frame()
        assert calls == ["only this one"]
    finally:
        _dispose(window, runner)


def test_console_anchor_line_height_change_keeps_view():
    """锚点行自身高度变化（估算→精确）不应移动视口顶部。"""
    console, window, runner = _make_large_console(2000)
    try:
        console._on_scrollbar_scroll(console.max_scroll * 0.5)
        viewport_h = console.height - console.padding_y * 2
        first = console._layout_lines[0]
        index = first.line_index
        y_before = first.y

        # 把锚点行退化成「估算且更高」，模拟升级前的高度误差
        metric = console._metrics[index]
        console._metrics[index] = type(metric)([], [], metric.line_h, metric.height + 30.0, exact=False)
        console._heights.update(index, metric.height + 30.0)

        console._materialize_visible(viewport_h)
        same = [wrapped for wrapped in console._layout_lines if wrapped.line_index == index]
        assert same and same[0].y == pytest.approx(y_before)
        assert console._metrics[index].exact
    finally:
        _dispose(window, runner)


# ==================== 终端底色 / 前景对比度 ====================


def _luminance(color):
    return (0.2126 * color.r + 0.7152 * color.g + 0.0722 * color.b) / 255.0


def _composited(color, background):
    """把带 alpha 的前景色合成到背景上。"""
    alpha = color.a / 255.0
    return Color(
        int(round(color.r * alpha + background.r * (1 - alpha))),
        int(round(color.g * alpha + background.g * (1 - alpha))),
        int(round(color.b * alpha + background.b * (1 - alpha))),
    )


def _contrast_ratio(color, background):
    fg = _luminance(_composited(color, background))
    bg = _luminance(background)
    lighter, darker = max(fg, bg), min(fg, bg)
    return (lighter + 0.05) / (darker + 0.05)


def test_console_default_text_contrasts_with_terminal_background():
    """未指定颜色 / type=DEFAULT 的行必须用“当前底色对应的”前景 token。"""
    from lyncui.core import Color
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-color", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines(
            [
                ConsoleLine(text="untyped line"),
                ConsoleLine(text="default line", type=ConsoleType.DEFAULT),
                ConsoleLine(text="explicit", color=Color.from_hex("#FFAA00")),
            ]
        )
        ctx = runner.pump_frame()
        drawn = [call["color"] for call in ctx.calls if call["method"] == "draw_text"]
        assert drawn
        from lyncui.ui._component_tokens import console_colors

        expected_text = console_colors(
            theme_manager.current_theme, dark_surface=console._is_dark_surface()
        ).text
        # 亮底 → colorText；暗底 → colorTextLightSolid
        assert drawn[0] == expected_text
        assert drawn[1] == expected_text
        assert _contrast_ratio(drawn[0], console.effective_bg_color) > 3.0
        assert _contrast_ratio(drawn[1], console.effective_bg_color) > 3.0
        assert drawn[2] == Color.from_hex("#FFAA00")
    finally:
        _dispose(window, runner)


def test_console_scrollbar_thumb_visible_at_huge_buffer():
    """10 万行时滑块仍保持轨道 8% 的长度，并按底色取对应 AntD fill token。"""
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-scrollbar", width=760, height=420, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="[%06d] 连接远端服务失败" % i) for i in range(100000)])
        runner.pump_frame()
        scrollbar = console.scrollbar
        track = scrollbar._track_length
        assert track > 0
        assert scrollbar.thumb_rect.height >= track * console.scrollbar.MIN_THUMB_RATIO - 0.01
        assert scrollbar.thumb_rect.height > scrollbar.min_thumb_size

        from lyncui.ui._component_tokens import console_colors

        expected = console_colors(
            theme_manager.current_theme, dark_surface=console._is_dark_surface()
        )
        assert scrollbar._get_thumb_color() == expected.scrollbar
        assert scrollbar.thumb_hover_color == expected.scrollbar_hover
        # 滑块与底色必须可区分（合成后与底色有差异）
        assert _contrast_ratio(expected.scrollbar, console.effective_bg_color) > 1.05
    finally:
        _dispose(window, runner)


def test_console_survives_theme_switch():
    """主题/DPI 的 remeasure 清理不得清空 Console 日志（曾把 _lines 当排版缓存）。"""
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-theme", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="line %d" % i) for i in range(5)])
        runner.pump_frame()
        assert len(console.lines) == 5

        theme_manager.set_theme("dark")
        ctx = runner.pump_frame()
        assert len(console.lines) == 5  # 日志不丢
        assert len(console._metrics) == 5  # 度量重建
        colors = [call["color"] for call in ctx.calls if call["method"] == "draw_text"]
        assert colors and colors[0] == Color.from_hex("#FFFFFF")

        theme_manager.set_theme("light")
        ctx = runner.pump_frame()
        assert len(console.lines) == 5
        colors = [call["color"] for call in ctx.calls if call["method"] == "draw_text"]
        assert colors and colors[0] == theme_manager.current_theme.text
    finally:
        theme_manager.set_theme("light")
        _dispose(window, runner)


# ==================== 边框（默认主题边框色） ====================


def _border_calls(ctx):
    return [
        call
        for call in ctx.calls
        if call["method"] == "draw_rectangle" and call["border"] is not None
    ]


def test_console_draws_theme_border_by_default():
    """未显式指定时，边框颜色 / 宽度使用主题 token，表面圆角取 border_radius_lg。"""
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-border", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="line")])
        ctx = runner.pump_frame()
        borders = _border_calls(ctx)
        assert len(borders) == 1
        theme = theme_manager.current_theme
        assert borders[0]["border"] == theme.border
        assert borders[0]["border_width"] == 1
        assert borders[0]["radius"] == theme.border_radius_lg
        assert console.effective_border_radius == theme.border_radius_lg
        # 背景与边框同半径，圆角才不会露出直角
        bg_calls = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle" and call["border"] is None and call["fill"] is not None
        ]
        assert bg_calls[0]["radius"] == theme.border_radius_lg
    finally:
        _dispose(window, runner)


def test_console_border_radius_override():
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console(border_radius=12)
    window = Window(title="console-border", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="line")])
        ctx = runner.pump_frame()
        assert _border_calls(ctx)[0]["radius"] == 12
        assert console.effective_border_radius == 12

        console.border_radius = 0
        ctx = runner.pump_frame()
        assert _border_calls(ctx)[0]["radius"] == 0
    finally:
        _dispose(window, runner)


def test_console_border_color_and_width_override():
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    custom = Color.from_hex("#FF0000")
    console = Console(border_color=custom, border_width=2)
    window = Window(title="console-border", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="line")])
        ctx = runner.pump_frame()
        borders = _border_calls(ctx)
        assert len(borders) == 1
        assert borders[0]["border"] == custom
        assert borders[0]["border_width"] == 2
        assert console.effective_border_color == custom
        assert console.effective_border_width == 2
    finally:
        _dispose(window, runner)


def test_console_border_width_zero_disables_border():
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console(border_width=0)
    window = Window(title="console-border", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="line")])
        ctx = runner.pump_frame()
        assert _border_calls(ctx) == []
        assert console.effective_border_width == 0
    finally:
        _dispose(window, runner)


def test_console_border_drawn_after_content_and_scrollbar():
    """边框必须最后画，否则内容/滚动条会盖住它（圆角处断线）。"""
    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window

    console = Console()
    window = Window(title="console-border", width=320, height=160, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        console.write_lines([ConsoleLine(text="x" * 400) for _ in range(60)])
        ctx = runner.pump_frame()
        border_index = next(
            index
            for index, call in enumerate(ctx.calls)
            if call["method"] == "draw_rectangle" and call["border"] is not None
        )
        text_indexes = [
            index for index, call in enumerate(ctx.calls) if call["method"] == "draw_text"
        ]
        assert text_indexes and max(text_indexes) < border_index
    finally:
        _dispose(window, runner)

