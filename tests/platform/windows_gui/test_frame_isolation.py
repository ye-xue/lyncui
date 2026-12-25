"""Phase 4.3: 真实双窗口帧调度 / 最小化隔离（--windows-gui 启用）。

单个 App 生命周期内验证：
- 双窗口各自动画 / 定时器并行推进，互不影响
- 最小化 B 只挂起 B 的帧循环，A 的动画继续推进
- 关闭 B 后 A 的动画与帧循环继续
"""

import pytest

from lyncui import App, Text
from lyncui.core.animation import AnimationController

pytestmark = pytest.mark.windows_gui


def _start_animation(win):
    controller = AnimationController(duration=2.0)
    win.animation_manager.register(controller)
    controller.forward()
    return controller


def test_two_real_windows_frames_and_minimize_are_isolated():
    app = App(quit_on_last_window_closed=False)
    win_a = app.create_window(title="lyncui frames A", width=220, height=140, child=Text("A"))
    win_b = app.create_window(title="lyncui frames B", width=220, height=140, child=Text("B"))
    ctrl_a = _start_animation(win_a)
    ctrl_b = _start_animation(win_b)
    ticks = {"a": 0, "b": 0}
    state = {}

    def tick_a():
        ticks["a"] += 1

    def tick_b():
        ticks["b"] += 1

    def fail(exc):
        state["error"] = exc
        app.quit()

    def phase1():
        try:
            state["a1"] = ctrl_a.value
            state["b1"] = ctrl_b.value
            win_b.minimize()
        except Exception as exc:  # pragma: no cover - 仅在真实后端异常时触发
            fail(exc)
            return
        win_a.timer_manager.set_timer(phase2, 250)

    def phase2():
        try:
            state["a2"] = ctrl_a.value
            state["b2"] = ctrl_b.value
            state["b_paused"] = win_b._animations_paused
            state["a_paused"] = win_a._animations_paused
        except Exception as exc:  # pragma: no cover
            fail(exc)
            return
        win_a.timer_manager.set_timer(phase3, 250)

    def phase3():
        try:
            state["a3"] = ctrl_a.value
            state["b3"] = ctrl_b.value
            state["ticks"] = dict(ticks)
            win_b.close()
        except Exception as exc:  # pragma: no cover
            fail(exc)
            return
        win_a.timer_manager.set_timer(phase4, 250)

    def phase4():
        try:
            state["a4"] = ctrl_a.value
        except Exception as exc:  # pragma: no cover
            fail(exc)
            return
        app.quit()

    win_a.timer_manager.set_interval(tick_a, 30)
    win_b.timer_manager.set_interval(tick_b, 30)
    win_a.timer_manager.set_timer(phase1, 300)
    # 看门狗：避免消息循环因异常/消息缺失而永久阻塞
    win_a.timer_manager.set_timer(lambda: (state.setdefault("timeout", True), app.quit()), 8000)

    try:
        app.run()

        assert "error" not in state, state.get("error")
        assert "timeout" not in state

        # 双窗口动画 / 定时器并行推进
        assert state["a1"] > 0.0
        assert state["b1"] > 0.0
        assert state["ticks"]["a"] > 0
        assert state["ticks"]["b"] > 0

        # 最小化 B 只挂起 B；A 继续推进
        assert state["b_paused"] is True
        assert state["a_paused"] is False
        assert state["a2"] > state["a1"]
        assert state["a3"] > state["a2"]
        assert state["b3"] == state["b2"]

        # 关闭 B 后 A 的动画继续推进
        assert win_b._closed is True
        assert state["a4"] > state["a3"]
        assert win_a._animations_paused is False
    finally:
        win_b.close()
        win_a.close()
        app.shutdown()
