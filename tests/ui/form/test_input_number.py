"""InputNumber 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import InputNumber, Text, Window


def _mount(child, width=400, height=120):
    win = Window(title="t", width=width, height=height, children=[child])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestInputNumberValue:
    def test_default_and_clamp(self):
        number = InputNumber(value=5, min=0, max=10)
        assert number.value == 5
        number.value = 100
        assert number.value == 10
        number.value = -5
        assert number.value == 0
        number.value = None
        assert number.value is None

    def test_precision_rounding(self):
        number = InputNumber(value=1.2345, precision=2)
        assert number.value == 1.23
        number = InputNumber(value=1.2346)
        number.precision = 3
        assert number.value == 1.235

    def test_invalid_params(self):
        for kwargs in ({"step": 0}, {"min": 5, "max": 1}, {"precision": -1}):
            try:
                InputNumber(**kwargs)
            except ValueError:
                pass
            else:  # pragma: no cover
                raise AssertionError(f"{kwargs} 应抛 ValueError")


class TestInputNumberFormat:
    def test_formatter_and_parser(self):
        number = InputNumber(
            value=1234.5,
            precision=2,
            formatter=lambda text: f"{float(text):,.2f}",
            parser=lambda text: text.replace(",", ""),
        )
        assert number._input.value == "1,234.50"

        number._input.value = "1,800.5"
        number._input.on_change("1,800.5")
        assert number.value == 1800.5
        number._commit()
        assert number._input.value == "1,800.50"

    def test_formatter_updates_display_after_value(self):
        number = InputNumber(value=1000, formatter=lambda text: f"￥{text}")
        assert number._input.value == "￥1000"
        number.value = 2000
        assert number._input.value == "￥2000"

    def test_invalid_input_reverts_on_commit(self):
        number = InputNumber(value=3)
        number._input.value = "abc"
        number._input.on_change("abc")
        assert number.value == 3
        number._commit()
        assert number._input.value == "3"

    def test_empty_input_sets_none(self):
        number = InputNumber(value=3)
        number._input.value = ""
        number._input.on_change("")
        assert number.value is None


class TestInputNumberStepper:
    def test_step_up_down(self):
        changes = []
        number = InputNumber(value=5, step=2, on_change=changes.append)
        number.step_up()
        assert number.value == 7
        number.step_down()
        number.step_down()
        assert number.value == 3
        assert changes == [7, 5, 3]

    def test_step_clamped_at_bounds(self):
        number = InputNumber(value=9, min=0, max=10, step=2)
        number.step_up()
        assert number.value == 10
        number.step_up()
        assert number.value == 10
        number.value = 0
        number.step_down()
        assert number.value == 0

    def test_step_from_empty(self):
        number = InputNumber(min=0, max=10)
        number.step_up()
        assert number.value == 1
        number.value = None
        number.step_down()
        assert number.value == 0  # min=0 钳制

    def test_read_only_and_disabled_no_step(self):
        number = InputNumber(value=1, read_only=True)
        number.step_up()
        assert number.value == 1
        disabled = InputNumber(value=1, disabled=True)
        disabled.step_up()
        assert disabled.value == 1

    def test_stepper_button_click(self):
        changes = []
        number = InputNumber(value=10, step=5, on_change=changes.append)
        _, runner = _mount(number)
        try:
            x, y, w, h = number._stepper_rects()[0]
            runner.click(int(x + w / 2), int(y + h / 2))
            assert number.value == 15
            assert changes == [15]

            down_x, down_y, down_w, down_h = number._stepper_rects()[1]
            runner.click(int(down_x + down_w / 2), int(down_y + down_h / 2))
            assert number.value == 10
        finally:
            runner.teardown()

    def test_controls_false_hides_stepper(self):
        number = InputNumber(value=1, controls=False)
        _, runner = _mount(number)
        try:
            assert number._hit_stepper(10, 10) == -1
        finally:
            runner.teardown()


class TestInputNumberStepperVisibility:
    def test_hidden_until_hover(self):
        number = InputNumber(value=1)
        win, runner = _mount(number)
        try:
            ctx = runner.pump_frame()
            assert number._stepper_visible is False
            assert ctx.method_count("draw_polygon") == 0

            runner.move_mouse(int(number.width // 2), int(number.height // 2))
            assert number._stepper_visible is True
            ctx = runner.pump_frame()
            assert ctx.method_count("draw_polygon") == 2

            runner.move_mouse(int(number.width) + 30, int(number.height // 2))
            assert number._stepper_visible is False
            # 绘制期 fade-out（opacity 1→0，0.2s）：推进动画到终值后不再绘制箭头
            for _ in range(15):
                win.animation_manager._process_frame(1.0 / 60.0)
            ctx = runner.pump_frame()
            assert ctx.method_count("draw_polygon") == 0
        finally:
            runner.teardown()

    def test_visible_while_input_focused(self):
        number = InputNumber(value=1)
        _, runner = _mount(number)
        try:
            runner.pump_frame()
            number._input.set_focus(True)
            assert number._stepper_visible is True
            number._input.set_focus(False)
            assert number._stepper_visible is False
        finally:
            runner.teardown()

    def test_hover_stays_visible_moving_into_suffix_slot(self):
        number = InputNumber(value=1)
        _, runner = _mount(number)
        try:
            runner.move_mouse(int(number.width // 2), int(number.height // 2))
            assert number._stepper_visible is True

            # 移入右侧槽位（suffix 空槽 / SizedBox 子组件）不应被判定为移出
            runner.move_mouse(int(number.width - 15), int(number.height // 2))
            assert number._hovered is True
            assert number._stepper_visible is True

            # 再回到文本区仍保持显示
            runner.move_mouse(int(number.width - 60), int(number.height // 2))
            assert number._stepper_visible is True
        finally:
            runner.teardown()

    def test_suffix_slot_fixed_no_layout_jump(self):
        """审计批次 2：步进按钮显隐不再改槽宽（suffix 不再逐次让位）。"""
        suffix = Text(text="元")
        number = InputNumber(value=1, suffix=suffix)
        _, runner = _mount(number)
        try:
            runner.pump_frame()
            padding = number._input.effective_padding_x
            slot = number._input.suffix
            idle_x = slot.offset_x
            assert slot.width == suffix.width + number._stepper_width()  # 槽位固定预留
            assert idle_x + slot.width == number.width - padding

            runner.move_mouse(int(number.width // 2), int(number.height // 2))
            runner.pump_frame()
            assert number._stepper_visible is True
            assert slot.offset_x == idle_x  # 显隐不再移动 suffix（消除布局跳动）
            assert number._stepper_fade.target == 1.0
        finally:
            runner.teardown()

    def test_stepper_flush_to_right_edge(self):
        number = InputNumber(value=1)
        _, runner = _mount(number)
        try:
            (up_x, up_y, up_w, up_h), (down_x, down_y, down_w, down_h) = number._stepper_rects()
            assert up_x + up_w == number.width
            assert down_x + down_w == number.width
            assert up_y == 1.0
            assert down_y + down_h == number.height - 1.0
            assert up_h == down_h
        finally:
            runner.teardown()

    def test_disabled_and_read_only_hide_stepper(self):
        for kwargs in ({"disabled": True}, {"read_only": True}):
            number = InputNumber(value=1, **kwargs)
            _, runner = _mount(number)
            try:
                runner.move_mouse(int(number.width // 2), int(number.height // 2))
                assert number._stepper_visible is False
                assert number._hit_stepper(number.width - 5, number.height / 2) == -1
            finally:
                runner.teardown()

    def test_toggle_disabled_reserves_stepper_slot(self):
        number = InputNumber(value=1)
        _, runner = _mount(number)
        try:
            assert number._input.suffix is not None
            number.disabled = True
            assert number._input.suffix is None
            number.disabled = False
            assert number._input.suffix is not None
        finally:
            runner.teardown()


class TestInputNumberStyling:
    def test_size_variant_status_forwarded(self):
        number = InputNumber(size="small", variant="borderless", status="error")
        assert number.size.value == "small"
        assert number.variant.value == "borderless"
        assert number.status.value == "error"

    def test_prefix_suffix_components(self):
        prefix = Text(text="¥")
        suffix = Text(text="元")
        number = InputNumber(value=1, prefix=prefix, suffix=suffix)
        _, runner = _mount(number)
        try:
            assert number.prefix is prefix
            assert number.suffix is suffix
            assert prefix.parent is not None
            assert suffix.parent is not None
        finally:
            runner.teardown()

    def test_on_change_replaceable(self):
        first = []
        second = []
        number = InputNumber(value=0, on_change=first.append)
        number.step_up()
        number.on_change = second.append
        number.step_up()
        assert first == [1]
        assert second == [2]
