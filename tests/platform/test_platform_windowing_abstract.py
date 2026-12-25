"""测试平台层数据类型

重构后 IWindowManager 抽象基类已移除（进程级方法合并到 ISystem，
每窗口方法拆分到 IWindow）。本测试文件仅保留数据类型测试：
- MonitorInfo：显示器信息
- WindowState：窗口状态快照（用于持久化）

ISystem / IWindow 的抽象方法存在性由各自模块的测试覆盖。
"""

import inspect
from dataclasses import fields as dataclass_fields

from lyncui.core import Rect
from lyncui.platform import MonitorInfo, WindowState

# ==================== MonitorInfo 数据类 ====================


def test_monitor_info_is_dataclass():
    """MonitorInfo 应为 dataclass（自动生成 __init__/__eq__）"""
    assert hasattr(MonitorInfo, "__dataclass_fields__")


def test_monitor_info_required_fields():
    """MonitorInfo 必须包含以下必需字段"""
    field_names = {f.name for f in dataclass_fields(MonitorInfo)}
    required = {
        "handle",
        "id",
        "name",
        "is_primary",
        "work_rect",
        "monitor_rect",
    }
    assert required.issubset(field_names), f"missing: {required - field_names}"


def test_monitor_info_optional_fields_with_defaults():
    """dpi_scale 与 refresh_rate 应有默认值"""
    field_defaults = {
        f.name: f.default for f in dataclass_fields(MonitorInfo) if f.default is not inspect.Parameter.empty
    }
    assert "dpi_scale" in field_defaults
    assert "refresh_rate" in field_defaults


def test_monitor_info_construction():
    rect = Rect(0, 0, 1920, 1080)
    info = MonitorInfo(
        handle=0xDEADBEEF,
        id=0xDEADBEEF,
        name=r"\\.\DISPLAY1",
        is_primary=True,
        work_rect=rect,
        monitor_rect=rect,
    )
    assert info.handle == 0xDEADBEEF
    assert info.id == 0xDEADBEEF
    assert info.name == r"\\.\DISPLAY1"
    assert info.is_primary is True
    assert info.work_rect is rect
    assert info.monitor_rect is rect
    # 默认值
    assert info.dpi_scale == 1.0
    assert info.refresh_rate == 60


def test_monitor_info_equality():
    """dataclass 自动生成 __eq__"""
    r1 = Rect(0, 0, 1920, 1080)
    r2 = Rect(0, 0, 1920, 1080)
    a = MonitorInfo(1, 1, "X", True, r1, r1)
    b = MonitorInfo(1, 1, "X", True, r2, r2)
    assert a == b


# ==================== WindowState 数据类 ====================


def test_window_state_is_dataclass():
    assert hasattr(WindowState, "__dataclass_fields__")


def test_window_state_fields():
    """WindowState 必须包含持久化窗口状态所需的字段"""
    field_names = {f.name for f in dataclass_fields(WindowState)}
    # 关键字段必须在
    assert "show_state" in field_names or "show_cmd" in field_names, (
        f"WindowState should have a show state field, got: {field_names}"
    )


def test_window_state_construction_minimal():
    """WindowState 应支持构造：必填 x,y,width,height + 默认 show_state=1, flags=0"""
    ws = WindowState(x=100, y=50, width=800, height=600)
    assert ws.x == 100
    assert ws.y == 50
    assert ws.width == 800
    assert ws.height == 600
    # 默认值（SW_RESTORE=1）
    assert ws.show_state == 1
    assert ws.flags == 0


def test_window_state_construction_with_show_state():
    """show_state 字段应支持显式传入"""
    ws = WindowState(x=0, y=0, width=100, height=100, show_state=3)  # SW_MAXIMIZE=3
    assert ws.show_state == 3
