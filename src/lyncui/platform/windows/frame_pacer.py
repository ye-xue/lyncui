"""Windows 帧节拍钩子：DwmFlush 对齐显示器垂直同步。

帧调度的线程与状态机在 ``core/frame_clock.py``（``FrameClock``）；本模块只提供
平台钩子 ``wait_vsync()``：

- ``DwmFlush`` 可用时阻塞到 DWM 合成时钟的下一次垂直同步；
- 不可用/失败时按 60Hz 睡眠兜底（整个帧时钟不可用时由
  ``WindowsWindow.schedule_repaint`` 回退到 ``SetTimer`` 方案）。

投递钩子由 ``WindowsWindow`` 通过 ``IRootHost.post_frame_callback`` 实现
（经 ``event_loop.post_event`` 回到 UI 线程），不再使用私有窗口消息。
"""

import ctypes
import time

from ...core.logger import logger

_DWM_FLUSH = None
try:  # pragma: no cover - 依赖 DWM 是否存在（Windows Vista+ 均提供）
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    _DWM_FLUSH = _dwmapi.DwmFlush
    _DWM_FLUSH.restype = ctypes.c_long
    _DWM_FLUSH.argtypes = []
except Exception:  # pragma: no cover
    _DWM_FLUSH = None

# DwmFlush 不可用/失败时的兜底帧间隔（无合成器时钟时按 60Hz 节拍）
_FALLBACK_INTERVAL = 1.0 / 60.0


def vsync_available() -> bool:
    """当前进程是否可用 DWM 合成时钟（DwmFlush）驱动帧节拍。"""
    return _DWM_FLUSH is not None


def wait_vsync() -> None:
    """阻塞到下一次垂直同步；DwmFlush 不可用或返回失败时按 60Hz 睡眠。"""
    if _DWM_FLUSH is not None:
        try:
            if _DWM_FLUSH() == 0:
                return
        except Exception:  # pragma: no cover - 驱动/DWM 异常时走兜底
            logger.debug("[FrameClock] DwmFlush failed", exc_info=True)
    time.sleep(_FALLBACK_INTERVAL)


__all__ = ["vsync_available", "wait_vsync"]
