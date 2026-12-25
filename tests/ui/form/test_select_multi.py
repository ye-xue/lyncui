"""Select 多选 / tags / allowClear 测试。"""

from lyncui.core.events import EventType
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Select, SelectMode, SizedBox, Window


def _opts(*labels):
    return [{"label": label, "value": label} for label in labels]


def _mount(child):
    win = Window(title="t", width=420, height=320, children=[child])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestMultipleMode:
    def test_value_normalized_to_list(self):
        select = Select(options=_opts("a", "b"), mode="multiple", value="a")
        assert select.mode == SelectMode.MULTIPLE
        assert select.value == ["a"]

        select.value = None
        assert select.value == []
        select.value = ["b"]
        assert select.value == ["b"]

    def test_toggle_selection_keeps_dropdown_open(self):
        select = Select(options=_opts("a", "b", "c"), mode="multiple")
        changes = []
        select.on_change = lambda values, selected: changes.append((list(values), list(selected)))
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            assert select.dropdown_open
            select._select_option(select.options[0])
            assert select.value == ["a"]
            assert select.dropdown_open
            select._select_option(select.options[1])
            assert select.value == ["a", "b"]
            # 再次点击已选项 = 取消选中
            select._select_option(select.options[0])
            assert select.value == ["b"]
            assert changes[-1][0] == ["b"]
            assert [opt.value for opt in changes[-1][1]] == ["b"]
        finally:
            runner.teardown()

    def test_selected_labels_fallback_to_value(self):
        select = Select(options=_opts("a"), mode="multiple", value=["a", "ghost"])
        assert select.selected_labels() == ["a", "ghost"]

    def test_backspace_removes_last_tag(self):
        select = Select(options=_opts("a", "b", "c"), mode="multiple", value=["a", "b"])
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            runner.dispatch_key(EventType.KEY_DOWN, 8)  # Backspace
            assert select.value == ["a"]
            runner.dispatch_key(EventType.KEY_DOWN, 8)
            assert select.value == []
        finally:
            runner.teardown()

    def test_mode_switch_converts_value(self):
        select = Select(options=_opts("a", "b"), value="a")
        select.mode = "multiple"
        assert select.value == ["a"]
        select.mode = "single"
        assert select.value == "a"


class TestTagsMode:
    def test_create_tag(self):
        select = Select(options=_opts("a"), mode="tags")
        select._create_tag("custom")
        assert select.value == ["custom"]
        assert any(opt.value == "custom" for opt in select.options)

    def test_existing_option_not_duplicated(self):
        select = Select(options=_opts("a"), mode="tags")
        select._create_tag("a")
        select._create_tag("a")
        assert select.value == ["a"]
        assert sum(1 for opt in select.options if opt.value == "a") == 1

    def test_filter_enter_creates_tag(self):
        select = Select(options=_opts("a"), mode="tags", show_search=True)
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            select._filter_input.value = "new-tag"
            select._filter_input.on_change("new-tag")
            runner.pump_frame()
            runner.dispatch_key(EventType.KEY_DOWN, 13)  # Enter（无高亮项 → 创建标签）
            assert select.value == ["new-tag"]
        finally:
            runner.teardown()


class TestAllowClear:
    def test_clear_single(self):
        select = Select(options=_opts("a"), value="a", allow_clear=True)
        cleared = []
        select.on_clear = lambda: cleared.append(True)
        _, runner = _mount(select)
        try:
            runner.move_mouse(10, 10)  # 触发 hover，clear 图标显示
            x, y, size = select._clear_icon_rect()
            abs_x, abs_y = select.get_absolute_position()
            assert select._clear_icon_visible()
            runner.click(int(abs_x + x + size / 2), int(abs_y + y + size / 2))
            assert select.value is None
            assert cleared == [True]
        finally:
            runner.teardown()

    def test_clear_multiple(self):
        select = Select(options=_opts("a", "b"), mode="multiple", value=["a", "b"], allow_clear=True)
        _, runner = _mount(select)
        try:
            runner.move_mouse(10, 10)
            select._clear_value()
            assert select.value == []
        finally:
            runner.teardown()

    def test_clear_icon_hidden_without_value(self):
        select = Select(options=_opts("a"), allow_clear=True)
        _, runner = _mount(select)
        try:
            assert not select._clear_icon_visible()
        finally:
            runner.teardown()


class TestTagRendering:
    def test_tags_rendered_in_trigger(self):
        select = Select(options=_opts("alpha", "beta"), mode="multiple", value=["alpha", "beta"])
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            ctx = runner.pump_frame()
            assert "alpha" in ctx.texts()
            assert "beta" in ctx.texts()
        finally:
            runner.teardown()

    def test_max_tag_count_shows_overflow(self):
        select = Select(
            options=_opts("a", "b", "c", "d"),
            mode="multiple",
            value=["a", "b", "c", "d"],
            max_tag_count=2,
        )
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            ctx = runner.pump_frame()
            assert "a" in ctx.texts()
            assert "b" in ctx.texts()
            assert "c" not in ctx.texts()
            assert "+2" in ctx.texts()
        finally:
            runner.teardown()

    def test_placeholder_when_empty(self):
        select = Select(options=_opts("a"), mode="multiple", placeholder="请选择多个")
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            ctx = runner.pump_frame()
            assert "请选择多个" in ctx.texts()
        finally:
            runner.teardown()

    def test_tight_width_never_renders_blank_chip(self):
        # 默认 160 宽放不下 3 个字宽标签：放不下的项计入 +N，不得出现空白灰块
        select = Select(
            options=_opts("苹果", "香蕉", "橘子"),
            mode="multiple",
            value=["苹果", "香蕉", "橘子"],
            max_tag_count=3,
        )
        _, runner = _mount(select)
        try:
            runner.pump_frame()
            mv = select._multi_view
            assert mv._chips, "至少渲染一个可读标签"
            assert all(display for display, *_ in mv._chips), "标签文本不能为空"
            hidden = len(select.value) - len(mv._chips)
            if hidden:
                assert mv._plus_text == f"+{hidden}"
        finally:
            runner.teardown()


class TestTagCloseButton:
    def test_click_close_removes_specific_tag(self):
        select = Select(options=_opts("a", "b", "c"), mode="multiple", value=["a", "b", "c"])
        changes = []
        select.on_change = lambda values, selected: changes.append(list(values))
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            runner.pump_frame()
            mv = select._multi_view
            assert len(mv._chips) == 3
            cx, cy, size = mv.close_rect(1)  # 第二个标签的 ×
            mx, my = mv.get_absolute_position()
            runner.click(int(mx + cx + size / 2), int(my + cy + size / 2))
            assert select.value == ["a", "c"]
            assert changes[-1] == ["a", "c"]
        finally:
            runner.teardown()

    def test_click_close_keeps_dropdown_open(self):
        select = Select(options=_opts("a", "b"), mode="multiple", value=["a", "b"])
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            select._open_dropdown()
            runner.pump_frame()
            assert select.dropdown_open
            mv = select._multi_view
            cx, cy, size = mv.close_rect(0)
            mx, my = mv.get_absolute_position()
            runner.click(int(mx + cx + size / 2), int(my + cy + size / 2))
            assert select.value == ["b"]
            assert select.dropdown_open
        finally:
            runner.teardown()

    def test_click_tag_body_still_toggles_dropdown(self):
        select = Select(options=_opts("a", "b"), mode="multiple", value=["a", "b"])
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            runner.pump_frame()
            mv = select._multi_view
            _, x, y, w, h = mv._chips[0]
            mx, my = mv.get_absolute_position()
            runner.click(int(mx + x + 3), int(my + y + h / 2))  # 标签左侧文本区
            assert select.value == ["a", "b"]
            assert select.dropdown_open
        finally:
            runner.teardown()

    def test_tags_mode_close_removes_created_tag(self):
        select = Select(options=_opts("x"), mode="tags", value=["x", "custom"])
        _, runner = _mount(SizedBox(width=360, child=select))
        try:
            runner.pump_frame()
            mv = select._multi_view
            assert [display for display, *_ in mv._chips] == ["x", "custom"]
            cx, cy, size = mv.close_rect(1)
            mx, my = mv.get_absolute_position()
            runner.click(int(mx + cx + size / 2), int(my + cy + size / 2))
            assert select.value == ["x"]
        finally:
            runner.teardown()
