"""0.13 AntD 6 公共 API 面回归（C3）。

只断言已实现的能力：新签名可用、旧名明确失败、载荷契约不变。
完整旧 → 新映射见 ``docs/MIGRATION_0.13.md``。
"""

import pytest

import lyncui.ui as ui
import lyncui.ui.enums as enums
from lyncui.ui import (
    Button,
    Card,
    Collapse,
    CollapseItem,
    DatePicker,
    Drawer,
    Dropdown,
    Form,
    FormItem,
    Modal,
    Popover,
    Progress,
    Radio,
    RadioButton,
    RadioGroup,
    Select,
    TabItem,
    Table,
    Tabs,
    Text,
    TimePicker,
    Tooltip,
    Upload,
    UploadFile,
    Window,
    use_form,
)


class TestDropdownSurface:
    def test_child_menu_trigger(self):
        dd = Dropdown(
            child=Button(text="操作"),
            menu={"items": [{"label": "编辑", "key": "edit"}]},
            trigger=["click", "hover"],
        )
        assert [item.key for item in dd.menu] == ["edit"]
        assert dd.trigger == frozenset({enums.TriggerMode.CLICK, enums.TriggerMode.HOVER})

    def test_old_names_fail(self):
        with pytest.raises(ValueError):
            Dropdown(child=Button(text="x"), items=[{"label": "A", "key": "a"}])
        with pytest.raises(ValueError):
            Dropdown(child=Button(text="x"), trigger_mode="hover")

    def test_trigger_is_not_component(self):
        with pytest.raises((ValueError, TypeError)):
            Dropdown(child=Button(text="x"), trigger=Button(text="y"))


class TestFormSurface:
    def test_form_instance_and_label_width(self):
        instance = use_form()
        form = Form(form=instance, label_width=96)
        assert form.form is instance
        assert form.label_width == 96.0

    def test_form_item_label_width(self):
        item = FormItem(name="user", label="用户名", label_width=80)
        assert item.label_width == 80.0

    def test_old_names_fail(self):
        with pytest.raises(TypeError):
            Form(instance=use_form())
        with pytest.raises(TypeError):
            Form(label_col=6)
        with pytest.raises(ValueError):
            FormItem(name="x", label_col=6)

    def test_invalid_label_width_rejected(self):
        with pytest.raises(ValueError):
            Form(label_width=-1)
        with pytest.raises(TypeError):
            FormItem(name="x", label_width=True)


class TestTableSurface:
    def test_bordered_and_row_selection(self):
        table = Table(
            data_source=[],
            bordered=True,
            row_selection={
                "type": "checkbox",
                "selected_row_keys": ["1"],
                "on_change": lambda keys, rows: None,
            },
        )
        assert table.bordered is True
        assert table.row_selection is not None
        assert table.row_selection.controlled is True
        assert table.row_selection.type == "checkbox"

    def test_uncontrolled_selection(self):
        table = Table(
            data_source=[],
            row_selection={"type": "radio", "default_selected_row_keys": ["1"]},
        )
        assert table.row_selection.is_radio
        assert table.row_selection.controlled is False

    def test_old_names_fail(self):
        with pytest.raises((ValueError, TypeError)):
            Table(data_source=[], border=True)
        with pytest.raises((ValueError, TypeError)):
            Table(data_source=[], select_mode="row")
        with pytest.raises((ValueError, TypeError)):
            Table(data_source=[], on_select=lambda info: None)

    def test_cell_selection_mode_removed(self):
        with pytest.raises(ValueError):
            Table(data_source=[], row_selection={"type": "cell"})
        for name in ("TableSelectMode",):
            assert not hasattr(enums, name)
            assert not hasattr(ui, name)


class TestTabsSurface:
    def test_type_and_extra_content(self):
        edits = []
        tabs = Tabs(
            items=[TabItem(key="t1", label="标签1", children=Text("内容"))],
            type="editable-card",
            tab_bar_extra_content=Button(text="+"),
            on_edit=lambda key, action: edits.append((key, action)),
        )
        assert tabs.type == enums.TabType.EDITABLE_CARD
        assert tabs.tab_bar_extra_content is not None
        assert tabs.items[0].children is not None

    def test_old_names_fail(self):
        with pytest.raises(TypeError):
            TabItem(key="t1", label="标签", child=Text("x"))
        with pytest.raises(ValueError):
            Tabs(items=[], variant="card")
        with pytest.raises(ValueError):
            Tabs(items=[], extra=Button(text="x"))
        with pytest.raises(ValueError):
            Tabs(items=[], closable=True)
        with pytest.raises(ValueError):
            Tabs(items=[], on_close=lambda key: None)

    def test_item_closable_follows_type(self):
        item = TabItem(key="t1", label="标签", children=Text("x"))
        assert item.closable is None
        assert item.children is not None


class TestModalSurface:
    def test_component_options(self):
        modal = Modal(
            title="删除",
            content="确认删除？",
            ok_type="danger",
            confirm_loading=True,
            ok_button_props={"disabled": False},
            cancel_button_props={"loading": False},
            footer=None,
        )
        assert modal.ok_type == enums.ButtonColor.DANGER
        assert modal.confirm_loading is True
        assert modal.footer is None
        with pytest.raises(TypeError):
            Modal(width=400)

    def test_service_config_object(self, headless_runner):
        win = Window(title="api-surface", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        handle = win.modal.confirm(
            {
                "title": "提示",
                "content": "确认？",
                "ok_type": "danger",
                "ok_text": "删除",
                "owner": win,
            }
        )
        runner.pump_frame()
        assert handle.component.ok_type == enums.ButtonColor.DANGER
        assert handle.component.ok_text == "删除"
        handle.close()

        with pytest.raises(ValueError):
            win.modal.confirm("内容", not_a_config_key=True)


class TestSelectSurface:
    def test_nested_groups_and_option_render(self):
        select = Select(
            options=[
                {"label": "水果", "options": [{"label": "苹果", "value": "apple"}]},
                ui.SelectOptionGroup("蔬菜", [{"label": "青菜", "value": "greens"}]),
            ],
            option_render=lambda option, selected: None,
        )
        assert select.mode == enums.SelectMode.SINGLE
        assert select.option_render is not None

    def test_old_names_fail(self):
        with pytest.raises(TypeError):
            ui.SelectOption("苹果", group="水果")
        with pytest.raises(ValueError):
            Select(options=[], render_option=lambda option, selected: None)


class TestRadioSurface:
    def test_option_type_and_button_style(self):
        group = RadioGroup(options=["A", "B"], option_type="button", button_style="solid")
        assert group.option_type == enums.RadioOptionType.BUTTON
        assert group.button_style == enums.RadioButtonStyle.SOLID
        assert isinstance(group.children[0], Radio)
        assert isinstance(RadioButton(text="C"), Radio)

    def test_old_names_fail(self):
        with pytest.raises(TypeError):
            RadioGroup(options=["A"], variant="button")
        with pytest.raises(ValueError):
            Radio(text="A", variant="button")
        assert not hasattr(enums, "RadioVariant")


class TestCardAndCollapseSurface:
    def test_card_variant(self):
        assert Card(variant="borderless").variant == enums.CardVariant.BORDERLESS
        with pytest.raises(ValueError):
            Card(shadow=True)

    def test_collapse_item_children_extra_show_arrow(self):
        content = Text("内容")
        extra = Button(text="更多")
        item = CollapseItem(
            label="面板",
            key="p1",
            children=content,
            extra=extra,
            show_arrow=False,
        )
        assert item.children is content
        assert item.extra is extra
        assert item.show_arrow is False
        assert Collapse(items=[item]).items[0] is item
        with pytest.raises(TypeError):
            CollapseItem(label="面板", key="p1", child=content)


class TestButtonSurface:
    def test_new_types_variants_shape_danger(self):
        assert Button(type="dashed").type == enums.ButtonType.DASHED
        assert Button(type="link").type == enums.ButtonType.LINK
        assert Button(variant="dashed").variant == enums.ButtonVariant.DASHED
        assert Button(variant="link").variant == enums.ButtonVariant.LINK
        assert Button(shape="circle").shape == enums.ButtonShape.CIRCLE
        assert Button(danger=True).danger is True

    def test_danger_color_conflict(self):
        with pytest.raises(ValueError):
            Button(danger=True, color="primary")
        with pytest.raises(ValueError):
            Button(danger=True, color="#ff0000")


class TestPickerSurface:
    def test_allow_clear_defaults(self):
        assert DatePicker().allow_clear is True
        assert TimePicker().allow_clear is True
        assert DatePicker(show_time=True).allow_clear is True
        assert DatePicker(allow_clear=False).allow_clear is False

    def test_value_is_string(self):
        picker = DatePicker(value="2024-06-15")
        assert picker.value == "2024-06-15"

    def test_datetime_merged_into_datepicker(self):
        assert DatePicker(show_time=True).format == "YYYY-MM-DD HH:mm:ss"
        assert not hasattr(ui, "DateTimePicker")


class TestOverlayTriggerSurface:
    def test_multi_trigger(self):
        tip = Tooltip(title="提示", trigger=["hover", "click"], child=Button(text="x"))
        pop = Popover(title="标题", trigger=["hover", "focus"], child=Button(text="x"))
        assert tip.trigger == frozenset({enums.TriggerMode.HOVER, enums.TriggerMode.CLICK})
        assert pop.trigger == frozenset({enums.TriggerMode.HOVER, enums.TriggerMode.FOCUS})

    def test_invalid_trigger_fails(self):
        with pytest.raises(ValueError):
            Tooltip(title="提示", trigger="dblclick")
        with pytest.raises(ValueError):
            Tooltip(title="提示", trigger=[])


class TestNotificationServiceSurface:
    def test_severity_methods(self, headless_runner):
        win = Window(title="notification-api", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        for method in ("success", "info", "warning", "error"):
            assert callable(getattr(win.notification, method))

        item = win.notification.success("完成", "产物已写入", duration=0)
        runner.pump_frame()
        assert item.title == "完成"
        assert win.notification.destroy(item) is True


class TestUploadSurface:
    def test_file_list_accept_before_upload(self):
        upload = Upload(
            file_list=[UploadFile(name="a.png", path="C:/tmp/a.png", size=10)],
            accept=".png,image/*",
            before_upload=lambda file: file.size > 0,
            max_count=2,
            show_upload_list=False,
        )
        assert upload.accept == [".png", "image/*"]
        assert upload.file_list[0].name == "a.png"
        assert upload.before_upload is not None
        assert upload.max_count == 2
        assert upload.show_upload_list is False

    def test_old_names_fail(self):
        with pytest.raises((TypeError, ValueError)):
            Upload(files=[])
        with pytest.raises((TypeError, ValueError)):
            Upload(file_types=[".png"])


class TestProgressSurface:
    def test_dashboard_and_format(self):
        progress = Progress(percent=75, type="dashboard", format=lambda value: f"{value:.0f} 分")
        assert progress.type == enums.ProgressType.DASHBOARD
        assert progress.format is not None
        with pytest.raises(ValueError):
            Progress(format="75%")

    def test_dashboard_rejects_indeterminate(self):
        with pytest.raises(ValueError):
            Progress(type="dashboard", indeterminate=True)


class TestDrawerSurface:
    def test_size_closable_extra_footer(self):
        drawer = Drawer(
            title="设置",
            size="large",
            closable=False,
            extra=Button(text="保存"),
            footer=Text("页脚"),
        )
        assert drawer.size == "large"
        assert drawer.closable is False
        assert drawer.extra is not None
        assert drawer.footer is not None
        with pytest.raises(ValueError):
            Drawer(size="huge")

    def test_service_passes_size(self, headless_runner):
        win = Window(title="drawer-api", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        handle = win.drawer.open(child=Text("内容"), size=520)
        runner.pump_frame()
        assert handle.component.size == 520.0
        handle.close()
