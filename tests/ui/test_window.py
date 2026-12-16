"""测试 Window 类"""

import pytest

from tiny_gui.ui import Component, Text, Window


def test_window_default_construction():
    """Window 需要正确初始化基础属性"""
    win = Window(title="Test", width=400, height=300)
    assert win.title == "Test"
    assert win.width == 400
    assert win.height == 300


def test_window_with_child():
    """Window 接受 child 参数"""
    child = Text(text="Hello")
    win = Window(title="Test", width=400, height=300, child=child)
    assert win is not None


def test_window_with_children_list():
    """Window 接受 children 列表参数"""
    children = [Text(text="A"), Text(text="B")]
    win = Window(title="Test", width=400, height=300, children=children)
    assert win is not None


def test_window_title():
    win = Window(title="MyApp", width=400, height=300)
    assert win.title == "MyApp"
    win.title = "NewTitle"
    assert win.title == "NewTitle"


def test_window_title_bar():
    win = Window(title="Test", width=400, height=300, title_bar=True)
    # Window stores title_bar as _title_bar; accessible via is_title_bar_visible() on real window
    assert win._title_bar is True
    win = Window(title="Test", width=400, height=300, title_bar=False)
    assert win._title_bar is False


def test_window_start_minimized():
    win = Window(title="Test", width=400, height=300)
    assert win._start_minimized is False


class TestWindowStateForwarding:
    """Window 窗口状态方法必须转发到平台窗口（minimize/maximize/restore/is_*）"""

    @staticmethod
    def _make_window():
        from unittest.mock import MagicMock

        win = Window(title="Test", width=400, height=300)
        win._platform_window = MagicMock()
        return win

    def test_maximize_forwards(self):
        win = self._make_window()
        win.maximize()
        win._platform_window.maximize.assert_called_once()

    def test_minimize_forwards(self):
        win = self._make_window()
        win.minimize()
        win._platform_window.minimize.assert_called_once()

    def test_restore_forwards(self):
        win = self._make_window()
        win.restore()
        win._platform_window.restore.assert_called_once()

    def test_is_maximized_forwards(self):
        win = self._make_window()
        win._platform_window.is_maximized.return_value = True
        assert win.is_maximized() is True
        win._platform_window.is_maximized.assert_called_once()

    def test_no_platform_window_no_crash(self):
        win = Window(title="Test", width=400, height=300)  # _platform_window 为 None
        win.maximize()
        win.minimize()
        win.restore()
        assert win.is_maximized() is False


class TestPlatformCapabilityForwarding:
    """窗口能力包装必须转发到平台窗口（IWindow → UI 的断头链路补全）"""

    @staticmethod
    def _make_window():
        from unittest.mock import MagicMock

        win = Window(title="Test", width=400, height=300)
        win._platform_window = MagicMock()
        return win

    def test_get_monitor_forwards(self):
        win = self._make_window()
        win._platform_window.get_monitor.return_value = "MON"
        assert win.get_monitor() == "MON"

    def test_move_to_monitor_forwards(self):
        win = self._make_window()
        win._platform_window.move_to_monitor.return_value = True
        assert win.move_to_monitor("MON") is True
        win._platform_window.move_to_monitor.assert_called_once_with("MON")

    def test_save_and_restore_state_forward(self):
        win = self._make_window()
        win._platform_window.save_state.return_value = "STATE"
        assert win.save_state() == "STATE"
        win._platform_window.restore_state.return_value = True
        assert win.restore_state("STATE") is True

    def test_enable_file_drop_forwards(self):
        win = self._make_window()
        win.enable_file_drop()
        win._platform_window.enable_file_drop.assert_called_once_with(True)
        win.enable_file_drop(False)
        win._platform_window.enable_file_drop.assert_called_with(False)

    def test_start_drag_forwards(self):
        win = self._make_window()
        win.start_drag()
        win._platform_window.start_drag.assert_called_once()

    def test_begin_drag_clears_pointer_state(self):
        """事件期拖拽入口：先清按下态 / 捕获，再交给平台，返回后重同步悬停"""
        win = self._make_window()
        win._click_synthesizer.record_down("left", object())

        win.begin_drag()

        win._platform_window.start_drag.assert_called_once()
        assert win._click_synthesizer._mouse_down_targets == {}

    def test_get_size_divides_by_total_scale(self):
        """get_size 的逻辑换算与 _on_paint 一致：除系统 DPI × 自定义缩放"""
        win = self._make_window()
        win._platform_window.get_size.return_value = (600, 300)
        win._platform_window.get_dpi_scale.return_value = 2.0
        win._scale_factor = 1.5
        assert win.get_size() == (200, 100)

    def test_no_platform_window_no_crash(self):
        win = Window(title="Test", width=400, height=300)
        assert win.get_monitor() is None
        assert win.move_to_monitor(1) is False
        assert win.save_state() is None
        assert win.restore_state(None) is False
        win.enable_file_drop()
        win.start_drag()
        win.begin_drag()  # 无平台窗口时安全跳过


class TestFinalizePlatformSetup:
    """附加平台窗口后的通用配置（run() 与嵌入式宿主复用）"""

    @staticmethod
    def _make_window(**kwargs):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150, **kwargs)
        win._platform_window = MagicMock()
        return win

    def test_enables_file_drop_when_callback_provided(self):
        win = self._make_window(on_drop_files=lambda *a: None)
        win._finalize_platform_setup()
        win._platform_window.enable_file_drop.assert_called_once_with(True)

    def test_does_not_enable_file_drop_without_callback(self):
        win = self._make_window()
        win._finalize_platform_setup()
        win._platform_window.enable_file_drop.assert_not_called()

    def test_applies_default_icon_and_title_bar(self):
        win = self._make_window(title_bar=False)
        win._finalize_platform_setup()
        win._platform_window.set_icon.assert_called_once()
        win._platform_window.set_title_bar_visible.assert_called_once_with(False)

    def test_noop_without_platform_window(self):
        win = Window(title="T", width=200, height=150)
        win._finalize_platform_setup()  # 不应抛异常

    def test_apply_chrome_false_skips_style_setters(self):
        win = self._make_window(title_bar=False, frame=False, corner_radius=12)
        win._finalize_platform_setup(apply_chrome=False)
        win._platform_window.set_title_bar_visible.assert_not_called()
        win._platform_window.set_frame_visible.assert_not_called()
        win._platform_window.set_corner_radius.assert_not_called()
        win._platform_window.set_icon.assert_called_once()

    def test_file_drop_enabled_on_headless(self, headless_runner):
        win = Window(title="T", width=200, height=150, on_drop_files=lambda *a: None)
        runner = headless_runner(win)
        win._finalize_platform_setup()
        methods = [c["method"] for c in runner.headless_window.calls]
        assert "enable_file_drop" in methods


class TestSizeConstraintsPending:
    """窗口约束在平台窗口未附加前暂存，attach 时统一下发（逻辑像素客户区）。"""

    def test_constraints_set_before_attach_applied_on_attach(self, headless_runner):
        win = Window(title="T", width=200, height=150)
        win.set_size_constraints(320, 240, 1024, 768)

        runner = headless_runner(win)

        assert runner.headless_window.size_constraints == {
            "min_width": 320,
            "min_height": 240,
            "max_width": 1024,
            "max_height": 768,
        }

    def test_constraints_update_and_clear_forward_to_platform(self, headless_runner):
        win = Window(title="T", width=200, height=150)
        runner = headless_runner(win)

        win.set_size_constraints(300, 200)
        assert runner.headless_window.size_constraints["min_width"] == 300

        win.clear_size_constraints()
        assert runner.headless_window.size_constraints is None


class TestWindowCornerRadius:
    """无边框窗口圆角：构造参数 / 属性转发 / 校验 / 平台下发"""

    def test_default_is_zero(self):
        win = Window(title="T", width=200, height=150)
        assert win.corner_radius == 0.0
        assert win._corner_radius == 0.0

    def test_constructor_value(self):
        win = Window(title="T", width=200, height=150, corner_radius=12)
        assert win.corner_radius == 12.0

    def test_property_forwards_to_platform(self):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150)
        win._platform_window = MagicMock()
        win.corner_radius = 10
        win._platform_window.set_corner_radius.assert_called_once_with(10.0)
        assert win.corner_radius == 10.0

    def test_invalid_values(self):
        win = Window(title="T", width=200, height=150)
        with pytest.raises(TypeError):
            win.corner_radius = "10"  # type: ignore[assignment]
        with pytest.raises(ValueError):
            win.corner_radius = -1
        with pytest.raises(ValueError):
            win.corner_radius = float("nan")
        assert win.corner_radius == 0.0

    def test_no_platform_window_is_safe(self):
        win = Window(title="T", width=200, height=150)
        win.corner_radius = 6  # 未 attach 平台窗口：只存值，不抛异常
        assert win.corner_radius == 6.0

    def test_finalize_applies_radius(self):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150, title_bar=False, corner_radius=14)
        win._platform_window = MagicMock()
        win._finalize_platform_setup()
        win._platform_window.set_corner_radius.assert_called_once_with(14.0)

    def test_headless_records_radius(self, headless_runner):
        win = Window(title="T", width=200, height=150, title_bar=False, corner_radius=16)
        runner = headless_runner(win)
        win._finalize_platform_setup()
        calls = [c for c in runner.headless_window.calls if c["method"] == "set_corner_radius"]
        assert calls and calls[-1]["radius"] == 16.0


class TestWindowFrameAndTitleBar:
    """标题栏与系统边框正交（对齐 Electron frame + thickFrame）

    四种组合均有意义，UI 层只负责把两个独立布尔值下发；组合语义归平台。
    """

    def test_defaults(self):
        win = Window(title="T", width=200, height=150)
        assert win.title_bar is True
        assert win.frame is True
        assert win.is_title_bar_visible() is True
        assert win.is_frame_visible() is True

    def test_constructor_stores_both_dimensions(self):
        win = Window(title="T", width=200, height=150, title_bar=False, frame=False)
        assert win._title_bar is False
        assert win._frame is False

    @pytest.mark.parametrize(
        ("title_bar", "frame"),
        [(True, True), (True, False), (False, True), (False, False)],
    )
    def test_finalize_forwards_both_dimensions(self, title_bar, frame):
        """四种组合都必须独立下发，不能被平台合并成一个开关"""
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150, title_bar=title_bar, frame=frame)
        win._platform_window = MagicMock()
        win._finalize_platform_setup()
        win._platform_window.set_title_bar_visible.assert_called_once_with(title_bar)
        win._platform_window.set_frame_visible.assert_called_once_with(frame)

    def test_title_bar_property_forwards_to_platform(self):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150)
        win._platform_window = MagicMock()
        win.title_bar = False
        win._platform_window.set_title_bar_visible.assert_called_once_with(False)
        assert win.title_bar is False

    def test_frame_property_forwards_to_platform(self):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150)
        win._platform_window = MagicMock()
        win.frame = False
        win._platform_window.set_frame_visible.assert_called_once_with(False)
        assert win.frame is False

    def test_dimensions_are_independent(self):
        """改标题栏不得改动边框状态，反之亦然"""
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150, frame=False)
        win._platform_window = MagicMock()
        win.hide_title_bar()
        assert win.frame is False
        win._platform_window.set_frame_visible.assert_not_called()

        win.show_title_bar()
        assert win.frame is False

    def test_title_bar_property_noop_when_unchanged(self):
        from unittest.mock import MagicMock

        win = Window(title="T", width=200, height=150)
        win._platform_window = MagicMock()
        win.title_bar = True
        win.frame = True
        win._platform_window.set_title_bar_visible.assert_not_called()
        win._platform_window.set_frame_visible.assert_not_called()

    def test_legacy_backend_without_frame_support(self):
        """旧后端只实现标题栏时，frame 只记录状态、不抛异常"""

        class _LegacyPlatformWindow:
            handle = 1

            def set_icon(self, *args, **kwargs):
                return True

            def set_corner_radius(self, radius):
                pass

            def set_title_bar_visible(self, visible):
                pass

            def is_title_bar_visible(self):
                return True

        win = Window(title="T", width=200, height=150)
        win._platform_window = _LegacyPlatformWindow()  # type: ignore[assignment]
        win.frame = False
        assert win.frame is False
        assert win.is_frame_visible() is False
        win._finalize_platform_setup()  # 不得因缺少 set_frame_visible 抛异常

    def test_headless_records_both_dimensions(self, headless_runner):
        win = Window(title="T", width=200, height=150, title_bar=False, frame=True)
        runner = headless_runner(win)
        win._finalize_platform_setup()
        methods = [c["method"] for c in runner.headless_window.calls]
        assert "set_title_bar_visible" in methods
        assert "set_frame_visible" in methods
        frame_calls = [c for c in runner.headless_window.calls if c["method"] == "set_frame_visible"]
        assert frame_calls[-1]["visible"] is True


class TestIWindowUiCoverage:
    """IWindow 公开能力在 UI 层的可达性守卫（防止再现「平台有、UI 无入口」的断头链路）

    每个 IWindow 公开成员必须满足其一：
    1. Window 上存在同名成员（或类注解，如 hwnd）；
    2. 在 ``_UI_ALIASES`` 中声明的等价入口存在；
    3. 在 ``_INTERNAL_ONLY`` 白名单（平台/渲染管线内部驱动，不提供 UI 直呼入口）。
    """

    # 名称不同但语义等价的 UI 入口
    _UI_ALIASES = {
        "handle": "hwnd",
        "set_title": "title",
        "get_title": "title",
        "set_position": "move_to",
        "set_size": "resize",
        "invalidate_rect": "invalidate",
        "set_scale_factor": "scale_factor",
        "get_scale_factor": "scale_factor",
        "set_title_bar_visible": "show_title_bar",
    }

    # 平台/管线内部驱动（由 run()/close()/FocusManager/帧循环负责）
    _INTERNAL_ONLY = {
        "show_after_first_paint",
        "destroy",
        "register_root_component",
        "schedule_repaint",
        "stop_animation_timer",
        "get_dpi_scale",
        "get_monitor_refresh_rate",
        "capture_mouse",
        "release_mouse_capture",
    }

    def test_every_iwindow_member_has_ui_entry_or_whitelist(self):
        from tiny_gui.platform.window import IWindow

        reachable = set(dir(Window)) | set(getattr(Window, "__annotations__", {}))
        missing = []
        for name, member in vars(IWindow).items():
            if name.startswith("_"):
                continue
            if not callable(member) and not isinstance(member, property):
                continue
            if name in reachable or name in self._INTERNAL_ONLY:
                continue
            alias = self._UI_ALIASES.get(name)
            if alias and alias in reachable:
                continue
            missing.append(name)

        assert missing == [], f"IWindow 公开成员缺少 UI 入口（补包装或加入白名单）: {missing}"


class _OverlayTracker(Component):
    """记录生命周期钩子（浮层栈清理测试用）"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.lifecycle = []

    def on_mount(self):
        self.lifecycle.append("on_mount")

    def on_unmount(self):
        self.lifecycle.append("on_unmount")


class TestOverlayLifecycleCleanup:
    """浮层栈组件不在 _children 树中：窗口卸载时必须统一清理"""

    def test_push_mounts_component(self, headless_runner):
        win = Window(title="T", width=400, height=300)
        headless_runner(win)
        tracker = _OverlayTracker()
        win.show_overlay(tracker, layer="dropdown")
        assert tracker._is_mounted is True
        assert tracker.lifecycle == ["on_mount"]

    def test_window_unmount_unmounts_overlay_entries(self, headless_runner):
        win = Window(title="T", width=400, height=300)
        runner = headless_runner(win)
        tracker = _OverlayTracker()
        win.show_overlay(tracker, layer="dropdown")

        win.unmount()
        assert tracker._is_mounted is False
        assert tracker.lifecycle == ["on_mount", "on_unmount"]

        # runner teardown 再次 unmount 不应报错（幂等）
        runner.teardown()
