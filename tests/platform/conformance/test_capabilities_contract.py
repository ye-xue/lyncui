"""BackendCapabilities 能力声明契约（headless 与 windows 双后端参数化）

验证：
- 能力声明的形状（冻结 dataclass、字段全 bool、字段集合显式）；
- 声明与实际查询的一致性（tray ↔ is_available、taskbar ↔ supports_taskbar_*）；
- platform.get_capabilities() 与当前解析后端一致。
"""

import dataclasses

import pytest

from lyncui.platform.capabilities import BackendCapabilities

_EXPECTED_FIELDS = {
    "tray",
    "tray_notifications",
    "clipboard_text",
    "clipboard_image",
    "clipboard_html",
    "clipboard_files",
    "system_dialogs",
    "autostart",
    "global_hotkeys",
    "system_theme",
    "taskbar_progress",
    "taskbar_flash",
    "ime",
    "drag_drop_files",
    "title_bar_control",
    "frame_control",
    "frameless_chrome",
    "window_opacity",
    "multi_monitor",
    "dpi_change_events",
}


@pytest.fixture
def capabilities(system_backend):
    if system_backend == "headless":
        from lyncui.platform.headless import get_backend_capabilities
    else:
        from lyncui.platform.windows import get_backend_capabilities
    return get_backend_capabilities()


class TestCapabilitiesShape:
    def test_type_and_bool_fields(self, capabilities):
        assert isinstance(capabilities, BackendCapabilities)
        for field in dataclasses.fields(BackendCapabilities):
            assert isinstance(getattr(capabilities, field.name), bool), field.name

    def test_field_set_explicit(self, capabilities):
        """字段集合显式固定：新增/删除能力字段必须同步契约测试与各后端声明。"""
        assert {field.name for field in dataclasses.fields(BackendCapabilities)} == _EXPECTED_FIELDS

    def test_frozen(self, capabilities):
        with pytest.raises(dataclasses.FrozenInstanceError):
            capabilities.tray = False  # type: ignore[misc]


class TestCapabilitiesConsistency:
    def test_tray_matches_is_available(self, capabilities, system):
        """声明 ``tray`` 必须与 ``ISystemTray.is_available()`` 一致。"""
        assert capabilities.tray is system.tray.is_available()

    def test_headless_taskbar_matches_window(self, system_backend, capabilities):
        """headless 任务栏声明与 IWindow 查询/降级契约一致（Windows 在 opt-in 真实窗口测试覆盖）。"""
        if system_backend != "headless":
            pytest.skip("Windows 任务栏能力一致性在真实窗口 opt-in 测试中覆盖")
        from lyncui.platform.headless import HeadlessWindow

        window = HeadlessWindow("t", 100, 80)
        assert capabilities.taskbar_progress is window.supports_taskbar_progress()
        assert capabilities.taskbar_flash is window.supports_taskbar_flash()

        # 降级契约：能力为 False 时操作 API 返回 False（no-op，不抛异常）
        if not capabilities.taskbar_progress:
            assert window.set_taskbar_progress(1, 10) is False
            assert window.clear_taskbar_progress() is False
        if not capabilities.taskbar_flash:
            assert window.flash_taskbar() is False

    def test_platform_get_capabilities_matches_resolved_backend(self):
        """platform.get_capabilities() 返回当前解析后端的声明。"""
        from lyncui.platform import get_capabilities, get_platform_backend

        backend = get_platform_backend()
        if backend == "headless":
            from lyncui.platform.headless import get_backend_capabilities
        else:
            from lyncui.platform.windows import get_backend_capabilities
        assert get_capabilities() == get_backend_capabilities()
