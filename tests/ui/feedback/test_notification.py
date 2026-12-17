"""Notification 视图组件测试。

max_count / 自动关闭定时器属于 NotificationService
（见 tests/ui/services/test_notification_service.py）；本文件覆盖视图的
条目管理、布局、绘制与命中契约。
"""

from unittest.mock import MagicMock

import pytest

from tiny_gui.core.animation import AnimationFrame, Curves
from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent
from tiny_gui.core.reactive import create_signal
from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Notification, Window
from tiny_gui.ui._metrics import notification_metrics
from tiny_gui.ui.enums import NotificationPosition
from tiny_gui.ui.feedback._notice_motion import NOTICE_MOTION_OFFSET
from tiny_gui.ui.feedback.notification import NotificationItem

_CONSTRAINTS = BoxConstraints(0, 800, 0, 600)


def _step(view, seconds):
    motions = [item.motion for item in view.items]
    for motion in motions:
        if motion is not None:
            motion.controller.on_animation_frame(AnimationFrame(seconds, seconds))
    view.layout(_CONSTRAINTS)


def _mouse(view, x, y, event_type=EventType.MOUSE_MOVE):
    event = MouseInputEvent(event_type, MouseEvent(x=x, y=y))
    event.current_target = view
    return event


def _close_point(view, item):
    from tiny_gui.ui._metrics import notification_metrics

    metrics = notification_metrics()
    g = view._layouts[item]
    close_cy = notification_metrics_close_cy(metrics)
    return (
        g.paint_x + (g.width - metrics["close_inset"]) * g.pose.scale,
        g.paint_y + close_cy * g.pose.scale,
    )


def notification_metrics_close_cy(metrics):
    return metrics["padding_top"] + metrics["icon_size"] / 2.0


@pytest.fixture
def mounted_notice(headless_runner, monkeypatch):
    def make(**kwargs):
        win = Window(width=800, height=600)
        runner = headless_runner(win)
        pending = {}
        next_id = 0

        def set_timer(callback, interval_ms):
            nonlocal next_id
            next_id += 1
            pending[next_id] = (callback, interval_ms)
            return next_id

        monkeypatch.setattr(win.timer_manager, "set_timer", set_timer)
        monkeypatch.setattr(win.timer_manager, "kill_timer", lambda tid: pending.pop(tid, None))
        view = Notification(**kwargs)
        win.show_overlay(view, layer="notification")
        view.layout(_CONSTRAINTS)
        return view, win, runner, pending
    return make


def _drawn_rectangles(context):
    """把 headless 记录的局部矩形投影到窗口，连阴影一起检查。"""
    state = (1.0, 1.0, 0.0, 0.0)
    stack = []
    for call in context.calls:
        sx, sy, x, y = state
        if call["method"] == "save":
            stack.append(state)
        elif call["method"] == "restore":
            state = stack.pop()
        elif call["method"] == "translate":
            state = sx, sy, x + call["dx"] * sx, y + call["dy"] * sy
        elif call["method"] == "scale":
            state = sx * call["sx"], sy * call["sy"], x, y
        elif call["method"] == "draw_rectangle":
            rect = call["rect"]
            yield x + rect.x * sx, y + rect.y * sy, rect.width * sx, rect.height * sy


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class TestNotificationView:
    def test_default(self):
        n = Notification()
        assert n.placement == NotificationPosition.TOP_RIGHT
        assert n.offset == 24
        assert n.items == []

    def test_position_string(self):
        n = Notification(placement="top-right")
        assert n.placement == NotificationPosition.TOP_RIGHT

    def test_loading_type_rejected(self):
        with pytest.raises(ValueError):
            NotificationItem(title="标题", type="loading")

    def test_add_item_appends_without_policy(self):
        root = _MockRoot()
        n = Notification()
        n.parent = root
        item = NotificationItem(title="标题", duration=3.0)

        n.add_item(item)

        assert n.items == [item]
        assert item.timer_id is None
        root.timer_manager.set_timer.assert_not_called()

    def test_add_item_does_not_trim(self):
        n = Notification()
        for title in ("第一条", "第二条", "第三条"):
            n.add_item(NotificationItem(title=title))
        assert [item.title for item in n.items] == ["第一条", "第二条", "第三条"]

    def test_remove_item_calls_on_close_and_callback(self):
        n = Notification()
        closed = []
        removed = []
        n.on_item_removed = removed.append
        item = NotificationItem(title="标题", on_close=lambda: closed.append("closed"))
        n.add_item(item)

        n.remove_item(0)

        assert n.items == []
        assert closed == ["closed"]
        assert removed == [item]

    def test_remove_invalid_index_is_noop(self):
        n = Notification()
        n.add_item(NotificationItem(title="标题"))
        n.remove_item(5)
        assert len(n.items) == 1

    def test_hover_close_removes_item(self, mounted_notice):
        n, _win, runner, _pending = mounted_notice()
        item = NotificationItem(title="标题", on_close=lambda: None)
        n.add_item(item)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        abs_x, abs_y = n.get_absolute_position()
        close_x, close_y = _close_point(n, item)
        point = (int(abs_x + close_x), int(abs_y + close_y))
        button = n._close_buttons[item]

        runner.move_mouse(*point)
        assert button._hovered is True

        runner.click(*point)
        assert item.closing is True
        _step(n, 0.3)
        assert n.items == []

    def test_close_pressed_active_bg_then_release_closes(self, mounted_notice):
        from tiny_gui.ui._metrics import resolve_component_tokens

        n, _win, runner, _pending = mounted_notice()
        item = NotificationItem(title="标题")
        n.add_item(item)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        abs_x, abs_y = n.get_absolute_position()
        close_x, close_y = _close_point(n, item)
        x, y = int(abs_x + close_x), int(abs_y + close_y)
        button = n._close_buttons[item]
        runner.move_mouse(x, y)
        assert button._hovered is True
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        assert button._pressed is True
        assert item.closing is False

        tokens = resolve_component_tokens("Notification")
        ctx = runner.pump_frame()
        active = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle"
            and call.get("fill") == tokens["close_bg_active"]
            and call["rect"].width == notification_metrics()["close_size"]
        ]
        assert active

        # 移出后释放：取消 active，不关闭条目
        runner.move_mouse(x - 200, y)
        assert button._pressed is False
        runner.dispatch_mouse(EventType.MOUSE_UP, x - 200, y)
        assert item.closing is False

        # 再次按下并原地释放：关闭
        runner.move_mouse(x, y)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.dispatch_mouse(EventType.MOUSE_UP, x, y)
        assert item.closing is True

    def test_no_timer_dependency(self):
        # C1c：视图不再自行调度/清理定时器
        assert "_schedule_auto_close" not in Notification.__dict__
        assert "max_count" not in Notification.__dict__

    def test_layout(self):
        n = Notification()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = n.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_no_frame_loop_registration(self):
        root = _MockRoot()
        n = Notification()
        n.parent = root
        n.add_item(NotificationItem(title="标题", duration=3.0))
        root.animation_manager.register.assert_not_called()


class TestNotificationPositioning:
    """position/offset 决定通知堆叠的绘制原点（布局框仍由层定位在 (0, 0)）。"""

    @staticmethod
    def _layout(n, width=800, height=600):
        n.add_item(NotificationItem(title="标题"))
        n.layout(BoxConstraints(0, width, 0, height))
        return n

    def test_default_top_right(self):
        width = notification_metrics()["width"]
        n = self._layout(Notification())
        assert (n._origin_x, n._origin_y) == (800 - 24 - width, 24)

    def test_top_left(self):
        n = self._layout(Notification(placement="top-left"))
        assert (n._origin_x, n._origin_y) == (24, 24)

    def test_bottom_right_anchors_stack_height(self):
        n = self._layout(Notification(placement=NotificationPosition.BOTTOM_RIGHT))
        assert n._origin_x == 800 - 24 - n.width
        assert n._origin_y == 600 - 24 - n.height

    def test_bottom_left_custom_offset(self):
        n = self._layout(Notification(placement="bottom-left", offset=40))
        assert n._origin_x == 40
        assert n._origin_y == 600 - 40 - n.height

    def test_top_center(self):
        n = self._layout(Notification(placement="top"))
        assert n._origin_x == (800 - n.width) / 2
        assert n._origin_y == 24

    def test_bottom_center(self):
        n = self._layout(Notification(placement=NotificationPosition.BOTTOM))
        assert n._origin_x == (800 - n.width) / 2
        assert n._origin_y == 600 - 24 - n.height

    def test_center_placement_recomputes_on_resize(self):
        n = self._layout(Notification(placement="top"))
        n.layout(BoxConstraints(0, 500, 0, 400))
        assert n._origin_x == (500 - n.width) / 2
        assert n._origin_y == 24

    def test_resize_recomputes_origin(self):
        n = self._layout(Notification())
        n.layout(BoxConstraints(0, 500, 0, 400))
        assert n._origin_x == 500 - 24 - n.width
        assert n._origin_y == 24

    def test_render_translates_to_origin(self):
        ctx = MagicMock()
        n = self._layout(Notification())
        n._render_item = MagicMock()
        n.render(ctx)
        ctx.translate.assert_called_once_with(n._origin_x, n._origin_y)
        ctx.save.assert_called_once()
        ctx.restore.assert_called_once()

    def test_render_skips_empty_stack(self):
        ctx = MagicMock()
        n = Notification()
        n.layout(BoxConstraints(0, 800, 0, 600))
        n.render(ctx)
        ctx.translate.assert_not_called()

    def test_icon_component_cached_across_renders(self):
        """图标组件在首次渲染时缓存到条目上，后续渲染不重建"""
        ctx = MagicMock()
        n = self._layout(Notification())
        n.render(ctx)
        item = n._items[0]
        first_icon = item.icon
        assert first_icon is not None
        n.render(ctx)
        assert item.icon is first_icon

    def test_find_component_at_uses_drawn_rect(self):
        n = self._layout(Notification())
        assert n.find_component_at(n._origin_x + 1, n._origin_y + 1) is n
        assert n.find_component_at(n._origin_x - 1, n._origin_y) is None
        assert n.find_component_at(1, 1) is None

    def test_hit_test_uses_drawn_rect(self):
        n = self._layout(Notification())
        assert n.hit_test(n._origin_x + 1, n._origin_y + 1) is True
        assert n.hit_test(1, 1) is False

    def test_paint_bounds_cover_drawn_rect(self):
        """绘制边界需覆盖卡片本体与四周柔和阴影（向外扩展 blur）。"""
        n = self._layout(Notification())
        x, y, w, h = n.paint_bounds()
        assert x < n._origin_x
        assert y < n._origin_y
        assert x + w >= n._origin_x + n.width
        assert y + h >= n._origin_y + n.height

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    @pytest.mark.parametrize("shadow_dy", [6, -24])
    def test_paint_bounds_cover_every_shadow_layer(self, monkeypatch, placement, shadow_dy):
        monkeypatch.setattr(theme_manager.current_theme, "shadow_secondary_offset_y", shadow_dy)
        n = self._layout(Notification(placement=placement))
        n.add_item(NotificationItem(title="Second", description="Details"))
        n.layout(BoxConstraints(0, 800, 0, 600))
        ctx = HeadlessGraphicsContext()
        n.render(ctx)

        x, y, w, h = n.paint_bounds()
        rectangles = list(_drawn_rectangles(ctx))
        assert len(rectangles) > 4
        for rx, ry, rw, rh in rectangles:
            assert x <= rx
            assert y <= ry
            assert x + w >= rx + rw
            assert y + h >= ry + rh

    def test_mouse_move_close_hit_uses_drawn_rect(self):
        from tiny_gui.ui._metrics import notification_metrics

        n = self._layout(Notification())
        root = _MockRoot()
        n.parent = root
        metrics = notification_metrics()
        # 关闭件中心 = (width - close_inset, padding_top + icon_size/2)
        close_x = n._origin_x + n.width - metrics["close_inset"]
        close_y = n._origin_y + metrics["padding_top"] + metrics["icon_size"] / 2
        item = n.items[0]
        assert n._close_at(close_x, close_y) == 0
        assert n.find_component_at(close_x, close_y) is n._close_buttons[item]


class TestNotificationMotion:
    @staticmethod
    def _slide_vector(placement):
        if placement in (NotificationPosition.TOP_LEFT, NotificationPosition.BOTTOM_LEFT):
            return -1.0, 0.0
        if placement in (NotificationPosition.TOP_RIGHT, NotificationPosition.BOTTOM_RIGHT):
            return 1.0, 0.0
        if placement is NotificationPosition.TOP:
            return 0.0, -1.0
        return 0.0, 1.0

    @staticmethod
    def _slide_distance(n, item, placement):
        """antd v6 ``notificationMotionOffset``：入场起点位移固定 64px（与卡片尺寸无关）。"""
        return NOTICE_MOTION_OFFSET

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    def test_entry_and_exit_motion(self, mounted_notice, placement):
        n, win, _, _ = mounted_notice(placement=placement)
        closed = []
        item = NotificationItem("Entry", on_close=lambda: closed.append("closed"))
        n.add_item(item)
        n.layout(_CONSTRAINTS)
        motion = item.motion
        assert motion is not None
        target = motion.target
        dx, dy = self._slide_vector(placement)
        distance = self._slide_distance(n, item, placement)
        assert distance > 0
        # antd motionDurationMid(0.2s)
        assert motion.controller.duration == 0.2
        assert motion.value.x == target.x + dx * distance
        assert motion.value.y == target.y + dy * distance
        assert motion.value.opacity == 0
        _step(n, 0.1)
        eased = Curves.ease_in_out_cubic.transform(0.5)
        assert motion.value.x == pytest.approx(target.x + dx * distance * (1 - eased))
        assert motion.value.y == pytest.approx(target.y + dy * distance * (1 - eased))
        assert motion.value.opacity == pytest.approx(eased)
        _step(n, 0.1)
        assert motion.value == target

        n.close_item(item)
        assert motion.value == target
        assert item in n.items and item.closing
        _step(n, 0.1)
        if dx:
            assert 0 < dx * (motion.value.x - target.x) < distance
            assert motion.value.y == target.y
        else:
            assert 0 < dy * (motion.value.y - target.y) < distance
            assert motion.value.x == target.x
        assert 0 < motion.value.opacity < 1
        assert closed == []
        _step(n, 0.1)
        assert n.items == []
        assert closed == ["closed"]
        n.close_item(item)
        assert closed == ["closed"]
        assert win.animation_manager.get_active_count() == 0

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    def test_newest_at_edge_reflow_and_close_from_current_pose(self, mounted_notice, placement):
        n, _, _, _ = mounted_notice(placement=placement, stack=False)
        first, second = NotificationItem("Old", description="Tall"), NotificationItem("New")
        n.add_item(first)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        old_y = first.motion.value.y
        n.add_item(second)
        n.layout(_CONSTRAINTS)
        assert first.motion.value.y == old_y
        shift = n._get_item_height(second) + n.effective_item_gap
        direction = 1 if n._top else -1
        assert first.motion.target.y == old_y + direction * shift
        _step(n, 0.1)
        assert 0 < direction * (first.motion.value.y - old_y) < shift
        current = first.motion.value
        exit_start = second.motion.value
        n.close_item(second)
        n.layout(_CONSTRAINTS)
        assert first.motion.value == current
        assert first.motion.target.y == old_y
        assert second.motion.value == exit_start
        n.close_item(second)  # 不重启退出动画
        _step(n, 0.1)
        assert 0 < direction * (first.motion.value.y - old_y) < direction * (current.y - old_y)
        if n._left or n._right:
            assert second.motion.value.y == exit_start.y
        else:
            assert second.motion.value.x == exit_start.x
        assert second.motion.value.opacity < exit_start.opacity
        _step(n, 0.3)
        assert n.items == [first]
        assert first.motion.value.y == old_y

    def test_repeated_layout_and_interrupted_add_do_not_restart(self, mounted_notice):
        n, _, _, _ = mounted_notice(stack=False)
        first = NotificationItem("Old")
        n.add_item(first)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        n.add_item(NotificationItem("Second"))
        n.layout(_CONSTRAINTS)
        _step(n, 0.07)
        before = first.motion.value
        progress = first.motion.controller.value
        n.layout(_CONSTRAINTS)
        assert first.motion.value == before
        assert first.motion.controller.value == progress
        n.add_item(NotificationItem("Third"))
        n.layout(_CONSTRAINTS)
        assert first.motion.value == before
        _step(n, 0.3)
        assert first.motion.value == first.motion.target

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    def test_fold_hover_expand_and_reverse(self, mounted_notice, placement):
        n, _, _, _ = mounted_notice(placement=placement)
        changes = []
        n.on_hover_changed = changes.append
        items = [NotificationItem(str(i), description="Tall" if i % 2 else "") for i in range(5)]
        for item in items:
            n.add_item(item)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        latest = items[-1]
        latest_h = n._layouts[latest].height
        for index, item in enumerate(reversed(items)):
            g = n._layouts[item]
            offset = latest_h + index * theme_manager.current_theme.spacing_xs - g.height
            expected_y = latest.motion.value.y + offset if n._top else latest.motion.value.y - index * theme_manager.current_theme.spacing_xs
            assert g.pose.y == expected_y
            assert g.pose.scale == 1 - min(index, 2) * 0.06
            assert g.pose.opacity == (1 if index < 3 else 0)
            assert g.pose.clip == (0.5 if index else 0)
            assert g.paint_y == pytest.approx(g.pose.y + (g.height * (1 - g.pose.scale) if n._top else 0))
            assert g.clip_y == (g.height * g.pose.clip if n._top else 0)
        ctx = MagicMock()
        n._render_item = MagicMock()
        n.render(ctx)
        assert [call.args[1] for call in n._render_item.call_args_list] == items[-3:]
        assert ctx.scale.call_count == 2
        assert ctx.clip_rect.call_count == 2

        g = n._layouts[latest]
        n._handle_mouse_move(_mouse(n, g.paint_x + 100, g.paint_y + 20))
        n.layout(_CONSTRAINTS)
        assert changes == [True]
        _step(n, 0.1)
        middle = items[1].motion.value
        assert 0 < middle.clip < 0.5
        assert 0.88 < middle.scale < 1
        assert 0 < middle.opacity < 1
        n._handle_mouse_leave(None)
        n.layout(_CONSTRAINTS)
        assert items[1].motion.value == middle
        _step(n, 0.3)
        assert items[1].motion.value.opacity == 0
        assert items[1].motion.value.clip == 0.5

        n._handle_mouse_move(_mouse(n, g.paint_x + 100, g.paint_y + 20))
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        assert all(item.motion.value.scale == 1 and item.motion.value.clip == 0 and item.motion.value.opacity == 1 for item in items)
        previous = n._layouts[items[-2]]
        newest = n._layouts[latest]
        gap_y = newest.pose.y + newest.height + n.effective_item_gap / 2 if n._top else previous.pose.y + previous.height + n.effective_item_gap / 2
        assert n.find_component_at(newest.pose.x + 100, gap_y) is n
        n._handle_mouse_move(_mouse(n, newest.pose.x + 100, gap_y))
        assert changes == [True, False, True]  # gap 内不反复触发 leave/enter
        n._handle_mouse_leave(None)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        assert items[1].motion.value.opacity == 0
        assert changes == [True, False, True, False]

    def test_stack_configuration_is_reactive(self, mounted_notice):
        enabled, set_enabled = create_signal(True)
        threshold, set_threshold = create_signal(3)
        n, _, _, _ = mounted_notice(stack=enabled, stack_threshold=threshold)
        for i in range(4):
            n.add_item(NotificationItem(str(i)))
        n.layout(_CONSTRAINTS)
        assert n.items[0].motion.target.opacity == 0
        set_threshold(4)
        n.layout(_CONSTRAINTS)
        assert all(item.motion.target.clip == 0 for item in n.items)
        set_threshold(2)
        n.layout(_CONSTRAINTS)
        assert n.items[0].motion.target.clip == 0.5
        set_enabled(False)
        n.layout(_CONSTRAINTS)
        assert all(item.motion.target.clip == 0 for item in n.items)

    def test_click_does_not_require_hover(self, mounted_notice):
        n, _, runner, _ = mounted_notice(stack=False)
        items = [NotificationItem("Old"), NotificationItem("New")]
        for item in items:
            n.add_item(item)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        newest = n._layouts[items[1]]
        runner.click(int(newest.paint_x + 100), int(newest.paint_y + 20))
        assert not any(item.closing for item in items)
        runner.click(*map(round, _close_point(n, items[1])))
        assert items[1].closing and not items[0].closing
        _step(n, 0.3)
        assert n.items == [items[0]]

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    def test_close_inverse_scale_and_clip(self, mounted_notice, placement):
        n, _, runner, _ = mounted_notice(placement=placement)
        for i in range(4):
            n.add_item(NotificationItem(str(i), description="Tall"))
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        oldest, latest = n.items[0], n.items[-1]
        assert n._close_at(*_close_point(n, oldest)) != 0  # opacity=0
        if n._top:
            assert n._close_at(*_close_point(n, n.items[-2])) == -1  # 裁掉的上半部
        n._set_hovered(True)
        n.layout(_CONSTRAINTS)
        # 条目动效 0.2s（antd motionDurationMid）：步进一半观察中间态
        _step(n, 0.1)
        geometry = n._layouts[oldest]
        assert 0.88 < geometry.pose.scale < 1
        assert 0 < geometry.pose.clip < 0.5
        point = _close_point(n, oldest)
        runner.click(int(point[0]), int(point[1]))
        assert oldest.closing and not latest.closing
        assert n._close_at(*point) != 0
        _step(n, 0.3)
        assert oldest not in n.items

    @pytest.mark.parametrize("placement", list(NotificationPosition))
    def test_group_height_transitions_on_decrease_not_on_increase(self, mounted_notice, placement):
        """v6 共享列表：条目减少时 height 过渡（2×slow，延迟 base）；增加立即落值。"""
        n, win, _, pending = mounted_notice(placement=placement)
        for i in range(4):
            n.add_item(NotificationItem(str(i)))
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        n._set_hovered(True)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        expanded_height = n._group_height
        assert pending == {}  # 高度过渡不再使用定时器

        n._handle_mouse_leave(None)
        n.layout(_CONSTRAINTS)
        target_height = n._height.target
        assert target_height < expanded_height
        # 延迟期内保持原占位（防抖）；卡片让位目标不受高度过渡影响
        # （折叠目标的 scale/clip 由 layout 直接写入条目 motion）。
        assert n._group_height == expanded_height
        assert n._height.is_animating is True
        assert win.animation_manager.has_active_animations() is True
        assert any(item.motion.target.scale < 1.0 for item in n.items)
        _step(n, 0.2)  # 延迟 base = 0.2s 内高度不收缩（卡片让位独立推进）
        assert n._group_height == expanded_height
        n._height.controller.on_animation_frame(AnimationFrame(1.0, 0.3))
        n._sync_geometry()  # 绘制 / 命中几何在动画帧读取绘制期高度
        assert expanded_height > n._group_height > target_height
        n._height.controller.on_animation_frame(AnimationFrame(2.0, 0.5))
        n._sync_geometry()
        assert n._group_height == pytest.approx(target_height)
        assert n._height.is_animating is False

        # 再展开从当前范围立即增长（v6 只在 -decrease 过渡）。
        n._set_hovered(True)
        n.layout(_CONSTRAINTS)
        assert n._group_height == expanded_height
        assert n._height.is_animating is False

    def test_group_height_transition_repaints_without_layout(self, mounted_notice, monkeypatch):
        """高度过渡动画帧只逐帧 request_repaint，绝不 request_layout。"""
        n, _, _, _ = mounted_notice()
        for i in range(4):
            n.add_item(NotificationItem(str(i)))
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        n._set_hovered(True)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        n._handle_mouse_leave(None)
        n.layout(_CONSTRAINTS)
        repaints = []
        layouts = []
        monkeypatch.setattr(n, "request_repaint", lambda: repaints.append(1))
        monkeypatch.setattr(n, "request_layout", lambda: layouts.append(1))
        controller = n._height.controller
        for frame in range(1, 9):
            controller.on_animation_frame(AnimationFrame(frame / 60, 1 / 60))
        assert repaints  # 逐帧失效
        assert layouts == []  # 动画帧禁止 request_layout

    def test_geometry_snapshot_reused_until_motion_advances(self, mounted_notice, monkeypatch):
        n, _, _, _ = mounted_notice(stack=False)
        n.add_item(NotificationItem("One"))
        n.layout(_CONSTRAINTS)
        original = Notification._geometry
        calls = []

        def counting(*args):
            calls.append(1)
            return original(*args)

        monkeypatch.setattr(Notification, "_geometry", staticmethod(counting))
        for _ in range(3):
            n.find_component_at(n._origin_x + 1, n._origin_y + 1)
        assert calls == []  # motion 未推进：三次查询完全复用快照
        _step(n, 0.15)
        assert len(calls) == 2  # 每条目当前/目标各一次，仅重建一轮
        n.find_component_at(n._origin_x + 1, n._origin_y + 1)
        assert len(calls) == 2

    def test_mouse_move_queries_share_single_geometry_snapshot(self, mounted_notice, monkeypatch):
        n, _, _, _ = mounted_notice(stack=False)
        for i in range(3):
            n.add_item(NotificationItem(str(i)))
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        original = Notification._geometry
        calls = []

        def counting(*args):
            calls.append(1)
            return original(*args)

        monkeypatch.setattr(Notification, "_geometry", staticmethod(counting))
        n._geometry_signature = None  # 强制一次重建，模拟新一帧
        n._handle_mouse_move(_mouse(n, n._origin_x + 50, n._origin_y + 20))
        assert len(calls) == 6  # 3 条目 × (当前/目标)，窗口命中与关闭命中共用

    def test_render_never_layouts_icons_and_bounds_cover_old_and_new(self, mounted_notice, monkeypatch):
        n, _, _, _ = mounted_notice(stack=False)
        first = NotificationItem("One")
        n.add_item(first)
        n.layout(_CONSTRAINTS)
        _step(n, 0.3)
        icon_layout = MagicMock(wraps=first.icon.layout)
        monkeypatch.setattr(first.icon, "layout", icon_layout)
        n.add_item(NotificationItem("Two", description="Tall"))
        n.layout(_CONSTRAINTS)
        old_box = n._layouts[first].bounds
        # B3-4：图标语义色每轮 layout 重读（motion 已创建也布局一次）；render/动画帧不重复布局
        assert icon_layout.call_count == 1
        ctx = HeadlessGraphicsContext()
        n.render(ctx)
        n.render(ctx)
        assert icon_layout.call_count == 1
        _step(n, 0.1)
        n.close_item(first)
        n.layout(_CONSTRAINTS)
        x, y, w, h = n.paint_bounds()
        for rx, ry, rw, rh in [old_box, n._layouts[first].bounds]:
            assert x <= rx and y <= ry and x + w >= rx + rw and y + h >= ry + rh
        ctx.reset()
        n.render(ctx)
        for rx, ry, rw, rh in _drawn_rectangles(ctx):
            assert x <= rx and y <= ry and x + w >= rx + rw and y + h >= ry + rh

    @pytest.mark.parametrize("shrink_started", [False, True])
    def test_unmount_stops_entry_exit_and_height_transition(self, mounted_notice, shrink_started):
        n, win, _, _ = mounted_notice(stack=False)
        closed = []
        for i in range(3):
            n.add_item(NotificationItem(str(i), on_close=lambda: closed.append(True)))
        n.layout(_CONSTRAINTS)
        _step(n, 0.1)
        n.close_item(n.items[0])
        n.layout(_CONSTRAINTS)
        motions = [item.motion for item in n.items]
        assert n._height.is_animating  # 条目减少启动绘制期高度过渡
        if shrink_started:
            n._height.controller.on_animation_frame(AnimationFrame(0.5, 0.5))
            assert n._height.is_animating
        n.unmount()
        assert n.items == []
        assert n._height.is_animating is False
        assert win.animation_manager.get_active_count() == 0
        assert all(not motion.controller.is_running for motion in motions)
        assert closed == []
