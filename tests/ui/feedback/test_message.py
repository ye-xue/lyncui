"""Message 视图组件测试。

队列 / 上限 / 自动关闭定时器属于 MessageService（见 tests/ui/services/test_message_service.py）；
本文件只覆盖视图的条目管理、布局与绘制契约。
"""

import pytest

from lyncui.core import Color
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import Column, MessageItem, Notification, NotificationItem, Window
from lyncui.ui.core import BoxConstraints
from lyncui.ui.enums import MessagePosition, MessageType
from lyncui.ui.feedback.message import Message


class TestMessageView:
    def test_default_state(self):
        msg = Message()
        assert msg.message_spacing is None
        assert msg.effective_message_spacing == theme_manager.current_theme.spacing_md
        assert msg.position == MessagePosition.TOP

    def test_custom_params(self):
        msg = Message(position="bottom", spacing=20)
        assert msg.position == MessagePosition.BOTTOM
        assert msg.message_spacing == 20

    def test_position_setter(self):
        msg = Message()
        msg.position = "bottom"
        assert msg.position == MessagePosition.BOTTOM
        msg.position = MessagePosition.TOP
        assert msg.position == MessagePosition.TOP

    def test_no_policy_api(self):
        # C1b：队列 / 上限 / 定时器在服务层，视图不重写 show 也不提供 close_message
        assert "show" not in Message.__dict__
        assert "close_message" not in Message.__dict__
        assert "active_messages" not in Message.__dict__

    def test_items_property_returns_copy(self):
        msg = Message()
        item = MessageItem("Hello")
        msg.append_item(item)

        items = msg.items
        assert items == [item]
        items.clear()
        assert msg.items == [item]

    def test_append_item_builds_parts(self):
        msg = Message()
        item = MessageItem("Hello", type=MessageType.SUCCESS)
        msg.append_item(item)

        assert msg.items == [item]
        assert set(item.parts) == {"icon", "content"}
        assert len(msg.children) == 2
        assert item.parts["content"].text == "Hello"

    def test_append_closable_item_adds_button(self):
        msg = Message()
        item = MessageItem("Close", closable=True)
        msg.append_item(item)

        assert set(item.parts) == {"icon", "content", "close"}
        assert len(msg.children) == 3

    def test_remove_item_removes_parts(self):
        msg = Message()
        item = MessageItem("Test")
        msg.append_item(item)

        msg.remove_item(item)

        assert msg.items == []
        assert msg.children == []
        assert item.parts == {}

    def test_remove_unknown_item_is_noop(self):
        msg = Message()
        msg.append_item(MessageItem("Test"))
        msg.remove_item(MessageItem("Other"))
        assert len(msg.items) == 1

    def test_clear_removes_all(self):
        msg = Message()
        for i in range(3):
            msg.append_item(MessageItem(f"message {i}"))

        msg.clear()

        assert msg.items == []
        assert msg.children == []

    def test_get_preferred_size_empty(self):
        msg = Message()
        assert msg.get_preferred_size() == (0, 0)

    def test_get_preferred_size_with_messages(self):
        msg = Message()
        msg.append_item(MessageItem("Test message"))
        w, h = msg.get_preferred_size()
        assert w > 0
        assert h > 0

    def test_layout_empty(self):
        msg = Message()
        constraints = BoxConstraints(min_width=0, max_width=800, min_height=0, max_height=600)
        w, h = msg.layout(constraints)
        assert w == 0
        assert h == 0

    def test_layout_with_messages(self):
        msg = Message()
        msg.append_item(MessageItem("Test message"))
        constraints = BoxConstraints(min_width=0, max_width=800, min_height=0, max_height=600)
        w, h = msg.layout(constraints)
        assert w > 0
        assert h > 0

    def test_paint_bounds_empty(self):
        msg = Message()
        assert msg.paint_bounds() == (0.0, 0.0, 0.0, 0.0)

    def test_paint_bounds_covers_centered_message(self):
        """§18 溢出声明：消息在窗口内居中绘制（超出自身布局框），
        paint_bounds 必须覆盖实际绘制区域，供脏区归因/视口剔除使用。"""
        msg = Message()
        msg.append_item(MessageItem("Test message"))
        constraints = BoxConstraints(min_width=0, max_width=800, min_height=0, max_height=600)
        msg.layout(constraints)
        item = msg.items[0]

        x, y, w, h = msg.paint_bounds()
        assert x > 0  # 居中绘制，不是从布局框原点开始
        assert x <= item.msg_offset_x
        assert y <= item.msg_offset_y
        assert x + w >= item.msg_offset_x + item.msg_width
        assert y + h >= item.msg_offset_y + item.msg_height

    @pytest.mark.parametrize("shadow_dy", [6, -24])
    @pytest.mark.parametrize("progress", [0.25, 1.0])
    def test_paint_bounds_cover_shadow_during_animation(self, monkeypatch, headless_runner, shadow_dy, progress):
        monkeypatch.setattr(theme_manager.current_theme, "shadow_secondary_offset_y", shadow_dy)
        win = Window(width=800, height=600)
        runner = headless_runner(win)
        win.message.open("Test message", duration=0)
        win.message.open("Second message", duration=0)
        runner.pump_frame()
        msg = win.message.view
        for item in msg.items:
            item.motion.controller._elapsed = item.motion.controller.duration * progress
        runner.pump_frame()
        ctx = HeadlessGraphicsContext()
        msg.render(ctx)

        x, y, w, h = msg.paint_bounds()
        rectangles = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rectangles) > 4
        for call in rectangles:
            rect = call["rect"]
            assert x <= rect.x
            assert y <= rect.y
            assert x + w >= rect.x + rect.width
            assert y + h >= rect.y + rect.height

    def test_hit_test_returns_none(self):
        msg = Message()
        assert msg.hit_test(100, 100) is None

    def test_find_component_at_invisible(self):
        msg = Message()
        msg.visible = False
        msg.append_item(MessageItem("Test"))
        assert msg.find_component_at(100, 100) is None

    def test_find_component_at_visible_returns_none(self):
        msg = Message()
        msg.append_item(MessageItem("Test"))
        msg.visible = True
        result = msg.find_component_at(-100, -100)
        assert result is None

    def test_items_visible_flag(self):
        item = MessageItem("Test")
        assert item.visible is True
        item.visible = False
        assert item.visible is False


def _advance_messages(win, runner, frames=20):
    for _ in range(frames):
        win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()


@pytest.mark.parametrize("position, direction", [("top", 1), ("bottom", -1)])
def test_new_message_moves_existing_items_and_close_reclaims_gap(headless_runner, position, direction):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    view = win.message.view
    view.position = position
    win.message.open("First", duration=0)
    runner.pump_frame()
    first = view.items[0]
    initial_pose = first.motion.value
    assert initial_pose.opacity == 0
    assert direction * (first.motion.target.y - initial_pose.y) == 64
    _advance_messages(win, runner)
    original_y = first.msg_offset_y

    closed = []
    win.message.open("Newest", duration=0, closable=True, on_close=lambda: closed.append(True))
    runner.pump_frame()
    newest = view.items[-1]
    assert first.msg_offset_y == pytest.approx(original_y)
    target = first.motion.target.y
    assert direction * (target - original_y) == newest.msg_height + view.effective_message_spacing
    _advance_messages(win, runner, 6)
    assert 0 < direction * (first.msg_offset_y - original_y) < direction * (target - original_y)
    _advance_messages(win, runner)
    assert first.msg_offset_y == pytest.approx(target)
    assert newest.motion.value.opacity == 1

    win.message.destroy(newest)
    runner.pump_frame()
    assert newest.closing and closed == []
    assert first.msg_offset_y == pytest.approx(target)
    assert first.motion.target.y == pytest.approx(original_y)
    _advance_messages(win, runner, 6)
    assert 0 < direction * (first.msg_offset_y - original_y) < direction * (target - original_y)
    _advance_messages(win, runner)
    assert first.msg_offset_y == pytest.approx(original_y)
    assert newest not in view.items
    assert closed == [True]


def test_key_update_reflows_without_reentering(headless_runner):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    win.message.open("Older", duration=0)
    message_id = win.message.loading("Loading", key="request")
    runner.pump_frame()
    _advance_messages(win, runner)
    older, latest = win.message.view.items
    motion = latest.motion
    old_y = older.msg_offset_y

    assert win.message.success("Complete\nWith details", key="request", duration=0) == message_id
    runner.pump_frame()
    assert latest.motion is motion
    assert motion.value.opacity == 1
    assert older.msg_offset_y == pytest.approx(old_y)
    assert older.motion.target.y > old_y
    _advance_messages(win, runner)
    assert older.msg_offset_y == pytest.approx(older.motion.target.y)


def test_message_retarget_is_continuous_and_closing_item_is_not_interactive(headless_runner):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    win.message.open("First", duration=0)
    runner.pump_frame()
    _advance_messages(win, runner)
    win.message.open("Second", duration=0, closable=True)
    runner.pump_frame()
    _advance_messages(win, runner, 6)
    first, second = win.message.view.items
    first_y = first.motion.value.y
    second_pose = second.motion.value
    win.message.destroy(second)
    assert second.motion.value == second_pose
    runner.pump_frame()
    assert first.msg_offset_y == pytest.approx(first_y, abs=1)
    close = second.parts["close"]
    assert win.message.view.find_component_at(close.offset_x + close.width / 2, close.offset_y + close.height / 2) is not close
    _advance_messages(win, runner)
    assert first.msg_offset_y == pytest.approx(first.motion.target.y)
    assert second not in win.message.view.items


def test_message_close_button_tracks_moving_item(headless_runner):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    win.message.info("Moving", duration=0, closable=True)
    runner.pump_frame()
    _advance_messages(win, runner)
    first = win.message.view.items[0]
    win.message.info("New", duration=0)
    runner.pump_frame()
    _advance_messages(win, runner, 5)
    close = first.parts["close"]
    x, y = close.get_absolute_position()
    runner.click(int(x + close.width / 2), int(y + close.height / 2))
    assert first.closing
    _advance_messages(win, runner)
    assert first not in win.message.view.items
    assert len(win.message.view.items) == 1


def test_remount_finishes_interrupted_message_exit(headless_runner):
    view = Message(layer=None)
    parent = Column(children=[view])
    win = Window(width=800, height=600, child=parent)
    runner = headless_runner(win)
    closed = []
    item = MessageItem("Closing", on_close=lambda: closed.append(True))
    view.append_item(item)
    runner.pump_frame()
    _advance_messages(win, runner)
    view.close_item(item)
    parent.remove_child(view)
    assert item.motion is None
    assert closed == []
    assert not win.animation_manager.has_active_animations()
    parent.add_child(view)
    runner.pump_frame()
    assert view.items == []
    assert closed == [True]


def test_message_shutdown_cancels_all_transitions(headless_runner):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    win.message.loading("Loading", duration=0)
    win.message.open("Another", duration=0)
    runner.pump_frame()
    assert win.animation_manager.has_active_animations()
    win.close()
    assert not win.animation_manager.has_active_animations()


@pytest.mark.parametrize("view_type", [Message, Notification])
def test_elevated_surface_uses_current_theme(view_type, monkeypatch):
    view = view_type()
    if isinstance(view, Message):
        view.append_item(MessageItem("Message"))
    else:
        view.add_item(NotificationItem(title="Notification"))

    themes = [
        Theme(SeedTokens()),
        Theme(SeedTokens(is_dark=True, color_bg_base="#000000", color_text_base="#FFFFFF")),
        Theme(SeedTokens(overrides={
            "shadow_secondary_color": Color(24, 36, 48, 64),
            "shadow_secondary_blur": 24,
            "shadow_secondary_offset_y": -3,
            "border_radius_lg": 10,
        })),
    ]
    for theme in themes:
        monkeypatch.setattr(theme_manager, "_current_theme", theme)
        view.layout(BoxConstraints(0, 800, 0, 600))
        ctx = HeadlessGraphicsContext()
        view.render(ctx)
        rectangles = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        surface = rectangles[-1]
        shadows = rectangles[:-1]
        assert len(shadows) > 1
        assert surface["fill"] == theme.bg_elevated
        assert surface["radius"] == theme.border_radius_lg
        assert surface["border"] is None
        for shadow in shadows:
            assert shadow["fill"].to_rgb() == theme.shadow_secondary_color.to_rgb()
            assert 0 < shadow["fill"].a < theme.shadow_secondary_color.a
            assert shadow["radius"] > surface["radius"]
        outer = shadows[0]["rect"]
        body = surface["rect"]
        spread = theme.shadow_secondary_blur / 2  # CSS blur 语义：外侧 = blur / 2
        assert outer.x == body.x - spread
        assert outer.y == body.y - spread + theme.shadow_secondary_offset_y
        assert outer.width == body.width + spread * 2
        assert outer.height == body.height + spread * 2
