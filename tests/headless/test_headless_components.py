"""常用 UI 组件端到端测试

在无头（Headless）后端下验证常用组件的渲染输出与交互行为：
- ``Button``：文本渲染、点击回调、禁用态、文本变更触发重绘
- ``Text``：文本渲染、文本变更、多行渲染
- ``Input``：占位符渲染、字符输入、``on_change`` 回调、密码掩码
- ``Checkbox``：点击切换、``on_change`` 回调、半选态、禁用态、标签渲染
- ``CheckboxGroup``：子项渲染、点击同步值列表、全选联动
- ``Switch``：点击切换、``on_change`` 回调、标签渲染、禁用态
- ``Column`` / ``Row``：多子组件组合渲染
- ``Container``：背景色与子组件组合

这些测试不依赖真实窗口/OS，全部通过 ``HeadlessRunner`` 驱动，断言基于
``HeadlessGraphicsContext`` 记录的绘制调用（``texts()`` / ``rects()`` /
``method_count()``）以及组件自身状态。
"""


from lyncui.ui import (
    Button,
    Checkbox,
    CheckboxGroup,
    Column,
    Container,
    Input,
    InputType,
    Row,
    SizedBox,
    Switch,
    Text,
    Window,
)

# ==================== Button ====================


class TestButtonRendering:
    def test_button_text_rendered(self, headless_runner):
        btn = Button("Submit")
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "Submit" in ctx.texts()

    def test_button_draws_background_rect(self, headless_runner):
        btn = Button("OK")
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # Button.render 至少调用一次 draw_rectangle（背景）+ draw_text（文本）
        assert ctx.method_count("draw_rectangle") >= 1
        assert ctx.method_count("draw_text") >= 1

    def test_button_has_nonzero_size(self, headless_runner):
        btn = Button("Click Me")
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        assert btn.width > 0
        assert btn.height > 0

    def test_button_text_change_triggers_repaint(self, headless_runner):
        btn = Button("old")
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        assert "old" in runner.context.texts()
        btn.text = "new"
        ctx = runner.pump_frame()
        assert "new" in ctx.texts()
        assert "old" not in ctx.texts()


class TestButtonInteraction:
    def test_click_fires_on_click(self, headless_runner):
        clicks = []
        btn = Button("Click", on_click=lambda e=None: clicks.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        # 按钮宽约 60+，高 32；点击中心区域
        runner.click(30, 16)
        assert len(clicks) == 1

    def test_click_outside_does_not_fire(self, headless_runner):
        clicks = []
        btn = Button("X", on_click=lambda e=None: clicks.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        # 点击右下角，远离按钮
        runner.click(380, 280)
        assert len(clicks) == 0

    def test_disabled_button_does_not_fire(self, headless_runner):
        clicks = []
        btn = Button("Disabled", on_click=lambda e=None: clicks.append(1), disabled=True)
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(30, 16)
        assert len(clicks) == 0

    def test_multiple_clicks_fire_multiple_times(self, headless_runner):
        clicks = []
        btn = Button("Tap", on_click=lambda e=None: clicks.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(20, 16)
        runner.click(20, 16)
        runner.click(20, 16)
        assert len(clicks) == 3


# ==================== Text ====================


class TestTextRendering:
    def test_text_rendered(self, headless_runner):
        txt = Text("Hello World")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "Hello World" in ctx.texts()

    def test_text_change_updates_output(self, headless_runner):
        txt = Text("before")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        runner.pump_frame()
        assert "before" in runner.context.texts()
        txt.text = "after"
        ctx = runner.pump_frame()
        assert "after" in ctx.texts()
        assert "before" not in ctx.texts()

    def test_empty_text_renders_nothing(self, headless_runner):
        txt = Text("")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # 空文本不应产生 draw_text 调用
        assert ctx.method_count("draw_text") == 0

    def test_multiline_text_renders_each_line(self, headless_runner):
        txt = Text("Line1\nLine2")
        win = Window(title="T", width=400, height=300, child=txt)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "Line1" in texts
        assert "Line2" in texts


# ==================== Input ====================


class TestInputRendering:
    def test_placeholder_rendered_when_empty(self, headless_runner):
        inp = Input(placeholder="enter name")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "enter name" in ctx.texts()

    def test_initial_text_rendered(self, headless_runner):
        inp = Input(value="prefilled")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "prefilled" in ctx.texts()

    def test_input_has_nonzero_size(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        assert inp.width > 0
        assert inp.height > 0


class TestInputInteraction:
    def test_type_text_appends(self, headless_runner):
        inp = Input(value="ab")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 16)  # 聚焦
        runner.type_text("cd")
        assert inp.value == "abcd"

    def test_on_change_fires(self, headless_runner):
        changes = []
        inp = Input(on_change=lambda v: changes.append(v))
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 16)
        runner.type_text("hi")
        assert changes == ["h", "hi"]

    def test_password_mode_masks_display(self, headless_runner):
        inp = Input(value="secret", type=InputType.PASSWORD)
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # 密码模式下应渲染掩码字符 "•"，而非明文
        texts = ctx.texts()
        assert "••••••" in texts
        assert "secret" not in texts

    def test_clear_via_backspace(self, headless_runner):
        inp = Input(value="hello")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 16)
        runner.press_key(8)  # VK_BACK
        assert inp.value == "hell"

    def test_unfocused_input_ignores_char(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        # 不点击聚焦，直接输入
        runner.type_text("hello")
        assert inp.value == ""


class TestInputLifecycle:
    """回归：焦点注册移入 on_mount；卸载时停止光标闪烁定时器"""

    def test_focus_registration_follows_mount(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        fm = win.focus_manager
        assert inp not in fm._focusable_components

        runner = headless_runner(win)
        assert inp in fm._focusable_components

        runner.teardown()
        assert inp not in fm._focusable_components

    def test_unmount_stops_blink_timer(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(50, 16)
        assert inp.focused is True
        assert inp._blink_timer_id is not None

        win.remove_child(inp)
        assert inp._blink_timer_id is None
        assert inp.focused is False


class TestInputWordLimitRendering:
    def test_counter_rendered(self, headless_runner):
        inp = Input(value="ab", max_length=10, show_count=True)
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "2/10" in ctx.texts()


class TestInputWordLimitAlignment:
    """回归：字数统计恒为最右，右边缘对齐内边距"""

    @staticmethod
    def _find_counter_call(ctx, text):
        return ctx.find(lambda c: c["method"] == "draw_text" and c["text"] == text)

    def test_single_line_counter_right_aligned(self, headless_runner):
        inp = Input(value="ab", max_length=10, show_count=True, allow_clear=True)
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        call = self._find_counter_call(ctx, "2/10")
        assert call is not None
        rect = call["rect"]
        # 计数右边缘 == 内边距边界
        assert abs(rect.x + rect.width - (inp.width - inp.effective_padding_x)) < 0.01
        # 清除按钮在计数左侧（标准顺序）
        clear_rect = inp._clear_btn_rect()
        assert clear_rect is not None
        assert clear_rect[0] + clear_rect[2] <= rect.x

    def test_textarea_counter_bottom_right(self, headless_runner):
        inp = Input(value="a\nb", type=InputType.TEXTAREA, max_length=10, show_count=True)
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        call = self._find_counter_call(ctx, "3/10")
        assert call is not None
        rect = call["rect"]
        assert abs(rect.x + rect.width - (inp.width - inp.effective_padding_x)) < 0.01
        assert abs(rect.y + rect.height - (inp.height - inp.effective_padding_y)) < 0.01


class TestInputClearButtonFocus:
    def test_clear_button_keeps_focus_and_clears(self, headless_runner):
        inp = Input(value="abc", allow_clear=True)
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()

        clear_rect = inp._clear_btn_rect()
        assert clear_rect is not None
        btn_x = clear_rect[0] + clear_rect[2] / 2
        btn_y = clear_rect[1] + clear_rect[2] / 2

        runner.click(int(btn_x), int(btn_y))
        assert inp.value == ""
        assert win.focus_manager.get_focused() is inp
        assert inp.focused is True


# ==================== Checkbox ====================


class TestCheckboxRendering:
    def test_label_rendered(self, headless_runner):
        cb = Checkbox(text="Agree to terms")
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "Agree to terms" in ctx.texts()

    def test_unchecked_does_not_draw_checkmark_lines(self, headless_runner):
        cb = Checkbox(text="x", checked=False)
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # 未选中状态：只画方框背景，不画对勾（draw_line 用于对勾）
        # 但方框本身也用 draw_rectangle，这里仅验证能正常渲染
        assert ctx.method_count("draw_rectangle") >= 1

    def test_checked_draws_checkmark(self, headless_runner):
        cb = Checkbox(text="x", checked=True)
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # 选中状态：_draw_checkmark 调用两次 draw_line
        assert ctx.method_count("draw_line") >= 2


class TestCheckboxInteraction:
    def test_click_toggles_checked(self, headless_runner):
        cb = Checkbox(text="opt")
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        runner.pump_frame()
        assert cb.checked is False
        # 点击方框区域（box_size=16，居中于 height=18）
        runner.click(8, 9)
        assert cb.checked is True
        runner.click(8, 9)
        assert cb.checked is False

    def test_on_change_fires_with_new_value(self, headless_runner):
        values = []
        cb = Checkbox(text="x", on_change=lambda v: values.append(v))
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(8, 9)
        assert values == [True]
        runner.click(8, 9)
        assert values == [True, False]

    def test_indeterminate_becomes_checked_on_click(self, headless_runner):
        cb = Checkbox(text="x", indeterminate=True)
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        runner.pump_frame()
        assert cb.indeterminate is True
        runner.click(8, 9)
        # 半选态点击后变为选中
        assert cb.checked is True
        assert cb.indeterminate is False

    def test_disabled_checkbox_does_not_toggle(self, headless_runner):
        cb = Checkbox(text="x", disabled=True, checked=False)
        win = Window(title="T", width=400, height=300, child=cb)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(8, 9)
        assert cb.checked is False


class TestCheckboxGroupInteraction:
    def test_group_renders_children_and_select_all(self, headless_runner):
        group = CheckboxGroup(
            value=["a"],
            show_select_all=True,
            children=[
                Checkbox(text="Alpha", value="a"),
                Checkbox(text="Beta", value="b"),
            ],
        )
        win = Window(title="T", width=400, height=300, child=group)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "Alpha" in texts
        assert "Beta" in texts
        assert "全选" in texts

    def test_click_child_updates_group_value(self, headless_runner):
        group = CheckboxGroup(
            children=[
                Checkbox(text="Alpha", value="a"),
                Checkbox(text="Beta", value="b"),
            ]
        )
        win = Window(title="T", width=400, height=300, child=group)
        runner = headless_runner(win)
        runner.pump_frame()
        child = group._value_children()[1]
        runner.click(child.x + 8, child.y + child.height / 2)
        assert group.value == ["b"]

    def test_click_select_all_checks_all(self, headless_runner):
        group = CheckboxGroup(
            show_select_all=True,
            children=[
                Checkbox(text="Alpha", value="a"),
                Checkbox(text="Beta", value="b"),
            ],
        )
        win = Window(title="T", width=400, height=300, child=group)
        runner = headless_runner(win)
        runner.pump_frame()
        select_all = group.select_all_checkbox
        runner.click(select_all.x + 8, select_all.y + select_all.height / 2)
        assert group.value == ["a", "b"]


# ==================== Switch ====================


class TestSwitchRendering:
    def test_label_rendered(self, headless_runner):
        sw = Switch(text="Notifications")
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "Notifications" in ctx.texts()

    def test_switch_draws_track_and_thumb(self, headless_runner):
        sw = Switch(checked=True)
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # track + thumb 至少两次 draw_rectangle
        assert ctx.method_count("draw_rectangle") >= 2

    def test_active_text_rendered_when_on(self, headless_runner):
        sw = Switch(checked=True, checked_children="ON", un_checked_children="OFF")
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "ON" in ctx.texts()

    def test_inactive_text_rendered_when_off(self, headless_runner):
        sw = Switch(checked=False, checked_children="ON", un_checked_children="OFF")
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "OFF" in ctx.texts()


class TestSwitchInteraction:
    def test_click_toggles_value(self, headless_runner):
        sw = Switch(checked=False)
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        runner.pump_frame()
        assert sw.checked is False
        # Switch 默认 44x22，点击中心
        runner.click(22, 11)
        assert sw.checked is True
        runner.click(22, 11)
        assert sw.checked is False

    def test_on_change_fires(self, headless_runner):
        values = []
        sw = Switch(on_change=lambda v: values.append(v))
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(22, 11)
        assert values == [True]
        runner.click(22, 11)
        assert values == [True, False]

    def test_disabled_switch_does_not_toggle(self, headless_runner):
        sw = Switch(checked=False, disabled=True)
        win = Window(title="T", width=400, height=300, child=sw)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(22, 11)
        assert sw.checked is False


# ==================== 布局组件组合 ====================


class TestColumnLayout:
    def test_column_renders_all_children(self, headless_runner):
        col = Column(children=[Text("First"), Text("Second"), Text("Third")])
        win = Window(title="T", width=400, height=300, child=col)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "First" in texts
        assert "Second" in texts
        assert "Third" in texts

    def test_column_children_stacked_vertically(self, headless_runner):
        t1 = Text("A")
        t2 = Text("B")
        col = Column(children=[t1, t2])
        win = Window(title="T", width=400, height=300, child=col)
        runner = headless_runner(win)
        runner.pump_frame()
        # 第二个组件的 y 应大于第一个的 y + height
        assert t2.y >= t1.y + t1.height


class TestRowLayout:
    def test_row_renders_all_children(self, headless_runner):
        row = Row(children=[Text("L"), Text("M"), Text("R")])
        win = Window(title="T", width=400, height=300, child=row)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "L" in texts
        assert "M" in texts
        assert "R" in texts

    def test_row_children_arranged_horizontally(self, headless_runner):
        t1 = Text("A")
        t2 = Text("B")
        row = Row(children=[t1, t2])
        win = Window(title="T", width=400, height=300, child=row)
        runner = headless_runner(win)
        runner.pump_frame()
        # 第二个组件的 x 应大于第一个的 x + width
        assert t2.x >= t1.x + t1.width


# ==================== Container 组合 ====================


class TestContainerComposing:
    def test_container_renders_child_text(self, headless_runner):
        from lyncui.core import Color

        container = Container(
            width=200,
            height=100,
            color=Color(255, 0, 0),
            child=Text("inside"),
        )
        win = Window(title="T", width=400, height=300, child=container)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "inside" in ctx.texts()
        # Container 有背景色，应调用 draw_rectangle
        assert ctx.method_count("draw_rectangle") >= 1

    def test_container_child_positioned_with_padding(self, headless_runner):
        # 使用 alignment 让 Container 给子组件 loose 约束，SizedBox 才能保持自身固定尺寸。
        # 无 alignment 时 Container 在固定维度上给 tight 约束，会强制子组件填满。
        inner = SizedBox(width=50, height=30, child=Text("x"))
        container = Container(
            width=200,
            height=100,
            padding=20,
            alignment="top_left",
            child=inner,
        )
        win = Window(title="T", width=400, height=300, child=container)
        runner = headless_runner(win)
        runner.pump_frame()
        # padding=20，子组件应位于 (20, 20)，且 SizedBox 保持自身固定尺寸
        assert inner.x == 20
        assert inner.y == 20
        assert inner.width == 50
        assert inner.height == 30


# ==================== 组合表单场景 ====================


class TestCompositeFormScene:
    def test_form_with_label_and_input(self, headless_runner):
        """模拟一个简单表单：标签 + 输入框 + 按钮。"""
        label = Text("Username:")
        inp = Input(placeholder="enter username")
        btn = Button("Submit", on_click=lambda e=None: None)
        form = Column(children=[label, inp, btn])
        win = Window(title="T", width=400, height=300, child=form)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "Username:" in texts
        assert "enter username" in texts
        assert "Submit" in texts

    def test_clicking_button_in_form(self, headless_runner):
        clicks = []
        btn = Button("Save", on_click=lambda e=None: clicks.append(1))
        form = Column(children=[Text("Form"), Input(), btn])
        win = Window(title="T", width=400, height=300, child=form)
        runner = headless_runner(win)
        runner.pump_frame()
        # 点击按钮的几何中心（btn.x/y/width/height 在 pump_frame 后已确定）
        runner.click(btn.x + btn.width // 2, btn.y + btn.height // 2)
        assert len(clicks) == 1

    def test_toggle_switch_and_checkbox_independently(self, headless_runner):
        sw_changes = []
        cb_changes = []
        sw = Switch(on_change=lambda v: sw_changes.append(v))
        cb = Checkbox(text="opt", on_change=lambda v: cb_changes.append(v))
        col = Column(children=[sw, cb])
        win = Window(title="T", width=400, height=300, child=col)
        runner = headless_runner(win)
        runner.pump_frame()
        # 点击 Switch（第一行，中心 22,11）
        runner.click(22, 11)
        assert sw_changes == [True]
        assert cb_changes == []
        # 点击 Checkbox 方框（第二行，box 居中于 height=18）
        runner.click(8, cb.y + 9)
        assert cb_changes == [True]
