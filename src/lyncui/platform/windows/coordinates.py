"""Windows 消息坐标解码工具

统一 GET_X_LPARAM / GET_Y_LPARAM 的 16 位有符号扩展语义，
避免 `lparam & 0xFFFF` 无符号解码导致负坐标（拖拽出窗口、多屏左侧）
变成 6 万+ 的错误值。

纯 Python 实现，不依赖 ctypes，便于跨平台单元测试。
"""

from typing import Tuple

_WORD_MASK = 0xFFFF
_SIGN_BIT = 0x8000
_WORD_MOD = 0x10000


def signed_low_word(value: int) -> int:
    """取低 16 位并做有符号扩展（GET_X_LPARAM 语义）"""
    low = value & _WORD_MASK
    return low - _WORD_MOD if low & _SIGN_BIT else low


def signed_high_word(value: int) -> int:
    """取高 16 位并做有符号扩展（GET_Y_LPARAM 语义）"""
    high = (value >> 16) & _WORD_MASK
    return high - _WORD_MOD if high & _SIGN_BIT else high


def unsigned_low_word(value: int) -> int:
    """取低 16 位（无符号）"""
    return value & _WORD_MASK


def unsigned_high_word(value: int) -> int:
    """取高 16 位（无符号）"""
    return (value >> 16) & _WORD_MASK


def decode_point(lparam: int) -> Tuple[int, int]:
    """解码 lparam 为一对 16 位有符号坐标（GET_X_LPARAM / GET_Y_LPARAM）

    Args:
        lparam: Windows 消息 lparam

    Returns:
        (x, y)：低 16 位为 x，高 16 位为 y，均做有符号扩展
    """
    return (signed_low_word(lparam), signed_high_word(lparam))


def decode_size(lparam: int) -> Tuple[int, int]:
    """解码 WM_SIZE 的 lparam 为 (width, height)（16 位无符号）"""
    return (unsigned_low_word(lparam), unsigned_high_word(lparam))


def wheel_delta(wparam: int) -> int:
    """解码滚轮 delta（GET_WHEEL_DELTA_WPARAM，高 16 位有符号）"""
    return signed_high_word(wparam)


def is_negative_one_point(point: Tuple[int, int]) -> bool:
    """WM_CONTEXTMENU 键盘唤出判定：坐标为 (-1, -1)"""
    return point == (-1, -1)


def physical_to_logical(x: float, y: float, scale: float) -> Tuple[int, int]:
    """物理像素坐标 → 逻辑像素坐标（四舍五入；scale 无效时视为 1.0）"""
    if not scale:
        scale = 1.0
    return (round(x / scale), round(y / scale))
