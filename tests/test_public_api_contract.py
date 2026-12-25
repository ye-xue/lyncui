"""0.11.0 目标公共 API 契约测试（A01）

覆盖本次 Ant Design 语义迁移后的公共面：
- 导出名单与旧入口删除
- 公共枚举取值
- 组件构造参数、默认值、可写属性与方法
- 回调可替换性
- 旧参数名明确失败（不允许静默忽略）

只覆盖实际支持的子集，不把「未实现」的能力写成契约。
"""

import pytest

import lyncui
import lyncui.ui as ui
import lyncui.ui.enums as enums


class TestRenamedExports:
    """B10：组件重命名与导出名单"""

    def test_new_component_names_available(self):
        for name in ("Empty", "Table", "Modal", "ModalMask", "Spin"):
            assert hasattr(ui, name), f"lyncui.ui 缺少 {name}"
            assert name in ui.__all__, f"{name} 不在 lyncui.ui.__all__"

    def test_old_component_names_removed(self):
        for name in ("EmptyState", "VirtualTable", "Dialog", "Spinner", "Loading"):
            assert not hasattr(ui, name), f"旧入口 {name} 不应存在"
            assert name not in ui.__all__, f"旧入口 {name} 不应在 __all__"

    def test_old_enum_aliases_removed(self):
        for name in ("DividerDirection", "DialogType", "DrawerDirection", "StepsDirection"):
            assert not hasattr(enums, name), f"旧枚举别名 {name} 不应存在"
            assert not hasattr(ui, name), f"旧枚举别名 {name} 不应从 ui 导出"

    def test_modal_and_mask_are_distinct(self):
        assert ui.Modal is not ui.ModalMask
        assert ui.Modal.__module__.endswith("feedback.dialog")
        assert ui.ModalMask.__module__.endswith("feedback.modal")

    def test_top_level_switch_is_form_switch(self):
        """顶层 Switch 与 lyncui.ui.Switch 一致；控制流 Switch 单独导入。"""
        from lyncui.ui.control_flow import Switch as ControlFlowSwitch

        assert lyncui.Switch is ui.Switch
        assert ControlFlowSwitch is not lyncui.Switch
        assert "Switch" in lyncui.__all__


class TestEnumContract:
    """B02 / B08 / G10：公共枚举取值"""

    def test_component_size_three_tiers(self):
        assert enums.ComponentSize.SMALL.value == "small"
        assert enums.ComponentSize.MEDIUM.value == "medium"
        assert enums.ComponentSize.LARGE.value == "large"
        assert not hasattr(enums.ComponentSize, "DEFAULT")

    def test_notification_position_camel_case(self):
        assert enums.NotificationPosition.TOP.value == "top"
        assert enums.NotificationPosition.TOP_RIGHT.value == "topRight"
        assert enums.NotificationPosition.TOP_LEFT.value == "topLeft"
        assert enums.NotificationPosition.BOTTOM.value == "bottom"
        assert enums.NotificationPosition.BOTTOM_RIGHT.value == "bottomRight"
        assert enums.NotificationPosition.BOTTOM_LEFT.value == "bottomLeft"

    def test_menu_and_trigger_limited_members(self):
        # 0.20 起按 antd 语义恢复 VERTICAL（子菜单右侧浮层，不内联撑高）
        assert {m.value for m in enums.MenuMode} == {"horizontal", "vertical", "inline"}
        assert {m.value for m in enums.TriggerMode} == {"click", "hover", "focus"}

    def test_sort_order_values(self):
        assert enums.SortOrder.ASCEND.value == "ascend"
        assert enums.SortOrder.DESCEND.value == "descend"

    def test_domain_enums_do_not_share_component_type(self):
        for domain in (
            enums.ButtonType,
            enums.TextType,
            enums.AlertType,
            enums.ProgressType,
            enums.MessageType,
            enums.NotificationType,
            enums.ModalType,
        ):
            assert domain is not enums.ComponentType


class TestCommonComponentContract:
    """B01 / B03 / B04 / B07：所有组件共享的公共契约"""

    def test_disabled_default_and_enabled_read_only(self):
        btn = ui.Button(text="x")
        assert btn.disabled is False
        assert btn.enabled is True
        btn.disabled = True
        assert btn.enabled is False
        with pytest.raises(AttributeError):
            btn.enabled = False  # type: ignore[misc]

    def test_medium_is_default_size(self):
        from lyncui.ui import ComponentSize

        assert ui.Button(text="x").size == ComponentSize.MEDIUM
        assert ui.Input().size == ComponentSize.MEDIUM
        assert ui.Switch().size == ComponentSize.MEDIUM
        assert ui.Pagination().size == ComponentSize.MEDIUM

    def test_unknown_property_raises(self):
        with pytest.raises(ValueError):
            ui.Button(text="x", not_a_real_option=True)

    def test_callback_replaceable_modal(self):
        cb1 = lambda *a: None  # noqa: E731
        cb2 = lambda *a: None  # noqa: E731
        modal = ui.Modal(on_ok=cb1, on_cancel=cb1, after_open_change=cb1)
        assert modal.on_ok is cb1
        assert modal.on_cancel is cb1
        assert modal.after_open_change is cb1
        modal.on_ok = cb2
        modal.on_cancel = None
        modal.after_open_change = cb2
        assert modal.on_ok is cb2
        assert modal.on_cancel is None
        assert modal.after_open_change is cb2

    def test_callback_replaceable_input_and_tree(self):
        cb1 = lambda *a: None  # noqa: E731
        cb2 = lambda *a: None  # noqa: E731
        inp = ui.Input(on_change=cb1, on_press_enter=cb1, on_clear=cb1)
        assert inp.on_change is cb1
        assert inp.on_press_enter is cb1
        assert inp.on_clear is cb1
        inp.on_change = cb2
        inp.on_press_enter = None
        inp.on_clear = cb2
        assert inp.on_change is cb2
        assert inp.on_press_enter is None
        assert inp.on_clear is cb2

        tree = ui.Tree(tree_data=[ui.TreeNode(title="A", key="a")], on_select=cb1, on_expand=cb1)
        assert tree.on_select is cb1
        assert tree.on_expand is cb1
        tree.on_select = cb2
        tree.on_expand = None
        assert tree.on_select is cb2
        assert tree.on_expand is None

    def test_callback_replaceable_overlay_callbacks(self):
        cb1 = lambda *a: None  # noqa: E731
        cb2 = lambda *a: None  # noqa: E731

        mask = ui.ModalMask(on_mask_click=cb1, after_open_change=cb1)
        mask.on_mask_click = cb2
        mask.after_open_change = None
        assert mask.on_mask_click is cb2
        assert mask.after_open_change is None

        drawer = ui.Drawer(on_close=cb1, after_open_change=cb1)
        drawer.on_close = cb2
        drawer.after_open_change = cb2
        assert drawer.on_close is cb2
        assert drawer.after_open_change is cb2

        popover = ui.Popover(on_open_change=cb1)
        popover.on_open_change = cb2
        assert popover.on_open_change is cb2

        alert = ui.Alert(on_close=cb1)
        alert.on_close = None
        assert alert.on_close is None


class TestFormComponentContract:
    """C01–C15：表单与日期时间组件"""

    def test_input_contract(self):
        inp = ui.Input()
        assert inp.type == enums.InputType.TEXT
        assert inp.variant == enums.InputVariant.OUTLINED
        assert inp.read_only is False
        assert inp.allow_clear is False
        assert inp.show_count is False
        assert inp.max_length is None
        assert inp.auto_size is False

        inp.variant = "borderless"
        assert inp.variant == enums.InputVariant.BORDERLESS
        inp.type = "password"
        assert inp.type == enums.InputType.PASSWORD

    def test_input_auto_size_normalization(self):
        assert ui.Input(auto_size=True).auto_size is True
        assert ui.Input(auto_size={"min_rows": 2, "max_rows": 5}).auto_size == {"min_rows": 2, "max_rows": 5}
        with pytest.raises(ValueError):
            ui.Input(auto_size={"min_rows": 3, "max_rows": 1})
        with pytest.raises(ValueError):
            ui.Input(auto_size={"bogus": 1})

    def test_checkbox_and_group(self):
        cb = ui.Checkbox(text="同意", checked=True, indeterminate=True)
        assert cb.text == "同意"
        assert cb.checked is True
        assert cb.indeterminate is True
        # value 未显式传入时沿用文本（既有数据绑定语义）
        assert cb.value == "同意"
        assert ui.Checkbox(value=0).value == 0
        assert ui.CheckboxGroup(value=["a"]).value == ["a"]

    def test_radio_falsey_value_preserved(self):
        assert ui.Radio(text="零", value=0).value == 0
        assert ui.Radio(text="空", value="").value == ""
        # 仅 None 回退到 text（C05）
        assert ui.Radio(text="无值").value == "无值"

    def test_switch_children_text(self):
        sw = ui.Switch(checked=True, text="开关", checked_children="开", un_checked_children="关")
        assert sw.checked is True
        assert sw.text == "开关"
        assert sw.checked_children == "开"
        assert sw.un_checked_children == "关"

    def test_slider_bounds_and_validation(self):
        sl = ui.Slider(min=1, max=9, step=2)
        assert (sl.min, sl.max, sl.step) == (1, 9, 2)
        with pytest.raises(ValueError):
            ui.Slider(min=5, max=1)
        with pytest.raises(ValueError):
            ui.Slider(step=0)

    def test_select_dict_options_and_search_toggle(self):
        sel = ui.Select(options=[{"label": "A", "value": 1, "disabled": True}, {"label": "B", "value": 2}])
        assert [opt.value for opt in sel.options] == [1, 2]
        assert sel.options[0].disabled is True
        assert sel.show_search is False
        sel.show_search = True
        assert sel.show_search is True

    def test_rate_contract(self):
        rate = ui.Rate(count=3, character="A", read_only=True)
        assert rate.count == 3
        assert rate.character == "A"
        rate.read_only = False
        assert rate.read_only is False

    def test_transfer_contract(self):
        transfer = ui.Transfer(
            data_source=[ui.TransferItem(key="a", title="A")],
            target_keys=["a"],
        )
        assert transfer.data_source[0].key == "a"
        assert transfer.target_keys == ["a"]

    def test_calendar_panel_callback(self):
        import inspect

        params = inspect.signature(ui.Calendar.__init__).parameters
        assert "on_panel_change" in params
        assert "on_change" in params


class TestDisplayComponentContract:
    """D01–D15：展示组件"""

    def test_button_type_variant_shape_color(self):
        btn = ui.Button(text="x", type="primary")
        assert btn.type == enums.ButtonType.PRIMARY
        assert btn.effective_variant == enums.ButtonVariant.SOLID
        assert ui.Button(text="x", type="text").effective_variant == enums.ButtonVariant.TEXT
        assert ui.Button(text="x").effective_variant == enums.ButtonVariant.OUTLINED
        assert ui.Button(text="x", variant="filled").variant == enums.ButtonVariant.FILLED
        assert ui.Button(text="x", shape="round").shape == enums.ButtonShape.ROUND
        assert ui.Button(text="x", color="danger").color == enums.ButtonColor.DANGER

    def test_tag_color_variant(self):
        tag = ui.Tag(text="x")
        assert tag.color is None
        assert tag.variant == enums.TagVariant.FILLED
        assert ui.Tag(text="x", color="success", variant="solid").color == enums.ButtonColor.SUCCESS

    def test_text_defaults_and_types(self):
        txt = ui.Text(text="x")
        assert txt.type is None
        assert txt.strong is False
        assert ui.Text(text="x", type="danger").type == enums.TextType.DANGER
        assert ui.Text(text="x", strong=True).strong is True

    def test_divider_orientation_title_variant(self):
        div = ui.Divider(title="标题", orientation="vertical", variant="dashed")
        assert div.title == "标题"
        assert div.orientation == enums.DividerOrientation.VERTICAL
        assert div.variant == enums.DividerVariant.DASHED

    def test_divider_antd_props(self):
        div = ui.Divider(title="标题", size="small", title_placement="start", plain=True, variant="dotted")
        assert div.size == enums.ComponentSize.SMALL
        assert div.title_placement == enums.DividerTitlePlacement.START
        assert div.plain is True
        assert div.variant == enums.DividerVariant.DOTTED

    def test_empty_content_contract(self):
        empty = ui.Empty(description="暂无", details="次级", image=None)
        assert empty.description == "暂无"
        assert empty.details == "次级"
        assert empty.image is None
        empty.description = "改了"
        empty.details = "新说明"
        assert empty.description == "改了"
        assert empty.details == "新说明"
        empty.details = None
        assert empty.details is None

    def test_progress_percent_semantics(self):
        assert ui.Progress().percent == 0
        assert ui.Progress().show_info is True
        assert ui.Progress(percent=150).percent == 100
        assert ui.Progress(percent=-5).percent == 0
        with pytest.raises(ValueError):
            ui.Progress(percent=10, type="circle", indeterminate=True)

    def test_badge_count_and_overflow(self):
        badge = ui.Badge(count=120, overflow_count=99)
        assert badge.count == 120
        assert badge.overflow_count == 99

    def test_avatar_shape_and_size(self):
        avatar = ui.Avatar(text="用户")
        assert avatar.shape == enums.AvatarShape.CIRCLE
        assert avatar.size is None
        assert ui.Avatar(text="x", shape="square", size="large").size == enums.ComponentSize.LARGE

    def test_collapse_keys_contract(self):
        items = [ui.CollapseItem(label="A", key="a"), ui.CollapseItem(label="B", key="b")]
        collapse = ui.Collapse(items=items, active_key=["a"])
        assert collapse.active_key == ["a"]
        assert collapse.items[0].label == "A"
        with pytest.raises(ValueError):
            ui.Collapse(items=items, active_key=["missing"])
        with pytest.raises(ValueError):
            ui.Collapse(items=items, accordion=True, active_key=["a", "b"])

    def test_tree_keys_contract(self):
        nodes = [ui.TreeNode(title="A", key="a"), ui.TreeNode(title="B", key="b")]
        tree = ui.Tree(tree_data=nodes, selected_keys=["a"], expanded_keys=["a", "b"])
        assert tree.selected_keys == ["a"]
        assert tree.expanded_keys == ["a", "b"]
        with pytest.raises(ValueError):
            ui.Tree(tree_data=nodes, selected_keys=["a", "b"])
        with pytest.raises(ValueError):
            ui.Tree(tree_data=nodes, selected_keys=["missing"])

    def test_carousel_contract(self):
        carousel = ui.Carousel(children=[ui.Text(text="1"), ui.Text(text="2")])
        assert carousel.arrows is False
        assert carousel.dots is True
        assert carousel.interval == 3.0
        carousel.go_to(1)
        assert carousel.current_index == 1

    def test_icon_unified_size(self):
        icon = ui.Icon(text="★")
        assert icon.size == 16
        icon.size = 24
        assert icon.size == 24


class TestNavigationContract:
    """E01–E08：导航与选择模型"""

    def test_menu_contract(self):
        items = [ui.MenuItem(key="a", label="A"), ui.MenuItem(key="b", label="B")]
        menu = ui.Menu(items=items, selected_keys=["a"], open_keys=["a"], inline_collapsed=True)
        assert menu.selected_keys == ["a"]
        assert menu.open_keys == ["a"]
        assert menu.inline_collapsed is True
        with pytest.raises(ValueError):
            ui.Menu(items=items, selected_keys=["a", "b"])
        with pytest.raises(ValueError):
            ui.Menu(items=items, selected_keys=["missing"])

    def test_tabs_active_key_and_validation(self):
        items = [ui.TabItem(key="a", label="A"), ui.TabItem(key="b", label="B")]
        tabs = ui.Tabs(items=items)
        assert tabs.active_key == "a"
        assert ui.Tabs(items=items, active_key="b").active_key == "b"
        with pytest.raises(ValueError):
            ui.Tabs(items=items, active_key="missing")
        with pytest.raises(ValueError):
            ui.Tabs(items=[ui.TabItem(key="a", label="A"), ui.TabItem(key="a", label="B")])

    def test_breadcrumb_item_title_and_click(self):
        cb = lambda *a: None  # noqa: E731
        bc = ui.Breadcrumb(items=[ui.BreadcrumbItem(title="首页", path="/")], separator=">", on_click=cb)
        assert bc.items[0].title == "首页"
        assert bc.separator == ">"
        assert bc.on_click is cb

    def test_steps_orientation_and_content(self):
        steps = ui.Steps(items=[ui.StepItem(title="一", content="说明", icon="★")], current=0, orientation="vertical")
        assert steps.orientation == enums.StepsOrientation.VERTICAL
        assert steps.items[0].content == "说明"
        assert steps.items[0].icon == "★"

    def test_pagination_contract(self):
        calls = []

        def show_total(total, page_range):
            return f"{total}/{page_range}"

        pagination = ui.Pagination(total=100, page_size=10, current=3, show_total=show_total, on_change=lambda *a: calls.append(a))
        assert pagination.show_total is show_total
        assert pagination.current == 3
        assert calls == []

    def test_splitter_panel_min_max(self):
        splitter = ui.Splitter(
            children=[
                ui.SplitterPanel(child=ui.Text(text="左"), min=60, max=200),
                ui.SplitterPanel(child=ui.Text(text="右")),
            ]
        )
        assert splitter.children[0].min == 60
        assert splitter.children[0].max == 200


class TestTableContract:
    """F01–F08：Table / TableColumn"""

    def test_table_data_and_identity(self):
        table = ui.Table(data_source=[{"key": "r1", "name": "A"}])
        assert table.data_source == [{"key": "r1", "name": "A"}]
        assert table.row_key == "key"
        assert table.on_change is None

    def test_column_data_index_and_key(self):
        col = ui.TableColumn(data_index="score", title="分数")
        assert col.data_index == "score"
        assert col.key == "score"
        assert col.sorter is False
        assert col.resizable is True
        assert ui.TableColumn(data_index="score", title="S", key="s").key == "s"

    def test_removed_parameters(self):
        with pytest.raises(TypeError):
            ui.Table(records=[])  # type: ignore[call-arg]
        with pytest.raises(TypeError):
            ui.Table(frozen_row_count=3)  # type: ignore[call-arg]
        with pytest.raises(TypeError):
            ui.TableColumn(data_index="a", title="A", sortable=True)  # type: ignore[call-arg]
        with pytest.raises(TypeError):
            ui.TableColumn(data_index="a", title="A", resizeable=True)  # type: ignore[call-arg]

    def test_scrolling_methods(self):
        table = ui.Table()
        assert hasattr(table, "scroll_to_row")
        assert not hasattr(table, "scroll_to_cell")

    def test_sorter_comparator_and_data_index(self):
        records = [
            {"key": "r1", "s": 3},
            {"key": "r2", "s": 1},
            {"key": "r3", "s": 2},
        ]
        cols = [ui.TableColumn(data_index="s", title="S", key="score", sorter=True)]
        table = ui.Table(columns=cols, data_source=records)
        table._toggle_sort("score")
        # 排序只生成显示映射，不改写 data_source
        assert [r["key"] for r in table.data_source] == ["r1", "r2", "r3"]
        assert [table._get_row_data(i)["key"] for i in range(3)] == ["r2", "r3", "r1"]

    def test_table_on_change_payload(self):
        calls = []
        records = [{"key": "r1", "s": 2}, {"key": "r2", "s": 1}]
        cols = [ui.TableColumn(data_index="s", title="S", key="score", sorter=True)]
        table = ui.Table(columns=cols, data_source=records, on_change=lambda *a: calls.append(a))
        table._toggle_sort("score")
        sorter, extra = calls[-1]
        assert sorter == {"column_key": "score", "field": "s", "order": "ascend"}
        assert extra == {"action": "sort"}
        # 三态取消仍通知
        table._toggle_sort("score")
        table._toggle_sort("score")
        assert calls[-1][0] is None
        assert calls[-1][1] == {"action": "sort"}


class TestOverlayComponentContract:
    """G01–G10：浮层与反馈组件"""

    def test_modal_defaults(self):
        modal = ui.Modal()
        assert modal.open is False
        assert modal.mask_closable is False
        assert modal.keyboard is True
        assert modal.closable is True
        assert modal.panel_width is None

    def test_modal_mask_defaults_and_open_true(self):
        mask = ui.ModalMask(open=True)
        assert mask.mask_closable is False
        assert mask.visible is True

    def test_drawer_defaults(self):
        drawer = ui.Drawer()
        assert drawer.open is False
        assert drawer.mask is True
        assert drawer.mask_closable is True
        assert drawer.placement == enums.DrawerPlacement.RIGHT

    def test_tooltip_defaults(self):
        tooltip = ui.Tooltip(title="提示")
        assert tooltip.title == "提示"
        assert tooltip.placement == enums.OverlaySide.TOP
        assert tooltip.mouse_enter_delay == 0.1
        assert tooltip.open is False

    def test_popover_defaults(self):
        popover = ui.Popover(title="标题", content="内容")
        assert popover.placement == enums.OverlaySide.TOP
        assert popover.trigger == frozenset({enums.TriggerMode.HOVER})

    def test_alert_defaults(self):
        alert = ui.Alert(title="标题")
        assert alert.type == enums.AlertType.INFO
        assert alert.show_icon is False

    def test_spin_defaults_and_hidden(self):
        spin = ui.Spin()
        assert spin.spinning is True
        assert spin.visible is True
        spin2 = ui.Spin(spinning=False)
        assert spin2.visible is False
        spin2.spinning = True
        assert spin2.visible is True


class TestServiceContract:
    """G11–G14：窗口服务命名与返回协议"""

    def test_window_services_names(self, headless_runner):
        from lyncui.platform.headless import HeadlessRunner
        from lyncui.ui import Window

        win = Window(title="T", width=200, height=100)
        HeadlessRunner(win).setup()
        try:
            assert type(win.message).__name__ == "MessageService"
            assert type(win.notification).__name__ == "NotificationService"
            assert type(win.modal).__name__ == "ModalService"
            assert type(win.modal_mask).__name__ == "ModalMaskService"
            assert type(win.drawer).__name__ == "DrawerService"
            assert not hasattr(win, "dialog")

            for name in ("destroy", "open", "success", "info", "warning", "error"):
                assert callable(getattr(win.message, name))
            assert not hasattr(win.message, "show")
            assert not hasattr(win.message, "close")

            for name in ("confirm", "info", "success", "warning", "error", "create"):
                assert callable(getattr(win.modal, name))
            assert not hasattr(win.modal, "alert")
            assert callable(win.modal_mask.show)

            assert callable(win.notification.open)
            assert callable(win.notification.destroy)
            assert not hasattr(win.notification, "notify")
            assert not hasattr(win.notification, "close")
        finally:
            win.close()


class TestOldParameterRejection:
    """B07 / 各批次：旧参数名必须明确报错，不允许静默忽略"""

    @pytest.mark.parametrize(
        "factory",
        [
            lambda: ui.Button(text="x", only_text=True),
            lambda: ui.Tag(text="x", type="success"),
            lambda: ui.Input(input_type="password"),
            lambda: ui.Input(clearable=True),
            lambda: ui.Progress(value=50),
            lambda: ui.Divider(direction="vertical"),
            lambda: ui.Drawer(direction="left"),
            lambda: ui.Tooltip(position="top"),
            lambda: ui.Modal(close_on_click_mask=True),
            lambda: ui.Empty(icon="x"),
            lambda: ui.Switch(active_text="开"),
            lambda: ui.Pagination(on_change_page=1),
        ],
    )
    def test_old_keyword_raises_value_error(self, factory):
        with pytest.raises((TypeError, ValueError)):
            factory()
