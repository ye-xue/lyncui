"""测试 Text 文本组件"""

from unittest.mock import MagicMock

from lyncui.core.text_utils import get_cluster_boundaries, split_into_clusters
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Row, SizedBox, Window
from lyncui.ui.display.text import Text
from lyncui.ui.enums import TextType


class TestText:
    def test_default(self):
        t = Text()
        assert t.text == ""
        assert t.type is None
        assert t.font_size is None
        assert t.effective_font_size == theme_manager.current_theme.font_size_base
        assert t.strong is False
        assert t.italic is False
        assert t.selectable is True
        assert t.max_width is None
        assert t.wrap is False

    def test_with_text(self):
        t = Text(text="Hello World")
        assert t.text == "Hello World"

    def test_text_setter(self):
        t = Text(text="原始")
        assert t.text == "原始"
        t.text = "修改后"
        assert t.text == "修改后"

    def test_explicit_primary_color(self):
        t = Text(color="primary")
        assert t.type is None
        assert t.effective_color == theme_manager.current_theme.primary

    def test_type_string(self):
        t = Text(type="success")
        assert t.type == TextType.SUCCESS

    def test_type_setter(self):
        t = Text()
        t.type = "danger"
        assert t.type == TextType.DANGER
        t.type = TextType.WARNING
        assert t.type == TextType.WARNING
        t.type = None
        assert t.type is None

    def test_font_size(self):
        t = Text(font_size=20)
        assert t.font_size == 20

    def test_font_size_setter(self):
        t = Text()
        t._font_size = 24
        assert t.font_size == 24

    def test_default_font_size(self):
        t = Text()
        # font_size 默认 None，effective_font_size 从主题解析（§17）
        assert t.font_size is None
        assert t.effective_font_size == theme_manager.current_theme.font_size_base

    def test_strong(self):
        t = Text(strong=True)
        assert t.strong is True

    def test_strong_setter(self):
        t = Text()
        t.strong = True
        assert t.strong is True

    def test_italic(self):
        t = Text(italic=True)
        assert t.italic is True
        assert t._get_font().italic is True

    def test_italic_setter(self):
        t = Text()
        t.italic = True
        assert t.italic is True
        assert t._get_font().italic is True

    def test_tertiary_type(self):
        t = Text(type="tertiary")
        assert t.type == TextType.TERTIARY
        assert t.effective_color == theme_manager.current_theme.text_tertiary

    def test_tertiary_color_token(self):
        t = Text(color="tertiary")
        assert t.effective_color == theme_manager.current_theme.text_tertiary

    def test_disabled_type(self):
        t = Text(type="disabled")
        assert t.type == TextType.DISABLED
        assert t.effective_color == theme_manager.current_theme.text_disabled

    def test_disabled_color_token(self):
        t = Text(color="disabled")
        assert t.effective_color == theme_manager.current_theme.text_disabled

    def test_max_width(self):
        t = Text(max_width=200)
        assert t.max_width == 200

    def test_max_width_setter(self):
        t = Text()
        t.max_width = 150
        assert t.max_width == 150

    def test_wrap(self):
        t = Text(wrap=True)
        assert t.wrap is True

    def test_wrap_setter(self):
        t = Text()
        t.wrap = True
        assert t.wrap is True

    def test_not_selectable(self):
        t = Text(selectable=False)
        assert t.selectable is False

    def test_layout_returns_reasonable_size(self):
        t = Text(text="测试文本")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_empty_text(self):
        t = Text()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_layout_respects_max_width(self):
        t = Text(text="这是一段较长的测试文本，用于验证布局")
        constraints = BoxConstraints(0, 100, 0, 500)
        w, h = t.layout(constraints)
        assert w <= 100

    def test_layout_small_text(self):
        t = Text(text="A")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_respects_min_width(self):
        t = Text(text="测试")
        constraints = BoxConstraints(min_width=100, max_width=500, min_height=20, max_height=500)
        w, h = t.layout(constraints)
        assert w >= 100
        assert h >= 20

    def test_get_preferred_size(self):
        t = Text(text="Hello")
        pref = t.get_preferred_size()
        assert len(pref) == 2
        assert pref[0] >= 0
        assert pref[1] >= 0

    def test_line_height_default_none(self):
        t = Text(text="A")
        assert t.line_height is None

    def test_line_height_overrides_multiline_height(self):
        """显式 line_height：多行高度 = line_height × 行数（覆盖实测/估算行高）。"""
        t = Text(text="第一行\n第二行\n第三行", line_height=30)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert h == 90

    def test_line_height_change_invalidates_layout_cache(self):
        t = Text(text="A\nB", line_height=20)
        constraints = BoxConstraints(0, 500, 0, 500)
        _, h1 = t.layout(constraints)
        assert h1 == 40
        t.line_height = 26
        _, h2 = t.layout(constraints)
        assert h2 == 52

    def test_line_height_none_keeps_previous_behavior(self):
        """未指定 line_height 时不改变原有高度路径（估算行高）。"""
        t = Text(text="A\nB")
        constraints = BoxConstraints(0, 500, 0, 500)
        _, h = t.layout(constraints)
        assert h > 0
        assert h != 2 * 22  # 非显式行高时不做统一覆盖

    def test_line_height_single_line(self):
        t = Text(text="一行", line_height=24)
        constraints = BoxConstraints(0, 500, 0, 500)
        _, h = t.layout(constraints)
        assert h == 24

    def test_custom_font_size(self):
        t = Text(text="小", font_size=12)
        constraints = BoxConstraints(0, 500, 0, 500)
        t.layout(constraints)
        assert t.font_size == 12

    def test_all_types(self):
        for ct in TextType:
            t = Text(text=ct.name, type=ct)
            assert t.type == ct

    def test_long_text_estimated_size(self):
        t = Text(text="A" * 100)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_mixed_chinese_english(self):
        t = Text(text="Hello 世界 Test 测试")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_get_preferred_size_after_layout(self):
        t = Text(text="测试")
        constraints = BoxConstraints(0, 500, 0, 500)
        w1, h1 = t.layout(constraints)
        pref = t.get_preferred_size()
        assert pref[0] >= 0


class TestWrapText:
    """测试 _wrap_text_with_renderer 的换行逻辑"""

    def test_wrap_text_narrow_max_width(self):
        """窄 max_width 下中文文本应正确换行"""
        t = Text(text="这是一段很长的中文测试文本", wrap=True)
        mock_renderer = MagicMock()

        def fake_measure(text, font):
            w = 0
            for ch in text:
                if "\u4e00" <= ch <= "\u9fff":
                    w += 14
                else:
                    w += 8
            return (w, 16)

        mock_renderer.measure_text = fake_measure
        lines = t._wrap_text_with_renderer(mock_renderer, t.text, 60)
        # 每个中文字符约 14px（font_size=14），60px 约放 4 个字
        assert len(lines) >= 3, f"应在窄宽度下换行，实际行数: {len(lines)}"

    # ---- 其余换行场景 ----

    def test_wrap_text_with_renderer_long_word_between_spaces(self):
        """中文夹杂空格时，长段中文应被逐字符拆分，不溢出"""
        t = Text(text="短词 这是一段很长的中文文本测试内容超过最大宽度限制", wrap=True)
        mock_renderer = MagicMock()

        def fake_measure(text, font):
            w = 0
            for ch in text:
                if "\u4e00" <= ch <= "\u9fff":
                    w += 14
                else:
                    w += 8
            return (w, 16)

        mock_renderer.measure_text = fake_measure
        lines = t._wrap_text_with_renderer(mock_renderer, t.text, 100)
        for line in lines:
            if line:
                w, _ = fake_measure(line, None)
                assert w <= 100, f"行 '{line}' 宽度 {w} 超出 100"

    def test_wrap_text_with_renderer_demo_dialog_content(self):
        """演示文本：中文 + 空格 + 英文混合，应正确换行"""
        text = (
            "这是一段很长的内容文本，用于演示 Dialog 对话框的自动换行功能。"
            "当内容文本超过对话框的可用宽度时，Text 组件会自动将文本折行显示，"
            "确保所有内容都能完整展示而不会被截断或溢出。"
            "这个特性对于显示详细说明、错误信息、操作提示等场景非常实用。"
        )
        t = Text(text=text, wrap=True)
        mock_renderer = MagicMock()

        def fake_measure(text, font):
            w = 0
            for ch in text:
                if "\u4e00" <= ch <= "\u9fff":
                    w += 14
                else:
                    w += 8
            return (w, 16)

        mock_renderer.measure_text = fake_measure
        lines = t._wrap_text_with_renderer(mock_renderer, t.text, 380)
        for line in lines:
            if line:
                w, _ = fake_measure(line, None)
                assert w <= 380, f"行 '{line[:20]}...' 宽度 {w} 超出 380"
        assert len(lines) >= 4, f"长文本应产生至少 4 行，实际: {len(lines)}"

    def test_wrap_text_with_renderer_pure_english_long_word(self):
        """纯英文超长单词应被逐字符拆分"""
        t = Text(text="ThisIsAVeryLongWordThatExceedsTheMaximumWidth", wrap=True)
        mock_renderer = MagicMock()

        def fake_measure(text, font):
            w = 0
            for ch in text:
                if "\u4e00" <= ch <= "\u9fff":
                    w += 14
                else:
                    w += 8
            return (w, 16)

        mock_renderer.measure_text = fake_measure
        lines = t._wrap_text_with_renderer(mock_renderer, t.text, 50)
        for line in lines:
            if line:
                w, _ = fake_measure(line, None)
                assert w <= 50, f"行 '{line}' 宽度 {w} 超出 50"
        assert len(lines) > 1, "超长单词应被拆分为多行"

    def test_wrap_long_word_after_space_no_duplicate(self):
        """回归：空格后的超长词换行不得把已输出行再次拼接（demo_text §11 重复行）"""
        text = (
            "这是一段用于演示行高控制的多行文本。通过 line_height 显式指定行高，"
            "可以让多行正文的节奏保持一致，便于与相邻组件对齐。"
        )
        t = Text(text=text, wrap=True)
        mock_renderer = MagicMock()

        def fake_measure(s, font):
            w = sum(14 if "\u4e00" <= ch <= "\u9fff" else 8 for ch in s)
            return (w, 16)

        mock_renderer.measure_text = fake_measure
        spans = []
        lines = t._wrap_text_with_renderer(mock_renderer, text, 360, spans)

        assert len(spans) == len(lines)
        # 每行都是原文按序出现的连续子串（不得重复上一行内容）
        cursor = 0
        for line in lines:
            if line:
                idx = text.find(line, cursor)
                assert idx >= cursor, f"行 {line!r} 未按序匹配原文"
                cursor = idx + len(line)
        # 行内容与记录的原文区间一致
        for (start, end), line in zip(spans, lines):
            assert text[start:end] == line
        assert spans[-1][1] == len(text)


class FakeMeasureContext:
    """模拟渲染器测量上下文：measure_text_cumulative 返回值可配置"""

    def __init__(self, cumulative_fn):
        self._cumulative_fn = cumulative_fn

    def create_measure_context(self, hwnd):
        return self

    def release_measure_context(self, hwnd, context):
        pass

    def measure_text(self, text, font):
        w = sum(20 if ord(ch) > 127 else 10 for ch in text)
        return (w, 16)

    def measure_text_cumulative(self, text, font):
        return self._cumulative_fn(text)


class FakeWindow:
    """模拟根窗口：只提供 measure_context 所需的最小接口"""

    def __init__(self, ctx):
        self.hwnd = 1
        self.renderer = ctx


class TestCursorPosWithEmoji:
    """光标定位回归测试：含多码点 emoji 簇的文本不应崩溃，且对齐簇边界"""

    TEXT = "1\ufe0f\u20e3  基础文本类型"
    # 簇边界（码点索引）：keycap(0~3) + 空格 + 空格 + 6 汉字
    BOUNDARIES = tuple(get_cluster_boundaries(TEXT))

    @staticmethod
    def _per_char_widths(text):
        # 契约要求的形态：每字符一个累积宽度，长度 = len(text) + 1
        widths = [0.0]
        for ch in text:
            widths.append(widths[-1] + (20 if ord(ch) > 127 else 10))
        return widths

    @staticmethod
    def _cluster_widths(text):
        # 修复前的 D2D 形态：每簇一个累积宽度（短于字符数），曾导致 IndexError
        widths = [0.0]
        for _, cluster_text in split_into_clusters(text):
            widths.append(widths[-1] + sum(20 if ord(ch) > 127 else 10 for ch in cluster_text))
        return widths

    def _make_text(self):
        t = Text(text=self.TEXT, font_size=14)
        t.layout(BoxConstraints(0, 1000, 0, 1000))  # 初始化 _lines / _line_spans
        return t

    def _attach(self, t, cumulative_fn):
        t.get_root_window = lambda: FakeWindow(FakeMeasureContext(cumulative_fn))

    def test_no_crash_with_cluster_level_widths(self):
        """回归：簇级宽度（短列表）拖选到文本末尾不应抛 IndexError"""
        t = self._make_text()
        self._attach(t, self._cluster_widths)
        # 模拟从开头拖选到文本右侧任意位置（用户报告的场景）
        for x in (0, 50, 100, 150, 190, 200, 1000):
            pos = t._get_cursor_pos_from_xy(x, 5)
            assert pos in self.BOUNDARIES, f"x={x} 返回 {pos} 不在簇边界 {self.BOUNDARIES}"

    def test_cursor_snaps_to_cluster_boundaries(self):
        """逐字符宽度下光标位置对齐到簇边界（keycap 不可被拆分）"""
        t = self._make_text()
        self._attach(t, self._per_char_widths)

        assert t._get_cursor_pos_from_xy(0, 5) == 0  # 文本开头
        assert t._get_cursor_pos_from_xy(5, 5) == 0  # keycap 内前半 → 簇开头
        assert t._get_cursor_pos_from_xy(45, 5) == 3  # keycap 内后半 → 簇结尾
        assert t._get_cursor_pos_from_xy(55, 5) == 4  # 第一个空格
        assert t._get_cursor_pos_from_xy(65, 5) == 5  # 第二个空格
        assert t._get_cursor_pos_from_xy(1000, 5) == len(self.TEXT)  # 文本末尾

    def test_mouse_drag_does_not_crash(self):
        """模拟拖拽选择事件流（mouse_down → 拖到文本末尾 → mouse_up），不应抛异常"""
        from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
        from lyncui.core.focus_manager import FocusManager

        t = self._make_text()
        window = FakeWindow(FakeMeasureContext(self._cluster_widths))
        window.focus_manager = FocusManager(window=window)
        t.get_root_window = lambda: window

        down = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=5, y=5))
        down.current_target = t
        t._handle_mouse_down(down)
        assert t._is_dragging

        # 拖到文本末尾右侧（修复前此处抛 IndexError）
        move = MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=1000, y=5))
        move.current_target = t
        t._handle_mouse_move(move)
        assert t.has_selection()
        assert t.selection_end == len(self.TEXT)

        up = MouseInputEvent(EventType.MOUSE_UP, MouseEvent(x=1000, y=5))
        up.current_target = t
        t._handle_mouse_up(up)
        assert not t._is_dragging


class TestTextMaxWidth:
    """max_width 参与测量、换行与首选尺寸（2026-11-10 架构审查修复）"""

    LONG = "这是一段很长的中文测试文本用于验证最大宽度限制"

    def test_wrap_uses_max_width(self, headless_runner):
        """父约束宽松时 max_width 仍限制换行宽度"""
        t = Text(text=self.LONG, wrap=True, max_width=60)
        window = Window(title="T", width=400, height=300, child=Row(children=[t]))
        runner = headless_runner(window)
        runner.pump_frame()
        assert t.width <= 60
        assert len(t._lines) > 1

    def test_ellipsis_uses_max_width(self, headless_runner):
        """父约束宽松时 max_width 仍触发省略号截断"""
        t = Text(text=self.LONG, ellipsis=True, max_width=80)
        window = Window(title="T", width=400, height=300, child=Row(children=[t]))
        runner = headless_runner(window)
        runner.pump_frame()
        assert t.width <= 80
        assert t.is_truncated is True

    def test_preferred_size_clamped(self):
        """get_preferred_size 估算值同样受 max_width 约束"""
        t = Text(text=self.LONG, max_width=50)
        pref = t.get_preferred_size()
        assert pref[0] <= 50


class TestTextEllipsis:
    """单行省略号截断（ellipsis=True，供 Select 长选项等场景使用）"""

    LONG_TEXT = "这是一段非常非常长的文本内容需要被截断显示"

    @staticmethod
    def _layout_text(headless_runner, text, width, **kwargs):
        t = Text(text=text, **kwargs)
        window = Window(title="T", width=400, height=200, child=SizedBox(width=width, height=40, child=t))
        runner = headless_runner(window)
        runner.pump_frame()
        return t

    def test_long_text_truncated(self, headless_runner):
        t = self._layout_text(headless_runner, self.LONG_TEXT, 100, ellipsis=True)
        assert t.is_truncated is True
        assert t._lines[0].endswith("…")
        assert t.width <= 100

    def test_short_text_not_truncated(self, headless_runner):
        t = self._layout_text(headless_runner, "短文本", 100, ellipsis=True)
        assert t.is_truncated is False
        assert t._lines[0] == "短文本"

    def test_default_off(self, headless_runner):
        t = self._layout_text(headless_runner, self.LONG_TEXT, 100)
        assert t.is_truncated is False
        assert t._lines[0] == self.LONG_TEXT

    def test_wrap_takes_precedence(self, headless_runner):
        t = self._layout_text(headless_runner, self.LONG_TEXT, 60, ellipsis=True, wrap=True)
        assert t.is_truncated is False
        assert len(t._lines) > 1

    def test_ellipsis_setter_resets_state(self, headless_runner):
        t = self._layout_text(headless_runner, self.LONG_TEXT, 100, ellipsis=True)
        assert t.is_truncated is True
        t.ellipsis = False
        assert t.ellipsis is False
        assert t._measured_size is None

    def test_selection_maps_to_source_text(self, headless_runner):
        """省略号行：点击 "…" 区域映射到原文行末，拖选复制原文全文而非可见前缀"""
        t = self._layout_text(headless_runner, self.LONG_TEXT, 100, ellipsis=True)
        assert t.is_truncated is True
        assert t._lines[0].endswith("…")
        assert t._line_spans == [(0, len(self.LONG_TEXT))]
        assert t._line_visible_lens[0] == len(t._lines[0]) - 1

        end = t._get_cursor_pos_from_xy(10_000, 5)
        assert end == len(self.LONG_TEXT)
        t.selection_start = 0
        t.selection_end = end
        assert t.has_selection() is True
        assert self.LONG_TEXT[0:end] == self.LONG_TEXT

        # 选区覆盖隐藏部分时高亮延伸到 "…"（含可见前缀与省略号）
        rects = t._ensure_selection_rects(renderer=None)
        assert len(rects) == 1
        assert rects[0][2] > 0


class TestTextSelectionMapping:
    """选区索引 = 原文索引（多行/换行符/截断行统一映射）"""

    def test_multiline_line_start_uses_source_index(self, headless_runner):
        t = Text(text="ab\ncd")
        window = Window(title="T", width=200, height=100, child=Row(children=[t]))
        runner = headless_runner(window)
        runner.pump_frame()

        assert t._line_spans == [(0, 2), (3, 5)]
        assert t._line_visible_lens == [2, 2]
        # 第二行行首对应原文索引 3（"\n" 之后）
        assert t._get_cursor_pos_from_xy(0, t._line_height_at(0) + 1) == 3
