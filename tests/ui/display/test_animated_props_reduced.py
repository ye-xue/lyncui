"""AnimatedProps 动效策略适配（审计 §9.4.5）：reduced / off 直接落终值、零注册。"""

import pytest

from lyncui.ui import AnimatedProps, Opacity, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _mount(headless_runner, child):
    win = Window(title="t", width=300, height=200, child=child)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


@pytest.mark.parametrize("tier", ["reduced", "off"])
def test_mount_animation_snaps_to_target(headless_runner, tier):
    set_motion_tier(tier)
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=0.0, duration=0.5, animate_on_mount=True, child=target)
    win, runner = _mount(headless_runner, animated)
    assert target.opacity == pytest.approx(0.0)
    assert win.animation_manager.has_active_animations() is False


@pytest.mark.parametrize("tier", ["reduced", "off"])
def test_update_snaps_to_new_target(headless_runner, tier):
    set_motion_tier(tier)
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=1.0, duration=0.5, child=target)
    win, runner = _mount(headless_runner, animated)
    animated.update(opacity=0.3)
    assert target.opacity == pytest.approx(0.3)
    assert win.animation_manager.has_active_animations() is False


@pytest.mark.parametrize("tier", ["reduced", "off"])
def test_repeat_loop_does_not_register(headless_runner, tier):
    set_motion_tier(tier)
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=0.2, duration=1.2, repeat=0, auto_reverse=True, child=target)
    win, runner = _mount(headless_runner, animated)
    assert win.animation_manager._animatables == []
    assert animated.is_animating is False
    # 落终值：repeat 目标值写入子组件
    assert target.opacity == pytest.approx(0.2)


def test_full_tier_still_animates(headless_runner):
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=0.0, duration=0.5, animate_on_mount=True, child=target)
    win, runner = _mount(headless_runner, animated)
    assert animated.is_animating is True
    assert win.animation_manager.has_active_animations() is True

    for _ in range(40):
        win.animation_manager._process_frame(1 / 60)
        if not animated.is_animating:
            break
    assert target.opacity == pytest.approx(0.0)
