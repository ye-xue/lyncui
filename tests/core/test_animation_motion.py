"""动画内核新增能力：antd 曲线 / CSS 缓动解析 / 回弹 Tween / 终值落位 / 动效门禁。"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import (
    Animatable,
    AnimationController,
    AnimationManager,
    CubicBezierCurve,
    Curves,
    Tween,
    curve_from_css,
    motion_gate_open,
    set_motion_gate,
)


class _MockAnimatable(Animatable):
    def __init__(self, active=True):
        self._active = active
        self.frame_count = 0
        self.stopped = False

    def on_animation_frame(self, frame):
        self.frame_count += 1

    def is_animation_active(self):
        return self._active

    def stop(self):
        self.stopped = True
        self._active = False


class _MockWindow:
    def __init__(self):
        self.perf_stats = MagicMock()
        self._repaint_count = 0

    def request_repaint(self):
        self._repaint_count += 1


class TestAntdCurves:
    """§3.2：补齐 antd 动效依赖的 6 条关键曲线。"""

    def test_six_curves_present(self):
        for name in (
            "ease_out_circ",
            "ease_in_out_circ",
            "ease_out_back",
            "ease_in_back",
            "ease_out_quint",
            "ease_in_quint",
        ):
            curve = getattr(Curves, name)
            assert isinstance(curve, CubicBezierCurve), name

    def test_curve_endpoints_and_midpoints(self):
        for name in ("ease_out_circ", "ease_in_out_circ", "ease_out_back", "ease_in_back"):
            curve = getattr(Curves, name)
            assert curve.transform(0.0) == 0.0
            assert curve.transform(1.0) == 1.0
            assert 0.0 < curve.transform(0.5) < 1.0 or name.endswith("_back")

    def test_ease_out_back_overshoots(self):
        """回弹曲线中段必须越过 1（y 控制点 1.46），否则不是回弹语义。"""
        assert Curves.ease_out_back.transform(0.5) > 1.0

    def test_ease_in_back_dips_below_zero(self):
        assert Curves.ease_in_back.transform(0.2) < 0.0

    def test_ease_out_circ_matches_css(self):
        reference = CubicBezierCurve(0.08, 0.82, 0.17, 1.0)
        probe = Curves.ease_out_circ
        for t in (0.1, 0.3, 0.5, 0.7, 0.9):
            assert probe.transform(t) == pytest.approx(reference.transform(t))


class TestCurveFromCss:
    """§3.1：easing token 是 CSS 字符串，需要 Curve 转换层。"""

    def test_cubic_bezier_string(self):
        curve = curve_from_css("cubic-bezier(0.4, 0, 0.2, 1)")
        assert isinstance(curve, CubicBezierCurve)
        assert curve.transform(0.5) == pytest.approx(0.8, abs=0.05)

    def test_named_curves(self):
        assert isinstance(curve_from_css("ease"), CubicBezierCurve)
        assert isinstance(curve_from_css("ease-in-out"), CubicBezierCurve)
        assert curve_from_css("linear").transform(0.37) == pytest.approx(0.37)

    def test_underscore_alias(self):
        assert curve_from_css("ease_in_out").transform(0.5) == pytest.approx(
            curve_from_css("ease-in-out").transform(0.5)
        )

    def test_curve_passthrough(self):
        curve = Curves.ease_out_circ
        assert curve_from_css(curve) is curve

    def test_cached_identity(self):
        assert curve_from_css("cubic-bezier(0.1, 0.2, 0.3, 0.4)") is curve_from_css(
            "cubic-bezier(0.1, 0.2, 0.3, 0.4)"
        )

    @pytest.mark.parametrize("bad", ["bogus", "cubic-bezier(1, 2)", "cubic-bezier(a,b,c,d)"])
    def test_invalid_raises(self, bad):
        with pytest.raises(ValueError):
            curve_from_css(bad)

    def test_non_string_raises(self):
        with pytest.raises(ValueError):
            curve_from_css(3)


class TestTweenClamp:
    def test_default_clamps(self):
        tween = Tween(0.0, 1.0)
        assert tween.lerp(1.4) == 1.0
        assert tween.lerp(-0.2) == 0.0

    def test_unclamped_preserves_overshoot(self):
        tween = Tween(0.0, 1.0, clamp=False)
        assert tween.lerp(1.4) == pytest.approx(1.4)
        assert tween.lerp(-0.2) == pytest.approx(-0.2)

    def test_animation_with_overshoot_curve(self):
        """Animation（Tween.animate）路径也要保留回弹。"""

        class _Source:
            def __init__(self):
                self.value = 0.0
                self._listeners = []

            def add_listener(self, cb):
                self._listeners.append(cb)

            def remove_listener(self, cb):
                if cb in self._listeners:
                    self._listeners.remove(cb)

            def push(self, value):
                self.value = value
                for cb in list(self._listeners):
                    cb()

        source = _Source()
        unclamped = Tween(0.0, 1.0, clamp=False).animate(source)
        source.push(Curves.ease_out_back.transform(0.5))
        assert unclamped.value > 1.0

        clamped = Tween(0.0, 1.0).animate(source)
        source.push(Curves.ease_out_back.transform(0.5))
        assert clamped.value == 1.0


class TestCompleteImmediately:
    """§9.4：关闭动效时终值落位 + 完成回调（不能只 stop）。"""

    def test_forward_completes_at_one(self):
        done = []
        ctrl = AnimationController(0.3, on_end=lambda: done.append(True))
        ctrl.forward()
        ctrl.complete_immediately()
        assert ctrl.value == 1.0
        assert ctrl.is_animation_active() is False
        assert ctrl.is_completed is True
        assert done == [True]

    def test_reverse_completes_at_zero(self):
        done = []
        ctrl = AnimationController(0.3, on_end=lambda: done.append(True))
        ctrl._elapsed = ctrl._duration  # 先到 1
        ctrl.reverse()
        assert ctrl.value == pytest.approx(1.0)
        ctrl.complete_immediately()
        assert ctrl.value == 0.0
        assert done == [True]

    def test_notifies_listeners_with_final_value(self):
        seen = []
        ctrl = AnimationController(0.2)
        curved = ctrl.value
        ctrl.add_listener(lambda: seen.append(ctrl.value))
        ctrl.forward()
        seen.clear()
        ctrl.complete_immediately()
        assert seen[-1] == 1.0
        assert curved == 0.0

    def test_idempotent_after_completion(self):
        done = []
        ctrl = AnimationController(0.2, on_end=lambda: done.append(True))
        ctrl.forward()
        ctrl.complete_immediately()
        ctrl.complete_immediately()
        assert done == [True]


class TestFinishAll:
    def test_finishes_controllers_and_clears_registry(self):
        am = AnimationManager()
        ended = []
        ctrl_a = AnimationController(0.3, on_end=lambda: ended.append("a"))
        ctrl_b = AnimationController(0.3, on_end=lambda: ended.append("b"))
        ctrl_a.forward()
        ctrl_b.reverse()
        am.register(ctrl_a)
        am.register(ctrl_b)
        am.finish_all()
        assert sorted(ended) == ["a", "b"]
        assert ctrl_a.value == 1.0
        assert ctrl_b.value == 0.0
        assert am._animatables == []
        assert am._is_running is False

    def test_non_controller_animatable_stopped(self):
        am = AnimationManager()
        anim = _MockAnimatable()
        am.register(anim)
        am.finish_all()
        assert anim.stopped is True
        assert am._animatables == []


class TestMotionGate:
    def test_default_open(self):
        assert motion_gate_open() is True

    def test_closed_skips_registration(self):
        am = AnimationManager()
        try:
            set_motion_gate(lambda: False)
            ctrl = AnimationController(0.2)
            am.register(ctrl)
            assert am._animatables == []
        finally:
            set_motion_gate(None)

    def test_reopened_accepts_registration(self):
        am = AnimationManager()
        try:
            set_motion_gate(lambda: True)
            ctrl = AnimationController(0.2)
            am.register(ctrl)
            assert ctrl in am._animatables
        finally:
            set_motion_gate(None)


def test_manager_finish_all_tolerates_broken_animatable():
    class _Broken(Animatable):
        def is_animation_active(self):
            return True

        def complete_immediately(self):
            raise RuntimeError("boom")

    am = AnimationManager()
    broken = _Broken()
    am.register(broken)
    am.finish_all()  # 不抛出
    assert am._animatables == []
