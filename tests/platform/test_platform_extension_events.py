"""测试平台层扩展新增的事件类型

覆盖 Phase 1 抽象层为以下场景定义的事件：
- 文件拖放（DropFilesEvent / DROP_FILES）
- 拖拽悬停（DragEvent / DRAG_ENTER / DRAG_OVER / DRAG_LEAVE）
- DPI 变化（DpiChangedEvent / DPI_CHANGED）
- 显示器变化（MonitorChangedEvent / MONITOR_CHANGED）
- 应用前后台（APP_FOREGROUND / APP_BACKGROUND）
- 窗口焦点（WINDOW_FOCUS / WINDOW_BLUR）
- 窗口销毁（WINDOW_DESTROY）

数据类遵循现有 MouseEvent/WindowEvent 的不可变约定
（__slots__ + __setattr__ 抛 AttributeError）。
"""

import pytest

from tiny_gui.core.events import (
    DpiChangedEvent,
    DpiChangedInputEvent,
    DragEvent,
    DragInputEvent,
    DropFilesEvent,
    DropFilesInputEvent,
    Event,
    EventType,
    MonitorChangedEvent,
    MonitorChangedInputEvent,
    WindowEvent,
    WindowInputEvent,
)

# ==================== EventType 枚举值存在性 ====================


def test_event_type_drop_files_exists():
    assert EventType.DROP_FILES is not None


def test_event_type_drag_hover_exists():
    assert EventType.DRAG_ENTER is not None
    assert EventType.DRAG_OVER is not None
    assert EventType.DRAG_LEAVE is not None


def test_event_type_dpi_changed_exists():
    assert EventType.DPI_CHANGED is not None


def test_event_type_monitor_changed_exists():
    assert EventType.MONITOR_CHANGED is not None


def test_event_type_app_foreground_exists():
    assert EventType.APP_FOREGROUND is not None


def test_event_type_app_background_exists():
    assert EventType.APP_BACKGROUND is not None


def test_event_type_window_focus_exists():
    assert EventType.WINDOW_FOCUS is not None


def test_event_type_window_blur_exists():
    assert EventType.WINDOW_BLUR is not None


def test_event_type_window_destroy_exists():
    assert EventType.WINDOW_DESTROY is not None


def test_event_type_window_move_exists():
    """WM_MOVE 触发的事件类型（虽然不在新需求列表，但与 WINDOW_RESIZE 一起被修复）"""
    assert EventType.WINDOW_MOVE is not None


# ==================== DropFilesEvent ====================


def test_drop_files_event_creation_with_defaults():
    ev = DropFilesEvent()
    assert ev.files == []
    assert ev.x == 0
    assert ev.y == 0


def test_drop_files_event_creation_with_args():
    files = [r"C:\a.txt", r"D:\b.png"]
    ev = DropFilesEvent(files=files, x=120, y=80)
    assert ev.files == files
    assert ev.x == 120
    assert ev.y == 80


def test_drop_files_event_files_list_is_copied():
    """DropFilesEvent 应复制 files 列表，避免外部修改影响事件数据"""
    src = ["a.txt", "b.txt"]
    ev = DropFilesEvent(files=src)
    src.append("c.txt")  # 外部修改
    assert ev.files == ["a.txt", "b.txt"]  # 事件数据不变


def test_drop_files_event_immutable():
    ev = DropFilesEvent(["a"], 10, 20)
    with pytest.raises(AttributeError):
        ev.x = 999
    with pytest.raises(AttributeError):
        ev.files = []


def test_drop_files_event_immutable_delattr():
    ev = DropFilesEvent(["a"], 10, 20)
    with pytest.raises(AttributeError):
        del ev.y


def test_drop_files_event_has_slots():
    """__slots__ 应阻止新增属性"""
    ev = DropFilesEvent()
    with pytest.raises(AttributeError):
        ev.new_attr = 1


# ==================== DragEvent ====================


def test_drag_event_creation_and_files_copy():
    src = ["a.txt", "b.txt"]
    ev = DragEvent(files=src, x=12, y=34)
    src.append("c.txt")
    assert ev.files == ["a.txt", "b.txt"]
    assert (ev.x, ev.y) == (12, 34)


def test_drag_event_immutable():
    ev = DragEvent(["a.txt"], 1, 2)
    with pytest.raises(AttributeError):
        ev.x = 9
    with pytest.raises(AttributeError):
        ev.files = []


def test_drag_input_event_wrapper():
    data = DragEvent(["a.txt"], 5, 6)
    ev = DragInputEvent(EventType.DRAG_ENTER, data)
    assert ev.type == EventType.DRAG_ENTER
    assert ev.drag is data
    assert (ev.raw_x, ev.raw_y) == (5.0, 6.0)
    assert issubclass(DragInputEvent, Event)


# ==================== DpiChangedEvent ====================


def test_dpi_changed_event_creation():
    ev = DpiChangedEvent(old_dpi=96, new_dpi=192, scale=2.0)
    assert ev.old_dpi == 96
    assert ev.new_dpi == 192
    assert ev.scale == 2.0
    assert ev.width is None
    assert ev.height is None


def test_dpi_changed_event_carries_logical_client_size():
    ev = DpiChangedEvent(96, 144, 1.5, width=500, height=400)
    assert ev.width == 500
    assert ev.height == 400


def test_dpi_changed_event_immutable():
    ev = DpiChangedEvent(96, 144, 1.5)
    with pytest.raises(AttributeError):
        ev.new_dpi = 96


def test_dpi_changed_event_immutable_delattr():
    ev = DpiChangedEvent(96, 144, 1.5)
    with pytest.raises(AttributeError):
        del ev.scale


def test_dpi_changed_event_has_slots():
    ev = DpiChangedEvent(96, 144, 1.5)
    with pytest.raises(AttributeError):
        ev.extra = "nope"


# ==================== MonitorChangedEvent ====================


def test_monitor_changed_event_creation_with_defaults():
    ev = MonitorChangedEvent()
    assert ev.monitor_handle is None
    assert ev.reason == "window_moved"


def test_monitor_changed_event_creation_with_args():
    handle = 0x12345
    ev = MonitorChangedEvent(monitor_handle=handle, reason="display_change")
    assert ev.monitor_handle == handle
    assert ev.reason == "display_change"


def test_monitor_changed_event_immutable():
    ev = MonitorChangedEvent(0x1, "window_moved")
    with pytest.raises(AttributeError):
        ev.reason = "tampered"


def test_monitor_changed_event_immutable_delattr():
    ev = MonitorChangedEvent(0x1, "window_moved")
    with pytest.raises(AttributeError):
        del ev.monitor_handle


def test_monitor_changed_event_has_slots():
    ev = MonitorChangedEvent()
    with pytest.raises(AttributeError):
        ev.new_field = 1


# ==================== Typed Event Wrappers ====================


def test_drop_files_event_type_wrapper():
    data = DropFilesEvent(["a.txt"], 50, 60)
    ev = DropFilesInputEvent(EventType.DROP_FILES, data)
    assert ev.type == EventType.DROP_FILES
    assert ev.drop is data
    assert not hasattr(ev, "get_data")


def test_dpi_changed_event_type_wrapper():
    data = DpiChangedEvent(96, 192, 2.0)
    ev = DpiChangedInputEvent(EventType.DPI_CHANGED, data)
    assert ev.type == EventType.DPI_CHANGED
    assert ev.dpi is data
    assert not hasattr(ev, "get_data")


def test_monitor_changed_event_type_wrapper():
    data = MonitorChangedEvent(0x1, "window_moved")
    ev = MonitorChangedInputEvent(EventType.MONITOR_CHANGED, data)
    assert ev.type == EventType.MONITOR_CHANGED
    assert ev.monitor is data
    assert not hasattr(ev, "get_data")


def test_event_wrapper_inherits_event():
    """所有 *EventType 包装类都是 Event 的子类（事件流可统一处理）"""
    assert issubclass(DropFilesInputEvent, Event)
    assert issubclass(DpiChangedInputEvent, Event)
    assert issubclass(MonitorChangedInputEvent, Event)


# ==================== 与 WindowInputEvent 一致性 ====================


def test_window_move_event_via_existing_wrapper():
    """WM_MOVE 复用现有 WindowEvent 数据类（包含 x/y 字段）"""
    win = WindowEvent(x=100, y=200)
    ev = WindowInputEvent(EventType.WINDOW_MOVE, win)
    assert ev.type == EventType.WINDOW_MOVE
    assert ev.window.x == 100
    assert ev.window.y == 200
    assert not hasattr(ev, "get_data")


def test_window_destroy_event_via_existing_wrapper():
    """WINDOW_DESTROY 复用 WindowEvent（无 width/height/x/y 数据，仅作信号）"""
    win = WindowEvent()
    ev = WindowInputEvent(EventType.WINDOW_DESTROY, win)
    assert ev.type == EventType.WINDOW_DESTROY
