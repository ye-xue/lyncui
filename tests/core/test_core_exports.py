"""core 公开导出面（A12）：``__all__`` 只列用户原语，内部机械按路径导入。"""

import lyncui.core as core

INTERNAL_WIRING = (
    "bind",
    "EventLoop",
    "PriorityTask",
    "SchedulerBinding",
    "SchedulerPhase",
    "PerfStats",
    "FocusManager",
    "TimerManager",
    "AnimationManager",
    "Animatable",
    "set_active_window",
    "set_current_app",
)


def test_internal_wiring_not_in_all():
    for name in INTERNAL_WIRING:
        assert name not in core.__all__, f"{name} 不应出现在 core.__all__"


def test_user_primitives_still_exported():
    for name in (
        "create_signal",
        "create_store",
        "create_selector",
        "AnimationController",
        "Tween",
        "ColorTween",
        "Curves",
        "Context",
        "Selector",
        "StoreNode",
    ):
        assert name in core.__all__


def test_internal_wiring_still_explicitly_importable():
    from lyncui.core import (  # noqa: F401
        Animatable,
        AnimationManager,
        EventLoop,
        FocusManager,
        PerfStats,
        PriorityTask,
        SchedulerBinding,
        SchedulerPhase,
        TimerManager,
        bind,
        set_active_window,
    )

    assert core.FocusManager is FocusManager
    assert core.bind is bind
    assert core.set_active_window is set_active_window
