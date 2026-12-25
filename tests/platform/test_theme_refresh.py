"""ISystemTheme.refresh_from_system 契约与双后端行为

- 抽象契约：``refresh_from_system`` 在 ISystemTheme 抽象方法集中
- HeadlessTheme：记录调用、不触发回调（无外部系统可重读）
- WindowsSystemTheme：重新读取并与缓存 diff，变化时触发回调；私有
  ``_on_setting_change`` 已由公共接口替代
"""

import sys

import pytest

from lyncui.platform.headless import HeadlessTheme
from lyncui.platform.system import ISystemTheme, SystemThemeEvent


class TestAbstractContract:
    def test_refresh_from_system_is_abstract(self):
        assert "refresh_from_system" in ISystemTheme.__abstractmethods__


class TestHeadlessThemeRefresh:
    def test_refresh_records_call(self):
        theme = HeadlessTheme()
        theme.refresh_from_system()
        assert {"method": "refresh_from_system"} in theme.calls

    def test_refresh_does_not_fire_callback(self):
        theme = HeadlessTheme()
        events = []
        theme.set_theme_change_callback(lambda evt, info: events.append(evt))
        theme.refresh_from_system()
        assert events == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-specific platform tests")
class TestWindowsThemeRefresh:
    def _theme(self):
        from lyncui.platform.windows.system import WindowsSystemTheme

        return WindowsSystemTheme()

    def test_fires_only_on_change(self, monkeypatch):
        theme = self._theme()
        events = []
        theme.set_theme_change_callback(lambda evt, info: events.append((evt, info)))
        monkeypatch.setattr(theme, "is_dark_mode", lambda: False)
        monkeypatch.setattr(theme, "get_accent_color", lambda: None)

        theme.refresh_from_system()  # 首次（old is None）→ 触发一次，建立缓存
        assert len(events) == 1
        theme.refresh_from_system()  # 无变化 → 静默
        assert len(events) == 1

        monkeypatch.setattr(theme, "is_dark_mode", lambda: True)
        theme.refresh_from_system()
        assert len(events) == 2
        assert events[1][0] == SystemThemeEvent.DARK_MODE_CHANGED

    def test_no_callback_does_not_raise(self, monkeypatch):
        theme = self._theme()
        monkeypatch.setattr(theme, "is_dark_mode", lambda: True)
        monkeypatch.setattr(theme, "get_accent_color", lambda: None)
        theme.refresh_from_system()

    def test_private_on_setting_change_removed(self):
        from lyncui.platform.windows.system import WindowsSystemTheme

        assert not hasattr(WindowsSystemTheme, "_on_setting_change")

    def test_refresh_from_system_is_public_interface(self):
        from lyncui.platform.windows.system import WindowsSystemTheme

        assert callable(WindowsSystemTheme.refresh_from_system)
