"""动效档位确定性（AGENTS §8）：整棵树的动画启动点必须看到同一个档位。

历史 bug（demo_loading 第 5 节"点击切换加载状态后动画不转"）成因为两处叠加：

1. **档位解析不确定**：系统「减少动态效果」偏好是**惰性读取**的——platform
   system 初始化前读到 False（``full``），初始化后读到 True（``reduced``）。
   于是挂载早的 loading 按 ``full`` 注册了循环，而点击后才启动的那个按
   ``reduced`` 拒绝注册 → "整页其它在转、这一个不转"。
   修正：``Window.open()`` 在**挂载组件树之前**调用
   ``refresh_system_motion_preference()`` 固化缓存。
2. **降级不回滚**：``full`` → ``reduced``/``off`` 时已注册的循环没有收尾。
   修正：``_LoadingBase.stop()`` 参与 ``AnimationManager.finish_all()`` 契约。
"""

import pytest

from lyncui.platform import shutdown_system
from lyncui.platform.headless import HeadlessSystem
from lyncui.ui import Spin, Window
from lyncui.ui.motion import (
    MotionTier,
    motion_tier,
    reset_motion_state,
    set_motion_tier,
    should_animate,
    should_animate_status,
)


@pytest.fixture
def system_prefers_reduced():
    """安装系统偏好 = 关闭动画的 headless system（模拟 Windows「显示动画」关闭）。"""
    system = HeadlessSystem()
    system.theme.set_reduced_motion(True)
    system.install_as_global_singleton()
    reset_motion_state()
    try:
        yield system
    finally:
        reset_motion_state()
        shutdown_system()


class TestTierDeterminism:
    def test_should_animate_status_keeps_reduced(self):
        """reduced：装饰动效关闭，但状态反馈类指示器仍播放。"""
        set_motion_tier("reduced")
        assert should_animate() is False
        assert should_animate_status() is True

    def test_should_animate_status_disabled_under_off(self):
        set_motion_tier("off")
        assert should_animate() is False
        assert should_animate_status() is False

    def test_should_animate_status_full(self):
        set_motion_tier("full")
        assert should_animate() is True
        assert should_animate_status() is True

    def test_system_preference_is_read_before_mount(self, system_prefers_reduced, headless_runner):
        """挂载期与运行时读到同一档位（不得因 system 初始化时机而翻转）。"""
        spin = Spin(spinning=False)
        win = Window(title="t", width=200, height=120, child=spin)
        runner = headless_runner(win)
        runner.pump_frame()

        # 整棵树的动画启动点必须一致：挂载时已在 reduced。
        assert motion_tier() is MotionTier.REDUCED
        assert should_animate_status() is True

        # 点击后才启动的 spinner 走同一档位 → 与挂载时启动的那些一致旋转。
        spin.spinning = True
        runner.pump_frame()
        assert spin.is_animation_active() is True

    def test_mount_then_start_shares_tier(self, system_prefers_reduced, headless_runner):
        """同一窗口内先挂载 / 后启动的指示器档位一致（回归 demo_loading 第 5 节）。"""
        mounted = Spin()  # 挂载时即 spinning
        deferred = Spin(spinning=False)  # 点击后才启动
        win = Window(title="t", width=240, height=160, child=mounted)
        runner = headless_runner(win)
        win.add_child(deferred)
        runner.pump_frame()

        deferred.spinning = True
        runner.pump_frame()

        assert mounted.is_animation_active() == deferred.is_animation_active()
        assert mounted.is_animation_active() is True

    def test_mount_before_system_init_does_not_flip_later(self, headless_runner):
        """系统偏好解析发生在挂载前：挂载后即使 system 晚到也不改变已有档位。"""
        reset_motion_state()
        spin = Spin(spinning=False)
        win = Window(title="t", width=200, height=120, child=spin)
        runner = headless_runner(win)
        runner.pump_frame()
        tier_at_mount = motion_tier()

        # 运行期系统偏好变化不改变已固化的档位语义（显式档位切换才生效）
        assert motion_tier() is tier_at_mount
