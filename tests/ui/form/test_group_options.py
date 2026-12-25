"""CheckboxGroup / RadioGroup options 与 Radio.Button 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import CheckboxGroup, Radio, RadioButton, RadioGroup, Window
from lyncui.ui.enums import RadioButtonStyle, RadioOptionType


def _mount(root, width=520, height=260):
    win = Window(title="t", width=width, height=height, children=[root])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestCheckboxGroupOptions:
    def test_string_options(self):
        group = CheckboxGroup(value=["b"], options=["a", "b", "c"])
        values = [child.value for child in group._children if hasattr(child, "value")]
        assert values == ["a", "b", "c"]
        assert group.value == ["b"]

    def test_dict_options(self):
        group = CheckboxGroup(
            options=[
                {"label": "A", "value": "a", "checked": True},
                {"label": "B", "value": "b", "disabled": True},
            ]
        )
        assert [child.text for child in group._children] == ["A", "B"]
        assert group.value == ["a"]
        assert group._children[1].disabled is True

    def test_options_with_children(self):
        group = CheckboxGroup(
            options=["a"],
            children=[Radio(text="x", value="x")],
        )
        assert len(group._children) == 2

    def test_invalid_option_key(self):
        try:
            CheckboxGroup(options=[{"label": "A", "bogus": 1}])
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 options 键应抛 ValueError")


class TestRadioGroupOptions:
    def test_string_options(self):
        group = RadioGroup(value="b", options=["a", "b", "c"])
        assert [child.value for child in group._children] == ["a", "b", "c"]
        assert group.value == "b"
        assert group._children[1].checked is True

    def test_dict_options_and_button(self):
        group = RadioGroup(
            options=[
                {"label": "A", "value": "a"},
                {"label": "B", "value": "b", "button": True},
                {"label": "C", "value": "c", "disabled": True},
            ]
        )
        assert group.option_type is RadioOptionType.DEFAULT
        assert isinstance(group._children[1], RadioButton)
        assert group._children[2].disabled is True

    def test_group_option_type_cascade(self):
        group = RadioGroup(options=["a", "b"], option_type="button", button_style="solid")
        assert group.option_type is RadioOptionType.BUTTON
        assert group.button_style is RadioButtonStyle.SOLID
        group.option_type = "default"
        assert group.option_type is RadioOptionType.DEFAULT
        try:
            group.option_type = "nonsense"
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 option_type 应抛 ValueError")


class TestRadioButton:
    def test_defaults_to_button_render(self):
        radio = RadioButton(text="按钮", value="btn")
        assert radio._effective_button() is True
        assert radio.effective_button_style() is RadioButtonStyle.OUTLINE
        assert radio.value == "btn"

    def test_outline_and_solid_style(self):
        outline = RadioGroup(value="a", children=[RadioButton(text="A", value="a")])
        solid = RadioGroup(
            value="a", button_style="solid", children=[RadioButton(text="A", value="a")]
        )
        assert outline._children[0].effective_button_style() is RadioButtonStyle.OUTLINE
        assert solid._children[0].effective_button_style() is RadioButtonStyle.SOLID

    def test_plain_radio_promoted_by_group(self):
        plain = Radio(text="A", value="a")
        RadioGroup(value="a", option_type="button", children=[plain])
        assert plain._effective_button() is True

    def test_layout_and_render(self):
        group = RadioGroup(value="a", children=[RadioButton(text="A", value="a"), RadioButton(text="B", value="b")])
        _, runner = _mount(group)
        try:
            ctx = runner.pump_frame()
            assert "A" in ctx.texts() and "B" in ctx.texts()
            assert group._children[0].width > 0
        finally:
            runner.teardown()

    def test_click_selects(self):
        group = RadioGroup(value="a", children=[RadioButton(text="A", value="a"), RadioButton(text="B", value="b")])
        _, runner = _mount(group)
        try:
            button = group._children[1]
            x, y = button.get_absolute_position()
            runner.click(int(x + button.width / 2), int(y + button.height / 2))
            assert group.value == "b"
            assert button.checked is True
        finally:
            runner.teardown()
