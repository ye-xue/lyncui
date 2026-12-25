"""Tooltip / Popover 锚定气泡 characterization（B4）

先记录抽取 ``_AnchoredBubbleBase`` 前的行为基线：

- 四个方向的 placement 与气泡实际落位；
- 边缘翻转（放不下时切到对侧）与跨轴夹取；
- 翻转后的解析方向与箭头尖端 / ``paint_bounds``；
- ``open=`` 响应式开关（signal 驱动 adopt/release）。
"""

import pytest

from lyncui.core import create_signal
from lyncui.ui import Container, Popover, Positioned, Stack, Tooltip, Window
from lyncui.ui.overlay.placement import OverlaySide

pytestmark = pytest.mark.characterization


def _make_window(headless_runner, trigger, left=170, top=140):
    page = Stack(children=[Positioned(left=left, top=top, child=trigger)])
    win = Window(title="bubble", width=400, height=300, child=page)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _settle(win):
    """立即收尾显隐动画：zoom-big-fast 退场 settled 后才从宿主 release。"""
    win.animation_manager.finish_all()


def _assert_centered_on_anchor(bubble, anchor_center_x, anchor_center_y, side, gap):
    # offset 只表达主轴外扩；交叉轴由 cross_axis_align="center" 居中，不再叠加 gap
    if side in (OverlaySide.TOP, OverlaySide.BOTTOM):
        assert abs(bubble.offset_x + bubble.width / 2 - anchor_center_x) <= 1.5
    else:
        assert abs(bubble.offset_y + bubble.height / 2 - anchor_center_y) <= 1.5


def _arrow_tip(owner, bubble):
    if hasattr(bubble, "_arrow_tip_local"):
        return bubble._arrow_tip_local()
    return owner._arrow_tip_local(bubble, bubble._resolved_side)


def _assert_gap_from_anchor(bubble, anchor, side, gap):
    """主轴间距 = gap（箭头正好伸出 gap，不再退化为贴边）。"""
    x, y, w, h = anchor
    if side == OverlaySide.TOP:
        assert abs((bubble.offset_y + bubble.height) - (y - gap)) <= 1.5
    elif side == OverlaySide.BOTTOM:
        assert abs(bubble.offset_y - (y + h + gap)) <= 1.5
    elif side == OverlaySide.LEFT:
        assert abs((bubble.offset_x + bubble.width) - (x - gap)) <= 1.5
    else:
        assert abs(bubble.offset_x - (x + w + gap)) <= 1.5


def _assert_arrow_points_at_anchor(owner, bubble, anchor, side):
    """箭头尖端落在锚点朝向面板一侧的边中点。"""
    x, y, w, h = anchor
    if side == OverlaySide.TOP:
        expected = (x + w / 2, y)
    elif side == OverlaySide.BOTTOM:
        expected = (x + w / 2, y + h)
    elif side == OverlaySide.LEFT:
        expected = (x, y + h / 2)
    else:
        expected = (x + w, y + h / 2)
    tip_x, tip_y = _arrow_tip(owner, bubble)
    bx, by = bubble.get_absolute_position()
    assert abs(tip_x + bx - expected[0]) <= 1.5
    assert abs(tip_y + by - expected[1]) <= 1.5


class TestTooltipPlacement:
    @pytest.mark.parametrize(
        "position,side,relation",
        [
            ("top", OverlaySide.TOP, "above"),
            ("bottom", OverlaySide.BOTTOM, "below"),
            ("left", OverlaySide.LEFT, "left"),
            ("right", OverlaySide.RIGHT, "right"),
        ],
    )
    def test_four_directions(self, headless_runner, position, side, relation):
        tooltip = Tooltip(
            title="提示", child=Container(width=60, height=20), placement=position
        )
        win, runner = _make_window(headless_runner, tooltip)
        tooltip.show()
        runner.pump_frame()

        bubble = tooltip._overlay
        assert bubble._resolved_side is side
        _assert_centered_on_anchor(bubble, 200, 150, side, Tooltip.BUBBLE_GAP)
        _assert_gap_from_anchor(bubble, (170, 140, 60, 20), side, Tooltip.BUBBLE_GAP)
        _assert_arrow_points_at_anchor(tooltip, bubble, (170, 140, 60, 20), side)
        if relation == "above":
            assert bubble.offset_y + bubble.height <= 140
        elif relation == "below":
            assert bubble.offset_y >= 160
        elif relation == "left":
            assert bubble.offset_x + bubble.width <= 170
        else:
            assert bubble.offset_x >= 230

    def test_flip_at_top_edge(self, headless_runner):
        tooltip = Tooltip(
            title="提示", child=Container(width=60, height=20), placement="top"
        )
        win, runner = _make_window(headless_runner, tooltip, top=0)
        tooltip.show()
        runner.pump_frame()

        bubble = tooltip._overlay
        assert bubble._resolved_side is OverlaySide.BOTTOM
        assert bubble.offset_y >= 20

        tip_x, tip_y = _arrow_tip(tooltip, bubble)
        left, top, w, h = bubble.paint_bounds()
        assert left <= tip_x <= left + w
        assert top <= tip_y <= top + h

    def test_flip_at_right_edge(self, headless_runner):
        tooltip = Tooltip(
            title="提示", child=Container(width=60, height=20), placement="right"
        )
        win, runner = _make_window(headless_runner, tooltip, left=340)
        tooltip.show()
        runner.pump_frame()

        bubble = tooltip._overlay
        assert bubble._resolved_side is OverlaySide.LEFT
        assert bubble.offset_x + bubble.width <= 340


class TestPopoverPlacement:
    @pytest.mark.parametrize(
        "position,side,relation",
        [
            ("top", OverlaySide.TOP, "above"),
            ("bottom", OverlaySide.BOTTOM, "below"),
            ("left", OverlaySide.LEFT, "left"),
            ("right", OverlaySide.RIGHT, "right"),
        ],
    )
    def test_four_directions(self, headless_runner, position, side, relation):
        popover = Popover(
            title="标题",
            content="内容",
            child=Container(width=60, height=20),
            placement=position,
            width=120,
        )
        win, runner = _make_window(headless_runner, popover)
        popover.open = True
        runner.pump_frame()

        bubble = popover._overlay
        assert bubble._resolved_side is side
        _assert_centered_on_anchor(bubble, 200, 150, side, Popover.BUBBLE_GAP)
        _assert_gap_from_anchor(bubble, (170, 140, 60, 20), side, Popover.BUBBLE_GAP)
        _assert_arrow_points_at_anchor(popover, bubble, (170, 140, 60, 20), side)
        if relation == "above":
            assert bubble.offset_y + bubble.height <= 140
        elif relation == "below":
            assert bubble.offset_y >= 160
        elif relation == "left":
            assert bubble.offset_x + bubble.width <= 170
        else:
            assert bubble.offset_x >= 230

    def test_flip_and_clamp_keeps_arrow_bounds(self, headless_runner):
        # 右上角锚点：RIGHT 放不下 → 翻到 LEFT；跨轴再夹取
        popover = Popover(
            title="标题",
            content="内容",
            child=Container(width=60, height=20),
            placement="right",
            width=120,
        )
        win, runner = _make_window(headless_runner, popover, left=340, top=260)
        popover.open = True
        runner.pump_frame()

        bubble = popover._overlay
        assert bubble._resolved_side is OverlaySide.LEFT
        assert bubble.offset_x + bubble.width <= 340
        # 视口夹取：气泡不溢出窗口（含右侧视口边距）
        assert bubble.offset_y >= 0
        assert bubble.offset_y + bubble.height <= 300

        tip_x, tip_y = _arrow_tip(popover, bubble)
        left, top, w, h = bubble.paint_bounds()
        assert left <= tip_x <= left + w
        assert top <= tip_y <= top + h

    def test_outside_press_closes(self, headless_runner):
        from lyncui.core.events import EventType

        popover = Popover(
            title="标题", content="内容", child=Container(width=60, height=20)
        )
        win, runner = _make_window(headless_runner, popover)
        popover.open = True
        runner.pump_frame()
        bubble = popover._overlay

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 5, 5)
        runner.pump_frame()

        assert popover.open is False
        # 退场动画 settled 后才 release
        _settle(win)
        runner.pump_frame()
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False


class TestReactiveOpen:
    def test_tooltip_open_signal(self, headless_runner):
        open_sig, set_open = create_signal(False)
        tooltip = Tooltip(title="提示", child=Container(width=60, height=20))
        setattr(tooltip, "open", open_sig)
        win, runner = _make_window(headless_runner, tooltip)
        runner.pump_frame()

        set_open(True)
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None and bubble.visible is True

        set_open(False)
        runner.pump_frame()
        # 退场动画 settled 后才 release
        _settle(win)
        runner.pump_frame()
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False

    def test_popover_open_signal(self, headless_runner):
        open_sig, set_open = create_signal(False)
        popover = Popover(title="标题", content="内容", child=Container(width=60, height=20))
        setattr(popover, "open", open_sig)
        win, runner = _make_window(headless_runner, popover)
        runner.pump_frame()

        set_open(True)
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble is not None and bubble.visible is True

        set_open(False)
        runner.pump_frame()
        # 退场动画 settled 后才 release
        _settle(win)
        runner.pump_frame()
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False
