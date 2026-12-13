"""DragArea（事件期窗口拖拽区域）测试

覆盖：
- 布局透明代理（父约束原样下传，尺寸取子组件）
- 阈值门控：按下不拖、位移超阈值才拖（保证双击仍可合成）
- 子组件守卫：拖拽区内的按钮 / 输入框按下不触发拖拽
- 双击最大化 / 还原
- 禁用态不拖
- barrier 浮层盖住拖拽区时，按下交给浮层而不是拖窗口（本次回归的核心场景）
"""

from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent
from tiny_gui.ui import Button, Container, DragArea, Row, SizedBox, Window
from tiny_gui.ui._metrics import DRAG_THRESHOLD


def _mouse(win, event_type, x: float, y: float, button: str = "left"):
    event = MouseInputEvent(event_type, MouseEvent(x=x, y=y, button=button))
    win.handle_event(event)
    return event


def _drag_calls(runner) -> int:
    return sum(1 for call in runner.headless_window.calls if call["method"] == "start_drag")


def _window_with(area: DragArea, width: int = 300, height: int = 200):
    return Window(title="drag", width=width, height=height, child=area)


# ==================== 布局 ====================


def test_layout_is_transparent_proxy(headless_runner):
    """父约束原样下传，自身尺寸取子组件 layout() 返回值"""
    area = DragArea(child=SizedBox(width=300, height=40))
    win = _window_with(area)
    runner = headless_runner(win)
    runner.pump_frame()

    assert (area.width, area.height) == (300, 40)
    child = area.child
    assert child is not None and (child.width, child.height) == (300, 40)


def test_default_threshold_is_metric(headless_runner):
    area = DragArea()
    assert area.effective_threshold == DRAG_THRESHOLD
    area.threshold = 10
    assert area.effective_threshold == 10.0


# ==================== 阈值门控 ====================


def test_press_without_move_does_not_drag(headless_runner):
    """按下不立刻拖：否则系统 move 循环吞掉抬起，双击永远合成不出来"""
    area = DragArea(child=SizedBox(width=300, height=40))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()

    _mouse(area.get_root_window(), EventType.MOUSE_DOWN, 50, 20)
    _mouse(area.get_root_window(), EventType.MOUSE_UP, 50, 20)

    assert _drag_calls(runner) == 0


def test_move_below_threshold_does_not_drag(headless_runner):
    area = DragArea(child=SizedBox(width=300, height=40))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, 50, 20)
    _mouse(win, EventType.MOUSE_MOVE, 50 + DRAG_THRESHOLD - 1, 20)

    assert _drag_calls(runner) == 0


def test_move_beyond_threshold_starts_drag_once(headless_runner):
    area = DragArea(child=SizedBox(width=300, height=40))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, 50, 20)
    _mouse(win, EventType.MOUSE_MOVE, 50 + DRAG_THRESHOLD + 1, 20)
    _mouse(win, EventType.MOUSE_MOVE, 90, 20)  # 拖拽返回后的残留移动不得二次拖拽

    assert _drag_calls(runner) == 1


def test_leave_clears_pending_press(headless_runner):
    """移出拖拽区后按下状态作废，后续移动不再触发拖拽"""
    area = DragArea(child=SizedBox(width=300, height=40))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, 50, 20)
    _mouse(win, EventType.MOUSE_LEAVE, 50, 20)
    _mouse(win, EventType.MOUSE_MOVE, 90, 20)

    assert _drag_calls(runner) == 0


def test_disabled_area_does_not_drag(headless_runner):
    area = DragArea(child=SizedBox(width=300, height=40), disabled=True)
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, 50, 20)
    _mouse(win, EventType.MOUSE_MOVE, 90, 20)

    assert _drag_calls(runner) == 0


# ==================== 子组件守卫 ====================


def test_button_inside_area_does_not_drag(headless_runner):
    """拖拽区里的按钮自行处理指针输入：按下 / 拖动都不拖窗口（冒泡守卫）"""
    button = Button(text="OK")
    area = DragArea(child=Row(children=[button]))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()

    x, y = button.get_absolute_position()
    px, py = x + button.width / 2, y + button.height / 2
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, px, py)
    _mouse(win, EventType.MOUSE_MOVE, px + 40, py)

    assert _drag_calls(runner) == 0


def test_text_inside_area_still_drags(headless_runner):
    """纯展示子组件（Text）不拦截拖拽：标题文字上也能拖窗口"""
    from tiny_gui.ui import Text

    area = DragArea(child=Container(width=300, height=40, child=Text("标题")))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOWN, 10, 10)
    _mouse(win, EventType.MOUSE_MOVE, 60, 10)

    assert _drag_calls(runner) == 1


# ==================== 双击最大化 ====================


def test_double_click_toggles_maximize(headless_runner):
    area = DragArea(child=SizedBox(width=300, height=40))
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOUBLE_CLICK, 50, 20)
    assert win.is_maximized() is True

    _mouse(win, EventType.MOUSE_DOUBLE_CLICK, 50, 20)
    assert win.is_maximized() is False


def test_double_click_can_be_disabled(headless_runner):
    area = DragArea(child=SizedBox(width=300, height=40), double_click_maximize=False)
    runner = headless_runner(_window_with(area))
    runner.pump_frame()
    win = area.get_root_window()

    _mouse(win, EventType.MOUSE_DOUBLE_CLICK, 50, 20)

    assert win.is_maximized() is False


# ==================== 浮层覆盖（回归：本次问题的核心场景） ====================


def test_overlay_covering_area_receives_press_instead_of_drag(headless_runner):
    """浮层盖住拖拽区时，按下交给浮层：不拖窗口（此前被 HTCAPTION 吞掉）"""
    area = DragArea(child=SizedBox(width=300, height=40))
    win = _window_with(area)
    runner = headless_runner(win)
    runner.pump_frame()

    mask = Container(width=300, height=200)
    win.show_overlay(mask, layer="modal")
    runner.pump_frame()

    _mouse(win, EventType.MOUSE_DOWN, 50, 20)
    _mouse(win, EventType.MOUSE_MOVE, 90, 20)

    assert _drag_calls(runner) == 0


# ==================== 公开面 ====================


def test_static_drag_region_api_removed():
    """场景式（静态 HTCAPTION）拖拽区 API 已删除，避免浮层再次被吞事件"""
    assert not hasattr(Window, "set_drag_region")
    assert not hasattr(Window, "clear_drag_region")
