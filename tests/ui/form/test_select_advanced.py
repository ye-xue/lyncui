"""Select 分组 / 远程搜索 / 自定义渲染 / 受控 open 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Select, SelectOption, SelectOptionGroup, Text, Window


def _mount(select, width=420, height=320):
    win = Window(title="t", width=width, height=height, children=[select])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _grouped():
    return [
        {"label": "水果", "options": [
            SelectOption("苹果", "apple"),
            SelectOption("香蕉", "banana"),
        ]},
        SelectOptionGroup("蔬菜", [
            SelectOption("白菜", "cabbage"),
            SelectOption("萝卜", "radish"),
        ]),
    ]


class TestSelectGrouping:
    def test_group_headers_inserted(self):
        select = Select(options=_grouped())
        headers = [opt.label for opt in select.options if opt.group_header]
        assert headers == ["水果", "蔬菜"]
        assert select.options[0].group_header is True
        assert select.options[1].label == "苹果"

    def test_group_headers_rendered_and_not_selectable(self):
        select = Select(options=_grouped())
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            ctx = runner.pump_frame()
            assert "水果" in ctx.texts()
            assert "蔬菜" in ctx.texts()
            header = next(opt for opt in select.options if opt.group_header)
            select._select_option(header)
            assert select.value is None
        finally:
            runner.teardown()

    def test_group_header_uses_small_muted_text(self):
        from lyncui.theme import theme_manager

        select = Select(options=_grouped())
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            runner.pump_frame()
            overlay = select._overlay
            header_idx = next(i for i, opt in enumerate(overlay._option_values) if opt.group_header)
            header_text = overlay._option_texts[header_idx]
            option_text = overlay._option_texts[header_idx + 1]
            theme = theme_manager.current_theme
            assert header_text.font_size == theme.font_size_sm
            assert header_text.font_size < option_text.font_size
            assert header_text.color == theme.text_tertiary
        finally:
            runner.teardown()

    def test_group_child_options_indented(self):
        select = Select(options=_grouped())
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            runner.pump_frame()
            overlay = select._overlay
            header_idx = next(i for i, opt in enumerate(overlay._option_values) if opt.group_header)
            header_x = overlay._option_texts[header_idx].get_absolute_position()[0]
            child_x = overlay._option_texts[header_idx + 1].get_absolute_position()[0]
            assert child_x >= header_x + 12
        finally:
            runner.teardown()

    def test_keyboard_skips_headers(self):
        select = Select(options=_grouped())
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            select._move_hover(1)
            assert select._get_visible_options()[select._hovered_index].label == "苹果"
            select._move_hover(1)
            assert select._get_visible_options()[select._hovered_index].label == "香蕉"
            select._move_hover(1)
            # 跳过「蔬菜」标题
            assert select._get_visible_options()[select._hovered_index].label == "白菜"
        finally:
            runner.teardown()

    def test_search_keeps_matching_group_header_and_hides_empty_group(self):
        select = Select(options=_grouped(), show_search=True)
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            select._filter_input.value = "苹"
            select._filter_input.on_change("苹")
            runner.pump_frame()
            visible = select._get_visible_options()
            assert [opt.label for opt in visible] == ["水果", "苹果"]
            assert visible[0].group_header is True
        finally:
            runner.teardown()

    def test_empty_group_not_rendered(self):
        select = Select(options=[{"label": "空组", "options": []}, SelectOption("A", "a")])
        assert [opt.label for opt in select.options] == ["A"]

    def test_nested_group_rejected(self):
        try:
            Select(options=[{"label": "外层", "options": [{"label": "内层", "options": []}]}])
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("嵌套分组应抛 ValueError")

    def test_old_group_field_rejected(self):
        try:
            Select(options=[{"label": "A", "value": "a", "group": "G"}])
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("SelectOption group 字段已移除，应抛 ValueError")


class TestSelectSearch:
    def test_custom_filter_option(self):
        select = Select(
            options=[SelectOption(x, x) for x in ("apple", "apricot", "banana")],
            show_search=True,
            filter_option=lambda query, option: option.label.startswith(query),
        )
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            select._filter_input.value = "ap"
            select._filter_input.on_change("ap")
            runner.pump_frame()
            assert [opt.label for opt in select._get_visible_options()] == ["apple", "apricot"]
        finally:
            runner.teardown()

    def test_remote_search_callback_and_options_update(self):
        queries = []
        select = Select(options=[SelectOption("a", "a")], show_search=True, on_search=queries.append)
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            select._filter_input.value = "py"
            select._filter_input.on_change("py")
            assert select._search_timer_id is not None
            select._emit_search("py")
            assert queries == ["py"]
            # 本地不二次过滤，等待外部更新 options
            assert [opt.label for opt in select._get_visible_options()] == ["a"]

            select.options = [SelectOption("python", "python"), SelectOption("pytorch", "pytorch")]
            runner.pump_frame()
            assert [opt.label for opt in select._get_visible_options()] == ["python", "pytorch"]
        finally:
            runner.teardown()


class TestSelectRenderOption:
    def test_custom_render(self):
        select = Select(
            options=[SelectOption("alpha", "alpha"), SelectOption("beta", "beta")],
            value="alpha",
            option_render=lambda option, selected: Text(text=f"{'*' if selected else ''}{option.label}"),
        )
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            ctx = runner.pump_frame()
            overlay = select._overlay
            assert overlay._option_texts[0] is None
            assert "*alpha" in ctx.texts()
        finally:
            runner.teardown()

    def test_custom_render_fallback_on_none(self):
        select = Select(options=[SelectOption("alpha", "alpha")], option_render=lambda option, selected: None)
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            ctx = runner.pump_frame()
            assert "alpha" in ctx.texts()
        finally:
            runner.teardown()


class TestSelectControlledOpen:
    def test_controlled_open_initial(self):
        select = Select(options=[SelectOption("a", "a")], open=True)
        _, runner = _mount(select)
        try:
            assert select.open is True
            assert select._dropdown_open is True
            assert select._overlay is not None and select._overlay.visible
        finally:
            runner.teardown()

    def test_trigger_click_only_notifies(self):
        changes = []
        select = Select(options=[SelectOption("a", "a")], open=False, on_open_change=changes.append)
        _, runner = _mount(select)
        try:
            runner.click(10, 10)
            runner.pump_frame()
            assert changes == [True]
            assert select.open is False
            assert select._dropdown_open is False
        finally:
            runner.teardown()

    def test_parent_updates_open(self):
        select = Select(options=[SelectOption("a", "a")], open=False)
        _, runner = _mount(select)
        try:
            select.open = True
            assert select._dropdown_open is True
            select.open = False
            assert select._dropdown_open is False
        finally:
            runner.teardown()


class TestSelectGroupedModes:
    def test_grouped_multiple_mode_selection(self):
        select = Select(options=_grouped(), mode="multiple", value=["apple"])
        assert select.value == ["apple"]
        select.value = ["apple", "cabbage"]
        assert select.value == ["apple", "cabbage"]
        # 组标题不进入值集合
        assert all(not opt.group_header for opt in select._options if opt.value in select.value)

    def test_grouped_tags_mode(self):
        select = Select(options=_grouped(), mode="tags", value=["apple"])
        assert select.value == ["apple"]

    def test_grouped_option_render_only_for_leaves(self):
        calls = []

        def render(option, selected):
            calls.append((option.label, selected))
            return Text(option.label.upper())

        select = Select(options=_grouped(), option_render=render)
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            runner.pump_frame()
            labels = [label for label, _ in calls]
            assert "水果" not in labels
            assert "苹果" in labels
        finally:
            runner.teardown()


class TestSelectExplicitHeight:
    """显式 height 必须烘进触发框（build_trigger 在构造器里按 effective_height 建）。

    否则 Select 外框变高、触发框仍停在 size 档位默认高度，框内文字顶部对齐
    （悬停 _sync_trigger 重建触发框后才回正）。
    """

    def test_trigger_height_follows_explicit_height(self):
        select = Select(options=[{"label": "10 条/页", "value": "10"}], value="10", size="small", height=32)
        _, runner = _mount(select)
        try:
            assert select.effective_height == 32
            assert select.height == 32
            assert select._trigger.preferred_height == 32
            assert select._trigger.height == 32
            assert select._trigger._children[0].height == 32
        finally:
            runner.teardown()

    def test_trigger_content_vertically_centered(self):
        select = Select(options=[{"label": "10 条/页", "value": "10"}], value="10", size="small", height=40)
        _, runner = _mount(select)
        try:
            text = select._trigger_text
            assert select.height == 40
            assert text.get_absolute_position()[1] == (40 - text.height) / 2
        finally:
            runner.teardown()
