"""测试 Window 与系统服务门面的集成

覆盖提交 7bdad59 / 6c51544 / defbb1c：
- Window.system 属性懒初始化（首次访问调用 get_system()）
- Window.bind_tray() 配置托盘：设置 _tray_bound/_system、调用 tray.init+show、
  默认 tooltip 取自窗口标题、默认菜单项、默认双击回调为 show_from_tray
- start_minimized 标记由 bind_tray 设置
"""

from unittest import mock

import pytest

from lyncui.ui import Window


@pytest.fixture
def reset_system_singleton():
    """清理全局 system 单例，避免跨测试污染"""
    from lyncui.platform import shutdown_system

    shutdown_system()
    yield
    shutdown_system()


# ==================== Window.system 属性懒初始化 ====================


class TestWindowSystemProperty:
    def test_system_lazy_init_returns_singleton(self, reset_system_singleton):
        """首次访问 system 属性应调用 get_system() 并缓存"""
        from lyncui.platform import get_system

        win = Window(title="T", width=100, height=100)
        assert win._system is None  # 初始未初始化

        s = win.system
        assert s is get_system()  # 返回全局单例
        assert win._system is s  # 缓存到实例

    def test_system_cached_on_second_access(self, reset_system_singleton):
        """第二次访问不应重新获取"""
        win = Window(title="T", width=100, height=100)
        s1 = win.system
        s2 = win.system
        assert s1 is s2

    def test_system_is_isystem_instance(self, reset_system_singleton):
        from lyncui.platform import ISystem

        win = Window(title="T", width=100, height=100)
        assert isinstance(win.system, ISystem)


# ==================== Window.bind_tray ====================


class TestWindowBindTray:
    def test_bind_tray_sets_tray_bound_flag(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch.object(win, "_system") as system_mock, \
             mock.patch("lyncui.platform.get_system", return_value=system_mock):
            system_mock.tray = mock.MagicMock()
            win.bind_tray()

            assert win._tray_bound is True
            assert win._system is system_mock

    def test_bind_tray_calls_tray_init_and_show(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray()

            system_mock.tray.init.assert_called_once()
            system_mock.tray.show.assert_called_once()

    def test_bind_tray_default_tooltip_from_title(self, reset_system_singleton):
        win = Window(title="MyAppTitle", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray()  # 不传 tooltip

            kwargs = system_mock.tray.init.call_args.kwargs
            assert kwargs["tooltip"] == "MyAppTitle"

    def test_bind_tray_explicit_tooltip(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray(tooltip="自定义提示")

            kwargs = system_mock.tray.init.call_args.kwargs
            assert kwargs["tooltip"] == "自定义提示"

    def test_bind_tray_default_menu_items(self, reset_system_singleton):
        """未传 menu_items 时应生成默认菜单（显示主窗口 / 分隔符 / 退出）"""
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray()

            kwargs = system_mock.tray.init.call_args.kwargs
            items = kwargs["menu_items"]
            # 至少包含「显示主窗口」与「退出」两项
            texts = [i.text for i in items if not i.separator]
            assert "显示主窗口" in texts
            assert "退出" in texts
            # 至少一个分隔符
            assert any(i.separator for i in items)

    def test_bind_tray_default_double_click_callback(self, reset_system_singleton):
        """未传 on_double_click 时默认为 show_from_tray"""
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray()

            kwargs = system_mock.tray.init.call_args.kwargs
            assert kwargs["on_double_click"] == win.show_from_tray

    def test_bind_tray_explicit_double_click_callback(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)

        def cb():
            return None

        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray(on_double_click=cb)

            kwargs = system_mock.tray.init.call_args.kwargs
            assert kwargs["on_double_click"] is cb

    def test_bind_tray_sets_start_minimized(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray(start_minimized=True)

            assert win._start_minimized is True

    def test_bind_tray_passes_icon(self, reset_system_singleton):
        win = Window(title="MyApp", width=100, height=100)
        with mock.patch("lyncui.platform.get_system") as get_sys:
            system_mock = get_sys.return_value
            system_mock.tray = mock.MagicMock()
            win.bind_tray(icon="/path/to/icon.ico")

            kwargs = system_mock.tray.init.call_args.kwargs
            assert kwargs["icon"] == "/path/to/icon.ico"
