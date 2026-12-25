"""
事件系统核心类型定义
定义平台无关的事件数据结构和类型枚举

注意：本模块仅提供事件数据结构和类型定义。
事件处理通过组件的 handle_event() 方法实现冒泡机制，
由 WindowsWindow 负责 Windows 消息转换和事件投递。
"""

from abc import ABC
from enum import Enum, auto
from typing import Any, List, Literal, Optional, final


class EventType(Enum):
    """事件类型枚举"""

    # 鼠标事件
    MOUSE_DOWN = auto()
    MOUSE_UP = auto()
    MOUSE_CLICK = auto()
    MOUSE_DOUBLE_CLICK = auto()
    MOUSE_TRIPLE_CLICK = auto()
    MOUSE_MOVE = auto()
    MOUSE_ENTER = auto()
    MOUSE_LEAVE = auto()
    MOUSE_WHEEL = auto()
    CONTEXT_MENU = auto()

    # 键盘事件
    KEY_DOWN = auto()
    KEY_UP = auto()
    KEY_PRESS = auto()
    MODIFIERS_CHANGED = auto()
    CHAR_INPUT = auto()
    IME_COMPOSITION_START = auto()
    IME_PREEDIT = auto()
    IME_COMPOSITION_END = auto()

    # 焦点事件
    FOCUS_IN = auto()
    FOCUS_OUT = auto()

    # 滚动事件
    SCROLL = auto()

    # 窗口事件
    WINDOW_CLOSE = auto()
    WINDOW_DESTROY = auto()
    WINDOW_RESIZE = auto()
    WINDOW_MOVE = auto()
    WINDOW_FOCUS = auto()
    WINDOW_BLUR = auto()
    WINDOW_MINIMIZE = auto()
    WINDOW_MAXIMIZE = auto()
    WINDOW_RESTORE = auto()

    # 应用前后台事件
    APP_FOREGROUND = auto()
    APP_BACKGROUND = auto()

    # 显示器/DPI 事件
    MONITOR_CHANGED = auto()
    DPI_CHANGED = auto()

    # 拖放事件
    DRAG_ENTER = auto()
    DRAG_OVER = auto()
    DRAG_LEAVE = auto()
    DROP_FILES = auto()

    # 绘制事件
    PAINT = auto()

    # 自定义事件
    CUSTOM = auto()


class _Immutable:
    """不可变事件数据基类：赋值/删除字段抛 AttributeError。"""

    __slots__ = ()

    def __setattr__(self, name, value):
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __delattr__(self, name):
        raise AttributeError(f"{type(self).__name__} is immutable")


@final
class MouseEvent(_Immutable):
    """鼠标事件数据（不可变）

    注意：此类是冻结的（frozen），创建后不能修改任何字段。
    这确保了事件数据的完整性，防止在事件处理过程中意外修改坐标等核心数据。
    """

    __final__ = True

    __slots__ = ("x", "y", "button", "click_count", "wheel_delta", "wheel_delta_horizontal", "shift", "ctrl", "alt")

    x: int
    y: int
    button: Literal["left", "right", "middle"]
    click_count: int
    wheel_delta: int
    wheel_delta_horizontal: int
    shift: bool
    ctrl: bool
    alt: bool

    def __init__(
        self,
        x: int,
        y: int,
        button: Literal["left", "right", "middle"] = "left",
        click_count: int = 1,
        wheel_delta: int = 0,
        wheel_delta_horizontal: int = 0,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
    ):
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)
        object.__setattr__(self, "button", button)
        object.__setattr__(self, "click_count", click_count)
        object.__setattr__(self, "wheel_delta", wheel_delta)
        object.__setattr__(self, "wheel_delta_horizontal", wheel_delta_horizontal)
        object.__setattr__(self, "shift", shift)
        object.__setattr__(self, "ctrl", ctrl)
        object.__setattr__(self, "alt", alt)


    @property
    def is_left_button(self) -> bool:
        return self.button == "left"

    @property
    def is_right_button(self) -> bool:
        return self.button == "right"

    def copy_with(self, **kwargs):
        """创建一个新实例，带有指定的字段更新"""
        return MouseEvent(
            x=kwargs.get("x", self.x),
            y=kwargs.get("y", self.y),
            button=kwargs.get("button", self.button),
            click_count=kwargs.get("click_count", self.click_count),
            wheel_delta=kwargs.get("wheel_delta", self.wheel_delta),
            wheel_delta_horizontal=kwargs.get("wheel_delta_horizontal", self.wheel_delta_horizontal),
            shift=kwargs.get("shift", self.shift),
            ctrl=kwargs.get("ctrl", self.ctrl),
            alt=kwargs.get("alt", self.alt),
        )


@final
class KeyEvent(_Immutable):
    """键盘事件数据（不可变）

    注意：此类是冻结的（frozen），创建后不能修改任何字段。
    这确保了按键信息的完整性，防止在事件处理过程中被篡改。
    """

    __final__ = True

    __slots__ = ("key_code", "char", "ctrl", "shift", "alt", "repeat", "is_synthetic")

    key_code: int
    char: Optional[str]
    ctrl: bool
    shift: bool
    alt: bool
    repeat: bool
    is_synthetic: bool

    def __init__(
        self,
        key_code: int,
        char: Optional[str] = None,
        ctrl: bool = False,
        shift: bool = False,
        alt: bool = False,
        repeat: bool = False,
        is_synthetic: bool = False,
    ):
        object.__setattr__(self, "key_code", key_code)
        object.__setattr__(self, "char", char)
        object.__setattr__(self, "ctrl", ctrl)
        object.__setattr__(self, "shift", shift)
        object.__setattr__(self, "alt", alt)
        object.__setattr__(self, "repeat", repeat)
        object.__setattr__(self, "is_synthetic", is_synthetic)


    @property
    def is_ctrl_pressed(self) -> bool:
        return self.ctrl

    @property
    def is_shift_pressed(self) -> bool:
        return self.shift

    @property
    def key_name(self) -> str:
        """获取按键名称（如 'A', 'Enter', 'Backspace' 等）"""
        key_names = {
            8: "Backspace",
            9: "Tab",
            13: "Enter",
            16: "Shift",
            17: "Ctrl",
            18: "Alt",
            20: "CapsLock",
            27: "Escape",
            32: "Space",
            33: "PageUp",
            34: "PageDown",
            35: "End",
            36: "Home",
            37: "ArrowLeft",
            38: "ArrowUp",
            39: "ArrowRight",
            40: "ArrowDown",
            45: "Insert",
            46: "Delete",
            91: "Meta",
            96: "Numpad0",
            97: "Numpad1",
            98: "Numpad2",
            99: "Numpad3",
            100: "Numpad4",
            101: "Numpad5",
            102: "Numpad6",
            103: "Numpad7",
            104: "Numpad8",
            105: "Numpad9",
            106: "NumpadMultiply",
            107: "NumpadAdd",
            109: "NumpadSubtract",
            110: "NumpadDecimal",
            111: "NumpadDivide",
            186: ";",
            187: "=",
            188: ",",
            189: "-",
            190: ".",
            191: "/",
            192: "`",
            219: "[",
            220: "\\",
            221: "]",
            222: "'",
            112: "F1",
            113: "F2",
            114: "F3",
            115: "F4",
            116: "F5",
            117: "F6",
            118: "F7",
            119: "F8",
            120: "F9",
            121: "F10",
            122: "F11",
            123: "F12",
        }

        if self.key_code in key_names:
            return key_names[self.key_code]

        if 65 <= self.key_code <= 90:
            return chr(self.key_code)
        elif 48 <= self.key_code <= 57:
            return chr(self.key_code)

        return f"Key_{self.key_code}"

    @property
    def character(self) -> Optional[str]:
        """获取实际输入的字符（考虑修饰键）"""
        if self.char:
            return self.char

        if (
            65 <= self.key_code <= 90
            or 48 <= self.key_code <= 57
            or (32 <= self.key_code <= 47 and self.key_code not in [37, 38, 39, 40])
            or 58 <= self.key_code <= 64
            or 91 <= self.key_code <= 96
            or 123 <= self.key_code <= 126
        ):
            char = chr(self.key_code)
            if self.shift and 97 <= self.key_code <= 122:
                return char.upper()
            return char

        return None


class ModifiersEvent(_Immutable):
    """修饰键状态快照（不可变）"""

    __slots__ = ("ctrl", "shift", "alt")

    ctrl: bool
    shift: bool
    alt: bool

    def __init__(self, ctrl: bool = False, shift: bool = False, alt: bool = False):
        object.__setattr__(self, "ctrl", ctrl)
        object.__setattr__(self, "shift", shift)
        object.__setattr__(self, "alt", alt)


class WindowEvent(_Immutable):
    """窗口事件数据（不可变）"""

    __slots__ = ("width", "height", "x", "y")

    width: Optional[int]
    height: Optional[int]
    x: Optional[int]
    y: Optional[int]

    def __init__(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
    ):
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)



class FocusEvent(_Immutable):
    """焦点事件数据（不可变）"""

    __slots__ = ("component", "related_target")

    component: Any
    related_target: Any

    def __init__(self, component: Any = None, related_target: Any = None):
        object.__setattr__(self, "component", component)
        object.__setattr__(self, "related_target", related_target)



class ScrollEvent(_Immutable):
    """滚动事件数据（不可变）"""

    __slots__ = ("scroll_offset", "max_scroll", "viewport_size", "content_size", "direction")

    scroll_offset: float
    max_scroll: float
    viewport_size: float
    content_size: float
    direction: str

    def __init__(
        self,
        scroll_offset: float = 0.0,
        max_scroll: float = 0.0,
        viewport_size: float = 0.0,
        content_size: float = 0.0,
        direction: str = "vertical",
    ):
        object.__setattr__(self, "scroll_offset", scroll_offset)
        object.__setattr__(self, "max_scroll", max_scroll)
        object.__setattr__(self, "viewport_size", viewport_size)
        object.__setattr__(self, "content_size", content_size)
        object.__setattr__(self, "direction", direction)



class DropFilesEvent(_Immutable):
    """文件拖放事件数据（不可变）

    x/y 为客户区逻辑像素坐标，files 为拖入文件的绝对路径列表。
    """

    __slots__ = ("files", "x", "y")

    files: List[str]
    x: int
    y: int

    def __init__(self, files: Optional[List[str]] = None, x: int = 0, y: int = 0):
        object.__setattr__(self, "files", list(files) if files is not None else [])
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)


class DragEvent(_Immutable):
    """拖拽悬停事件数据（不可变）

    files 为当前拖入的文件路径列表，x/y 为客户区逻辑像素坐标。
    """

    __slots__ = ("files", "x", "y")

    files: List[str]
    x: int
    y: int

    def __init__(self, files: Optional[List[str]] = None, x: int = 0, y: int = 0):
        object.__setattr__(self, "files", list(files) if files is not None else [])
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)



class DpiChangedEvent(_Immutable):
    """DPI 变化事件数据（不可变）

    由 WM_DPICHANGED 触发，old_dpi 为变化前 DPI，new_dpi 为变化后 DPI，
    scale 为新 DPI 相对 96 的缩放比（new_dpi / 96.0）。
    建议的新窗口矩形已在窗口过程中同步应用；``width`` / ``height`` 为应用后
    客户区的逻辑尺寸（含自定义缩放），后端无法提供时为 ``None``。
    """

    __slots__ = ("old_dpi", "new_dpi", "scale", "width", "height")

    old_dpi: int
    new_dpi: int
    scale: float
    width: Optional[int]
    height: Optional[int]

    def __init__(
        self,
        old_dpi: int,
        new_dpi: int,
        scale: float,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ):
        object.__setattr__(self, "old_dpi", old_dpi)
        object.__setattr__(self, "new_dpi", new_dpi)
        object.__setattr__(self, "scale", scale)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)



class MonitorChangedEvent(_Immutable):
    """显示器变化事件数据（不可变）

    reason 取值：
    - "window_moved": 窗口被移动到不同的显示器
    - "display_change": 系统显示器配置发生变化（WM_DISPLAYCHANGE）

    ``monitor_handle`` 承载显示器 ID（与 ``MonitorInfo.id`` 一致，可传给
    ``get_system().get_monitor_info(id)``）；字段名保留历史命名以兼容既有调用。
    """

    __slots__ = ("monitor_handle", "reason")

    monitor_handle: Any
    reason: str

    def __init__(self, monitor_handle: Any = None, reason: str = "window_moved"):
        object.__setattr__(self, "monitor_handle", monitor_handle)
        object.__setattr__(self, "reason", reason)



class Event(ABC):
    """事件基类"""

    CAPTURING_PHASE = 1
    AT_TARGET = 2
    BUBBLING_PHASE = 3

    def __init__(self, event_type: EventType, source=None, target=None):
        self.type = event_type
        self.source = source
        self.target = target
        self._current_target: Any = None
        self._event_phase = Event.AT_TARGET
        self._handled = False
        self._stopped = False
        # 系统传入的窗口客户区坐标（逻辑像素）。
        # 对于非空间事件（Key/Focus/Scroll/Paint/Custom 等）保持默认 0.0，
        # 空间事件（Mouse/DropFiles）由子类在构造时填充。
        self.raw_x: float = 0.0
        self.raw_y: float = 0.0

    def stop_propagation(self):
        """停止事件传播（阻止冒泡）"""
        self._stopped = True

    def prevent_default(self):
        """阻止默认行为"""
        self._handled = True

    @property
    def current_target(self):
        return self._current_target

    @current_target.setter
    def current_target(self, component):
        self._current_target = component

    @property
    def local_x(self) -> float:
        """相对于 current_target 的局部 X 坐标（raw_x - current_target 的绝对 X）。

        在事件捕获/目标/冒泡三阶段中，随 current_target 切换自动反映
        当前组件的局部坐标系，无需 handler 自行减法。current_target 为
        None 时退化为 raw_x（相对窗口根）。

        绝对坐标经 get_absolute_position() 按需刷新，不依赖可能过期的
        惰性缓存 x/y。
        """
        ct = self._current_target
        if ct is None:
            return self.raw_x
        abs_x, _ = ct.get_absolute_position()
        visual_x, _ = self._visual_paint_offset(ct)
        return self.raw_x - float(abs_x) - float(visual_x)

    @property
    def local_y(self) -> float:
        """相对于 current_target 的局部 Y 坐标（raw_y - current_target 的绝对 Y）。"""
        ct = self._current_target
        if ct is None:
            return self.raw_y
        _, abs_y = ct.get_absolute_position()
        _, visual_y = self._visual_paint_offset(ct)
        return self.raw_y - float(abs_y) - float(visual_y)

    @staticmethod
    def _visual_paint_offset(target):
        """绘制期额外平移（不进入布局坐标，供正在滑动的目标/后代还原局部点）。"""
        dx = dy = 0.0
        node = target
        while node is not None:
            get_offset = getattr(node, "_visual_paint_offset", None)
            if callable(get_offset):
                offset = get_offset()
                dx += float(offset[0])
                dy += float(offset[1])
            node = getattr(node, "parent", None)
        return dx, dy

    @property
    def event_phase(self) -> int:
        return self._event_phase

    @event_phase.setter
    def event_phase(self, value: int):
        self._event_phase = value

    @property
    def is_handled(self) -> bool:
        return self._handled

    @property
    def is_stopped(self) -> bool:
        return self._stopped


class MouseInputEvent(Event):
    """鼠标事件"""

    def __init__(self, event_type: EventType, mouse_data: MouseEvent, source=None):
        super().__init__(event_type, source)
        self.mouse = mouse_data
        # 同步填充窗口坐标，便于 handler 直接通过 event.raw_x / event.local_x 访问，
        # 无需 event.mouse.x 再做窗口坐标到本地的换算。
        self.raw_x = float(mouse_data.x)
        self.raw_y = float(mouse_data.y)


class KeyInputEvent(Event):
    """键盘事件"""

    def __init__(self, event_type: EventType, key_data: KeyEvent, source=None):
        super().__init__(event_type, source)
        self.key = key_data


class ModifiersInputEvent(Event):
    """修饰键状态变化事件"""

    def __init__(self, event_type: EventType, modifiers_data: ModifiersEvent, source=None):
        super().__init__(event_type, source)
        self.modifiers = modifiers_data


class WindowInputEvent(Event):
    """窗口事件"""

    def __init__(self, event_type: EventType, window_data: WindowEvent, source=None):
        super().__init__(event_type, source)
        self.window = window_data


class FocusInputEvent(Event):
    """焦点事件"""

    def __init__(self, event_type: EventType, focus_data: FocusEvent, source=None):
        super().__init__(event_type, source)
        self.focus = focus_data


class ScrollInputEvent(Event):
    """滚动事件"""

    def __init__(self, event_type: EventType, scroll_data: ScrollEvent, source=None):
        super().__init__(event_type, source)
        self.scroll = scroll_data


class DropFilesInputEvent(Event):
    """文件拖放事件"""

    def __init__(self, event_type: EventType, drop_data: DropFilesEvent, source=None):
        super().__init__(event_type, source)
        self.drop = drop_data
        # DropFilesEvent.x/y 也是窗口客户区坐标，同步暴露为 raw_x/raw_y
        self.raw_x = float(drop_data.x)
        self.raw_y = float(drop_data.y)


class DragInputEvent(Event):
    """拖拽悬停事件"""

    def __init__(self, event_type: EventType, drag_data: DragEvent, source=None):
        super().__init__(event_type, source)
        self.drag = drag_data
        self.raw_x = float(drag_data.x)
        self.raw_y = float(drag_data.y)


class DpiChangedInputEvent(Event):
    """DPI 变化事件"""

    def __init__(self, event_type: EventType, dpi_data: DpiChangedEvent, source=None):
        super().__init__(event_type, source)
        self.dpi = dpi_data


class MonitorChangedInputEvent(Event):
    """显示器变化事件"""

    def __init__(self, event_type: EventType, monitor_data: MonitorChangedEvent, source=None):
        super().__init__(event_type, source)
        self.monitor = monitor_data


class PaintEvent(Event):
    """绘制事件"""

    def __init__(self, source=None):
        super().__init__(EventType.PAINT, source)


class CustomEvent(Event):
    """自定义事件"""

    def __init__(self, name: str, data: Any = None, source=None):
        super().__init__(EventType.CUSTOM, source)
        self.name = name
        self.custom_data = data


class ImePurpose(Enum):
    """IME 输入目的枚举"""

    NORMAL = "normal"
    PASSWORD = "password"
    TERMINAL = "terminal"
