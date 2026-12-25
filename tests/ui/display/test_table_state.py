"""Table 空 / 加载 / 错误三态测试（审计 F-TB-01 / F-TB-02 / F-TB-03，GUIDE_design §3.4）。

覆盖：

- 默认空态：``empty_tip=None`` 也绘制「暂无数据」（对齐 antd ``emptyText``）；
- ``show_empty=False`` 保留 opt-out（零绘制）；
- ``empty_tip`` dict 扩展 ``text`` / ``icon`` / ``details``，字号走主题令牌 /
  ``empty_metrics()``（与 ``Empty`` 同一空态口径）；
- ``loading=True``：状态子视图居中 Spin（``draw_arc``），表格尺寸不变，行保持绘制，
  但行点击 / hover / 滚轮被阻断；
- ``error="..."``：Alert 标题 + 重试按钮；``bg_container`` 覆盖 body 遮住陈旧行，
  行不可点、重试可点；
- 运行期清除 loading / error 后恢复正常行渲染与交互；
- 空 → 有数据切换：空态消失、行出现；
- 优先级 loading > error。

测试统一把 Table 放进 ``SizedBox(400x300)``（tight 约束）以获得稳定的 body 区域，
并使用 ``headless_runner`` 驱动真实布局 / 命中 / 事件 / 绘制链路。
"""

from typing import List, Tuple

from lyncui.core.events import EventType
from lyncui.theme import theme_manager
from lyncui.ui import Button, SizedBox, Window
from lyncui.ui._metrics import empty_metrics
from lyncui.ui.display.virtual_table import Table, TableColumn


def _columns() -> List[TableColumn]:
    return [TableColumn(data_index="name", title="Name", width=120)]


def _rows(count: int = 3) -> List[dict]:
    return [{"key": str(i), "name": f"row{i}"} for i in range(count)]


def _mount(headless_runner, table: Table, width: int = 400, height: int = 300):
    """把 Table 放进 tight 尺寸容器后挂到窗口，返回 (runner, ctx)。"""
    box = SizedBox(width=width, height=height, child=table)
    window = Window(title="T", width=width, height=height, child=box)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx


def _row_center(table: Table, row_idx: int = 0) -> Tuple[int, int]:
    """第 row_idx 行首列中心的窗口绝对坐标（用于模拟行点击）。"""
    x, y = table.get_absolute_position()
    return int(x + 60), int(y + table._header_height + table._row_height * (row_idx + 0.5))


def _walk(component):
    """递归收集组件子树（含 virtual_children，如 Spin 包裹的 child）。"""
    found = [component]
    for child in list(component._children) + list(component.virtual_children):
        found.extend(_walk(child))
    return found


def _find_buttons(component) -> List[Button]:
    return [child for child in _walk(component) if isinstance(child, Button)]


# ==================== 默认空态 / opt-out / 扩展键 ====================


def test_default_empty_state_renders_antd_empty_text(headless_runner):
    """F-TB-01：empty_tip=None 时默认绘制「暂无数据」（不再零绘制）。"""
    table = Table(columns=_columns(), data_source=[])
    _runner, ctx = _mount(headless_runner, table)

    assert "Name" in ctx.texts()
    assert "暂无数据" in ctx.texts()
    assert table._state_view is None  # 空态仍是绘制型，不占状态子视图


def test_show_empty_false_is_opt_out(headless_runner):
    """show_empty=False 时不绘制空态文案（保留 opt-out）。"""
    table = Table(columns=_columns(), data_source=[], show_empty=False)
    _runner, ctx = _mount(headless_runner, table)

    assert "暂无数据" not in ctx.texts()
    assert "Name" in ctx.texts()


def test_empty_tip_dict_renders_icon_text_and_details_with_tokens(headless_runner):
    """empty_tip dict 三通道：icon / text / details，字号走主题令牌。"""
    table = Table(
        columns=_columns(),
        data_source=[],
        empty_tip={"text": "没有匹配结果", "icon": "X", "details": "调整筛选条件"},
    )
    _runner, ctx = _mount(headless_runner, table)
    texts = ctx.texts()

    assert "X" in texts
    assert "没有匹配结果" in texts
    assert "调整筛选条件" in texts

    theme = theme_manager.current_theme
    icon_call = next(call for call in ctx.find_calls("draw_text") if call["text"] == "X")
    details_call = next(
        call for call in ctx.find_calls("draw_text") if call["text"] == "调整筛选条件"
    )
    # 图标字号 / 颜色与 Empty、draw_empty_state 同源（审计附录 D 空态通道统一）
    assert icon_call["font"].size == empty_metrics()["icon_size"]
    assert details_call["font"].size == theme.font_size_sm
    # 颜色取主题令牌，不硬编码
    assert icon_call["color"] == theme.text_quaternary


# ==================== loading ====================


def test_loading_renders_spinner_keeps_size_and_rows(headless_runner):
    """F-TB-02：loading 显示 Spin（draw_arc），表格尺寸不变，行保持绘制（antd 风格）。"""
    table = Table(columns=_columns(), data_source=_rows(3))
    runner, _ctx = _mount(headless_runner, table)
    size_before = (table.width, table.height)

    table.loading = True
    ctx = runner.pump_frame()

    assert table._state_view is not None
    assert (table.width, table.height) == size_before
    assert ctx.method_count("draw_arc") >= 1
    # 行保持可见（只叠加指示器，不遮行）
    assert "row0" in ctx.texts()


def test_loading_blocks_row_click_hover_and_wheel(headless_runner):
    """loading 期间行点击 / hover / 滚轮全部不生效，光标恢复箭头态。"""
    clicks: List[int] = []
    table = Table(
        columns=_columns(),
        data_source=_rows(20),
        on_row_click=lambda row_idx, row_data: clicks.append(row_idx),
    )
    runner, _ctx = _mount(headless_runner, table)
    x, y = _row_center(table)
    assert table.max_scroll > 0  # 需要滚动才有滚轮语义

    table.loading = True
    runner.pump_frame()
    runner.click(x, y)
    runner.move_mouse(x, y)
    runner.dispatch_mouse(EventType.MOUSE_WHEEL, x, y, wheel_delta=-120)

    assert clicks == []
    assert table._hovered_row == -1
    assert table.scroll_offset == 0

    # 清除 loading 后 hover / 滚轮恢复（证明上面的「不生效」不是空转）
    table.loading = False
    runner.pump_frame()
    runner.move_mouse(x, y)
    assert table._hovered_row >= 0
    runner.dispatch_mouse(EventType.MOUSE_WHEEL, x, y, wheel_delta=-120)
    assert table.scroll_offset > 0


# ==================== error + retry ====================


def test_error_covers_rows_renders_title_and_retry_click(headless_runner):
    """F-TB-03：错误态绘制标题 + 重试按钮；bg_container 盖住行；行不可点、重试可点。"""
    retries: List[int] = []
    clicks: List[int] = []
    table = Table(
        columns=_columns(),
        data_source=_rows(3),
        on_row_click=lambda row_idx, row_data: clicks.append(row_idx),
        on_retry=lambda event: retries.append(1),
    )
    runner, _ctx = _mount(headless_runner, table)

    table.error = "加载失败"
    ctx = runner.pump_frame()
    calls = ctx.calls

    assert "加载失败" in ctx.texts()
    buttons = _find_buttons(table._state_view)
    assert len(buttons) == 1

    # 覆盖矩形：bg_container 填充 body，且绘制发生在数据行之后（遮住陈旧行）
    theme = theme_manager.current_theme
    row_text_idx = next(
        idx
        for idx, call in enumerate(calls)
        if call["method"] == "draw_text" and call["text"] == "row0"
    )
    cover_entries = [
        (idx, call["rect"])
        for idx, call in enumerate(calls)
        if call["method"] == "draw_rectangle"
        and call["fill"] == theme.bg_container
        and call["rect"].y == table._header_height
    ]
    assert cover_entries, "error 态未用 bg_container 覆盖 body"
    cover_idx, cover_rect = cover_entries[-1]
    assert cover_idx > row_text_idx
    assert cover_rect.x == 0
    assert cover_rect.width == table.width
    assert cover_rect.height > 0

    # 行点击被阻断
    row_x, row_y = _row_center(table)
    runner.click(row_x, row_y)
    assert clicks == []

    # 重试按钮可点击并回调（回调接收原生 Event）
    button = buttons[0]
    bx, by = button.get_absolute_position()
    runner.click(int(bx + button.width / 2), int(by + button.height / 2))
    assert retries == [1]
    assert clicks == []


def test_error_without_retry_has_no_button(headless_runner):
    """未提供 on_retry 时错误态无重试按钮（只有文本通道）。"""
    table = Table(columns=_columns(), data_source=_rows(2), error="加载失败")
    runner, ctx = _mount(headless_runner, table)

    assert "加载失败" in ctx.texts()
    assert _find_buttons(table._state_view) == []


def test_on_retry_replacement_rebuilds_error_view(headless_runner):
    """运行期替换 on_retry 后，旧按钮回调被新回调替换（状态视图重建）。"""
    old_retries: List[int] = []
    new_retries: List[int] = []
    table = Table(
        columns=_columns(),
        data_source=_rows(2),
        error="加载失败",
        on_retry=lambda event: old_retries.append(1),
    )
    runner, _ctx = _mount(headless_runner, table)

    table.on_retry = lambda event: new_retries.append(1)
    runner.pump_frame()
    button = _find_buttons(table._state_view)[0]
    bx, by = button.get_absolute_position()
    runner.click(int(bx + button.width / 2), int(by + button.height / 2))

    assert new_retries == [1]
    assert old_retries == []


# ==================== 状态清除 / 优先级 / 数据切换 ====================


def test_runtime_clear_loading_and_error_restores_row_interaction(headless_runner):
    """运行期清除 loading / error 后恢复正常行渲染与行点击。"""
    clicks: List[int] = []
    table = Table(
        columns=_columns(),
        data_source=_rows(3),
        on_row_click=lambda row_idx, row_data: clicks.append(row_idx),
    )
    runner, _ctx = _mount(headless_runner, table)
    x, y = _row_center(table)

    table.loading = True
    runner.pump_frame()
    table.loading = False
    ctx = runner.pump_frame()
    assert table._state_view is None
    assert ctx.method_count("draw_arc") == 0
    assert "row0" in ctx.texts()
    runner.click(x, y)
    assert clicks == [0]

    table.error = "加载失败"
    runner.pump_frame()
    table.error = None
    ctx = runner.pump_frame()
    assert table._state_view is None
    assert "加载失败" not in ctx.texts()
    runner.click(x, y)
    assert clicks == [0, 0]


def test_loading_has_priority_over_error(headless_runner):
    """优先级 loading > error：两者同时存在时只显示 Spin，清除 loading 后回到 error。"""
    table = Table(columns=_columns(), data_source=_rows(2), error="加载失败")
    runner, ctx = _mount(headless_runner, table)
    assert "加载失败" in ctx.texts()

    table.loading = True
    ctx = runner.pump_frame()
    assert ctx.method_count("draw_arc") >= 1
    assert "加载失败" not in ctx.texts()

    table.loading = False
    ctx = runner.pump_frame()
    assert "加载失败" in ctx.texts()


def test_empty_to_data_switch_removes_empty_state(headless_runner):
    """空 → 有数据：空态消失、行出现。"""
    table = Table(columns=_columns(), data_source=[])
    runner, ctx = _mount(headless_runner, table)
    assert "暂无数据" in ctx.texts()

    table.data_source = _rows(2)
    ctx = runner.pump_frame()

    assert "暂无数据" not in ctx.texts()
    assert "row0" in ctx.texts()
    assert "row1" in ctx.texts()
