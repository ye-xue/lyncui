"""组件生命周期测试

验证 ``HeadlessRunner`` 驱动的组件生命周期在无头环境下正确工作：
- ``before_mount`` / ``on_mount`` / ``on_unmount`` 钩子按序调用
- ``_is_mounted`` 标志在 mount/unmount 后正确切换
- ``pump_frame`` 触发布局 + 渲染
- ``setup`` / ``teardown`` 正确注入/恢复平台对象
- ``on_window_resize`` 在窗口尺寸变化时被通知
- 响应式属性更新触发重绘
- 子组件递归 mount/unmount
"""

import pytest

from lyncui.platform.headless import HeadlessRenderer, HeadlessRunner, HeadlessWindow
from lyncui.ui import Component, SizedBox, Text, Window
from lyncui.ui.core import BoxConstraints

# ==================== 测试辅助：生命周期追踪组件 ====================


class LifecycleTracker(Component):
    """记录 before_mount / on_mount / on_unmount 调用顺序的组件。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.events = []

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(100, 50)
        return self.width, self.height

    def before_mount(self):
        self.events.append("before_mount")

    def on_mount(self):
        self.events.append("on_mount")

    def on_unmount(self):
        self.events.append("on_unmount")


# ==================== mount / unmount 钩子 ====================


class TestLifecycleHooks:
    def test_before_mount_then_on_mount_on_setup(self, headless_runner):
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        headless_runner(win)
        # setup 调用 win.mount()，应触发 before_mount + on_mount
        assert "before_mount" in tracker.events
        assert "on_mount" in tracker.events
        # 顺序：before_mount 在 on_mount 之前
        assert tracker.events.index("before_mount") < tracker.events.index("on_mount")

    def test_on_unmount_on_teardown(self):
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        runner = HeadlessRunner(win)
        runner.setup()
        assert "on_unmount" not in tracker.events
        runner.teardown()
        assert "on_unmount" in tracker.events

    def test_is_mounted_flag(self):
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        runner = HeadlessRunner(win)
        assert tracker._is_mounted is False
        runner.setup()
        assert tracker._is_mounted is True
        runner.teardown()
        assert tracker._is_mounted is False

    def test_mount_only_once(self, headless_runner):
        """重复 mount 不应重复触发钩子。"""
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        headless_runner(win)
        count_before = len([e for e in tracker.events if e == "on_mount"])
        win.mount()  # 再 mount 一次
        count_after = len([e for e in tracker.events if e == "on_mount"])
        assert count_before == count_after == 1


# ==================== 子组件递归生命周期 ====================


class TestRecursiveLifecycle:
    def test_child_mounted_after_parent(self, headless_runner):
        parent = LifecycleTracker()
        child = LifecycleTracker()
        parent.add_child(child)
        win = Window(title="T", width=400, height=300, child=parent)
        headless_runner(win)
        # 两者都应已 mount
        assert parent._is_mounted is True
        assert child._is_mounted is True

    def test_child_unmounted_with_parent(self):
        parent = LifecycleTracker()
        child = LifecycleTracker()
        parent.add_child(child)
        win = Window(title="T", width=400, height=300, child=parent)
        runner = HeadlessRunner(win)
        runner.setup()
        assert child._is_mounted is True
        runner.teardown()
        assert child._is_mounted is False
        assert "on_unmount" in child.events


# ==================== pump_frame 触发布局与渲染 ====================


class TestPumpFrame:
    def test_pump_frame_returns_context(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert ctx is not None
        assert ctx is runner.context

    def test_first_frame_sets_layout(self, headless_runner):
        """首次 pump_frame 应执行布局，设置组件尺寸。"""
        sb = SizedBox(width=100, height=50, child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=sb)
        runner = headless_runner(win)
        runner.pump_frame()
        # SizedBox 应已布局
        assert sb.width == 100
        assert sb.height == 50

    def test_pump_frame_renders(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("rendered"))
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "rendered" in ctx.texts()

    def test_multiple_pump_frames_safe(self, headless_runner):
        """连续多次 pump_frame 不应抛异常。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        for _ in range(5):
            runner.pump_frame()
        # 至少最后一次有渲染输出
        assert runner.context.method_count("draw_text") >= 1


# ==================== setup / teardown 注入与恢复 ====================


class TestSetupTeardown:
    def test_setup_injects_headless_window(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win)
        assert win._platform_window is None
        runner.setup()
        assert isinstance(win._platform_window, HeadlessWindow)
        runner.teardown()
        assert win._platform_window is None

    def test_setup_injects_headless_renderer(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        original_renderer = win._renderer
        runner = HeadlessRunner(win)
        runner.setup()
        assert isinstance(win._renderer, HeadlessRenderer)
        runner.teardown()
        # 恢复原 renderer
        assert win._renderer is original_renderer

    def test_setup_sets_hwnd(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win)
        assert win.hwnd is None
        runner.setup()
        assert win.hwnd is not None
        runner.teardown()
        assert win.hwnd is None

    def test_setup_registers_root_component(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win)
        runner.setup()
        # HeadlessWindow 应记录 register_root_component
        hw = runner.headless_window
        assert any(c["method"] == "register_root_component" for c in hw.calls)
        runner.teardown()

    def test_setup_configured_dimensions_override_window(self):
        """HeadlessRunner(width=, height=) 覆盖 Window 尺寸。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win, width=500, height=400)
        runner.setup()
        assert win.width == 500
        assert win.height == 400
        runner.teardown()


# ==================== on_window_resize 通知 ====================


class TestWindowResizeNotification:
    def test_on_window_resize_called_on_resize(self, headless_runner):
        calls = []

        class ResizeAware(LifecycleTracker):
            def on_window_resize(self, nw, nh, ow, oh):
                calls.append((nw, nh, ow, oh))

        tracker = ResizeAware()
        win = Window(title="T", width=400, height=300, child=tracker)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.resize(500, 400)
        assert len(calls) >= 1
        nw, nh, ow, oh = calls[0]
        assert (nw, nh) == (500, 400)
        assert (ow, oh) == (400, 300)

    def test_on_window_resize_not_called_without_change(self, headless_runner):
        calls = []

        class ResizeAware(LifecycleTracker):
            def on_window_resize(self, nw, nh, ow, oh):
                calls.append((nw, nh, ow, oh))

        tracker = ResizeAware()
        win = Window(title="T", width=400, height=300, child=tracker)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.resize(400, 300)  # 同尺寸
        assert len(calls) == 0


# ==================== 响应式更新触发重绘 ====================


class TestReactiveUpdate:
    def test_text_change_triggers_repaint(self, headless_runner):
        """修改 Text.text 后下一帧应渲染新文本。"""
        txt = Text("old")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        runner.pump_frame()
        assert "old" in runner.context.texts()
        txt.text = "new"
        ctx = runner.pump_frame()
        assert "new" in ctx.texts()
        assert "old" not in ctx.texts()

    def test_request_repaint_marks_dirty(self, headless_runner):
        """组件 request_repaint 后下一帧应重新渲染。"""
        txt = Text("hi")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        runner.pump_frame()
        calls_before = runner.context.method_count("draw_text")
        txt.request_repaint()
        runner.pump_frame()
        calls_after = runner.context.method_count("draw_text")
        assert calls_after >= calls_before


# ==================== 上下文管理器生命周期 ====================


class TestContextManagerLifecycle:
    def test_context_manager_setup_teardown_pair(self):
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        with HeadlessRunner(win):
            assert tracker._is_mounted is True
            assert "on_mount" in tracker.events
        assert tracker._is_mounted is False
        assert "on_unmount" in tracker.events

    def test_context_manager_exception_still_teardowns(self):
        tracker = LifecycleTracker()
        win = Window(title="T", width=400, height=300, child=tracker)
        with pytest.raises(RuntimeError, match="boom"):
            with HeadlessRunner(win) as runner:
                runner.pump_frame()
                raise RuntimeError("boom")
        # 即使异常，teardown 应执行
        assert tracker._is_mounted is False
        assert "on_unmount" in tracker.events


# ==================== headless_window fixture 生命周期 ====================


class TestFixtureLifecycle:
    def test_headless_window_setup_done_during_test(self, headless_window):
        win, runner = headless_window
        assert runner._setup_done is True
        assert win._platform_window is not None

    def test_headless_runner_fixture_auto_teardowns(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        tracker = LifecycleTracker()
        win.add_child(tracker)
        headless_runner(win)
        assert tracker._is_mounted is True
        # fixture 退出后由 finalizer teardown——此处仅验证 setup 状态
