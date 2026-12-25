"""
Console 控制台组件
模拟控制台风格的输出组件，支持不停写入不同格式的文字，支持选择复制和滚动查看。

特性：
- 支持不同颜色/粗体/字体大小的文字混排
- 支持文本选择与复制（Ctrl+C）
- 内容溢出时自动显示滚动条
- 默认自动滚动到最新内容
- 用户交互时暂停自动滚动，手动滚到底部时恢复
- 暂停自动滚动时右下角显示「跳到最新」轻量按钮，点击回到底部并恢复（F-CON-10）
- 单行过长时自动换行，支持 \\n 手动换行
"""

import math
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.logger import logger
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._component_tokens import console_colors
from .._empty_state import draw_empty_state
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import console_metrics, control_metrics
from .._semantic_colors import resolve_type_color
from .._text_context_menu import TextContextMenuActions, show_text_context_menu
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, ConsoleType, ScrollbarMode, ScrollDirection

#: 等宽字体族平台兜底（F-CON-06）：主题当前没有 ``font_family_mono`` token，
#: ``Console(mono=True)`` 时优先读该 token（若后续加入），缺失则回退平台等宽族。
#: 这是本组件唯一允许出现的字体族字面量（仅平台兜底；其余字体一律走 ``Font``
#: 默认族，跟随主题 ``font_family`` 动态解析）。
_PLATFORM_MONO_FONT_FAMILY = "Consolas"

#: 滚动条外扩命中带最小宽度（F-CON-11）：轨道视觉宽 8px，拖动条类按审计建议
#: 「视觉矩形 + 外扩 hit slack」处理，至少外扩到 12px（拖动条不属于 24px 类点击件）。
_SCROLLBAR_HIT_MIN_SIZE = 24.0

#: 复制成功轻提示的 Message key：连续复制复用同一条提示，避免消息堆叠。
_COPY_FEEDBACK_MESSAGE_KEY = "console-copy"

#: 无日志时的统一空态文案（GUIDE_design §3.4：说明原因 + 下一步）。
_EMPTY_DESCRIPTION = "暂无日志"
_EMPTY_DETAILS = "日志输出会显示在这里"


class ConsoleLine:
    """控制台中的一行内容"""

    _color: Optional[Color]

    def __init__(
        self,
        text: str,
        type: Optional[ConsoleType] = None,
        color: Optional[ColorLike] = None,
        bold: bool = False,
        font_size: Optional[int] = None,
    ):
        self.text = text
        self.type = type
        # color 归一化为 Color 实例（None 表示按 type 派生）
        self.color = color  # type: ignore[assignment]
        self.bold = bold
        self.font_size = font_size

    @property
    def color(self) -> Optional[Color]:
        return self._color

    @color.setter
    def color(self, value: Optional[ColorLike]):
        self._color = coerce_color(value)

    @property
    def display_text(self) -> str:
        return str(self.text) if self.text else ""

    @property
    def effective_color(self) -> Color:
        """最终生效的颜色：用户 color 优先于 type 派生值，回退到 text"""
        if self.color is not None:
            return self.color
        if self.type is not None:
            return self._get_type_color(self.type)
        return theme_manager.current_theme.text

    @staticmethod
    def _get_type_color(t: ConsoleType) -> Color:
        """按类型从当前主题动态解析颜色（主题切换安全；danger → error token）。"""
        return resolve_type_color(t, default_token="text")

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于主题 font_size_sm）。"""
        if self.font_size is not None:
            return self.font_size
        return theme_manager.current_theme.font_size_sm

    @property
    def effective_font(self) -> Font:
        fs = self.effective_font_size
        theme = theme_manager.current_theme
        return Font(size=fs, weight=theme.font_weight_bold if self.bold else theme.font_weight_normal)


class _WrappedLine:
    """内部：一行换行后的布局数据"""

    def __init__(
        self,
        line: ConsoleLine,
        line_index: int,
        segment_text: str,
        char_start: int,
        char_end: int,
        x: float,
        y: float,
        height: float,
    ):
        self.line = line
        self.line_index = line_index
        self.segment_text = segment_text
        self.char_start = char_start
        self.char_end = char_end
        self.x = x
        self.y = y
        self.height = height


class _LineMetrics:
    """内部：一行日志的折行度量（按行缓存，追加时只算新行）。

    ``exact=False`` 表示高度来自估算（未真正测量），可见时需要升级为精确度量。
    估算行不携带 ``segments`` / ``starts``（未折行），只在可见时精确物化。
    """

    __slots__ = ("segments", "starts", "line_h", "height", "exact")

    def __init__(
        self,
        segments: List[str],
        starts: List[int],
        line_h: float,
        height: float,
        exact: bool = True,
    ):
        self.segments = segments
        self.starts = starts
        self.line_h = line_h
        self.height = height
        self.exact = exact


class _HeightIndex:
    """行高 Fenwick 树：点更新 / 前缀和 / 按偏移定位，全部 O(log N)。

    虚拟化需要「局部高度修正」：可见行从估算升级为精确度量后高度会变，
    若用普通前缀和数组，修正一行要重算其后所有偏移（O(N)）。Fenwick 树让
    每次修正只花 O(log N)，因此 10 万行缓冲区滚动时也不会退化。
    """

    __slots__ = ("_tree", "_heights", "_size", "_capacity", "_total")

    def __init__(self, heights: Optional[List[float]] = None):
        self._heights: List[float] = []
        self._tree: List[float] = [0.0]
        self._size = 0
        self._capacity = 0
        self._total = 0.0
        if heights:
            self.rebuild(heights)

    def __len__(self) -> int:
        return self._size

    def rebuild(self, heights: List[float]) -> None:
        """O(N) 全量重建（裁剪 / 容量扩张时调用）。"""
        size = len(heights)
        capacity = 8
        while capacity < size:
            capacity <<= 1
        tree = [0.0] * (capacity + 1)
        # 必须按容量（含尾部零填充）整棵构建：否则已存在元素对「容量内更高层节点」的
        # 贡献不会传播，后续 append 只更新自身祖先链会造成前缀和偏小。
        for i in range(1, capacity + 1):
            if i <= size:
                tree[i] += heights[i - 1]
            parent = i + (i & -i)
            if parent <= capacity:
                tree[parent] += tree[i]
        self._heights = list(heights)
        self._tree = tree
        self._size = size
        self._capacity = capacity
        self._total = sum(heights)

    def append(self, height: float) -> None:
        if self._size + 1 > self._capacity:
            # 容量按 2 的幂扩张：O(N) 重建摊还到每次 append 是 O(1)
            self.rebuild(self._heights + [height])
            return
        self._size += 1
        self._heights.append(height)
        cursor = self._size
        while cursor <= self._capacity:
            self._tree[cursor] += height
            cursor += cursor & -cursor
        self._total += height

    def extend(self, heights: List[float]) -> None:
        """批量追加：一次 O(N) 重建（首屏建表），少量追加仍逐条更新。"""
        if not heights:
            return
        if self._size == 0 or len(heights) > 64:
            self.rebuild(self._heights + heights)
        else:
            for height in heights:
                self.append(height)

    def update(self, index: int, height: float) -> None:
        """点更新第 ``index`` 行的高度（O(log N)）。"""
        if not 0 <= index < self._size:
            return
        delta = height - self._heights[index]
        if delta == 0:
            return
        self._heights[index] = height
        cursor = index + 1
        while cursor <= self._capacity:
            self._tree[cursor] += delta
            cursor += cursor & -cursor
        self._total += delta

    def prefix(self, index: int) -> float:
        """前 ``index`` 行的高度和（``prefix(0) == 0``）。"""
        cursor = min(max(index, 0), self._size)
        total = 0.0
        while cursor > 0:
            total += self._tree[cursor]
            cursor -= cursor & -cursor
        return total

    @property
    def total(self) -> float:
        return self._total

    def index_at(self, offset: float) -> int:
        """内容偏移 ``offset`` 落在第几行（树上下探，O(log N)）。"""
        if self._size == 0:
            return 0
        if offset <= 0:
            return 0
        index = 0
        remaining = offset
        step = 1 << (self._size.bit_length() - 1)
        tree = self._tree
        while step:
            candidate = index + step
            if candidate <= self._size and tree[candidate] <= remaining:
                index = candidate
                remaining -= tree[candidate]
            step >>= 1
        return min(index, self._size - 1)


def _wrap_by_cumulative(text: str, cumulative: List[float], max_width: float) -> List[str]:
    """按累积字符宽度折行（与 ``Console._wrap_text`` 同语义，宽度查表 O(1)）。

    ``cumulative[i]`` 为 ``text[:i]`` 的像素宽度（长度 = len(text) + 1）。
    分词与折行规则与 ``_wrap_text`` 完全一致：空格分词、CJK 逐字、超宽 token 逐字符兜底。
    """
    if not text:
        return [""]

    all_lines: List[str] = []
    para_start = 0
    for paragraph in text.split("\n"):
        plen = len(paragraph)
        if not paragraph:
            all_lines.append("")
            para_start += plen + 1
            continue

        if " " in paragraph:
            tokens = paragraph.split(" ")
            spaces = True
        elif any("\u4e00" <= c <= "\u9fff" for c in paragraph):
            tokens = list(paragraph)
            spaces = False
        else:
            tokens = [paragraph]
            spaces = False

        cur_start = 0
        cur_len = 0
        offset = 0
        for token in tokens:
            t_start = offset
            end = t_start + len(token)
            if cur_len == 0:
                cur_start = t_start
            # 候选行 = current_line + separator + token → [cur_start, end)
            tw = cumulative[para_start + end] - cumulative[para_start + cur_start]
            if tw <= max_width:
                cur_len = end - cur_start
            else:
                if cur_len:
                    all_lines.append(paragraph[cur_start : cur_start + cur_len])
                token_w = cumulative[para_start + end] - cumulative[para_start + t_start]
                if token_w > max_width and len(token) > 1:
                    char_start = t_start
                    char_len = 0
                    for _ in token:
                        test_len = char_len + 1
                        char_w = cumulative[para_start + char_start + test_len] - cumulative[
                            para_start + char_start
                        ]
                        if char_w <= max_width:
                            char_len = test_len
                        else:
                            if char_len:
                                all_lines.append(paragraph[char_start : char_start + char_len])
                            char_start += char_len
                            char_len = 1
                    if char_len:
                        all_lines.append(paragraph[char_start : char_start + char_len])
                    cur_len = 0
                else:
                    cur_len = len(token)
                    cur_start = t_start
            offset = end + (1 if spaces else 0)
        if cur_len:
            all_lines.append(paragraph[cur_start : cur_start + cur_len])
        para_start += plen + 1

    return all_lines if all_lines else [text]


def _estimate_segment_count(
    text: str, ascii_width: float, wide_width: float, max_width: float
) -> int:
    """估算折行段数（不调用测量，只有 C 级字符统计 + 除法）。

    用于超大数据量首次建表的「估算高度」：CJK 等宽（1em）误差很小，
    ASCII 按空格折行会浪费行尾半个词，用平均词宽补偿一次。
    """
    if max_width <= 0:
        return 1
    total = 0
    paragraphs = text.split("\n") if "\n" in text else (text,)
    for paragraph in paragraphs:
        if not paragraph:
            total += 1
            continue
        if paragraph.isascii():
            width = len(paragraph) * ascii_width
        else:
            ascii_len = len(paragraph.encode("ascii", "ignore"))
            width = ascii_len * ascii_width + (len(paragraph) - ascii_len) * wide_width
        if width <= max_width:
            total += 1
            continue

        spaces = paragraph.count(" ")
        if spaces == 0:
            # 无空格（CJK 连写）：逐字符填充，段数≈宽度比
            total += int(math.ceil(width / max_width))
            continue

        head = paragraph.split(" ", 1)[0]
        if head.isascii():
            head_width = len(head) * ascii_width
        else:
            head_ascii = len(head.encode("ascii", "ignore"))
            head_width = head_ascii * ascii_width + (len(head) - head_ascii) * wide_width
        tail_width = width - head_width - ascii_width
        if spaces == 1 and tail_width > max_width:
            # 「前缀 + 单个超长 token」（典型中文日志）：前缀单独一行，
            # 后半段逐字符填充，几乎不浪费行尾
            total += 1 + int(math.ceil(tail_width / max_width))
            continue

        segments = int(math.ceil(width / max_width))
        avg_token = width / (spaces + 1)
        width += 0.5 * min(avg_token, max_width * 0.5) * (segments - 1)
        total += max(1, int(math.ceil(width / max_width)))
    return max(1, total)


#: 「跳到最新」按钮文案（F-CON-10）：用户上滚暂停自动滚动时的可见状态与提示。
_JUMP_TO_LATEST_LABEL = "跳到最新"


class _JumpToLatestButton(FocusableMixin, Component):
    """Console 右下角「跳到最新」轻量胶囊按钮（F-CON-10，内部组件）。

    显隐即自动滚动「暂停 / 恢复」的可见状态：仅在用户上滚（或交互）暂停自动
    滚动且内容溢出时显示，点击后回到底部并恢复自动滚动（见
    :meth:`Console._sync_jump_button_visibility`）。

    - 几何：高度取小档控件 ``control_metrics(ComponentSize.SMALL, component="Console")["height"]``
      （主题 token，compact 自动收缩；``components={"Console": {...}}`` 覆盖生效），
      宽度 = 文案实测宽 + 左右控件内边距；
      圆角取高度一半（胶囊）。不占 Console 内容布局空间——Console 在
      ``layout()`` 末尾按右下角内缩定位，布局语义不变；
    - 命中：视觉矩形经 :func:`expand_hit_rect` 外扩到 ``HIT_MIN_SIZE``（≥24），
      视觉与命中分离（AGENTS §18）；
    - 视觉：``fill_secondary`` 底 / hover ``fill_tertiary`` / 按下
      ``fill_quaternary``，``border_secondary`` 描边；文案色默认跟随 Console
      表面前景（暗底终端可读），hover / 聚焦用 ``primary``——全部读主题 token；
    - 焦点：``FocusableMixin`` 统一焦点环（``paint_focus_ring``），Tab 可达，
      Enter / Space 等价点击；
    - 事件：鼠标按下 / 释放 / 右键在目标阶段 ``stop_propagation``，阻断冒泡到
      Console 的文本选择逻辑，不改变滚动与选择语义。
    """

    #: 按钮文案（界面文案，允许为固定中文提示）
    LABEL = _JUMP_TO_LATEST_LABEL

    def __init__(
        self,
        on_activate: Optional[Callable[[], None]] = None,
        color_provider: Optional[Callable[[], Color]] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._on_activate = on_activate
        #: 文案回退色（由 Console 注入：跟随当前终端表面亮 / 暗取前景 token）
        self._color_provider = color_provider
        self._hovered = False
        self._pressed = False
        self._text_width = 0.0
        self._init_focusable()
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        self.on(EventType.CONTEXT_MENU, self._handle_context_menu)
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    # ==================== 尺寸（主题 token）====================

    def _font(self) -> Font:
        """按钮文案字体：小档控件字号（主题 ``font_size_sm``，compact 收缩）。"""
        return Font(size=theme_manager.current_theme.font_size_sm, weight=theme_manager.current_theme.font_weight_normal)

    def _measure_label_width(self) -> float:
        """实测文案宽度；未挂载（无渲染器）时回退到文本宽估算。"""
        font = self._font()
        renderer = self.renderer
        if renderer is not None:
            try:
                return float(renderer.measure_text(self.LABEL, font)[0])
            except Exception:
                logger.warning("Console「跳到最新」按钮文案测量失败，回退估算", exc_info=True)
        return float(estimate_text_width(self.LABEL, font.size))

    def _preferred_size(self) -> Tuple[float, float]:
        metrics = control_metrics(ComponentSize.SMALL, component="Console")
        height = float(metrics["height"])
        # 胶囊最小宽度 = 高度（圆形下限），文案 + 左右控件内边距决定实际宽度
        width = max(height, self._text_width + float(metrics["padding_x"]) * 2.0)
        return (width, height)

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._preferred_size()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self._text_width = self._measure_label_width()
        width, height = constraints.constrain(*self._preferred_size())
        self.width = width
        self.height = height
        return (width, height)

    # ==================== 命中（视觉 / 命中分离）====================

    def _hit_rect(self) -> Tuple[float, float, float, float]:
        """局部命中矩形：视觉矩形中心外扩到 ≥24（视觉 / 布局不变）。"""
        return expand_hit_rect(0.0, 0.0, self.width, self.height)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        if not self.visible:
            return None
        if not contains_hit(self._hit_rect(), x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.visible:
            return False
        abs_x, abs_y = self.get_absolute_position()
        hx, hy, hw, hh = self._hit_rect()
        return contains_hit((abs_x + hx, abs_y + hy, hw, hh), window_mouse_x, window_mouse_y)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    # ==================== 交互 ====================

    def _activate(self) -> None:
        """触发「跳到最新」回调（显隐由 Console 在滚动状态同步时处理）。"""
        callback = self._on_activate
        if callback is not None:
            callback()

    def clear_interaction_state(self) -> None:
        """清理 hover / 按下残留（隐藏时由 Console 调用，焦点环不受影响）。"""
        if not self._hovered and not self._pressed:
            return
        self._hovered = False
        self._pressed = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_enter(self, event) -> None:
        if self.disabled:
            return
        self._hovered = True
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event) -> None:
        self._hovered = False
        self._pressed = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_down(self, event) -> None:
        # 目标阶段阻断冒泡：Console 的按下回调不得把按钮点击当成文本选择起点
        event.stop_propagation()
        if self.disabled:
            return
        mouse = getattr(event, "mouse", None)
        button = getattr(mouse, "button", "left")
        if button != "left":
            return
        self._pressed = True
        self.request_repaint()

    def _handle_mouse_up(self, event) -> None:
        event.stop_propagation()
        if not self._pressed:
            return
        self._pressed = False
        self.request_repaint()
        if not self.disabled and contains_hit(self._hit_rect(), event.local_x, event.local_y):
            self._activate()

    def _handle_context_menu(self, event) -> None:
        # 按钮上的右键不再冒泡成 Console 的复制 / 全选菜单
        event.stop_propagation()

    def _handle_key_down(self, event) -> None:
        if self.disabled:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        if str(getattr(key, "key_name", "")).lower() in ("enter", "space"):
            self._activate()
            event.stop_propagation()

    # ==================== 绘制 ====================

    def render(self, context: IGraphicsContext):
        theme = theme_manager.current_theme
        radius = self.height / 2.0
        focused = self.is_focused()
        active = self._pressed or self._hovered or focused

        if self._pressed:
            fill = theme.fill_quaternary
        elif self._hovered:
            fill = theme.fill_tertiary
        else:
            fill = theme.fill_secondary
        border = theme.primary if active else theme.border_secondary
        context.draw_rectangle(
            Rect(0.0, 0.0, self.width, self.height),
            fill_color=fill,
            border_color=border,
            border_width=theme_manager.current_theme.line_width,
            radius=radius,
        )

        font = self._font()
        text_w, text_h = context.measure_text(self.LABEL, font)
        if active:
            text_color = theme.primary
        elif self._color_provider is not None:
            text_color = self._color_provider()
        else:
            text_color = theme.text
        context.draw_text(
            self.LABEL,
            Rect(
                (self.width - text_w) / 2.0,
                (self.height - text_h) / 2.0,
                text_w + 1.0,
                text_h,
            ),
            font,
            text_color,
        )
        # focus-visible：统一焦点环（绘制期属性，不触发布局）
        self.paint_focus_ring(
            context,
            Rect(0.0, 0.0, self.width, self.height),
            radius=radius,
            border_width=theme_manager.current_theme.line_width,
        )


class Console(FocusableMixin, Component):
    """控制台组件

    模拟控制台的文字输出区域，支持：
    - 以不同格式（颜色、粗体、字体大小）不断追加文字
    - 文本选择与复制
    - 内容溢出时自动显示滚动条
    - 默认自动滚动到底部；用户交互时暂停自动滚动，手动滚到底部恢复
    - 长行自动换行，支持 \\n 手动换行

    """

    # ── 声明式属性（reactive_attr）──
    max_lines: Optional[int] = reactive_attr(default=None, invalidates=None)
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    selectable = reactive_attr(default=True, invalidates=None)
    #: 复制成功轻提示（F-CON-07）：关闭后复制行为不变，仅不弹 Message。
    show_copy_feedback: bool = reactive_attr(default=True, invalidates=None)
    bg_color: Optional[Color] = color_attr(default=None)
    border_color: Optional[Color] = color_attr(default=None)
    border_width: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    border_radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    padding_x = reactive_attr(default=8, invalidates="layout")
    padding_y = reactive_attr(default=4, invalidates="layout")
    line_spacing = reactive_attr(default=2, invalidates="layout")

    # scrollbar_mode 保留手写 property：setter 同步内部 scrollbar.mode
    # mono 保留手写 property（F-CON-06）：setter 需清空折行 / 行高度量缓存

    def __init__(
        self,
        max_lines: Optional[int] = None,
        font_size: Optional[int] = None,
        selectable: bool = True,
        mono: bool = False,
        show_copy_feedback: bool = True,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        bg_color: Optional[ColorLike] = None,
        border_color: Optional[ColorLike] = None,
        border_width: Optional[float] = None,
        border_radius: Optional[float] = None,
        padding_x: Optional[int] = None,
        padding_y: Optional[int] = None,
        line_spacing: Optional[int] = None,
        key=None,
    ):
        """
        Args:
            max_lines: 最大缓存行数（超出后自动丢弃旧行），None 表示不限制
            font_size: 默认字体大小
            selectable: 是否支持文本选择
            mono: 是否使用等宽字体（终端 / 代码语义，F-CON-06）；True 时文本
                测量与绘制改用主题等宽族（缺 token 时平台兜底 ``Consolas``），
                且默认表面色改用终端底 ``theme.bg_code``
            show_copy_feedback: 复制成功是否弹轻提示 Message（F-CON-07）
            scrollbar_mode: 滚动条显示模式
            bg_color: 背景色（None 跟随主题容器底色；mono=True 时为 ``theme.bg_code``）
            border_color: 边框颜色（None 使用主题边框色 ``theme.border``）
            border_width: 边框宽度（None 使用默认 1px；0 表示不画边框）
            border_radius: 圆角半径（None 使用表面圆角 ``theme.border_radius_lg``）
        """
        super().__init__(key=key)
        # scrollbar_mode setter 访问 self.scrollbar，必须先初始化
        self.scrollbar = None
        # mono setter 的相等守卫依赖该字段；在全部内部状态初始化后按构造参数赋值
        self._mono = False

        # 纯内部状态
        self._lines: List[ConsoleLine] = []

        # property 参数走 setter
        self.max_lines = max_lines
        self.font_size = font_size
        self.selectable = selectable
        self.show_copy_feedback = show_copy_feedback
        self.scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)
        self.bg_color = bg_color  # type: ignore[assignment]
        self.border_color = border_color  # type: ignore[assignment]
        self.border_width = border_width
        self.border_radius = border_radius

        self.padding_x = padding_x if padding_x is not None else console_metrics()["padding_x"]
        self.padding_y = padding_y if padding_y is not None else console_metrics()["padding_y"]
        self.line_spacing = (
            line_spacing if line_spacing is not None else console_metrics()["line_spacing"]
        )

        self.scroll_offset: float = 0
        self.max_scroll: float = 0
        self._content_height: float = 0

        self._auto_scroll = True
        self._user_scrolled = False

        self.selection_start = -1
        self.selection_end = -1
        self._is_dragging = False

        self._layout_lines: List[_WrappedLine] = []
        self._line_flat_offsets: List[int] = []

        # 虚拟化度量缓存：
        # - _metrics 与 _lines 等长，一行一条折行度量（新行到达时才计算）
        # - 首次建表对超量行只做「估算高度」（exact=False），可见时再精确升级
        # - _heights 是行高的 Fenwick 树：点更新 / 前缀和 / 按偏移定位均 O(log N)
        # - _flat 是行首字符的扁平偏移前缀和（选择/复制用）
        self._metrics: List[_LineMetrics] = []
        self._heights = _HeightIndex()
        self._flat: List[int] = [0]
        self._metrics_width: Optional[float] = None
        self._metrics_spacing: Optional[float] = None
        self._font_calibration: Dict[Tuple[Optional[str], int, int], Tuple[float, float, float]] = {}

        self._renderer_cache: Any = None

        # 滚动条外扩命中（F-CON-11）：视觉轨道过窄，Console 层按 expand_hit_rect
        # 外扩带接管拖动 / 轨道点击 / 悬停高亮；状态由 Console 持有。
        self._scrollbar_hit_dragging = False
        self._scrollbar_drag_start_offset = 0.0
        self._scrollbar_drag_start_pos = 0.0
        self._scrollbar_hovered = False
        self._scrollbar_press_claimed = False

        self.scrollbar = None
        if self._scrollbar_mode != ScrollbarMode.NEVER:
            from ..layouts.scrollbar import Scrollbar

            self.scrollbar = Scrollbar(
                orientation=ScrollDirection.VERTICAL,
                mode=self._scrollbar_mode,
                on_scroll=self._on_scrollbar_scroll,
            )
            self.add_child(self.scrollbar)
            self._sync_scrollbar_colors()

        # 「跳到最新」轻量按钮（F-CON-10）：默认隐藏，用户上滚暂停自动滚动时
        # 显示在右下角。作为子组件参与命中 / 焦点，但不占内容布局空间。
        self._jump_button = _JumpToLatestButton(
            on_activate=self.scroll_to_bottom,
            color_provider=self._code_foreground,
        )
        self._jump_button.visible = False
        self.add_child(self._jump_button)

        # 滚动条外扩命中注册在文本选择之前：同一次 MOUSE_DOWN 在目标阶段的
        # 回调按注册序执行，先判定外扩带（命中则置 claimed 并拦截），再回到
        # 选择逻辑。事件目标为滚动条自身（真实 8px 轨道）时由 Scrollbar 处理。
        self.on(EventType.MOUSE_DOWN, self._on_scrollbar_hit_press)
        self.on(EventType.MOUSE_MOVE, self._on_scrollbar_hit_move)
        self.on(EventType.MOUSE_UP, self._on_scrollbar_hit_release)
        self.on(EventType.MOUSE_LEAVE, self._on_scrollbar_hit_leave)

        self.on(EventType.MOUSE_WHEEL, self._on_mouse_wheel)
        if self.selectable:
            self.on(EventType.MOUSE_DOWN, self._on_mouse_down)
            self.on(EventType.MOUSE_MOVE, self._on_mouse_move)
            self.on(EventType.MOUSE_UP, self._on_mouse_up)
            self.on(EventType.MOUSE_DOUBLE_CLICK, self._on_double_click)
            self.on(EventType.MOUSE_TRIPLE_CLICK, self._on_triple_click)
            self.on(EventType.KEY_DOWN, self._on_key_down)
            self.on(EventType.CONTEXT_MENU, self._on_context_menu)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin）。
        # 旧实现放在 __init__ 调 get_root_window()（构造期恒 None）→ 死代码，
        # 注册从未生效（F-CON-02）；现由 FocusableMixin.on_mount 在挂载时注册、
        # on_unmount 注销，聚焦时绘制统一焦点环。
        self._init_focusable()
        # FocusableMixin 的 FOCUS_IN / FOCUS_OUT 监听注册在捕获阶段，而 FocusManager
        # 直接以 AT_TARGET 派发焦点事件；这里用目标阶段监听保证焦点态重绘（F-CON-02）。
        self.on(EventType.FOCUS_IN, self._on_focus_repaint)
        self.on(EventType.FOCUS_OUT, self._on_focus_repaint)

        # mono setter 会清空折行度量缓存并同步滚动条对比色，放在全部状态 /
        # 滚动条创建完成后按构造参数赋值（等宽字体影响测量与终端底默认色）。
        self.mono = mono

    @property
    def lines(self) -> List[ConsoleLine]:
        return self._lines

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        self._scrollbar_mode = self.convert_enum(value, ScrollbarMode)
        if self.scrollbar:
            self.scrollbar.mode = self._scrollbar_mode

    @property
    def mono(self) -> bool:
        """是否使用等宽字体（终端 / 代码语义，F-CON-06）。

        True 时文本测量与绘制改用主题等宽字体族（缺 ``font_family_mono`` token
        时平台兜底 ``Consolas``），默认表面色改用终端底 ``theme.bg_code``。
        字体族变化会改变折行 / 行高测量，因此 setter 清空度量缓存。
        """
        return self._mono

    @mono.setter
    def mono(self, value: bool):
        normalized = bool(value)
        if self._mono == normalized:
            return
        self._mono = normalized
        if self.scrollbar is not None:
            self._sync_scrollbar_colors()
        self._invalidate_metrics()
        self.request_repaint()

    def _mono_font_family(self) -> str:
        """等宽字体族：主题 ``font_family_mono`` token 优先，缺省用平台兜底名。

        主题目前没有 ``font_family_mono`` 别名；这里按 getattr 兼容后续新增
        token（有则动态读取，跟随主题切换），无则使用唯一允许的字体族字面量
        ``Consolas``（见模块常量注释）。
        """
        family = getattr(theme_manager.current_theme, "font_family_mono", None)
        if family:
            return str(family).strip().strip("'\"")
        return _PLATFORM_MONO_FONT_FAMILY

    def _line_font(self, line: ConsoleLine) -> Font:
        """行字体（测量与绘制同源）：mono 模式显式传等宽族，否则走 ``Font`` 默认族。"""
        theme = theme_manager.current_theme
        return Font(
            family=self._mono_font_family() if self.mono else None,
            size=line.effective_font_size,
            weight=theme.font_weight_bold if line.bold else theme.font_weight_normal,
            # 时间戳 / 行号 / 数值纵向对齐：等宽数字（§2.2 / §3.5）
            tabular=True,
        )

    # ── 滚动条外扩命中（F-CON-11）──

    def _scrollbar_hit_rect(self) -> Tuple[float, float, float, float]:
        """滚动条外扩命中矩形（Console 局部坐标，视觉 / 布局不变）。

        视觉轨道宽度按 ``expand_hit_rect`` 以中心外扩到
        ``_SCROLLBAR_HIT_MIN_SIZE``（8 → 24）；高度已远超下限保持不变。
        """
        scrollbar = self.scrollbar
        if scrollbar is None:
            return (0.0, 0.0, 0.0, 0.0)
        return expand_hit_rect(
            float(scrollbar.offset_x),
            float(scrollbar.offset_y),
            float(scrollbar.width),
            float(scrollbar.height),
            min_size=_SCROLLBAR_HIT_MIN_SIZE,
        )

    def _scrollbar_thumb_hit_rect(self) -> Tuple[float, float, float, float]:
        """滑块命中矩形（相对滚动条原点），拖动条外扩热区与视觉矩形分离。"""
        scrollbar = self.scrollbar
        if scrollbar is None:
            return (0.0, 0.0, 0.0, 0.0)
        thumb = scrollbar.thumb_rect
        return expand_hit_rect(
            float(thumb.x),
            float(thumb.y),
            float(thumb.width),
            float(thumb.height),
            min_size=_SCROLLBAR_HIT_MIN_SIZE,
        )

    def _scrollbar_visible(self) -> bool:
        """滚动条滑块当前可见（有可滚动内容且滑块尺寸有效）。"""
        scrollbar = self.scrollbar
        if scrollbar is None or self.max_scroll <= 0:
            return False
        thumb = scrollbar.thumb_rect
        return float(thumb.width) > 0 and float(thumb.height) > 0

    def _on_scrollbar_hit_press(self, event) -> None:
        """按下：外扩命中带内启动滑块拖动 / 轨道点击（F-CON-11）。"""
        self._scrollbar_press_claimed = False
        if not hasattr(event, "mouse") or not event.mouse:
            return
        # 事件目标不是 Console（如真实 8px 轨道由 Scrollbar 自身处理）：不接管
        if getattr(event, "target", None) is not self:
            return
        if self.disabled or not self._scrollbar_visible():
            return
        if not contains_hit(self._scrollbar_hit_rect(), event.local_x, event.local_y):
            return

        scrollbar = self.scrollbar
        assert scrollbar is not None
        self._scrollbar_press_claimed = True
        local_x = event.local_x - float(scrollbar.offset_x)
        local_y = event.local_y - float(scrollbar.offset_y)
        if contains_hit(self._scrollbar_thumb_hit_rect(), local_x, local_y):
            # 外扩带与滑块相交：开始拖动（逻辑鼠标捕获在 Console 上，
            # 移出组件 / 窗口仍由 Console 的 move / up 回调继续驱动）
            self._scrollbar_hit_dragging = True
            self._scrollbar_drag_start_offset = self.scroll_offset
            self._scrollbar_drag_start_pos = local_y
            window = self.get_root_window()
            if window is not None:
                window.focus_manager.request_mouse_capture(self)
        else:
            # 轨道点击：与 Scrollbar._scroll_to_position 同口径（视觉几何直接取自滑块）
            track_length = float(scrollbar.height) - float(scrollbar.thumb_rect.height)
            if track_length > 0 and self.max_scroll > 0:
                ratio = max(0.0, min(1.0, local_y / track_length))
                self._on_scrollbar_scroll(int(ratio * self.max_scroll))
        event.stop_propagation()

    def _on_scrollbar_hit_move(self, event) -> None:
        """移动：拖动中滚动内容；未拖动时同步外扩带悬停高亮。"""
        if not hasattr(event, "mouse") or not event.mouse:
            return
        # 拖动期间鼠标捕获在 Console（target 恒为 Console）；非拖动时只处理
        # 目标为 Console（外扩带）的移动，真实轨道悬停由 Scrollbar 自身处理。
        if getattr(event, "target", None) is not self:
            return
        scrollbar = self.scrollbar
        if scrollbar is None:
            return

        if self._scrollbar_hit_dragging:
            if self.disabled:
                self._end_scrollbar_drag()
                return
            local_y = event.local_y - float(scrollbar.offset_y)
            track_length = float(scrollbar.height) - float(scrollbar.thumb_rect.height)
            if track_length > 0 and self.max_scroll > 0:
                ratio = (local_y - self._scrollbar_drag_start_pos) / track_length
                new_offset = int(self._scrollbar_drag_start_offset + ratio * self.max_scroll)
                new_offset = max(0, min(new_offset, int(self.max_scroll)))
                if new_offset != int(self.scroll_offset):
                    self._on_scrollbar_scroll(new_offset)
            event.stop_propagation()
            return

        # 悬停：外扩带命中滑块 → 滑块使用 hover 色（与真实轨道悬停同源视觉）。
        # 以 ``scrollbar.hovered`` 为准：鼠标在真实轨道 / 外扩带之间移动时，
        # Scrollbar 自身的 LEAVE 会先把 hover 置 False，这里再按外扩带恢复。
        hovered = (
            not self.disabled
            and self._scrollbar_visible()
            and contains_hit(self._scrollbar_hit_rect(), event.local_x, event.local_y)
            and contains_hit(
                self._scrollbar_thumb_hit_rect(),
                event.local_x - float(scrollbar.offset_x),
                event.local_y - float(scrollbar.offset_y),
            )
        )
        if hovered != bool(scrollbar.hovered):
            scrollbar.hovered = hovered
            scrollbar.request_repaint()
        self._scrollbar_hovered = hovered

    def _on_scrollbar_hit_release(self, event) -> None:
        if self._scrollbar_hit_dragging:
            self._end_scrollbar_drag()
            event.stop_propagation()

    def _on_scrollbar_hit_leave(self, event) -> None:
        """鼠标离开 Console：清理外扩带悬停高亮（拖动由捕获继续，不在此结束）。"""
        if self._scrollbar_hovered:
            self._scrollbar_hovered = False
            scrollbar = self.scrollbar
            if scrollbar is not None:
                scrollbar.hovered = False
                scrollbar.request_repaint()

    def _end_scrollbar_drag(self) -> None:
        """结束外扩带拖动并释放 Console 独占的逻辑鼠标捕获。"""
        self._scrollbar_hit_dragging = False
        self._release_mouse_capture()

    # ── 交互状态（disabled 只禁交互，不覆盖日志语义色）──

    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源；重写以清理选择 / 拖动 / 光标残留）。

        ``disabled`` 只禁交互（文本选择 / 复制 / 右键菜单 / 滚动条拖动），不覆盖
        语义色：日志内容与级别色（success / warning / danger 等）照常绘制（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        if normalized:
            # 选择 / 拖动期间被程序置为 disabled：清掉选区并释放残留鼠标捕获
            if hasattr(self, "selection_start"):
                self._selection_clear()
                self._release_mouse_capture()
            if hasattr(self, "_scrollbar_hit_dragging"):
                self._scrollbar_hit_dragging = False
                self._scrollbar_hovered = False
            self.set_cursor(CursorType.ARROW)
        scrollbar = getattr(self, "scrollbar", None)
        if scrollbar is not None and scrollbar.disabled != normalized:
            # 内嵌 Scrollbar 同步禁用态：外扩热区归它命中，必须一并闸门
            scrollbar.disabled = normalized
        self._sync_jump_button_visibility()
        self.request_repaint()

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于主题 font_size_sm）。"""
        if self.font_size is not None:
            return self.font_size
        return theme_manager.current_theme.font_size_sm

    @property
    def effective_bg_color(self) -> Color:
        """最终生效的背景色（用户值优先；mono 模式用终端底，否则跟随页面容器底）。

        非 mono 默认与浏览器控制台一致：亮色主题白底、暗色主题深底，日志是页面
        主角，跟随页面底色更统一；``mono=True``（终端 / 代码语义，F-CON-06）改用
        ``theme.bg_code`` 深色代码表面，并随之派生前景色与滚动条对比 token。
        """
        if self.bg_color is not None:
            return self.bg_color
        theme = theme_manager.current_theme
        if self.mono:
            return theme.bg_code
        return theme.bg_container

    @property
    def effective_border_color(self) -> Color:
        """最终生效的边框色（用户值优先，默认主题边框色 ``theme.border``）。"""
        if self.border_color is not None:
            return self.border_color
        return theme_manager.current_theme.border

    @property
    def effective_border_width(self) -> float:
        """最终生效的边框宽度（用户值优先，默认 1px；0 表示不画边框）。"""
        if self.border_width is None:
            return 1.0
        return max(0.0, float(self.border_width))

    @property
    def effective_border_radius(self) -> float:
        """最终生效的圆角半径（用户值优先，默认表面圆角 ``theme.border_radius_lg``）。"""
        if self.border_radius is not None:
            return max(0.0, float(self.border_radius))
        return float(theme_manager.current_theme.border_radius_lg)

    def write(
        self,
        text: str = "",
        type: Optional[Union[ConsoleType, str]] = None,
        color: Optional[ColorLike] = None,
        bold: bool = False,
        font_size: Optional[int] = None,
    ):
        """写入一行文字

        Args:
            text: 文字内容
            type: 颜色类型（default / primary / success / warning / danger / info，
                与 Button/Tag/Text 的颜色名一致；danger 解析为主题 error 语义色）
            color: 颜色值（Color 对象），优先级高于 type
            bold: 是否粗体
            font_size: 字体大小，None 使用默认值
        """
        if type is not None:
            type = self.convert_enum(type, ConsoleType)
        line = ConsoleLine(
            text=text,
            type=type,
            color=color,
            bold=bold,
            # B3-8：未显式指定时保持 None（render 时按当前主题 font_size_sm 解析），
            # 不要把写入瞬间的主题字号固化进行；组件显式 font_size 则作为显式值继承。
            font_size=font_size if font_size is not None else self.font_size,
        )
        removed_count = 0
        self._lines.append(line)
        if self.max_lines and len(self._lines) > self.max_lines:
            removed_count = len(self._lines) - self.max_lines
            self._lines = self._lines[removed_count:]
        if removed_count > 0:
            self._trim_metrics(removed_count)
            self._selection_clear()
        self.request_layout()

    def default(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 DEFAULT 类型文字"""
        self.write(text=text, type=ConsoleType.DEFAULT, bold=bold, font_size=font_size)

    def primary(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 PRIMARY 类型文字"""
        self.write(text=text, type=ConsoleType.PRIMARY, bold=bold, font_size=font_size)

    def success(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 SUCCESS 类型文字"""
        self.write(text=text, type=ConsoleType.SUCCESS, bold=bold, font_size=font_size)

    def warning(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 WARNING 类型文字"""
        self.write(text=text, type=ConsoleType.WARNING, bold=bold, font_size=font_size)

    def danger(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 DANGER 类型文字（主题 error 语义色）"""
        self.write(text=text, type=ConsoleType.DANGER, bold=bold, font_size=font_size)

    def info(self, text: str = "", bold: bool = False, font_size: Optional[int] = None):
        """快捷写入 INFO 类型文字"""
        self.write(text=text, type=ConsoleType.INFO, bold=bold, font_size=font_size)

    def write_lines(self, lines: List[ConsoleLine]):
        """批量写入多行

        Args:
            lines: ConsoleLine 列表
        """
        removed_count = 0
        self._lines.extend(lines)
        if self.max_lines and len(self._lines) > self.max_lines:
            removed_count = len(self._lines) - self.max_lines
            self._lines = self._lines[removed_count:]
        if removed_count > 0:
            self._trim_metrics(removed_count)
            self._selection_clear()
        self.request_layout()

    def _trim_metrics(self, count: int) -> None:
        """丢弃头部 ``count`` 行的度量缓存（与 ``_lines`` 裁剪保持同步）。"""
        if not self._metrics:
            return
        del self._metrics[:count]
        del self._flat[:count]
        self._heights.rebuild([metric.height for metric in self._metrics])

    def clear(self):
        """清空所有内容"""
        self._lines.clear()
        self.scroll_offset = 0
        self.max_scroll = 0
        self._content_height = 0
        self._auto_scroll = True
        self._user_scrolled = False
        self.selection_start = -1
        self.selection_end = -1
        self._metrics.clear()
        self._heights = _HeightIndex()
        self._flat = [0]
        self._font_calibration.clear()
        self._layout_lines.clear()
        self._line_flat_offsets.clear()
        self._sync_jump_button_visibility()
        self.request_layout()

    def scroll_to_bottom(self):
        """滚动到底部并恢复自动跟随（同时隐藏「跳到最新」按钮）"""
        self.scroll_offset = self.max_scroll
        self._auto_scroll = True
        self._user_scrolled = False
        self._update_scrollbar()
        self._build_layout_lines()
        self._sync_jump_button_visibility()
        self.request_repaint()

    #: ``_lines`` 是用户日志数据而非排版缓存：Window 的主题/DPI remeasure 清理
    #: 不得清空（历史 bug：切主题后控制台内容消失）。
    _lines_are_measure_cache = False

    def _invalidate_metrics(self) -> None:
        """丢弃折行 / 行高度量缓存，下一帧按当前字体与宽度重建。

        字体族（mono 切换 / 主题 ``font_family`` 变化）、字号、行距任一变化都会
        改变折行与行高，因此这些路径统一走本方法失效缓存并请求重排。
        """
        self._metrics.clear()
        self._heights = _HeightIndex()
        self._flat = [0]
        self._font_calibration.clear()
        self._layout_lines.clear()
        self._line_flat_offsets.clear()
        self.request_layout()

    def _on_measure_cache_cleared(self) -> None:
        """主题 / DPI / 缩放变化：丢弃折行度量缓存，下一帧按新度量重建。"""
        self._invalidate_metrics()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        self._scrollbar_hit_dragging = False
        self._scrollbar_hovered = False
        self._release_mouse_capture()
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_focus_repaint(self, event=None) -> None:
        """焦点变化：只重绘（焦点环是绘制期属性，不触发布局）。"""
        self.request_repaint()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（AGENTS §18，视觉外扩不扩大命中）。"""
        return focus_ring_bounds(self.width, self.height)

    def _on_theme_changed(self, theme_name: str):
        self._sync_scrollbar_colors()
        self.request_repaint()

    def _sync_scrollbar_colors(self) -> None:
        """滚动条滑块取 Console 表面配色的 AntD token（暗底用暗色算法 fill 家族）。"""
        if self.scrollbar is None:
            return
        colors = console_colors(theme_manager.current_theme, dark_surface=self._is_dark_surface())
        if self.scrollbar.thumb_color != colors.scrollbar:
            self.scrollbar.thumb_color = colors.scrollbar
        if self.scrollbar.thumb_hover_color != colors.scrollbar_hover:
            self.scrollbar.thumb_hover_color = colors.scrollbar_hover

    def _is_dark_surface(self) -> bool:
        """当前终端底色是否为深色（决定用暗色 token 还是页面级 token）。"""
        bg = self.effective_bg_color
        return (0.2126 * bg.r + 0.7152 * bg.g + 0.0722 * bg.b) / 255.0 <= 0.5

    def _code_foreground(self) -> Color:
        """终端底色上的默认前景色（AntD ``colorTextLightSolid`` / ``colorText``）。"""
        return console_colors(
            theme_manager.current_theme, dark_surface=self._is_dark_surface()
        ).text

    def _get_renderer(self):
        if self._renderer_cache:
            return self._renderer_cache
        window = self.get_root_window()
        renderer = getattr(window, "renderer", None)
        if window is not None and renderer is not None:
            self._renderer_cache = renderer
            return self._renderer_cache
        return None

    def _on_scrollbar_scroll(self, offset: int):
        self.scroll_offset = max(0, min(offset, self.max_scroll))
        if self.scroll_offset < self.max_scroll:
            self._user_scrolled = True
            self._auto_scroll = False
        else:
            self._user_scrolled = False
            self._auto_scroll = True
        self._build_layout_lines()
        self._sync_jump_button_visibility()
        self.request_repaint()

    def _on_mouse_wheel(self, event):
        if not self._hit_test_event(event):
            return
        if hasattr(event, "mouse") and event.mouse:
            delta = event.mouse.wheel_delta
            self.scroll_offset = max(0, min(self.scroll_offset - delta, self.max_scroll))
            at_bottom = self.scroll_offset >= self.max_scroll
            self._user_scrolled = not at_bottom
            self._auto_scroll = at_bottom
            # 先重排（可见行升级可能改变内容总高），再同步滚动条
            self._build_layout_lines()
            self._update_scrollbar()
            self._sync_jump_button_visibility()
            self.request_repaint()
            event.stop_propagation()

    def _update_scrollbar(self):
        if self.scrollbar:
            viewport_height = self.height - self.padding_y * 2 if self.height > 0 else 100
            self.scrollbar.update_scroll_state(
                int(self.scroll_offset),
                int(self.max_scroll),
                max(1, int(viewport_height)),
                max(1, int(self._content_height)),
            )

    # ── 「跳到最新」按钮（F-CON-10）：暂停自动滚动的可见状态 ──

    def _should_show_jump_button(self) -> bool:
        """是否显示「跳到最新」：非自动跟随、有可滚动内容且未禁用。"""
        if self.disabled or self._auto_scroll:
            return False
        return self.max_scroll > 0

    def _layout_jump_button(self) -> None:
        """把按钮定位到内容区右下角（内缩主题 spacing token，不占内容布局）。"""
        button = self._jump_button
        button.layout(BoxConstraints(max_width=self.width, max_height=self.height))
        inset = float(theme_manager.current_theme.spacing_xs)
        scrollbar_width = float(self.scrollbar.fixed_size) if self.scrollbar is not None else 0.0
        x = max(0.0, self.width - scrollbar_width - inset - button.width)
        y = max(0.0, self.height - inset - button.height)
        button.set_bounds_internal(x, y, button.width, button.height)

    def _sync_jump_button_visibility(self) -> None:
        """同步「跳到最新」按钮显隐：按钮就是暂停 / 恢复自动滚动的可见反馈。"""
        button = getattr(self, "_jump_button", None)
        if button is None:
            return
        show = self._should_show_jump_button()
        if button.visible == show:
            return
        button.visible = show
        if show:
            return
        # 隐藏时清理 hover / 按下残留；若焦点在按钮上则归还给 Console
        button.clear_interaction_state()
        if button.is_focused():
            window = self.get_root_window()
            if window is not None:
                window.focus_manager.request_focus(self)

    def _hit_test_event(self, event) -> bool:
        if not hasattr(event, "mouse") or not event.mouse:
            return False
        return self.hit_test(event.mouse.x, event.mouse.y)

    def _release_mouse_capture(self) -> None:
        """释放本组件持有的逻辑鼠标捕获（拖动取消 / 禁用清理共用）。"""
        window = self.get_root_window()
        if window is not None and window.focus_manager.get_mouse_capture() is self:
            window.focus_manager.release_mouse_capture(self)

    def _get_flat_text(self) -> str:
        return "\n".join(line.display_text for line in self._lines)

    def _get_flat_offset(self, line_index: int, char_in_line: int) -> int:
        return self._flat[line_index] - self._flat[0] + char_in_line

    def _get_char_index_from_xy(self, x: float, y: float) -> int:
        """局部坐标 → 扁平字符索引（O(log N) 定位行，只测命中行的前缀宽度）。"""
        renderer = self._get_renderer()
        if not renderer or not self._metrics or y < 0:
            return 0

        content_y = y + self.scroll_offset
        if content_y >= self._heights.total:
            # 落在最后一行下方：旧实现返回全文末尾（扁平偏移 - 末尾换行）
            return self._flat[-1] - self._flat[0] - 1

        index = self._index_at_content_y(content_y)
        metric = self._metrics[index]
        if not metric.exact or not metric.segments:
            metric = self._upgrade_metric(renderer, index)
        step = metric.line_h + self.line_spacing
        rel = content_y - self._heights.prefix(index)
        seg_index = int(rel // step) if step > 0 else 0
        seg_index = min(max(seg_index, 0), len(metric.segments) - 1)

        flat_base = self._flat[index] - self._flat[0] + metric.starts[seg_index]
        if x <= 0:
            return flat_base

        text = metric.segments[seg_index]
        font = self._line_font(self._lines[index])
        for i in range(len(text) + 1):
            prefix = text[:i]
            prefix_w = renderer.measure_text(prefix, font)[0] if prefix else 0
            if i < len(text):
                next_w = renderer.measure_text(text[: i + 1], font)[0]
            else:
                next_w = prefix_w + 10
            mid = (prefix_w + next_w) / 2
            if x < mid:
                return flat_base + i
            if x <= next_w:
                return flat_base + i + 1
        return flat_base + len(text)

    def _on_mouse_down(self, event):
        if self.disabled:
            # disabled 只禁交互：不开始选择 / 不抢焦点 / 不阻止事件冒泡
            self._release_mouse_capture()
            return
        if self._scrollbar_press_claimed:
            # 同一次 MOUSE_DOWN 已由滚动条外扩命中接管（目标阶段回调不因
            # stop_propagation 中断同目标后续回调），不得再开始文本选择
            self._scrollbar_press_claimed = False
            return
        if not self.selectable:
            return
        if not self._hit_test_event(event):
            if self.selectable:
                window = self.get_root_window()
                if window and window.focus_manager.get_mouse_capture() is self:
                    window.focus_manager.release_mouse_capture(self)
            return

        lx, ly = event.local_x - self.padding_x, event.local_y - self.padding_y
        button = event.mouse.button if hasattr(event.mouse, "button") else "left"

        self._auto_scroll = False
        self._user_scrolled = True
        self._sync_jump_button_visibility()

        if button != "right":
            pos = self._get_char_index_from_xy(lx, ly)
            self._is_dragging = True
            self.selection_start = pos
            self.selection_end = pos
            self.request_repaint()
            self.request_focus()
            window = self.get_root_window()
            if window:
                window.focus_manager.request_mouse_capture(self)
            event.stop_propagation()

    def _on_context_menu(self, event):
        """右键菜单：复制 / 全选（保持当前选区，不抢焦点）。"""
        if self.disabled or not self.selectable or not self._hit_test_event(event):
            return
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

    def _on_mouse_move(self, event):
        if self.disabled:
            # 禁用时回到箭头光标（不显示手型 / I 型），并终止残留拖动
            if self._is_dragging:
                self._is_dragging = False
            self.set_cursor(CursorType.ARROW)
            return
        if not self._is_dragging or not self.selectable:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        lx, ly = event.local_x - self.padding_x, event.local_y - self.padding_y
        pos = self._get_char_index_from_xy(lx, ly)
        if pos != self.selection_end:
            self.selection_end = pos
            self.request_repaint()

    def _on_mouse_up(self, event):
        if self.disabled:
            self._is_dragging = False
            self._release_mouse_capture()
            return
        if self._is_dragging:
            self._is_dragging = False
            window = self.get_root_window()
            if window and window.focus_manager.get_mouse_capture() is self:
                window.focus_manager.release_mouse_capture(self)

    def _on_double_click(self, event):
        if self.disabled or not self.selectable or not self._hit_test_event(event):
            return
        self._auto_scroll = False
        self._user_scrolled = True
        self._sync_jump_button_visibility()
        lx, ly = event.local_x - self.padding_x, event.local_y - self.padding_y
        pos = self._get_char_index_from_xy(lx, ly)
        flat_text = self._get_flat_text()
        start = pos
        end = pos
        while start > 0 and flat_text[start - 1].isalnum():
            start -= 1
        while end < len(flat_text) and flat_text[end].isalnum():
            end += 1
        self.selection_start = start
        self.selection_end = end
        self.request_repaint()
        event.stop_propagation()

    def _on_triple_click(self, event):
        if self.disabled or not self.selectable or not self._hit_test_event(event):
            return
        self._auto_scroll = False
        self._user_scrolled = True
        self._sync_jump_button_visibility()
        lx, ly = event.local_x - self.padding_x, event.local_y - self.padding_y
        pos = self._get_char_index_from_xy(lx, ly)
        flat_text = self._get_flat_text()
        start = pos
        end = pos
        while start > 0 and flat_text[start - 1] != "\n":
            start -= 1
        while end < len(flat_text) and flat_text[end] != "\n":
            end += 1
        self.selection_start = start
        self.selection_end = end
        self.request_repaint()
        event.stop_propagation()

    def _on_key_down(self, event):
        if self.disabled or not self.selectable:
            return
        if not hasattr(event, "key") or not event.key:
            return
        key_data = event.key
        ctrl_pressed = getattr(key_data, "ctrl", False)
        key_name = getattr(key_data, "key_name", "")
        if ctrl_pressed and key_name == "C" and self.has_selection():
            self._copy_to_clipboard()

    def has_selection(self) -> bool:
        if self.selection_start == -1 or self.selection_end == -1:
            return False
        if self.selection_start == self.selection_end:
            return False
        return True

    def _selection_clear(self):
        self.selection_start = -1
        self.selection_end = -1
        self._is_dragging = False

    def _copy_to_clipboard(self):
        """复制选区到剪贴板；成功后按 ``show_copy_feedback`` 弹轻提示（F-CON-07）。"""
        if self.disabled or not self.has_selection():
            return
        flat_text = self._get_flat_text()
        start = min(self.selection_start, self.selection_end)
        end = max(self.selection_start, self.selection_end)
        selected_text = flat_text[start:end]
        if not selected_text:
            return
        from ...platform import get_system

        copied = get_system().clipboard.set_text(selected_text)
        if copied is False:
            # 复制失败：不弹成功提示（复制行为本身保持原状）
            logger.warning("Console 复制到剪贴板失败")
            return
        logger.info("Console 已复制到剪贴板: %r", selected_text)
        self._show_copy_feedback()

    def _show_copy_feedback(self) -> None:
        """复制成功轻提示（F-CON-07）：有窗口走 Message 服务，无窗口仅日志不抛错。"""
        if not self.show_copy_feedback:
            return
        window = self.get_root_window()
        message = None
        if window is not None:
            try:
                message = window.message
            except Exception:
                # 窗口服务已释放 / 未注册：轻提示是可选反馈，静默降级
                message = None
        if message is None:
            logger.debug("Console 复制成功（无窗口，跳过轻提示）")
            return
        try:
            # 同 key 复用条目：连续 Ctrl+C 时提示原地刷新，不堆叠多条 Message
            message.success("已复制", key=_COPY_FEEDBACK_MESSAGE_KEY)
        except Exception:
            # 轻提示失败不得影响复制结果
            logger.exception("Console 复制成功轻提示打开失败")

    def _select_all(self):
        """全选控制台文本。"""
        if self.disabled:
            return
        text_len = len(self._get_flat_text())
        if text_len > 0:
            self.selection_start = 0
            self.selection_end = text_len
            self.request_repaint()

    def get_preferred_size(self) -> Tuple[float, float]:
        return (300.0, 200.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        scrollbar_width: float = 0.0
        if self.scrollbar:
            scrollbar_width = self.scrollbar.fixed_size

        width = constraints.max_width if constraints.max_width != float("inf") else 300
        height = constraints.max_height if constraints.max_height != float("inf") else 200

        self.width = width
        self.height = height

        # 终端底色可能被实例 bg_color 覆盖，滚动条对比色随之刷新
        self._sync_scrollbar_colors()

        # 度量缓存随宽度/行距签名失效；稳态只补算新行（O(1) 摊销）
        self._ensure_metrics()
        self._content_height = self._cached_content_height()

        viewport_h = height - self.padding_y * 2
        self.max_scroll = max(0.0, self._content_height - viewport_h)

        if self.max_scroll <= 0:
            self.scroll_offset = 0
            self._auto_scroll = True
            self._user_scrolled = False
        elif self._auto_scroll:
            self.scroll_offset = self.max_scroll
        else:
            self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        # 物化可见行：会把可见的估算行升级为精确度量，高度可能变化，
        # 因此再刷新一次滚动几何（自动跟随则重新贴底）。
        self._materialize_visible(viewport_h)
        self._content_height = self._cached_content_height()
        self.max_scroll = max(0.0, self._content_height - viewport_h)
        if self._auto_scroll:
            self.scroll_offset = self.max_scroll
        else:
            self.scroll_offset = max(0.0, min(self.scroll_offset, self.max_scroll))
        self._materialize_visible(viewport_h)

        if self.scrollbar:
            self.scrollbar.update_scroll_state(
                int(self.scroll_offset),
                int(self.max_scroll),
                max(1, int(viewport_h)),
                max(1, int(self._content_height)),
            )
            sb_x = width - scrollbar_width - console_metrics()["scrollbar_gap"]
            sb_y = self.padding_y
            sb_h = height - self.padding_y * 2
            self.scrollbar.set_bounds_internal(sb_x, sb_y, scrollbar_width, sb_h)

        # 「跳到最新」按钮只做浮层定位（不参与内容布局），显隐跟随滚动状态
        self._layout_jump_button()
        self._sync_jump_button_visibility()

        return (width, height)

    def _get_content_width(self) -> float:
        sb_width = self.scrollbar.fixed_size if self.scrollbar else 0
        return max(1, self.width - sb_width - self.padding_x * 2)

    def _wrap_text(self, renderer, text: str, font: Font, max_width: float) -> List[str]:
        if not text:
            return [""]

        paragraphs = text.split("\n")
        all_lines: List[str] = []

        for paragraph in paragraphs:
            if not paragraph:
                all_lines.append("")
                continue

            if " " in paragraph:
                tokens = paragraph.split(" ")
            elif any("\u4e00" <= c <= "\u9fff" for c in paragraph):
                tokens = list(paragraph)
            else:
                tokens = [paragraph]

            current_line = ""
            for token in tokens:
                separator = " " if current_line and " " in paragraph else ""
                test_line = current_line + separator + token
                tw, _ = renderer.measure_text(test_line, font)

                if tw <= max_width:
                    current_line = test_line
                else:
                    if current_line:
                        all_lines.append(current_line)
                    tw_single, _ = renderer.measure_text(token, font)
                    if tw_single > max_width and len(token) > 1:
                        char_line = ""
                        for ch in token:
                            test_cl = char_line + ch
                            tcw, _ = renderer.measure_text(test_cl, font)
                            if tcw <= max_width:
                                char_line = test_cl
                            else:
                                if char_line:
                                    all_lines.append(char_line)
                                char_line = ch
                        if char_line:
                            all_lines.append(char_line)
                    else:
                        current_line = token

            if current_line:
                all_lines.append(current_line)

        return all_lines if all_lines else [text]

    # ==================== 度量缓存（虚拟化核心） ====================

    #: 首帧直接精确建表的行数上限；超过则只做估算，可见时再精确升级
    _EXACT_BUILD_LIMIT = 256

    def _cached_content_height(self) -> float:
        """内容总高（行高 Fenwick 树的全量和，O(1)）。"""
        return self._heights.total

    def _calculate_content_height(self) -> float:
        """兼容入口：确保度量缓存后返回 O(1) 的内容总高。"""
        self._ensure_metrics()
        return self._cached_content_height()

    def _ensure_metrics(self) -> None:
        """补齐度量缓存。

        - 宽度 / 行距签名变化（含首次布局、resize、padding 变更）→ 全量重建一次；
        - 否则只为新追加的行补算（追加 = O(1) 摊销，不再重排历史行）；
        - 行数超过 ``_EXACT_BUILD_LIMIT`` 时只建「估算高度」，可见时再精确升级。
        """
        renderer = self._get_renderer()
        if renderer is None or self.width <= 0:
            return

        width = self._get_content_width()
        spacing = float(self.line_spacing)
        if (
            self._metrics_width is None
            or abs(self._metrics_width - width) >= 0.5
            or self._metrics_spacing != spacing
            or len(self._metrics) > len(self._lines)
        ):
            self._rebuild_metrics(renderer, width, spacing)
            return

        missing = self._lines[len(self._metrics) :]
        if missing:
            self._append_metrics(renderer, missing, width, spacing)

    def _rebuild_metrics(self, renderer, width: float, spacing: float) -> None:
        self._metrics.clear()
        self._heights = _HeightIndex()
        self._flat = [0]
        self._metrics_width = width
        self._metrics_spacing = spacing
        self._font_calibration.clear()
        if self._lines:
            self._append_metrics(renderer, self._lines, width, spacing)

    def _append_metrics(self, renderer, lines: List[ConsoleLine], width: float, spacing: float) -> None:
        """批量建表：总量小走精确测量，超量走估算（可见时精确升级）。

        批量路径先把顶点数攒成列表，最后一次 ``_HeightIndex.extend`` 构建
        （O(N)），避免每行一次 Fenwick 追加的 Python 循环开销。
        """
        exact = len(self._metrics) + len(lines) <= self._EXACT_BUILD_LIMIT
        metrics: List[_LineMetrics] = []
        heights: List[float] = []
        flats: List[int] = []
        flat = self._flat[-1] if self._flat else 0
        for line in lines:
            if exact:
                metric = self._build_exact_metric(renderer, line, width, spacing)
            else:
                metric = self._build_estimated_metric(renderer, line, width, spacing)
            metrics.append(metric)
            heights.append(metric.height)
            flat += len(line.display_text) + 1
            flats.append(flat)
        self._metrics.extend(metrics)
        self._flat.extend(flats)
        self._heights.extend(heights)

    def _build_exact_metric(
        self, renderer, line: ConsoleLine, width: float, spacing: float
    ) -> _LineMetrics:
        # 字体走 _line_font：mono 模式下测量与绘制使用同一等宽族（F-CON-06）
        font = self._line_font(line)
        text = line.display_text if line.display_text else " "
        segments = self._wrap_line(renderer, text, font, width)
        _, measured_h = renderer.measure_text("A", font)
        line_h = self._effective_line_height(float(measured_h), spacing)

        # char_start 的推导必须与旧实现逐字一致（换行丢弃的分隔空格不计入）
        starts: List[int] = []
        char_pos = 0
        for seg_text in segments:
            starts.append(char_pos)
            char_pos += len(seg_text)
            if char_pos < len(text) and text[char_pos] == "\n":
                char_pos += 1

        return _LineMetrics(segments, starts, line_h, (line_h + spacing) * len(segments))

    def _effective_line_height(self, measured_height: float, spacing: float) -> float:
        """行框高度：``console.line_height`` 令牌决定整行节拍（GUIDE_design §3.3 日志行高 20）。

        ``line_spacing`` 是行框内留白（令牌高度扣除间距 = 文字行框），因此
        ``line_h + spacing`` 始终等于令牌行高；显式更大的 ``font_size`` /
        ``ConsoleLine.font_size`` 不得被压缩，以实测高度为下限。
        compact 主题下 ``line_height_sm`` 收缩到 18，行高随之收缩。
        """
        token = float(console_metrics()["line_height"])
        return max(measured_height, token - spacing)

    def _build_estimated_metric(
        self, renderer, line: ConsoleLine, width: float, spacing: float
    ) -> _LineMetrics:
        # 估算路径不实例化 Font（超大量行时 Font 构造本身也是成本）；
        # 等宽族参与标定缓存键，mono 切换后首行会重新标定（F-CON-06）
        size = line.effective_font_size
        theme = theme_manager.current_theme
        weight = theme.font_weight_bold if line.bold else theme.font_weight_normal
        family = self._mono_font_family() if self.mono else None
        ascii_width, wide_width, measured_h = self._calibrate(renderer, size, weight, family)
        line_h = self._effective_line_height(measured_h, spacing)
        text = line.display_text if line.display_text else " "
        segments = _estimate_segment_count(text, ascii_width, wide_width, width)
        return _LineMetrics([], [], line_h, (line_h + spacing) * segments, exact=False)

    def _calibrate(
        self, renderer, size: int, weight: int, family: Optional[str] = None
    ) -> Tuple[float, float, float]:
        """估算用的字符宽度标定：ASCII 平均宽 / 全角宽 / 行高（每种字体只测 3 次）。

        ``family`` 为 None 表示走 ``Font`` 默认主题族；mono 模式传等宽族，
        缓存键包含族名，主题 / mono 切换后标定不会串用（F-CON-06）。
        """
        key = (family, size, weight)
        cached = self._font_calibration.get(key)
        if cached is not None:
            return cached
        font = Font(family=family, size=size, weight=weight)
        ascii_width = renderer.measure_text("abcdefghijklmnopqrstuvwxyz0123456789", font)[0] / 36.0
        wide_width = renderer.measure_text("中文测试", font)[0] / 4.0
        line_h = float(renderer.measure_text("A", font)[1])
        calibration = (
            max(1.0, ascii_width),
            max(1.0, wide_width),
            max(1.0, line_h),
        )
        self._font_calibration[key] = calibration
        return calibration

    def _upgrade_metric(self, renderer, index: int) -> _LineMetrics:
        """把第 ``index`` 行的估算度量替换为精确度量（O(log N) 更新前缀和）。"""
        line = self._lines[index]
        metric = self._build_exact_metric(
            renderer, line, self._get_content_width(), float(self.line_spacing)
        )
        self._metrics[index] = metric
        self._heights.update(index, metric.height)
        return metric

    def _wrap_line(self, renderer, text: str, font: Font, width: float) -> List[str]:
        """单行折行：优先用一次 measure_text_cumulative（比逐 token 快 2–4 倍）。

        折行结果与 ``_wrap_text`` 逐段一致；上下文不支持累积宽度时回退旧实现。
        """
        measure_cumulative = getattr(renderer, "measure_text_cumulative", None)
        if measure_cumulative is None:
            measure_cumulative = getattr(
                getattr(renderer, "_measure_context", None), "measure_text_cumulative", None
            )
        if measure_cumulative is not None:
            cumulative = measure_cumulative(text, font)
            if len(cumulative) >= len(text) + 1:
                return _wrap_by_cumulative(text, cumulative, width)
        return self._wrap_text(renderer, text, font, width)

    def _index_at_content_y(self, y: float) -> int:
        """内容坐标 Y → 行索引（Fenwick 树下探，O(log N)）。"""
        return self._heights.index_at(y)

    def _visible_range(self, viewport_h: float) -> Tuple[int, int]:
        count = len(self._metrics)
        if count == 0:
            return (0, -1)
        first = max(0, self._index_at_content_y(self.scroll_offset) - 1)
        last = min(count - 1, self._index_at_content_y(self.scroll_offset + viewport_h) + 1)
        return (first, last)

    def _materialize_visible(self, viewport_h: float) -> None:
        """只物化可见行（±1 行 overscan），并把可见的估算行升级为精确度量。

        升级只发生在可见区：视口上方（锚点之上）的行高度变化会把视图顶下去，
        因此按「锚点之上高度变化量」补偿 ``scroll_offset``，保证滚动不跳。
        """
        self._layout_lines.clear()
        self._line_flat_offsets.clear()
        count = len(self._metrics)
        if count == 0:
            return

        viewport_h = max(1.0, viewport_h)
        first, last = self._visible_range(viewport_h)
        renderer = self._get_renderer()
        if renderer is not None and self.width > 0:
            anchor = self._index_at_content_y(self.scroll_offset)
            shift = 0.0
            for index in range(first, last + 1):
                metric = self._metrics[index]
                if metric.exact:
                    continue
                old_height = metric.height
                exact = self._upgrade_metric(renderer, index)
                if index < anchor:
                    # 视口上方的行变高/变矮：补偿滚动偏移，避免视图跳动
                    shift += exact.height - old_height
            if shift:
                self.scroll_offset = max(0.0, self.scroll_offset + shift)
            first, last = self._visible_range(viewport_h)

        for index in range(first, last + 1):
            metric = self._metrics[index]
            line = self._lines[index]
            y = self.padding_y + self._heights.prefix(index) - self.scroll_offset
            for seg_index, seg_text in enumerate(metric.segments):
                self._layout_lines.append(
                    _WrappedLine(
                        line=line,
                        line_index=index,
                        segment_text=seg_text,
                        char_start=metric.starts[seg_index],
                        char_end=metric.starts[seg_index] + len(seg_text),
                        x=self.padding_x,
                        y=y + seg_index * (metric.line_h + self.line_spacing),
                        height=metric.line_h,
                    )
                )
            self._line_flat_offsets.append(self._flat[index] - self._flat[0])

    def _build_layout_lines(self):
        """重排入口（滚动/滚动条路径）：只重建可见区，不重算历史行折行。"""
        self._ensure_metrics()
        viewport_h = self.height - self.padding_y * 2
        self._materialize_visible(viewport_h)
        # 可见行从估算升级为精确度量后内容总高会变，需要刷新滚动几何
        self._content_height = self._cached_content_height()
        self.max_scroll = max(0.0, self._content_height - viewport_h)
        if self._auto_scroll:
            self.scroll_offset = self.max_scroll
        else:
            self.scroll_offset = max(0.0, min(self.scroll_offset, self.max_scroll))
        self._materialize_visible(viewport_h)

    def render(self, context: IGraphicsContext):
        self._renderer_cache = context

        viewport_w = self.width
        viewport_h = self.height
        sb_width = self.scrollbar.fixed_size if self.scrollbar else 0

        content_w = viewport_w - sb_width
        radius = self.effective_border_radius

        # 绘制背景（覆盖全宽，包括滚动条区域）。圆角为 0 时也必须有背景，
        # 否则默认控制台没有终端底色、只有文字浮在父容器上。
        bg_rect = Rect(0, 0, viewport_w, viewport_h)
        context.draw_rectangle(
            bg_rect,
            fill_color=self.effective_bg_color,
            border_color=None,
            radius=radius,
        )

        context.save_clip()
        context.clip_rect(0, 0, content_w, viewport_h)

        if not self._layout_lines:
            self._build_layout_lines()

        # 空态（F-CON-01 / GUIDE_design §3.4）：无日志行时在内容区居中绘制
        # 统一空态（图形 + 说明），不覆盖滚动条 / 边框；有行时零绘制。
        if not self._lines:
            draw_empty_state(
                context,
                Rect(0, 0, content_w, viewport_h),
                description=_EMPTY_DESCRIPTION,
                details=_EMPTY_DETAILS,
            )

        if self.has_selection() and self.selectable and not self.disabled:
            self._render_selection(context)

        default_color = self._code_foreground()
        for wl in self._layout_lines:
            # 视口外行不绘制：大缓冲时避免逐行 draw_text 造成整帧卡顿
            if wl.y + wl.height < 0 or wl.y > viewport_h:
                continue
            text = wl.segment_text
            if not text:
                continue
            font = self._line_font(wl.line)
            # 未指定颜色 / type=DEFAULT 的行用终端前景色（主题 text 面向页面底色）
            if wl.line.color is None and wl.line.type in (None, ConsoleType.DEFAULT):
                color_obj = default_color
            else:
                color_obj = wl.line.effective_color
            text_rect = Rect(wl.x, wl.y, content_w - wl.x, wl.height)
            context.draw_text(text, text_rect, font, color_obj)

        context.restore_clip()

        if self.scrollbar and self.scrollbar.visible:
            self.scrollbar.paint(context)

        # 「跳到最新」按钮（F-CON-10）：叠在内容 / 滚动条之上、边框之下
        self._jump_button.paint(context)

        # 边框最后绘制：内容 / 滚动条都不得盖住边框，否则圆角处会“断线”。
        border_width = self.effective_border_width
        if border_width > 0:
            context.draw_rectangle(
                bg_rect,
                fill_color=None,
                border_color=self.effective_border_color,
                border_width=border_width,
                radius=radius,
            )

        # focus-visible：统一焦点环（2px 10% primary 外环 + 1px primary 边框；
        # 未聚焦时零绘制）。绘制期属性，不触发布局（F-CON-02）。
        self.paint_focus_ring(context, bg_rect, radius=radius, border_width=theme_manager.current_theme.line_width)

    def _render_selection(self, context: IGraphicsContext):
        flat_text = self._get_flat_text()
        start = min(self.selection_start, self.selection_end)
        end = max(self.selection_start, self.selection_end)
        if start >= len(flat_text) or end <= 0:
            return

        sel_color = theme_manager.current_theme.text_selection_bg

        for wl in self._layout_lines:
            if wl.y + wl.height < 0 or wl.y > self.height:
                continue
            text = wl.segment_text
            if not text:
                continue
            font = self._line_font(wl.line)

            seg_flat_start = self._get_flat_offset(wl.line_index, wl.char_start)
            seg_flat_end = self._get_flat_offset(wl.line_index, wl.char_end)

            if end <= seg_flat_start or start >= seg_flat_end:
                continue

            sel_start_in_seg = max(0, start - seg_flat_start)
            sel_end_in_seg = min(len(text), end - seg_flat_start)

            prefix_start = text[:sel_start_in_seg]
            prefix_end = text[:sel_end_in_seg]
            sel_start_x = context.measure_text(prefix_start, font)[0] if prefix_start else 0
            sel_end_x = context.measure_text(prefix_end, font)[0] if prefix_end else 0
            sel_width = sel_end_x - sel_start_x

            sel_rect = Rect(wl.x + sel_start_x, wl.y, sel_width, wl.height)
            context.draw_rectangle(sel_rect, fill_color=sel_color)
