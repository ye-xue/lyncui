"""For 新增行高亮（F-PRIM-22 / 审计 §4.10）。

控制流列表只做结构 diff，新增行到达时没有视觉提示；聊天消息 / 实时日志 / 任务流
需要让用户注意到新增内容。``highlight_new``（默认 False，零视觉变化）开启后，
**新增行**（key 首次出现）在挂载时绘制 ``primary_bg`` 渐隐高亮：

- 高亮覆盖新增行整行矩形，颜色取主题 ``primary_bg``，alpha 由 ``MotionValue``
  从 1 渐隐到 0（时长 ``highlight_duration`` 秒）；动画帧只 request_repaint，
  不触发布局，结束帧后自动注销 controller / 清理状态；
- key 复用、数据更新、首次填充（mount）、builder / key 整体重建不重复高亮；
- 动效 reduced / off 或 ``highlight_duration=0``：直接落终值、不注册动画帧；
- 运行期关闭 ``highlight_new`` 立即清除未结束的高亮。
"""

from __future__ import annotations

import pytest

from lyncui import create_signal
from lyncui.theme import theme_manager
from lyncui.ui import For, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier

FRAME = 1.0 / 60.0
DEFAULT_DURATION = 2.0


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


# ==================== 辅助 ====================


def _items(*ids: int):
    return [{"id": i, "text": f"row-{i}"} for i in ids]


class _NoEqualityList(list):
    """比较恒不相等的列表：用于强制信号 setter 通知（元素 / key 复用不变）。"""

    def __eq__(self, other):
        return False


def _mount_for(
    headless_runner,
    items,
    *,
    highlight_new: bool = True,
    highlight_duration: float = DEFAULT_DURATION,
    window_width: int = 400,
    window_height: int = 300,
):
    data, set_data = create_signal(list(items))
    rows = For(
        each=data,
        key=lambda item: item["id"],
        builder=lambda item: Text(text=item["text"]),
        highlight_new=highlight_new,
        highlight_duration=highlight_duration,
    )
    window = Window(title="for-highlight", width=window_width, height=window_height, child=rows)
    runner = headless_runner(window)
    runner.pump_frame()
    return rows, data, set_data, window, runner


def _advance(window, frames: int = 1) -> None:
    for _ in range(frames):
        window.animation_manager._process_frame(FRAME)


def _settle(window, frames: int = 600) -> None:
    for _ in range(frames):
        if not window.animation_manager.has_active_animations():
            return
        _advance(window, 1)
    raise AssertionError("新增行高亮未在预期帧数内收尾")


def _highlight_rects(ctx):
    """本帧绘制的 primary_bg 高亮矩形（RGB 匹配主题 token，alpha 随渐隐变化）。"""
    token = theme_manager.current_theme.primary_bg
    token_rgb = (token.r, token.g, token.b)
    result = []
    for call in ctx.calls:
        if call["method"] != "draw_rectangle" or call["fill"] is None:
            continue
        fill = call["fill"]
        if (fill.r, fill.g, fill.b) == token_rgb:
            result.append(call)
    return result


# ==================== 默认关闭：零视觉变化 ====================


class TestHighlightOffByDefault:
    def test_defaults(self):
        rows = For(each=["a"], builder=lambda item: Text(text=item))
        assert rows.highlight_new is False
        assert rows.highlight_duration == DEFAULT_DURATION

    def test_default_does_not_draw_or_animate(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(
            headless_runner, _items(1, 2), highlight_new=False
        )
        set_data(_items(1, 2, 3))
        ctx = runner.pump_frame()

        assert _highlight_rects(ctx) == []
        assert rows._highlight_motions == {}
        assert window.animation_manager.has_active_animations() is False


# ==================== 新增行高亮 + 渐隐 ====================


class TestNewRowHighlight:
    def test_initial_population_not_highlighted(self, headless_runner):
        """首次填充（mount）不算新增行：不出现高亮。"""
        _rows, _data, _set, _window, runner = _mount_for(headless_runner, _items(1, 2))
        assert _highlight_rects(runner.pump_frame()) == []

    def test_new_row_draws_primary_bg_then_fades(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1, 2))
        runner.pump_frame()

        set_data(_items(1, 2, 3))
        ctx = runner.pump_frame()

        rects = _highlight_rects(ctx)
        assert len(rects) == 1, "只有新增的第 3 行出现高亮"
        call = rects[0]
        assert call["fill"].a == 255, "首帧高亮为完整 primary_bg"
        new_row = rows.children[2]
        assert call["rect"].y == new_row.offset_y
        assert call["rect"].height == new_row.height
        assert call["rect"].width == rows.width
        assert window.animation_manager.has_active_animations() is True

        # 渐隐中：alpha 下降
        _advance(window, 30)
        faded = _highlight_rects(runner.pump_frame())
        assert faded, "渐隐过程中仍应绘制高亮"
        assert 0 < faded[0]["fill"].a < 255

        # 收尾：无高亮、无活跃动画、controller 已注销
        _settle(window)
        assert _highlight_rects(runner.pump_frame()) == []
        assert window.animation_manager.has_active_animations() is False
        assert rows._highlight_motions == {}

    def test_highlight_is_repaint_only_not_layout(self, headless_runner):
        """动画帧不得 request_layout（AGENTS §8.7）。"""
        _rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1))
        layout_requests = []
        repaint_requests = []

        original_layout = window.request_layout_from
        original_repaint = window.request_repaint_from
        window.request_layout_from = lambda comp: layout_requests.append(comp)  # type: ignore[method-assign]
        window.request_repaint_from = lambda comp: repaint_requests.append(comp)  # type: ignore[method-assign]
        try:
            set_data(_items(1, 2))
            for _ in range(5):
                _advance(window, 1)
                runner.pump_frame()
        finally:
            window.request_layout_from = original_layout  # type: ignore[method-assign]
            window.request_repaint_from = original_repaint  # type: ignore[method-assign]

        # 新增行本身会请求布局（结构变化），但动画帧不应再叠加布局请求
        assert len(layout_requests) <= 1
        assert repaint_requests, "渐隐动画每帧必须 request_repaint"

    def test_key_reuse_does_not_restart_highlight(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1))
        runner.pump_frame()

        set_data(_items(1, 2))
        assert len(_highlight_rects(runner.pump_frame())) == 1
        _advance(window, 20)
        mid_alpha = _highlight_rects(runner.pump_frame())[0]["fill"].a
        assert 0 < mid_alpha < 255

        # 同 key / 同 item 的强制重建（内部结构重建）不得重新起一次高亮
        rows._rebuild_children(_NoEqualityList(rows.each))
        assert len(rows.children) == 2
        after_alpha = _highlight_rects(runner.pump_frame())[0]["fill"].a
        assert after_alpha <= mid_alpha, "key 复用不得把高亮重置回 1.0"

    def test_data_update_does_not_highlight(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1, 2))
        runner.pump_frame()
        _settle(window)
        runner.pump_frame()

        # key 相同但 item 替换（不可变更新）→ 重建行，但不属于「新增」
        set_data([{"id": 1, "text": "changed"}, {"id": 2, "text": "row-2"}])
        ctx = runner.pump_frame()
        assert _highlight_rects(ctx) == []
        assert rows.children[0].text == "changed"
        assert window.animation_manager.has_active_animations() is False

    def test_builder_change_rebuild_does_not_highlight(self, headless_runner):
        rows, _data, _set, window, runner = _mount_for(headless_runner, _items(1, 2))
        runner.pump_frame()
        _settle(window)

        rows.builder = lambda item: Text(text=f"[{item['text']}]")
        ctx = runner.pump_frame()
        assert _highlight_rects(ctx) == []
        assert [c.text for c in rows.children] == ["[row-1]", "[row-2]"]
        assert window.animation_manager.has_active_animations() is False

    def test_removed_row_clears_its_highlight(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1))
        runner.pump_frame()
        set_data(_items(1, 2))
        runner.pump_frame()
        assert rows._highlight_motions

        set_data(_items(1))
        runner.pump_frame()
        assert len(rows.children) == 1
        # 被移除行的 controller 已注销（仅剩仍在渐隐的其它行，此处无残留）
        assert window.animation_manager.has_active_animations() is False
        assert rows._highlight_motions == {}

    def test_runtime_disable_clears_active_highlight(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1))
        runner.pump_frame()
        set_data(_items(1, 2))
        assert _highlight_rects(runner.pump_frame())

        rows.highlight_new = False
        ctx = runner.pump_frame()
        assert _highlight_rects(ctx) == []
        assert window.animation_manager.has_active_animations() is False
        assert rows._highlight_motions == {}


# ==================== 动效降级 / 时长 0 ====================


class TestHighlightMotionDegrade:
    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_reduced_and_off_land_terminal_without_animation(self, headless_runner, tier):
        set_motion_tier(tier)
        rows, _data, set_data, window, runner = _mount_for(headless_runner, _items(1))
        runner.pump_frame()

        set_data(_items(1, 2))
        ctx = runner.pump_frame()

        assert _highlight_rects(ctx) == [], "reduced / off 直接落终值，不绘制高亮"
        assert window.animation_manager.has_active_animations() is False
        assert rows._highlight_motions == {}

    def test_zero_duration_lands_terminal(self, headless_runner):
        rows, _data, set_data, window, runner = _mount_for(
            headless_runner, _items(1), highlight_duration=0.0
        )
        # 构造期 / 首次填充不触发高亮
        set_data(_items(1, 2))
        ctx = runner.pump_frame()
        assert _highlight_rects(ctx) == []
        assert window.animation_manager.has_active_animations() is False
        assert rows._highlight_motions == {}


# ==================== 属性契约 ====================


class TestHighlightProperties:
    def test_highlight_new_coerces_to_bool(self):
        rows = For(each=[], builder=lambda item: Text(text=item))
        rows.highlight_new = 1
        assert rows.highlight_new is True
        rows.highlight_new = 0
        assert rows.highlight_new is False

    def test_highlight_duration_validation(self):
        rows = For(each=[], builder=lambda item: Text(text=item))
        rows.highlight_duration = 0.5
        assert rows.highlight_duration == 0.5
        with pytest.raises(ValueError):
            rows.highlight_duration = -1.0
        with pytest.raises(ValueError):
            rows.highlight_duration = float("nan")

    def test_without_window_degrades_synchronously(self):
        """无窗口（无 animation_manager）时直接落终值：不抛错、不残留动画状态。"""
        data, set_data = create_signal(_items(1))
        rows = For(
            each=data,
            key=lambda item: item["id"],
            builder=lambda item: Text(text=item["text"]),
            highlight_new=True,
        )
        rows.mount()
        set_data(_items(1, 2))
        assert len(rows.children) == 2
        assert rows._highlight_motions == {}
        rows.unmount()
