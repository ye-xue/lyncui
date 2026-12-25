"""Loading 服务（O3.3）

- 引用计数：多次 ``show()`` 需同样次数 ``hide()``；
- ``"loading"`` 层（默认在 modal 之下，可调整宿主层顺序）；
- 默认阻塞命中/焦点（条目 barrier）；``blocking=False`` 时放行穿透；
- 遮罩 alpha 默认直接取主题 ``bg_mask.a``（0–255，阻塞 / 非阻塞同源，F-INFRA-05）；
  显式 ``overlay_opacity`` 覆盖仍生效；
- 窗口关闭自动清理。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Column, Component, Window
from lyncui.ui.services.loading import LoadingService


class _Focusable(Component):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.width = 40
        self.height = 20

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(40, 20)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_mount(self):
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)


def _make_window(headless_runner, content=None):
    win = Window(title="loading-service", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestReferenceCounting:
    def test_nested_show_hide_counts(self, headless_runner):
        win, runner = _make_window(headless_runner)

        win.loading.show("加载中")
        runner.pump_frame()
        assert win.loading.count == 1
        assert win.loading.is_visible is True
        view = win.loading.view
        assert win.overlay_host.layer_for(view) is not None
        assert win.overlay_host.layer_for(view).name == "loading"

        win.loading.show("仍然加载")
        assert win.loading.count == 2
        assert view.text == "仍然加载"

        win.loading.hide()
        runner.pump_frame()
        assert win.loading.count == 1
        assert view.visible is True  # 仍有一次 show 未 hide

        win.loading.hide()
        runner.pump_frame()
        assert win.loading.count == 0
        assert view.visible is False
        # 视图与层保留（可再次 show 复用）
        assert win.overlay_host.layer_for(view) is not None

    def test_hide_without_show_is_noop(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.hide()
        runner.pump_frame()
        assert win.loading.count == 0
        assert win.loading.view is None

    def test_reshow_reuses_view(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show()
        runner.pump_frame()
        view = win.loading.view
        win.loading.hide()
        win.loading.show("再次")
        runner.pump_frame()

        assert win.loading.view is view
        assert view.visible is True
        assert view.text == "再次"

    def test_show_without_text_clears_stale_label(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show("加载中…")
        runner.pump_frame()
        view = win.loading.view
        assert view.text == "加载中…"

        win.loading.hide()
        win.loading.show()  # 无文本：不应沿用上一轮标语
        runner.pump_frame()
        assert view.text == ""
        assert view._label.visible is False

        win.loading.show("再次")
        win.loading.show()
        runner.pump_frame()
        assert view.text == ""


class TestBlockingSemantics:
    def test_default_blocks_hit_and_clears_focus(self, headless_runner):
        focusable = _Focusable()
        win, runner = _make_window(headless_runner, Column(children=[focusable]))
        win.focus_manager.request_focus(focusable)

        win.loading.show()
        runner.pump_frame()

        view = win.loading.view
        assert view.blocking is True
        assert win.overlay_host._get_entry(view).barrier is True
        assert win.focus_manager.get_focused() is None  # 遮挡 → 焦点被校正
        assert win.find_component_at(10, 10) is not focusable
        assert win.overlay_host.is_blocked_by_opaque(focusable) is True

    def test_non_blocking_opt_out_passes_hit_and_focus(self, headless_runner):
        focusable = _Focusable()
        win, runner = _make_window(headless_runner, Column(children=[focusable]))
        win.focus_manager.request_focus(focusable)

        win.loading.show("视觉提示", blocking=False)
        runner.pump_frame()

        view = win.loading.view
        assert view.blocking is False
        assert win.overlay_host._get_entry(view).barrier is False
        assert win.focus_manager.get_focused() is focusable
        assert win.overlay_host.is_blocked_by_opaque(focusable) is False
        assert win.find_component_at(10, 10) is focusable

    def test_switch_between_blocking_modes(self, headless_runner):
        win, runner = _make_window(headless_runner, Column(children=[_Focusable()]))

        win.loading.show("a")
        runner.pump_frame()
        view = win.loading.view
        assert view.blocking is True
        assert win.overlay_host._get_entry(view).barrier is True

        win.loading.hide()
        win.loading.show("b", blocking=False)
        runner.pump_frame()
        assert view.blocking is False
        assert win.overlay_host._get_entry(view).barrier is False

        win.loading.show("c")
        runner.pump_frame()
        assert view.blocking is True
        assert win.overlay_host._get_entry(view).barrier is True


def _mask_alpha(ctx, width: float, height: float) -> int:
    for call in ctx.draw_rectangle.call_args_list:
        rect = call.args[0]
        fill = call.kwargs.get("fill_color")
        if (
            rect.x == 0
            and rect.y == 0
            and abs(rect.width - width) < 1e-6
            and abs(rect.height - height) < 1e-6
            and fill is not None
            and fill.a > 0
        ):
            return int(fill.a)
    raise AssertionError("未找到遮罩绘制")


class TestSurface:
    def test_mask_alpha_uses_theme_token_directly(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show()
        runner.pump_frame()

        view = win.loading.view
        view.width, view.height = 400, 300
        ctx = MagicMock()
        view.render(ctx)
        assert _mask_alpha(ctx, 400, 300) == int(theme_manager.current_theme.bg_mask.a)

    def test_non_blocking_mask_uses_theme_token(self, headless_runner):
        """非阻塞遮罩与阻塞同源：直接取主题 bg_mask 自带 alpha（F-INFRA-05）。"""
        win, runner = _make_window(headless_runner)
        win.loading.show(blocking=False)
        runner.pump_frame()

        view = win.loading.view
        view.width, view.height = 400, 300
        ctx = MagicMock()
        view.render(ctx)
        bg_mask = theme_manager.current_theme.bg_mask
        assert _mask_alpha(ctx, 400, 300) == int(bg_mask.a)

    def test_explicit_overlay_opacity_override(self, headless_runner):
        """显式 overlay_opacity 仍生效（None = 不覆盖主题 bg_mask 原值）。"""
        win, runner = _make_window(headless_runner)
        win.loading.show(blocking=False, overlay_opacity=0.5)
        runner.pump_frame()

        view = win.loading.view
        view.width, view.height = 400, 300
        ctx = MagicMock()
        view.render(ctx)
        assert _mask_alpha(ctx, 400, 300) == int(round(0.5 * 255))
        assert view.overlay_opacity == 0.5

        win.loading.show()  # 后续 show 不显式覆盖 → 回到 bg_mask 原值
        runner.pump_frame()
        assert view.overlay_opacity is None

    def test_text_is_laid_out_and_visible(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()

        view = win.loading.view
        assert view.text == "加载中"
        assert view._label.visible is True
        assert view._label.width > 0
        assert view._label.color == theme_manager.current_theme.white


class TestLifecycle:
    def test_window_close_disposes_view(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show("loading")
        runner.pump_frame()
        view = win.loading.view

        win.close()

        assert win.overlay_host.layer_for(view) is None
        assert view._is_mounted is False
        with pytest.raises(RuntimeError):
            win.loading.show("after-close")

    def test_two_windows_isolated(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)
        win_a.loading.show("A")
        runner_a.pump_frame()
        runner_b.pump_frame()

        assert win_a.loading.view is not win_b.loading.view
        assert win_a.loading.count == 1
        assert win_b.loading.count == 0
        win_a.close()
        win_b.close()

    def test_service_is_registered_per_window(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        service = win._services.get("loading")
        assert isinstance(service, LoadingService)
        assert service.window is win


class TestHiddenAnimationPause:
    """隐藏条目暂停动画（§2）：隐藏即暂停、显示续播，注册关系不丢失。"""

    def test_hide_pauses_loading_animation(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()
        view = win.loading.view
        assert view is not None
        assert win.animation_manager.has_active_animations() is True

        win.loading.hide()
        runner.pump_frame()

        assert win.animation_manager.has_active_animations() is False
        # 暂停而非注销：Spin 仍在注册表中，显示恢复后才能续播
        assert view._spinner in win.animation_manager._animatables

    def test_hidden_loading_stays_frozen_and_resumes_on_show(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()
        view = win.loading.view
        assert view is not None
        spinner = view._spinner

        win.loading.hide()
        runner.pump_frame()
        frozen_angle = spinner.animation_frame
        for _ in range(4):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
        assert spinner.animation_frame == frozen_angle

        win.loading.show("回来了")
        runner.pump_frame()
        assert win.animation_manager.has_active_animations() is True
        win.animation_manager._process_frame(1 / 60)
        assert spinner.animation_frame != frozen_angle

    def test_paused_loading_survives_other_animation_frames(self, headless_runner):
        """隐藏期间由其他动画推进若干帧（可能触发剪枝路径）后仍能续播。"""
        from lyncui.core.animation import AnimationController

        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()
        view = win.loading.view
        assert view is not None
        spinner = view._spinner

        win.loading.hide()
        runner.pump_frame()
        frozen_angle = spinner.animation_frame

        controller = AnimationController(duration=10.0)
        controller.forward()
        win.animation_manager.register(controller)
        for _ in range(5):
            runner.pump_frame()
        assert spinner.animation_frame == frozen_angle
        assert spinner in win.animation_manager._animatables

        controller.stop()
        win.animation_manager.unregister(controller)
        runner.pump_frame()

        win.loading.show()
        runner.pump_frame()
        win.animation_manager._process_frame(1 / 60)
        assert spinner.animation_frame != frozen_angle

    def test_hidden_modal_spin_pauses_and_exit_animation_completes(self, headless_runner):
        """隐藏 Modal 内的 Spin 不维持帧循环；Modal 退出动画仍能完成并移除。"""
        from lyncui.ui import Modal, Spin, Text

        modal = Modal(child=Spin())
        win, runner = _make_window(headless_runner, Text("base"))
        win.add_child(modal)
        modal.show()
        runner.pump_frame()
        layer = win.overlay_host.layer_for(modal)
        assert layer is not None

        # 淡入动画完成：只剩 Modal 内 Spin（可见时保持活跃）
        modal._anim_ctrl._elapsed = modal._anim_ctrl._duration
        modal._anim_ctrl._active = False
        runner.pump_frame()
        assert win.animation_manager.has_active_animations() is True

        modal.hide()
        runner.pump_frame()  # 启动淡出（条目在退出动画期间仍视为可见）
        assert win.overlay_host.contains(modal) is True

        # 淡出自然完成 → 条目隐藏、Spin 暂停、帧循环可空闲
        modal._anim_ctrl._elapsed = modal._anim_ctrl._duration
        runner.pump_frame()
        assert modal._anim_ctrl.is_animation_active() is False
        assert win.animation_manager.has_active_animations() is False

    def test_minimize_restore_with_hidden_loading_stays_idle(self, headless_runner):
        """只有隐藏 loading 时，最小化 → 恢复不重新调度帧循环。"""
        from lyncui.core.events import EventType, WindowEvent, WindowInputEvent

        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()
        win.loading.hide()
        runner.pump_frame()
        assert win.animation_manager.has_active_animations() is False

        win.handle_event(WindowInputEvent(EventType.WINDOW_MINIMIZE, WindowEvent()))
        start = len(runner.headless_window.calls)
        win.handle_event(WindowInputEvent(EventType.WINDOW_RESTORE, WindowEvent()))

        methods = [call["method"] for call in runner.headless_window.calls[start:]]
        assert "schedule_repaint" not in methods

    def test_restore_reschedules_visible_loading_animation(self, headless_runner):
        """恢复时仍有可见 loading → 重新调度帧循环。"""
        from lyncui.core.events import EventType, WindowEvent, WindowInputEvent

        win, runner = _make_window(headless_runner)
        win.loading.show("加载中")
        runner.pump_frame()

        win.handle_event(WindowInputEvent(EventType.WINDOW_MINIMIZE, WindowEvent()))
        start = len(runner.headless_window.calls)
        win.handle_event(WindowInputEvent(EventType.WINDOW_RESTORE, WindowEvent()))

        methods = [call["method"] for call in runner.headless_window.calls[start:]]
        assert "schedule_repaint" in methods
