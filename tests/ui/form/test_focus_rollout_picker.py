"""Select / Picker 焦点接入回归（P1-A 补齐：F-SEL-02 / F-SEL-03 / F-PK-01）。

覆盖：

- **Select**（F-SEL-02 / F-SEL-03）：``on_mount`` 注册 FocusManager、``on_unmount``
  注销（Tab 焦点链）；点击触发器请求键盘焦点；聚焦 / 展开时绘制统一焦点环
  （外侧 2px 描边，alpha == ``FOCUS_RING_ALPHA``），失焦且关闭时零绘制；
  ``paint_bounds`` 合并焦点环外扩；聚焦 / 失焦不改变布局尺寸；disabled 不响应。
- **Picker 家族**（F-PK-01 去重）：Picker 不再自绘焦点环，仅触发器 Input 的
  ``activeShadow`` 绘制一次（此前 Picker + Input 各画一次导致叠加 ≈19% 且
  error alpha 15≠25）；聚焦 / 失焦不影响布局。

均为 headless 测试：绘制记录用 ``HeadlessGraphicsContext``，焦点动画按 60fps
手动推进（确定性帧驱动）。
"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import DatePicker, Select, TimePicker, Window
from lyncui.ui._focus_ring import FOCUS_RING_ALPHA, FOCUS_RING_SPREAD
from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect

_OPTIONS = [
    {"label": "apple", "value": "apple"},
    {"label": "banana", "value": "banana"},
    {"label": "cherry", "value": "cherry"},
]


# ==================== 公共辅助 ====================


def _mount(headless_runner, child, width=320, height=180):
    """挂到 headless Window 并完成首帧布局（BaseLayer 给 loose 约束 → 自然尺寸）。"""
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window


def _render(component):
    """用独立 headless 绘制上下文渲染（局部坐标，便于断言焦点环几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _semi_transparent_rects(ctx):
    """半透明填充矩形（焦点环是渲染路径中唯一的半透明填充通道）。"""
    return [
        call
        for call in ctx.find_calls("draw_rectangle")
        if call["fill"] is not None and 0 < call["fill"].a < 255
    ]


def _ring_calls(ctx):
    """焦点环：统一 helper 取 alpha == FOCUS_RING_ALPHA 的描边 / 填充通道。"""
    return ring_calls(ctx.find_calls("draw_rectangle"))


def _advance(window, seconds: float) -> None:
    """按 60fps 手动推进窗口动画管理器（焦点环进度 0→1，确定性）。"""
    for _ in range(max(1, int(round(seconds * 60)))):
        window.animation_manager._process_frame(1.0 / 60.0)


# ==================== Select ====================


class TestSelectFocus:
    def test_registers_and_unregisters_focus(self, headless_runner):
        """F-SEL-03：挂载后进入 Tab 焦点链，卸载后注销。"""
        select = Select(options=_OPTIONS)
        runner, window = _mount(headless_runner, select)

        assert select in window.focus_manager._focusable_components
        assert select in window.focus_manager.focus_order()

        runner.teardown()
        assert select not in window.focus_manager._focusable_components

    def test_paints_focus_ring_only_when_focused(self, headless_runner):
        """F-SEL-02：聚焦绘制统一焦点环（2px 10% 外环），失焦零绘制。"""
        select = Select(options=_OPTIONS)
        _runner, window = _mount(headless_runner, select)

        assert _ring_calls(_render(select)) == []

        window.focus_manager.request_focus(select)
        rings = _ring_calls(_render(select))
        assert len(rings) == 1
        ring = rings[0]
        if ring.get("fill") is not None:
            assert ring["fill"].a == FOCUS_RING_ALPHA
        else:
            assert ring["border"].a == FOCUS_RING_ALPHA
        # 外边界按 FOCUS_RING_SPREAD 外扩，尺寸取触发器（=组件）布局矩形
        bounds = ring_visual_rect(ring)
        assert bounds.x == -FOCUS_RING_SPREAD
        assert bounds.y == -FOCUS_RING_SPREAD
        assert bounds.width == select.width + FOCUS_RING_SPREAD * 2
        assert bounds.height == select.effective_height + FOCUS_RING_SPREAD * 2

        window.focus_manager.clear_focus()
        assert _ring_calls(_render(select)) == []

    def test_click_trigger_requests_focus(self, headless_runner):
        """点击触发器请求键盘焦点；关闭下拉后焦点环仍保持（聚焦态独立于展开态）。"""
        select = Select(options=_OPTIONS)
        runner, window = _mount(headless_runner, select)

        runner.click(10, 10)
        assert window.focus_manager.get_focused() is select
        assert select.dropdown_open is True
        # 聚焦 + 展开共用同一个焦点环（不叠加绘制）
        assert len(_ring_calls(_render(select))) == 1

        # 再次点击触发器关闭下拉：焦点仍在 Select，环保持
        runner.click(10, 10)
        assert select.dropdown_open is False
        assert window.focus_manager.get_focused() is select
        assert len(_ring_calls(_render(select))) == 1

    def test_ring_visible_while_open_even_if_focus_moves_into_panel(self, headless_runner):
        """展开态也绘制焦点环（show_search 打开后焦点在过滤框，Select 自身失焦）。"""
        select = Select(options=_OPTIONS, show_search=True)
        _runner, window = _mount(headless_runner, select)

        select._open_dropdown()
        assert select.dropdown_open is True
        assert window.focus_manager.get_focused() is select._filter_input
        assert len(_ring_calls(_render(select))) == 1

    def test_focus_does_not_change_layout(self, headless_runner):
        """焦点环是绘制期属性：聚焦 / 失焦不改变布局尺寸。"""
        select = Select(options=_OPTIONS)
        runner, window = _mount(headless_runner, select)
        trigger = select._trigger
        assert trigger is not None
        select_size = (select.width, select.height)
        trigger_size = (trigger.width, trigger.height)

        window.focus_manager.request_focus(select)
        _render(select)
        runner.pump_frame()
        assert (select.width, select.height) == select_size
        assert (trigger.width, trigger.height) == trigger_size

        window.focus_manager.clear_focus()
        runner.pump_frame()
        assert (select.width, select.height) == select_size

    def test_disabled_is_not_focusable_and_draws_no_ring(self, headless_runner):
        select = Select(options=_OPTIONS, disabled=True)
        _runner, window = _mount(headless_runner, select)

        window.focus_manager.request_focus(select)  # 禁用不可聚焦（FocusManager 拒绝）
        assert window.focus_manager.has_focus(select) is False
        assert _ring_calls(_render(select)) == []

    def test_paint_bounds_expands_for_focus_ring(self):
        select = Select(options=_OPTIONS)
        select.width, select.height = 160, 32
        assert select.paint_bounds() == (
            -FOCUS_RING_SPREAD,
            -FOCUS_RING_SPREAD,
            160 + FOCUS_RING_SPREAD * 2,
            32 + FOCUS_RING_SPREAD * 2,
        )


# ==================== Picker 家族（焦点环去重） ====================


class TestPickerFocusRingDedup:
    @pytest.mark.parametrize("factory", [DatePicker, TimePicker], ids=["date", "time"])
    def test_single_ring_from_trigger_input(self, headless_runner, factory):
        """F-PK-01：聚焦时焦点环只出现一次（触发器 Input 的 activeShadow）。"""
        picker = factory()
        _runner, window = _mount(headless_runner, picker)
        trigger = picker._trigger_input
        assert trigger in window.focus_manager._focusable_components

        assert _ring_calls(_render(picker)) == []

        window.focus_manager.request_focus(trigger)
        _advance(window, 0.4)  # Input activeShadow 进度 0→1
        rings = _ring_calls(_render(picker))
        # 去重前：Picker 自绘环（alpha 25）+ Input activeShadow（alpha 26）= 2 个
        assert len(rings) == 1
        ring = rings[0]
        if ring.get("fill") is not None:
            assert ring["fill"].a == FOCUS_RING_ALPHA
            bounds = ring["rect"]
        else:
            assert ring["border"].a == FOCUS_RING_ALPHA
            bounds = ring_visual_rect(ring)
        assert bounds.x == -2
        assert bounds.y == -2

        window.focus_manager.clear_focus()
        _advance(window, 0.4)
        assert _ring_calls(_render(picker)) == []

    @pytest.mark.parametrize("status", ["error", "warning"])
    def test_status_ring_is_single_with_semantic_color(self, headless_runner, status):
        """F-PK-01：校验态同样只画一次，且 alpha 统一为 FOCUS_RING_ALPHA（旧 Picker
        环 error=15 / warning=25 不对称，由 Input activeShadow 接管后一致）。"""
        picker = DatePicker(status=status)
        _runner, window = _mount(headless_runner, picker)

        window.focus_manager.request_focus(picker._trigger_input)
        _advance(window, 0.4)
        rings = _ring_calls(_render(picker))
        assert len(rings) == 1
        theme = theme_manager.current_theme
        expected = theme.error if status == "error" else theme.warning
        color = rings[0].get("fill") or rings[0].get("border")
        assert color.a == FOCUS_RING_ALPHA
        assert color.to_rgb() == expected.to_rgb()

    def test_focus_does_not_change_layout(self, headless_runner):
        """聚焦 / 失焦只重绘：Picker 与触发器布局尺寸不变。"""
        picker = DatePicker()
        _runner, window = _mount(headless_runner, picker)
        trigger = picker._trigger_input
        picker_size = (picker.width, picker.height)
        trigger_size = (trigger.width, trigger.height)

        window.focus_manager.request_focus(trigger)
        _advance(window, 0.4)
        _render(picker)
        assert (picker.width, picker.height) == picker_size
        assert (trigger.width, trigger.height) == trigger_size

        window.focus_manager.clear_focus()
        _advance(window, 0.4)
        assert (picker.width, picker.height) == picker_size
        assert (trigger.width, trigger.height) == trigger_size
