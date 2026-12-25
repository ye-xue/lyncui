"""P2 动效 token 收口纪律（审计 §4.14 / F-PRIM-11、F-PRIM-14、F-PK-04）。

把「时长 / 曲线 / 开关一律走 ``ui/motion.py``」变成可执行规则：

- **源码扫描**：迁移文件不得再出现被替换的 duration 字面量 / 构造期曲线快照
  （``EaseOutCurve`` / ``LinearCurve``）；构造器只允许零时长占位；
- **行为**：``set_motion_tier("off")`` / ``SeedTokens(motion=False)`` / ``reduced``
  下直接落终值、零动画注册；
- **动态 token**：主题切换后新动画使用新时长 / 曲线（不得在构造器快照）。
"""

import ast
from datetime import time
from pathlib import Path
from typing import List, Tuple

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    AnimatedProps,
    Collapse,
    Opacity,
    Scrollbar,
    ScrollbarMode,
    Text,
    TimePanel,
    Window,
)
from lyncui.ui.display.collapse import CollapseItem
from lyncui.ui.motion import (
    motion_curve,
    motion_duration,
    reset_motion_state,
    resolve_curve,
    set_motion_tier,
)

# ==================== 源码扫描 ====================

_UI_ROOT = Path(__file__).resolve().parents[2] / "src" / "lyncui" / "ui"

#: 本任务迁移的动效文件
_MIGRATED_FILES = (
    "display/animated_props.py",
    "display/collapse.py",
    "form/_time_panel.py",
    "layouts/scrollbar.py",
    "_wave.py",
)

#: 不得再出现构造期曲线快照的迁移文件（_wave 用 antd 曲线名走 resolve_curve，豁免）
_CURVE_SNAPSHOT_FILES = (
    "display/animated_props.py",
    "display/collapse.py",
    "form/_time_panel.py",
    "layouts/scrollbar.py",
)


def _source(relative: str) -> str:
    return (_UI_ROOT / relative).read_text(encoding="utf-8")


def _positive_numeric_duration_calls(relative: str) -> List[Tuple[int, float]]:
    """返回 ``duration=<正数>`` 关键字字面量（零时长占位合法，不返回）。"""
    tree = ast.parse(_source(relative))
    violations: List[Tuple[int, float]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg != "duration":
                continue
            value = keyword.value
            if not isinstance(value, ast.Constant) or isinstance(value.value, bool):
                continue
            if isinstance(value.value, (int, float)) and value.value > 0:
                violations.append((node.lineno, float(value.value)))
    return violations


def test_no_positive_numeric_duration_literals_in_migrated_files():
    violations = {
        relative: calls
        for relative in _MIGRATED_FILES
        if (calls := _positive_numeric_duration_calls(relative))
    }
    assert not violations, (
        "动效时长必须走 motion_duration()（构造器只允许零时长占位）:\n"
        f"{violations}"
    )


def test_no_constructor_time_curve_snapshot():
    for relative in _CURVE_SNAPSHOT_FILES:
        source = _source(relative)
        for symbol in ("EaseOutCurve", "LinearCurve"):
            assert symbol not in source, (
                f"{relative} 不得构造期快照 {symbol}（曲线应在启动期经 motion_curve()/"
                "resolve_curve() 解析）"
            )


def test_animated_props_uses_motion_tokens():
    source = _source("display/animated_props.py")
    assert "motion_duration(" in source
    assert "motion_curve(" in source
    assert "should_animate()" in source
    assert "duration: float = 0.3" not in source


def test_scrollbar_fade_uses_motion_tokens():
    source = _source("layouts/scrollbar.py")
    assert "motion_duration(self._FADE_DURATION_TOKEN)" in source
    assert "motion_curve(self._FADE_CURVE_TOKEN)" in source
    assert "    _FADE_DURATION = " not in source  # 原 0.6s 类常量已删除
    assert "smoothstep" not in source


def test_time_panel_scroll_uses_motion_tokens():
    source = _source("form/_time_panel.py")
    assert "motion_duration(self._SCROLL_DURATION_TOKEN)" in source
    assert "motion_curve(self._SCROLL_CURVE_TOKEN)" in source
    assert "SCROLL_DURATION = 0.15" not in source
    assert "duration=self.SCROLL_DURATION" not in source


def test_collapse_uses_motion_tokens():
    source = _source("display/collapse.py")
    assert 'motion_duration("slow")' in source
    assert 'motion_curve("default")' in source
    assert "AnimationController(duration=0.3)" not in source


def test_wave_keeps_antd_duration_exception():
    """antd v6 Wave 固定 0.4s：经 ``duration_slower`` token 消费（组件级例外）。"""
    source = _source("_wave.py")
    assert 'duration: Union[str, float, int, None] = "slower"' in source
    assert "motion_duration(" in source
    assert "resolve_curve(" in source
    # 例外必须写明来源（antd），防止后续被误判为可自由改动的字面量
    assert "antd" in source
    assert not _positive_numeric_duration_calls("_wave.py")


# ==================== 行为：动效关闭直接落终值 ====================

_MOTION_DISABLED_MODES = ("reduced", "off", "theme")


@pytest.fixture(autouse=True)
def _clean_motion_state():
    previous_theme = theme_manager.current_theme.name
    reset_motion_state()
    yield
    reset_motion_state()
    theme_manager.set_theme(previous_theme)


def _disable_motion(mode: str) -> None:
    """应用动效降级来源：程序化档位或主题 ``motion=False``。"""
    if mode == "theme":
        theme_manager.register(
            Theme(SeedTokens(name="p2-motion-disabled-theme", motion=False))
        )
        theme_manager.set_theme("p2-motion-disabled-theme")
    else:
        set_motion_tier(mode)


def _register_theme(name: str, **overrides) -> None:
    theme_manager.register(Theme(SeedTokens(name=name, overrides=overrides)))
    theme_manager.set_theme(name)


def _mount(headless_runner, component):
    window = Window(title="p2-motion", width=400, height=400, child=component)
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _drive_until_idle(window, max_frames: int = 240) -> None:
    for _ in range(max_frames):
        if not window.animation_manager.has_active_animations():
            break
        window.animation_manager._process_frame(1 / 60)


@pytest.mark.parametrize("mode", _MOTION_DISABLED_MODES)
def test_animated_props_update_snaps_to_final_value_without_frames(
    headless_runner, mode
):
    _disable_motion(mode)
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=1.0, child=target)
    window, _runner = _mount(headless_runner, animated)

    animated.update(opacity=0.3)

    assert target.opacity == pytest.approx(0.3)
    assert animated.is_animating is False
    assert window.animation_manager._animatables == []
    assert window.animation_manager.has_active_animations() is False


@pytest.mark.parametrize("mode", _MOTION_DISABLED_MODES)
def test_scrollbar_fade_finishes_immediately_without_frames(headless_runner, mode):
    scrollbar = Scrollbar(mode=ScrollbarMode.AUTO)
    window, _runner = _mount(headless_runner, scrollbar)
    _disable_motion(mode)
    scrollbar._auto_visible = True
    scrollbar._opacity = 1.0

    scrollbar._on_auto_hide_delay()

    assert scrollbar._auto_visible is False
    assert scrollbar._opacity == 0.0
    assert scrollbar._fade_ctrl.is_animation_active() is False
    assert window.animation_manager._animatables == []
    assert window.animation_manager.has_active_animations() is False


@pytest.mark.parametrize("mode", _MOTION_DISABLED_MODES)
def test_time_panel_scroll_snaps_to_final_offset_without_frames(
    headless_runner, mode
):
    panel = TimePanel(value=time(8, 0, 0))
    window, _runner = _mount(headless_runner, panel)
    _disable_motion(mode)

    panel.value = time(11, 0, 0)

    column = panel.columns[0]
    assert column._list.scroll_offset == pytest.approx(11 * 28)
    assert column._scroll_ctrl.is_animation_active() is False
    assert window.animation_manager._animatables == []
    assert window.animation_manager.has_active_animations() is False


@pytest.mark.parametrize("mode", _MOTION_DISABLED_MODES)
def test_collapse_toggle_snaps_progress_without_frames(headless_runner, mode):
    items = [CollapseItem(label="A", key="a", children=Text("内容"))]
    collapse = Collapse(items=items)
    window, _runner = _mount(headless_runner, collapse)
    _disable_motion(mode)

    collapse._toggle_key("a")

    assert items[0]._progress == pytest.approx(1.0)
    assert collapse._anim_ctrl.is_animation_active() is False
    assert window.animation_manager._animatables == []
    assert window.animation_manager.has_active_animations() is False


# ==================== 行为：启动期读 token（不构造期快照） ====================


def test_animated_props_reads_theme_tokens_at_startup(headless_runner):
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(opacity=1.0, child=target)
    default_theme = theme_manager.current_theme
    # 默认走 token：0.3s = duration_slow，曲线 = 主题 easing_default
    assert animated.duration == pytest.approx(default_theme.duration_slow)
    assert animated.duration == pytest.approx(motion_duration("slow"))
    window, _runner = _mount(headless_runner, animated)

    _register_theme(
        "p2-motion-tokens-anim",
        duration_slow=0.65,
        easing_default="linear",
    )
    animated.update(opacity=0.2)

    assert animated._controller.duration == pytest.approx(0.65)
    assert animated._controller.duration == pytest.approx(motion_duration("slow"))
    assert animated._curved._curve is motion_curve("default")
    assert animated._curved._curve.transform(0.5) == pytest.approx(0.5)
    assert window.animation_manager.has_active_animations() is True


def test_animated_props_explicit_duration_and_curve_win(headless_runner):
    target = Opacity(opacity=1.0, child=Text("x"))
    animated = AnimatedProps(
        opacity=1.0, duration=0.5, curve="ease_in", child=target
    )
    window, _runner = _mount(headless_runner, animated)

    animated.update(opacity=0.0)

    assert animated._controller.duration == pytest.approx(0.5)
    assert animated._curved._curve is resolve_curve("ease_in")
    assert window.animation_manager.has_active_animations() is True


def test_scrollbar_fade_reads_theme_tokens_at_startup(headless_runner):
    scrollbar = Scrollbar(mode=ScrollbarMode.AUTO)
    window, _runner = _mount(headless_runner, scrollbar)
    assert scrollbar._FADE_DURATION == pytest.approx(motion_duration("slow"))

    _register_theme(
        "p2-motion-tokens-scrollbar",
        duration_slow=0.65,
        easing_leave="linear",
    )
    scrollbar._auto_visible = True
    scrollbar._opacity = 1.0

    scrollbar._on_auto_hide_delay()

    assert scrollbar._fade_ctrl.duration == pytest.approx(0.65)
    assert scrollbar._fade_curved._curve is motion_curve("leave")
    assert window.animation_manager.has_active_animations() is True

    _drive_until_idle(window)
    assert scrollbar._opacity == 0.0
    assert scrollbar._auto_visible is False


def test_time_panel_scroll_reads_theme_tokens_at_startup(headless_runner):
    panel = TimePanel(value=time(8, 0, 0))
    window, runner = _mount(headless_runner, panel)

    _register_theme(
        "p2-motion-tokens-timepanel",
        duration_fast=0.65,
        easing_default="linear",
    )
    runner.pump_frame()
    panel.value = time(11, 0, 0)

    column = panel.columns[0]
    assert column._scroll_ctrl.duration == pytest.approx(0.65)
    assert column._scroll_curved._curve is motion_curve("default")
    assert window.animation_manager.has_active_animations() is True

    _drive_until_idle(window)
    assert column._list.scroll_offset == pytest.approx(11 * 28)


def test_collapse_toggle_reads_theme_tokens_at_startup(headless_runner):
    items = [CollapseItem(label="A", key="a", children=Text("内容"))]
    collapse = Collapse(items=items)
    window, runner = _mount(headless_runner, collapse)
    default_duration = theme_manager.current_theme.duration_slow

    _register_theme("p2-motion-tokens-collapse", duration_slow=0.65)
    runner.pump_frame()
    collapse._toggle_key("a")

    assert collapse._anim_ctrl.duration == pytest.approx(0.65)
    assert collapse._anim_ctrl.duration != pytest.approx(default_duration)
    assert window.animation_manager.has_active_animations() is True

    _drive_until_idle(window)
    assert items[0]._progress == pytest.approx(1.0)
