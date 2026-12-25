"""可移植键与修饰键（全局快捷键等跨平台键位输入）

跨平台契约
----------
- ``Key``：可移植逻辑键枚举。**数值为 Win32 虚拟键码（VK）**，以便 Windows
  后端零转换；其他后端负责把本平台键码映射到本枚举。调用方按枚举成员
  （或其字符串名）使用，不得依赖数值的平台含义。
- ``HotkeyModifiers``：修饰键位掩码（IntFlag）。数值与 Win32 ``MOD_*`` 一致
  （Windows 后端零转换）。

用法::

    from lyncui.platform import Key, HotkeyModifiers

    system.hotkeys.register(1, HotkeyModifiers.CONTROL | HotkeyModifiers.SHIFT, Key.F9, cb)
"""

from enum import IntEnum, IntFlag


class HotkeyModifiers(IntFlag):
    """修饰键位掩码（数值与 Win32 MOD_* 对齐：ALT=1 / CONTROL=2 / SHIFT=4 / WIN=8）。"""

    NONE = 0x0000
    ALT = 0x0001
    CONTROL = 0x0002
    SHIFT = 0x0004
    WIN = 0x0008


class Key(IntEnum):
    """可移植逻辑键（数值为 Win32 虚拟键码 VK，实现细节，调用方不得依赖）。"""

    # ===== 控制键 =====
    BACKSPACE = 0x08
    TAB = 0x09
    ENTER = 0x0D
    ESCAPE = 0x1B
    SPACE = 0x20
    PAGE_UP = 0x21
    PAGE_DOWN = 0x22
    END = 0x23
    HOME = 0x24
    ARROW_LEFT = 0x25
    ARROW_UP = 0x26
    ARROW_RIGHT = 0x27
    ARROW_DOWN = 0x28
    INSERT = 0x2D
    DELETE = 0x2E
    CAPS_LOCK = 0x14
    NUM_LOCK = 0x90
    SCROLL_LOCK = 0x91

    # ===== 数字行 =====
    DIGIT_0 = 0x30
    DIGIT_1 = 0x31
    DIGIT_2 = 0x32
    DIGIT_3 = 0x33
    DIGIT_4 = 0x34
    DIGIT_5 = 0x35
    DIGIT_6 = 0x36
    DIGIT_7 = 0x37
    DIGIT_8 = 0x38
    DIGIT_9 = 0x39

    # ===== 字母 =====
    A = 0x41
    B = 0x42
    C = 0x43
    D = 0x44
    E = 0x45
    F = 0x46
    G = 0x47
    H = 0x48
    I = 0x49  # noqa: E741 - 键名即字母
    J = 0x4A
    K = 0x4B
    L = 0x4C
    M = 0x4D
    N = 0x4E
    O = 0x4F  # noqa: E741 - 键名即字母
    P = 0x50
    Q = 0x51
    R = 0x52
    S = 0x53
    T = 0x54
    U = 0x55
    V = 0x56
    W = 0x57
    X = 0x58
    Y = 0x59
    Z = 0x5A

    # ===== 小键盘 =====
    NUMPAD_0 = 0x60
    NUMPAD_1 = 0x61
    NUMPAD_2 = 0x62
    NUMPAD_3 = 0x63
    NUMPAD_4 = 0x64
    NUMPAD_5 = 0x65
    NUMPAD_6 = 0x66
    NUMPAD_7 = 0x67
    NUMPAD_8 = 0x68
    NUMPAD_9 = 0x69
    NUMPAD_MULTIPLY = 0x6A
    NUMPAD_ADD = 0x6B
    NUMPAD_SUBTRACT = 0x6D
    NUMPAD_DECIMAL = 0x6E
    NUMPAD_DIVIDE = 0x6F

    # ===== 功能键 =====
    F1 = 0x70
    F2 = 0x71
    F3 = 0x72
    F4 = 0x73
    F5 = 0x74
    F6 = 0x75
    F7 = 0x76
    F8 = 0x77
    F9 = 0x78
    F10 = 0x79
    F11 = 0x7A
    F12 = 0x7B
    F13 = 0x7C
    F14 = 0x7D
    F15 = 0x7E
    F16 = 0x7F
    F17 = 0x80
    F18 = 0x81
    F19 = 0x82
    F20 = 0x83
    F21 = 0x84
    F22 = 0x85
    F23 = 0x86
    F24 = 0x87

    # ===== OEM 标点（US 布局位置键）=====
    SEMICOLON = 0xBA
    EQUALS = 0xBB
    COMMA = 0xBC
    MINUS = 0xBD
    PERIOD = 0xBE
    SLASH = 0xBF
    BACKQUOTE = 0xC0
    BRACKET_LEFT = 0xDB
    BACKSLASH = 0xDC
    BRACKET_RIGHT = 0xDD
    QUOTE = 0xDE


__all__ = ["Key", "HotkeyModifiers"]
