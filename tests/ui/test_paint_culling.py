"""视口剔除（viewport culling）与 paint_bounds 测试。

覆盖：
- 窗口外的叶子组件不绘制；窗口内正常绘制
- 剔除保守余量内（紧贴边界外）仍绘制
- 容器始终递归（子组件可溢出父容器边界）
- Transform 平移进视口的子树不被误剔除
- paint_bounds 默认值；Shadow / Transform / Badge 的溢出扩展
- Window 在绘制期间设置可见区、帧结束后清理
"""

import pytest

from tiny_gui.ui import Badge, BoxConstraints, Column, Container, SizedBox, Text, Transform, Window
from tiny_gui.ui.effects import Shadow


class TestLeafCulling:
    def test_off_screen_leaf_not_painted(self, headless_runner):
        win = Window(
            title="T",
            width=200,
            height=100,
            child=Column(
                children=[
                    Text(text="visible-leaf"),
                    SizedBox(height=500),
                    Text(text="offscreen-leaf"),
                ]
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert "visible-leaf" in ctx.texts()
        assert "offscreen-leaf" not in ctx.texts()

    def test_leaf_within_margin_still_painted(self, headless_runner):
        # y = 140，窗口高 100，超出但在 64px 保守余量内 → 仍绘制
        win = Window(
            title="T",
            width=200,
            height=100,
            child=Column(children=[SizedBox(height=140), Text(text="margin-leaf")]),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert "margin-leaf" in ctx.texts()

    def test_tall_column_culls_off_screen_rows(self, headless_runner):
        win = Window(
            title="T",
            width=200,
            height=100,
            child=Column(children=[Text(text=f"row{i}") for i in range(50)]),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        drawn = ctx.texts()
        assert "row0" in drawn
        assert "row49" not in drawn
        assert len(drawn) <= 12  # 视口 + 余量内，远少于 50

    def test_container_off_screen_still_recurses_to_transformed_child(self, headless_runner):
        # Container 布局位置在窗口下方，但 Transform 将子树平移回视口内：
        # 叶子按布局坐标本应被剔除，祖先 Transform 的 _allows_subtree_culling=False 兜底
        win = Window(
            title="T",
            width=200,
            height=100,
            child=Column(
                children=[
                    SizedBox(height=2000),
                    Transform(dy=-1960, child=Container(child=Text(text="transformed-visible"))),
                ]
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert "transformed-visible" in ctx.texts()


class TestClipLifecycle:
    def test_window_sets_clip_during_paint_and_clears_after(self, headless_runner):
        observed = {}

        class _Probe(Text):
            def render(self, context):
                window = self.get_root_window()
                observed["clip"] = getattr(window, "_paint_clip_size", None)
                super().render(context)

        probe = _Probe(text="probe")
        win = Window(title="T", width=200, height=100, child=probe)
        runner = headless_runner(win)

        assert win._paint_clip_size is None  # 绘制前未设置
        runner.pump_frame()
        assert observed["clip"] == (200, 100)  # 绘制期间为窗口逻辑尺寸
        assert win._paint_clip_size is None  # 帧结束后清理


class TestPaintBounds:
    def test_default_paint_bounds_is_layout_rect(self):
        text = Text(text="x")
        text.width, text.height = 10.0, 20.0
        assert text.paint_bounds() == (0.0, 0.0, 10.0, 20.0)

    def test_shadow_expands_bounds(self):
        shadow = Shadow(offset_x=4, offset_y=6, blur_radius=8, child=Text(text="x"))
        shadow.width, shadow.height = 50.0, 30.0

        x0, y0, w, h = shadow.paint_bounds()
        assert x0 == -4.0  # min(0, offset_x - blur)
        assert y0 == -2.0  # min(0, offset_y - blur)
        assert w == pytest.approx(66.0)  # max(50, 4+50+8) - (-4)
        assert h == pytest.approx(46.0)  # max(30, 6+30+8) - (-2)

    def test_transform_pure_translation_is_exact(self):
        transform = Transform(dx=5, dy=-3, child=Text(text="x"))
        transform.width, transform.height = 40.0, 20.0
        assert transform.paint_bounds() == (5.0, -3.0, 40.0, 20.0)

    def test_transform_rotation_is_conservative(self):
        transform = Transform(rotation=45, child=Text(text="x"))
        transform.width, transform.height = 30.0, 40.0

        x0, y0, w, h = transform.paint_bounds()
        assert w == h  # 保守外接圆包围盒
        assert w > 40.0  # 不小于原尺寸
        assert x0 < 0.0 and y0 < 0.0

    def test_badge_numeric_expands_up_and_right(self):
        badge = Badge(count=5)
        badge.width, badge.height = 24.0, 24.0

        x0, y0, w, h = badge.paint_bounds()
        assert y0 < 0.0  # 角标向上溢出
        assert x0 >= 0.0
        assert x0 + w > 24.0  # 向右溢出

    def test_badge_dot_covers_overflow_above_top_right(self):
        """圆点角标圆心在布局右上角，上半部分画到布局矩形外：边界必须覆盖。"""
        from tiny_gui.platform.headless import HeadlessGraphicsContext

        badge = Badge(count=0, dot=True)
        badge.layout(BoxConstraints.tight(24.0, 24.0))
        ctx = HeadlessGraphicsContext()
        badge.paint(ctx)
        ellipse = next(c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse")
        x0, y0, w, h = badge.paint_bounds()
        assert y0 < 0.0, "圆点上沿应在布局矩形之上"
        assert x0 <= ellipse.x and y0 <= ellipse.y
        assert x0 + w >= ellipse.x + ellipse.width
        assert y0 + h >= ellipse.y + ellipse.height

    def test_shadow_and_transform_disable_subtree_culling(self):
        assert Shadow(child=Text(text="x"))._allows_subtree_culling  # 阴影不改变子树坐标
        assert not Transform(child=Text(text="x"))._allows_subtree_culling


class TestBadgePaintBoundsGaps:
    """回归：Badge.paint_bounds 需覆盖子组件外溢、圆点与离场 zoom。"""

    @staticmethod
    def _covers(bounds, rect):
        x0, y0, w, h = bounds
        rx, ry, rw, rh = rect
        return x0 <= rx and y0 <= ry and x0 + w >= rx + rw and y0 + h >= ry + rh

    def test_includes_child_paint_bounds(self):
        from tiny_gui.ui import Button

        button = Button(text="OK", type="primary")
        badge = Badge(count=5, child=button)
        badge.layout(BoxConstraints(max_width=200, max_height=100))
        bb = badge.paint_bounds()
        cb = button.paint_bounds()
        # Button 焦点环外扩 2px：Badge 必须并入（加 offset）。
        assert cb[0] < 0.0 and cb[1] < 0.0
        assert bb[0] <= cb[0] and bb[1] <= cb[1]
        assert bb[0] + bb[2] >= button.offset_x + cb[0] + cb[2]
        assert bb[1] + bb[3] >= button.offset_y + cb[1] + cb[3]

    def test_includes_transformed_child_overflow(self):
        child = Transform(dx=-4, dy=-5, child=Text("x"))
        badge = Badge(count=0, child=child)
        badge.layout(BoxConstraints(max_width=200, max_height=100))
        x0, y0, _w, _h = badge.paint_bounds()
        assert x0 <= child.offset_x - 4
        assert y0 <= child.offset_y - 5

    def test_status_mode_also_includes_child_overflow(self):
        from tiny_gui.ui import Button

        button = Button(text="OK", type="primary")
        badge = Badge(status="success", child=button)
        badge.layout(BoxConstraints(max_width=200, max_height=100))
        assert badge.paint_bounds()[0] <= -2.0

    def test_count_bounds_cover_rendered_ellipse(self):
        from tiny_gui.platform.headless import HeadlessGraphicsContext

        badge = Badge(count=5)
        badge.layout(BoxConstraints.tight(24.0, 24.0))
        ctx = HeadlessGraphicsContext()
        badge.paint(ctx)
        ellipse = next(c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse")
        assert self._covers(badge.paint_bounds(), (ellipse.x, ellipse.y, ellipse.width, ellipse.height))

    def test_leave_zoom_keeps_old_bounds_until_zero(self):
        from tests.ui.display.test_badge_motion import _make_badge, _render_spy
        from tiny_gui.core.animation import AnimationFrame
        from tiny_gui.ui.motion import reset_motion_state

        reset_motion_state()
        try:
            badge, _root = _make_badge(count=5)
            _render_spy(badge)
            before = badge.paint_bounds()
            badge.count = 0
            # setter 后尚未 render：仍按离场前旧形态给保守边界（不能先缩回布局矩形）。
            assert badge.paint_bounds() == pytest.approx(before)
            _render_spy(badge)
            assert badge._zoom_visible is False
            # 离场动画进行中：仍画旧 "5"，边界仍外扩。
            badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
            assert 0.0 < badge._zoom_value < 1.0
            assert badge.paint_bounds() == pytest.approx(before)
            # 动画结束（zoom==0）：不再绘制，边界收回布局矩形。
            badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
            assert badge._zoom_value == pytest.approx(0.0)
            assert badge.paint_bounds() == (0.0, 0.0, 24.0, 24.0)
        finally:
            reset_motion_state()

    def test_leave_zoom_keeps_old_dot_bounds(self):
        from tests.ui.display.test_badge_motion import _make_badge, _render_spy
        from tiny_gui.core.animation import AnimationFrame
        from tiny_gui.ui.motion import reset_motion_state

        reset_motion_state()
        try:
            badge, _root = _make_badge(dot=True)
            _render_spy(badge)
            before = badge.paint_bounds()
            assert before[1] < 0.0
            badge.dot = False
            _render_spy(badge)
            badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
            assert badge._zoom_value > 0.0
            assert badge.paint_bounds() == pytest.approx(before)
            badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
            assert badge.paint_bounds() == (0.0, 0.0, 24.0, 24.0)
        finally:
            reset_motion_state()

    def test_idle_empty_badge_bounds_is_layout_rect(self):
        badge = Badge(count=0)
        badge.layout(BoxConstraints.tight(24.0, 24.0))
        assert badge.paint_bounds() == (0.0, 0.0, 24.0, 24.0)
        hidden = Badge(count=5, hidden=True)
        hidden.layout(BoxConstraints.tight(24.0, 24.0))
        assert hidden.paint_bounds() == (0.0, 0.0, 24.0, 24.0)


class TestLayoutClipContentPolicy:
    """方案 B：标准布局容器默认不裁子组件外溢绘制，显式 ``clip_content=True`` 才裁。"""

    @staticmethod
    def _containers():
        from tiny_gui.ui import (
            Align,
            Button,
            Center,
            Column,
            Container,
            Flexible,
            Padding,
            Row,
            SizedBox,
            Stack,
            Wrap,
        )

        child = lambda: Button(text="OK", type="primary")  # noqa: E731
        return [
            Row(children=[child()]),
            Column(children=[child()]),
            Row(children=[Flexible(child=child())]),
            Wrap(children=[child()]),
            Align(child=child()),
            Center(child=child()),
            Padding(8, child=child()),
            SizedBox(width=80, height=44, child=child()),
            Container(child=child()),
            Stack(children=[child()]),
        ]

    def test_default_is_no_clip_for_all_layout_containers(self):
        from tiny_gui.platform.headless import HeadlessGraphicsContext

        for container in self._containers():
            container.layout(BoxConstraints(max_width=240, max_height=120))
            ctx = HeadlessGraphicsContext()
            container.paint(ctx)
            assert container.clip_content is False, type(container).__name__
            assert not any(c["method"] in ("save_clip", "clip_rect") for c in ctx.calls), (
                f"{type(container).__name__} 默认不应裁剪子组件"
            )

    def test_clip_content_true_clips_children_and_pairs_restore(self):
        from tiny_gui.platform.headless import HeadlessGraphicsContext

        for container in self._containers():
            container.clip_content = True
            container.layout(BoxConstraints(max_width=240, max_height=120))
            ctx = HeadlessGraphicsContext()
            container.paint(ctx)
            clips = [c for c in ctx.calls if c["method"] == "clip_rect"]
            assert len(clips) == 1, f"{type(container).__name__} clip_content=True 应恰好一次裁剪"
            assert (clips[0]["x"], clips[0]["y"], clips[0]["w"], clips[0]["h"]) == (
                0,
                0,
                container.width,
                container.height,
            )
            assert ctx.clip_stack_depth == 0, f"{type(container).__name__} 裁剪栈未成对恢复"

    def test_paint_bounds_expand_only_when_not_clipping(self):
        from tiny_gui.ui import Button, Stack

        badge = Badge(count=5, child=Button(text="OK", type="primary"))
        stack = Stack(children=[badge])
        stack.layout(BoxConstraints(max_width=240, max_height=120))
        unclipped = stack.paint_bounds()
        assert unclipped[0] <= badge.offset_x - 2.0  # 子 Button 焦点环 / 角标均纳入
        assert unclipped[1] < badge.offset_y
        assert unclipped[0] + unclipped[2] > badge.offset_x + badge.width
        stack.clip_content = True
        assert stack.paint_bounds() == (0.0, 0.0, stack.width, stack.height)

    def test_runtime_toggle_requests_repaint_without_layout(self):
        from unittest.mock import MagicMock

        from tiny_gui.ui import Stack

        stack = Stack(children=[Text("x")])
        stack.request_repaint = MagicMock()
        stack.request_layout = MagicMock()
        stack.clip_content = True
        assert stack.clip_content is True
        assert stack.clip_behavior is True
        assert stack.request_repaint.called
        assert not stack.request_layout.called
        stack.clip_behavior = False
        assert stack.clip_content is False

    def test_old_stack_clip_behavior_constructor_still_supported(self):
        from tiny_gui.ui import Stack

        assert Stack(children=[Text("x")]).clip_content is False
        assert Stack(children=[Text("x")], clip_behavior=True).clip_content is True
        assert Stack(children=[Text("x")], clip_behavior=True).clip_behavior is True
        assert Stack(children=[Text("x")], clip_content=True).clip_behavior is True
        # 新名优先
        both = Stack(children=[Text("x")], clip_content=True, clip_behavior=False)
        assert both.clip_content is True


class TestCardContentClipping:
    """Card 采用与布局容器同一策略：默认不裁内容外溢，显式 ``clip_content=True`` 才裁。"""

    def test_card_default_does_not_clip_body(self, headless_runner):
        from tiny_gui.ui import Button, Card, Window

        content = Button(text="提交", type="primary")
        card = Card(title="t", child=content)
        assert card.clip_content is False
        win = Window(title="t", width=360, height=220, child=card)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        clips = [(c["x"], c["y"], c["w"], c["h"]) for c in ctx.calls if c["method"] == "clip_rect"]
        assert clips == [], "Card 默认不裁剪内容区子组件（方案 B）"
        assert ctx.clip_stack_depth == 0

    def test_card_clip_content_true_clips_body_and_restores_stack(self, headless_runner):
        from tiny_gui.ui import Button, Card, Window

        content = Button(text="提交", type="primary")
        card = Card(title="t", child=content, clip_content=True)
        assert card.clip_content is True
        win = Window(title="t", width=360, height=220, child=card)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        clips = [(c["x"], c["y"], c["w"], c["h"]) for c in ctx.calls if c["method"] == "clip_rect"]
        assert any(w == content.width and h == content.height for _x, _y, w, h in clips), (
            "Card clip_content=True 时内容区应裁剪子组件"
        )
        assert ctx.clip_stack_depth == 0

    def test_card_runtime_clip_content_toggle(self, headless_runner):
        from tiny_gui.ui import Button, Card, Window

        card = Card(title="t", child=Button(text="提交", type="primary"))
        win = Window(title="t", width=360, height=220, child=card)
        runner = headless_runner(win)
        runner.pump_frame()
        card.clip_content = True
        ctx = runner.pump_frame()
        assert any(c["method"] == "clip_rect" for c in ctx.calls)
        card.clip_content = False
        ctx = runner.pump_frame()
        assert not any(c["method"] == "clip_rect" for c in ctx.calls)

    def test_card_paint_bounds_cover_unclipped_child_overflow(self):
        from tiny_gui.ui import Button, Card

        badge = Badge(count=5, child=Button(text="OK", type="primary"))
        card = Card(child=badge, padding=0)
        card.layout(BoxConstraints(max_width=320, max_height=180))
        card.update_absolute_position(force=True)
        bx, by, bw, bh = card.paint_bounds()
        nx, ny = badge.get_absolute_position()
        ex, ey, ew, eh = badge.paint_bounds()
        assert bx <= nx + ex and by <= ny + ey
        assert bx + bw >= nx + ex + ew and by + bh >= ny + ey + eh
        card.clip_content = True
        assert card.paint_bounds() == (0.0, 0.0, card.width, card.height)

    def test_plain_row_in_window_does_not_clip_badge(self, headless_runner):
        from tiny_gui.ui import Button, Row, Window

        badge = Badge(count=5, child=Button(text="Hi", type="primary"))
        win = Window(title="t", width=300, height=160, child=Row(children=[badge]))
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert not any(c["method"] == "clip_rect" for c in ctx.calls)
        assert any(c["method"] == "draw_ellipse" for c in ctx.calls)
        assert ctx.clip_stack_depth == 0
