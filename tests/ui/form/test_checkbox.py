from lyncui.ui import BoxConstraints, Checkbox


class TestCheckbox:
    def test_default(self):
        c = Checkbox()
        assert c.checked is False
        assert c.indeterminate is False
        assert c.text == ""
        assert c.enabled is True

    def test_with_text(self):
        c = Checkbox(text="同意")
        assert c.text == "同意"

    def test_with_value(self):
        c = Checkbox(text="选项", value="opt_a")
        assert c.value == "opt_a"

    def test_value_defaults_to_text(self):
        c = Checkbox(text="选项A")
        assert c.value == "选项A"

    def test_checked(self):
        c = Checkbox(checked=True)
        assert c.checked is True

    def test_indeterminate(self):
        c = Checkbox(indeterminate=True)
        assert c.indeterminate is True

    def test_checked_and_indeterminate_are_independent(self):
        """R05：两个布尔值独立保留，程序写 checked 不抹掉 indeterminate。"""
        c = Checkbox(checked=True, indeterminate=True)
        assert c.checked is True
        assert c.indeterminate is True
        c.checked = False
        assert c.indeterminate is True
        c.checked = True
        assert c.indeterminate is True

    def test_disabled(self):
        c = Checkbox(disabled=True)
        assert c.enabled is False

    def test_custom_box_size(self):
        c = Checkbox(box_size=20)
        assert c.box_size == 20

    def test_custom_font_size(self):
        c = Checkbox(font_size=14)
        assert c.font_size == 14

    def test_layout(self):
        c = Checkbox(text="选项")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w > 0
        assert h > 0

    def test_click_clears_indeterminate(self):
        c = Checkbox(indeterminate=True)
        c._toggle()
        assert c.checked is True
        assert c.indeterminate is False

    def test_programmatic_checked_does_not_notify(self):
        changes = []
        c = Checkbox(checked=False, on_change=changes.append)
        c.checked = True
        assert changes == []
