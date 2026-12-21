"""全仓基线的运行权限要求。

Windows 的受限进程令牌会让 pytest 临时目录、缓存和 multiprocessing 命名管道
不可用，产生与代码无关的失败。该环境不构成有效基线：在测试配置阶段提前拒绝，
不运行用例，也不尝试适配或跳过。普通本机终端、非沙箱的完整权限会话和 CI runner
使用非受限令牌（不要求管理员提权）。
"""

import sys
from typing import Optional

import pytest

FULL_PERMISSION_REQUIRED = (
    "全仓 pytest 基线必须在完整权限下运行；当前进程使用 Windows 受限令牌，"
    "临时目录、pytest 缓存与命名管道等环境能力可能不可用。\n"
    "请在运行工具中切换为「完全权限」（非沙箱 / 非受限令牌），或使用普通本机终端、"
    "CI runner，然后重新执行原 pytest 命令。\n"
    "这是运行环境门禁，不是测试失败；不要用跳过、deselect、aclfix 或受限环境结果充当基线。"
)


def is_restricted_windows_token() -> bool:
    """查询当前 Windows 进程令牌是否受限；只读探测，不修改令牌。

    取不到令牌或无法查询时抛出 ``OSError``，由调用方按“无法确认完整权限”拒绝。
    """
    if sys.platform != "win32":
        return False

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.IsTokenRestricted.argtypes = [wintypes.HANDLE]
    advapi32.IsTokenRestricted.restype = wintypes.BOOL

    token = wintypes.HANDLE()
    # TOKEN_QUERY：只读取令牌属性，不修改当前进程权限。
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise OSError(ctypes.get_last_error(), "OpenProcessToken failed")
    try:
        return bool(advapi32.IsTokenRestricted(token))
    finally:
        kernel32.CloseHandle(token)


def full_permission_error() -> Optional[str]:
    """返回阻止运行基线的权限错误；完整权限下返回 ``None``。"""
    if sys.platform != "win32":
        return None
    try:
        restricted = is_restricted_windows_token()
    except (AttributeError, OSError) as exc:
        return (
            "无法确认当前 Windows 测试进程具备完整权限（令牌查询失败：%s）。\n"
            "请在「完全权限」终端 / CI runner 中重新运行 pytest；这不构成测试基线。"
            % exc
        )
    return FULL_PERMISSION_REQUIRED if restricted else None


def require_full_permissions() -> None:
    """基线入口守卫：受限令牌或无法确认时立即终止 pytest。"""
    error = full_permission_error()
    if error is not None:
        raise pytest.UsageError(error)
