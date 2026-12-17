"""demo_form.py：单张 auto 标签表单覆盖全部公开输入组件并保持自动列宽一致。"""

from datetime import date, time

from examples.form.demo_form import create_demo_window
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import (
    Button,
    Calendar,
    Checkbox,
    CheckboxGroup,
    Form,
    FormItem,
    Input,
    InputNumber,
    Radio,
    RadioButton,
    RadioGroup,
    Rate,
    Segmented,
    Slider,
    Switch,
    Text,
    TimePanel,
    Transfer,
    Upload,
)


def _walk(component, cls, out):
    if isinstance(component, cls):
        out.append(component)
    # children 是只读副本：私有遍历到的容器不会把内部实现子组件暴露给外部。
    for child in component.children:
        _walk(child, cls, out)
    return out


def _mount(height=960, width=900):
    win = create_demo_window()
    runner = HeadlessRunner(win, width=width, height=height)
    runner.setup()
    win.event_loop.process_events()
    runner.pump_frame()
    return win, runner


def _pump(win, runner):
    runner.pump_frame()
    win.event_loop.process_events()
    runner.pump_frame()


def _click(win, runner, button):
    x, y = button.get_absolute_position()
    runner.click(int(x + button.width / 2), int(y + button.height / 2))
    _pump(win, runner)


def _label_column(item):
    """FormItem 根 Row 的首个子组件：标签列 Container（宽度 = 共享标签宽度）。"""
    return item._root.children[0]


def _result_text(win):
    texts = _walk(win, Text, [])
    return next(t.text for t in texts if any(k in str(t.text) for k in ("尚未", "提交成功", "校验失败", "已重置")))


def test_demo_form_uses_one_auto_label_form_for_all_inputs():
    win, runner = _mount()
    try:
        forms = _walk(win, Form, [])
        assert len(forms) == 1
        form = forms[0]
        assert form.label_width == "auto"
        items = _walk(form, FormItem, [])
        assert all(type(item._root).__name__ == "Row" for item in items)
        controls = [item.control for item in items]

        # 全量输入组件同时出现在同一张表单内（含 RadioButton、内联 Calendar / TimePanel、
        # RadioGroup 内的 Radio）；下拉/弹层型控件的浮层未打开时不参与树遍历。
        expected = [
            Input,
            InputNumber,
            Slider,
            Switch,
            Checkbox,
            CheckboxGroup,
            RadioButton,
            RadioGroup,
            Rate,
            Segmented,
            Transfer,
            Upload,
            Calendar,
            TimePanel,
        ]
        for cls in expected:
            assert _walk(form, cls, []), f"demo_form 缺少 {cls.__name__}"
        # 弹层型控件的触发器组件在表单内；Radio 作为 RadioGroup 的选项子项
        assert any(type(item.control).__name__ == "Select" for item in items)
        assert any(type(item.control).__name__ == "Cascader" for item in items)
        assert any(type(item.control).__name__ == "TreeSelect" for item in items)
        picker_types = [type(item.control).__name__ for item in items]
        assert picker_types.count("DatePicker") == 2  # 日期 + 日期时间
        assert "RangePicker" in picker_types and "TimePicker" in picker_types
        assert len(_walk(form, Radio, [])) >= 3
        assert len(items) >= 25
        assert len({item.name for item in items}) == len(items)
        assert len(controls) == len(items)

        # 自动列宽取最宽标签，全部控件的左缘严格一致，标签列宽度统一
        columns = [_label_column(item) for item in items]
        widths = {column.width for column in columns}
        assert len(widths) == 1
        auto_width = next(iter(widths))
        assert auto_width == int(form._resolve_auto_label_width())
        controls_x = {item._control.get_absolute_position()[0] for item in items}
        assert len(controls_x) == 1
        # 每个标签（必填星号 + 分隔 + 文本）完整落在自己的列内，不重叠相邻列
        for item, column in zip(items, columns):
            column_x = column.get_absolute_position()[0]
            required_w = (item._required_mark.width + 4) if item._required_mark.visible else 0.0
            assert required_w + item._label_text.width <= column.width
            if item._required_mark.visible:
                star_x = item._required_mark.get_absolute_position()[0]
                assert star_x >= column_x and star_x + item._required_mark.width <= column_x + column.width
            text_x = item._label_text.get_absolute_position()[0]
            assert text_x >= column_x and text_x + item._label_text.width <= column_x + column.width + 0.01

        # 控件都落在表单的横向范围内（表单自身带 padding，绝对坐标需加上表单位置）
        form_right = form.get_absolute_position()[0] + form.width
        assert all(control.get_absolute_position()[0] + control.width <= form_right + 1 for control in controls)
        assert all(control.height > 0 for control in controls)
        # Row 内的 Expanded 主体占满标签列之外的剩余宽度；控件左缘与主体一致
        for item in items:
            assert item._body.width == item._control.width
            assert item._control.offset_x == 0.0
            assert item._control.get_absolute_position()[0] == item._body.get_absolute_position()[0]
    finally:
        runner.teardown()
        win.unmount()


def test_demo_form_layout_buttons_switch_between_auto_fixed_and_top():
    win, runner = _mount(height=2600)
    try:
        form = _walk(win, Form, [])[0]
        items = _walk(form, FormItem, [])
        buttons = {b.text: b for b in _walk(win, Button, [])}
        auto_x = sorted({item._control.get_absolute_position()[0] for item in items})
        auto_w = _label_column(items[0]).width
        assert len(auto_x) == 1

        _click(win, runner, buttons["固定 96px"])
        assert form.label_width == 96.0
        assert {_label_column(item).width for item in items} == {96.0}
        assert len({item._control.get_absolute_position()[0] for item in items}) == 1
        assert len({item._label_text.width for item in items}) > 1  # 各标签形状不同
        fixed_xs = {item._control.get_absolute_position()[0] for item in items}
        assert fixed_xs == {132}

        _click(win, runner, buttons["顶部标签（None）"])
        assert form.label_width is None
        assert all(type(item._root).__name__ == "Column" for item in items)
        body_xs = {item._body.get_absolute_position()[0] for item in items}
        assert len(body_xs) == 1  # 顶部布局下控件左缘回到表单起点

        _click(win, runner, buttons["自动（auto）"])
        assert form.label_width == "auto"
        assert all(type(item._root).__name__ == "Row" for item in items)
        assert {_label_column(item).width for item in items} == {auto_w}
        assert {item._control.get_absolute_position()[0] for item in items} == set(auto_x)
    finally:
        runner.teardown()
        win.unmount()


def test_demo_form_submit_collects_values_and_validation_feedback():
    win, runner = _mount(height=2600)
    try:
        form = _walk(win, Form, [])[0]
        buttons = {b.text: b for b in _walk(win, Button, [])}
        # 默认只有用户名/角色有初值：提交被密码、确认密码与协议校验阻断，但其余字段值全部已收集
        _click(win, runner, buttons["提交"])
        assert "校验失败" in _result_text(win)
        values = form.values
        assert values["username"] == "admin"
        assert values["role"] == "admin"
        assert values["age"] == 18
        assert values["volume"] == 40.0
        assert values["notify"] is True
        assert values["agree"] is False
        assert values["hobbies"] == ["阅读"]
        assert values["gender"] == "female"
        assert values["city_button"] == "bj"
        assert values["score"] == 3.5
        assert values["view"] == "week"
        assert values["meeting"] == "2024-06-15 13:45:30"
        assert values["remind_at"] == "09:30:00"
        assert values["permissions"] == ["read"]
        assert values["attachments"] == []
        assert values["inline_date"] == date(2024, 6, 15)
        assert values["inline_time"] == time(13, 45, 0)
        assert len(values) == 25
        errors = form.validate_fields()
        assert errors is not None
        assert errors == {
            "password": "请输入密码",
            "confirm": "请再次输入密码",
            "agree": "请先勾选同意协议",
        }
        # 布尔勾选态绑定 checked：程序写值后校验通过并随 reset 恢复为初值
        form.set_field_value("agree", True)
        assert form.validate_fields("agree") == {}
        form.set_field_value("agree", False)
        # 校验错误的表单项仍然共享自动标签列宽
        items = _walk(form, FormItem, [])
        assert len({_label_column(item).width for item in items}) == 1
        assert len({item._control.get_absolute_position()[0] for item in items}) == 1

        _click(win, runner, buttons["重置"])
        assert _result_text(win) == "已重置"
        assert form.values["username"] == "admin"
        assert form.values["age"] == 18
        assert form.values["agree"] is False
    finally:
        runner.teardown()
        win.unmount()
