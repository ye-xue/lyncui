"""Cascader 级联选择测试。"""


import pytest

from lyncui.core.events import EventType, KeyEvent, KeyInputEvent
from lyncui.ui import BoxConstraints, Cascader, CascaderOption, Window
from lyncui.ui._metrics import cascader_metrics
from lyncui.ui.enums import ComponentSize, ValidateStatus

OPTIONS = [
    {
        "value": "zj",
        "label": "浙江",
        "children": [
            {"value": "hz", "label": "杭州", "children": [{"value": "xh", "label": "西湖"}]},
            {"value": "nb", "label": "宁波", "children": [{"value": "hs", "label": "海曙"}]},
        ],
    },
    {
        "value": "js",
        "label": "江苏",
        "children": [{"value": "nj", "label": "南京"}],
    },
]


def _make(headless_runner, cascader, *, width=800, height=500, x=0, y=0):
    from lyncui.ui import Padding

    holder = Padding(padding=(x, y, 0, 0), child=cascader)
    window = Window(title="cascader", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _open(cascader, runner):
    cascader.open = True
    runner.pump_frame()


def _center(widget):
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height / 2)


def _key_event(key_code):
    evt = KeyInputEvent(EventType.KEY_DOWN, KeyEvent(key_code))
    return evt


class TestCascaderOptions:
    def test_dict_options(self):
        c = Cascader(options=OPTIONS)
        assert [opt.label for opt in c.options] == ["浙江", "江苏"]
        assert [opt.value for opt in c.options[0].children] == ["hz", "nb"]

    def test_dataclass_options(self):
        option = CascaderOption(value="a", label="A", is_leaf=True)
        c = Cascader(options=[option])
        assert c.options[0] is option

    def test_field_names(self):
        c = Cascader(
            options=[{"name": "北京", "id": "bj", "subs": [{"name": "朝阳", "id": "cy"}]}],
            field_names={"label": "name", "value": "id", "children": "subs"},
        )
        assert c.options[0].label == "北京"
        assert c.options[0].value == "bj"
        assert c.options[0].children[0].label == "朝阳"

    def test_invalid_options(self):
        with pytest.raises(ValueError):
            Cascader(options=[123])
        with pytest.raises(ValueError):
            Cascader(options=[{"value": "x"}])
        with pytest.raises(ValueError):
            Cascader(options=OPTIONS, field_names={"bogus": "x"})


class TestCascaderTrigger:
    def test_placeholder(self):
        c = Cascader(options=OPTIONS)
        assert c._value_text.text == "请选择"

    def test_single_display(self):
        c = Cascader(options=OPTIONS, value=["zj", "hz", "xh"])
        assert c._value_text.text == "浙江/杭州/西湖"

    def test_custom_separator(self):
        c = Cascader(options=OPTIONS, value=["zj", "hz"], separator=" > ")
        assert c._value_text.text == "浙江 > 杭州"

    def test_display_render(self):
        c = Cascader(
            options=OPTIONS,
            value=["zj", "hz"],
            display_render=lambda labels, path: f"{len(path)}级: {'-'.join(labels)}",
        )
        assert c._value_text.text == "2级: 浙江-杭州"

    def test_multiple_tags(self):
        c = Cascader(
            options=OPTIONS,
            multiple=True,
            value=[["zj", "hz", "xh"], ["zj", "nb", "hs"], ["js", "nj"]],
        )
        assert len(c._tag_widgets) == 3
        assert c._hidden_tags == 0

    def test_max_tag_count(self):
        c = Cascader(
            options=OPTIONS,
            multiple=True,
            max_tag_count=2,
            value=[["zj", "hz", "xh"], ["zj", "nb", "hs"], ["js", "nj"]],
        )
        assert len(c._tag_widgets) == 2
        assert c._hidden_tags == 1
        assert c._more_text.text == "+1"

    def test_clear_visibility(self):
        c = Cascader(options=OPTIONS, value=["zj", "hz"], allow_clear=True)
        assert c._clear_icon.visible is False
        c._hovered = True
        c._sync_clear_visibility()
        assert c._clear_icon.visible is True
        c.allow_clear = False
        assert c._clear_icon.visible is False

    def test_clear_value(self):
        changes = []
        c = Cascader(options=OPTIONS, value=["zj", "hz"], on_change=lambda v, o: changes.append((v, o)))
        c._clear_value()
        assert c.value is None
        assert changes == [(None, [])]

    def test_layout_height(self):
        c = Cascader(options=OPTIONS, size="large")
        w, h = c.layout(BoxConstraints(0, 300, 0, 300))
        assert w == 300
        assert h == cascader_metrics(ComponentSize.LARGE)["height"]

    def test_status(self):
        c = Cascader(options=OPTIONS, status="error")
        assert c.status == ValidateStatus.ERROR

    def test_invalid_value_shape(self):
        with pytest.raises(ValueError):
            Cascader(options=OPTIONS, multiple=True, value=["zj"])
        with pytest.raises(ValueError):
            Cascader(options=OPTIONS, value=[["zj"]])


class TestCascaderPanel:
    def test_open_and_seed_path(self, headless_runner):
        c = Cascader(options=OPTIONS, value=["zj", "hz"])
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        panel = c._panel
        assert panel is not None and c._is_open
        # 已选路径自动展开三级（浙江 / 杭州 / 西湖）
        assert len(panel._columns) == 3

    def test_click_leaf_selects_and_closes(self, headless_runner):
        changes = []
        c = Cascader(options=OPTIONS, on_change=lambda v, o: changes.append((v, o)))
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        row = c._panel._column_rows[0][0]  # 浙江
        rx, ry = _center(row)
        runner.click(rx, ry)
        runner.pump_frame()
        # 浙江展开第二列
        assert len(c._panel._columns) == 2

        leaf_row = c._panel._column_rows[1][0]  # 杭州（有子级，再展开）
        lx, ly = _center(leaf_row)
        runner.click(lx, ly)
        runner.pump_frame()

        leaf = c._panel._column_rows[2][0]  # 西湖（叶子）
        cx, cy = _center(leaf)
        runner.click(cx, cy)
        runner.pump_frame()

        assert c.value == ["zj", "hz", "xh"]
        assert c._is_open is False
        assert changes and changes[-1][0] == ["zj", "hz", "xh"]

    def test_change_on_select(self):
        changes = []
        c = Cascader(options=OPTIONS, change_on_select=True, on_change=lambda v, o: changes.append(v))
        c._handle_option_click(c._options[0], [c._options[0]])
        assert c.value == ["zj"]
        assert changes == [["zj"]]

    def test_disabled_option(self):
        options = [
            {"value": "a", "label": "A", "disabled": True, "children": []},
            {"value": "b", "label": "B", "is_leaf": True},
        ]
        c = Cascader(options=options)
        c._handle_option_click(c._options[0], [c._options[0]])
        assert c.value is None
        c._handle_option_click(c._options[1], [c._options[1]])
        assert c.value == ["b"]

    def test_disabled_component_blocks_click(self, headless_runner):
        c = Cascader(options=OPTIONS, disabled=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        x, y = _center(c)
        runner.click(x, y)
        runner.pump_frame()
        assert c._is_open is False

    def test_outside_click_closes(self, headless_runner):
        c = Cascader(options=OPTIONS)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 790, 490)
        runner.pump_frame()
        assert c._is_open is False

    def test_escape_closes(self, headless_runner):
        c = Cascader(options=OPTIONS)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        runner.pump_frame()
        assert c._is_open is False

    def test_controlled_open(self, headless_runner):
        changes = []
        c = Cascader(options=OPTIONS, open=False, on_open_change=changes.append)
        window, runner = _make(headless_runner, c, x=20, y=20)
        x, y = _center(c)
        runner.click(x, y)
        runner.pump_frame()
        assert c._is_open is False
        assert changes == [True]
        c.open = True
        runner.pump_frame()
        assert c._is_open is True

    def test_placement_flip(self, headless_runner):
        c = Cascader(options=OPTIONS, placement="bottom")
        window, runner = _make(headless_runner, c, width=400, height=120, x=100, y=90)
        _open(c, runner)
        layer = window.overlay_host.layer_for(c._panel)
        assert layer.resolved_side.value == "top"

    def test_unmount_disposes(self, headless_runner):
        c = Cascader(options=OPTIONS)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        panel = c._panel
        c.parent.remove_child(c)
        runner.pump_frame()
        assert c._panel is None
        assert panel not in window.overlays


class TestCascaderMultiple:
    def test_toggle_leaf(self):
        changes = []
        c = Cascader(
            options=OPTIONS, multiple=True, on_change=lambda v, o: changes.append(v)
        )
        path = [c._options[0], c._options[0].children[0], c._options[0].children[0].children[0]]
        c._handle_option_click(path[-1], path)
        assert c.value == [["zj", "hz", "xh"]]
        c._handle_option_click(path[-1], path)
        assert c.value == []

    def test_multiple_keeps_panel_open(self):
        c = Cascader(options=OPTIONS, multiple=True)
        c._set_open(True)
        c._handle_option_click(c._options[1].children[0], [c._options[1], c._options[1].children[0]])
        assert c._is_open is True


class TestCascaderSearch:
    def test_search_filters_results(self, headless_runner):
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("海")
        runner.pump_frame()
        panel = c._panel
        assert len(panel._columns) == 1
        assert len(panel._column_rows[0]) == 1

    def test_no_match(self, headless_runner):
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("不存在的城市")
        runner.pump_frame()
        assert len(c._panel._column_rows[0]) == 1

    def test_custom_filter(self, headless_runner):
        c = Cascader(
            options=OPTIONS,
            show_search=True,
            filter_option=lambda query, option: option.value == query,
        )
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("nj")
        runner.pump_frame()
        assert len(c._panel._column_rows[0]) == 1

    def test_select_search_result(self):
        c = Cascader(options=OPTIONS, show_search=True)
        path = [c._options[0], c._options[0].children[0], c._options[0].children[0].children[0]]
        c._set_open(True)
        c._select_search_path(path)
        assert c.value == ["zj", "hz", "xh"]

    def test_search_results_are_mounted_and_clickable(self, headless_runner):
        """回归：搜索结果 ListView 曾未挂进面板 children，行能画出来却点不动。"""
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("海")
        runner.pump_frame()
        panel = c._panel
        assert panel._columns[0] in panel._children
        assert panel._children.count(panel._columns[0]) == 1

        row = panel._column_rows[0][0]
        runner.click(*_center(row))
        runner.pump_frame()
        assert c.value == ["zj", "nb", "hs"]
        assert c.open is False

    def test_search_result_hover_highlight(self, headless_runner):
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("海")
        runner.pump_frame()
        row = c._panel._column_rows[0][0]
        assert row.bg_color is None
        runner.move_mouse(*_center(row))
        assert row.bg_color is not None

    def test_search_keyboard_enter_selects(self, headless_runner):
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        search_input = c._panel._search_input
        runner.click(*_center(search_input))
        runner.type_text("海")
        runner.pump_frame()
        assert len(c._panel._column_rows[0]) == 1

        runner.press_key(13)  # Enter
        runner.pump_frame()
        assert c.value == ["zj", "nb", "hs"]
        assert c.open is False

    def test_search_result_click_toggles_in_multiple(self, headless_runner):
        c = Cascader(options=OPTIONS, multiple=True, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        c._handle_search_change("海")
        runner.pump_frame()
        runner.click(*_center(c._panel._column_rows[0][0]))
        runner.pump_frame()
        assert c.value == [["zj", "nb", "hs"]]
        assert c.open is True
        assert c._search_text == "海"

    def test_search_text_cleared_after_close(self, headless_runner):
        c = Cascader(options=OPTIONS, show_search=True)
        window, runner = _make(headless_runner, c, x=20, y=20)
        _open(c, runner)
        search_input = c._panel._search_input
        runner.click(*_center(search_input))
        runner.type_text("海")
        runner.pump_frame()
        assert search_input.value == "海"

        c._request_open(False)
        runner.pump_frame()
        c._request_open(True)
        runner.pump_frame()
        assert c._panel._search_input.value == ""
        assert c._panel._children == [c._panel._search_input, c._panel._columns[0]]


class TestCascaderLazyLoad:
    def test_sync_load(self):
        loaded = []

        def load_data(selected):
            loaded.append([opt.value for opt in selected])
            return [{"value": "child", "label": "子级", "is_leaf": True}]

        c = Cascader(
            options=[{"value": "root", "label": "根"}],
            load_data=load_data,
        )
        c._set_open(True)
        c._handle_option_click(c._options[0], [c._options[0]])
        assert loaded == [["root"]]
        assert c._options[0].children[0].label == "子级"
        assert c._loading_column is None

    def test_async_load(self):
        async def load_data(selected):
            return [{"value": "child", "label": "异步子级", "is_leaf": True}]

        c = Cascader(options=[{"value": "root", "label": "根"}], load_data=load_data)
        c._set_open(True)
        c._handle_option_click(c._options[0], [c._options[0]])
        assert c._options[0].children is not None
        assert c._options[0].children[0].label == "异步子级"

    def test_load_failure_allows_retry(self):
        attempts = []

        def load_data(selected):
            attempts.append(1)
            raise RuntimeError("boom")

        c = Cascader(options=[{"value": "root", "label": "根"}], load_data=load_data)
        c._set_open(True)
        c._handle_option_click(c._options[0], [c._options[0]])
        assert c._loading_column is None
        c._handle_option_click(c._options[0], [c._options[0]])
        assert len(attempts) == 2


class TestCascaderKeyboard:
    def _open_cascader(self, headless_runner):
        c = Cascader(options=OPTIONS)
        window, runner = _make(headless_runner, c, x=20, y=20)
        evt = _key_event(40)  # ArrowDown
        evt.target = c
        evt.current_target = c
        c._handle_key_down(evt)
        runner.pump_frame()
        return c, runner

    def test_arrow_down_opens(self, headless_runner):
        c, runner = self._open_cascader(headless_runner)
        assert c._is_open is True

    def test_navigation_and_enter(self, headless_runner):
        c, runner = self._open_cascader(headless_runner)
        panel = c._panel
        panel._focus_row = 0
        evt = _key_event(39)  # ArrowRight → 展开浙江
        evt.target = c
        evt.current_target = c
        c._handle_key_down(evt)
        runner.pump_frame()
        assert len(panel._columns) == 2

        evt = _key_event(13)  # Enter → 选中焦点行（杭州有子级 → 展开）
        evt.target = c
        evt.current_target = c
        c._handle_key_down(evt)
        runner.pump_frame()
        assert len(panel._columns) == 3

    def test_escape_key_closes(self, headless_runner):
        c, runner = self._open_cascader(headless_runner)
        evt = _key_event(27)
        evt.target = c
        evt.current_target = c
        c._handle_key_down(evt)
        runner.pump_frame()
        assert c._is_open is False
