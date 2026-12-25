"""App 嵌入路径的系统 reduced-motion 刷新（审计 F-INFRA-12）。

覆盖：
- ``App.pump_once()`` 每次泵步刷新系统「减少动态效果」偏好缓存：系统偏好变化后
  ``should_animate()`` / ``motion_tier()`` 跟随；
- 优先级与 ``ui/motion.py`` 一致：程序化 ``set_motion_tier()`` > 主题 ``motion`` >
  系统偏好；程序化 / 主题显式设置仍优先，不被系统刷新覆盖。
"""

import pytest

from lyncui.platform import shutdown_system
from lyncui.platform.headless import HeadlessMessageLoop, HeadlessSystem
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui.application import App
from lyncui.ui.motion import MotionTier, motion_tier, reset_motion_state, set_motion_tier, should_animate


@pytest.fixture
def fake_system():
    """安装可配置的 headless 系统单例（系统偏好可模拟变化）。"""
    system = HeadlessSystem()
    system.install_as_global_singleton()
    reset_motion_state()
    try:
        yield system
    finally:
        reset_motion_state()
        shutdown_system()


@pytest.fixture
def app():
    application = App(message_loop=HeadlessMessageLoop())
    try:
        yield application
    finally:
        application.shutdown()


def test_pump_once_refreshes_system_reduced_motion(fake_system, app):
    assert should_animate() is True

    fake_system.theme.set_reduced_motion(True)
    assert app.pump_once() is True
    assert motion_tier() is MotionTier.REDUCED
    assert should_animate() is False

    fake_system.theme.set_reduced_motion(False)
    assert app.pump_once() is True
    assert motion_tier() is MotionTier.FULL
    assert should_animate() is True


def test_programmatic_tier_beats_system_refresh(fake_system, app):
    set_motion_tier("full")
    try:
        fake_system.theme.set_reduced_motion(True)
        app.pump_once()
        assert motion_tier() is MotionTier.FULL
        assert should_animate() is True
    finally:
        set_motion_tier(None)

    # 清除程序化覆盖后，下一次泵步重新采用系统偏好
    assert app.pump_once() is True
    assert motion_tier() is MotionTier.REDUCED


def test_theme_motion_beats_system_refresh(fake_system, app):
    name = "_p5_app_reduced_theme_motion"
    theme_manager.register(Theme(SeedTokens(name=name, motion=True)))
    original = theme_manager.current_theme.name
    theme_manager.set_theme(name)
    try:
        fake_system.theme.set_reduced_motion(True)
        app.pump_once()
        assert motion_tier() is MotionTier.FULL
        assert should_animate() is True
    finally:
        theme_manager.set_theme(original)
