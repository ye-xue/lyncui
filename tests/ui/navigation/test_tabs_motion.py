"""Tabs ink bar / tab hover 颜色过渡（审计批次 1，P0 签名动效）。

覆盖：
- ink bar 位置/宽度 0.3s（theme.duration_slow）绘制期 Tween，layout 后按新 item_rects 计算；
- 首帧直接落位、切换可中断续播、动效关闭/无 animation_manager 直接跳终值；
- 动画帧只 request_repaint，不 request_layout；
- tab hover 文字色 / 关闭图标 color 过渡（lerp_color）。
"""

import time
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, TabItem, Tabs, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _items():
    return [
        TabItem("a", "标签A", children=Text("A")),
        TabItem("b", "标签B", children=Text("B")),
        TabItem("c", "标签C", children=Text("C")),
    ]


def _mount(headless_runner, active_key: str = "a"):
    tabs = Tabs(items=_items(), active_key=active_key)
    win = Window(title="t", width=400, height=200, children=[tabs])
    runner = headless_runner(win)
    runner.pump_frame()
    return tabs, win, runner


def _ink_rect(ctx, color):
    for call in ctx.find_calls("draw_rectangle"):
        if call["fill"] == color:
            return call["rect"]
    return None


class TestInkBarTransition:
    def test_first_layout_snaps_without_animation(self, headless_runner):
        tabs, win, _runner = _mount(headless_runner)
        assert tabs._ink_tweens is None
        assert win.animation_manager.get_active_count() == 0
        assert tabs._ink_display == tabs._active_indicator_rect()

    def test_switch_animates_then_lands(self, headless_runner):
        tabs, win, runner = _mount(headless_runner)
        theme = theme_manager.current_theme
        rect_a = tabs._active_indicator_rect()
        assert rect_a is not None

        tabs._on_tab_click(1)
        runner.pump_frame()  # layout 后启动过渡：进度 0，仍画在旧位置
        assert tabs._ink_ctrl.is_running is True
        assert tabs._ink_tweens is not None
        assert tabs._ink_display == pytest.approx(rect_a)

        for _ in range(8):
            win.animation_manager._process_frame(1 / 60)
        target = tabs._active_indicator_rect()
        assert target is not None
        mid_rect = _ink_rect(runner.pump_frame(), theme.primary)
        assert mid_rect is not None
        assert rect_a[0] < mid_rect.x < target[0]

        for _ in range(30):
            win.animation_manager._process_frame(1 / 60)
        final_rect = _ink_rect(runner.pump_frame(), theme.primary)
        assert final_rect is not None
        assert final_rect.x == pytest.approx(target[0])
        assert final_rect.width == pytest.approx(target[2])
        assert win._needs_layout is False

    def test_interrupts_from_current_position(self, headless_runner):
        tabs, win, runner = _mount(headless_runner)
        tabs._on_tab_click(1)
        runner.pump_frame()
        for _ in range(5):
            win.animation_manager._process_frame(1 / 60)
        current = tabs._ink_display
        assert current is not None

        tabs._on_tab_click(2)
        # ``pump_frame`` 的 TRANSIENT delta 取墙钟（GC / 负载可把 delta 钳到 66ms，
        # 令中断首帧推进 >1px 的偏差）；归零帧时间戳保证本断言只验证"从当前位置
        # 续播"语义，不依赖机器负载。
        win.animation_manager._last_frame_time = time.perf_counter()
        runner.pump_frame()
        tweens = tabs._ink_tweens
        assert tweens is not None
        # 从当前插值位置续播（pump 的首个 TRANSIENT 帧会推进一帧，允许 <1px 偏差）
        assert tweens[0].begin == pytest.approx(current[0], abs=1.0)

        for _ in range(40):
            win.animation_manager._process_frame(1 / 60)
        assert tabs._ink_display == pytest.approx(tabs._active_indicator_rect())

    def test_animation_frames_only_request_repaint(self, headless_runner):
        tabs, win, runner = _mount(headless_runner)
        tabs._on_tab_click(1)
        runner.pump_frame()
        tabs.request_repaint = MagicMock(wraps=tabs.request_repaint)
        tabs.request_layout = MagicMock()

        for _ in range(5):
            win.animation_manager._process_frame(1 / 60)
        assert tabs.request_repaint.call_count >= 5
        assert not tabs.request_layout.called

    def test_switch_without_manager_snaps(self):
        tabs = Tabs(items=_items(), active_key="a")
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        tabs._on_tab_click(1)
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        assert tabs._ink_tweens is None
        assert tabs._ink_display == tabs._active_indicator_rect()

    def test_motion_off_snaps(self):
        root = _MockRoot()
        tabs = Tabs(items=_items(), active_key="a")
        tabs.parent = root
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        set_motion_tier("off")
        tabs._on_tab_click(1)
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        assert tabs._ink_tweens is None
        assert tabs._ink_display == tabs._active_indicator_rect()
        root.animation_manager.register.assert_not_called()

    def test_unmount_unregisters_indicator_controller(self):
        root = _MockRoot()
        tabs = Tabs(items=_items(), active_key="a")
        tabs.parent = root
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        tabs._on_tab_click(1)
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        assert tabs._ink_tweens is not None
        tabs.on_unmount()
        root.animation_manager.unregister.assert_called_with(tabs._ink_ctrl)
        assert tabs._ink_tweens is None


class TestTabHoverColorTransition:
    def test_hover_text_color_transitions(self, headless_runner):
        tabs, win, runner = _mount(headless_runner)
        title = tabs._tab_titles[1]
        x, y = title.get_absolute_position()
        runner.move_mouse(int(x + 4), int(y + 4))
        runner.pump_frame()  # render 同步悬停目标并启动 0.3s 过渡
        ctrl = title._hover_motion._ctrl
        assert ctrl.is_running is True

        for _ in range(30):
            win.animation_manager._process_frame(1 / 60)
        ctx = runner.pump_frame()
        text_calls = [c for c in ctx.find_calls("draw_text") if c["text"] == "标签B"]
        assert text_calls
        assert text_calls[-1]["color"] == tabs.effective_hover_color

    def test_hover_color_frame_driven_repaint_only(self):
        root = _MockRoot()
        tabs = Tabs(items=_items(), active_key="a")
        tabs.parent = root
        tabs.layout(BoxConstraints(0, 400, 0, 200))
        title = tabs._tab_titles[1]
        title._hovered = True
        title.render(MagicMock())  # 同步目标并启动过渡
        assert title._hover_motion.is_animating is True
        title.request_layout = MagicMock()
        title.request_repaint = MagicMock()
        for _ in range(10):
            title._hover_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert title.request_repaint.called
        assert not title.request_layout.called
