"""P1-B disabled 交互闸门：Scrollbar / Splitter / ListView / GridView /
Segmented / Effects.Disabled。

闸门契约（AGENTS §6）：``disabled`` 只禁交互、不覆盖语义色；
滚动 / 布局容器的视觉与布局在 disabled 前后保持一致，Segmented 的禁用视觉
只读主题 token 且保留选中语义可辨。
"""

from lyncui.core.events import (
    EventType,
    KeyEvent,
    KeyInputEvent,
    MouseEvent,
    MouseInputEvent,
)
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import (
    BoxConstraints,
    Button,
    GridView,
    ListView,
    Scrollbar,
    Segmented,
    Splitter,
    Text,
)
from lyncui.ui.effects import Disabled
from lyncui.ui.layouts.splitter import SplitterPanel


def _mouse(event_type, x, y, target, wheel_delta=0):
    event = MouseInputEvent(
        event_type, MouseEvent(int(x), int(y), wheel_delta=wheel_delta)
    )
    event.current_target = target
    return event


def _texts(count: int):
    return [Text(text=f"item-{index}") for index in range(count)]


class TestScrollbarDisabled:
    """Scrollbar：disabled 时不可拖动 / 不可轨道点击 / 滚轮转发禁用，视觉不变。"""

    def _make(self, **kwargs):
        bar = Scrollbar(
            scroll_offset=0,
            max_scroll=100,
            viewport_size=100,
            content_size=200,
            **kwargs,
        )
        bar.width, bar.height = 8, 300
        bar._track_length = 300
        bar._update_thumb_rect()
        return bar

    def test_constructor_disabled(self):
        assert Scrollbar(disabled=True).disabled is True
        assert Scrollbar().disabled is False

    def test_disabled_thumb_drag_ignored(self):
        bar = self._make(disabled=True)
        received = []
        bar.on_scroll = received.append
        thumb = bar.thumb_rect
        mid_y = thumb.y + thumb.height / 2
        bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, bar.width / 2, mid_y, bar))
        assert bar.is_dragging is False
        bar._on_mouse_move(
            _mouse(EventType.MOUSE_MOVE, bar.width / 2, mid_y + 60, bar)
        )
        bar._on_mouse_up(
            _mouse(EventType.MOUSE_UP, bar.width / 2, mid_y + 60, bar)
        )
        assert received == []
        assert bar.scroll_offset == 0

    def test_disabled_track_click_ignored(self):
        bar = self._make(disabled=True)
        received = []
        bar.on_scroll = received.append
        track_y = bar.thumb_rect.y + bar.thumb_rect.height + 50
        bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, bar.width / 2, track_y, bar))
        assert received == []
        assert bar.scroll_offset == 0

    def test_disabled_wheel_ignored(self):
        bar = self._make(disabled=True)
        received = []
        bar.on_scroll = received.append
        bar._on_mouse_wheel(
            _mouse(EventType.MOUSE_WHEEL, bar.width / 2, 100, bar, wheel_delta=-120)
        )
        assert received == []
        assert bar.scroll_offset == 0

    def test_disabled_clears_active_drag(self):
        bar = self._make()
        thumb = bar.thumb_rect
        mid_y = thumb.y + thumb.height / 2
        bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, bar.width / 2, mid_y, bar))
        assert bar.is_dragging is True
        bar.disabled = True
        assert bar.is_dragging is False
        assert bar.hovered is False
        assert bar.track_hovered is False

    def test_enabled_interactions_unchanged(self):
        bar = self._make()
        thumb = bar.thumb_rect
        mid_y = thumb.y + thumb.height / 2
        bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, bar.width / 2, mid_y, bar))
        assert bar.is_dragging is True
        bar._on_mouse_move(
            _mouse(EventType.MOUSE_MOVE, bar.width / 2, mid_y + 30, bar)
        )
        assert bar.scroll_offset > 0
        bar._on_mouse_up(
            _mouse(EventType.MOUSE_UP, bar.width / 2, mid_y + 30, bar)
        )
        assert bar.is_dragging is False

    def test_disabled_visual_uses_theme_tokens(self):
        """视觉不变：disabled 仍按主题 token 绘制（不灰化 / 不改色）。"""
        contexts = []
        for disabled in (False, True):
            bar = self._make(disabled=disabled)
            context = HeadlessGraphicsContext()
            bar.render(context)
            contexts.append(context)

        theme = theme_manager.current_theme
        enabled_fills = [
            call["fill"]
            for call in contexts[0].calls
            if call["method"] == "draw_rectangle"
        ]
        disabled_fills = [
            call["fill"]
            for call in contexts[1].calls
            if call["method"] == "draw_rectangle"
        ]
        assert enabled_fills == disabled_fills
        assert enabled_fills[-1] == theme.fill_secondary


class TestSplitterDisabled:
    """Splitter：disabled 时不可拖拽 / 光标非 RESIZE / 不触发 on_resize。"""

    def _make(self, headless_window, callbacks):
        win, runner = headless_window
        splitter = Splitter(
            children=[SplitterPanel(), SplitterPanel()],
            on_resize_start=lambda sizes: callbacks.append(("start", list(sizes))),
            on_resize=lambda sizes: callbacks.append(("resize", list(sizes))),
            on_resize_end=lambda sizes: callbacks.append(("end", list(sizes))),
        )
        win.add_child(splitter)
        runner.pump_frame()
        return win, runner, splitter

    @staticmethod
    def _drag(runner, bar, delta: int = 50):
        x = int(bar.offset_x + 3)
        y = int(bar.offset_y + bar.height / 2)
        runner.move_mouse(x, y)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, x + delta, y)
        runner.dispatch_mouse(EventType.MOUSE_UP, x + delta, y)
        runner.pump_frame()

    def test_disabled_drag_does_not_resize(self, headless_window):
        callbacks = []
        win, runner, splitter = self._make(headless_window, callbacks)
        sizes = [panel.size for panel in splitter.panels]
        splitter.disabled = True
        runner.pump_frame()

        self._drag(runner, splitter._bar_widgets[0])

        assert [panel.size for panel in splitter.panels] == sizes
        assert callbacks == []
        assert splitter._dragging is False

    def test_disabled_cursor_not_resize(self, headless_window):
        callbacks = []
        win, runner, splitter = self._make(headless_window, callbacks)
        splitter.disabled = True
        runner.pump_frame()

        bar = splitter._bar_widgets[0]
        runner.move_mouse(int(bar.offset_x + 3), int(bar.offset_y + bar.height / 2))
        assert win._platform_window.cursor == CursorType.ARROW

        # 折叠控件区域也不得出现 HAND 光标 / 悬停高亮
        runner.move_mouse(int(bar.offset_x - 8), int(bar.offset_y + bar.height / 2))
        assert win._platform_window.cursor == CursorType.ARROW
        assert bar._hover_collapse_side is None

    def test_disabled_cancels_active_drag(self, headless_window):
        callbacks = []
        win, runner, splitter = self._make(headless_window, callbacks)
        bar = splitter._bar_widgets[0]
        x = int(bar.offset_x + 3)
        y = int(bar.offset_y + bar.height / 2)
        runner.move_mouse(x, y)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, x + 40, y)
        assert splitter._dragging is True

        splitter.disabled = True
        assert splitter._dragging is False
        assert bar.dragging is False

        offset = splitter.panels[0].size
        runner.dispatch_mouse(EventType.MOUSE_MOVE, x + 80, y)
        runner.dispatch_mouse(EventType.MOUSE_UP, x + 80, y)
        runner.pump_frame()
        assert splitter.panels[0].size == offset
        assert all(kind != "end" for kind, _ in callbacks)

    def test_enabled_drag_still_resizes(self, headless_window):
        callbacks = []
        win, runner, splitter = self._make(headless_window, callbacks)
        sizes = [panel.size for panel in splitter.panels]

        self._drag(runner, splitter._bar_widgets[0])

        assert [panel.size for panel in splitter.panels] != sizes
        assert [kind for kind, _ in callbacks] == ["start", "resize", "end"]

    def test_disabled_collapse_control_ignored(self, headless_window):
        win, runner = headless_window
        splitter = Splitter(
            children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)]
        )
        win.add_child(splitter)
        runner.pump_frame()
        splitter.disabled = True
        runner.pump_frame()

        bar = splitter._bar_widgets[0]
        x = int(bar.offset_x - 8)
        y = int(bar.offset_y + bar.height / 2)
        runner.click(x, y)
        runner.pump_frame()
        assert [panel.collapsed for panel in splitter.panels] == [False, False]


class TestListViewDisabled:
    """ListView：disabled 时滚轮 / 滚动条拖动滚动不响应；视觉与布局不变。"""

    def _make(self, headless_window, **kwargs):
        win, runner = headless_window
        view = ListView(children=_texts(40), **kwargs)
        win.add_child(view)
        runner.pump_frame()
        return win, runner, view

    def test_disabled_wheel_ignored(self, headless_window):
        win, runner, view = self._make(headless_window)
        assert view.max_scroll > 0
        view.disabled = True
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 100, 100, wheel_delta=-120)
        runner.pump_frame()
        assert view.scroll_offset == 0

    def test_enabled_wheel_still_scrolls(self, headless_window):
        win, runner, view = self._make(headless_window)
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 100, 100, wheel_delta=-120)
        runner.pump_frame()
        assert view.scroll_offset > 0

    def test_disabled_scrollbar_gate_propagated(self, headless_window):
        win, runner, view = self._make(headless_window)
        assert view.scrollbar is not None
        assert view.scrollbar.disabled is False

        view.disabled = True
        assert view.scrollbar.disabled is True

        view._on_scrollbar_scroll(80)
        assert view.scroll_offset == 0

        view.disabled = False
        assert view.scrollbar.disabled is False
        view._on_scrollbar_scroll(80)
        assert view.scroll_offset == 80

    def test_disabled_visual_unchanged(self, headless_window):
        win, runner, view = self._make(headless_window)
        runner.pump_frame()
        enabled_texts = runner.pump_frame().texts()
        view.disabled = True
        disabled_texts = runner.pump_frame().texts()
        assert enabled_texts == disabled_texts
        assert view.width > 0 and view.height > 0


class TestGridViewDisabled:
    """GridView：disabled 时滚轮 / 滚动条拖动滚动不响应；视觉与布局不变。"""

    def _make(self, headless_window):
        win, runner = headless_window
        grid = GridView(children=_texts(30), columns=2, item_extent=40)
        win.add_child(grid)
        runner.pump_frame()
        return win, runner, grid

    def test_disabled_wheel_ignored(self, headless_window):
        win, runner, grid = self._make(headless_window)
        assert grid.max_scroll > 0
        grid.disabled = True
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 100, 100, wheel_delta=-120)
        runner.pump_frame()
        assert grid.scroll_offset == 0

    def test_enabled_wheel_still_scrolls(self, headless_window):
        win, runner, grid = self._make(headless_window)
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 100, 100, wheel_delta=-120)
        runner.pump_frame()
        assert grid.scroll_offset > 0

    def test_disabled_scrollbar_gate_propagated(self, headless_window):
        win, runner, grid = self._make(headless_window)
        assert grid.scrollbar is not None
        assert grid.scrollbar.disabled is False

        grid.disabled = True
        assert grid.scrollbar.disabled is True
        grid._on_scrollbar_scroll(80)
        assert grid.scroll_offset == 0

        grid.disabled = False
        grid._on_scrollbar_scroll(80)
        assert grid.scroll_offset == 80

    def test_disabled_visual_unchanged(self, headless_window):
        win, runner, grid = self._make(headless_window)
        runner.pump_frame()
        enabled_texts = runner.pump_frame().texts()
        grid.disabled = True
        disabled_texts = runner.pump_frame().texts()
        assert enabled_texts == disabled_texts
        assert grid.width > 0 and grid.height > 0


def _key(target, key_code):
    event = KeyInputEvent(EventType.KEY_DOWN, KeyEvent(key_code))
    event.target = target
    event.current_target = target
    return event


class TestSegmentedDisabled:
    """Segmented：disabled 时选项 / 键盘不响应，且有 token 驱动的禁用视觉。"""

    def _make(self, **kwargs):
        segmented = Segmented(options=["日", "周", "月"], value="日", **kwargs)
        segmented.layout(BoxConstraints(0, 300, 0, 40))
        return segmented

    def _click_item(self, segmented, index: int):
        x, y, width, height = segmented._item_rects[index]
        event = MouseInputEvent(
            EventType.MOUSE_CLICK, MouseEvent(int(x + width / 2), int(y + height / 2))
        )
        event.target = segmented
        event.current_target = segmented
        segmented._handle_mouse_click(event)

    def test_disabled_click_ignored(self):
        changes = []
        segmented = self._make(disabled=True, on_change=changes.append)
        self._click_item(segmented, 1)
        assert segmented.value == "日"
        assert changes == []

    def test_disabled_keys_ignored(self):
        changes = []
        segmented = self._make(disabled=True, on_change=changes.append)
        segmented._handle_key_down(_key(segmented, 39))  # ArrowRight
        segmented._handle_key_down(_key(segmented, 13))  # Enter
        assert segmented.value == "日"
        assert changes == []

    def test_enabled_click_and_keys_unchanged(self):
        changes = []
        segmented = self._make(on_change=changes.append)
        self._click_item(segmented, 1)
        assert segmented.value == "周"
        assert changes == ["周"]

        segmented._handle_key_down(_key(segmented, 39))
        assert segmented.value == "月"
        assert changes == ["周", "月"]

    def test_disabled_visual_uses_theme_tokens(self):
        theme = theme_manager.current_theme
        segmented = self._make()
        enabled_ctx = HeadlessGraphicsContext()
        segmented.render(enabled_ctx)

        segmented.disabled = True
        disabled_ctx = HeadlessGraphicsContext()
        segmented.render(disabled_ctx)

        enabled_fills = [
            call["fill"]
            for call in enabled_ctx.calls
            if call["method"] == "draw_rectangle"
        ]
        disabled_fills = [
            call["fill"]
            for call in disabled_ctx.calls
            if call["method"] == "draw_rectangle"
        ]

        # 轨道：antd 正常态 colorBgLayout → 禁用态降一档 fill_quaternary
        assert enabled_fills[0] == theme.bg_layout
        assert disabled_fills[0] == theme.fill_quaternary
        # 选中 thumb 背景保留（选中语义可辨，不被灰化覆盖；antd itemSelectedBg=colorBgElevated）
        assert theme.bg_elevated in enabled_fills
        assert theme.bg_elevated in disabled_fills

        labels = [entry["label"] for entry in segmented._items]
        # 选中项保留更强的禁用文字色；未选中项用 text_disabled
        assert labels[0].color == theme.text_tertiary
        assert labels[1].color == theme.text_disabled
        assert labels[2].color == theme.text_disabled

        # 恢复启用：标签颜色回到正常语义色
        segmented.disabled = False
        assert labels[0].color == theme.text
        assert labels[1].color == theme.text_secondary

    def test_disabled_hover_suppressed(self):
        segmented = self._make()
        assert segmented._hover_index == -1
        segmented.disabled = True
        x, y, width, height = segmented._item_rects[1]
        segmented._handle_mouse_move(
            _mouse(
                EventType.MOUSE_MOVE,
                segmented.x + x + width / 2,
                segmented.y + y + height / 2,
                segmented,
            )
        )
        assert segmented._hover_index == -1

    def test_disabled_hit_test_inactive(self):
        segmented = self._make(disabled=True)
        width, height = segmented.width, segmented.height
        assert segmented.find_component_at(width / 2, height / 2) is None


class TestEffectsDisabled:
    """Effects.Disabled：遮罩颜色走语义 token、圆角继承子组件，不改遮罩语义。"""

    def test_mask_color_uses_bg_mask_token(self):
        disabled = Disabled(disabled=True, child=Text("内容"))
        theme = theme_manager.current_theme
        assert disabled.effective_mask_color == theme.bg_mask

    def test_explicit_mask_color_override(self):
        from lyncui.core import Color

        custom = Color.from_hex("#123456")
        disabled = Disabled(disabled=True, child=Text("内容"), mask_color=custom)
        assert disabled.effective_mask_color == custom

    def test_mask_radius_inherits_child_radius(self):
        theme = theme_manager.current_theme
        custom = Disabled(disabled=True, child=Button(text="按钮", border_radius=10))
        assert custom.effective_mask_radius == 10.0

        default = Disabled(disabled=True, child=Button(text="按钮"))
        assert default.effective_mask_radius == float(theme.border_radius)

        plain = Disabled(disabled=True, child=Text("内容"))
        assert plain.effective_mask_radius == float(theme.border_radius)

    def test_render_draws_semantic_mask_with_inherited_radius(self):
        theme = theme_manager.current_theme
        child = Button(text="按钮", border_radius=10)
        disabled = Disabled(disabled=True, child=child)
        disabled.layout(BoxConstraints(0, 300, 0, 100))
        context = HeadlessGraphicsContext()
        disabled.render(context)

        overlay_color = theme.bg_mask.with_alpha(int(disabled.mask_opacity * 255))
        overlay_calls = [
            call
            for call in context.calls
            if call["method"] == "draw_rectangle"
            and call["fill"] == overlay_color
        ]
        assert len(overlay_calls) == 1
        assert overlay_calls[0]["radius"] == 10.0

    def test_enabled_mask_not_drawn(self):
        disabled = Disabled(disabled=False, child=Button(text="按钮"))
        disabled.layout(BoxConstraints(0, 300, 0, 100))
        context = HeadlessGraphicsContext()
        disabled.render(context)
        overlay_color = theme_manager.current_theme.bg_mask.with_alpha(
            int(disabled.mask_opacity * 255)
        )
        assert not [
            call
            for call in context.calls
            if call["method"] == "draw_rectangle" and call["fill"] == overlay_color
        ]
