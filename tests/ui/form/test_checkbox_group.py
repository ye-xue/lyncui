from lyncui.ui import BoxConstraints, Checkbox, CheckboxGroup
from lyncui.ui.layouts import Column


class _FakeEvent:
    def stop_propagation(self):
        pass


def _click(component):
    component._pressed = True
    component._handle_mouse_up(_FakeEvent())


class TestCheckboxGroup:
    def test_default(self):
        g = CheckboxGroup()
        assert g.value == []
        assert g.check_all is False
        assert g.indeterminate is False

    def test_with_value(self):
        g = CheckboxGroup(value=["a", "b"])
        assert g.value == ["a", "b"]

    def test_is_column(self):
        assert isinstance(CheckboxGroup(), Column)

    def test_value_returns_copy(self):
        g = CheckboxGroup(value=["a"])
        v = g.value
        v.append("b")
        assert g.value == ["a"]

    def test_init_syncs_children(self):
        g = CheckboxGroup(
            value=["a"],
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        children = g._value_children()
        assert children[0].checked is True
        assert children[1].checked is False

    def test_change_value_syncs_children(self):
        c1 = Checkbox(text="A", value="a")
        c2 = Checkbox(text="B", value="b")
        g = CheckboxGroup(value=["a"], children=[c1, c2])
        g.value = ["b"]
        assert c1.checked is False
        assert c2.checked is True

    def test_value_none_normalizes_to_empty(self):
        g = CheckboxGroup(value=["a"], children=[Checkbox(text="A", value="a")])
        g.value = None
        assert g.value == []

    def test_programmatic_value_is_silent(self):
        calls = []
        g = CheckboxGroup(
            on_change=lambda v: calls.append(v),
            children=[Checkbox(text="A", value="a")],
        )
        g.value = ["a"]
        assert calls == []

    def test_on_change_not_fired_for_same_value(self):
        calls = []
        g = CheckboxGroup(
            value=["a"],
            on_change=lambda v: calls.append(v),
            children=[Checkbox(text="A", value="a")],
        )
        g.value = ["a"]
        assert calls == []

    def test_add_child_sync(self):
        g = CheckboxGroup(value=["a"])
        c = Checkbox(text="B", value="b")
        g.add_child(c)
        assert c.checked is False
        c2 = Checkbox(text="A", value="a")
        g.add_child(c2)
        assert c2.checked is True

    def test_insert_child_sync(self):
        g = CheckboxGroup(value=["a"])
        c = Checkbox(text="A", value="a")
        g.insert_child(0, c)
        assert c.checked is True

    def test_child_click_adds_value(self):
        c1 = Checkbox(text="A", value="a")
        c2 = Checkbox(text="B", value="b")
        g = CheckboxGroup(value=["a"], children=[c1, c2])
        _click(c2)
        assert g.value == ["a", "b"]
        assert c1.checked is True

    def test_child_click_removes_value(self):
        c1 = Checkbox(text="A", value="a")
        c2 = Checkbox(text="B", value="b")
        g = CheckboxGroup(value=["a", "b"], children=[c1, c2])
        _click(c1)
        assert g.value == ["b"]
        assert c1.checked is False

    def test_child_own_on_change_still_fires(self):
        values = []
        c1 = Checkbox(text="A", value="a", on_change=values.append)
        CheckboxGroup(children=[c1])
        _click(c1)
        assert values == [True]

    def test_child_click_triggers_group_on_change(self):
        calls = []
        c1 = Checkbox(text="A", value="a")
        CheckboxGroup(on_change=lambda v: calls.append(v), children=[c1])
        _click(c1)
        assert calls == [["a"]]

    def test_check_all_getter_setter(self):
        c1 = Checkbox(text="A", value="a")
        c2 = Checkbox(text="B", value="b")
        g = CheckboxGroup(children=[c1, c2])
        assert g.check_all is False
        g.check_all = True
        assert g.value == ["a", "b"]
        assert g.check_all is True
        g.check_all = False
        assert g.value == []
        assert g.check_all is False

    def test_check_all_with_no_children(self):
        g = CheckboxGroup()
        assert g.check_all is False
        g.check_all = True
        assert g.value == []

    def test_indeterminate(self):
        c1 = Checkbox(text="A", value="a")
        c2 = Checkbox(text="B", value="b")
        g = CheckboxGroup(children=[c1, c2])
        assert g.indeterminate is False
        g.value = ["a"]
        assert g.indeterminate is True
        g.value = ["a", "b"]
        assert g.indeterminate is False
        g.value = []
        assert g.indeterminate is False

    def test_layout(self):
        g = CheckboxGroup(
            value=["a"],
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        w, h = g.layout(BoxConstraints(0, 500, 0, 500))
        assert w > 0
        assert h > 0


class TestCheckboxGroupSelectAll:
    def test_no_select_all_by_default(self):
        g = CheckboxGroup(children=[Checkbox(text="A", value="a")])
        assert g.select_all_checkbox is None

    def test_select_all_inserted_first(self):
        g = CheckboxGroup(show_select_all=True, children=[Checkbox(text="A", value="a")])
        assert g.select_all_checkbox is not None
        assert g._children[0] is g.select_all_checkbox
        assert g.select_all_checkbox.text == "全选"

    def test_select_all_label_customizable(self):
        g = CheckboxGroup(show_select_all=True, select_all_label="全选所有")
        assert g.select_all_checkbox.text == "全选所有"

    def test_select_all_not_in_value_children(self):
        g = CheckboxGroup(
            show_select_all=True,
            children=[Checkbox(text="A", value="a"), Checkbox(text="B", value="b")],
        )
        value_children = g._value_children()
        assert len(value_children) == 2
        assert g.select_all_checkbox not in value_children

    def test_select_all_state_unchecked(self):
        g = CheckboxGroup(show_select_all=True, children=[Checkbox(text="A", value="a")])
        assert g.select_all_checkbox.checked is False and g.select_all_checkbox.indeterminate is False

    def test_select_all_state_checked(self):
        g = CheckboxGroup(
            value=["a"],
            show_select_all=True,
            children=[Checkbox(text="A", value="a")],
        )
        assert g.select_all_checkbox.checked is True and g.select_all_checkbox.indeterminate is False

    def test_select_all_state_indeterminate(self):
        g = CheckboxGroup(
            value=["a"],
            show_select_all=True,
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        assert g.select_all_checkbox.indeterminate is True and g.select_all_checkbox.checked is False

    def test_click_select_all_checks_all(self):
        g = CheckboxGroup(
            show_select_all=True,
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        sa = g.select_all_checkbox
        _click(sa)
        assert g.value == ["a", "b"]
        assert sa.checked is True and sa.indeterminate is False

    def test_click_select_all_when_indeterminate_checks_all(self):
        g = CheckboxGroup(
            value=["a"],
            show_select_all=True,
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        sa = g.select_all_checkbox
        _click(sa)
        assert g.value == ["a", "b"]
        assert sa.checked is True and sa.indeterminate is False

    def test_click_select_all_when_checked_clears(self):
        g = CheckboxGroup(
            value=["a", "b"],
            show_select_all=True,
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        sa = g.select_all_checkbox
        _click(sa)
        assert g.value == []
        assert sa.checked is False and sa.indeterminate is False

    def test_child_click_updates_select_all_state(self):
        g = CheckboxGroup(
            value=["a", "b"],
            show_select_all=True,
            children=[
                Checkbox(text="A", value="a"),
                Checkbox(text="B", value="b"),
            ],
        )
        _click(g._value_children()[0])
        assert g.value == ["b"]
        assert g.select_all_checkbox.indeterminate is True and g.select_all_checkbox.checked is False

    def test_select_all_click_triggers_group_on_change(self):
        calls = []
        g = CheckboxGroup(
            show_select_all=True,
            on_change=lambda v: calls.append(v),
            children=[Checkbox(text="A", value="a")],
        )
        _click(g.select_all_checkbox)
        assert calls == [["a"]]
