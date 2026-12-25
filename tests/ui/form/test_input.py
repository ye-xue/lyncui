from lyncui.ui import BoxConstraints, Input
from lyncui.ui.enums import InputType


class TestInput:
    def test_default(self):
        inp = Input()
        assert inp.value == ""
        assert inp.placeholder == ""
        assert inp.max_length is None
        assert inp.type == InputType.TEXT
        assert inp.password is False
        assert inp.multiline is False
        assert inp.read_only is False

    def test_with_text(self):
        inp = Input(value="hello")
        assert inp.value == "hello"

    def test_with_placeholder(self):
        inp = Input(placeholder="请输入")
        assert inp.placeholder == "请输入"

    def test_password_type(self):
        inp = Input(type=InputType.PASSWORD)
        assert inp.type == InputType.PASSWORD
        assert inp.password is True

    def test_password_type_string(self):
        inp = Input(type="password")
        assert inp.type == InputType.PASSWORD
        assert inp.password is True

    def test_textarea_type(self):
        inp = Input(type=InputType.TEXTAREA)
        assert inp.type == InputType.TEXTAREA
        assert inp.multiline is True

    def test_default_height(self):
        from lyncui.theme import theme_manager
        inp = Input()
        assert inp.effective_height == theme_manager.current_theme.height_default

    def test_custom_font_size(self):
        inp = Input(font_size=20)
        assert inp.font_size == 20

    def test_custom_border_radius(self):
        inp = Input(border_radius=8)
        assert inp.border_radius == 8

    def test_custom_padding(self):
        inp = Input(padding_x=20, padding_y=10)
        assert inp._padding_x == 20
        assert inp._padding_y == 10

    def test_padding_getter_returns_raw_value(self):
        """T4.5：padding_x/y getter 返回写入值（未设置时 None），生效值走 effective_*"""
        inp = Input()
        assert inp.padding_x is None
        assert inp.padding_y is None
        assert inp.effective_padding_x > 0
        assert inp.effective_padding_y > 0

        inp.padding_x = 20
        inp.padding_y = 10
        assert inp.padding_x == 20
        assert inp.padding_y == 10
        assert inp.effective_padding_x == 20
        assert inp.effective_padding_y == 10

        inp.padding_x = None
        assert inp.padding_x is None
        assert inp.effective_padding_x > 0

    def test_max_length(self):
        inp = Input(max_length=100)
        assert inp.max_length == 100

    def test_input_type_setter(self):
        inp = Input()
        assert inp.type == InputType.TEXT
        inp.type = InputType.PASSWORD
        assert inp.type == InputType.PASSWORD
        assert inp.password is True

    def test_layout(self):
        inp = Input(value="测试")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = inp.layout(constraints)
        assert w > 0
        assert h > 0


class TestInputImePosition:
    """回归：IME 光标区域必须通过 root.set_ime_cursor_area 设置（而非已移除的 root.wm）

    UI Window 重构后 wm 更名为 _platform_window，input.py 旧的 root.wm 引用
    导致 AttributeError 被吞掉，IME 位置从未设置、候选窗显示在系统默认位置。
    """

    class _FakeRenderer:
        def create_measure_context(self, hwnd):
            from unittest.mock import MagicMock

            ctx = MagicMock()
            ctx.measure_text = lambda text, font: (len(str(text)) * 7, 12)
            return ctx

        def release_measure_context(self, hwnd, ctx):
            pass

    class _FakeRoot:
        _is_window = True

        def __init__(self):
            self.hwnd = 12345
            self._renderer = TestInputImePosition._FakeRenderer()
            self.ime_calls = []
            self.width = 800
            self.height = 600
            self.offset_x = 0.0
            self.offset_y = 0.0
            self.parent = None

        @property
        def renderer(self):
            return self._renderer

        def set_ime_cursor_area(self, x, y, width, height):
            self.ime_calls.append((x, y, width, height))

    @staticmethod
    def _attach(inp, root):
        inp.parent = root
        root._children = [inp]
        # 测试环境存在全局 current window，需显式劫持 get_root_window
        inp.get_root_window = lambda: root

    def test_single_line_calls_root_not_wm(self):
        root = self._FakeRoot()
        inp = Input(placeholder="测试", font_size=14)
        inp._padding_x = 11
        inp._padding_y = 5
        inp.width = 760
        inp.height = 40
        inp.scroll_offset_x = 0
        inp.scroll_offset_y = 0
        inp.offset_x = 20.0
        inp.offset_y = 80.0
        self._attach(inp, root)

        inp._set_ime_window_position()

        # 必须经由 root.set_ime_cursor_area（而非不存在的 root.wm）
        assert len(root.ime_calls) == 1
        x, y, w, h = root.ime_calls[0]
        assert x == 20 + 11, x  # 空文本光标局部 x = padding_x
        assert y == 80 + (40 - 12) // 2, y  # 单行垂直居中

    def test_multiline_wrapped_uses_visual_line(self):
        root = self._FakeRoot()
        long_text = "一二三四五六七八九十" * 20  # 200 汉字，必换行
        inp = Input(value=long_text, type=InputType.TEXTAREA, font_size=14)
        inp._padding_x = 11
        inp._padding_y = 5
        inp.width = 200
        inp.height = 120
        inp.scroll_offset_x = 0
        inp.scroll_offset_y = 0
        inp.offset_x = 20.0
        inp.offset_y = 80.0
        inp.cursor_pos = 40
        self._attach(inp, root)

        inp._set_ime_window_position()

        assert len(root.ime_calls) == 1
        _, y, _, _ = root.ime_calls[0]
        # area_y 基于视觉行号（与渲染一致），而非内容行号
        assert y == 80 + 5 + 1 * 14, y


class TestInputTextareaScrollbar:
    """回归：多行输入框滚动条

    1. 滚轮步进必须归一化（±120/格 → 2 行字高/格），否则一步滚到顶/底
    2. 点击滑块必须按实际渲染位置判定，滚动后滑块不在轨道顶部
    """
    @staticmethod
    def _make_textarea(text, height=100, font_size=14, padding_y=5):
        from lyncui.ui.layouts.scrollbar import Scrollbar

        inp = Input(value=text, type=InputType.TEXTAREA, font_size=font_size)
        inp._padding_x = 11
        inp._padding_y = padding_y
        inp.width = 760
        inp.height = height
        inp.scroll_offset_y = 0
        inp._line_height = 16
        inp._cached_content_height = 0
        inp._scrollbar = Scrollbar()
        return inp

    def test_wheel_step_normalized(self):
        from types import SimpleNamespace

        from lyncui.core.events import EventType, MouseInputEvent

        text = "\n".join([f"第{i}行内容" for i in range(30)])
        inp = self._make_textarea(text)
        inp.scroll_offset_y = 50
        inp.hit_test = lambda x, y: True

        ev = MouseInputEvent(EventType.MOUSE_WHEEL, SimpleNamespace(x=100, y=50, wheel_delta=120))
        inp._handle_mouse_wheel(ev)
        assert inp.scroll_offset_y == 50 - 14 * 2, inp.scroll_offset_y  # 一格 28px

        ev = MouseInputEvent(EventType.MOUSE_WHEEL, SimpleNamespace(x=100, y=50, wheel_delta=-120))
        inp._handle_mouse_wheel(ev)
        assert inp.scroll_offset_y == 50, inp.scroll_offset_y  # 反向一格恢复

    def test_thumb_grab_uses_rendered_position(self):
        text = "\n".join([f"第{i}行内容" for i in range(30)])
        inp = self._make_textarea(text, height=100)
        content_h = 30 * 16  # 480
        visible_h = max(14, 100 - 5 * 2)  # 90
        max_scroll = content_h - visible_h  # 390
        inp._get_content_height = lambda: content_h
        inp.scroll_offset_y = max_scroll // 2  # 195

        thumb_h = max(20, int(90 * 90 / 480))
        thumb_y = int(inp.scroll_offset_y * (visible_h - thumb_h) / max_scroll)

        # 点击可见滑块中心 → 应进入拖拽
        inp._handle_scrollbar_click(770, inp._padding_y + thumb_y + thumb_h // 2)
        assert inp._is_scrollbar_dragging is True

        # 拖拽 +20px → scroll 应线性增加
        from types import SimpleNamespace

        from lyncui.core.events import EventType, MouseInputEvent

        start_pos = inp._padding_y + thumb_y + thumb_h // 2
        inp._scrollbar_drag_start_pos = start_pos
        inp._scrollbar_drag_start_offset = inp.scroll_offset_y
        old_offset = inp.scroll_offset_y
        ev = MouseInputEvent(EventType.MOUSE_MOVE, SimpleNamespace(x=770, y=start_pos + 20))
        inp._handle_scrollbar_drag(ev)
        expected_delta = int(20 / (visible_h - thumb_h) * max_scroll)
        assert inp.scroll_offset_y == old_offset + expected_delta, inp.scroll_offset_y

    def test_track_click_is_page_jump(self):
        text = "\n".join([f"第{i}行内容" for i in range(30)])
        inp = self._make_textarea(text, height=100)
        content_h = 30 * 16
        inp._get_content_height = lambda: content_h
        inp.scroll_offset_y = 0

        # 点击 thumb(高 20) 下方的轨道空白处 → 页跳转而非拖拽
        inp._handle_scrollbar_click(770, inp._padding_y + 60)
        assert inp._is_scrollbar_dragging is False
        assert inp.scroll_offset_y > 0


class TestInputPasswordMask:
    """回归：密码掩码（单行/多行）

    多行掩码必须保留换行结构，否则文本塌缩成一行。
    """

    def test_textarea_password_mask_preserves_newlines(self):
        inp = Input(value="ab\ncd", type=InputType.TEXTAREA)
        inp.password = True
        inp.password_visible = False
        assert inp._get_display_text() == "••\n••"

    def test_textarea_password_mask_keeps_length(self):
        inp = Input(value="hello\nworld", type=InputType.TEXTAREA)
        inp.password = True
        inp.password_visible = False
        assert len(inp._get_display_text()) == len(inp.value)

    def test_show_password_unmasks_textarea(self):
        inp = Input(value="ab\ncd", type=InputType.TEXTAREA)
        inp.password = True
        inp.password_visible = True
        assert inp._get_display_text() == "ab\ncd"


class TestInputFocusCallbacks:
    """回归：用户 on_focus/on_blur 回调只触发一次

    基类 `_auto_register_convenience_callbacks` 已注册回调，
    `set_focus` 不允许再手动调用内部处理器造成重复触发。
    """

    class _FakeRoot:
        _is_window = True

        def __init__(self):
            from lyncui.core.focus_manager import FocusManager

            self.focus_manager = FocusManager(window=None)

    @staticmethod
    def _attach(inp, root):
        inp.parent = root
        root._children = [inp]
        inp.get_root_window = lambda: root

    def test_on_focus_and_blur_called_once(self):
        root = self._FakeRoot()
        calls = []
        inp = Input(on_focus=lambda e=None: calls.append("focus"), on_blur=lambda e=None: calls.append("blur"))
        self._attach(inp, root)

        inp.set_focus(True)
        assert calls == ["focus"]
        assert inp.focused is True

        inp.set_focus(True)  # 已聚焦：不应重复触发
        assert calls == ["focus"]

        inp.set_focus(False)
        assert calls == ["focus", "blur"]
        assert inp.focused is False

        inp.set_focus(False)  # 已失焦：不应重复触发
        assert calls == ["focus", "blur"]

    def test_focus_event_dispatch_calls_once(self):
        """FocusManager 直接派发 FOCUS_IN 时也只触发一次。"""
        root = self._FakeRoot()
        calls = []
        inp = Input(on_focus=lambda e=None: calls.append("focus"))
        self._attach(inp, root)

        root.focus_manager.request_focus(inp)
        assert calls == ["focus"]
        assert inp.focused is True


class TestInputHoverButtons:
    """回归：hover 在 clear / password_toggle 之间切换时逐按钮翻转"""

    @staticmethod
    def _hover(inp, x, y):
        from types import SimpleNamespace

        inp._handle_mouse_move(SimpleNamespace(mouse=SimpleNamespace(x=x, y=y), local_x=x, local_y=y))

    def _make(self):
        inp = Input(value="secret", type=InputType.PASSWORD, allow_clear=True, visibility_toggle=True)
        inp.width = 200
        inp.height = 32
        return inp

    def test_hover_moves_between_clear_and_toggle(self):
        inp = self._make()
        clear_rect = inp._clear_btn_rect()
        toggle_rect = inp._toggle_btn_rect()
        assert clear_rect is not None and toggle_rect is not None
        cy = inp.height / 2
        clear_x = clear_rect[0] + clear_rect[2] / 2
        toggle_x = toggle_rect[0] + toggle_rect[2] / 2

        self._hover(inp, clear_x, cy)
        assert inp._clear_btn_hovered is True
        assert inp._toggle_btn_hovered is False

        self._hover(inp, toggle_x, cy)
        assert inp._clear_btn_hovered is False
        assert inp._toggle_btn_hovered is True

        self._hover(inp, 100, cy)
        assert inp._clear_btn_hovered is False
        assert inp._toggle_btn_hovered is False


class TestInputTextClamp:
    """回归：程序化缩短 text 时光标/选区不越界"""

    def test_programmatic_shrink_clamps_cursor_and_selection(self):
        inp = Input(value="hello world")
        inp.cursor_pos = 11
        inp.selection_start = 0
        inp.selection_end = 11
        inp.value = "hi"
        assert inp.cursor_pos == 2
        assert inp.selection_start == -1
        assert inp.selection_end == -1

    def test_programmatic_shrink_resets_partial_selection(self):
        inp = Input(value="hello world")
        inp.cursor_pos = 3
        inp.selection_start = 0
        inp.selection_end = 5
        inp.value = "hi"
        assert inp.cursor_pos == 2
        # 选区任一端越界 → 整体重置，避免残留半截选区
        assert inp.selection_start == -1
        assert inp.selection_end == -1

    def test_reactive_text_shrink_clamps(self):
        from lyncui.core import create_signal

        text_signal, set_text = create_signal("hello")
        inp = Input(value=text_signal)
        inp.cursor_pos = 5
        set_text("hi")
        assert inp.value == "hi"
        assert inp.cursor_pos == 2


class TestInputImeParams:
    """回归：ime_allowed / ime_purpose 构造参数不被内部默认值覆盖"""

    def test_ime_allowed_false_kept(self):
        inp = Input(ime_allowed=False)
        assert inp.ime_allowed is False

    def test_ime_purpose_kept(self):
        from lyncui.core.events import ImePurpose

        inp = Input(ime_purpose=ImePurpose.PASSWORD)
        assert inp.ime_purpose == ImePurpose.PASSWORD


class TestInputHeightOverride:
    """回归：height 构造参数走 preferred_height 通道，具体值优先于 size 档位"""

    def test_explicit_height(self):
        inp = Input(height=48)
        assert inp.effective_height == 48

    def test_explicit_height_beats_size(self):
        inp = Input(size="large", height=50)
        assert inp.effective_height == 50

    def test_layout_clamps_height_to_constraints(self):
        inp = Input(height=48)
        w, h = inp.layout(BoxConstraints(0, 500, 0, 30))
        assert h == 30

    def test_textarea_respects_max_height_constraint(self):
        inp = Input(value="a\nb\nc\nd", type="textarea", resizable=True, auto_size={"min_rows": 4})
        _, h = inp.layout(BoxConstraints(0, 500, 0, 50))
        assert h <= 50

    def test_textarea_explicit_height_is_floor(self):
        inp = Input(value="a", type="textarea", height=100)
        _, h = inp.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 100


class TestInputResizable:
    """拖拽调高：resizable 与 auto_size 互斥（对齐 antd autoSize 时 resize: none）"""

    @staticmethod
    def _drag(inp, dy: float):
        from types import SimpleNamespace

        x = inp.width - 5
        y = inp.height - 5
        down = SimpleNamespace(
            mouse=SimpleNamespace(x=x, y=y, button="left", shift=False),
            local_x=x,
            local_y=y,
            stop_propagation=lambda: None,
        )
        inp._handle_mouse_down(down)
        moved = SimpleNamespace(
            mouse=SimpleNamespace(x=x, y=y + dy),
            local_x=x,
            local_y=y + dy,
            stop_propagation=lambda: None,
        )
        inp._handle_mouse_move(moved)
        inp._handle_mouse_up(moved)

    def test_drag_resize_grows_height(self):
        inp = Input(type="textarea", resizable=True)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        start = inp.height
        self._drag(inp, 40)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        assert inp.height == start + 40

    def test_auto_size_disables_drag_resize(self):
        inp = Input(type="textarea", resizable=True, auto_size={"min_rows": 2})
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        start = inp.height
        assert inp._resize_enabled is False
        self._drag(inp, 40)
        assert inp._resize_dragging is False
        assert inp._resize_height is None
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        assert inp.height == start

    def test_drag_resize_shrinks_below_content_height(self):
        inp = Input(value="a\nb\nc\nd\ne", type="textarea", resizable=True)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        start = inp.height
        self._drag(inp, -30)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        assert inp.height == start - 30

    def test_drag_resize_clamped_to_one_row(self):
        inp = Input(value="a\nb\nc\nd\ne", type="textarea", resizable=True)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        self._drag(inp, -1000)
        inp.layout(BoxConstraints(0, 500, 0, 1000))
        min_h = inp._calc_line_height() + inp.effective_padding_y * 2
        assert inp.height == min_h

    def test_auto_size_off_restores_resize(self):
        inp = Input(type="textarea", resizable=True, auto_size={"min_rows": 2})
        assert inp._resize_enabled is False
        inp.auto_size = False
        assert inp._resize_enabled is True


class TestInputScrollbarLayout:
    """回归：滚动条子组件在 layout 阶段完成定位（render 不再 set_bounds）"""

    def test_scrollbar_bounds_set_in_layout(self):
        inp = Input(value="a\nb\nc", type="textarea")
        inp.width = 200
        inp.height = 100
        inp.layout(BoxConstraints(0, 200, 0, 100))
        sb = inp._scrollbar
        assert sb is not None
        margin = inp.effective_padding_y
        assert sb.offset_x == 200 - sb.fixed_size - 3
        assert sb.offset_y == margin
        assert sb.width == sb.fixed_size
        assert sb.height == inp.height - margin * 2

    def test_hit_scrollbar_matches_layout_bounds(self):
        inp = Input(value="a\nb\nc", type="textarea")
        inp.width = 200
        inp.height = 100
        inp.layout(BoxConstraints(0, 200, 0, 100))
        sb = inp._scrollbar
        cx = sb.offset_x + sb.fixed_size / 2
        cy = sb.offset_y + sb.height / 2
        assert inp._hit_scrollbar(cx, cy) is True


class TestInputUndoRedo:
    """回归：Ctrl+Z / Ctrl+Y 撤销重做"""

    def test_undo_redo_insertions(self):
        inp = Input()
        inp._insert_text("a")
        inp._insert_text("b")
        inp._insert_text("c")
        assert inp.value == "abc"

        inp._undo()
        assert inp.value == "ab"
        inp._redo()
        assert inp.value == "abc"

    def test_undo_backspace(self):
        inp = Input(value="hello")
        inp.cursor_pos = 5
        inp._handle_backspace()
        assert inp.value == "hell"
        inp._undo()
        assert inp.value == "hello"
        assert inp.cursor_pos == 5

    def test_undo_clear(self):
        inp = Input(value="hello")
        inp._clear_text()
        assert inp.value == ""
        inp._undo()
        assert inp.value == "hello"

    def test_new_edit_clears_redo_stack(self):
        inp = Input()
        inp._insert_text("a")
        inp._insert_text("b")
        inp._undo()
        assert inp.value == "a"
        inp._insert_text("c")
        assert inp.value == "ac"
        inp._redo()  # redo 栈已清空
        assert inp.value == "ac"

    def test_undo_empty_stack_is_noop(self):
        inp = Input(value="hello")
        inp._undo()
        assert inp.value == "hello"

    def test_ctrl_z_and_ctrl_y_key_binding(self):
        from types import SimpleNamespace

        inp = Input()
        inp.focused = True
        inp._insert_text("a")
        inp._insert_text("b")

        inp._handle_key_down(SimpleNamespace(key=SimpleNamespace(key_name="Z", shift=False, ctrl=True)))
        assert inp.value == "a"

        inp._handle_key_down(SimpleNamespace(key=SimpleNamespace(key_name="Y", shift=False, ctrl=True)))
        assert inp.value == "ab"

        # Ctrl+Shift+Z 也是重做（redo 栈空时为 no-op）
        inp._handle_key_down(SimpleNamespace(key=SimpleNamespace(key_name="Z", shift=True, ctrl=True)))
        assert inp.value == "ab"


class TestInputWordAndLineNavigation:
    """回归：按词移动、Shift 扩展选区、textarea Home/End 行语义"""

    def test_ctrl_left_right_word_move(self):
        inp = Input(value="foo bar baz")
        inp.cursor_pos = len(inp.value)
        inp._move_cursor_left(word=True)
        assert inp.cursor_pos == 8
        inp._move_cursor_left(word=True)
        assert inp.cursor_pos == 4
        inp._move_cursor_right(word=True)
        assert inp.cursor_pos == 8

    def test_ctrl_shift_word_selection(self):
        inp = Input(value="foo bar")
        inp.cursor_pos = 7
        inp._move_cursor_left(shift=True, word=True)
        assert inp.selection_start == 7
        assert inp.selection_end == 4
        assert inp.cursor_pos == 4

    def test_shift_up_down_extends_selection(self):
        inp = Input(value="ab\ncd", type=InputType.TEXTAREA)
        inp.cursor_pos = 4
        inp._move_cursor_up(shift=True)
        assert inp.cursor_pos == 1
        assert inp.selection_start == 4
        assert inp.selection_end == 1

        inp._move_cursor_down(shift=True)
        assert inp.cursor_pos == 4
        assert inp.selection_start == 4
        assert inp.selection_end == 4

    def test_textarea_home_end_are_line_scoped(self):
        inp = Input(value="ab\ncd", type=InputType.TEXTAREA)
        inp.cursor_pos = 4
        inp._move_cursor_home()
        assert inp.cursor_pos == 3
        inp._move_cursor_end()
        assert inp.cursor_pos == 5

    def test_textarea_ctrl_home_end_are_document_scoped(self):
        inp = Input(value="ab\ncd", type=InputType.TEXTAREA)
        inp.cursor_pos = 4
        inp._move_cursor_home(ctrl=True)
        assert inp.cursor_pos == 0
        inp._move_cursor_end(ctrl=True)
        assert inp.cursor_pos == len(inp.value)

    def test_single_line_home_end_are_document_scoped(self):
        inp = Input(value="hello")
        inp.cursor_pos = 3
        inp._move_cursor_home()
        assert inp.cursor_pos == 0
        inp._move_cursor_end()
        assert inp.cursor_pos == 5


class TestInputWordLimit:
    """回归：show_word_limit 字数统计"""

    def test_word_limit_text(self):
        inp = Input(value="ab", max_length=10, show_count=True)
        assert inp._word_limit_text() == "2/10"

    def test_word_limit_disabled_or_unlimited(self):
        assert Input(value="ab", max_length=10)._word_limit_text() == ""
        assert Input(value="ab", show_count=True)._word_limit_text() == ""

    def test_word_limit_reserves_text_width(self):
        inp = Input(value="ab", max_length=10, show_count=True)
        inp.width = 200
        inp.height = 32
        inp.layout(BoxConstraints(0, 200, 0, 32))
        assert inp._text_right() < inp.width - inp.effective_padding_x


class TestInputRightSlotOrder:
    """回归：右侧元素标准排列（对齐 EP）：clear → suffix → toggle → count，count 恒最右"""

    @staticmethod
    def _make_full():
        from lyncui.ui import Text

        inp = Input(
            value="secret",
            type=InputType.PASSWORD,
            allow_clear=True,
            visibility_toggle=True,
            max_length=20,
            show_count=True,
            suffix=Text("kg"),
        )
        inp.width = 320
        inp.height = 32
        inp.layout(BoxConstraints(0, 320, 0, 32))
        return inp

    def test_standard_order(self):
        inp = self._make_full()
        kinds = [kind for kind, _x, _w in inp._right_slots()]
        assert kinds == ["clear", "suffix", "toggle", "count"]

    def test_gaps_and_right_alignment(self):
        inp = self._make_full()
        by_kind = {kind: (x, w) for kind, x, w in inp._right_slots()}
        clear_x, clear_w = by_kind["clear"]
        suffix_x, suffix_w = by_kind["suffix"]
        toggle_x, toggle_w = by_kind["toggle"]
        count_x, count_w = by_kind["count"]

        assert abs(suffix_x - (clear_x + clear_w + inp._control_gap)) < 1e-6
        assert abs(toggle_x - (suffix_x + suffix_w + inp._control_gap)) < 1e-6
        assert abs(count_x - (toggle_x + toggle_w + inp._control_gap)) < 1e-6
        # 计数右边缘对齐内边距（最右）
        assert abs((count_x + count_w) - (inp.width - inp.effective_padding_x)) < 1e-6

    def test_clear_slot_reserved_when_empty(self):
        inp = Input(allow_clear=True)
        inp.width = 200
        inp.height = 32
        inp.layout(BoxConstraints(0, 200, 0, 32))

        # 槽位始终预留，但按钮不可见
        kinds = [kind for kind, _x, _w in inp._right_slots()]
        assert "clear" in kinds
        assert inp._clear_btn_rect() is None

        # 输入首个字符时文本边界不跳动
        right_before = inp._text_right()
        inp.value = "a"
        assert inp._text_right() == right_before

    def test_toggle_is_right_of_clear(self):
        inp = Input(value="secret", type=InputType.PASSWORD, allow_clear=True, visibility_toggle=True)
        inp.width = 200
        inp.height = 32
        clear_rect = inp._clear_btn_rect()
        toggle_rect = inp._toggle_btn_rect()
        assert clear_rect is not None and toggle_rect is not None
        assert clear_rect[0] + clear_rect[2] <= toggle_rect[0]


class TestInputOnClear:
    """回归：on_clear 回调"""

    def test_on_clear_fired(self):
        calls = []
        inp = Input(value="hello", on_clear=lambda: calls.append(True))
        inp._clear_text()
        assert inp.value == ""
        assert calls == [True]

    def test_on_clear_not_fired_when_empty(self):
        calls = []
        inp = Input(value="", on_clear=lambda: calls.append(True))
        inp._clear_text()
        assert calls == []


class TestInputAutosize:
    """回归：auto_size 高度随内容自适应（受 min_rows/max_rows 约束）"""

    @staticmethod
    def _layout_height(**kwargs):
        inp = Input(type=InputType.TEXTAREA, **kwargs)
        _, h = inp.layout(BoxConstraints(0, 500, 0, 500))
        return h

    def test_autosize_grows_with_lines(self):
        inp = Input(type=InputType.TEXTAREA, auto_size=True, value="a")
        _, h1 = inp.layout(BoxConstraints(0, 500, 0, 500))
        line_h = inp._calc_line_height()

        inp.value = "a\nb\nc"
        _, h3 = inp.layout(BoxConstraints(0, 500, 0, 500))
        assert h3 == h1 + 2 * line_h

    def test_autosize_respects_min_and_max_lines(self):
        h_min = self._layout_height(value="a", auto_size={"min_rows": 3})
        assert h_min == self._layout_height(value="a\nb\nc", auto_size=True)
        h_max = self._layout_height(value="a\nb\nc\nd", auto_size={"max_rows": 2})
        assert h_max == self._layout_height(value="a\nb", auto_size=True)

    def test_autosize_ignores_explicit_height(self):
        h_auto = self._layout_height(value="a", auto_size=True)
        h_fixed = self._layout_height(value="a", height=100)
        assert h_auto < h_fixed


class TestInputPrefixSuffix:
    """回归：prefix/suffix 布局与命中测试"""

    def _make(self):
        from lyncui.ui import Text

        prefix = Text("$")
        suffix = Text("kg")
        inp = Input(value="x", prefix=prefix, suffix=suffix)
        inp.width = 240
        inp.height = 32
        inp.layout(BoxConstraints(0, 240, 0, 32))
        return inp, prefix, suffix

    def test_prefix_suffix_are_children_and_positioned(self):
        inp, prefix, suffix = self._make()
        assert prefix in inp.children
        assert suffix in inp.children
        assert prefix.offset_x == inp.effective_padding_x
        assert suffix.offset_x > prefix.offset_x
        # 文本原点在 prefix 之后
        assert inp._text_left() > inp.effective_padding_x

    def test_prefix_suffix_hit_testing(self):
        inp, prefix, suffix = self._make()
        assert inp.find_component_at(prefix.offset_x + 1, prefix.offset_y + 1) is prefix
        assert inp.find_component_at(suffix.offset_x + 1, suffix.offset_y + 1) is suffix

    def test_suffix_avoids_right_buttons(self):
        from lyncui.ui import Text

        inp = Input(value="secret", type=InputType.PASSWORD, visibility_toggle=True, suffix=Text("kg"))
        inp.width = 240
        inp.height = 32
        inp.layout(BoxConstraints(0, 240, 0, 32))
        toggle_rect = inp._toggle_btn_rect()
        assert toggle_rect is not None
        assert inp.suffix.offset_x + inp.suffix.width <= toggle_rect[0]

    def test_replacing_prefix_unregisters_old_child(self):
        from lyncui.ui import Text

        old = Text("$")
        inp = Input(value="x", prefix=old)
        new = Text("€")
        inp.prefix = new
        assert old not in inp.children
        assert new in inp.children
        assert inp.prefix is new
