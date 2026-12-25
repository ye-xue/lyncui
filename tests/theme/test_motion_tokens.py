"""主题动效 token：motion 开关 / duration / easing 曲线转换（审计批次 0）。"""

import pytest

from lyncui.core import Curve, Curves
from lyncui.theme import SeedTokens, Theme


class TestSeedMotion:
    def test_default_follows_system(self):
        assert SeedTokens().motion is None

    def test_explicit_values(self):
        assert SeedTokens(motion=False).motion is False
        assert SeedTokens(motion=True).motion is True


class TestThemeMotion:
    def test_default_none(self):
        assert Theme(SeedTokens()).motion is None

    def test_false_propagates(self):
        assert Theme(SeedTokens(motion=False)).motion is False

    def test_true_propagates(self):
        assert Theme(SeedTokens(motion=True)).motion is True

    def test_motion_not_changed_by_overrides_guard(self):
        """motion 可通过 SeedTokens 配置，也允许 token 级覆盖（与 antd motion 等价）。"""
        theme = Theme(SeedTokens(overrides={"motion": False}))
        assert theme.motion is False


class TestThemeEasingCurves:
    def test_curve_properties(self):
        theme = Theme(SeedTokens())
        assert isinstance(theme.easing_default_curve, Curve)
        assert isinstance(theme.easing_enter_curve, Curve)
        assert isinstance(theme.easing_leave_curve, Curve)

    def test_default_curve_matches_css_token(self):
        theme = Theme(SeedTokens())
        # easing_default = antd motionEaseInOut = cubic-bezier(0.645, 0.045, 0.355, 1)
        for t in (0.2, 0.5, 0.8):
            assert theme.easing_default_curve.transform(t) == pytest.approx(
                Curves.ease_in_out_cubic.transform(t), abs=1e-6
            )

    def test_override_with_css_string(self):
        theme = Theme(SeedTokens(overrides={"easing_enter": "cubic-bezier(0.08, 0.82, 0.17, 1)"}))
        for t in (0.2, 0.5, 0.8):
            assert theme.easing_enter_curve.transform(t) == pytest.approx(
                Curves.ease_out_circ.transform(t), abs=1e-6
            )

    def test_override_with_curve_instance(self):
        theme = Theme(SeedTokens(overrides={"easing_leave": Curves.ease_in_quint}))
        assert theme.easing_leave_curve is Curves.ease_in_quint

    def test_duration_tokens_unchanged(self):
        theme = Theme(SeedTokens())
        assert (theme.duration_fast, theme.duration_base) == (0.1, 0.2)
        assert (theme.duration_slow, theme.duration_slower) == (0.3, 0.4)
