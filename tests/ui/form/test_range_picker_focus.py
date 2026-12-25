"""RangePicker 焦点可达性回归（审计 P1-7，GUIDE_design §3.2 / §3.8）。

覆盖：

- 挂载后注册 ``FocusManager``（Tab 可达），卸载 / teardown 后注销；
- ``request_focus`` 后绘制统一焦点环（2px 10% 外环 + 1px 语义色边框），
  ``clear_focus`` 后不再绘制；``paint_bounds()`` 按 :data:`FOCUS_RING_SPREAD` 外扩；
- error / warning 状态焦点环保留语义色；
- 键盘 Enter / Space / ArrowDown 展开面板、Esc 关闭（disabled 不响应）；
- 鼠标点击触发器后焦点落在 RangePicker 自身（指针模态下焦点环可能不可见，
  不作为失败条件）。

headless 测试：绘制记录用 ``HeadlessGraphicsContext``，焦点环检测复用
``tests/ui/_focus_ring_helpers.py``。
"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import RangePicker, Window
from lyncui.ui._focus_ring import FOCUS_RING_ALPHA, FOCUS_RING_SPREAD
from tests.ui._focus_ring_helpers import assert_ring_rect, ring_calls

_ENTER = 13
_ESCAPE = 27
_SPACE = 32
_ARROW_DOWN = 40


def _mount(headless_runner, picker, *, width=400, height=240):
    window = Window(title="T", width=width, height=height, child=picker)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window


def _render(component):
    """独立 headless 绘制上下文渲染（局部坐标，便于断言焦点环几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


class TestRangePickerFocusRegistration:
    def test_mount_registers_and_teardown_unregisters(self, headless_runner):
        picker = RangePicker()
        runner, window = _mount(headless_runner, picker)

        assert picker in window.focus_manager._focusable_components
        assert picker in window.focus_manager.focus_order()

        runner.teardown()
        assert picker not in window.focus_manager._focusable_components


class TestRangePickerFocusRing:
    def test_ring_visible_only_when_focused(self, headless_runner):
        picker = RangePicker()
        runner, window = _mount(headless_runner, picker)
        try:
            assert ring_calls(runner.pump_frame().calls) == []

            window.focus_manager.request_focus(picker)
            rings = ring_calls(runner.pump_frame().calls)
            assert len(rings) == 1
            ring = rings[0]
            color = ring["fill"] if ring.get("fill") is not None else ring["border"]
            assert color.a == FOCUS_RING_ALPHA
            # 外边界 = 组件布局矩形外扩 FOCUS_RING_SPREAD
            assert_ring_rect(
                ring,
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                picker.width + FOCUS_RING_SPREAD * 2,
                picker.effective_height + FOCUS_RING_SPREAD * 2,
            )

            window.focus_manager.clear_focus()
            assert ring_calls(runner.pump_frame().calls) == []
        finally:
            runner.teardown()

    def test_paint_bounds_expands_for_focus_ring(self):
        picker = RangePicker()
        picker.width, picker.height = 280, 32
        assert picker.paint_bounds() == pytest.approx(
            (
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                280 + FOCUS_RING_SPREAD * 2,
                32 + FOCUS_RING_SPREAD * 2,
            )
        )

    @pytest.mark.parametrize("status", ["error", "warning"])
    def test_status_ring_uses_semantic_color(self, headless_runner, status):
        """焦点环不得覆盖 error / warning 语义色。"""
        picker = RangePicker(status=status)
        _runner, window = _mount(headless_runner, picker)

        window.focus_manager.request_focus(picker)
        rings = ring_calls(_render(picker).calls)
        assert len(rings) == 1
        ring = rings[0]
        color = ring["fill"] if ring.get("fill") is not None else ring["border"]
        theme = theme_manager.current_theme
        expected = theme.error if status == "error" else theme.warning
        assert color.a == FOCUS_RING_ALPHA
        assert color.to_rgb() == expected.to_rgb()


class TestRangePickerKeyboard:
    @pytest.mark.parametrize(
        "key_code", [_ENTER, _SPACE, _ARROW_DOWN], ids=["enter", "space", "arrow_down"]
    )
    def test_key_opens_panel_and_escape_closes(self, headless_runner, key_code):
        picker = RangePicker()
        runner, window = _mount(headless_runner, picker)
        try:
            window.focus_manager.request_focus(picker)
            assert picker.panel_visible is False

            runner.press_key(key_code)
            assert picker.panel_visible is True

            runner.press_key(_ESCAPE)
            assert picker.panel_visible is False
        finally:
            runner.teardown()

    def test_disabled_does_not_open_on_key(self, headless_runner):
        picker = RangePicker(disabled=True)
        runner, window = _mount(headless_runner, picker)
        try:
            window.focus_manager.request_focus(picker)  # FocusManager 拒绝禁用组件
            assert window.focus_manager.has_focus(picker) is False

            runner.press_key(_ENTER)
            assert picker.panel_visible is False
        finally:
            runner.teardown()


class TestRangePickerMouseFocus:
    def test_click_trigger_requests_focus(self, headless_runner):
        picker = RangePicker()
        runner, window = _mount(headless_runner, picker)
        try:
            runner.click(10, int(picker.effective_height / 2))
            runner.pump_frame()

            assert window.focus_manager.get_focused() is picker
            assert picker.panel_visible is True
        finally:
            runner.teardown()
