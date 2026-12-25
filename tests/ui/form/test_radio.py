from lyncui.ui import BoxConstraints, Radio
from lyncui.ui.form.radio import RadioGroup


class TestRadioGroup:
    def test_default(self):
        rg = RadioGroup()
        assert rg.value is None

    def test_with_value(self):
        rg = RadioGroup(value="option1")
        assert rg.value == "option1"

    def test_is_column(self):
        rg = RadioGroup()
        from lyncui.ui.layouts import Column

        assert isinstance(rg, Column)

    def test_mutual_exclusion(self):
        rg = RadioGroup(
            value="a",
            children=[
                Radio(text="A", value="a"),
                Radio(text="B", value="b"),
            ],
        )
        children = rg.children
        assert children[0].checked is True
        assert children[1].checked is False

    def test_change_value_syncs_children(self):
        r1 = Radio(text="A", value="a")
        r2 = Radio(text="B", value="b")
        rg = RadioGroup(value="a", children=[r1, r2])
        rg.value = "b"
        assert r1.checked is False
        assert r2.checked is True

    def test_programmatic_value_is_silent(self):
        calls = []
        rg = RadioGroup(
            value="a",
            on_change=lambda v: calls.append(v),
            children=[Radio(text="A", value="a"), Radio(text="B", value="b")],
        )
        rg.value = "b"
        assert calls == []

    def test_add_child_sync(self):
        rg = RadioGroup(value="a")
        r = Radio(text="B", value="b")
        rg.add_child(r)
        assert r.checked is False
        r2 = Radio(text="A", value="a")
        rg.add_child(r2)
        assert r2.checked is True


class TestRadio:
    def test_default(self):
        r = Radio()
        assert r.text == ""
        assert r.checked is False
        assert r.enabled is True

    def test_with_label(self):
        r = Radio(text="选项A")
        assert r.text == "选项A"

    def test_with_value(self):
        r = Radio(text="选项", value="opt_a")
        assert r.value == "opt_a"

    def test_value_defaults_to_label(self):
        r = Radio(text="选项A")
        assert r.value == "选项A"

    def test_checked(self):
        r = Radio(checked=True)
        assert r.checked is True

    def test_disabled(self):
        r = Radio(disabled=True)
        assert r.enabled is False

    def test_custom_font_size(self):
        r = Radio(font_size=14)
        assert r.effective_font_size == 14

    def test_effective_font_size_default(self):
        from lyncui.theme import theme_manager
        r = Radio()
        assert r.effective_font_size == theme_manager.current_theme.font_size_base

    def test_effective_dot_size_default(self):
        from lyncui.ui._metrics import radio_metrics
        from lyncui.ui.enums import ComponentSize

        r = Radio()
        assert r.effective_dot_size == radio_metrics(ComponentSize.MEDIUM)["dot_size"]

    def test_effective_color_default(self):
        r = Radio()
        from lyncui.theme import theme_manager

        assert r.effective_color == theme_manager.current_theme.primary

    def test_effective_font_size_cascade_from_group(self):
        rg = RadioGroup(
            font_size=20,
            children=[
                Radio(text="A", value="a"),
            ],
        )
        child = rg.children[0]
        assert child.effective_font_size == 20

    def test_effective_dot_size_cascade_from_group(self):
        rg = RadioGroup(
            dot_size=24,
            children=[
                Radio(text="A", value="a"),
            ],
        )
        child = rg.children[0]
        assert child.effective_dot_size == 24

    def test_effective_color_cascade_from_group(self):
        from lyncui.theme import theme_manager

        rg = RadioGroup(
            color=theme_manager.current_theme.success,
            children=[
                Radio(text="A", value="a"),
            ],
        )
        child = rg.children[0]
        assert child.effective_color == theme_manager.current_theme.success

    def test_child_override_beats_group_cascade(self):
        rg = RadioGroup(
            font_size=20,
            dot_size=24,
            children=[
                Radio(text="A", value="a", font_size=14, dot_size=16),
            ],
        )
        child = rg.children[0]
        assert child.effective_font_size == 14
        assert child.effective_dot_size == 16

    def test_layout(self):
        r = Radio(text="选项")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = r.layout(constraints)
        assert w > 0
        assert h > 0

    def test_in_radio_group_click_selects(self):
        r1 = Radio(text="A", value="a")
        r2 = Radio(text="B", value="b")
        RadioGroup(value="a", children=[r1, r2])

        # simulate mouse up to select r2
        class _FakeEvent:
            def stop_propagation(self):
                pass

        evt = _FakeEvent()
        r2._pressed = True
        r2._handle_mouse_up(evt)
        assert r1.checked is False
        assert r2.checked is True
