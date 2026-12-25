"""Chart 空 / 加载 / 错误三态测试（审计 F-CHART-01，GUIDE_design §3.4）。

覆盖：
- 空态：默认「暂无数据」+ 下一步说明、自定义 ``empty``、``show_empty=False`` opt-out；
- 加载态：居中 Spin（draw_arc）且不显示空态，图表尺寸不因状态变化；
- 错误态：Alert 标题 + 可选「重试」按钮（点击回调收到原生 Event）；
- 优先级 ``loading > error > empty``，状态激活时保留 title / subtitle 上下文；
- 状态视图作为子组件挂树并按 title/legend 偏移 tight 布局（AGENTS §5/§19）；
- 运行期切换（data / error / loading）下一帧刷新，状态激活阻断 hover 命中。
"""

from types import SimpleNamespace

import pytest

from lyncui.core.events import EventType, MouseInputEvent
from lyncui.ui import Button, Chart, Empty, Window


def _mount(headless_runner, chart, width=400, height=300):
    window = Window(title="T", width=width, height=height, child=chart)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx


def _find_buttons(component):
    """递归收集子树中的 Button（重试 / 自定义空态操作按钮）。"""
    found = []
    for child in component._children:
        if isinstance(child, Button):
            found.append(child)
        found.extend(_find_buttons(child))
    return found


def _click(runner, component):
    x, y = component.get_absolute_position()
    runner.click(int(x + component.width / 2), int(y + component.height / 2))


# ==================== 空态 ====================


def test_default_empty_state_renders_text(headless_runner):
    chart = Chart()
    _runner, ctx = _mount(headless_runner, chart)

    texts = ctx.texts()
    assert "暂无数据" in texts
    assert "配置 data / datasets 后将在此显示图表" in texts
    assert chart._state_view is not None
    assert chart._state_view.parent is chart
    assert chart._state_view.visible is True


@pytest.mark.parametrize(
    "chart_type",
    ["line", "bar", "pie", "doughnut", "radar", "polarArea", "scatter", "bubble"],
)
def test_empty_state_covers_all_chart_types(headless_runner, chart_type):
    chart = Chart(type=chart_type)
    _runner, ctx = _mount(headless_runner, chart)

    assert "暂无数据" in ctx.texts()
    assert chart._state_view is not None


def test_custom_empty_view_renders_and_action_is_clickable(headless_runner):
    clicks = []
    action = Button(text="新建", on_click=lambda event=None: clicks.append(1))
    empty = Empty(description="自定义空态", children=[action])
    chart = Chart(empty=empty)
    runner, ctx = _mount(headless_runner, chart)

    texts = ctx.texts()
    assert "自定义空态" in texts
    assert "暂无数据" not in texts
    assert empty.visible is True

    _click(runner, action)
    assert clicks == [1]


def test_show_empty_false_keeps_legacy_blank(headless_runner):
    chart = Chart(show_empty=False)
    _runner, ctx = _mount(headless_runner, chart)

    assert "暂无数据" not in ctx.texts()
    assert chart._state_view is None


# ==================== 加载态 ====================


def test_loading_shows_spinner_without_empty_text(headless_runner):
    chart = Chart(loading=True)
    _runner, ctx = _mount(headless_runner, chart)

    # Spin 用 draw_arc 绘制弧线（Loading 动画设施），首帧即渲染
    assert ctx.method_count("draw_arc") >= 1
    assert "暂无数据" not in ctx.texts()
    # 状态不改变图表尺寸（避免布局跳动）
    assert (chart.width, chart.height) == chart.get_preferred_size()


# ==================== 错误态 ====================


def test_error_shows_alert_and_retry_is_clickable(headless_runner):
    retries = []
    chart = Chart(error="数据加载失败", on_retry=lambda event: retries.append(event))
    runner, ctx = _mount(headless_runner, chart)

    assert "数据加载失败" in ctx.texts()
    assert "暂无数据" not in ctx.texts()

    buttons = _find_buttons(chart)
    assert len(buttons) == 1
    _click(runner, buttons[0])
    assert len(retries) == 1
    assert retries[0] is not None


def test_error_without_retry_has_no_button(headless_runner):
    chart = Chart(error="数据加载失败")
    _runner, ctx = _mount(headless_runner, chart)

    assert "数据加载失败" in ctx.texts()
    assert _find_buttons(chart) == []


# ==================== 优先级 / 有数据 ====================


def test_loading_has_priority_over_error(headless_runner):
    chart = Chart(loading=True, error="数据加载失败")
    _runner, ctx = _mount(headless_runner, chart)

    assert ctx.method_count("draw_arc") >= 1
    assert "数据加载失败" not in ctx.texts()
    assert "暂无数据" not in ctx.texts()


def test_chart_with_data_has_no_state_view(headless_runner):
    chart = Chart(data=[10, 20, 30], labels=["A", "B", "C"])
    _runner, ctx = _mount(headless_runner, chart)

    assert "暂无数据" not in ctx.texts()
    assert chart._state_view is None
    assert ctx.method_count("draw_line") > 0


def test_empty_state_keeps_title_and_subtitle(headless_runner):
    chart = Chart(title="销售趋势", subtitle="近 30 天")
    _runner, ctx = _mount(headless_runner, chart)

    texts = ctx.texts()
    assert "销售趋势" in texts
    assert "近 30 天" in texts
    assert "暂无数据" in texts


def test_state_view_is_laid_out_below_titles(headless_runner):
    chart = Chart(title="销售趋势", subtitle="近 30 天")
    _runner, _ctx = _mount(headless_runner, chart)

    view = chart._state_view
    assert view is not None
    top = chart._title_offset() + chart._subtitle_offset()
    assert view.offset_x == 0.0
    assert view.offset_y == top
    assert view.width == chart.width
    assert view.height == chart.height - top - chart._legend_offset()


# ==================== 运行期切换 ====================


def test_runtime_switching_between_states_and_data(headless_runner):
    chart = Chart()
    runner, ctx = _mount(headless_runner, chart)
    assert "暂无数据" in ctx.texts()

    # 空态 → 有数据（data setter 仅请求重绘）：下一帧即绘制数据
    chart.data = [10, 20, 30]
    chart.labels = ["A", "B", "C"]
    ctx = runner.pump_frame()
    assert "暂无数据" not in ctx.texts()
    assert ctx.method_count("draw_line") > 0

    # 有数据 → 错误态（setter 请求重排）
    chart.error = "加载失败"
    runner.pump_frame()
    ctx = runner.pump_frame()
    assert "加载失败" in ctx.texts()
    assert "暂无数据" not in ctx.texts()

    # 清除错误 → 回到数据绘制
    chart.error = None
    runner.pump_frame()
    ctx = runner.pump_frame()
    assert "加载失败" not in ctx.texts()
    assert ctx.method_count("draw_line") > 0


def test_runtime_data_clear_rebuilds_empty_state(headless_runner):
    chart = Chart(data=[10, 20, 30])
    runner, ctx = _mount(headless_runner, chart)
    assert "暂无数据" not in ctx.texts()

    # 清空数据（仅请求重绘）：绘制期创建状态视图并补请求下一帧布局
    chart.datasets = []
    chart.data = None
    runner.pump_frame()
    ctx = runner.pump_frame()
    assert "暂无数据" in ctx.texts()
    assert chart._state_view is not None


def test_runtime_loading_toggle(headless_runner):
    chart = Chart(data=[10, 20, 30])
    runner, ctx = _mount(headless_runner, chart)
    assert ctx.method_count("draw_line") > 0

    chart.loading = True
    ctx = runner.pump_frame()
    assert ctx.method_count("draw_arc") >= 1
    assert "暂无数据" not in ctx.texts()

    chart.loading = False
    ctx = runner.pump_frame()
    assert ctx.method_count("draw_line") > 0


# ==================== 交互 ====================


def test_state_blocks_hover_hit_testing(headless_runner):
    chart = Chart(data=[10, 20, 30], loading=True)
    _runner, _ctx = _mount(headless_runner, chart)

    # 即使存在陈旧命中缓存，状态激活时也不得进入 tooltip 命中
    chart._cached_points = {(0, 0): (10.0, 10.0)}
    event = MouseInputEvent(EventType.MOUSE_MOVE, SimpleNamespace(x=10, y=10))
    event.current_target = chart
    chart._on_mouse_move(event)
    assert chart._tooltip_visible is False

    # 悬停期间被程序置位的状态：残留 tooltip 在移动时收起
    chart._tooltip_visible = True
    chart._on_mouse_move(event)
    assert chart._tooltip_visible is False

    # 移出仍照常隐藏 tooltip
    chart._tooltip_visible = True
    chart._on_mouse_leave(event)
    assert chart._tooltip_visible is False


# ==================== 属性 / 空数据判定 ====================


class TestStateProperties:
    def test_defaults(self):
        chart = Chart()
        assert chart.empty is None
        assert chart.show_empty is True
        assert chart.loading is False
        assert chart.error is None
        assert chart.on_retry is None

    def test_constructor_and_runtime_assignment(self):
        empty = Empty(description="空")
        retry = lambda event: None  # noqa: E731
        chart = Chart(empty=empty, show_empty=False, loading=True, error="失败", on_retry=retry)

        assert chart.empty is empty
        assert chart.show_empty is False
        assert chart.loading is True
        assert chart.error == "失败"
        assert chart.on_retry is retry

        chart.loading = False
        chart.error = None
        chart.show_empty = True
        chart.empty = None
        chart.on_retry = None
        assert chart.loading is False
        assert chart.error is None
        assert chart.show_empty is True
        assert chart.empty is None
        assert chart.on_retry is None


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({}, True),
        ({"data": []}, True),
        ({"datasets": []}, True),
        ({"datasets": [{"data": []}]}, True),
        ({"datasets": [{"data": []}, {"data": []}]}, True),
        ({"data": [1, 2, 3]}, False),
        ({"datasets": [{"data": []}, {"data": [2]}]}, False),
        ({"type": "scatter", "datasets": [{"data": [{"x": 1, "y": 2}]}]}, False),
        ({"type": "scatter", "datasets": [{"data": []}]}, True),
        ({"type": "bubble", "datasets": [{"data": [{"x": 1, "y": 2, "r": 5}]}]}, False),
    ],
)
def test_is_data_empty(kwargs, expected):
    assert Chart(**kwargs)._is_data_empty() is expected


def test_state_priority_order():
    chart = Chart()
    assert chart._resolve_state_kind() == Chart._STATE_EMPTY

    chart.loading = True
    assert chart._resolve_state_kind() == Chart._STATE_LOADING

    chart.error = "失败"
    assert chart._resolve_state_kind() == Chart._STATE_LOADING

    chart.loading = False
    assert chart._resolve_state_kind() == Chart._STATE_ERROR

    chart.error = None
    assert chart._resolve_state_kind() == Chart._STATE_EMPTY

    chart.show_empty = False
    assert chart._resolve_state_kind() is None

    chart.show_empty = True
    chart.data = [1, 2, 3]
    assert chart._resolve_state_kind() is None
