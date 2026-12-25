"""loading 指示器的动效档位语义（审计 §9.2 + antd v6 / Flutter 基线）。

分档契约（``should_animate`` vs ``should_animate_status``）：

- ``full``：全部动画；
- ``reduced``：装饰动效（过渡 / 入场 / 离场）落终值，但**不确定态加载指示器
  继续旋转**——它是"加载中 vs 卡死"的唯一反馈，属必要状态反馈而非装饰动效；
- ``off``：连指示器循环也停止（静态指示器、零注册、零动画帧）。

对齐依据：antd v6 的 ``genNoMotionStyle`` 只接入 Button / Switch / Checkbox，
Spin / Skeleton / Progress **未接入**（reduced 下仍保留 ``antRotate`` 循环）；
Flutter 的 ``AnimationBehavior.preserve`` 是重复动画的默认值。
"""

import pytest

from lyncui.ui import Spin, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _mounted_spin(headless_runner, spinning=True):
    spin = Spin(spinning=spinning)
    win = Window(title="t", width=200, height=120, child=spin)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner, spin


def test_spin_full_tier_registers_animation(headless_runner):
    """基线：full 档位下独立 Spin 注册帧循环。"""
    win, runner, spin = _mounted_spin(headless_runner)
    assert spin.is_animation_active() is True
    assert win.animation_manager.has_active_animations() is True


def test_spin_still_spins_under_reduced(headless_runner):
    """reduced：加载指示器继续旋转（状态反馈，非装饰动效）。"""
    set_motion_tier("reduced")
    win, runner, spin = _mounted_spin(headless_runner)
    assert spin.is_animation_active() is True
    assert win.animation_manager.has_active_animations() is True

    frozen = spin.animation_frame
    win.animation_manager._process_frame(1 / 60)
    assert spin.animation_frame != frozen


def test_spin_static_without_frames_under_off(headless_runner):
    """off：指示器静态化、零注册、零动画帧（省电档）。"""
    set_motion_tier("off")
    win, runner, spin = _mounted_spin(headless_runner)
    assert spin.is_animation_active() is False
    assert win.animation_manager._animatables == []
    assert win.animation_manager.has_active_animations() is False
    # 静态指示器仍然绘制（加载状态可见）
    ctx = runner.pump_frame()
    assert ctx.method_count("draw_arc") + ctx.method_count("draw_rectangle") > 0


def test_spinning_toggle_under_reduced_registers(headless_runner):
    """reduced 下点击后才启动的 Spin 必须与挂载时启动的一致旋转。

    历史 bug（demo_loading 第 5 节）：挂载早的指示器按 full 注册、点击后启动的
    按 reduced 拒绝注册，出现"整页其它在转、这一个不转"。
    """
    set_motion_tier("reduced")
    win = Window(title="t", width=200, height=120)
    runner = headless_runner(win)
    spin = Spin(spinning=False)
    win.add_child(spin)
    runner.pump_frame()
    assert spin.is_animation_active() is False

    spin.spinning = True
    runner.pump_frame()
    assert spin.is_animation_active() is True
    assert spin in win.animation_manager._animatables

    frozen = spin.animation_frame
    win.animation_manager._process_frame(1 / 60)
    assert spin.animation_frame != frozen


def test_spinning_toggle_under_off_never_registers(headless_runner):
    set_motion_tier("off")
    win = Window(title="t", width=200, height=120)
    runner = headless_runner(win)
    spin = Spin(spinning=False)
    win.add_child(spin)
    runner.pump_frame()
    spin.spinning = True
    runner.pump_frame()
    spin.spinning = False
    runner.pump_frame()
    assert win.animation_manager._animatables == []


def test_running_spin_stops_when_tier_switches_to_off(headless_runner):
    """运行时切到 off：已注册的循环必须立即收尾（不得新旧状态并存）。"""
    win, runner, spin = _mounted_spin(headless_runner)
    assert spin.is_animation_active() is True

    set_motion_tier("off")  # 内部经 finish_all() → Animatable.stop()
    assert spin.is_animation_active() is False
    assert spin not in win.animation_manager._animatables

    frozen = spin.animation_frame
    win.animation_manager._process_frame(1 / 60)
    assert spin.animation_frame == frozen
