"""
Text 组件
"""

from typing import List, Optional, Tuple, Union

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.logger import logger
from ...core.text_utils import estimate_text_width, get_cluster_boundaries, snap_to_cluster_boundary
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike, coerce_color, is_color_literal
from .._metrics import text_metrics
from .._semantic_colors import resolve_type_color
from .._text_context_menu import TextContextMenuActions, show_text_context_menu
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, TextType


class Text(Component):
    """文本组件 - 支持选择复制"""

    # ── 声明式属性（reactive_attr）──
    strong = reactive_attr(default=False, invalidates="layout")
    bold = reactive_attr(default=False, invalidates="layout")
    italic = reactive_attr(default=False, invalidates="layout")
    max_width: Optional[int] = reactive_attr(default=None, invalidates="layout")
    wrap = reactive_attr(default=False, invalidates="layout")
    selectable = reactive_attr(default=True, invalidates="repaint")
    line_height: Optional[float] = reactive_attr(default=None, invalidates="layout")

    # type/color 保留手写 property：type 默认 None（无类型），color 支持 Color/十六进制/语义字符串
    _type: Optional[TextType]
    _color: Optional[Color]
    _color_token: Optional[str]

    @property
    def type(self) -> Optional[TextType]:
        """文本语义类型（None = 常规正文）。"""
        return self._type

    @type.setter
    def type(self, value: Optional[Union[TextType, str]]):
        converted = self.convert_enum(value, TextType) if value is not None else None
        if self._type == converted:
            return
        self._type = converted
        self.request_repaint()

    @property
    def color(self) -> Optional[object]:
        return self._color if self._color is not None else self._color_token

    @color.setter
    def color(self, value: Optional[ColorLike]):
        if isinstance(value, str) and is_color_literal(value):
            value = Color.from_hex(value)
        elif isinstance(value, (tuple, list)):
            value = coerce_color(value)
        if isinstance(value, Color):
            custom, token = value, None
        elif value is None:
            custom, token = None, None
        elif isinstance(value, str) and value.strip().lower() in ("primary", "info", "secondary", "tertiary", "disabled", "success", "warning", "danger", "error"):
            custom, token = None, value.strip().lower()
        else:
            raise ValueError(f"未知 Text 颜色 {value!r}")
        if self._color == custom and self._color_token == token:
            return
        self._color = custom
        self._color_token = token
        self.request_repaint()

    # text/size/font_size/ellipsis 保留手写 property：setter 含测量缓存/分行缓存清理逻辑
    _text: str
    _size: ComponentSize
    _font_size: Optional[int]
    _ellipsis: bool
    _measured_size: Optional[Tuple[float, float]]
    _lines: List[str]
    _line_spans: List[Tuple[int, int]]
    _line_visible_lens: List[int]
    _line_heights: List[float]
    _selection_rects: Optional[List[Tuple[float, float, float, float]]]
    _is_truncated: bool

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._measured_size = None
        self._lines = []
        self._line_spans = []
        self._line_visible_lens = []
        self.request_layout()

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        if self._text == value:
            return
        self._text = value
        # ✅ 清除测量缓存和分行缓存，确保下次重新测量
        self._measured_size = None
        self._lines = []
        self._line_spans = []
        self._line_visible_lens = []
        self.request_layout()  # ← 已包含 request_repaint()

    @property
    def font_size(self):
        return self._font_size

    @font_size.setter
    def font_size(self, value):
        if self._font_size == value:
            return
        self._font_size = value
        self._measured_size = None
        self._lines = []
        self._line_spans = []
        self._line_visible_lens = []
        self.request_layout()

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self._font_size is not None:
            return int(self._font_size)
        return text_metrics(self._size)["font_size"]

    @property
    def ellipsis(self) -> bool:
        """单行省略号模式（CSS text-overflow: ellipsis）。

        True 且约束宽度有限时，超出宽度的行在布局阶段截断并追加 "…"
        （逐行处理，wrap=True 时不生效）。
        """
        return self._ellipsis

    @ellipsis.setter
    def ellipsis(self, value: bool):
        if self._ellipsis == value:
            return
        self._ellipsis = value
        self._measured_size = None
        self._lines = []
        self._line_spans = []
        self._line_visible_lens = []
        self.request_layout()

    @property
    def is_truncated(self) -> bool:
        """最近一次布局是否发生了省略号截断（供 tooltip 提示判断）。"""
        return self._is_truncated

    def _invalidate_selection_geometry(self):
        """选择变更：失效几何缓存并在条件允许时立即重建（render 只读缓存）"""
        self._selection_rects = None
        if getattr(self, "_lines", None) and getattr(self, "_selection_end", None) is not None:
            self._ensure_selection_rects()

    @property
    def selection_start(self) -> int:
        return self._selection_start

    @selection_start.setter
    def selection_start(self, value: int):
        self._selection_start = value
        self._invalidate_selection_geometry()

    @property
    def selection_end(self) -> int:
        return self._selection_end

    @selection_end.setter
    def selection_end(self, value: int):
        self._selection_end = value
        self._invalidate_selection_geometry()

    @property
    def effective_color(self) -> Color:
        """最终文字颜色：自定义 color > type 语义 > 常规正文 colorText。

        旧 ``type=primary/info`` 迁移为显式 ``color="primary"/"info"``，
        不会被误映射成灰色 secondary。
        """
        if self._color is not None:
            return self._color
        if self._color_token is not None:
            token = "error" if self._color_token == "danger" else self._color_token
            if token == "secondary":
                return theme_manager.current_theme.text_secondary
            return resolve_type_color(token)
        if self.type is None:
            return theme_manager.current_theme.text
        if self.type is TextType.SECONDARY:
            return theme_manager.current_theme.text_secondary
        return resolve_type_color(self.type)

    def __init__(
        self,
        text: str = "",
        type: Optional[Union[TextType, str]] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        font_size: Optional[int] = None,
        strong: bool = False,
        bold: bool = False,
        italic: bool = False,
        max_width: Optional[int] = None,
        wrap: bool = False,
        ellipsis: bool = False,
        selectable: bool = True,
        color: Optional[ColorLike] = None,
        line_height: Optional[float] = None,
        key=None,
    ):
        """
        Args:
            text: 文本内容
            type: 文本语义（secondary/tertiary/disabled/success/warning/danger；None = 常规正文）
            size: 组件尺寸（small/medium/large），决定默认字号
            font_size: 字体大小（None 使用 size 档位默认值）
            strong: 是否内部强调加粗（字重 600）
            bold: 是否用户显式加粗（字重 700，同时为 True 时优先于 strong）
            italic: 是否斜体（Font.italic，参与测量与绘制）
            max_width: 最大宽度（None 表示不限制）
            wrap: 是否自动换行
            ellipsis: 是否单行省略号截断（约束宽度有限时超出部分显示 "…"，wrap=True 时不生效）
            selectable: 是否可选择复制
            color: 自定义文本颜色（Color / 十六进制 / primary/info/secondary/tertiary/disabled/success/warning/danger）
            line_height: 行高（None 使用实测行高；显式指定时统一各行高度，多行节奏可控。
                字号配对取值见主题令牌 line_height_sm/base/lg/xl）
            key: 组件标识
        """
        super().__init__(key=key)

        # text/size/font_size/ellipsis setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._text = ""
        self._size = ComponentSize.MEDIUM
        self._font_size = None
        self._ellipsis = False

        # 纯内部状态（无 property）
        self._measured_size = None
        self._type = None
        self._color = None
        self._color_token = None
        self._lines = []
        self._line_spans = []  # 每行在原文中的 [start, end) 区间（选区/复制的唯一映射）
        self._line_visible_lens = []  # 每行实际显示的原文前缀长度（截断行不含 "…"）
        self._line_heights = []  # 布局阶段缓存的行高（render 只读缓存）
        self._selection_rects = None  # 选择高亮矩形缓存（选择/布局变更时失效）
        self._is_truncated = False

        # property 参数走 setter
        self.selectable = selectable
        self.color = color
        self.text = text
        self.type = self.convert_enum(type, TextType) if type is not None else None
        self.size = self.convert_enum(size, ComponentSize)
        self.font_size = font_size
        self.strong = strong
        self.bold = bold
        self.italic = italic
        self.max_width = max_width
        self.wrap = wrap
        self.ellipsis = ellipsis
        self.line_height = line_height

        # 选择相关
        self.selection_start = -1
        self.selection_end = -1
        self._is_dragging = False
        self._drag_start_pos = 0

        # ✅ 双击/三击由框架合成事件处理，不再需要自行计时

        # 注册鼠标事件
        if self.selectable:
            self.on(EventType.MOUSE_DOWN, lambda e: self._handle_mouse_down(e))
            self.on(EventType.MOUSE_MOVE, lambda e: self._handle_mouse_move(e))
            self.on(EventType.MOUSE_UP, lambda e: self._handle_mouse_up(e))
            self.on(EventType.MOUSE_DOUBLE_CLICK, lambda e: self._handle_double_click(e))
            self.on(EventType.MOUSE_TRIPLE_CLICK, lambda e: self._handle_triple_click(e))
            self.on(EventType.CONTEXT_MENU, lambda e: self._handle_context_menu(e))
            # ✅ 注册键盘事件，支持 Ctrl+C 复制
            self.on(EventType.KEY_DOWN, lambda e: self._handle_key_down(e))
            self.on(EventType.FOCUS_IN, lambda e: self._on_focus_internal())
            self.on(EventType.FOCUS_OUT, lambda e: self._on_blur_internal())

        # 注册到焦点管理器
        window = self.get_root_window()
        if window:
            window.focus_manager.register(self)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """
        Text 布局方法

        Flutter 风格：根据约束和文本内容计算尺寸。
        使用精确测量（通过渲染器的离屏 Graphics）。
        """
        # 布局缓存：如果约束和文本都没变，直接返回缓存结果
        cache_key = (
            self._text,
            self.effective_font_size,
            self.strong,
            self.bold,
            self.wrap,
            self._ellipsis,
            self.max_width,
            self.line_height,
            constraints.min_width,
            constraints.max_width,
            constraints.min_height,
            constraints.max_height,
        )
        if self._measured_size is not None and getattr(self, "_layout_cache_key", None) == cache_key:
            self.width, self.height = self._measured_size
            return self._measured_size

        self._is_truncated = False
        text_str = str(self.text)
        padding_x = 0
        padding_y = 0

        # 使用 measure_context 进行精确测量（组件层无需访问窗口句柄）
        with self.measure_context() as renderer:
            if renderer:
                try:
                    # 计算最大可用宽度（考虑 padding 与用户 max_width）
                    max_content_width = (
                        constraints.max_width - padding_x * 2 if constraints.max_width != float("inf") else float("inf")
                    )
                    if self.max_width is not None and self.max_width > 0:
                        max_content_width = min(max_content_width, float(self.max_width) - padding_x * 2)

                    # 如果需要换行且有宽度限制，进行分行处理
                    if self.wrap and max_content_width != float("inf"):
                        # 使用渲染器的 measure_text 进行分行（同时记录每行原文区间）
                        spans: List[Tuple[int, int]] = []
                        self._lines = self._wrap_text_with_renderer(renderer, text_str, max_content_width, spans)
                        self._line_spans = spans
                        self._line_visible_lens = [len(line) for line in self._lines]

                        # 测量每一行：宽度取最大值，高度逐行缓存（render 只读缓存）
                        font = self._get_font()
                        max_line_width = 0.0
                        line_heights: List[float] = []
                        for line in self._lines:
                            if line:
                                line_width, line_height = renderer.measure_text(line, font)
                                max_line_width = max(max_line_width, float(line_width))
                                line_heights.append(float(line_height))
                            else:
                                line_heights.append(float(self.effective_font_size + 8))

                        measured_width = max_line_width + padding_x * 2
                        measured_height = sum(line_heights) + padding_y * 2
                    else:
                        self._set_plain_lines(text_str)
                        if self.ellipsis and max_content_width != float("inf"):
                            font = self._get_font()
                            for i, line in enumerate(self._lines):
                                if not line:
                                    continue
                                truncated_line = self._truncate_line(renderer, line, max_content_width, font)
                                if truncated_line != line:
                                    self._lines[i] = truncated_line
                                    self._line_visible_lens[i] = len(truncated_line) - 1
                                    self._is_truncated = True
                        font = self._get_font()
                        max_line_width = 0.0
                        line_heights = []
                        for line in self._lines:
                            if line:
                                lw, lh = renderer.measure_text(line, font)
                                max_line_width = max(max_line_width, float(lw))
                                line_heights.append(float(lh))
                            else:
                                line_heights.append(float(self.effective_font_size + 8))
                        measured_width = max_line_width + padding_x * 2
                        measured_height = sum(line_heights) + padding_y * 2

                    self._line_heights = line_heights

                except Exception as e:
                    # 如果测量失败，使用估算值作为回退
                    logger.warning("Text 文本测量失败，回退到估算值: %s", e, exc_info=True)
                    measured_width, measured_height = self._get_estimated_size()
                    self._set_plain_lines(text_str)
                    self._line_heights = [float(self.effective_font_size + 8)] * len(self._lines)
            else:
                # 没有窗口或渲染器，使用估算值
                measured_width, measured_height = self._get_estimated_size()
                self._set_plain_lines(text_str)
                self._line_heights = [float(self.effective_font_size + 8)] * len(self._lines)

        # 显式 line_height：统一各行高度并覆盖测量总高（多行节奏可控，主题配对令牌见 line_height_base 等）
        if self.line_height is not None and self._line_heights:
            lh = float(self.line_height)
            self._line_heights = [lh] * len(self._line_heights)
            measured_height = lh * len(self._line_heights) + padding_y * 2

        # 用户 max_width 是组件总宽上限（父约束宽松时同样生效）
        if self.max_width is not None:
            measured_width = min(measured_width, float(self.max_width))

        # 根据约束调整尺寸（layout 返回值必须落在父约束内）
        final_width, final_height = constraints.constrain(measured_width, measured_height)

        self.width = final_width
        self.height = final_height

        # 行内容变化：选择几何缓存失效；若已有选择，基于新行高重建（render 不测量）
        self._selection_rects = None
        if self.has_selection():
            self._ensure_selection_rects(renderer=None)

        # 缓存布局结果
        self._measured_size = (self.width, self.height)
        self._layout_cache_key = cache_key

        return (self.width, self.height)

    def _line_height_at(self, index: int) -> float:
        """获取指定行的缓存行高（缺省回退到估算行高）"""
        if 0 <= index < len(self._line_heights):
            return self._line_heights[index]
        return float(self.effective_font_size + 8)

    def _ensure_selection_rects(self, renderer=None) -> List[Tuple[float, float, float, float]]:
        """构建/读取选择高亮矩形缓存（x, y, width, height）

        几何在布局完成/选择变更后构建一次，render 只读取缓存、不再调用测量。
        选区索引是原文索引；省略号截断行的隐藏部分折叠到 "…" 上高亮。
        """
        if self._selection_rects is not None:
            return self._selection_rects

        if not self.selectable or not self.has_selection() or not self._lines:
            self._selection_rects = []
            return self._selection_rects

        start = min(self.selection_start, self.selection_end)
        end = max(self.selection_start, self.selection_end)
        font = self._get_font()

        own_context = False
        if renderer is None:
            ctx = self.measure_context()
            renderer = ctx.__enter__()
            own_context = True

        rects: List[Tuple[float, float, float, float]] = []
        try:
            current_y = 0.0
            for line_idx, line in enumerate(self._lines):
                line_height = self._line_height_at(line_idx)
                line_start, line_end = self._line_spans[line_idx]
                visible_len = self._line_visible_lens[line_idx]
                ov_start = max(start, line_start)
                ov_end = min(end, line_end)
                if line and ov_end > ov_start:
                    disp_start = max(0, min(visible_len, ov_start - line_start))
                    disp_end = max(0, min(visible_len, ov_end - line_start))
                    if renderer is not None:
                        sel_start_x = float(renderer.measure_text(line[:disp_start], font)[0]) if disp_start else 0.0
                        sel_end_x = float(renderer.measure_text(line[:disp_end], font)[0]) if disp_end else 0.0
                        covers_hidden = ov_end - line_start > visible_len
                        if covers_hidden:
                            sel_end_x = float(renderer.measure_text(line, font)[0])
                    else:
                        sel_start_x = estimate_text_width(line[:disp_start], self.effective_font_size) if disp_start else 0.0
                        sel_end_x = estimate_text_width(line[:disp_end], self.effective_font_size) if disp_end else 0.0
                        if ov_end - line_start > visible_len:
                            sel_end_x = estimate_text_width(line, self.effective_font_size)
                    rects.append((sel_start_x, current_y, sel_end_x - sel_start_x, line_height))
                current_y += line_height
        finally:
            if own_context:
                ctx.__exit__(None, None, None)

        self._selection_rects = rects
        return rects

    def _get_estimated_size(self) -> Tuple[float, float]:
        """
        获取估算尺寸（当无法进行精确测量时使用）

        Returns:
            (width, height) 估算的尺寸
        """
        text_str = str(self.text)

        estimated_width = estimate_text_width(text_str, self.effective_font_size)
        width = max(self.effective_font_size, estimated_width)
        height = self.effective_font_size + 6

        return (float(width), float(height))

    def _get_font(self) -> Font:
        """获取 Font 对象（字重规则：bold=700 > strong=600 > 常规=400；italic 透传）"""
        return Font(
            size=self.effective_font_size,
            weight=(
                theme_manager.current_theme.font_weight_bold
                if self.bold
                else (
                    theme_manager.current_theme.font_weight_strong
                    if self.strong
                    else theme_manager.current_theme.font_weight_normal
                )
            ),
            italic=self.italic,
        )

    @staticmethod
    def _truncate_line(renderer, line: str, max_width: float, font: Font) -> str:
        """单行截断到最大宽度，超出追加 "…"（二分查找最长可容纳前缀）。

        参考 VirtualTable._truncate_to_width 的实现策略，使用二分查找
        将测量次数控制在 O(log N)。
        """
        if float(renderer.measure_text(line, font)[0]) <= max_width:
            return line

        ellipsis = "…"
        ellipsis_width = float(renderer.measure_text(ellipsis, font)[0])
        avail = max_width - ellipsis_width
        if avail <= 0:
            return ellipsis

        lo, hi = 0, len(line)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if float(renderer.measure_text(line[:mid], font)[0]) <= avail:
                lo = mid
            else:
                hi = mid - 1
        if lo == 0:
            return ellipsis
        return line[:lo] + ellipsis

    def _wrap_text_with_renderer(
        self,
        renderer,
        text_str: str,
        max_width: float,
        spans: Optional[List[Tuple[int, int]]] = None,
    ) -> list:
        """
        使用渲染器的 measure_text 进行文本分行

        Args:
            renderer: 渲染器对象（需要有 measure_text 方法）
            text_str: 原始文本
            max_width: 最大宽度（逻辑像素）
            spans: 可选输出列表，按行追加该行在原文中的 [start, end) 区间

        Returns:
            分行后的文本列表（每行是原文的连续子串，换行处丢弃分隔空格）
        """
        if not self.wrap:
            plain_lines = text_str.split("\n")
            if spans is not None:
                offset = 0
                for line in plain_lines:
                    spans.append((offset, offset + len(line)))
                    offset += len(line) + 1
            return plain_lines

        font = self._get_font()
        all_lines: List[str] = []
        line_spans: List[Tuple[int, int]] = []
        para_offset = 0

        # 首先按换行符分割成段落
        paragraphs = text_str.split("\n")

        for paragraph in paragraphs:
            # 对每个段落进行自动换行处理
            if not paragraph:
                # 空行（连续的\n）
                all_lines.append("")
                line_spans.append((para_offset, para_offset))
                para_offset += 1
                continue

            # 修复数字/字母被拆分的问题：按自然断点分割
            if " " in paragraph:
                # 有空格，按空格分割
                words = paragraph.split(" ")
            elif any("\u4e00" <= c <= "\u9fff" for c in paragraph):
                # 包含中文，按字符分割
                words = list(paragraph)
            else:
                # 纯英文/数字，保持完整不换行
                words = [paragraph]

            # 每个词在段落内的起始索引（split(" ") 产生的词之间相隔一个空格）
            word_starts: List[int] = []
            pos = 0
            for word in words:
                word_starts.append(pos)
                pos += len(word) + 1

            current_line = ""
            current_start = 0

            for word, word_start in zip(words, word_starts):
                # 测试当前行加上这个词的宽度
                test_line = current_line + (" " if current_line and " " in paragraph else "") + word
                test_width, _ = renderer.measure_text(test_line, font)

                if test_width <= max_width:
                    # 可以放入当前行
                    if not current_line:
                        current_start = word_start
                    current_line = test_line
                    continue

                # 需要换行：先输出（已排满的）当前行，再从头处理这个词
                if current_line:
                    line_spans.append((para_offset + current_start, para_offset + current_start + len(current_line)))
                    all_lines.append(current_line)
                    current_line = ""

                if not word:
                    continue

                # 如果单个词就超过最大宽度，强制按字符截断
                word_width, _ = renderer.measure_text(word, font)
                if word_width > max_width:
                    # 逐字符拆分，确保每行不超出 max_width
                    current_start = word_start
                    for ci, ch in enumerate(word):
                        ch_test_line = current_line + ch
                        ch_test_width, _ = renderer.measure_text(ch_test_line, font)
                        if ch_test_width <= max_width:
                            current_line = ch_test_line
                        else:
                            if current_line:
                                line_spans.append(
                                    (para_offset + current_start, para_offset + current_start + len(current_line))
                                )
                                all_lines.append(current_line)
                            current_line = ch
                            current_start = word_start + ci
                else:
                    current_line = word
                    current_start = word_start

            # 添加最后一行
            if current_line:
                line_spans.append((para_offset + current_start, para_offset + current_start + len(current_line)))
                all_lines.append(current_line)

            para_offset += len(paragraph) + 1

        if not all_lines:
            all_lines = [text_str]
            line_spans = [(0, len(text_str))]

        if spans is not None:
            spans.extend(line_spans)
        return all_lines

    def get_preferred_size(self) -> Tuple[float, float]:
        """
        获取 Text 的自然尺寸（估算值）

        这是一个快速估算方法，用于：
        1. 在精确测量之前提供合理的默认尺寸
        2. 当 layout() 中无法进行精确测量时的回退方案

        注意：
        - 这个方法返回的是估算值，不是精确测量
        - 如果 _measured_size 存在，优先返回缓存的精确测量值
        - layout() 中通过 renderer.measure_text() 进行精确测量
        """
        # 如果已经测量过，始终返回缓存值（保证稳定性）
        if self._measured_size:
            return self._measured_size

        text_str = str(self.text)

        estimated_width = estimate_text_width(text_str, self.effective_font_size)
        width = max(self.effective_font_size, estimated_width)
        if self.max_width is not None:
            width = min(width, float(self.max_width))
        height = self.effective_font_size + 6

        return (float(width), float(height))

    def _set_plain_lines(self, text_str: str):
        """按 \\n 分行（不做宽度换行/截断），同步每行原文区间与可见长度"""
        self._lines = text_str.split("\n")
        line_spans: List[Tuple[int, int]] = []
        offset = 0
        for line in self._lines:
            line_spans.append((offset, offset + len(line)))
            offset += len(line) + 1
        self._line_spans = line_spans
        self._line_visible_lens = [len(line) for line in self._lines]

    def _get_text(self) -> str:
        """获取实际文本字符串"""
        return str(self.text)

    def has_selection(self) -> bool:
        """是否有选中文本"""
        if self.selection_start == -1 or self.selection_end == -1:
            return False
        # 确保选择范围有效
        text_len = len(self._get_text())
        return (
            self.selection_start >= 0
            and self.selection_end >= 0
            and self.selection_start <= text_len
            and self.selection_end <= text_len
        )

    def _get_cursor_pos_from_xy(self, x: float, y: float) -> int:
        """根据 x, y 坐标计算光标位置（支持多行，对齐到字形簇边界）

        返回值是原文索引；命中省略号截断行的隐藏区域（"…" 及其右侧）时
        映射到该行原文末尾，保证拖选可以覆盖被截断的完整文本。

        Args:
            x: X坐标（相对于组件）
            y: Y坐标（相对于组件）

        Returns:
            光标位置（原文字符索引，对齐到簇边界）
        """
        text_str = self._get_text()

        # 如果没有文本，返回 0
        if not text_str or not self._lines:
            return 0
        if not self._line_spans:
            self._set_plain_lines(text_str)

        padding_y = 0

        # 命中行：行高与 render 同源（布局缓存）
        clicked_line_idx = len(self._lines) - 1
        current_y = float(padding_y)
        for i in range(len(self._lines)):
            h = self._line_height_at(i)
            if current_y <= y < current_y + h:
                clicked_line_idx = i
                break
            current_y += h
        else:
            if y < padding_y:
                clicked_line_idx = 0

        line = self._lines[clicked_line_idx]
        line_start, line_end = self._line_spans[clicked_line_idx]
        visible_len = self._line_visible_lens[clicked_line_idx]
        click_offset = x

        if not line or click_offset <= 0:
            global_pos = line_start
        else:
            pos_in_line = visible_len
            with self.measure_context() as mctx:
                if mctx is None:
                    # 降级方案：使用固定宽度估算
                    char_width = 10
                    pos_in_line = min(int(click_offset // char_width), visible_len)
                else:
                    font = self._get_font()
                    # ✅ 复用外层 measure_context，O(n) 替代 O(n²)
                    widths = mctx.measure_text_cumulative(line, font)
                    if not widths:
                        widths = [0.0] * (len(line) + 1)
                    max_width_idx = len(widths) - 1
                    for i in range(min(len(line), visible_len) + 1):
                        # 防御：测量实现返回簇级宽度（短于字符数）时钳制索引，避免越界
                        width = widths[i] if i < len(widths) else widths[max_width_idx]
                        if i + 1 < len(line):
                            next_width = widths[i + 1] if i + 1 < len(widths) else widths[max_width_idx]
                        else:
                            next_width = width + 10

                        char_mid = (width + next_width) / 2

                        if click_offset < width:
                            pos_in_line = i
                            break

                        if click_offset <= next_width:
                            pos_in_line = i if click_offset < char_mid else i + 1
                            break
            global_pos = line_end if pos_in_line >= visible_len else line_start + pos_in_line

        # ✅ 将光标位置对齐到字形簇边界，避免落在 emoji 序列中间
        boundaries = get_cluster_boundaries(text_str)
        return snap_to_cluster_boundary(int(global_pos), boundaries)

    def _handle_mouse_down(self, event):
        if not self.selectable or not hasattr(event, "mouse") or not event.mouse:
            return

        if self.hit_test(event.mouse.x, event.mouse.y):
            try:
                rel_x, rel_y = event.local_x, event.local_y
                button = event.mouse.button if hasattr(event.mouse, "button") else "left"

                if button != "right":
                    new_pos = self._get_cursor_pos_from_xy(rel_x, rel_y)

                    self._is_dragging = True
                    self._drag_start_pos = new_pos
                    self.selection_start = new_pos
                    self.selection_end = new_pos
                    self.request_repaint()

                    self.request_focus()

                    window = self.get_root_window()
                    if window:
                        window.focus_manager.request_mouse_capture(self)

                    event.stop_propagation()
            except Exception as e:
                logger.error("Text._handle_mouse_down 处理异常: %s", e, exc_info=True)
        else:
            window = self.get_root_window()
            if window and window.focus_manager.get_mouse_capture() is self:
                window.focus_manager.release_mouse_capture(self)

    def _handle_context_menu(self, event):
        """右键菜单：复制 / 全选（菜单不接管焦点，保留本组件选区）。"""
        if not self.selectable or not hasattr(event, "mouse") or not event.mouse:
            return
        if not self.hit_test(event.mouse.x, event.mouse.y):
            return
        # 先聚焦自身：右键其他文本时把焦点从旧选区组件移走，触发其 FOCUS_OUT 清空残留选区；
        # 右键同一已聚焦文本时 request_focus 为 no-op，选区保留。菜单本身 take_focus=False。
        self.request_focus()
        show_text_context_menu(
            self,
            event.mouse.x,
            event.mouse.y,
            TextContextMenuActions(
                copy=self._copy_to_clipboard,
                has_selection=self.has_selection,
                select_all=self._select_all,
            ),
        )
        event.stop_propagation()

    def _handle_mouse_move(self, event):
        """处理鼠标移动 - 拖拽选择（支持多行）"""
        if not self._is_dragging or not self.selectable:
            return

        if hasattr(event, "mouse") and event.mouse:
            # ✅ 始终将窗口坐标转换为相对于组件的坐标
            rel_x, rel_y = event.local_x, event.local_y

            # 计算当前光标位置（支持多行）
            current_pos = self._get_cursor_pos_from_xy(rel_x, rel_y)

            # 更新选择范围
            if current_pos != self._drag_start_pos:
                self.selection_start = min(self._drag_start_pos, current_pos)
                self.selection_end = max(self._drag_start_pos, current_pos)
            else:
                # 如果回到起点，清除选择
                self.selection_start = -1
                self.selection_end = -1

            self.request_repaint()

            # ✅ 停止事件传播，防止触发父容器的滚动
            event.stop_propagation()

    def _handle_mouse_up(self, event):
        """处理鼠标释放 - 结束选择"""
        was_dragging = self._is_dragging
        self._is_dragging = False

        if was_dragging:
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)

        if was_dragging:
            event.stop_propagation()

    def _handle_double_click(self, event):
        """处理双击 - 选中单词"""
        if not self.hit_test(event.mouse.x, event.mouse.y):
            return
        mouse_data = event.mouse
        if not mouse_data:
            return
        rel_x, rel_y = event.local_x, event.local_y
        new_pos = self._get_cursor_pos_from_xy(rel_x, rel_y)
        self._select_word_at(new_pos)
        self.request_focus()
        event.stop_propagation()

    def _handle_triple_click(self, event):
        """处理三击 - 全选"""
        if not self.hit_test(event.mouse.x, event.mouse.y):
            return
        self._select_all()
        self.request_focus()
        event.stop_propagation()

    def _handle_key_down(self, event):
        """
        处理键盘按下事件 - 支持 Ctrl+C 复制和 Ctrl+A 全选

        Args:
            event: 键盘事件 (KeyInputEvent)
        """
        if not self.selectable:
            return

        if not hasattr(event, "key") or not event.key:
            return

        key_data = event.key

        ctrl_pressed = key_data.ctrl
        key_name = key_data.key_name

        # Ctrl+A 全选
        if ctrl_pressed and key_name == "A":
            self._select_all()
            event.stop_propagation()
            return

        # Ctrl+C 复制（需要有选择）
        if ctrl_pressed and key_name == "C":
            if self.has_selection():
                # 执行复制
                self._copy_to_clipboard()
            # ✅ 停止事件传播，防止其他组件处理
            event.stop_propagation()

    def _on_focus_internal(self):
        # Text 获得焦点时不需要特殊处理，保持选择状态
        if self.on_focus:
            self.on_focus()

    def _on_blur_internal(self):
        """失去焦点时的内部状态处理 + 用户回调"""
        if self.has_selection():
            self.selection_start = -1
            self.selection_end = -1
            self.request_repaint()
        if self.on_blur:
            self.on_blur()

    def _copy_to_clipboard(self):
        """复制选中文本到剪贴板"""
        if not self.has_selection():
            return

        # 获取选中的文本
        text_str = self._get_text()
        start = min(self.selection_start, self.selection_end)
        end = max(self.selection_start, self.selection_end)
        selected_text = text_str[start:end]

        if selected_text:
            from ...platform import get_system

            result = get_system().clipboard.set_text(selected_text)
            if result:
                logger.info("Text 已复制到剪贴板: %r", selected_text)
            else:
                logger.warning("Text 复制到剪贴板失败")

    def _select_all(self):
        """全选文本"""
        text_str = self._get_text()
        text_len = len(text_str)
        if text_len > 0:
            self.selection_start = 0
            self.selection_end = text_len
            self.request_repaint()

    def _select_word_at(self, pos: int):
        """选中光标位置的单词或行（选区索引为原文索引）

        Args:
            pos: 原文字符位置索引
        """
        text_str = self._get_text()
        if not text_str or pos < 0 or pos > len(text_str):
            return

        if not self._line_spans:
            self._set_plain_lines(text_str)

        # 定位 pos 所在的行区间
        clicked_line_idx = len(self._line_spans) - 1
        for line_idx, (span_start, span_end) in enumerate(self._line_spans):
            if span_start <= pos <= span_end:
                clicked_line_idx = line_idx
                break

        line_start, line_end = self._line_spans[clicked_line_idx]
        line_text = text_str[line_start:line_end]
        pos_in_line = pos - line_start

        # 如果点击位置超出该行长度，选中整行
        if pos_in_line >= len(line_text):
            self.selection_start = line_start
            self.selection_end = line_end
            self.request_repaint()
            return

        # 向左查找单词边界（以空格、标点为分隔）
        start = pos_in_line
        while start > 0 and not line_text[start - 1].isspace() and line_text[start - 1] not in ".,;:!?()[]{}":
            start -= 1

        # 向右查找单词边界
        end = pos_in_line
        while end < len(line_text) and not line_text[end].isspace() and line_text[end] not in ".,;:!?()[]{}":
            end += 1

        # 设置选择范围（原文索引，并对齐到簇边界）
        boundaries = get_cluster_boundaries(text_str)
        self.selection_start = snap_to_cluster_boundary(line_start + start, boundaries)
        self.selection_end = snap_to_cluster_boundary(line_start + end, boundaries)
        self.request_repaint()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：高度被父约束压缩时仍绘制全部行（越出布局矩形）。

        分层渲染按该边界归因脏区与视口剔除；只报告布局尺寸会把越出行裁掉。
        """
        content_h = sum(self._line_heights) if self._line_heights else self.height
        return (0.0, 0.0, self.width, max(self.height, content_h))

    def render(self, context: IGraphicsContext):
        """渲染文本（支持选择高亮和多行）- 绘制参数由渲染层自动缩放"""
        # ✅ effective_color 现在直接返回 Color 实例
        color_obj = self.effective_color

        # ✅ 直接使用逻辑像素，渲染层自动缩放；字体（字重 / 斜体）统一走 _get_font，避免测量与绘制漂移
        font = self._get_font()

        # ✅ 仿照 Flutter：文本渲染不添加硬编码的 padding
        # padding 应该由外部容器（如 Container、SizedBox）控制
        padding_x = 0
        padding_y = 0

        # ✅ 绘制选择背景：几何来自布局/选择变更时构建的缓存（render 不测量）
        if self.has_selection() and self.selectable:
            sel_color = theme_manager.current_theme.text_selection_bg
            for sel_x, sel_y, sel_w, sel_h in self._ensure_selection_rects(renderer=None):
                context.draw_rectangle(Rect(padding_x + sel_x, sel_y, sel_w, sel_h), fill_color=sel_color)

        # ✅ 渲染多行文本 - 使用整行绘制保证字距调整；行高来自布局缓存
        current_y = float(padding_y)
        for line_idx, line in enumerate(self._lines):
            line_height = self._line_height_at(line_idx)
            if line:  # 非空行才绘制文本
                # 局部坐标：原点即组件左上角
                line_rect = Rect(padding_x, current_y, self.width - padding_x * 2, line_height)
                context.draw_text(line, line_rect, font, color_obj)

            current_y += line_height
