"""Input / InputNumber / RangePicker 命中外扩回归（P1-A 补齐）。

覆盖审计 §4.4「可点击件最小命中 24×24」在本批三个组件上的接入：

- **Input**（F-IN-01）：clear / eye 视觉 14 → 命中经 ``expand_hit_rect`` 以中心
  外扩到 ≥24×24；视觉 / 布局不变；disabled / read_only 时 clear / eye 不响应
  点击（F-IN-02）。
- **InputNumber**（F-INN-01）：步进按钮视觉 22×15 → 命中 ≥24×24；视觉不变；
  disabled 时不响应；视觉矩形内的步进方向语义不变。
- **RangePicker**（F-PK-03）：清空按钮视觉 14（主题图标覆盖 18）→ 命中 ≥24；
  disabled 时 hover / 清空不响应（F-PK-12 邻近项）。

点击经 ``HeadlessRunner`` 真实事件派发（窗口客户区逻辑像素），断言「视觉矩形
外 2–6px 的点仍触发对应动作、远端不触发、布局尺寸不变」。步进按钮视觉 22×15
上下相邻、外扩后必然重叠，另以 ``_hit_stepper`` 直接断言 24×24 几何与方向归属
（视觉矩形优先 + 外扩区按最近视觉中心归属）。
"""

from contextlib import contextmanager
from typing import Iterator

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import Input, InputNumber, RangePicker, Window
from lyncui.ui._hit_area import HIT_MIN_SIZE, expand_hit_rect
from lyncui.ui.enums import InputType

# ==================== 公共辅助 ====================

_THEME_SEQ = iter(range(1_000_000))


@contextmanager
def _picker_icon_override(icon_size: int) -> Iterator[None]:
    """临时把 Picker 图标（清空件视觉）覆盖为 ``icon_size``（验证 18 档外扩）。"""
    original = theme_manager.current_theme.name
    name = f"_hit_area_picker_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components={"DatePicker": {"icon_size": icon_size}})))
    try:
        theme_manager.set_theme(name)
        yield
    finally:
        theme_manager.set_theme(original)


def _mount(headless_runner, child, width=420, height=220):
    """挂到 headless Window 并完成首帧布局（子组件按自然尺寸布局）。"""
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _local_click(runner, component, local_x, local_y):
    """把组件局部坐标换算成窗口坐标后派发一次完整点击。"""
    abs_x, abs_y = component.get_absolute_position()
    runner.click(int(abs_x + local_x), int(abs_y + local_y))


def _local_move(runner, component, local_x, local_y):
    """把组件局部坐标换算成窗口坐标后派发鼠标移动（触发 hover）。"""
    abs_x, abs_y = component.get_absolute_position()
    runner.move_mouse(int(abs_x + local_x), int(abs_y + local_y))


def _assert_min_hit(rect, *, visual_size: float):
    """视觉矩形（x, y, size）外扩后达到最小命中 24×24，且视觉尺寸本身不足 24。"""
    x, y, size = rect
    assert size == visual_size
    assert size < HIT_MIN_SIZE
    hit_x, hit_y, hit_w, hit_h = expand_hit_rect(x, y, size, size)
    assert hit_w >= HIT_MIN_SIZE and hit_h >= HIT_MIN_SIZE
    # 以视觉矩形中心为基准外扩（左右 / 上下 slack 对称）
    assert abs((hit_x + hit_w / 2) - (x + size / 2)) < 1e-6
    assert abs((hit_y + hit_h / 2) - (y + size / 2)) < 1e-6


def _password_input(**kwargs):
    """带 clear + eye 的密码输入框（两个相邻小按钮，外扩区会重叠）。"""
    return Input(
        value="secret",
        type=InputType.PASSWORD,
        allow_clear=True,
        visibility_toggle=True,
        **kwargs,
    )


# ==================== Input：clear / eye ====================


class TestInputButtonHitArea:
    def test_clear_hit_rect_expands_to_24_without_layout_change(self, headless_runner):
        inp = _password_input()
        _window, runner = _mount(headless_runner, inp)
        clear = inp._clear_btn_rect()
        assert clear is not None
        _assert_min_hit(clear, visual_size=12)

        before = (inp.width, inp.height, inp._right_slots())
        # 视觉矩形上方 3px（视觉矩形外、外扩命中区内）点击 → 清空
        _local_click(runner, inp, clear[0] + clear[2] / 2, clear[1] - 3)
        assert inp.value == ""
        # 命中外扩不参与布局：尺寸与右侧槽位几何不变
        assert (inp.width, inp.height, inp._right_slots()) == before

    def test_eye_hit_rect_expands_to_24_and_toggles(self, headless_runner):
        inp = _password_input()
        _window, runner = _mount(headless_runner, inp)
        toggle = inp._toggle_btn_rect()
        assert toggle is not None
        _assert_min_hit(toggle, visual_size=14)

        before = (inp.width, inp.height)
        eye_x = toggle[0] + toggle[2] / 2
        # 视觉矩形上方 3px 点击 → 切换明文（不得误判为清空）
        _local_click(runner, inp, eye_x, toggle[1] - 3)
        assert inp.password_visible is True
        assert inp.value == "secret"
        # 再次点击同一外扩点 → 切回密文
        _local_click(runner, inp, eye_x, toggle[1] - 3)
        assert inp.password_visible is False
        assert (inp.width, inp.height) == before

    def test_far_click_does_not_trigger_clear_or_eye(self, headless_runner):
        inp = _password_input()
        _window, runner = _mount(headless_runner, inp)
        _local_click(runner, inp, 10, inp.height / 2)
        assert inp.value == "secret"
        assert inp.password_visible is False

    def test_hit_functions_resolve_adjacent_buttons(self, headless_runner):
        """相邻按钮外扩区重叠时：视觉矩形优先、外扩区按最近视觉中心归属。"""
        inp = _password_input()
        _window, runner = _mount(headless_runner, inp)
        clear = inp._clear_btn_rect()
        toggle = inp._toggle_btn_rect()
        assert clear is not None and toggle is not None
        clear_cx, clear_cy = clear[0] + clear[2] / 2, clear[1] + clear[2] / 2
        toggle_cx, toggle_cy = toggle[0] + toggle[2] / 2, toggle[1] + toggle[2] / 2

        # 视觉矩形内：既有语义不变（各按各的按钮）
        assert inp._hit_clear_button(clear_cx, clear_cy) is True
        assert inp._hit_toggle_button(clear_cx, clear_cy) is False
        assert inp._hit_toggle_button(toggle_cx, toggle_cy) is True
        assert inp._hit_clear_button(toggle_cx, toggle_cy) is False
        # 外扩区：视觉上方 3px 各归属最近按钮
        assert inp._hit_clear_button(clear_cx, clear[1] - 3) is True
        assert inp._hit_toggle_button(clear_cx, clear[1] - 3) is False
        assert inp._hit_toggle_button(toggle_cx, toggle[1] - 3) is True
        assert inp._hit_clear_button(toggle_cx, toggle[1] - 3) is False
        # 远端（文本区）不命中
        assert inp._hit_clear_button(10, clear_cy) is False
        assert inp._hit_toggle_button(10, toggle_cy) is False

    def test_disabled_buttons_ignored(self, headless_runner):
        inp = _password_input(disabled=True)
        _window, runner = _mount(headless_runner, inp)
        clear = inp._clear_btn_rect()
        toggle = inp._toggle_btn_rect()
        assert clear is not None and toggle is not None

        _local_click(runner, inp, clear[0] + clear[2] / 2, clear[1] - 3)
        assert inp.value == "secret"
        _local_click(runner, inp, toggle[0] + toggle[2] / 2, toggle[1] - 3)
        assert inp.password_visible is False
        # 命中函数对 disabled 也直接返回未命中
        assert inp._hit_clear_button(clear[0] + clear[2] / 2, clear[1]) is False
        assert inp._hit_toggle_button(toggle[0] + toggle[2] / 2, toggle[1]) is False

    def test_read_only_buttons_ignored(self, headless_runner):
        inp = _password_input(read_only=True)
        _window, runner = _mount(headless_runner, inp)
        clear = inp._clear_btn_rect()
        toggle = inp._toggle_btn_rect()
        assert clear is not None and toggle is not None

        _local_click(runner, inp, clear[0] + clear[2] / 2, clear[1] - 3)
        assert inp.value == "secret"
        _local_click(runner, inp, toggle[0] + toggle[2] / 2, toggle[1] - 3)
        assert inp.password_visible is False
        assert inp._hit_clear_button(clear[0] + clear[2] / 2, clear[1]) is False
        assert inp._hit_toggle_button(toggle[0] + toggle[2] / 2, toggle[1]) is False


# ==================== InputNumber：步进按钮 ====================


class TestInputNumberStepperHitArea:
    def test_hit_rects_expand_to_24_without_changing_visuals(self, headless_runner):
        number = InputNumber(value=10, step=5)
        _window, runner = _mount(headless_runner, number)
        visual = number._stepper_rects()
        hits = number._stepper_hit_rects()
        assert len(visual) == len(hits) == 2
        for (vx, vy, vw, vh), (hx, hy, hw, hh) in zip(visual, hits):
            assert (vw, vh) == (22.0, 15.0)  # 视觉 22×15 不变
            assert hw >= HIT_MIN_SIZE and hh >= HIT_MIN_SIZE
            assert (hx, hy) == (vx - (hw - vw) / 2, vy - (hh - vh) / 2)

        up_cx = visual[0][0] + visual[0][2] / 2
        down_cx = visual[1][0] + visual[1][2] / 2
        # 视觉矩形外 2px（上 / 下）仍按外扩区归属对应方向
        assert number._hit_stepper(up_cx, visual[0][1] - 2) == 0
        assert number._hit_stepper(down_cx, visual[1][1] + visual[1][3] + 2) == 1
        # 视觉矩形内语义不变
        assert number._hit_stepper(up_cx, visual[0][1] + visual[0][3] / 2) == 0
        assert number._hit_stepper(down_cx, visual[1][1] + visual[1][3] / 2) == 1
        # 远端（文本区）不命中
        assert number._hit_stepper(20, number.height / 2) == -1

    def test_click_in_expanded_area_steps_without_layout_change(self, headless_runner):
        number = InputNumber(value=10, step=5)
        _window, runner = _mount(headless_runner, number)
        before = (number.width, number.height, number._stepper_rects())
        up = number._stepper_rects()[0]
        down = number._stepper_rects()[1]

        # 视觉矩形左侧 1px（22→24 外扩区）点击 → 加
        _local_click(runner, number, up[0] - 1, up[1] + up[3] / 2)
        assert number.value == 15
        # 下按钮视觉矩形下边缘外 1px（外扩区）点击 → 减
        _local_click(runner, number, down[0] + down[2] / 2, down[1] + down[3])
        assert number.value == 10
        # 命中外扩不参与布局
        assert (number.width, number.height, number._stepper_rects()) == before

    def test_far_click_does_not_step(self, headless_runner):
        number = InputNumber(value=10, step=5)
        _window, runner = _mount(headless_runner, number)
        _local_click(runner, number, 20, number.height / 2)
        assert number.value == 10

    def test_disabled_stepper_ignored(self, headless_runner):
        number = InputNumber(value=10, step=5, disabled=True)
        _window, runner = _mount(headless_runner, number)
        up = number._stepper_rects()[0]
        _local_click(runner, number, up[0] + up[2] / 2, up[1] + up[3] / 2)
        assert number.value == 10
        assert number._hit_stepper(up[0] + up[2] / 2, up[1] - 2) == -1


# ==================== RangePicker：清空按钮 ====================


class TestRangePickerClearHitArea:
    @staticmethod
    def _hover_trigger(runner, picker):
        """悬停触发器（清空件仅在 hover / 面板展开 / 自身 hover 时可见）。"""
        _local_move(runner, picker, 10, picker.effective_height / 2)

    def test_clear_hit_rect_expands_to_24_without_layout_change(self, headless_runner):
        cleared = []
        picker = RangePicker(value=("2024-06-01", "2024-06-10"), on_clear=lambda: cleared.append(True))
        _window, runner = _mount(headless_runner, picker)
        self._hover_trigger(runner, picker)
        assert picker._trigger.clear_visible() is True

        clear = picker._clear_rect()
        _assert_min_hit(clear, visual_size=14)
        before = (picker.width, picker.height, picker._clear_rect())
        # 视觉矩形上方 3px（视觉矩形外、外扩命中区内）点击 → 清空
        _local_click(runner, picker, clear[0] + clear[2] / 2, clear[1] - 3)
        assert picker.value == ("", "")
        assert cleared == [True]
        # 命中外扩不参与布局
        assert (picker.width, picker.height, picker._clear_rect()) == before

    def test_visual_18_clear_hit_rect_expands_to_24(self, headless_runner):
        # 主题把 Picker 图标 / 清空件视觉覆盖为 18（审计 14/18 两档）→ 命中仍 ≥24
        with _picker_icon_override(18):
            picker = RangePicker(value=("2024-06-01", "2024-06-10"))
            _window, runner = _mount(headless_runner, picker)
            self._hover_trigger(runner, picker)
            clear = picker._clear_rect()
            _assert_min_hit(clear, visual_size=18)
            # 视觉矩形上方 2px 点击 → 清空
            _local_click(runner, picker, clear[0] + clear[2] / 2, clear[1] - 2)
            assert picker.value == ("", "")

    def test_far_click_does_not_clear(self, headless_runner):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"))
        _window, runner = _mount(headless_runner, picker)
        self._hover_trigger(runner, picker)
        _local_click(runner, picker, 10, picker.effective_height / 2)
        assert picker.value == ("2024-06-01", "2024-06-10")

    def test_disabled_hover_and_clear_ignored(self, headless_runner):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"), disabled=True)
        _window, runner = _mount(headless_runner, picker)
        self._hover_trigger(runner, picker)
        # disabled：清空件不显示、hover 不高亮、点击不清空
        assert picker._trigger.clear_visible() is False
        assert picker._clear_hovered is False
        clear = picker._clear_rect()
        assert picker._hit_clear(clear[0] + clear[2] / 2, clear[1] - 3) is False
        _local_click(runner, picker, clear[0] + clear[2] / 2, clear[1] - 3)
        assert picker.value == ("2024-06-01", "2024-06-10")
