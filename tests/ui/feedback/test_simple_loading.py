"""测试 SimpleLoading 和 DotLoading 轻量加载指示器"""

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui.feedback.simple_loading import DotLoading, SimpleLoading


class TestSimpleLoading:
    def test_default(self):
        sl = SimpleLoading()
        # size 默认 None，effective_size 从主题 height_small 解析
        assert sl.size is None
        assert sl.effective_size == theme_manager.current_theme.height_small
        # color 默认 None，effective_color 从主题解析
        assert sl.color is None
        assert sl.effective_color == theme_manager.current_theme.primary
        assert sl._opacity == 1.0
        assert sl._animation_phase == 0.0
        assert sl._animation_speed == 1.5
        assert sl._animation_active is False

    def test_custom_color(self):
        sl = SimpleLoading(color=Color.from_hex("#FF0000"))
        assert sl.color == Color.from_hex("#FF0000")

    def test_get_preferred_size(self):
        sl = SimpleLoading()
        w, h = sl.get_preferred_size()
        assert w == theme_manager.current_theme.height_small
        assert h == theme_manager.current_theme.height_small

    def test_stop_animation_when_not_active(self):
        sl = SimpleLoading()
        sl._stop_animation()
        assert sl._animation_active is False

    def test_is_animation_active(self):
        sl = SimpleLoading()
        assert sl.is_animation_active() is False
        sl._animation_active = True
        assert sl.is_animation_active() is True
        # 隐藏只暂停、不注销（剪枝会使再显示后永久冻结）
        sl.visible = False
        assert sl.is_animation_active() is True
        assert sl.is_animation_paused() is True

    def test_on_animation_frame_updates_opacity(self):
        sl = SimpleLoading()
        sl._animation_active = True

        class MockFrame:
            timestamp = 100.0
            delta_time = 0.1

        sl.on_animation_frame(MockFrame())
        assert sl._opacity >= 0.3
        assert sl._opacity <= 1.0

    def test_on_animation_frame_when_inactive(self):
        sl = SimpleLoading()
        sl._animation_active = False
        original_opacity = sl._opacity

        class MockFrame:
            timestamp = 100.0
            delta_time = 0.5

        sl.on_animation_frame(MockFrame())
        assert sl._opacity == original_opacity


class TestDotLoading:
    def test_default(self):
        dl = DotLoading()
        # size 默认 None，effective_size 从主题 height_small 解析
        assert dl.size is None
        assert dl.effective_size == theme_manager.current_theme.height_small
        assert dl.dot_count == 3
        assert dl.dot_size > 0
        assert dl._animation_active is False
        assert dl._animation_speed == 1.0

    def test_custom_dot_count(self):
        dl = DotLoading(dot_count=5)
        assert dl.dot_count == 5

    def test_custom_color(self):
        dl = DotLoading(color=Color.from_hex("#00FF00"))
        assert dl.color == Color.from_hex("#00FF00")

    def test_get_preferred_size(self):
        dl = DotLoading(dot_count=3)
        w, h = dl.get_preferred_size()
        assert w == theme_manager.current_theme.height_small
        assert h > 0

    def test_stop_animation(self):
        dl = DotLoading()
        dl._stop_animation()
        assert dl._animation_active is False

    def test_is_animation_active(self):
        dl = DotLoading()
        assert dl.is_animation_active() is False
        dl._animation_active = True
        assert dl.is_animation_active() is True
        # 隐藏只暂停、不注销（剪枝会使再显示后永久冻结）
        dl.visible = False
        assert dl.is_animation_active() is True
        assert dl.is_animation_paused() is True

    def test_on_animation_frame_updates_phases(self):
        dl = DotLoading()
        dl._animation_active = True
        initial_phases = dl._phases[:]

        class MockFrame:
            timestamp = 100.0
            delta_time = 0.1

        dl.on_animation_frame(MockFrame())
        for i in range(dl.dot_count):
            assert dl._phases[i] != initial_phases[i]

    def test_on_animation_frame_when_inactive(self):
        dl = DotLoading()
        dl._animation_active = False
        initial_phases = dl._phases[:]

        class MockFrame:
            timestamp = 100.0
            delta_time = 0.5

        dl.on_animation_frame(MockFrame())
        assert dl._phases == initial_phases

    def test_phases_initialization(self):
        dl = DotLoading(dot_count=4)
        assert len(dl._phases) == 4
        for i in range(1, 4):
            assert dl._phases[i] > dl._phases[i - 1]

    def test_on_animation_frame_updates_state(self):
        """on_animation_frame 更新动画状态（不再调用 request_repaint，由 AnimationManager 统一驱动重绘）"""
        dl = DotLoading()
        dl._animation_active = True

        class MockFrame:
            timestamp = 100.0
            delta_time = 0.1

        old_phases = list(dl._phases)
        dl.on_animation_frame(MockFrame())
        # phases 应该被更新
        assert dl._phases != old_phases
