"""Form.List / NamePath 测试。"""

import pytest

from lyncui.core import create_context, use_context
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import (
    Button,
    Column,
    Form,
    FormItem,
    FormList,
    FormListField,
    Input,
    Provider,
    Row,
    Text,
    Window,
)
from lyncui.ui.form._name_path import (
    delete_in,
    format_name_path,
    get_in,
    normalize_name_path,
    set_in,
)


def _mount(root):
    win = Window(title="t", width=600, height=600, child=root)
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _build_form(list_kwargs=None, form_kwargs=None):
    created = []

    def builder(fields, ops):
        created.clear()
        rows = []
        for field in fields:
            item = FormItem(
                name=field.name_path + ("name",),
                label=f"联系人{field.index + 1}",
                rules=[{"required": True, "message": "请输入姓名"}],
                child=Input(),
            )
            created.append(item)
            rows.append(
                Row(
                    children=[
                        item,
                        Button(
                            text=f"删除{field.index}",
                            on_click=lambda event, i=field.index: ops.remove(i),
                        ),
                    ],
                    spacing=8,
                )
            )
        return Column(children=rows, spacing=8)

    form_list = FormList(name="users", builder=builder, **(list_kwargs or {}))
    form = Form(children=[form_list], **(form_kwargs or {}))
    return form, form_list, created


class TestNamePath:
    def test_normalize(self):
        assert normalize_name_path("user") == ("user",)
        assert normalize_name_path(["users", 0, "name"]) == ("users", 0, "name")
        assert normalize_name_path(("a", "b")) == ("a", "b")

    def test_invalid(self):
        for value in ("", [], ["a", ""], ["a", True], ["a", 1.5], ["a", -1], 3):
            with pytest.raises(ValueError):
                normalize_name_path(value)

    def test_format(self):
        assert format_name_path("user") == "user"
        assert format_name_path(["users", 0, "name"]) == "users[0].name"
        assert format_name_path(["a", 1, "b", 2]) == "a[1].b[2]"

    def test_get_set_delete(self):
        data = {}
        set_in(data, ["users", 0, "name"], "张三")
        set_in(data, ["users", 1, "name"], "李四")
        assert data == {"users": [{"name": "张三"}, {"name": "李四"}]}
        assert get_in(data, ["users", 0, "name"]) == "张三"
        assert get_in(data, ["users", 5], None) is None
        delete_in(data, ["users", 0])
        assert data == {"users": [{"name": "李四"}]}

    def test_set_in_pads_list(self):
        data = {}
        set_in(data, ["list", 2], "x")
        assert data == {"list": [None, None, "x"]}


class TestFormNamePath:
    def test_str_path_unchanged(self):
        item = FormItem(name="username", child=Input())
        form = Form(initial_values={"username": "admin"}, children=[item])
        _, runner = _mount(form)
        try:
            assert item.name == "username"
            assert form.values == {"username": "admin"}
            assert form.get_field_value("username") == "admin"
        finally:
            runner.teardown()

    def test_tuple_path_values(self):
        item = FormItem(name=("user", "name"), child=Input())
        form = Form(initial_values={"user": {"name": "张三"}}, children=[item])
        _, runner = _mount(form)
        try:
            assert item.name == ("user", "name")
            assert form.values == {"user": {"name": "张三"}}
            assert form.get_field_value(("user", "name")) == "张三"
            form.set_field_value(("user", "name"), "李四")
            assert form.values["user"]["name"] == "李四"
        finally:
            runner.teardown()

    def test_list_index_path(self):
        item = FormItem(name=["users", 0, "name"], child=Input())
        form = Form(initial_values={"users": [{"name": "A"}]}, children=[item])
        _, runner = _mount(form)
        try:
            assert form.values == {"users": [{"name": "A"}]}
            form.set_field_value(("users", 0, "name"), "B")
            assert form.values["users"][0]["name"] == "B"
        finally:
            runner.teardown()

    def test_branch_read(self):
        items = [
            FormItem(name=("users", 0, "name"), child=Input()),
            FormItem(name=("users", 0, "age"), child=Input()),
            FormItem(name=("users", 1, "name"), child=Input()),
        ]
        form = Form(children=items)
        _, runner = _mount(form)
        try:
            items[0].control.value = "张三"
            items[1].control.value = "20"
            assert form.get_field_value(("users", 0)) == {"name": "张三", "age": "20"}
            users = form.get_field_value(("users",))
            assert users[0] == {"name": "张三", "age": "20"}
            assert users[1] == {"name": ""}
        finally:
            runner.teardown()

    def test_duplicate_and_conflict_paths(self):
        with pytest.raises(ValueError):
            form = Form(
                children=[
                    FormItem(name="users", child=Input()),
                    FormItem(name="users", child=Input()),
                ]
            )
            _, runner = _mount(form)
            runner.teardown()

        with pytest.raises(ValueError):
            form = Form(
                children=[
                    FormItem(name="users", child=Input()),
                    FormItem(name=("users", 0, "name"), child=Input()),
                ]
            )
            _, runner = _mount(form)
            runner.teardown()

    def test_unregistered_set_appears_in_values(self):
        form = Form(children=[FormItem(name="a", child=Input())])
        _, runner = _mount(form)
        try:
            form.set_field_value(("users", 0, "name"), "x")
            assert form.values["users"] == [{"name": "x"}]
        finally:
            runner.teardown()

    def test_error_key_format(self):
        item0 = FormItem(name=("users", 0, "name"), rules=[{"required": True}], child=Input())
        item1 = FormItem(name=("users", 1, "name"), rules=[{"required": True}], child=Input())
        item1_hint = FormItem(name=("users", 1, "email"), rules=[{"required": True}], child=Input())
        form = Form(children=[item0, item1, item1_hint])
        _, runner = _mount(form)
        try:
            errors = form.validate_fields()
            assert set(errors) == {"users[0].name", "users[1].name", "users[1].email"}
        finally:
            runner.teardown()

    def test_reset_prefix(self):
        item0 = FormItem(name=("users", 0, "name"), child=Input())
        item1 = FormItem(name=("users", 1, "name"), child=Input())
        form = Form(children=[item0, item1])
        _, runner = _mount(form)
        try:
            item0.control.value = "x"
            item1.control.value = "y"
            form.reset_fields(("users", 0))
            assert item0.value == ""
            assert item1.value == "y"
        finally:
            runner.teardown()

    def test_dependencies_nested(self):
        calls = []
        target = FormItem(
            name=("users", 0, "confirm"),
            dependencies=[("users", 0, "password")],
            rules=[lambda v: calls.append(v) or None],
            child=Input(),
        )
        source = FormItem(name=("users", 0, "password"), child=Input())
        form = Form(children=[source, target])
        _, runner = _mount(form)
        try:
            target._validated_once = True
            source.control.value = "abc"
            source._handle_control_change("abc")
            assert calls == ["abc"] or calls  # 依赖触发后重新校验
        finally:
            runner.teardown()


class TestFormListBasics:
    def test_initial_value(self):
        form, form_list, _ = _build_form(list_kwargs={"initial_value": [{"name": "A"}, {"name": "B"}]})
        _, runner = _mount(form)
        try:
            assert form.values == {"users": [{"name": "A"}, {"name": "B"}]}
            assert len(form_list._fields_view()) == 2
        finally:
            runner.teardown()

    def test_form_initial_values(self):
        form, _, _ = _build_form(form_kwargs={"initial_values": {"users": [{"name": "A"}]}})
        _, runner = _mount(form)
        try:
            assert form.values == {"users": [{"name": "A"}]}
        finally:
            runner.teardown()

    def test_empty_list_in_values(self):
        form, _, _ = _build_form()
        _, runner = _mount(form)
        try:
            assert form.values == {"users": []}
        finally:
            runner.teardown()

    def test_add_remove_move_clear(self):
        form, form_list, created = _build_form()
        _, runner = _mount(form)
        try:
            form_list.add({"name": "A"})
            form_list.add({"name": "B"})
            assert [e["name"] for e in form.values["users"]] == ["A", "B"]
            keys = [f.key for f in form_list._fields_view()]
            assert len(set(keys)) == 2

            form_list.move(0, 1)
            assert [e["name"] for e in form.values["users"]] == ["B", "A"]

            form_list.remove(0)
            assert [e["name"] for e in form.values["users"]] == ["A"]

            form_list.clear()
            assert form.values["users"] == []
        finally:
            runner.teardown()

    def test_remove_middle_keeps_values(self):
        form, form_list, _ = _build_form(
            list_kwargs={"initial_value": [{"name": "A"}, {"name": "B"}, {"name": "C"}]}
        )
        _, runner = _mount(form)
        try:
            form_list.remove(1)
            assert [e["name"] for e in form.values["users"]] == ["A", "C"]
            # 稳定 key：剩余行 key 保持
            keys = [f.key for f in form_list._fields_view()]
            assert keys == [0, 2]
        finally:
            runner.teardown()

    def test_index_out_of_range(self):
        form, form_list, _ = _build_form()
        _, runner = _mount(form)
        try:
            with pytest.raises(IndexError):
                form_list.remove(0)
            with pytest.raises(IndexError):
                form_list.move(0, 1)
        finally:
            runner.teardown()

    def test_builder_requires_component(self):
        form_list = FormList(name="x", builder=lambda fields, ops: "bad")
        form = Form(children=[form_list])
        with pytest.raises(TypeError):
            _, runner = _mount(form)
            runner.teardown()

    def test_fields_view_sequence(self):
        form, form_list, _ = _build_form(list_kwargs={"initial_value": [{"name": "A"}]})
        _, runner = _mount(form)
        try:
            fields = form_list._fields_view()
            assert isinstance(fields[0], FormListField)
            assert [f.index for f in fields] == [0]
            assert fields[0].name_path == ("users", 0)
        finally:
            runner.teardown()

    def test_entries_do_not_leak_after_remove(self):
        form, form_list, _ = _build_form(list_kwargs={"initial_value": [{"name": "A"}, {"name": "B"}]})
        _, runner = _mount(form)
        try:
            before = len(form._fields)
            form_list.remove(0)
            after = len(form._fields)
            assert after == before - 1
            assert ("users", 1, "name") not in form._fields
        finally:
            runner.teardown()


class TestFormListValidation:
    def test_list_required(self):
        form, form_list, _ = _build_form(list_kwargs={"rules": [{"min": 1, "message": "至少一行"}]})
        _, runner = _mount(form)
        try:
            errors = form.validate_fields()
            assert errors == {"users": "至少一行"}
            form_list.add({"name": "A"})
            assert form.validate_fields() == {}
        finally:
            runner.teardown()

    def test_list_max(self):
        form, form_list, _ = _build_form(list_kwargs={"rules": [{"max": 1, "message": "最多一行"}]})
        _, runner = _mount(form)
        try:
            form_list.add({"name": "A"})
            form_list.add({"name": "B"})
            assert form.validate_fields() == {"users": "最多一行"}
        finally:
            runner.teardown()

    def test_list_validator(self):
        form, _, _ = _build_form(
            list_kwargs={
                "rules": [
                    {
                        "validator": lambda value: None if all(row.get("name") for row in value) else "姓名不能为空"
                    }
                ]
            }
        )
        _, runner = _mount(form)
        try:
            form_list = form.children[0]
            form_list.add({})
            errors = form.validate_fields()
            assert errors["users"] == "姓名不能为空"
            assert errors["users[0].name"] == "请输入姓名"
        finally:
            runner.teardown()

    def test_submit_aggregates(self):
        failed = []
        form, form_list, created = _build_form(list_kwargs={"rules": [{"min": 2, "message": "至少两行"}]})
        form.on_finish_failed = lambda errors: failed.append(errors)
        _, runner = _mount(form)
        try:
            form_list.add({"name": ""})
            form.submit()
            assert set(failed[0]) == {"users", "users[0].name"}
        finally:
            runner.teardown()

    def test_validate_prefix(self):
        form, form_list, _ = _build_form(
            list_kwargs={"initial_value": [{"name": ""}, {"name": ""}]}
        )
        _, runner = _mount(form)
        try:
            errors = form.validate_fields(("users", 1))
            assert set(errors) == {"users[1].name"}
        finally:
            runner.teardown()

    def test_help_overrides_list_error(self):
        form, form_list, _ = _build_form(
            list_kwargs={"rules": [{"min": 1}], "help": "自定义列表错误"}
        )
        _, runner = _mount(form)
        try:
            form.validate_fields()
            assert form_list._error_text.text == "自定义列表错误"
            assert form_list._error_text.visible is True
        finally:
            runner.teardown()


class TestFormListReset:
    def test_reset_fields_restores_list(self):
        form, form_list, _ = _build_form(list_kwargs={"initial_value": [{"name": "A"}]})
        _, runner = _mount(form)
        try:
            form_list.add({"name": "B"})
            form.reset_fields()
            assert form.values == {"users": [{"name": "A"}]}
        finally:
            runner.teardown()

    def test_reset_to_initial(self):
        form, form_list, _ = _build_form(list_kwargs={"initial_value": [{"name": "A"}]})
        _, runner = _mount(form)
        try:
            form_list.clear()
            form_list.reset_to_initial()
            assert form.values == {"users": [{"name": "A"}]}
        finally:
            runner.teardown()


class TestFormListContext:
    def test_use_context_in_builder(self):
        token = create_context("default-ctx")
        seen = []

        def builder(fields, ops):
            seen.append(use_context(token))
            return Text(text="rows")

        form = Form(children=[FormList(name="items", builder=builder)])
        root = Provider(context=token, value="provided", child=lambda: form)
        _, runner = _mount(root)
        try:
            runner.pump_frame()
            assert "provided" in seen
        finally:
            runner.teardown()
