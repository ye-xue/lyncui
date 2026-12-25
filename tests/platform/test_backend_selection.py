"""平台后端选择测试（LYNCUI_BACKEND）与渲染器选择测试（LYNCUI_RENDERER）

后端选择是**惰性**的（首次使用才解析），因此用子进程隔离验证：
- 导入期：``import lyncui`` 不触发后端解析（非法值也不报错）
- 默认：win32 → 'windows'；非 win32 首次解析抛 NotImplementedError（提示 headless）
- ``LYNCUI_BACKEND=headless`` → 三个别名指向 Headless 实现，Window 可用
- ``LYNCUI_BACKEND=windows`` → 显式选择 Windows 后端
- 逗号分隔候选链：从左到右尝试（如 ``windows,headless``）
- 非法值 → 首次解析报 ValueError
- ``list_platform_backends()`` 列出当前平台可用后端

渲染器选择（仅 Windows 后端）：
- 默认 auto：Win8.1+ 且 DComp 可用 → DCompRenderer，否则 D2DRenderer
- LYNCUI_RENDERER=d2d → 强制 D2DRenderer
- LYNCUI_RENDERER=dcomp → 强制 DCompRenderer（不可用时显式报错）
- 非法值 → 创建渲染器时报 ValueError
"""

import os
import subprocess
import sys

import pytest

_LAZY_PROBE = """
import lyncui
import lyncui.platform
print("imported")
"""

_BACKEND_PROBE = """
from lyncui.platform import get_platform_backend, list_platform_backends
print("available=" + ",".join(list_platform_backends()))
print("backend=" + get_platform_backend())
"""

_PROBE = """
from lyncui.platform import (
    PlatformRenderer, PlatformWindow, PlatformSystem, get_platform_backend,
)
from lyncui.ui import Window

backend = get_platform_backend()
print("backend=" + backend)

if backend == "headless":
    from lyncui.platform.headless import HeadlessRenderer, HeadlessSystem, HeadlessWindow
    assert PlatformRenderer is HeadlessRenderer
    assert PlatformWindow is HeadlessWindow
    assert PlatformSystem is HeadlessSystem

win = Window(title="t", width=120, height=80)
print("renderer=" + type(win.renderer).__name__)
print("ok")
"""


def _run_probe(backend, renderer=None, script=_PROBE):
    env = dict(os.environ)
    if backend is None:
        env.pop("LYNCUI_BACKEND", None)
    else:
        env["LYNCUI_BACKEND"] = backend
    if renderer is None:
        env.pop("LYNCUI_RENDERER", None)
    else:
        env["LYNCUI_RENDERER"] = renderer
    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    )


def _renderer_line(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("renderer="):
            return line[len("renderer=") :].strip()
    return ""


def _d2d_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        from lyncui.platform.windows.d2d_renderer import DIRECT2D_AVAILABLE

        return bool(DIRECT2D_AVAILABLE)
    except Exception:
        return False


def _dcomp_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        from lyncui.platform.windows.dcomp_renderer import is_dcomp_available

        return bool(is_dcomp_available())
    except Exception:
        return False


class TestBackendSelection:
    def test_import_does_not_resolve_backend(self):
        """导入 lyncui 不触发后端解析（默认环境）。"""
        result = _run_probe(None, script=_LAZY_PROBE)
        assert result.returncode == 0, result.stderr
        assert "imported" in result.stdout

    def test_import_tolerates_invalid_backend(self):
        """非法 LYNCUI_BACKEND 不在导入期报错，首次使用才报错。"""
        result = _run_probe("bogus", script=_LAZY_PROBE)
        assert result.returncode == 0, result.stderr
        assert "imported" in result.stdout

    def test_default_backend(self):
        result = _run_probe(None, script=_BACKEND_PROBE)
        if sys.platform == "win32":
            assert result.returncode == 0, result.stderr
            assert "backend=windows" in result.stdout
        else:
            assert result.returncode != 0
            assert "not supported yet" in result.stderr

    @pytest.mark.skipif(sys.platform != "win32", reason="仅 Windows 有 windows 后端")
    def test_explicit_windows_backend(self):
        result = _run_probe("windows")
        assert result.returncode == 0, result.stderr
        assert "backend=windows" in result.stdout
        # 渲染器由 LYNCUI_RENDERER/自动探测决定（DComp 或 DC 渲染器）
        assert _renderer_line(result.stdout) in ("DCompRenderer", "D2DRenderer")

    def test_headless_backend_selectable(self):
        result = _run_probe("headless")
        assert result.returncode == 0, result.stderr
        assert "backend=headless" in result.stdout
        assert "renderer=HeadlessRenderer" in result.stdout
        assert "ok" in result.stdout

    def test_candidate_chain_left_to_right(self):
        """逗号分隔候选链：平台不匹配的候选跳过，继续下一个。"""
        result = _run_probe("windows,headless", script=_BACKEND_PROBE)
        assert result.returncode == 0, result.stderr
        expected = "windows" if sys.platform == "win32" else "headless"
        assert f"backend={expected}" in result.stdout

    def test_auto_keyword_accepted(self):
        result = _run_probe("auto", script=_BACKEND_PROBE)
        if sys.platform == "win32":
            assert result.returncode == 0, result.stderr
            assert "backend=windows" in result.stdout
        else:
            assert result.returncode != 0

    def test_invalid_backend_raises(self):
        result = _run_probe("bogus")
        assert result.returncode != 0
        assert "Unknown LYNCUI_BACKEND" in result.stderr

    def test_invalid_name_in_chain_raises(self):
        result = _run_probe("bogus,headless")
        assert result.returncode != 0
        assert "Unknown LYNCUI_BACKEND" in result.stderr

    def test_list_platform_backends(self):
        result = _run_probe("headless", script=_BACKEND_PROBE)
        assert result.returncode == 0, result.stderr
        assert "headless" in result.stdout
        if sys.platform == "win32":
            assert "windows" in result.stdout


class TestBackendResolutionLogic:
    """非 win32 解析分支（进程内模拟 sys.platform，win32 上也能覆盖）。"""

    @pytest.fixture(autouse=True)
    def _isolate_backend_state(self):
        import lyncui.platform as platform_mod
        from lyncui.platform import hints

        hints.reset_hints()
        old_bundle = platform_mod._bundle
        old_resolved = platform_mod._resolved_backend
        platform_mod._bundle = None
        platform_mod._resolved_backend = None
        yield
        platform_mod._bundle = old_bundle
        platform_mod._resolved_backend = old_resolved
        hints.reset_hints()

    def test_non_win32_default_reports_unsupported(self, monkeypatch):
        import lyncui.platform as platform_mod

        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.delenv("LYNCUI_BACKEND", raising=False)
        with pytest.raises(NotImplementedError, match="not supported yet"):
            platform_mod.get_platform_backend()

    def test_non_win32_explicit_windows_reports_platform_mismatch(self, monkeypatch):
        import lyncui.platform as platform_mod

        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("LYNCUI_BACKEND", "windows")
        with pytest.raises(NotImplementedError, match="only available on win32"):
            platform_mod.get_platform_backend()

    def test_non_win32_chain_falls_back_to_headless(self, monkeypatch):
        import lyncui.platform as platform_mod

        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("LYNCUI_BACKEND", "windows,headless")
        assert platform_mod.get_platform_backend() == "headless"
        assert platform_mod.get_capabilities().tray is True

    def test_list_platform_backends_non_win32(self, monkeypatch):
        import lyncui.platform as platform_mod

        monkeypatch.setattr(sys, "platform", "linux")
        assert platform_mod.list_platform_backends() == ["headless"]


class TestRendererSelection:
    @pytest.mark.skipif(sys.platform != "win32", reason="渲染器选择仅在 Windows 后端")
    def test_default_auto_selection(self):
        """默认 auto：DComp 可用 → DCompRenderer，否则 D2DRenderer"""
        if not _d2d_available():
            pytest.skip("Direct2D 不可用")
        result = _run_probe(None)
        assert result.returncode == 0, result.stderr
        expected = "DCompRenderer" if _dcomp_available() else "D2DRenderer"
        assert _renderer_line(result.stdout) == expected

    @pytest.mark.skipif(sys.platform != "win32", reason="渲染器选择仅在 Windows 后端")
    def test_forced_d2d_renderer(self):
        if not _d2d_available():
            pytest.skip("Direct2D 不可用")
        result = _run_probe(None, renderer="d2d")
        assert result.returncode == 0, result.stderr
        assert _renderer_line(result.stdout) == "D2DRenderer"

    @pytest.mark.skipif(sys.platform != "win32", reason="渲染器选择仅在 Windows 后端")
    def test_forced_dcomp_renderer_or_explicit_error(self):
        if not _d2d_available():
            pytest.skip("Direct2D 不可用")
        result = _run_probe(None, renderer="dcomp")
        if _dcomp_available():
            assert result.returncode == 0, result.stderr
            assert _renderer_line(result.stdout) == "DCompRenderer"
        else:
            assert result.returncode != 0
            assert "DirectComposition is not available" in result.stderr

    @pytest.mark.skipif(sys.platform != "win32", reason="渲染器选择仅在 Windows 后端")
    def test_invalid_renderer_env_raises(self):
        if not _d2d_available():
            pytest.skip("Direct2D 不可用")
        result = _run_probe(None, renderer="bogus")
        assert result.returncode != 0
        assert "Unknown LYNCUI_RENDERER" in result.stderr
