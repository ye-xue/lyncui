"""基础设施 P3：Loading / 浮层字面量迁移回归（审计 F-INFRA-05/06/07/08/09/10）。

覆盖：
- F-INFRA-05：Loading 服务遮罩 alpha 默认 == 主题 ``bg_mask`` 自带 alpha
  （阻塞 / 非阻塞同源，移除历史 0.7 自造系数）；显式 ``overlay_opacity`` 仍覆盖；
- F-INFRA-06：compact 主题下 loading spinner / gap 收缩（32→28 / 8→4，4px 网格），
  非 compact 基线不变；
- F-INFRA-07：命令式浮层销毁延迟 = slow 档退场动画 + 帧缓冲（启动期动态换算，
  不再是与 ``duration_slow`` 耦合的冻结 350ms 字面量）；
- F-INFRA-08：``_AnimatedOverlayBase`` 时长兜底走最近档主题 token（不再有 0.2s 字面量）；
- F-INFRA-09：``AnchoredPanel`` 的 gap / margin 默认读 overlay metrics，显式值优先；
- F-INFRA-10：``hidden_pose`` 动效几何读 overlay metrics（默认 0.8 / 8px 不变）。
"""

import itertools
from unittest.mock import MagicMock

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Container, Text
from lyncui.ui._metrics import loading_metrics, overlay_metrics
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from lyncui.ui.overlay.anchored_panel import AnchoredPanel
from lyncui.ui.overlay.component import (
    COMMAND_DESTROY_BUFFER_MS,
    COMMAND_DESTROY_DELAY_MS,
    _AnimatedOverlayBase,
    command_destroy_delay_ms,
    schedule_overlay_destroy,
)
from lyncui.ui.overlay.placement import OverlaySide
from lyncui.ui.services.loading import _LoadingView

_seq = itertools.count()


@pytest.fixture
def restore_theme():
    """切回用例开始时的主题，避免注册的测试主题泄漏。"""
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


@pytest.fixture
def compact_theme(restore_theme):
    name = f"_p5_compact_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, compact=True)))
    theme_manager.set_theme(name)
    return theme_manager.current_theme


def _register(components=None, **seed) -> str:
    """注册并切换到新的测试主题（尺寸覆盖走 components=...）。"""
    name = f"_p5_overlay_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components, **seed)))
    theme_manager.set_theme(name)
    return name


def _mask_alpha(view, width: float = 400.0, height: float = 300.0) -> int:
    """渲染 Loading 遮罩并取整窗矩形的 fill alpha。"""
    view.width, view.height = width, height
    ctx = MagicMock()
    view.render(ctx)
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
    raise AssertionError("未找到 Loading 遮罩绘制")


# ==================== F-INFRA-05：Loading 遮罩 alpha ====================


class TestLoadingMaskAlpha:
    def test_blocking_and_non_blocking_use_bg_mask_alpha(self):
        theme = theme_manager.current_theme
        for blocking in (True, False):
            view = _LoadingView(blocking=blocking)
            assert _mask_alpha(view) == int(theme.bg_mask.a)

    def test_explicit_overlay_opacity_overrides(self):
        view = _LoadingView(blocking=False, overlay_opacity=0.5)
        assert view.overlay_opacity == 0.5
        assert _mask_alpha(view) == int(round(0.5 * 255))

        view.overlay_opacity = 0.25
        assert _mask_alpha(view) == int(round(0.25 * 255))

        view.overlay_opacity = None  # 恢复 bg_mask 原值
        theme = theme_manager.current_theme
        assert view.overlay_opacity is None
        assert _mask_alpha(view) == int(theme.bg_mask.a)

    def test_overlay_opacity_clamped(self):
        view = _LoadingView()
        view.overlay_opacity = 2.0
        assert view.overlay_opacity == 1.0
        view.overlay_opacity = -1.0
        assert view.overlay_opacity == 0.0


# ==================== F-INFRA-06：loading compact 档 ====================


class TestLoadingCompact:
    def test_non_compact_baseline_unchanged(self):
        assert loading_metrics() == {"spinner_size": 24, "gap": 8}
        assert set(loading_metrics()) == {"spinner_size", "gap"}

    def test_compact_shrinks_on_4px_grid(self, compact_theme):
        metrics = loading_metrics()
        assert metrics == {"spinner_size": 20, "gap": 4}
        assert metrics["spinner_size"] < 32
        assert metrics["gap"] < 8
        for value in metrics.values():
            assert value > 0 and value % 4 == 0

    def test_loading_view_consumes_compact_metrics(self, compact_theme):
        view = _LoadingView()
        view.layout(BoxConstraints(0, 400, 0, 300))
        assert view._spinner.size == loading_metrics()["spinner_size"] == 20
        assert view._gap == float(loading_metrics()["gap"]) == 4.0


# ==================== F-INFRA-07：命令式浮层销毁延迟 ====================


class _TimerProbe:
    def __init__(self):
        self.calls = []

    def set_timer(self, callback, interval_ms, priority=None):
        self.calls.append(interval_ms)
        return 1


class _FakeWindow:
    def __init__(self, probe):
        self.timer_manager = probe


class TestCommandDestroyDelay:
    def test_default_equals_slow_token_plus_buffer(self):
        theme = theme_manager.current_theme
        assert COMMAND_DESTROY_DELAY_MS == int(theme.duration_slow * 1000) + COMMAND_DESTROY_BUFFER_MS
        # full 档 + 默认主题：运行期换算值与兼容基线一致（不冻结）
        assert command_destroy_delay_ms() == COMMAND_DESTROY_DELAY_MS

    def test_tracks_theme_duration_slow_override(self, restore_theme):
        _register(overrides={"duration_slow": 0.5})
        assert command_destroy_delay_ms() == 500 + COMMAND_DESTROY_BUFFER_MS

    def test_reduced_motion_keeps_frame_buffer_only(self):
        set_motion_tier("reduced")
        try:
            assert command_destroy_delay_ms() == COMMAND_DESTROY_BUFFER_MS
        finally:
            reset_motion_state()

    def test_schedule_overlay_destroy_uses_dynamic_delay(self):
        probe = _TimerProbe()
        schedule_overlay_destroy(_FakeWindow(probe), Text("overlay"))
        assert probe.calls == [command_destroy_delay_ms()]

        set_motion_tier("off")
        try:
            probe_off = _TimerProbe()
            schedule_overlay_destroy(_FakeWindow(probe_off), Text("overlay"))
            assert probe_off.calls == [COMMAND_DESTROY_BUFFER_MS]
        finally:
            reset_motion_state()


# ==================== F-INFRA-08：动效时长兜底档 ====================


class _Panel(_AnimatedOverlayBase):
    """最小带动效浮层（无窗口即可构造，用于时长解析断言）。"""


def test_theme_anim_duration_reads_slow_token(restore_theme):
    theme = theme_manager.current_theme
    assert _Panel()._theme_anim_duration() == pytest.approx(theme.duration_slow)

    _register(overrides={"duration_slow": 0.42})
    assert _Panel()._theme_anim_duration() == pytest.approx(0.42)


def test_theme_anim_duration_falls_back_to_nearest_tier(restore_theme):
    class _UnknownTokenPanel(_AnimatedOverlayBase):
        _anim_duration_token = "does_not_exist"

    theme = theme_manager.current_theme
    assert _UnknownTokenPanel()._theme_anim_duration() == pytest.approx(theme.duration_base)

    _register(overrides={"duration_base": 0.65})
    assert _UnknownTokenPanel()._theme_anim_duration() == pytest.approx(0.65)


# ==================== F-INFRA-09 / F-INFRA-10：AnchoredPanel metrics ====================


class _AnchoredDemo(AnchoredPanel):
    def __init__(self, owner: Container, **kwargs):
        super().__init__(owner, anchor=owner, **kwargs)


def _owner() -> Container:
    return Container(width=100, height=32)


class TestAnchoredPanelSpacing:
    def test_gap_margin_default_from_overlay_metrics(self):
        metrics = overlay_metrics()
        assert metrics["gap"] == 4
        assert metrics["margin"] == 4

        panel = _AnchoredDemo(_owner())
        assert panel.gap == float(metrics["gap"]) == 4.0
        assert panel.margin == float(metrics["margin"]) == 4.0
        assert panel.overlay_placement.offset == (0.0, 4.0)
        assert panel.overlay_placement.margin == 4.0

    def test_gap_follows_side_axis(self):
        panel = _AnchoredDemo(_owner(), preferred_side=OverlaySide.RIGHT)
        assert panel.overlay_placement.offset == (4.0, 0.0)

    def test_metrics_override_applies(self, restore_theme):
        _register({"AnchoredPanel": {"gap": 12, "margin": 10}})
        panel = _AnchoredDemo(_owner())
        assert panel.gap == 12.0
        assert panel.margin == 10.0
        assert panel.overlay_placement.offset == (0.0, 12.0)
        assert panel.overlay_placement.margin == 10.0

    def test_explicit_constructor_wins_over_metrics(self, restore_theme):
        _register({"AnchoredPanel": {"gap": 12, "margin": 10}})
        panel = _AnchoredDemo(_owner(), gap=6.0, margin=2.0)
        assert panel.gap == 6.0
        assert panel.margin == 2.0
        assert panel.overlay_placement.offset == (0.0, 6.0)
        assert panel.overlay_placement.margin == 2.0


class TestHiddenPoseMetrics:
    def test_hidden_pose_default_geometry_unchanged(self):
        pose = _AnchoredDemo(_owner()).hidden_pose
        assert pose.opacity == 0.0
        assert pose.scale == pytest.approx(0.8)
        assert pose.dx == 0.0
        assert pose.dy == pytest.approx(8.0)
        assert pose.clip == 1.0

    def test_hidden_pose_geometry_reads_metrics_override(self, restore_theme):
        _register({"AnchoredPanel": {"hidden_scale_ratio": 60, "hidden_offset_y": 12}})
        pose = _AnchoredDemo(_owner()).hidden_pose
        assert pose.scale == pytest.approx(0.6)
        assert pose.dy == pytest.approx(12.0)
