"""Windows UI 线程亲和性守卫与 COM/OLE 套间管理。

三件事集中在本模块，避免各平台模块各自调用 COM 初始化 / 反初始化：

- ``assert_ui_thread``：debug 构建（``__debug__``）下断言关键平台方法只在
  所属 UI 线程调用；``-O`` 构建自动跳过，零运行时开销。
- ``acquire_com_apartment`` / ``release_com_apartment``：进程内唯一的
  ``CoInitializeEx`` / ``CoUninitialize`` 入口，按**线程**引用计数。
  ``release`` 只影响调用线程，绝不会在其他线程执行 ``CoUninitialize``。
- ``acquire_ole_initialization`` / ``release_ole_initialization``：OLE 子系统
  入口（``OleInitialize`` / ``OleUninitialize``），同样按线程引用计数。
  OLE 拖放目标（``RegisterDragDrop``）要求线程已初始化 OLE，仅
  ``CoInitializeEx`` 不够（会返回 ``E_OUTOFMEMORY``）。

COM 套间规则（Windows）：
- 每线程独立初始化，S_OK / S_FALSE（已初始化）都需要配对 CoUninitialize；
- 初始化与反初始化必须在同一线程；跨线程释放 COM 对象应经 marshal，
  直接调用 vtable 不安全；
- WIC 工厂为进程级单例，创建线程持有套间引用直到进程退出（见
  ``d2d_renderer._get_wic_factory``）。
"""

import threading
from ctypes import c_long, c_uint, c_void_p, windll
from typing import Any, Optional

from ...core.logger import logger

COINIT_APARTMENTTHREADED = 0x2

ole32 = windll.ole32
ole32.CoInitializeEx.argtypes = [c_void_p, c_uint]
ole32.CoInitializeEx.restype = c_long
ole32.CoUninitialize.argtypes = []
ole32.CoUninitialize.restype = None
ole32.OleInitialize.argtypes = [c_void_p]
ole32.OleInitialize.restype = c_long
ole32.OleUninitialize.argtypes = []
ole32.OleUninitialize.restype = None


class _ComState(threading.local):
    """每线程 COM 套间状态（本模块 acquire/release 的引用计数）。"""

    def __init__(self):
        self.refs = 0
        self.available = False


_com_state = _ComState()


class _OleState(threading.local):
    """每线程 OLE 初始化状态（OleInitialize 按线程引用计数）。"""

    def __init__(self):
        self.refs = 0
        self.available = False


_ole_state = _OleState()


def current_thread_id() -> int:
    """当前线程标识（用于记录/比较 UI 线程）。"""
    return threading.get_ident()


def assert_ui_thread(owner: Any, method: str, expected: Optional[int] = None) -> None:
    """断言当前线程为 owner 的 UI 线程（debug 构建启用）。

    Args:
        owner: 持有 ``_ui_thread_id`` 的对象（渲染器 / WindowsWindow）
        method: 触发校验的方法名（用于错误信息）
        expected: 显式期望线程 id；缺省读取 ``owner._ui_thread_id``
    """
    if not __debug__:
        return
    expected_id = expected if expected is not None else getattr(owner, "_ui_thread_id", None)
    if expected_id is None:
        return
    actual = threading.get_ident()
    assert actual == expected_id, (
        f"{type(owner).__name__}.{method} must be called on the UI thread "
        f"(ui_thread={expected_id}, current={actual})"
    )


def acquire_com_apartment() -> bool:
    """确保当前线程已进入 STA 套间，并持有一次引用。

    Returns:
        True 表示套间可用（refs 已 +1，调用方必须配对 release）；
        False 表示 COM 初始化失败或当前线程已被初始化为其他套间模型。
    """
    state = _com_state
    if state.refs == 0:
        try:
            hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
            # S_OK=0 / S_FALSE=1（已初始化，仍需配对 CoUninitialize）
            state.available = hr in (0, 1)
            if not state.available:
                logger.warning("CoInitializeEx failed: 0x%08X", hr & 0xFFFFFFFF)
        except OSError as exc:
            logger.warning("CoInitializeEx failed: %s", exc)
            state.available = False
    if not state.available:
        return False
    state.refs += 1
    return True


def release_com_apartment() -> bool:
    """释放当前线程的一次套间引用；最后一个引用释放时 CoUninitialize。

    Returns:
        True 表示存在配对引用并已释放；False 表示当前线程没有可释放引用。
    """
    state = _com_state
    if state.refs <= 0:
        logger.warning("release_com_apartment without matching acquire on thread %s", current_thread_id())
        return False
    state.refs -= 1
    if state.refs == 0 and state.available:
        try:
            ole32.CoUninitialize()
        except Exception:
            logger.debug("CoUninitialize failed", exc_info=True)
        state.available = False
    return True


def acquire_ole_initialization() -> bool:
    """确保当前线程已初始化 OLE（OleInitialize），并持有一次引用。

    ``RegisterDragDrop`` 要求线程初始化 OLE；仅 ``CoInitializeEx`` 会失败。

    Returns:
        True 表示 OLE 可用（refs 已 +1，调用方必须配对 release）；
        False 表示初始化失败或当前线程已是 MTA。
    """
    state = _ole_state
    if state.refs == 0:
        try:
            hr = ole32.OleInitialize(None)
            # S_OK=0 / S_FALSE=1（已初始化，仍需配对 OleUninitialize）
            state.available = hr in (0, 1)
            if not state.available:
                logger.warning("OleInitialize failed: 0x%08X", hr & 0xFFFFFFFF)
        except OSError as exc:
            logger.warning("OleInitialize failed: %s", exc)
            state.available = False
    if not state.available:
        return False
    state.refs += 1
    return True


def release_ole_initialization() -> bool:
    """释放当前线程的一次 OLE 引用；最后一个引用释放时 OleUninitialize。"""
    state = _ole_state
    if state.refs <= 0:
        logger.warning(
            "release_ole_initialization without matching acquire on thread %s",
            current_thread_id(),
        )
        return False
    state.refs -= 1
    if state.refs == 0 and state.available:
        try:
            ole32.OleUninitialize()
        except Exception:
            logger.debug("OleUninitialize failed", exc_info=True)
        state.available = False
    return True
