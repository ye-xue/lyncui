"""窗口级 / 组件级文件拖拽悬停事件测试。"""

from tiny_gui.core.events import DragEvent, DragInputEvent, EventType
from tiny_gui.ui import Text, Upload, Window


def _drag(event_type, files, x, y):
    return DragInputEvent(event_type, DragEvent(files=files, x=x, y=y), source=None)


def test_window_level_drag_callbacks_fallback(headless_runner):
    received = {"enter": [], "over": [], "leave": []}
    win = Window(
        title="T",
        width=400,
        height=300,
        child=Text("hi"),
        on_drag_enter=lambda files, x, y: received["enter"].append((files, x, y)),
        on_drag_over=lambda files, x, y: received["over"].append((files, x, y)),
        on_drag_leave=lambda: received["leave"].append(()),
    )
    runner = headless_runner(win)
    runner.pump_frame()

    win.handle_event(_drag(EventType.DRAG_ENTER, ["a.txt"], 390, 290))
    win.handle_event(_drag(EventType.DRAG_OVER, ["a.txt"], 385, 285))
    win.handle_event(_drag(EventType.DRAG_LEAVE, ["a.txt"], 385, 285))

    assert received["enter"] == [(["a.txt"], 390, 290)]
    assert received["over"] == [(["a.txt"], 385, 285)]
    assert received["leave"] == [()]


def test_upload_drag_hover_tracks_enter_over_and_leave(headless_runner):
    upload = Upload()
    win = Window(title="T", width=400, height=300, child=upload)
    runner = headless_runner(win)
    runner.pump_frame()

    assert upload._drag_hovering is False

    win.handle_event(_drag(EventType.DRAG_ENTER, ["a.txt"], 20, 20))
    assert upload._drag_hovering is True

    # 悬停目标切到窗口空白区：UI 层合成组件 LEAVE，高亮必须清除
    win.handle_event(_drag(EventType.DRAG_OVER, ["a.txt"], 390, 290))
    assert upload._drag_hovering is False

    win.handle_event(_drag(EventType.DRAG_OVER, ["a.txt"], 20, 20))
    assert upload._drag_hovering is True

    win.handle_event(_drag(EventType.DRAG_LEAVE, ["a.txt"], 20, 20))
    assert upload._drag_hovering is False
