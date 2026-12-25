"""测试 AnimationManager 动画管理器"""

from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.core.animation import (
    Animatable,
    Animation,
    AnimationController,
    AnimationFrame,
    AnimationManager,
    ColorTween,
    CubicBezierCurve,
    Curve,
    CurvedAnimation,
    Curves,
    EaseInCurve,
    EaseInOutCurve,
    EaseOutCurve,
    LinearCurve,
    ParallelAnimationGroup,
    SequentialAnimationGroup,
    Tween,
)


class _MockAnimatable(Animatable):
    """模拟动画对象"""

    def __init__(self, name="", active=True):
        self.name = name
        self._active = active
        self.frame_count = 0
        self.last_frame = None

    def on_animation_frame(self, frame):
        self.frame_count += 1
        self.last_frame = frame

    def is_animation_active(self):
        return self._active

    def set_active(self, active):
        self._active = active


class _PausableAnimatable(_MockAnimatable):
    """可暂停的动画桩（模拟隐藏浮层内的 loading 指示器）"""

    def __init__(self, name="", active=True, paused=False):
        super().__init__(name, active)
        self._paused = paused

    def is_animation_paused(self):
        return self._paused

    def set_paused(self, paused):
        self._paused = paused


class _MockWindow:
    """模拟窗口"""

    def __init__(self):
        self.perf_stats = MagicMock()
        self._repaint_count = 0

    def request_repaint(self):
        self._repaint_count += 1


class TestAnimationManager:
    def test_default_state(self):
        am = AnimationManager()
        assert am._is_running is False
        assert am._animatables == []

    def test_set_window(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        assert am._window is window

    def test_register_animatable(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.register(anim)
        assert anim in am._animatables
        assert len(am._animatables) == 1

    def test_register_duplicate(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.register(anim)
        am.register(anim)
        assert len(am._animatables) == 1

    def test_register_multiple(self):
        am = AnimationManager()
        a1 = _MockAnimatable("a1")
        a2 = _MockAnimatable("a2")
        am.register(a1)
        am.register(a2)
        assert len(am._animatables) == 2

    def test_register_starts_animation(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        anim = _MockAnimatable("test")
        am.register(anim)
        assert am._is_running is True
        assert window._repaint_count == 1

    def test_unregister(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.register(anim)
        am.unregister(anim)
        assert anim not in am._animatables

    def test_unregister_nonexistent(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.unregister(anim)

    def test_unregister_stops_when_empty(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        anim = _MockAnimatable("test")
        am.register(anim)
        assert am._is_running is True
        am.unregister(anim)
        assert am._is_running is False

    def test_register_without_window_does_not_start(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.register(anim)
        assert anim in am._animatables
        assert am._is_running is False

    def test_register_with_window_starts(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        anim = _MockAnimatable("test")
        am.register(anim)
        assert am._is_running is True

    def test_stop(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        anim = _MockAnimatable("test")
        am.register(anim)
        assert am._is_running is True
        am.stop()
        assert am._is_running is False

    def test_cleanup(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        a1 = _MockAnimatable("a1")
        a2 = _MockAnimatable("a2")
        am.register(a1)
        am.register(a2)
        assert len(am._animatables) == 2
        am.cleanup()
        assert len(am._animatables) == 0
        assert am._is_running is False

    def test_process_frame_updates_animatables(self):
        am = AnimationManager()
        am._is_running = True
        anim = _MockAnimatable("test")
        am.register(anim)
        am._process_frame(0.016)
        assert anim.frame_count == 1
        assert anim.last_frame is not None
        assert anim.last_frame.delta_time == 0.016

    def test_process_frame_skips_inactive(self):
        am = AnimationManager()
        am._is_running = True
        anim = _MockAnimatable("test", active=False)
        am.register(anim)
        am._process_frame(0.016)
        assert anim.frame_count == 0

    def test_process_frame_cleans_inactive(self):
        am = AnimationManager()
        am._is_running = True
        a1 = _MockAnimatable("a1", active=True)
        a2 = _MockAnimatable("a2", active=False)
        am.register(a1)
        am.register(a2)
        assert len(am._animatables) == 2
        am._process_frame(0.016)
        assert len(am._animatables) == 1
        assert a1 in am._animatables

    def test_process_frame_clamps_large_delta(self):
        am = AnimationManager()
        am._is_running = True
        anim = _MockAnimatable("test")
        am.register(anim)
        am._process_frame(10.0)
        assert anim.frame_count == 1
        assert anim.last_frame.delta_time == am._MAX_DELTA

    def test_process_frame_stops_when_no_animatables(self):
        am = AnimationManager()
        am._is_running = True
        anim = _MockAnimatable("test", active=False)
        am.register(anim)
        am._process_frame(0.016)
        assert am._is_running is False

    def test_process_frame_guards_against_reentry(self):
        am = AnimationManager()
        am._is_running = True

        call_count = [0]

        class ReentrantAnimatable(Animatable):
            def is_animation_active(self):
                return True

            def on_animation_frame(self, frame):
                call_count[0] += 1
                if call_count[0] == 1:
                    am._process_frame(0.016)

        am.register(ReentrantAnimatable())
        am._process_frame(0.016)
        assert call_count[0] == 1

    def test_get_active_count(self):
        am = AnimationManager()
        a1 = _MockAnimatable("a1", active=True)
        a2 = _MockAnimatable("a2", active=False)
        a3 = _MockAnimatable("a3", active=True)
        am.register(a1)
        am.register(a2)
        am.register(a3)
        assert am.get_active_count() == 2

    def test_has_active_animations_true(self):
        am = AnimationManager()
        anim = _MockAnimatable("test", active=True)
        am.register(anim)
        assert am.has_active_animations() is True

    def test_has_active_animations_false(self):
        am = AnimationManager()
        anim = _MockAnimatable("test", active=False)
        am.register(anim)
        assert am.has_active_animations() is False

    def test_has_active_animations_empty(self):
        am = AnimationManager()
        assert am.has_active_animations() is False

    def test_has_active_animations_ignores_window_pause(self):
        """暂停只停帧调度，不改变逻辑活跃状态（T4.6）"""
        am = AnimationManager()
        anim = _MockAnimatable(active=True)
        am.register(anim)
        assert am.has_active_animations() is True
        # 窗口最小化暂停由 Window._animations_paused 表达，管理器语义不变
        assert am.has_active_animations() is True

    def test_animation_frame_creation(self):
        import time

        ts = time.time()
        frame = AnimationFrame(timestamp=ts, delta_time=0.016)
        assert frame.timestamp == ts
        assert frame.delta_time == 0.016

    def test_start_when_already_running(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        anim = _MockAnimatable("test")
        am.register(anim)
        repaint_before = window._repaint_count
        am.start()
        assert window._repaint_count == repaint_before

    def test_start_without_window(self):
        am = AnimationManager()
        am.start()
        assert am._is_running is False

    def test_many_animatables(self):
        am = AnimationManager()
        am._is_running = True
        anims = [_MockAnimatable(f"a{i}", active=True) for i in range(100)]
        for a in anims:
            am.register(a)
        assert len(am._animatables) == 100
        am._process_frame(0.016)
        for a in anims:
            assert a.frame_count == 1

    def test_register_without_window_does_not_start_and_track(self):
        am = AnimationManager()
        anim = _MockAnimatable("test")
        am.register(anim)
        assert am._is_running is False
        assert anim in am._animatables

    def test_start_triggers_repaint(self):
        am = AnimationManager()
        window = _MockWindow()
        am.set_window(window)
        am.start()
        assert window._repaint_count == 1
        assert am._is_running is True

    def test_register_group_removes_already_registered_children(self):
        """注册 AnimationGroup 时，自动移除已被单独注册的子控制器，避免双重推进"""
        am = AnimationManager()
        c1 = AnimationController(duration=1.0)
        c2 = AnimationController(duration=1.0)
        am.register(c1)
        am.register(c2)
        assert c1 in am._animatables and c2 in am._animatables
        group = ParallelAnimationGroup([c1, c2])
        am.register(group)
        # 子控制器应被移除，只保留 group
        assert c1 not in am._animatables
        assert c2 not in am._animatables
        assert group in am._animatables

    def test_register_child_of_registered_group_is_rejected(self):
        """已注册 group 后，单独注册其子控制器应被拒绝"""
        am = AnimationManager()
        c1 = AnimationController(duration=1.0)
        group = ParallelAnimationGroup([c1])
        am.register(group)
        am.register(c1)  # 应被跳过
        assert am._animatables.count(c1) == 0
        assert group in am._animatables


class TestAnimationPauseProtocol:
    """暂停协议：隐藏浮层内的循环动画（loading）暂停推进但保留注册（§2）。"""

    def test_process_frame_skips_paused_and_keeps_registered(self):
        am = AnimationManager()
        am._is_running = True
        paused = _PausableAnimatable("paused", paused=True)
        active = _MockAnimatable("active")
        am.register(paused)
        am.register(active)

        assert am._process_frame(0.016) is True
        assert paused.frame_count == 0  # 暂停项不推进
        assert active.frame_count == 1
        assert paused in am._animatables  # 保留注册（解除暂停后可续播）

    def test_only_paused_animations_report_no_active(self):
        am = AnimationManager()
        am._is_running = True
        paused = _PausableAnimatable("paused", paused=True)
        am.register(paused)

        assert am._process_frame(0.016) is False  # 无可见动画：帧循环应空闲
        assert am._is_running is True  # 不 stop（注册表非空，保留暂停项）
        assert paused in am._animatables
        assert am.has_active_animations() is False
        assert am.get_active_count() == 0

    def test_paused_animation_resumes_from_current_state(self):
        am = AnimationManager()
        am._is_running = True
        anim = _PausableAnimatable("paused")
        am.register(anim)

        anim.set_paused(True)
        am._process_frame(0.016)
        assert anim.frame_count == 0
        assert am._process_frame(0.016) is False

        anim.set_paused(False)
        assert am._process_frame(0.016) is True
        assert anim.frame_count == 1  # 未重新注册即可续播

    def test_transient_tick_keeps_ticker_registered_while_paused(self):
        """全部暂停时仍保留 transient 挂接：下一帧（如 show() 触发布局）可续播。"""
        from lyncui.core.scheduler import SchedulerBinding

        scheduler = SchedulerBinding()
        am = AnimationManager()
        am._scheduler = scheduler
        am._is_running = True
        anim = _PausableAnimatable("paused", paused=True)
        am.register(anim)
        scheduler.add_transient_callback(am._on_transient_tick)

        scheduler.handle_begin_frame(0.016)
        assert anim.frame_count == 0
        assert scheduler.transient_callback_count == 1  # 暂停期间保持挂接

        anim.set_paused(False)
        scheduler.handle_begin_frame(0.016)
        assert anim.frame_count == 1
        assert scheduler.transient_callback_count == 1


# ==================== 缓动曲线测试 ====================


class TestCurve:
    """测试缓动曲线"""

    def test_linear_curve(self):
        c = LinearCurve()
        assert c.transform(0) == 0
        assert c.transform(0.5) == 0.5
        assert c.transform(1) == 1

    def test_ease_in_curve(self):
        c = EaseInCurve()
        assert c.transform(0) == 0
        assert c.transform(0.5) == 0.25
        assert c.transform(1) == 1

    def test_ease_out_curve(self):
        c = EaseOutCurve()
        assert c.transform(0) == 0
        assert c.transform(0.5) == 0.75
        assert c.transform(1) == 1

    def test_ease_in_out_curve(self):
        c = EaseInOutCurve()
        assert c.transform(0) == 0
        assert c.transform(0.5) == 0.5
        assert c.transform(1) == 1
        assert c.transform(0.25) < 0.25

    def test_cubic_bezier_curve(self):
        c = CubicBezierCurve(0.25, 0.1, 0.25, 1.0)
        assert c.transform(0) == 0
        assert c.transform(1) == 1
        assert 0 < c.transform(0.5) < 1

    def test_cubic_bezier_clamps_x(self):
        c = CubicBezierCurve(2.0, 0.5, -1.0, 0.5)
        assert c._x1 == 1.0
        assert c._x2 == 0.0

    def test_curves_presets(self):
        for name in [
            "linear",
            "ease_in",
            "ease_out",
            "ease_in_out",
            "ease",
            "ease_in_cubic",
            "ease_out_cubic",
            "ease_in_out_cubic",
            "fast_out_slow_in",
            "decelerate",
            "accelerate",
        ]:
            curve = getattr(Curves, name)
            assert isinstance(curve, Curve)
            assert curve.transform(0) == 0
            assert curve.transform(1) == 1


# ==================== 补间动画测试 ====================


class TestTween:
    """测试补间动画"""

    def test_tween_lerp_start(self):
        t = Tween(0, 100)
        assert t.lerp(0) == 0

    def test_tween_lerp_end(self):
        t = Tween(0, 100)
        assert t.lerp(1) == 100

    def test_tween_lerp_mid(self):
        t = Tween(0, 100)
        assert t.lerp(0.5) == 50

    def test_tween_lerp_clamped(self):
        t = Tween(0, 100)
        assert t.lerp(-0.5) == 0
        assert t.lerp(1.5) == 100

    def test_tween_float(self):
        t = Tween(1.0, 2.0)
        assert t.lerp(0.5) == 1.5

    def test_color_tween(self):
        t = ColorTween("#000000", "#ffffff")
        assert t.lerp(0) == Color.from_hex("#000000")
        assert t.lerp(1) == Color.from_hex("#ffffff")
        mid = t.lerp(0.5)
        assert mid == Color.from_hex("#7f7f7f")

    def test_color_tween_alpha_endpoint_never_darker_than_both_ends(self):
        """回归：不透明 → 半透明不得出现更深的中间色（与 ``lerp_color`` 同源）。

        直通逐分量插值在「白 (255,255,255,a=255) → 4% 黑 (0,0,0,a=10)」上
        会给出合成亮度 189（两端为 255 / 245）。预乘 alpha 插值必须保持单调。
        """
        tween = ColorTween((255, 255, 255, 255), (0, 0, 0, 10))

        def composited_luma(color: Color) -> float:
            alpha = color.a / 255.0
            return sum(c * alpha + 255.0 * (1.0 - alpha) for c in (color.r, color.g, color.b)) / 3.0

        samples = [composited_luma(tween.lerp(i / 50.0)) for i in range(51)]
        for previous, current in zip(samples, samples[1:]):
            assert current <= previous + 1.0, samples
        assert min(samples) >= composited_luma(tween.lerp(1.0)) - 1.0

    def test_color_tween_endpoints_hit_exactly(self):
        tween = ColorTween((255, 255, 255, 255), (0, 0, 0, 10))
        assert tween.lerp(0) == Color(255, 255, 255, 255)
        assert tween.lerp(1) == Color(0, 0, 0, 10)
        assert tween.lerp(-1) == Color(255, 255, 255, 255)
        assert tween.lerp(2) == Color(0, 0, 0, 10)

    def test_color_tween_matches_component_lerp_color(self):
        """``ColorTween`` 与 ``ui.motion.lerp_color`` 必须同源（不得各写一套）。"""
        from lyncui.ui.motion import lerp_color

        begin = Color(30, 144, 255, 255)
        end = Color(255, 255, 255, 40)
        for step in range(0, 11):
            t = step / 10.0
            assert ColorTween(begin, end).lerp(t) == lerp_color(begin, end, t)

    def test_color_tween_tuple(self):
        t = ColorTween((0, 0, 0), (255, 255, 255))
        assert t.lerp(0.5) == Color.from_hex("#7f7f7f")


# ==================== 动画控制器测试 ====================


class TestAnimationController:
    """测试动画控制器"""

    def test_default_state(self):
        ctrl = AnimationController(duration=1.0)
        assert ctrl.value == 0
        assert ctrl.is_running is False
        assert ctrl.is_completed is False

    def test_forward_starts_animation(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        assert ctrl.is_running is True
        assert ctrl.is_completed is False

    def test_forward_preserves_current_value(self):
        ctrl = AnimationController(duration=1.0)
        ctrl._elapsed = 0.5
        ctrl.forward()
        assert ctrl.value == pytest.approx(0.5)

    def test_forward_from_start(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        assert ctrl._elapsed == 0
        assert ctrl.value == 0.0

    def test_reverse_starts_animation(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.reverse()
        assert ctrl.is_running is True

    def test_reverse_value_decreases(self):
        ctrl = AnimationController(duration=1.0)
        ctrl._elapsed = ctrl._duration
        ctrl.reverse()
        assert ctrl.value == pytest.approx(1.0)
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert ctrl.value == pytest.approx(0.5)

    def test_reverse_value_reaches_zero(self):
        ctrl = AnimationController(duration=1.0)
        ctrl._elapsed = ctrl._duration
        ctrl.reverse()
        frame = AnimationFrame(timestamp=0, delta_time=1.0)
        ctrl.on_animation_frame(frame)
        assert ctrl.value == pytest.approx(0.0)
        assert ctrl.is_completed is True
        assert ctrl.is_running is False

    def test_mid_animation_direction_change(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.3)
        ctrl.on_animation_frame(frame)
        assert ctrl.value == pytest.approx(0.3)
        ctrl.reverse()
        assert ctrl.value == pytest.approx(0.3)
        frame2 = AnimationFrame(timestamp=0, delta_time=0.2)
        ctrl.on_animation_frame(frame2)
        assert ctrl.value == pytest.approx(0.1)

    def test_auto_reverse_produces_oscillating_values(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.repeat(times=0, auto_reverse=True)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=1.0)
        ctrl.on_animation_frame(frame)
        assert ctrl._direction == -1
        assert ctrl.value == pytest.approx(1.0)
        ctrl.on_animation_frame(frame)
        assert ctrl._direction == 1
        assert ctrl.value == pytest.approx(0.0)

    def test_value_increases_with_frame(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert ctrl.value == 0.5

    def test_value_reaches_one(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=1.0)
        ctrl.on_animation_frame(frame)
        assert ctrl.value == 1.0
        assert ctrl.is_completed is True
        assert ctrl.is_running is False

    def test_value_with_curve(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, EaseInCurve())
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert curved.value == 0.25

    def test_stop(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        ctrl.stop()
        assert ctrl.is_running is False
        assert ctrl.is_completed is True

    def test_reset(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        ctrl.reset()
        assert ctrl._elapsed == 0
        assert ctrl.is_running is False
        assert ctrl.is_completed is False

    def test_repeat_infinite(self):
        ctrl = AnimationController(duration=0.5)
        ctrl.repeat(times=0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.6)
        ctrl.on_animation_frame(frame)
        assert ctrl.is_running is True
        assert ctrl._elapsed == pytest.approx(0.1)

    def test_repeat_finite(self):
        ctrl = AnimationController(duration=0.5)
        ctrl.repeat(times=2)
        ctrl.forward()
        for _ in range(3):
            frame = AnimationFrame(timestamp=0, delta_time=0.5)
            ctrl.on_animation_frame(frame)
        assert ctrl.is_completed is True

    def test_repeat_auto_reverse(self):
        ctrl = AnimationController(duration=0.5)
        ctrl.repeat(times=0, auto_reverse=True)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert ctrl._direction == -1

    def test_duration_setter(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.duration = 2.0
        assert ctrl.duration == 2.0

    def test_duration_setter_clamps_zero(self):
        ctrl = AnimationController(duration=1.0)
        ctrl.duration = -1.0
        assert ctrl.duration == 0

    def test_lifecycle_on_start(self):
        started = []
        ctrl = AnimationController(duration=1.0, on_start=lambda: started.append(True))
        ctrl.forward()
        assert len(started) == 1

    def test_lifecycle_on_end(self):
        ended = []
        ctrl = AnimationController(duration=0.5, on_end=lambda: ended.append(True))
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert len(ended) == 1

    def test_lifecycle_on_repeat(self):
        repeated = []
        ctrl = AnimationController(duration=0.5, on_repeat=lambda: repeated.append(True))
        ctrl.repeat(times=0)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert len(repeated) == 1

    def test_is_animation_active(self):
        ctrl = AnimationController(duration=1.0)
        assert ctrl.is_animation_active() is False
        ctrl.forward()
        assert ctrl.is_animation_active() is True

    def test_inactive_skips_frame(self):
        ctrl = AnimationController(duration=1.0)
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert ctrl._elapsed == 0


# ==================== 动画组测试 ====================


class TestAnimationGroup:
    """测试动画组"""

    def test_parallel_group_starts_all(self):
        c1 = AnimationController(duration=1.0)
        c2 = AnimationController(duration=1.0)
        group = ParallelAnimationGroup([c1, c2])
        group.start()
        assert c1.is_running is True
        assert c2.is_running is True

    def test_parallel_group_completes_when_all_done(self):
        c1 = AnimationController(duration=0.5)
        c2 = AnimationController(duration=0.5)
        group = ParallelAnimationGroup([c1, c2])
        group.start()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        group.on_animation_frame(frame)
        assert group.is_completed is True

    def test_parallel_group_not_done_when_one_active(self):
        c1 = AnimationController(duration=1.0)
        c2 = AnimationController(duration=0.5)
        group = ParallelAnimationGroup([c1, c2])
        group.start()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        group.on_animation_frame(frame)
        assert group.is_completed is False

    def test_sequential_group_plays_in_order(self):
        c1 = AnimationController(duration=0.5)
        c2 = AnimationController(duration=0.5)
        group = SequentialAnimationGroup([c1, c2])
        group.start()
        assert c1.is_running is True
        assert c2.is_running is False

    def test_sequential_group_advances(self):
        c1 = AnimationController(duration=0.5)
        c2 = AnimationController(duration=0.5)
        group = SequentialAnimationGroup([c1, c2])
        group.start()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        group.on_animation_frame(frame)
        assert c1.is_running is False
        assert c2.is_running is True

    def test_sequential_group_completes(self):
        c1 = AnimationController(duration=0.5)
        c2 = AnimationController(duration=0.5)
        group = SequentialAnimationGroup([c1, c2])
        group.start()
        for _ in range(2):
            frame = AnimationFrame(timestamp=0, delta_time=0.5)
            group.on_animation_frame(frame)
        assert group.is_completed is True

    def test_group_stop(self):
        c1 = AnimationController(duration=1.0)
        c2 = AnimationController(duration=1.0)
        group = ParallelAnimationGroup([c1, c2])
        group.start()
        group.stop()
        assert group.is_completed is True
        assert c1.is_completed is True
        assert c2.is_completed is True

    def test_group_reset(self):
        c1 = AnimationController(duration=1.0)
        group = SequentialAnimationGroup([c1])
        group.start()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        group.on_animation_frame(frame)
        group.reset()
        assert group.is_completed is False
        assert group._current_index == 0

    def test_group_add_remove(self):
        c1 = AnimationController(duration=1.0)
        c2 = AnimationController(duration=1.0)
        group = ParallelAnimationGroup([c1])
        group.add(c2)
        assert len(group.animations) == 2
        group.remove(c1)
        assert len(group.animations) == 1

    def test_group_is_animation_active(self):
        group = ParallelAnimationGroup([])
        assert group.is_animation_active() is False
        group.start()
        assert group.is_animation_active() is True


# ==================== CurvedAnimation 测试 ====================


class TestCurvedAnimation:
    def test_curved_animation_value(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, EaseInCurve())
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert curved.value == 0.25

    def test_curved_animation_listener(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        called = []
        curved.add_listener(lambda: called.append(True))
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.1)
        ctrl.on_animation_frame(frame)
        assert len(called) >= 1

    def test_curved_animation_remove_listener(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        called = []

        def cb():
            return called.append(True)

        curved.add_listener(cb)
        curved.remove_listener(cb)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.1)
        ctrl.on_animation_frame(frame)
        assert len(called) == 0

    def test_curved_animation_caches_value(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, EaseInCurve())
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        v1 = curved.value
        v2 = curved.value
        assert v1 == v2


# ==================== Animation<T> 测试 ====================


class TestAnimation:
    def test_animation_value(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert anim.value == 50.0

    def test_animation_value_with_curve(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, EaseInCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert anim.value == 25.0

    def test_animation_listener(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        called = []
        anim.add_listener(lambda: called.append(True))
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.1)
        ctrl.on_animation_frame(frame)
        assert len(called) >= 1

    def test_animation_remove_listener(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        called = []

        def cb():
            return called.append(True)

        anim.add_listener(cb)
        anim.remove_listener(cb)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.1)
        ctrl.on_animation_frame(frame)
        assert len(called) == 0

    def test_animation_caches_value(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        v1 = anim.value
        v2 = anim.value
        assert v1 == v2

    def test_tween_animate_returns_animation(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = Tween(0.0, 100.0).animate(curved)
        assert isinstance(anim, Animation)

    def test_color_tween_animate(self):
        ctrl = AnimationController(duration=1.0)
        curved = CurvedAnimation(ctrl, LinearCurve())
        anim = ColorTween("#000000", "#ffffff").animate(curved)
        ctrl.forward()
        frame = AnimationFrame(timestamp=0, delta_time=0.5)
        ctrl.on_animation_frame(frame)
        assert anim.value == Color.from_hex("#7f7f7f")


# ==================== 补充：AnimationController 边界测试 ====================


def test_duration_zero_value_is_one():
    """duration=0 时 value 返回 1.0"""
    ctrl = AnimationController(duration=0)
    assert ctrl.value == 1.0


def test_duration_negative_value_is_one():
    """duration 为负数时 value 返回 1.0"""
    ctrl = AnimationController(duration=-1.0)
    assert ctrl.value == 1.0


def test_listener_exception_does_not_block_others():
    """一个 listener 抛异常，其余 listener 仍被调用"""
    ctrl = AnimationController(duration=1.0)
    called = []
    ctrl.add_listener(lambda: called.append("first"))
    ctrl.add_listener(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    ctrl.add_listener(lambda: called.append("third"))
    ctrl.forward()
    assert called == ["first", "third"]


def test_stop_does_not_trigger_on_end():
    """stop() 设 _completed=True 但不触发 on_end 回调"""
    ended = []
    ctrl = AnimationController(duration=1.0, on_end=lambda: ended.append(True))
    ctrl.forward()
    ctrl.stop()
    assert ctrl.is_completed is True
    assert ended == []


def test_forward_triggers_listeners():
    """forward() 调用 _notify_listeners()"""
    ctrl = AnimationController(duration=1.0)
    called = []
    ctrl.add_listener(lambda: called.append(True))
    ctrl.forward()
    assert len(called) == 1


def test_reverse_triggers_listeners():
    """reverse() 调用 _notify_listeners()"""
    ctrl = AnimationController(duration=1.0)
    called = []
    ctrl.add_listener(lambda: called.append(True))
    ctrl.reverse()
    assert len(called) == 1


def test_forward_triggers_on_start():
    """forward() 触发 on_start 回调"""
    started = []
    ctrl = AnimationController(duration=1.0, on_start=lambda: started.append(True))
    ctrl.forward()
    assert len(started) == 1


def test_reverse_triggers_on_start():
    """reverse() 触发 on_start 回调"""
    started = []
    ctrl = AnimationController(duration=1.0, on_start=lambda: started.append(True))
    ctrl.reverse()
    assert len(started) == 1


# ==================== 补充：Animatable 基类测试 ====================


def test_animatable_default_is_not_active():
    """Animatable 基类默认 is_animation_active 返回 False"""
    a = Animatable()
    assert a.is_animation_active() is False


def test_animatable_default_on_frame():
    """Animatable 基类 on_animation_frame 为空操作"""
    a = Animatable()
    frame = AnimationFrame(timestamp=0, delta_time=0.016)
    a.on_animation_frame(frame)


# ==================== 补充：CubicBezierCurve 测试 ====================


def test_cubic_bezier_intermediate_values():
    """CubicBezierCurve 中间值的合理性"""
    c = CubicBezierCurve(0.4, 0.0, 0.2, 1.0)
    v025 = c.transform(0.25)
    v075 = c.transform(0.75)
    assert 0 < v025 < 1
    assert 0 < v075 < 1
    assert v025 < v075


def test_cubic_bezier_custom_params():
    """CubicBezierCurve 自定义参数的中间值"""
    c = CubicBezierCurve(0.7, 0.0, 1.0, 1.0)
    mid = c.transform(0.5)
    assert 0 <= mid <= 1


# ==================== 补充：ColorTween 非法格式测试 ====================


def test_color_tween_invalid_format():
    """ColorTween 构造时不支持的颜色格式抛出 ValueError

    注：from_hex 现在统一支持 '#RGB'/'#RRGGBB'/rgba()/元组，所以这些不再抛错。
    仅非字符串、非元组/列表的输入（如裸 int）抛 ValueError。
    """
    with pytest.raises(ValueError):
        ColorTween(123, "#ffffff")


# ==================== 补充：AnimationManager perf / 异常隔离测试 ====================


def test_process_frame_animatable_exception_does_not_block():
    """一个 Animatable 抛异常，其余仍继续执行"""
    am = AnimationManager()
    am._is_running = True

    class _CrashingAnimatable(Animatable):
        def is_animation_active(self):
            return True

        def on_animation_frame(self, frame):
            raise RuntimeError("boom")

    good = _MockAnimatable("good", active=True)
    crashing = _CrashingAnimatable()
    am.register(good)
    am.register(crashing)
    am._process_frame(0.016)
    assert good.frame_count == 1


def test_process_frame_records_perf_stats():
    """_process_frame 在 window 存在时记录 perf_stats"""
    am = AnimationManager()
    am._is_running = True
    window = _MockWindow()
    am.set_window(window)
    anim = _MockAnimatable("test", active=True)
    am.register(anim)
    am._process_frame(0.016)
    assert window.perf_stats.record_animation_frame.called


# ==================== 补充：CurvedAnimation / Animation dispose 测试 ====================


def test_curved_animation_dispose():
    """CurvedAnimation.dispose() 移除父级 listener 并清空自身"""
    ctrl = AnimationController(duration=1.0)
    curved = CurvedAnimation(ctrl, LinearCurve())
    assert len(ctrl._listeners) == 1
    curved.dispose()
    assert len(ctrl._listeners) == 0
    assert len(curved._listeners) == 0


def test_animation_dispose():
    """Animation.dispose() 移除父级 listener 并清空自身"""
    ctrl = AnimationController(duration=1.0)
    curved = CurvedAnimation(ctrl, LinearCurve())
    anim = Tween(0.0, 100.0).animate(curved)
    assert len(curved._listeners) == 1
    anim.dispose()
    assert len(curved._listeners) == 0
    assert len(anim._listeners) == 0


def test_curved_animation_duplicate_listener():
    """CurvedAnimation 重复添加同一 listener 不生效"""
    ctrl = AnimationController(duration=1.0)
    curved = CurvedAnimation(ctrl, LinearCurve())
    called = []

    def cb():
        return called.append(True)

    curved.add_listener(cb)
    curved.add_listener(cb)
    ctrl.forward()
    frame = AnimationFrame(timestamp=0, delta_time=0.1)
    ctrl.on_animation_frame(frame)
    assert len(called) == 1


def test_animation_duplicate_listener():
    """Animation 重复添加同一 listener 不生效"""
    ctrl = AnimationController(duration=1.0)
    curved = CurvedAnimation(ctrl, LinearCurve())
    anim = Tween(0.0, 100.0).animate(curved)
    called = []

    def cb():
        return called.append(True)

    anim.add_listener(cb)
    anim.add_listener(cb)
    ctrl.forward()
    frame = AnimationFrame(timestamp=0, delta_time=0.1)
    ctrl.on_animation_frame(frame)
    assert len(called) == 1


def test_animation_is_completed_falls_back():
    """Animation.is_completed 当父级无 is_completed 时返回 False"""
    ctrl = AnimationController(duration=1.0)
    curved = CurvedAnimation(ctrl, LinearCurve())
    anim = Animation(Tween(0.0, 100.0), curved)
    assert anim.is_completed is False
    ctrl.forward()
    frame = AnimationFrame(timestamp=0, delta_time=1.0)
    ctrl.on_animation_frame(frame)
    assert anim.is_completed is True


# ==================== 补充：动画组边界测试 ====================


def test_parallel_group_on_frame_when_inactive():
    """不活跃的 ParallelAnimationGroup 忽略帧"""
    c1 = AnimationController(duration=1.0)
    group = ParallelAnimationGroup([c1])
    frame = AnimationFrame(timestamp=0, delta_time=1.0)
    group.on_animation_frame(frame)
    assert c1._elapsed == 0


def test_sequential_group_on_frame_when_inactive():
    """不活跃的 SequentialAnimationGroup 忽略帧"""
    c1 = AnimationController(duration=1.0)
    group = SequentialAnimationGroup([c1])
    frame = AnimationFrame(timestamp=0, delta_time=1.0)
    group.on_animation_frame(frame)
    assert c1._elapsed == 0


def test_sequential_group_reset_sets_current_index():
    """SequentialAnimationGroup.reset() 重置 _current_index 为 0"""
    c1 = AnimationController(duration=0.5)
    c2 = AnimationController(duration=0.5)
    group = SequentialAnimationGroup([c1, c2])
    group.start()
    frame = AnimationFrame(timestamp=0, delta_time=0.5)
    group.on_animation_frame(frame)
    assert group._current_index == 1
    group.reset()
    assert group._current_index == 0
    assert group.is_completed is False
