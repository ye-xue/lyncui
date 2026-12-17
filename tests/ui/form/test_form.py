"""Form / FormItem / FormInstance 测试。"""

import time

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    DatePicker,
    Form,
    FormItem,
    Input,
    Select,
    ValidateStatus,
    Window,
    use_form,
)


def _mount(root):
    win = Window(title="t", width=520, height=420, child=root)
    runner = HeadlessRunner(win)
    runner.setup()
    return win, runner


def _pump_until(win, predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        win.event_loop.process_events()
        if predicate():
            return True
        time.sleep(0.01)
    return False


class TestFormValues:
    def test_initial_values_and_live_values(self):
        item = FormItem(name="username", label="用户名", child=Input())
        form = Form(initial_values={"username": "admin"}, children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert form.values == {"username": "admin"}
            item.control.value = "guest"
            # 程序化赋值不触发 on_change，但读取实时值
            assert form.values == {"username": "guest"}
            assert form.get_field_value("username") == "guest"
        finally:
            runner.teardown()

    def test_control_change_updates_values_and_on_values_change(self):
        changes = []
        item = FormItem(name="username", child=Input())
        form = Form(
            on_values_change=lambda changed, values: changes.append((changed, values)),
            children=[item],
        )
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            item.control.value = "abc"
            item.control.on_change("abc")
            assert changes == [({"username": "abc"}, {"username": "abc"})]
        finally:
            runner.teardown()

    def test_initial_value_captured_from_control(self):
        item = FormItem(name="age", child=Input(value="18"))
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            form.set_field_value("age", "20")
            form.reset_fields()
            assert item.value == "18"
        finally:
            runner.teardown()


class TestFormValidation:
    def test_required_and_pattern(self):
        name_item = FormItem(
            name="username",
            label="用户名",
            rules=[
                {"required": True, "message": "请输入用户名"},
                {"pattern": r"^[a-zA-Z]{3,}$", "message": "用户名须为 3 位以上字母"},
            ],
            child=Input(),
        )
        form = Form(children=[name_item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            errors = form.validate_fields()
            assert errors == {"username": "请输入用户名"}
            assert name_item.control.status == ValidateStatus.ERROR
            assert name_item.error_message == "请输入用户名"

            form.set_field_value("username", "ab")
            assert form.validate_fields() == {"username": "用户名须为 3 位以上字母"}

            form.set_field_value("username", "abc")
            assert form.validate_fields() == {}
            assert name_item.control.status is None
            assert name_item.error_message is None
        finally:
            runner.teardown()

    def test_validator_and_type_rules(self):
        async_ok = FormItem(name="email", rules=[{"type": "email", "message": "邮箱格式错误"}], child=Input())
        fail_item = FormItem(
            name="age",
            rules=[{"validator": lambda value: None if value != "0" else "年龄不能为 0"}],
            child=Input(),
        )
        form = Form(children=[async_ok, fail_item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            form.set_field_value("email", "not-an-email")
            assert form.validate_fields("email") == {"email": "邮箱格式错误"}
            form.set_field_value("email", "a@b.com")
            assert form.validate_fields("email") == {}

            form.set_field_value("age", "0")
            assert form.validate_fields("age") == {"age": "年龄不能为 0"}
        finally:
            runner.teardown()

    def test_required_derived_mark_and_custom_help(self):
        item = FormItem(name="f", label="字段", rules=[{"required": True}], help="固定帮助", child=Input())
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            ctx = runner.pump_frame()
            assert "*" in ctx.texts()
            assert "固定帮助" in ctx.texts()
            assert item.required is True
        finally:
            runner.teardown()

    def test_validate_status_override_sets_control_status(self):
        item = FormItem(name="f", label="字段", validate_status="warning", child=Input())
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert item.control.status == ValidateStatus.WARNING
            item.validate_status = None
            assert item.control.status is None
        finally:
            runner.teardown()

    def test_validate_on_change(self):
        item = FormItem(
            name="code",
            rules=[{"required": True, "message": "必填"}],
            validate_on_change=True,
            child=Input(),
        )
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            item.control.on_change("")
            assert item.control.status == ValidateStatus.ERROR
            item.control.value = "x"
            item.control.on_change("x")
            assert item.control.status is None
        finally:
            runner.teardown()

    def test_async_validator(self):
        async def check(value):
            return None if value == "ok" else "异步校验失败"

        item = FormItem(name="code", rules=[{"validator": check}], child=Input())
        form = Form(children=[item])
        win, runner = _mount(form)
        try:
            runner.pump_frame()
            results = []
            form.set_field_value("code", "bad")
            assert form.validate_fields(on_complete=results.append) is None
            assert _pump_until(win, lambda: bool(results))
            assert results == [{"code": "异步校验失败"}]
            assert item.control.status == ValidateStatus.ERROR

            results.clear()
            form.set_field_value("code", "ok")
            form.validate_fields(on_complete=results.append)
            assert _pump_until(win, lambda: bool(results))
            assert results == [{}]
            assert item.control.status is None
        finally:
            runner.teardown()

    def test_submit_callbacks(self):
        item = FormItem(name="username", rules=[{"required": True, "message": "必填"}], child=Input())
        finished = []
        failed = []
        form = Form(
            on_finish=finished.append,
            on_finish_failed=failed.append,
            children=[item],
        )
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            form.submit()
            assert failed == [{"username": "必填"}]
            assert finished == []

            form.set_field_value("username", "admin")
            form.submit()
            assert finished == [{"username": "admin"}]
        finally:
            runner.teardown()


class TestFormItemLinkage:
    def test_dependencies_revalidate(self):
        password = FormItem(name="password", rules=[{"required": True, "message": "请输入密码"}], child=Input())
        confirm = FormItem(
            name="confirm",
            dependencies=["password"],
            rules=[{"validator": lambda value: "两次密码不一致" if value != password.value else None}],
            child=Input(),
        )
        form = Form(children=[password, confirm])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            form.set_field_value("password", "123")
            form.set_field_value("confirm", "456")
            assert form.validate_fields("confirm") == {"confirm": "两次密码不一致"}

            # 依赖字段变化后重新校验（已校验过的项）
            form.set_field_value("password", "456")
            confirm.control.on_change("456")
            assert form.validate_fields("confirm") == {}
        finally:
            runner.teardown()

    def test_should_update_predicate(self):
        calls = []

        def predicate(values):
            calls.append(values)
            return values.get("trigger") == "go"

        target = FormItem(name="target", should_update=predicate, child=Input())
        trigger = FormItem(name="trigger", child=Input())
        form = Form(children=[trigger, target])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            trigger.control.value = "stop"
            trigger.control.on_change("stop")
            assert calls[-1] == {"trigger": "stop", "target": ""}
            trigger.control.value = "go"
            trigger.control.on_change("go")
            assert calls[-1] == {"trigger": "go", "target": ""}
        finally:
            runner.teardown()


class TestFormInstance:
    def test_use_form_delegates(self):
        instance = use_form()
        item = FormItem(name="username", rules=[{"required": True, "message": "必填"}], child=Input())
        form = Form(form=instance, initial_values={"username": "admin"}, children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert instance.is_attached
            assert instance.values == {"username": "admin"}
            assert instance.validate_fields() == {}
            instance.set_field_value("username", "")
            assert instance.validate_fields() == {"username": "必填"}
            instance.reset_fields()
            assert instance.values == {"username": "admin"}
        finally:
            runner.teardown()
        assert not instance.is_attached


class TestControlStatus:
    def test_input_status_accepts_string(self):
        inp = Input()
        inp.status = "error"
        assert inp.status == ValidateStatus.ERROR
        inp.status = "warning"
        assert inp.status == ValidateStatus.WARNING
        inp.status = None
        assert inp.status is None

    def test_select_and_datepicker_status(self):
        sel = Select(options=[{"label": "A", "value": "a"}])
        sel.status = "error"
        assert sel.status == ValidateStatus.ERROR

        picker = DatePicker()
        picker.status = "warning"
        assert picker.status == ValidateStatus.WARNING
        assert picker._trigger_input.status == ValidateStatus.WARNING

    def test_invalid_status_rejected(self):
        inp = Input()
        try:
            inp.status = "nonsense"
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 status 应抛 ValueError")


class TestFormLayout:
    def test_form_form_instance_param(self):
        instance = use_form()
        form = Form(form=instance, children=[FormItem(name="a", child=Input())])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert form.form is instance
            assert instance.is_attached
        finally:
            runner.teardown()

    def test_old_form_params_removed(self):
        for kwargs in ({"instance": use_form()},):
            try:
                Form(**kwargs)
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"旧参数 {sorted(kwargs)} 应报错")

    def test_label_width_property(self):
        item = FormItem(name="a", label="A", label_width=80)
        assert item.label_width == 80.0

    def test_invalid_label_width_rejected(self):
        for value in (-1, True, "96"):
            try:
                FormItem(name="a", label="A", label_width=value)
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"非法 label_width {value!r} 应报错")

    def test_horizontal_label_width_layout(self):
        item = FormItem(name="a", label="标签", label_width=80, child=Input())
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            root = item._root
            label_box = root._children[0]
            body_wrapper = root._children[1]
            body = item._body
            assert abs(label_box.width - 80) < 0.5
            assert body_wrapper.offset_x >= label_box.width - 0.5
            assert body.width == body_wrapper.width
            assert root.width > 80
        finally:
            runner.teardown()

    def test_form_level_label_width_inherited(self):
        item = FormItem(name="a", label="标签", child=Input())
        form = Form(label_width=100, children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert abs(item._root._children[0].width - 100) < 0.5
        finally:
            runner.teardown()

    def test_item_label_width_overrides_form(self):
        item = FormItem(name="a", label="标签", label_width=60, child=Input())
        form = Form(label_width=100, children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            assert abs(item._root._children[0].width - 60) < 0.5
        finally:
            runner.teardown()

    def test_default_vertical_layout(self):
        item = FormItem(name="a", label="标签", child=Input())
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            runner.pump_frame()
            root = item._root
            # 默认结构：label 在上、控件在下，控件占满整行
            assert item._body.width == root.width
            assert item._body.offset_y > 0
        finally:
            runner.teardown()

    def test_label_colon_help_extra_and_label_height(self):
        """antd FormItem：label 追加冒号；label 高度 controlHeight；help/extra 14/tertiary。"""
        item = FormItem(name="a", label="标签", help="帮助", extra="说明", child=Input())
        item.layout(BoxConstraints(0, 300, 0, 300))
        theme = theme_manager.current_theme
        assert item._label_text.text == "标签:"
        assert item._help_text.font_size == 14
        assert item._extra_text.font_size == 14
        assert item._help_text.effective_color == theme.text_tertiary
        assert item._extra_text.effective_color == theme.text_tertiary
        label_box = item._root._children[0]
        assert label_box.height == theme.height_default

    def test_unlabeled_item_has_no_colon(self):
        item = FormItem(name="a", child=Input())
        assert item._label_text.text == ""


class TestFormAutoLabelWidth:
    """``label_width="auto"``：共享最宽标签宽度（含星号/冒号/间距），控件左缘对齐。"""

    @staticmethod
    def _mount(root, width=640, height=480):
        win = Window(title="auto-label", width=width, height=height, child=root)
        runner = HeadlessRunner(win)
        runner.setup()
        win.event_loop.process_events()
        runner.pump_frame()
        return win, runner

    @staticmethod
    def _pump(win, runner):
        win.event_loop.process_events()
        runner.pump_frame()

    @staticmethod
    def _label_box(item):
        """标签列容器：横向根 Row 的首个子组件（宽度 = 共享标签宽度）；纵向根为上方 Container。"""
        return item._root._children[0]

    @staticmethod
    def _control_x(item):
        return item._control.get_absolute_position()[0]

    def test_auto_mode_accepted_and_normalized(self):
        form = Form(label_width="auto", children=[FormItem(name="a", label="A", child=Input())])
        assert form.label_width == "auto"
        item = FormItem(name="b", label="标签", label_width=" Auto ", child=Input())
        assert item.label_width == "auto"

        form.label_width = 120
        assert form.label_width == 120.0
        form.label_width = None
        assert form.label_width is None

    def test_invalid_label_width_rejected(self):
        for value in ("fixed", "aut", "", "*", object()):
            try:
                Form(label_width=value)  # type: ignore[arg-type]
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"非法 Form.label_width {value!r} 应报错")
        for value in ("100", "flex", float("nan"), float("-inf"), float("inf"), -0.01):
            try:
                FormItem(name="a", label="A", label_width=value)  # type: ignore[arg-type]
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"非法 FormItem.label_width {value!r} 应报错")

    def test_shared_width_is_widest_label_and_controls_align(self):
        short = FormItem(name="short", label="用户名", required=True, child=Input())
        long = FormItem(name="long", label="电子邮箱地址", child=Input())
        tail = FormItem(name="tail", label="备注", child=Input())
        form = Form(label_width="auto", children=[short, long, tail])
        win, runner = self._mount(form)
        try:
            roots = [item._root for item in (short, long, tail)]
            assert all(type(root).__name__ == "Row" for root in roots)
            columns = [self._label_box(item) for item in (short, long, tail)]
            widths = [column.width for column in columns]
            assert len(set(widths)) == 1
            # 最宽标签（91px 文本 + 冒号）+ 1px 取整余量：固定列宽足以显示整段标签文本
            assert widths[0] >= long._label_text.width
            assert widths[0] >= short._required_mark.width + 4 + short._label_text.width
            assert widths[0] >= 92
            assert widths[0] < 120  # 不是整行宽度，也不是硬编码的大列宽
            # 最宽的是「电子邮箱地址」而非第一项：所有控件左缘相同，且标签右缘对齐
            xs = [self._control_x(item) for item in (short, long, tail)]
            assert xs[0] == xs[1] == xs[2] > widths[0]
            short_label_x, _ = short._label_text.get_absolute_position()
            long_label_x, _ = long._label_text.get_absolute_position()
            assert abs((short_label_x + short._label_text.width) - (long_label_x + long._label_text.width)) <= 0.5
            # 必填星号在标签文本左侧且不重叠，长标签从列左缘开始
            star_x, _ = short._required_mark.get_absolute_position()
            assert star_x < short_label_x
            assert long_label_x - columns[1].get_absolute_position()[0] <= 1.0
            # 控件占满列宽减去列宽与间距
            assert short._control.width == form.width - xs[0]
        finally:
            runner.teardown()
            win.unmount()

    def test_required_mark_and_colon_count_toward_width(self):
        required_short = FormItem(name="a", label="姓名", required=True, child=Input())
        plain = FormItem(name="b", label="说明", child=Input())
        form = Form(label_width="auto", children=[required_short, plain])
        win, runner = self._mount(form)
        try:
            column_w = self._label_box(required_short).width
            star_x, _ = required_short._required_mark.get_absolute_position()
            text_x, _ = required_short._label_text.get_absolute_position()
            left = self._label_box(required_short).get_absolute_position()[0]
            assert star_x >= left
            assert text_x >= star_x + required_short._required_mark.width
            # 去掉必填后列宽收缩（此时最长的是不带星号的「姓名:」或「说明:」，不再为星号留位）
            required_short.required = False
            self._pump(win, runner)
            assert self._label_box(required_short).width < column_w
            assert self._label_box(plain).width == self._label_box(required_short).width
        finally:
            runner.teardown()
            win.unmount()

    def test_widest_item_anywhere_in_form_drives_width(self):
        first = FormItem(name="a", label="姓名", child=Input())
        middle = FormItem(name="b", label="身份证件号码", child=Input())
        win, runner = self._mount(Form(label_width="auto", children=[first, middle]))
        try:
            assert self._label_box(first).width >= middle._label_text.width
            assert self._control_x(first) == self._control_x(middle)
        finally:
            runner.teardown()
            win.unmount()

    def test_dynamic_label_change_recalculates_shared_width(self):
        a = FormItem(name="a", label="用户名", required=True, child=Input())
        b = FormItem(name="b", label="备注", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            original = self._label_box(b).width
            b.label = "电子邮箱地址"
            self._pump(win, runner)
            grown = self._label_box(b).width
            assert grown > original
            assert self._label_box(a).width == grown
            assert self._control_x(a) == self._control_x(b)
            b.label = "短"
            self._pump(win, runner)
            shrunk = self._label_box(a).width
            assert shrunk == original
            assert self._label_box(b).width == shrunk
            assert self._control_x(a) == self._control_x(b)
        finally:
            runner.teardown()
            win.unmount()

    def test_reactive_label_updates_auto_width(self):
        from tiny_gui import create_signal

        label, set_label = create_signal("短")
        a = FormItem(name="a", label=label, child=Input())
        b = FormItem(name="b", label="中等标签", child=Input())
        win, runner = self._mount(Form(label_width="auto", children=[a, b]))
        try:
            small = self._label_box(a).width
            set_label("这是一段很长的响应式标签")
            self._pump(win, runner)
            large = self._label_box(a).width
            assert large > small
            assert self._label_box(b).width == large
            assert self._control_x(a) == self._control_x(b)
            set_label("短")
            self._pump(win, runner)
            assert self._label_box(a).width == small
        finally:
            runner.teardown()
            win.unmount()

    def test_required_toggle_and_required_mark_switch(self):
        a = FormItem(name="a", label="确认", child=Input())
        b = FormItem(name="b", label="备注", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            base = self._label_box(a).width
            a.required = True
            self._pump(win, runner)
            with_mark = self._label_box(a).width
            assert with_mark > base
            assert self._label_box(b).width == with_mark
            assert self._control_x(a) == self._control_x(b)
            # 全局关闭星号：星号占位消失，宽度回到无星号水平
            form.required_mark = False
            self._pump(win, runner)
            assert not a._required_mark.visible
            assert self._label_box(a).width == base
        finally:
            runner.teardown()
            win.unmount()

    def test_item_fixed_width_overrides_and_does_not_shrink_auto_column(self):
        auto_a = FormItem(name="a", label="短名", child=Input())
        auto_b = FormItem(name="b", label="普通标签", child=Input())
        form = Form(label_width="auto", children=[auto_a, auto_b])
        win, runner = self._mount(form)
        try:
            auto_w = self._label_box(auto_a).width
            # 固定覆盖项显式指定 60：宽度为 60，且不参与共享列的「最宽」计算
            pinned = FormItem(name="c", label="固定覆盖的标签", label_width=60, child=Input())
            form.add_child(pinned)
            self._pump(win, runner)
            assert self._label_box(pinned).width == 60
            assert self._label_box(auto_b).width == auto_w
            assert self._control_x(auto_a) == self._control_x(auto_b)
            assert self._control_x(pinned) != self._control_x(auto_a)
            # 固定覆盖切回 auto 后立即参与共享计算
            pinned.label_width = "auto"
            self._pump(win, runner)
            shared = self._label_box(auto_a).width
            assert shared >= pinned._label_text.width
            assert self._label_box(pinned).width == shared
            assert self._control_x(auto_a) == self._control_x(pinned)
            # 切回继承（None）：仍跟随表单 auto
            pinned.label_width = None
            self._pump(win, runner)
            assert self._label_box(pinned).width == shared
        finally:
            runner.teardown()
            win.unmount()

    def test_standalone_item_auto_uses_its_own_widest_label(self):
        item = FormItem(name="a", label="独立自动", required=True, label_width="auto", child=Input())
        win, runner = self._mount(item, width=500, height=300)
        try:
            assert type(item._root).__name__ == "Row"
            box = self._label_box(item)
            assert box.width >= item._required_mark.width + 4 + item._label_text.width
            assert item._control.width == item.width - box.width - 12
            item.label = "长一点的独立标签"
            self._pump(win, runner)
            assert self._label_box(item).width >= item._label_text.width
        finally:
            runner.teardown()
            win.unmount()

    def test_item_auto_without_form_auto_uses_own_label(self):
        own = FormItem(name="a", label="本项自动宽度", label_width="auto", child=Input())
        inherited = FormItem(name="b", label="继承固定", child=Input())
        form = Form(label_width=120, children=[own, inherited])
        win, runner = self._mount(form)
        try:
            assert self._label_box(own).width >= own._label_text.width
            assert self._label_box(own).width < 120
            assert self._label_box(inherited).width == 120
        finally:
            runner.teardown()
            win.unmount()

    def test_unlabeled_item_in_auto_form_has_no_label_column(self):
        labeled = FormItem(name="a", label="标签", child=Input())
        form = Form(label_width="auto", children=[labeled])
        win, runner = self._mount(form)
        try:
            # 初始固定宽度会保存共享签名，动态加入以覆盖自适应路径
            unlabeled = FormItem(name="b", child=Input())
            form.add_child(unlabeled)
            self._pump(win, runner)
            assert not self._label_box(unlabeled).visible
            assert self._label_box(labeled).width > 0
            assert self._control_x(unlabeled) == 0
            assert unlabeled._control.width == unlabeled.width
            assert self._control_x(labeled) > 0
            # 无标签项不计入最宽标签
            assert form._resolve_auto_label_width() == self._label_box(labeled).width
        finally:
            runner.teardown()
            win.unmount()

    def test_theme_switch_recalculates_auto_width_without_stale_cache(self):
        from tiny_gui.theme import SeedTokens, Theme

        a = FormItem(name="a", label="用户名", required=True, child=Input())
        b = FormItem(name="b", label="电子邮箱地址", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        name = "_auto_label_larger_font_test"
        try:
            original_w = self._label_box(b).width
            original_font = b._label_text.effective_font_size
            original_theme = theme_manager.current_theme
            theme_manager.register(Theme(SeedTokens(name=name, font_size_base=20, height_default=40)))
            theme_manager.set_theme(name)
            self._pump(win, runner)
            assert b._label_text.effective_font_size > original_font
            assert self._label_box(b).width > original_w
            assert self._label_box(a).width == self._label_box(b).width
            assert self._label_box(b).width >= b._label_text.width
            assert self._control_x(a) == self._control_x(b)
            theme_manager.set_theme(original_theme.name)
            self._pump(win, runner)
            assert self._label_box(b).width == original_w
            assert self._label_box(a).width == original_w
        finally:
            theme_manager.set_theme(original_theme.name)
            runner.teardown()
            win.unmount()

    def test_switching_form_between_auto_fixed_and_vertical(self):
        a = FormItem(name="a", label="短", child=Input())
        b = FormItem(name="b", label="较长的标签内容", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            auto_w = self._label_box(b).width
            assert type(a._root).__name__ == "Row"
            form.label_width = 150
            self._pump(win, runner)
            assert self._label_box(a).width == 150
            assert self._label_box(b).width == 150
            form.label_width = "auto"
            self._pump(win, runner)
            assert self._label_box(a).width == auto_w
            # None（主题 token 0）= 垂直布局：label 在上、控件占满整行
            form.label_width = None
            self._pump(win, runner)
            assert type(a._root).__name__ == "Column"
            assert a._body.width == a.width
            assert a._control.get_absolute_position()[0] == 0
            form.label_width = "auto"
            self._pump(win, runner)
            assert type(a._root).__name__ == "Row"
            assert self._label_box(a).width == auto_w
        finally:
            runner.teardown()
            win.unmount()

    def test_reactive_label_width_switches_mode(self):
        from tiny_gui import create_signal

        width, set_width = create_signal("auto")
        a = FormItem(name="a", label="短", required=True, child=Input())
        b = FormItem(name="b", label="电子邮箱地址", child=Input())
        win, runner = self._mount(Form(label_width=width, children=[a, b]))
        try:
            auto_w = self._label_box(a).width
            assert self._label_box(b).width == auto_w
            set_width(160)
            self._pump(win, runner)
            assert self._label_box(a).width == 160
            assert self._label_box(b).width == 160
            set_width("auto")
            self._pump(win, runner)
            assert self._label_box(a).width == auto_w
            set_width(None)
            self._pump(win, runner)
            assert type(a._root).__name__ == "Column"
        finally:
            runner.teardown()
            win.unmount()

    def test_auto_mode_respects_parent_width_and_keeps_columns_aligned(self):
        a = FormItem(name="a", label="短", child=Input())
        b = FormItem(name="b", label="一个较长的标签", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form, width=240, height=300)
        try:
            assert form.width == 240
            assert self._label_box(a).width == self._label_box(b).width
            assert self._label_box(a).width + 12 < form.width
            assert self._control_x(a) == self._control_x(b)
            assert a._control.width == b._control.width
            assert a.width == b.width == 240
        finally:
            runner.teardown()
            win.unmount()

    def test_auto_form_keeps_validation_and_value_binding_working(self):
        item = FormItem(
            name="email",
            label="电子邮箱地址",
            rules=[{"required": True, "message": "请输入邮箱"}],
            validate_on_change=True,
            child=Input(),
        )
        form = Form(label_width="auto", children=[item])
        win, runner = self._mount(form)
        try:
            assert form.validate_fields() == {"email": "请输入邮箱"}
            assert item.control.status == ValidateStatus.ERROR
            item.control.on_change("a@b.com")
            self._pump(win, runner)
            form.set_field_value("email", "a@b.com")
            assert form.validate_fields() == {}
            assert form.values == {"email": "a@b.com"}
            # 校验反馈出现后标签列仍保持对齐
            assert item._root._children[0].width >= item._label_text.width
        finally:
            runner.teardown()
            win.unmount()

    def test_removing_widest_item_shrinks_auto_column(self):
        a = FormItem(name="a", label="短", child=Input())
        b = FormItem(name="b", label="很长的标签", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            assert len(form._items) == 2
            assert self._label_box(a).width >= b._label_text.width
            form.remove_child(b)
            form.request_layout()
            self._pump(win, runner)
            assert len(form._items) == 1
            assert self._label_box(a).width < b._measure_label_width()
        finally:
            runner.teardown()
            win.unmount()

    def test_estimated_width_is_not_cached_across_renderer_availability(self):
        """无渲染器时的估算列宽不得固化：渲染器恢复后重算为精确宽度。"""
        a = FormItem(name="a", label="用户名", required=True, child=Input())
        b = FormItem(name="b", label="电子邮箱地址", child=Input())
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            measured = self._label_box(b).width
            assert form._auto_label_width_cache is not None
            # 模拟渲染器不可用（挂载前手工 layout / 平台尚未附加窗口句柄）
            saved_hwnd = win.hwnd
            win.hwnd = None
            a._natural_label_width_cache = None
            b._natural_label_width_cache = None
            form._auto_label_width_cache = None
            estimated = form._resolve_auto_label_width()
            # 回退估算时不缓存估算值；恢复窗口句柄后下一帧按渲染器精确测量重算
            assert form._auto_label_width_cache is None
            assert a._natural_label_width_cache is None
            win.hwnd = saved_hwnd
            form.request_layout()
            self._pump(win, runner)
            assert self._label_box(a).width == measured
            assert self._label_box(b).width == measured
            assert form._auto_label_width_cache is not None
            # 估算值可能高于或低于精确测量，不得被当最终结果保留
            if estimated != measured:
                assert self._label_box(b).width != estimated
        finally:
            runner.teardown()
            win.unmount()

    def test_pre_mount_manual_layout_does_not_freeze_estimated_width(self):
        a = FormItem(name="a", label="用户名", required=True, child=Input())
        b = FormItem(name="b", label="电子邮箱地址", child=Input())
        form = Form(label_width="auto", children=[a, b])
        # 未挂载 / 无渲染器：手工布局一次只能拿到估算结果，且不应写入缓存
        form.layout(BoxConstraints.tight(640, 480))
        assert form._auto_label_width_cache is None
        win, runner = self._mount(form)
        try:
            assert self._label_box(b).width >= b._label_text.width
            assert self._label_box(a).width == self._label_box(b).width
            assert self._control_x(a) == self._control_x(b)
        finally:
            runner.teardown()
            win.unmount()

    def test_auto_form_with_default_required_rule_counts_mark(self):
        required = FormItem(
            name="name",
            label="姓名",
            rules=[{"required": True, "message": "请输入姓名"}],
            child=Input(),
        )
        plain = FormItem(name="alias", label="别名", child=Input())
        form = Form(label_width="auto", children=[required, plain])
        win, runner = self._mount(form)
        try:
            assert required._required_mark.visible
            assert self._label_box(plain).width >= required._label_text.width + required._required_mark.width + 4
            assert self._control_x(required) == self._control_x(plain)
            # 隐藏必填项后只由剩余成员决定宽度
            required.visible = False
            self._pump(win, runner)
            assert self._label_box(plain).width == plain._measure_label_width()
        finally:
            runner.teardown()
            win.unmount()

    def test_hidden_items_do_not_drive_auto_width(self):
        a = FormItem(name="a", label="短标签", child=Input())
        b = FormItem(name="b", label="默认隐藏的超长标签名称", child=Input())
        b.visible = False
        form = Form(label_width="auto", children=[a, b])
        win, runner = self._mount(form)
        try:
            small = self._label_box(a).width
            assert small == a._measure_label_width()
            assert small < b._measure_label_width()
            b.visible = True
            self._pump(win, runner)
            expanded = self._label_box(a).width
            assert expanded == self._label_box(b).width
            assert expanded >= b._label_text.width
            assert expanded > small
        finally:
            runner.teardown()
            win.unmount()

    def test_two_forms_have_independent_auto_columns(self):
        from tiny_gui.ui import Column

        short = FormItem(name="a", label="短", child=Input())
        long = FormItem(name="b", label="第一张表单的最长标签", child=Input())
        second = FormItem(name="c", label="第二张", child=Input())
        first_form = Form(label_width="auto", children=[short, long])
        second_form = Form(label_width="auto", children=[second])
        win, runner = self._mount(Column(children=[first_form, second_form]))
        try:
            assert self._label_box(short).width == self._label_box(long).width
            assert self._label_box(second).width == second._measure_label_width()
            assert self._label_box(second).width < self._label_box(long).width
            assert self._control_x(short) == self._control_x(long)
        finally:
            runner.teardown()
            win.unmount()

    def test_dynamically_added_item_takes_part_in_auto_width(self):
        a = FormItem(name="a", label="短", child=Input())
        form = Form(label_width="auto", children=[a])
        win, runner = self._mount(form)
        try:
            before = self._label_box(a).width
            b = FormItem(name="b", label="动态新增的最长标签", child=Input())
            form.add_child(b)
            form.request_layout()
            self._pump(win, runner)
            after = self._label_box(a).width
            assert after > before
            assert self._label_box(b).width == after
            assert after >= b._label_text.width
            assert len(form._items) == 2
        finally:
            runner.teardown()
            win.unmount()
