"""Menu inline 展开/收起动效（审计批次 2 P1，antd motion-collapse）。

覆盖：
- 展开：状态切换时一次性布局到最终高度（子块空间立即预留），绘制期 clip +
  opacity 揭示；动画帧不 request_layout；
- 收起：动画期间保持展开态布局，绘制期 clip + 把下方行上移；收尾一次性收缩布局；
- 箭头按同一进度绘制期旋转；
- 动效关闭（off / reduced）/ 无 animation_manager 直接跳终值（零动画帧）；
- 分层渲染下动画稳定帧无整窗布局（``mark_all_layers_dirty`` 不增加）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.ui import BoxConstraints, Menu, MenuItem, Window
from lyncui.ui._metrics import menu_metrics
from lyncui.ui.enums import MenuMode
from lyncui.ui.motion import reset_motion_state, set_motion_tier

from .._layered import BASE_LAYER


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _items():
    return [
        MenuItem(key="home", label="首页"),
        MenuItem(
            key="p",
            label="父项",
            children=[
                MenuItem(key="c1", label="子1"),
                MenuItem(key="c2", label="子2"),
            ],
        ),
        MenuItem(key="settings", label="设置"),
    ]


def _make(headless_runner):
    menu = Menu(items=_items(), mode=MenuMode.INLINE)
    win = Window(title="menu", width=300, height=400, child=menu)
    runner = headless_runner(win)
    runner.pump_frame()
    return menu, win, runner


def _settle(win, frames=40):
    for _ in range(frames):
        win.animation_manager._process_frame(1 / 60)


def _advance(win, runner, frames=5):
    for _ in range(frames):
        win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()


def _force_progress(menu, key, value):
    """用固定进度替换真实 tween，动画帧断言不受墙钟影响。"""
    ctrl, _tween, listener = menu._inline_motions[key]
    menu._inline_motions[key] = (ctrl, SimpleNamespace(value=value), listener)  # type: ignore[assignment]


class TestInlineOpen:
    def test_reserves_final_height_in_one_layout(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        item_h = menu_metrics()["item_height"]
        assert menu.height == 3 * item_h

        menu._toggle_open_key("p")
        assert menu.open_keys == ["p"]
        # 一次性布局到最终高度：子块空间立即预留（不等动画逐帧撑高）
        runner.pump_frame()
        assert menu.height == 5 * item_h
        # 子行已在布局 / 可见行中，只是绘制期尚未完全揭示
        assert [it.key for it, _d in menu._flatten_visible_items()] == [
            "home",
            "p",
            "c1",
            "c2",
            "settings",
        ]
        assert "p" in menu._inline_motions
        assert menu._inline_progress("p") < 1.0

        _settle(win)
        assert menu._inline_motions == {}
        assert menu._inline_progress("p") == pytest.approx(1.0)
        assert menu.height == 5 * item_h

    def test_animation_frames_only_repaint(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        menu._toggle_open_key("p")
        runner.pump_frame()  # 一次性布局帧

        menu.request_layout = MagicMock()
        menu.request_repaint = MagicMock(wraps=menu.request_repaint)
        for _ in range(8):
            win.animation_manager._process_frame(1 / 60)
        assert menu.request_repaint.call_count >= 8
        assert not menu.request_layout.called
        assert win._needs_layout is False

    def test_mid_progress_clip_opacity_and_arrow_rotation(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        item_h = menu_metrics()["item_height"]
        menu._toggle_open_key("p")
        _force_progress(menu, "p", 0.5)

        ctx = runner.pump_frame()
        clip_calls = [c for c in ctx.calls if c["method"] == "clip_rect"]
        opacity_calls = [c for c in ctx.calls if c["method"] == "set_opacity"]
        assert clip_calls and opacity_calls
        assert opacity_calls[-1]["opacity"] == pytest.approx(0.5)
        assert clip_calls[-1]["h"] == pytest.approx(2 * item_h * 0.5)

        # 箭头绘制期旋转：Right 图标按进度旋转 90° → 45°
        rotate_calls = [c for c in ctx.calls if c["method"] == "rotate"]
        assert rotate_calls
        assert rotate_calls[-1]["angle"] == pytest.approx(45.0)

        menu._cancel_inline_motions()

    def test_hit_test_ignores_not_yet_revealed_rows(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        item_h = menu_metrics()["item_height"]
        menu._toggle_open_key("p")
        _force_progress(menu, "p", 0.0)

        # 进度 0：子块完全未揭示，点在预留区不命中子项
        item, _depth = menu._find_item_at_y(2 * item_h + item_h / 2)
        assert item is None

        _force_progress(menu, "p", 1.0)
        item, _depth = menu._find_item_at_y(2 * item_h + item_h / 2)
        assert item is not None and item.key == "c1"

        _force_progress(menu, "p", 1.0)
        item, _depth = menu._find_item_at_y(3 * item_h + item_h / 2)
        assert item is not None and item.key == "c2"

        menu._cancel_inline_motions()


class TestInlineClose:
    def _open(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        menu._toggle_open_key("p")
        _settle(win)
        runner.pump_frame()
        return menu, win, runner

    def test_shrinks_only_on_settle(self, headless_runner):
        menu, win, runner = self._open(headless_runner)
        item_h = menu_metrics()["item_height"]
        assert menu.height == 5 * item_h

        menu._toggle_open_key("p")
        assert menu.open_keys == []
        assert "p" in menu._inline_closing
        runner.pump_frame()  # 动画期间保持展开态布局
        assert menu.height == 5 * item_h

        menu.request_layout = MagicMock(wraps=menu.request_layout)
        for _ in range(40):
            win.animation_manager._process_frame(1 / 60)
        # 收起全程只有收尾这一次 request_layout
        assert menu.request_layout.call_count == 1
        assert menu._inline_motions == {}
        assert menu._inline_closing == set()

        runner.pump_frame()
        assert menu.height == 3 * item_h
        assert [it.key for it, _d in menu._flatten_visible_items()] == [
            "home",
            "p",
            "settings",
        ]

    def test_rows_below_shift_up_paint_time(self, headless_runner):
        menu, win, runner = self._open(headless_runner)
        item_h = menu_metrics()["item_height"]
        menu._toggle_open_key("p")
        _force_progress(menu, "p", 0.5)

        rows, _blocks, total = menu._layout_inline_rows()
        ys = {item.key: y for item, _depth, y, _stack in rows}
        # 布局高度保持展开态；下方行绘制期上移半个子块高（进度 0 时落到终值位置）
        assert total == pytest.approx(5 * item_h)
        assert ys["settings"] == pytest.approx(4 * item_h - item_h)
        # 子块内部行不随自身收起位移
        assert ys["c1"] == pytest.approx(2 * item_h)

        ctx = runner.pump_frame()
        clip_calls = [c for c in ctx.calls if c["method"] == "clip_rect"]
        opacity_calls = [c for c in ctx.calls if c["method"] == "set_opacity"]
        assert clip_calls and opacity_calls
        assert clip_calls[-1]["h"] == pytest.approx(2 * item_h * 0.5)
        assert opacity_calls[-1]["opacity"] == pytest.approx(0.5)

        # 命中与绘制同源：视觉位置的“设置”命中；原展开位置已被裁剪
        item, _depth = menu._find_item_at_y(ys["settings"] + item_h / 2)
        assert item is not None and item.key == "settings"
        item, _depth = menu._find_item_at_y(4 * item_h + item_h / 2)
        assert item is None

        menu._cancel_inline_motions()


class TestMotionFallback:
    def test_motion_off_snaps(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        item_h = menu_metrics()["item_height"]
        set_motion_tier("off")
        menu._toggle_open_key("p")
        assert menu._inline_motions == {}
        runner.pump_frame()
        assert menu.height == 5 * item_h

        menu._toggle_open_key("p")
        assert menu._inline_motions == {}
        runner.pump_frame()
        assert menu.height == 3 * item_h

    def test_motion_reduced_snaps(self, headless_runner):
        menu, win, runner = _make(headless_runner)
        item_h = menu_metrics()["item_height"]
        set_motion_tier("reduced")
        menu._toggle_open_key("p")
        assert menu._inline_motions == {}
        runner.pump_frame()
        assert menu.height == 5 * item_h

    def test_no_animation_manager_snaps(self):
        menu = Menu(items=_items(), mode=MenuMode.INLINE)
        constraints = BoxConstraints(0, 300, 0, 400)
        menu.layout(constraints)
        item_h = menu_metrics()["item_height"]
        assert menu.height == 3 * item_h

        menu._toggle_open_key("p")
        menu.layout(constraints)
        assert menu._inline_motions == {}
        assert menu.height == 5 * item_h

        menu._toggle_open_key("p")
        menu.layout(constraints)
        assert menu.height == 3 * item_h

    def test_settled_progress_falls_back_to_open_keys(self, headless_runner):
        menu, win, _runner = _make(headless_runner)
        menu._toggle_open_key("p")
        _settle(win, frames=60)
        assert menu._inline_motions == {}
        assert menu._inline_progress("p") == pytest.approx(1.0)
        assert menu._inline_progress("nope") == pytest.approx(0.0)


class TestNestedInlineBlocks:
    def _nested(self, headless_runner):
        items = [
            MenuItem(key="home", label="首页"),
            MenuItem(
                key="p",
                label="父项",
                children=[
                    MenuItem(
                        key="c",
                        label="子父项",
                        children=[MenuItem(key="x", label="孙项")],
                    ),
                ],
            ),
            MenuItem(key="tail", label="尾部"),
        ]
        menu = Menu(items=items, mode=MenuMode.INLINE)
        win = Window(title="menu", width=300, height=400, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    def test_nested_expand_and_inner_collapse(self, headless_runner):
        menu, win, runner = self._nested(headless_runner)
        item_h = menu_metrics()["item_height"]

        menu._toggle_open_key("p")
        _settle(win)
        runner.pump_frame()
        assert [it.key for it, _d in menu._flatten_visible_items()] == [
            "home",
            "p",
            "c",
            "tail",
        ]
        assert menu.height == 4 * item_h

        menu._toggle_open_key("c")
        _settle(win)
        runner.pump_frame()
        assert [it.key for it, _d in menu._flatten_visible_items()] == [
            "home",
            "p",
            "c",
            "x",
            "tail",
        ]
        assert menu.height == 5 * item_h

        # 关闭内层：外层保持展开，内层块 clip 收起、尾部行绘制期上移
        menu._toggle_open_key("c")
        _force_progress(menu, "c", 0.5)
        rows, blocks, total = menu._layout_inline_rows()
        ys = {item.key: y for item, _depth, y, _stack in rows}
        assert total == pytest.approx(5 * item_h)
        assert ys["x"] == pytest.approx(3 * item_h)
        assert ys["tail"] == pytest.approx(4 * item_h - item_h * 0.5)
        assert "c" in blocks

        ctx = runner.pump_frame()
        clip_calls = [c for c in ctx.calls if c["method"] == "clip_rect"]
        assert clip_calls
        assert clip_calls[-1]["h"] == pytest.approx(item_h * 0.5)

        item, _depth = menu._find_item_at_y(ys["tail"] + item_h / 2)
        assert item is not None and item.key == "tail"

        menu._cancel_inline_motions()
        runner.pump_frame()
        assert [it.key for it, _d in menu._flatten_visible_items()] == [
            "home",
            "p",
            "c",
            "tail",
        ]
        assert menu.height == 4 * item_h


class TestLayeredFrames:
    def test_open_animation_frames_no_window_layout(self, layered_window):
        menu = Menu(items=_items(), mode=MenuMode.INLINE)
        win, runner, renderer = layered_window(child=menu, width=320, height=400)
        runner.pump_frame()

        menu._toggle_open_key("p")
        runner.pump_frame()  # 一次性布局帧
        assert win._needs_layout is False

        renderer.reset_recording()
        _advance(win, runner)
        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False

    def test_close_animation_frames_no_window_layout(self, layered_window):
        menu = Menu(items=_items(), mode=MenuMode.INLINE)
        win, runner, renderer = layered_window(child=menu, width=320, height=400)
        runner.pump_frame()
        menu._toggle_open_key("p")
        runner.pump_frame()
        _advance(win, runner, frames=40)  # 完成展开

        menu._toggle_open_key("p")  # 收起：动画期间不布局
        runner.pump_frame()
        assert win._needs_layout is False

        renderer.reset_recording()
        _advance(win, runner)
        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False
