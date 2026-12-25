"""Chart disabled 交互闸门测试（P1-B：disabled 只禁交互、保留静态展示）。

依据审计 docs/AUDIT_design_2026-11-30.md §4.9（disabled 交互闸门缺口：Chart
无 disabled）与 AGENTS §6：``disabled`` 只禁 hover 命中 / tooltip / 点击回调，
不覆盖语义色——数据、坐标轴、图例、标题照常按主题色绘制（不灰化）。

覆盖：
- disabled 下移动鼠标不产生 tooltip / hover 高亮，绘制签名与未交互帧一致；
- disabled 下鼠标移出不残留 hover / tooltip 状态；
- disabled 下点击不触发 ``on_click``（选择类回调），启用时行为不变；
- ``_hit_test_*`` 在 disabled 时直接返回 None，不更新 hover；
- 运行期 ``disabled = True`` 立即清理已显示的 tooltip 与 hover 高亮；
- disabled 静态图（数据 / 轴 / 图例 / 标题）照常绘制且颜色不被灰化；
- disabled 时鼠标光标保持 ARROW（不 HAND）。
"""

from types import SimpleNamespace

from lyncui.core.events import EventType, MouseInputEvent
from lyncui.platform.headless import HeadlessRunner
from lyncui.platform.window import CursorType
from lyncui.ui import Chart, Window

# ==================== 辅助 ====================


def _mount(chart, *, width=600, height=320):
    """把 Chart 放进比首选尺寸大的窗口（留出窗口内、图表外的区域用于移出）。"""
    from lyncui.ui import Column

    window = Window(title="chart-disabled", width=width, height=height, child=Column(children=[chart]))
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return chart, window, runner


def _first_point(chart):
    """返回首个数据点的 (series, point) 与窗口绝对坐标（取整用于事件分发）。"""
    (si, pi), (px, py) = next(iter(chart._cached_points.items()))
    ax, ay = chart.get_absolute_position()
    return (si, pi), int(round(ax + px)), int(round(ay + py))


def _draw_signature(ctx):
    """绘制签名：文本 / 椭圆 / 线条 / 矩形几何与颜色，用于帧间对比。"""
    signature = []
    for call in ctx.calls:
        method = call["method"]
        if method == "draw_text":
            signature.append((method, call["text"], call["color"]))
        elif method == "draw_ellipse":
            rect = call["rect"]
            signature.append((method, rect.x, rect.y, rect.width, rect.height, call["fill"]))
        elif method == "draw_line":
            signature.append((method, call["x1"], call["y1"], call["x2"], call["y2"], call["color"]))
        elif method == "draw_rectangle":
            rect = call["rect"]
            signature.append((method, rect.x, rect.y, rect.width, rect.height, call["fill"], call["border"]))
    return signature


# ==================== disabled 交互闸门 ====================


def test_disabled_move_produces_no_tooltip_or_hover_highlight(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)
    baseline = _draw_signature(runner.pump_frame())

    chart.disabled = True
    runner.pump_frame()
    runner.move_mouse(mx, my)

    assert chart._tooltip_visible is False
    assert chart._hover_point is None
    assert chart._chart_tooltip.open is False
    assert not window.overlays, "disabled 下不应有 tooltip 浮层"

    # 高亮 / tooltip 都不得出现：本帧绘制签名与未交互的静态帧一致
    assert _draw_signature(runner.pump_frame()) == baseline


def test_disabled_mouse_leave_keeps_state_clean(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)
    chart.disabled = True

    # 即使存在陈旧 hover / tooltip 状态，移出也必须清理
    chart._hover_point = (0, 0)
    chart._hover_bar = (0, 0)
    chart._hover_slice = 0
    chart._tooltip_visible = True
    chart._on_mouse_leave(MouseInputEvent(EventType.MOUSE_LEAVE, SimpleNamespace(x=0, y=0)))

    assert chart._hover_point is None
    assert chart._hover_bar is None
    assert chart._hover_slice is None
    assert chart._tooltip_visible is False


def test_disabled_click_does_not_fire_callback(headless_runner):
    clicks = []
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"], on_click=lambda event: clicks.append(event))
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)

    chart.disabled = True
    runner.click(mx, my)
    assert clicks == []

    # 启用后行为不变：点击回调正常触发
    chart.disabled = False
    runner.click(mx, my)
    assert len(clicks) == 1


def test_hit_test_helpers_return_none_when_disabled():
    chart = Chart(data=[10, 20], labels=["A", "B"])
    chart.disabled = True

    assert chart._hit_test_nearest(10, 10, {(0, 0): (10.0, 10.0)}, lambda si, pi: "A: 1") is None
    assert chart._hit_test_bar(0, 0) is None
    assert chart._hit_test_pie(0, 0) is None
    assert chart._hover_point is None
    assert chart._tooltip_visible is False


def test_runtime_disable_clears_visible_tooltip_and_hover(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)

    runner.move_mouse(mx, my)
    assert chart._tooltip_visible is True
    assert chart._hover_point == (si, pi)
    assert chart._chart_tooltip.open is True

    # 悬停期间被程序置为 disabled：立即清理残留状态
    chart.disabled = True
    assert chart._tooltip_visible is False
    assert chart._hover_point is None
    assert chart._hover_bar is None
    assert chart._hover_slice is None
    assert chart._chart_tooltip.open is False

    # tooltip 退场动画结束后必须完全出层，且不再绘制提示文本
    for _ in range(60):
        window.animation_manager._process_frame(1 / 60)
        ctx = runner.pump_frame()
        if not window.overlays:
            break
    assert not window.overlays
    assert "A: 10" not in ctx.texts()
    # hover 高亮已清理：数据点外圈不复用放大半径
    assert chart._hover_point is None


def test_disabled_chart_still_renders_static_content_ungreyed(headless_runner):
    """disabled 只禁交互：数据 / 轴 / 图例 / 标题照常绘制，颜色不被灰化。"""
    chart = Chart(
        data=[10, 35, 20, 45],
        labels=["A", "B", "C", "D"],
        title="销售趋势",
        legend=True,
    )
    chart, window, runner = _mount(chart)

    enabled_ctx = runner.pump_frame()
    enabled_signature = _draw_signature(enabled_ctx)
    assert "销售趋势" in enabled_ctx.texts()
    assert enabled_ctx.method_count("draw_line") > 0

    chart.disabled = True
    disabled_ctx = runner.pump_frame()

    # 静态内容照常绘制：文本（标题 / 轴标签 / 图例）与线条调用完全一致
    assert disabled_ctx.texts() == enabled_ctx.texts()
    assert "销售趋势" in disabled_ctx.texts()
    assert disabled_ctx.method_count("draw_line") == enabled_ctx.method_count("draw_line")
    # 语义色不被覆盖：数据线颜色 / 文本颜色与启用态逐项一致
    assert _draw_signature(disabled_ctx) == enabled_signature


def test_disabled_cursor_stays_arrow(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)

    # 模拟进入前光标残留为 HAND：disabled 交互区域必须恢复 ARROW
    runner.headless_window.set_cursor(CursorType.HAND)
    chart.disabled = True
    runner.move_mouse(mx, my)
    assert runner.headless_window.cursor == CursorType.ARROW
    assert runner.headless_window.cursor != CursorType.HAND


def test_constructor_accepts_disabled():
    chart = Chart(data=[10, 20, 30], disabled=True)
    assert chart.disabled is True

    # disabled 时直接调用命中 / 事件入口也保持干净
    chart._cached_points = {(0, 0): (10.0, 10.0)}
    event = MouseInputEvent(EventType.MOUSE_MOVE, SimpleNamespace(x=10, y=10))
    event.current_target = chart
    chart._on_mouse_move(event)
    assert chart._tooltip_visible is False
    assert chart._hover_point is None


# ==================== 启用时行为不变（回归护栏） ====================


def test_enabled_hover_shows_tooltip_and_highlight(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)
    baseline_widths = [call["rect"].width for call in runner.pump_frame().calls if call["method"] == "draw_ellipse"]

    runner.move_mouse(mx, my)
    assert chart._tooltip_visible is True
    assert chart._hover_point == (si, pi)
    assert chart._chart_tooltip.title == "A: 10"
    assert chart._chart_tooltip.open is True

    ctx = runner.pump_frame()
    assert "A: 10" in ctx.texts()
    # hover 高亮：数据点外圈半径放大（几何差异证明交互生效）
    hover_widths = [call["rect"].width for call in ctx.calls if call["method"] == "draw_ellipse"]
    assert max(hover_widths) > max(baseline_widths)


def test_enabled_mouse_leave_hides_tooltip(headless_runner):
    chart = Chart(data=[10, 35, 20, 45], labels=["A", "B", "C", "D"])
    chart, window, runner = _mount(chart)
    (si, pi), mx, my = _first_point(chart)

    runner.move_mouse(mx, my)
    assert chart._tooltip_visible is True

    # 移出图表矩形（仍在窗口内）：分发真实 MOUSE_LEAVE
    runner.move_mouse(500, 300)
    assert chart._tooltip_visible is False
    assert chart._hover_point is None
    assert chart._chart_tooltip.open is False


def test_enabled_bar_hover_still_works(headless_runner):
    """启用态柱状图命中回归：命中逻辑未被 disabled 闸门破坏。"""
    chart = Chart(type="bar", data=[10, 20, 30], labels=["A", "B", "C"])
    chart, window, runner = _mount(chart)
    assert chart._cached_bars

    (si, gi), (bx, by, bw, bh) = next(iter(chart._cached_bars.items()))
    ax, ay = chart.get_absolute_position()
    runner.move_mouse(int(ax + bx + bw / 2), int(ay + by + bh / 2))
    assert chart._hover_bar == (si, gi)
    assert chart._tooltip_visible is True


def test_enabled_pie_hover_still_works(headless_runner):
    """启用态饼图命中回归：``_hit_test_pie`` 未被 disabled 闸门误伤。"""
    import math

    chart = Chart(type="pie", data=[10, 20, 30], labels=["A", "B", "C"])
    chart, window, runner = _mount(chart)
    assert chart._cached_pie_slices

    plot_x, plot_y, plot_w, plot_h = chart._get_plot_area()
    cx = plot_x + plot_w / 2
    cy = plot_y + plot_h / 2
    radius = min(plot_w, plot_h) / 2 - 20
    start, sweep = chart._cached_pie_slices[0]
    mid = math.radians(start + sweep / 2)
    ax, ay = chart.get_absolute_position()
    runner.move_mouse(int(ax + cx + math.cos(mid) * radius * 0.5), int(ay + cy + math.sin(mid) * radius * 0.5))
    assert chart._hover_slice == 0
    assert chart._tooltip_visible is True
