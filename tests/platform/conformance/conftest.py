"""一致性矩阵 fixtures：backend / renderer / context 三件套。"""

import sys

import pytest


def _d2d_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        from lyncui.platform.windows.d2d_renderer import DIRECT2D_AVAILABLE

        return bool(DIRECT2D_AVAILABLE)
    except Exception:
        return False


D2D_AVAILABLE = _d2d_available()


@pytest.fixture(params=["headless", "headless_layered", "d2d"])
def backend(request):
    """后端名参数化；D2D 不可用时跳过该参数分支。"""
    if request.param == "d2d" and not D2D_AVAILABLE:
        pytest.skip("Direct2D 不可用（仅 win32 参与一致性矩阵）")
    return request.param


@pytest.fixture
def renderer(backend):
    if backend == "headless":
        from lyncui.platform.headless import HeadlessRenderer

        yield HeadlessRenderer()
        return

    if backend == "headless_layered":
        from lyncui.platform.headless import HeadlessLayeredRenderer

        yield HeadlessLayeredRenderer()
        return

    from lyncui.platform.windows.d2d_renderer import D2DRenderer

    r = D2DRenderer()
    yield r
    r.shutdown()


@pytest.fixture
def context(backend, renderer):
    """依赖 renderer：确保 D2D 的工厂级资源（D2D/DWrite/WIC）已初始化。"""
    if backend in ("headless", "headless_layered"):
        from lyncui.platform.headless import HeadlessGraphicsContext

        return HeadlessGraphicsContext(dpi_scale=renderer.dpi_scale)

    from lyncui.platform.windows.d2d_renderer import D2DGraphicsContext

    return D2DGraphicsContext(None)


@pytest.fixture(params=["headless", "windows"])
def system_backend(request):
    """系统服务后端参数化：headless 全平台，windows 仅 win32。"""
    if request.param == "windows" and sys.platform != "win32":
        pytest.skip("Windows 系统服务后端仅在 win32 参与一致性矩阵")
    return request.param


@pytest.fixture
def system(system_backend):
    """ISystem 一致性矩阵 fixture（构造 WindowsSystem 无需 D2D）。"""
    if system_backend == "headless":
        from lyncui.platform.headless import HeadlessSystem

        yield HeadlessSystem()
        return

    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    yield s
    s.cleanup()
