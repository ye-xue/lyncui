import time

import pytest

from lyncui import create_signal
from lyncui.core.events import EventType
from lyncui.ui import (
    BoxConstraints,
    Button,
    Column,
    ListView,
    Padding,
    Row,
    Select,
    SizedBox,
    Window,
)
from lyncui.ui._metrics import select_metrics, select_tokens
from lyncui.ui.form.select import SelectOption


def _opts(*labels):
    return [{"label": label, "value": label} for label in labels]


def _settle_panel(win, runner, frames: int = 10):
    """确定性推进面板入场 / 退场动画，让交互断言处于稳定 pose。

    headless 帧 delta 默认取墙钟（很小）；这里把上一帧时间设为「当前 - 1/15」，
    保证每帧取满 ``AnimationManager._MAX_DELTA``（0.2s 需 3 帧，10 帧留余量）。
    """
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


class _RowRenderProbe:
    """渲染一个 ``_OptionRow``，取它实际画出的底色并合成到面板底色上。"""

    def __init__(self, row, panel_color):
        self._fill = None
        row.render(self)
        self._panel = panel_color

    def draw_rectangle(self, rect, fill_color=None, **kwargs):
        if self._fill is None:
            self._fill = fill_color

    def luma(self) -> float:
        color = self._fill
        if color is None:
            color = self._panel
        alpha = color.a / 255.0
        blended = [
            channel * alpha + base * (1.0 - alpha)
            for channel, base in zip(
                (color.r, color.g, color.b), (self._panel.r, self._panel.g, self._panel.b)
            )
        ]
        return sum(blended) / 3.0

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class TestSelectOption:
    def test_default(self):
        opt = SelectOption(label="选项")
        assert opt.label == "选项"
        assert opt.value == "选项"
        assert opt.disabled is False

    def test_with_value(self):
        opt = SelectOption(label="显示文本", value="val")
        assert opt.value == "val"

    def test_disabled(self):
        opt = SelectOption(label="禁用", disabled=True)
        assert opt.disabled is True


class TestSelect:
    def test_default(self):
        s = Select()
        assert s.value is None
        assert s.placeholder == "请选择"
        assert s.enabled is True

    def test_with_options(self):
        options = [
            SelectOption(label="选项1", value="opt1"),
            SelectOption(label="选项2", value="opt2"),
        ]
        s = Select(options=options)
        assert len(s._options) == 2

    def test_with_string_options(self):
        s = Select(options=_opts('选项1', '选项2', '选项3'))
        assert len(s._options) == 3

    def test_with_value(self):
        options = [
            SelectOption(label="选项1", value="opt1"),
            SelectOption(label="选项2", value="opt2"),
        ]
        s = Select(options=options, value="opt1")
        assert s.value == "opt1"

    def test_disabled(self):
        s = Select(disabled=True)
        assert s.enabled is False

    def test_layout(self):
        options = [
            SelectOption(label="选项1", value="opt1"),
            SelectOption(label="选项2", value="opt2"),
        ]
        s = Select(options=options)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = s.layout(constraints)
        assert w > 0
        assert h > 0


class TestSelectScroll:
    """长选项列表：ListView 视口 + 滚动条（回归选项超出 6 项不可见/不可选的问题）"""

    @staticmethod
    def _open_select(headless_runner, options=None, **kwargs):
        options = options if options is not None else [{"label": f"选项{i}", "value": f"选项{i}"} for i in range(20)]
        select = Select(options=options, **kwargs)
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)
        return select, runner

    def test_all_options_built_and_scrollable(self, headless_runner):
        select, _ = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        assert list_view is not None
        # 全部 20 项都构建（旧实现只构建前 6 项）
        assert len(overlay._option_rows) == 20
        assert len(list_view.children) == 21  # 20 行 + scrollbar
        # 视口仍为 max_visible_items 行，超出部分滚动可达
        assert list_view.height == select.max_visible_items * select.effective_item_height
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert select._get_dropdown_height() == (
            select.max_visible_items * select.effective_item_height + panel_pad * 2
        )
        assert list_view.max_scroll == (20 - select.max_visible_items) * select.effective_item_height
        # 常驻滚动条滑块可见
        assert list_view.scrollbar is not None
        assert list_view.scrollbar.thumb_rect.height > 0

    def test_max_visible_items_param(self, headless_runner):
        select, _ = self._open_select(headless_runner, max_visible_items=3)
        assert select.max_visible_items == 3
        assert select._overlay._options_list.height == 3 * select.effective_item_height
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert select._get_dropdown_height() == 3 * select.effective_item_height + panel_pad * 2

    def test_get_option_at_accounts_for_scroll(self, headless_runner):
        select, runner = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height

        list_view.scroll_offset = item_height
        overlay.request_layout()
        runner.pump_frame()

        # _get_option_at 接收 overlay 局部坐标（与事件 local_x/local_y 一致）
        lv_x, lv_y = list_view.get_absolute_position()
        ox, oy = overlay.get_absolute_position()
        opt, idx = overlay._get_option_at(lv_x - ox + 10, lv_y - oy + item_height // 2)
        assert idx == 1
        assert opt is not None and opt.label == "选项1"

    def test_wheel_scrolls_and_refreshes_hover(self, headless_runner):
        select, runner = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height
        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my = int(lv_y + item_height // 2)

        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my)
        assert select._hovered_index == 0

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, mx, my, wheel_delta=-120)
        runner.pump_frame()
        assert list_view.scroll_offset == 40
        # 滚动后子项 offset 已由下一次 layout pass 重排
        assert overlay._option_rows[0].offset_y == -40
        # 鼠标下的选项随滚动更新
        expected_idx = (item_height // 2 + 40) // item_height
        assert select._hovered_index == expected_idx

    def test_hover_keeps_scroll_position(self, headless_runner):
        select, runner = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height

        list_view.scroll_offset = item_height
        overlay.request_layout()
        runner.pump_frame()

        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my = int(lv_y + item_height + item_height // 2)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my)
        assert select._hovered_index == 2
        # hover 原地刷新，不重建 ListView、不重置滚动
        assert overlay._options_list is list_view
        assert list_view.scroll_offset == item_height

    def test_keyboard_nav_scrolls_into_view(self, headless_runner):
        select, runner = self._open_select(headless_runner)
        list_view = select._overlay._options_list
        item_height = select.effective_item_height

        for _ in range(8):
            runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown
        runner.pump_frame()
        assert select._hovered_index == 7
        # 超出视口的行自动滚动到完整可见
        assert list_view.scroll_offset > 0
        assert 7 * item_height >= list_view.scroll_offset
        assert (7 + 1) * item_height <= list_view.scroll_offset + list_view.height

    def test_click_after_scroll_selects_visible_option(self, headless_runner):
        select, runner = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height

        list_view.scroll_offset = item_height
        overlay.request_layout()
        runner.pump_frame()

        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my = int(lv_y + item_height // 2)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, mx, my)
        runner.dispatch_mouse(EventType.MOUSE_UP, mx, my)
        assert select.value == "选项1"
        assert select.dropdown_open is False

    def test_arrow_down_opens_dropdown(self, headless_runner):
        select = Select(options=_opts('a', 'b'))
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        window.focus_manager.request_focus(select)
        runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown
        assert select.dropdown_open is True

    def test_filter_resets_scroll_and_no_match_single_row(self, headless_runner):
        select, runner = self._open_select(headless_runner, show_search=True)
        overlay = select._overlay
        list_view = overlay._options_list
        list_view.scroll_offset = 64
        overlay.request_layout()
        runner.pump_frame()

        select._on_filter_input_change("无匹配关键字")
        runner.pump_frame()
        filtered = overlay._options_list
        assert overlay._option_rows == []
        assert len(filtered.children) == 2  # 1 行"无匹配结果" + scrollbar
        assert filtered.scroll_offset == 0
        assert filtered.max_scroll == 0


class TestSelectFilterInput:
    """show_search：过滤框点击/输入/键盘导航/tooltip 锚点（回归坐标映射错误）"""

    @staticmethod
    def _open_select(headless_runner, options=None, show_search=True):
        options = options if options is not None else _opts("apple", "banana", "cherry")
        select = Select(options=options, show_search=show_search)
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)
        return select, window, runner

    def test_open_focuses_filter_input(self, headless_runner):
        select, window, _ = self._open_select(headless_runner)
        assert select.dropdown_open is True
        assert window.focus_manager.get_focused() is select._filter_input

    def test_filter_panel_subtree_mounted_for_repaint(self, headless_runner):
        """浮层子树须显式 mount：否则内部 request_repaint 被挂载守卫吞掉"""
        select, _, runner = self._open_select(headless_runner)
        assert select._filter_input._is_mounted is True
        assert select._overlay._dropdown_panel._is_mounted is True
        assert select._overlay._options_list._is_mounted is True

        # 关闭后重新打开：新面板/新 ListView 同样已挂载
        select._close_dropdown()
        select._open_dropdown()
        runner.pump_frame()
        assert select._filter_input._is_mounted is True
        assert select._overlay._dropdown_panel._is_mounted is True
        assert select._overlay._options_list._is_mounted is True

    def test_lazy_tooltip_child_auto_mounted(self, headless_runner):
        """运行期 add_child 的子组件随父挂载状态自动挂载（挂载传播）"""
        select, _, _ = self._open_select(headless_runner)
        assert select._option_tooltip is None
        select._ensure_tooltip()
        assert select._option_tooltip._is_mounted is True

    @staticmethod
    def _invalidate_count(runner):
        return sum(1 for c in runner.headless_window.calls if c["method"] == "invalidate_rect")

    def test_blink_tick_requests_window_repaint(self, headless_runner):
        """光标闪烁 tick 须触发窗口重绘（此前被挂载守卫吞掉，只在鼠标移动时闪）"""
        select, _, runner = self._open_select(headless_runner)
        before = self._invalidate_count(runner)
        select._filter_input._on_blink_tick()
        assert self._invalidate_count(runner) > before

    def test_typing_requests_window_repaint(self, headless_runner):
        """输入字符须实时触发窗口重绘（此前需鼠标移动才刷新显示）"""
        select, _, runner = self._open_select(headless_runner)
        before = self._invalidate_count(runner)
        runner.type_text("a")
        assert self._invalidate_count(runner) > before
        assert select._filter_input.value == "a"

    def test_open_keeps_focus_on_select_when_not_filterable(self, headless_runner):
        select, window, _ = self._open_select(headless_runner, show_search=False)
        assert select.dropdown_open is True
        assert window.focus_manager.get_focused() is select

    def test_click_filter_input_keeps_dropdown_open(self, headless_runner):
        """点击过滤框不得被误判为点击第 0 项（此前会选中并关闭面板）"""
        select, window, runner = self._open_select(headless_runner)
        inp = select._filter_input
        runner.click(int(inp.x) + 5, int(inp.y) + 5)
        assert select.dropdown_open is True
        assert select.value is None
        assert window.focus_manager.get_focused() is inp

    def test_reopen_after_selection_relayouts_filter_box(self, headless_runner):
        """二次打开：过滤框可见性须在重建前恢复，否则选项列表占位到面板顶部"""
        select, window, runner = self._open_select(headless_runner)
        runner.type_text("an")
        runner.dispatch_key(EventType.KEY_DOWN, 40)
        runner.dispatch_key(EventType.KEY_DOWN, 13)  # Enter 选中 banana 并关闭

        select._open_dropdown()
        runner.pump_frame()
        inp = select._filter_input
        overlay = select._overlay
        panel = overlay._dropdown_panel
        _, panel_y = panel.get_absolute_position()
        _, lv_y = overlay._options_list.get_absolute_position()
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert lv_y == panel_y + panel_pad + select._get_filter_height()
        assert inp.get_absolute_position()[1] == panel_y + panel_pad

        runner.click(int(inp.x) + 5, int(inp.y) + 5)
        assert select.dropdown_open is True
        assert window.focus_manager.get_focused() is inp

        runner.type_text("ch")
        assert [o.label for o in select._get_visible_options()] == ["cherry"]

    def test_typing_filters_options(self, headless_runner):
        select, _, runner = self._open_select(headless_runner)
        runner.type_text("an")
        assert select._filter_text == "an"
        assert [o.label for o in select._get_visible_options()] == ["banana"]
        assert [o.label for o in select._overlay._option_values] == ["banana"]
        assert select.dropdown_open is True

    def test_keyboard_nav_while_filter_input_focused(self, headless_runner):
        select, _, runner = self._open_select(headless_runner)

        runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown
        assert select._hovered_index == 0
        runner.dispatch_key(EventType.KEY_DOWN, 40)
        assert select._hovered_index == 1
        runner.dispatch_key(EventType.KEY_DOWN, 13)  # Enter
        assert select.value == "banana"
        assert select.dropdown_open is False

        select._open_dropdown()
        runner.pump_frame()
        runner.dispatch_key(EventType.KEY_DOWN, 27)  # Escape
        assert select.dropdown_open is False

    def test_hover_filter_input_clears_option_hover(self, headless_runner):
        select, _, runner = self._open_select(headless_runner)
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height
        lv_x, lv_y = list_view.get_absolute_position()

        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y + item_height // 2))
        assert select._hovered_index == 0

        inp = select._filter_input
        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(inp.x) + 5, int(inp.y) + 5)
        assert select._hovered_index == -1

    def test_option_tooltip_anchored_at_row_top(self, headless_runner):
        long_label = "long-label-" + "x" * 60
        select, _, runner = self._open_select(headless_runner, options=[{"label": long_label, "value": "long"}, {"label": "short", "value": "short"}])
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height
        lv_x, lv_y = list_view.get_absolute_position()

        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y + item_height // 2))
        tooltip = select._option_tooltip
        assert tooltip is not None
        assert tooltip._visible_tooltip is True
        # 锚点应为选项行顶部（此前少算了过滤框高度）
        assert tooltip._arrow_target_y == lv_y


class TestSelectLongText:
    """长选项文本：单行截断 + hover tooltip（对齐 antd 默认行为）"""

    LONG_LABEL = "这是一条非常非常长的选项文本内容用于验证省略号和悬停提示行为"

    @staticmethod
    def _open_select(headless_runner, options):
        select = Select(options=options)
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)
        return select, runner

    def test_long_option_truncated_and_tooltip_shown(self, headless_runner):
        select, runner = self._open_select(
            headless_runner, [SelectOption(self.LONG_LABEL, "long"), {"label": "短选项", "value": "短选项"}]
        )
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height

        assert overlay._option_texts[0].is_truncated is True
        assert overlay._option_texts[1].is_truncated is False

        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my = int(lv_y + item_height // 2)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my)
        tooltip = select._option_tooltip
        assert tooltip is not None
        assert tooltip._visible_tooltip is True
        assert tooltip.title == self.LONG_LABEL

        # 移到未截断的选项 → tooltip 隐藏
        runner.dispatch_mouse(
            EventType.MOUSE_MOVE, mx, int(lv_y + item_height + item_height // 2)
        )
        assert tooltip._visible_tooltip is False

    def test_tooltip_switches_between_truncated_options(self, headless_runner):
        """长选项 → 长选项：提示内容随悬停行切换（回归：提示冻结在首个选项）。"""
        long2 = "另一条同样很长的选项文本用于验证悬停提示文本会随选项切换更新"
        select, runner = self._open_select(headless_runner, [SelectOption(self.LONG_LABEL, "long"), {"label": long2, "value": long2}])
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height

        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my0 = int(lv_y + item_height // 2)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my0)
        tooltip = select._option_tooltip
        assert tooltip._visible_tooltip is True
        assert tooltip.title == self.LONG_LABEL

        # 移到第二个（同样截断的）选项 → 提示应切换为新选项文本
        my1 = int(lv_y + item_height + item_height // 2)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my1)
        assert select._hovered_index == 1
        assert tooltip._visible_tooltip is True
        assert tooltip.title == long2

    def test_tooltip_hidden_on_leave_and_close(self, headless_runner):
        select, runner = self._open_select(
            headless_runner, [SelectOption(self.LONG_LABEL, "long"), {"label": "短选项", "value": "短选项"}]
        )
        overlay = select._overlay
        list_view = overlay._options_list
        item_height = select.effective_item_height
        lv_x, lv_y = list_view.get_absolute_position()
        mx = int(lv_x + 10)
        my = int(lv_y + item_height // 2)

        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my)
        assert select._option_tooltip._visible_tooltip is True

        # 移出选项区域 → 隐藏
        runner.dispatch_mouse(EventType.MOUSE_MOVE, 5, 250)
        assert select._option_tooltip._visible_tooltip is False

        # 重新 hover 后关闭下拉 → 隐藏
        runner.dispatch_mouse(EventType.MOUSE_MOVE, mx, my)
        assert select._option_tooltip._visible_tooltip is True
        select._close_dropdown()
        assert select._option_tooltip._visible_tooltip is False

    def test_trigger_tooltip_for_truncated_value(self, headless_runner):
        select, runner = self._open_select(headless_runner, [SelectOption(self.LONG_LABEL, "long")])
        select._select_option(select._options[0])
        runner.pump_frame()
        assert select._trigger_text.is_truncated is True

        select._handle_mouse_enter(None)
        tooltip = select._option_tooltip
        assert tooltip is not None
        assert tooltip._visible_tooltip is True
        assert tooltip.title == self.LONG_LABEL

        select._handle_mouse_leave(None)
        assert tooltip._visible_tooltip is False

    def test_trigger_tooltip_not_shown_for_short_value(self, headless_runner):
        select, runner = self._open_select(headless_runner, _opts("短值", "另一个"))
        select._select_option(select._options[0])
        runner.pump_frame()
        assert select._trigger_text.is_truncated is False

        select._handle_mouse_enter(None)
        assert select._option_tooltip is None or select._option_tooltip._visible_tooltip is False


class TestSelectReactiveOptions:
    """options 响应式绑定：构造器走 setter 自动绑定（§4/§11）+ 选中 label 重算"""

    def test_constructor_reactive_options_binds(self):
        options, set_options = create_signal(_opts("a", "b"))
        s = Select(options=options)
        assert "options" in s._reactive_bindings
        assert [opt.label for opt in s.options] == ["a", "b"]

        set_options(_opts("c", "d"))
        assert [opt.label for opt in s.options] == ["c", "d"]

    def test_constructor_reactive_options_resolves_value_label(self):
        options, _ = create_signal([{"label": "A", "value": "a"}, {"label": "B", "value": "b"}])
        s = Select(options=options, value="b")
        assert s.value == "b"
        assert s._selected_label == "B"
        assert s._trigger_text.text == "B"

    def test_reactive_options_update_refreshes_selected_label(self):
        options, set_options = create_signal([SelectOption("旧名", "a"), SelectOption("B", "b")])
        s = Select(options=options, value="a")
        assert s._selected_label == "旧名"

        set_options([SelectOption("新名", "a"), SelectOption("B", "b")])
        assert s.value == "a"
        assert s._selected_label == "新名"
        assert s._trigger_text.text == "新名"

    def test_reactive_options_update_clears_missing_label(self):
        options, set_options = create_signal([SelectOption("A", "a")])
        s = Select(options=options, value="a")
        set_options([SelectOption("B", "b")])
        assert s._selected_label == ""
        assert s._trigger_text.text == s.placeholder

    def test_options_reactive_to_static_clears_binding(self):
        options, _ = create_signal(_opts("a"))
        s = Select(options=options)
        assert "options" in s._reactive_bindings

        s.options = _opts("x", "y")
        assert "options" not in s._reactive_bindings
        assert [opt.label for opt in s.options] == ["x", "y"]

    def test_static_options_reassignment_refreshes_selected_label(self):
        s = Select(options=[SelectOption("旧名", "a")], value="a")
        s.options = [SelectOption("新名", "a")]
        assert s._selected_label == "新名"
        assert s._trigger_text.text == "新名"


class TestSelectTriggerTheme:
    """trigger 的底色/边框/文字是构建时快照：切主题后必须重建，不能沿用旧色"""

    def test_colors_follow_theme_after_switch(self):
        from lyncui.theme import theme_manager

        s = Select(options=_opts('A'))
        s.mount()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme("dark")
            dark = theme_manager.current_theme
            assert s._trigger.bg_color == dark.bg_container
            assert s._trigger.border_color == dark.border
            assert s._trigger_text.effective_color == dark.text_placeholder
        finally:
            theme_manager.set_theme(original)
            s.unmount()

    def test_hover_border_is_primary_hover(self):
        from lyncui.theme import theme_manager

        s = Select(options=_opts('A'))
        assert s._trigger.border_color == theme_manager.current_theme.border
        s._hovered = True
        s._rebuild_trigger()
        # antd Select hoverBorderColor = colorPrimaryHover（focus 才是 primary）
        assert s._trigger.border_color == theme_manager.current_theme.primary_hover

    def test_hover_syncs_in_place_without_rebuilding_trigger(self):
        """悬停只同步颜色/文本，不重建 trigger 整棵子树"""
        from lyncui.theme import theme_manager

        s = Select(options=_opts('A'))
        trigger_before = s._trigger
        text_before = s._trigger_text

        s._handle_mouse_enter(None)
        assert s._trigger is trigger_before
        assert s._trigger_text is text_before
        assert s._trigger.border_color == theme_manager.current_theme.primary_hover

        s._handle_mouse_leave(None)
        assert s._trigger is trigger_before
        assert s._trigger_text is text_before
        assert s._trigger.border_color == theme_manager.current_theme.border

    def test_listener_removed_on_unmount(self):
        from lyncui.theme import theme_manager

        s = Select(options=_opts('A'))
        s.mount()
        assert s._on_theme_changed in theme_manager._listeners
        s.unmount()
        assert s._on_theme_changed not in theme_manager._listeners


class TestSelectAnchoredOverlay:
    """T2.3：下拉面板走锚定浮层协议（参与 layout pass，不再全屏 + 手工定位）"""

    @staticmethod
    def _open(headless_runner, window, select):
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)
        return runner

    @staticmethod
    def _options(count=20):
        return [{"label": f"选项{i}", "value": f"选项{i}"} for i in range(count)]

    def test_panel_anchored_below_trigger(self, headless_runner):
        select = Select(options=self._options())
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Padding(padding=(20, 0, 0, 0), child=select)],
        )
        self._open(headless_runner, window, select)

        panel = select._overlay._dropdown_panel
        sx, sy = select.get_absolute_position()
        px, py = panel.get_absolute_position()
        assert (px, py) == (sx, sy + select.effective_height + select.GAP)
        # 宽度与锚点等宽，高度由内容（max_visible_items 行）决定
        assert panel.width == select.width
        assert panel.height == select._get_dropdown_height()

    def test_option_rows_fill_panel_width(self, headless_runner):
        """选项行铺满面板宽度：hover/选中背景横向覆盖整行，不随文字长度收缩。"""
        from lyncui.theme import theme_manager

        select = Select(options=_opts('A', '选项 B', '选项 C'), value="A")
        window = Window(title="T", width=400, height=300, children=[select])
        runner = self._open(headless_runner, window, select)

        overlay = select._overlay
        panel = overlay._dropdown_panel
        panel_pad = select_metrics(select.size)["panel_padding"]
        content_width = panel.width - panel_pad * 2
        assert overlay._option_rows
        for row in overlay._option_rows:
            assert row.width == content_width

        theme = theme_manager.current_theme
        # 选中行背景覆盖整行（宽度 = 面板内容宽度）；背景色由 ``_OptionRow.render``
        # 按插值绘制，静态底色保存在 ``_base_bg``（hover 过渡改造，批次 1-C）
        selected_row = overlay._option_rows[0]
        assert selected_row._base_bg == theme.primary_bg
        assert selected_row.effective_border_radius == select_metrics(select.size)["option_border_radius"]

        # hover 行背景同样覆盖整行；颜色过渡（lerp_color）由行内 MotionValue 驱动
        select._hovered_index = 1
        overlay.refresh_hover(-1, 1)
        hovered_row = overlay._option_rows[1]
        win = select.get_root_window()
        assert win is not None
        _settle_panel(win, runner)
        assert hovered_row.hover_progress == 1.0
        assert hovered_row.width == content_width
        # 稳定帧重绘：hover 行背景已插值到 fill_tertiary
        runner.pump_frame()
        fills = [c["fill"] for c in runner.context.calls if c["method"] == "draw_rectangle"]
        assert theme.fill_tertiary in fills

    def test_overlay_is_panel_sized_not_window(self, headless_runner):
        select = Select(options=self._options())
        window = Window(title="T", width=400, height=300, children=[select])
        self._open(headless_runner, window, select)

        overlay = select._overlay
        panel = overlay._dropdown_panel
        assert (overlay.width, overlay.height) == (panel.width, panel.height)
        assert overlay.width < window.width
        assert overlay.height < window.height
        # 面板外的窗口区域不再属于浮层命中范围
        assert overlay.hit_test(399, 299) is False

    def test_resize_reclamps_panel_inside_window(self, headless_runner):
        select = Select(options=self._options())
        window = Window(title="T", width=400, height=300, children=[select])
        runner = self._open(headless_runner, window, select)
        panel = select._overlay._dropdown_panel
        assert panel.height == select._get_dropdown_height()

        runner.resize(400, 120)
        runner.pump_frame()

        px, py = panel.get_absolute_position()
        # 高度被窗口可用区域夹取（上下各留 margin=4），列表视口随之收缩
        assert panel.height == 120 - 8
        assert 4 <= py <= 120 - 8 - panel.height + 4
        assert py + panel.height <= 120 - 4
        panel_pad = select_metrics(select.size)["panel_padding"]
        assert select._overlay._options_list.height == panel.height - panel_pad * 2

    def test_flip_above_when_no_space_below(self, headless_runner):
        select = Select(options=self._options())
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Column(children=[SizedBox(height=240), select])],
        )
        self._open(headless_runner, window, select)

        panel = select._overlay._dropdown_panel
        sx, sy = select.get_absolute_position()
        px, py = panel.get_absolute_position()
        # 下方空间不足 → 翻转到锚点上方（offset 正值表示远离锚点）
        assert py + panel.height == sy - select.GAP
        assert py >= 4

    def test_scroll_follows_anchor(self, headless_runner):
        select = Select(options=self._options(), max_visible_items=2)
        list_view = ListView(
            children=[SizedBox(height=100), select, SizedBox(height=800)]
        )
        window = Window(title="T", width=400, height=300, children=[list_view])
        runner = self._open(headless_runner, window, select)
        panel = select._overlay._dropdown_panel
        _, before_y = panel.get_absolute_position()

        list_view.scroll_offset = 50
        list_view.request_layout()
        runner.pump_frame()

        sx, sy = select.get_absolute_position()
        _, after_y = panel.get_absolute_position()
        assert sy == 100 - 50
        assert after_y == before_y - 50
        assert after_y == sy + select.effective_height + select.GAP

    def test_outside_click_closes_and_passes_to_underlying(self, headless_runner):
        clicks = []
        button = Button(text="B", on_click=lambda e=None: clicks.append(1))
        select = Select(options=_opts('a', 'b'))
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Row(children=[select, SizedBox(width=100), button])],
        )
        runner = self._open(headless_runner, window, select)
        assert select.dropdown_open is True

        bx, by = button.get_absolute_position()
        runner.click(int(bx + button.width / 2), int(by + button.height / 2))

        # 默认放行（Flutter consumeOutsideTap=false）：同一击关闭下拉并触发下层按钮
        assert select.dropdown_open is False
        assert clicks == [1]

    def test_click_trigger_closes_dropdown(self, headless_runner):
        select = Select(options=_opts('a', 'b'))
        window = Window(title="T", width=400, height=300, children=[select])
        runner = self._open(headless_runner, window, select)
        assert select.dropdown_open is True

        tx, ty = select.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, int(tx + 10), int(ty + 10))
        # 锚点放行：点击触发器路由给 Select 自身切换关闭
        assert select.dropdown_open is False


class TestSelectMotion:
    """审计 §2.2 P0：箭头 rotate 过渡 + 下拉行 hover 颜色过渡（批次 1-C）。"""

    def test_arrow_rotates_on_open_and_close(self, headless_runner):
        select = Select(options=_opts('a', 'b'))
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        arrow = select._trigger_arrow_view
        assert arrow is not None and arrow.angle == 0.0

        select._open_dropdown()
        runner.pump_frame()
        # 动画启动即注册（角度从 0 起，逐帧收敛到 180°）
        win_ = select.get_root_window()
        assert win_ is not None
        _settle_panel(win_, runner)
        assert arrow.angle == 180.0

        select._close_dropdown()
        runner.pump_frame()
        arrow_after = select._trigger_arrow_view
        assert arrow_after is not None
        _settle_panel(win_, runner)
        assert arrow_after.angle == 0.0

    def test_option_row_hover_color_transitions(self, headless_runner):
        select = Select(options=_opts('a', 'b', 'c'))
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)

        overlay = select._overlay
        list_view = overlay._options_list
        assert list_view is not None
        row = overlay._option_rows[1]
        lv_x, lv_y = list_view.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y + row.offset_y + row.height / 2)
        )
        # 过渡中：进度处于 (0, 1) 且逐帧推进（lerp_color 绘制期插值）
        for _ in range(2):
            window.animation_manager._process_frame(1 / 60)
        assert 0.0 < row.hover_progress < 1.0
        _settle_panel(window, runner)
        assert row.hover_progress == pytest.approx(1.0)

        # 移出选项列表 → 颜色渐变回面板底色
        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y - 200))
        for _ in range(2):
            window.animation_manager._process_frame(1 / 60)
        assert 0.0 < row.hover_progress < 1.0
        _settle_panel(window, runner)
        assert row.hover_progress == pytest.approx(0.0)

    def test_hover_moving_across_option_boundary_never_darkens(self, headless_runner):
        """回归：鼠标跨过两个选项的边界时，不得出现两行同时变深的瞬时。

        原因：hover 底是半透明 ``fill_tertiary``（浅色主题 4% 黑），行底色是
        不透明的面板色。逐通道插值在「不透明 → 半透明」方向会产生更深的
        中间色，合成后比两端都暗。旧行为在 t=0.5 得到合成亮度 ~189
        （两端是 255 与 245），肉眼即「闪一下深色」。
        """
        select = Select(options=_opts('a', 'b', 'c'))
        window = Window(title="T", width=400, height=300, children=[select])
        runner = headless_runner(window)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        _settle_panel(window, runner)

        overlay = select._overlay
        list_view = overlay._options_list
        assert list_view is not None
        panel_color = select_tokens(select.size)["dropdown_bg"]
        hover_color = select_tokens(select.size)["option_hover_bg"]

        def composited_luma(color):
            alpha = color.a / 255.0
            channels = (color.r, color.g, color.b)
            baselines = (panel_color.r, panel_color.g, panel_color.b)
            return sum(c * alpha + b * (1.0 - alpha) for c, b in zip(channels, baselines)) / 3.0

        floor = min(composited_luma(panel_color), composited_luma(hover_color))

        # 停在第一行，等它完全 hover
        row0 = overlay._option_rows[0]
        lv_x, lv_y = list_view.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y + row0.height / 2))
        _settle_panel(window, runner)
        assert row0.hover_progress == pytest.approx(1.0)

        # 直接跨到第二行，逐帧检查两行插值后的颜色都不比 hover 端更深
        row1 = overlay._option_rows[1]
        runner.dispatch_mouse(
            EventType.MOUSE_MOVE, int(lv_x + 5), int(lv_y + row1.offset_y + row1.height / 2)
        )
        for _ in range(12):
            for row in (row0, row1):
                luma = _RowRenderProbe(row, panel_color).luma()
                assert luma >= floor - 1.0, (
                    f"hover 过渡出现更深的中间色：luma={luma:.1f} floor={floor:.1f}"
                )
            window.animation_manager._process_frame(1 / 60)
