"""接口一致性测试

验证 ``lyncui.platform.headless`` 中所有桩类是否真正实现了对应的 ABC 抽象接口。
若缺失任何 ``@abstractmethod``，Python 会在实例化时抛出 ``TypeError``——本测试套件
即以此机制为断言基础，并额外校验 ``issubclass`` 关系，确保类型契约明确。
"""


from lyncui.platform.headless import (
    HeadlessAutostart,
    HeadlessClipboard,
    HeadlessDialogs,
    HeadlessGraphicsContext,
    HeadlessHotkeys,
    HeadlessPath,
    HeadlessRenderer,
    HeadlessSystem,
    HeadlessTheme,
    HeadlessTray,
    HeadlessWindow,
)
from lyncui.platform.rendering import IGraphicsContext, IRenderer, Path
from lyncui.platform.system import (
    IAutostart,
    IClipboard,
    IHotkeys,
    ISystem,
    ISystemDialogs,
    ISystemTheme,
    ISystemTray,
)
from lyncui.platform.window import IWindow

# ==================== ABC 子类关系 ====================


class TestSubclassRelationships:
    """所有桩类必须显式继承并满足对应 ABC。"""

    def test_graphics_context_subclass(self):
        assert issubclass(HeadlessGraphicsContext, IGraphicsContext)

    def test_renderer_subclass(self):
        assert issubclass(HeadlessRenderer, IRenderer)

    def test_window_subclass(self):
        assert issubclass(HeadlessWindow, IWindow)

    def test_system_subclass(self):
        assert issubclass(HeadlessSystem, ISystem)

    def test_tray_subclass(self):
        assert issubclass(HeadlessTray, ISystemTray)

    def test_clipboard_subclass(self):
        assert issubclass(HeadlessClipboard, IClipboard)

    def test_dialogs_subclass(self):
        assert issubclass(HeadlessDialogs, ISystemDialogs)

    def test_autostart_subclass(self):
        assert issubclass(HeadlessAutostart, IAutostart)

    def test_hotkeys_subclass(self):
        assert issubclass(HeadlessHotkeys, IHotkeys)

    def test_theme_subclass(self):
        assert issubclass(HeadlessTheme, ISystemTheme)

    def test_path_subclass(self):
        assert issubclass(HeadlessPath, Path)


# ==================== 实例化（隐式校验所有抽象方法已实现） ====================


class TestInstantiation:
    """若缺失任何 @abstractmethod，实例化会抛 TypeError。"""

    def test_instantiate_graphics_context(self):
        ctx = HeadlessGraphicsContext()
        assert ctx is not None
        assert ctx.calls == []

    def test_instantiate_renderer(self):
        r = HeadlessRenderer(width=100, height=100)
        assert r is not None
        assert r.width == 100
        assert r.height == 100

    def test_instantiate_window(self):
        w = HeadlessWindow(title="T", width=100, height=100)
        assert w is not None
        assert w.handle is not None
        assert w.get_title() == "T"

    def test_instantiate_system(self):
        s = HeadlessSystem()
        assert s is not None
        # 子服务属性可访问
        assert s.tray is not None
        assert s.clipboard is not None
        assert s.dialogs is not None
        assert s.autostart is not None
        assert s.hotkeys is not None
        assert s.theme is not None

    def test_instantiate_path(self):
        p = HeadlessPath()
        assert p is not None
        assert p.ops == []

    def test_instantiate_all_subsystems_directly(self):
        """所有子服务桩可独立实例化。"""
        assert HeadlessTray() is not None
        assert HeadlessClipboard() is not None
        assert HeadlessDialogs() is not None
        assert HeadlessAutostart() is not None
        assert HeadlessHotkeys() is not None
        assert HeadlessTheme() is not None


# ==================== 每个抽象方法均被覆盖（覆盖度守卫） ====================
#
# 这里用 ``__abstractmethods__`` 校验：ABC 在类创建时收集所有未实现的抽象方法名，
# 若实现类覆盖完整则该集合为空。这能精准定位"缺失哪个方法"而非仅报 TypeError。


class TestAbstractMethodsCovered:
    """``__abstractmethods__`` 必须为空集——所有抽象方法均已被覆盖。"""

    def test_graphics_context_no_abstract_left(self):
        assert not HeadlessGraphicsContext.__abstractmethods__

    def test_renderer_no_abstract_left(self):
        assert not HeadlessRenderer.__abstractmethods__

    def test_window_no_abstract_left(self):
        assert not HeadlessWindow.__abstractmethods__

    def test_system_no_abstract_left(self):
        assert not HeadlessSystem.__abstractmethods__

    def test_tray_no_abstract_left(self):
        assert not HeadlessTray.__abstractmethods__

    def test_clipboard_no_abstract_left(self):
        assert not HeadlessClipboard.__abstractmethods__

    def test_dialogs_no_abstract_left(self):
        assert not HeadlessDialogs.__abstractmethods__

    def test_autostart_no_abstract_left(self):
        assert not HeadlessAutostart.__abstractmethods__

    def test_hotkeys_no_abstract_left(self):
        assert not HeadlessHotkeys.__abstractmethods__

    def test_theme_no_abstract_left(self):
        assert not HeadlessTheme.__abstractmethods__

    def test_path_no_abstract_left(self):
        # Path 已是 ABC，HeadlessPath 必须覆盖全部抽象方法
        assert not HeadlessPath.__abstractmethods__
        p = HeadlessPath()
        for method in ("move_to", "line_to", "arc_to", "bezier_to", "add_rect",
                        "add_ellipse", "add_polygon", "close", "dispose"):
            assert callable(getattr(p, method)), f"HeadlessPath missing {method}"


# ==================== HeadlessWindow 句柄唯一性 ====================


class TestHeadlessWindowHandle:
    """每个 HeadlessWindow 实例获得唯一整数 handle。"""

    def test_handles_are_unique(self):
        w1 = HeadlessWindow("a", 100, 100)
        w2 = HeadlessWindow("b", 100, 100)
        assert w1.handle != w2.handle

    def test_handle_is_int(self):
        w = HeadlessWindow("a", 100, 100)
        assert isinstance(w.handle, int)


# ==================== HeadlessSystem 全局单例注入 ====================


class TestHeadlessSystemGlobalSingleton:
    """``install_as_global_singleton`` 替换 ``platform._system_instance``。"""

    def test_install_replaces_global_singleton(self):
        from lyncui.platform import get_system, shutdown_system

        shutdown_system()  # 清理可能存在的全局单例
        try:
            headless = HeadlessSystem()
            headless.install_as_global_singleton()
            # get_system() 应返回 headless 实例（不会重新创建 PlatformSystem）
            assert get_system() is headless
        finally:
            shutdown_system()

    def test_install_makes_window_system_return_headless(self):
        """Window.system 懒初始化时拿到的是 headless 实例。"""
        from lyncui.platform import shutdown_system
        from lyncui.ui import Window

        shutdown_system()
        try:
            headless = HeadlessSystem()
            headless.install_as_global_singleton()
            win = Window(title="T", width=100, height=100)
            assert win.system is headless
        finally:
            shutdown_system()


# ==================== HeadlessTray 可用性 ====================


class TestHeadlessTrayAvailability:
    """桩实现的 ``is_available`` 返回 True（不像 Win32 可能因系统不支持托盘而 False）。"""

    def test_tray_is_available(self):
        assert HeadlessTray().is_available() is True

    def test_tray_init_and_show(self):
        tray = HeadlessTray()
        tray.init(tooltip="hello")
        tray.show()
        assert tray.is_visible() is True
        assert tray._tooltip == "hello"
        tray.hide()
        assert tray.is_visible() is False
