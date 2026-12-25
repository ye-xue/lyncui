"""Collapse 箭头旋转（审计批次 2，P1）。

覆盖：
- 箭头角度复用 item 展开 progress（0→90°，antd Collapse rotate），不新增 controller；
- 展开/折叠仍只有既有高度 controller（零额外注册）；
- 时长在启动期读主题 token（theme.duration_slow），动效关闭 / 无 manager 直接落终值；
- 自定义 expand_icon 不重复旋转。
"""

from typing import List
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Collapse, Text
from lyncui.ui._metrics import collapse_metrics
from lyncui.ui.display.collapse import CollapseItem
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


def _render(collapse) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    collapse.render(ctx)
    return ctx


def _rotates(ctx: HeadlessGraphicsContext) -> List[dict]:
    return ctx.find_calls("rotate")


def _make_collapse(active_key=None, **item_kwargs):
    items = [CollapseItem(label="A", key="a", children=Text(text="内容"), **item_kwargs)]
    collapse = Collapse(items=items, active_key=active_key)
    collapse.layout(BoxConstraints.tight(300, 200))
    return collapse, items[0]


def _arrow_center(collapse) -> tuple:
    metrics = collapse_metrics()
    arrow_size = float(metrics["arrow_size"])
    header_h = collapse._get_header_height()
    # antd：展开图标在标题左侧（text_pad_x 起）
    arrow_x = float(metrics["text_pad_x"])
    arrow_y = (header_h - arrow_size) / 2
    return (arrow_x + arrow_size / 2, arrow_y + arrow_size / 2)


class TestArrowRotation:
    def test_collapsed_arrow_is_not_rotated(self):
        collapse, item = _make_collapse()
        item._progress = 0.0
        ctx = _render(collapse)
        assert _rotates(ctx) == []
        # 箭头字形仍然绘制
        assert ctx.find_calls("draw_path") or ctx.find_calls("draw_polygon")

    def test_arrow_rotates_with_progress(self):
        collapse, item = _make_collapse()
        item._progress = 0.5
        ctx = _render(collapse)
        rotates = _rotates(ctx)
        assert len(rotates) == 1
        assert rotates[0]["angle"] == pytest.approx(45.0)
        expected_x, expected_y = _arrow_center(collapse)
        assert rotates[0]["center_x"] == pytest.approx(expected_x)
        assert rotates[0]["center_y"] == pytest.approx(expected_y)

    def test_content_opacity_follows_progress(self):
        """antd collapse motion：height 与 opacity 同步 0.3s 过渡。"""
        collapse, item = _make_collapse()
        item._progress = 0.5
        ctx = _render(collapse)
        opacities = [c["opacity"] for c in ctx.find_calls("set_opacity")]
        assert pytest.approx(0.5) in opacities

    def test_expanded_arrow_rotates_90_degrees(self):
        collapse, item = _make_collapse(active_key=["a"])
        assert item._progress == pytest.approx(1.0)
        rotates = _rotates(_render(collapse))
        assert len(rotates) == 1
        assert rotates[0]["angle"] == pytest.approx(90.0)

    def test_custom_expand_icon_not_rotated(self):
        calls = []
        items = [CollapseItem(label="A", key="a")]
        collapse = Collapse(
            items=items,
            active_key=["a"],
            expand_icon=lambda expanded: calls.append(expanded) or Text(text="+"),
        )
        collapse.layout(BoxConstraints.tight(300, 200))
        ctx = _render(collapse)
        assert calls  # 自定义图标工厂被调用
        assert _rotates(ctx) == []


class TestToggleAnimationDuration:
    def test_duration_reads_theme_token_at_startup(self):
        collapse, _item = _make_collapse()
        root = _MockRoot()
        collapse.parent = root
        theme = theme_manager.current_theme
        collapse._toggle_key("a")
        assert collapse._anim_ctrl.duration == pytest.approx(theme.duration_slow)
        root.animation_manager.register.assert_called_once_with(collapse._anim_ctrl)

    def test_only_existing_controller_is_registered(self):
        # 箭头旋转是零成本：不得为旋转新增 controller / 动画项
        collapse, _item = _make_collapse()
        root = _MockRoot()
        collapse.parent = root
        collapse._toggle_key("a")
        assert root.animation_manager.register.call_count == 1
        assert root.animation_manager.register.call_args.args[0] is collapse._anim_ctrl

    def test_motion_off_snaps_progress_and_does_not_register(self):
        collapse, item = _make_collapse()
        root = _MockRoot()
        collapse.parent = root
        set_motion_tier("off")
        collapse._toggle_key("a")
        assert item._progress == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()
        rotates = _rotates(_render(collapse))
        assert rotates and rotates[0]["angle"] == pytest.approx(90.0)

    def test_no_manager_snaps_progress(self):
        collapse, item = _make_collapse()
        collapse._toggle_key("a")
        assert item._progress == pytest.approx(1.0)
        assert collapse.active_key == ["a"]

    def test_animation_frames_update_arrow_progress(self):
        collapse, item = _make_collapse()
        root = _MockRoot()
        collapse.parent = root
        collapse._toggle_key("a")
        assert 0.0 <= item._progress <= 1.0
        collapse._anim_ctrl.on_animation_frame(AnimationFrame(0.0, 0.15))
        assert 0.0 < item._progress < 1.0
        rotates = _rotates(_render(collapse))
        assert rotates and 0.0 < rotates[0]["angle"] < 90.0
        collapse._anim_ctrl.on_animation_frame(AnimationFrame(0.0, 0.15))
        assert item._progress == pytest.approx(1.0)


class TestTeardown:
    def test_unmount_unregisters_controller(self):
        collapse, _item = _make_collapse()
        root = _MockRoot()
        collapse.parent = root
        collapse._toggle_key("a")
        collapse.on_unmount()
        root.animation_manager.unregister.assert_called_with(collapse._anim_ctrl)
        assert collapse._anim_ctrl.is_running is False


class TestLayeredToggleFrames:
    def test_toggle_animation_repaints_base_layer_only(self, layered_window):
        from tests.ui._layered import BASE_LAYER

        items = [CollapseItem(label="A", key="a", children=Text(text="内容"))]
        collapse = Collapse(items=items)
        win, runner, renderer = layered_window(child=collapse, width=400, height=300)
        runner.pump_frame()

        collapse._toggle_key("a")
        runner.pump_frame()  # 首帧：结构性布局变化允许整窗
        assert collapse._anim_ctrl.is_running is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
