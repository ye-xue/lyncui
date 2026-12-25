"""
Pagination 分页器组件
用于数据分页导航
"""

import math
from typing import Any, Callable, List, Optional, Tuple, Union, cast

from ...core import Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._glyph_cache import paint_glyph_cached
from .._metrics import pagination_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..display.icons import Left, Right
from ..enums import ComponentSize


class Pagination(FocusableMixin, Component):
    """
    分页器组件

    特性：
    - 支持页码导航
    - 支持上一页/下一页
    - 支持总条数显示
    - 支持每页条数选择
    - 支持页码省略
    - 空数据（total=0）且无附属内容时整体不渲染（对齐 antd，F-NAV-28）

    用法：
        Pagination(total=100, page_size=10, on_change=lambda page, size: print(page, size))

    """

    # ── 声明式属性（reactive_attr）──
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    pager_count = reactive_attr(default=7, invalidates="layout")
    btn_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    gap: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")

    simple = reactive_attr(default=False, invalidates="layout")

    # current/total/page_size 保留手写 property：setter 含值钳制
    _current: int
    _total: int
    _page_size: int
    _show_total: Optional[Callable[[int, Tuple[int, int]], str]]
    _show_size_changer: bool
    _quick_jumper: bool
    _size_select: Optional[Component]
    _jump_input: Optional[Component]
    _size_rect: Optional[Tuple[float, float, float, float]]
    _jump_rect: Optional[Tuple[float, float, float, float]]
    _jump_prefix_rect: Optional[Tuple[float, float, float, float]]
    _jump_suffix_rect: Optional[Tuple[float, float, float, float]]
    _size_inner: Optional[Component]
    #: 键盘焦点所在分页按钮索引（_get_pager_rects 下标；-1 表示未同步，F-NAV-05）
    _focus_pager_index: int

    @property
    def show_size_changer(self) -> bool:
        return self._show_size_changer

    @show_size_changer.setter
    def show_size_changer(self, value: bool):
        value = bool(value)
        if self._show_size_changer == value:
            return
        self._show_size_changer = value
        self._sync_widgets()
        self.request_layout()

    @property
    def quick_jumper(self) -> bool:
        return self._quick_jumper

    @quick_jumper.setter
    def quick_jumper(self, value: bool):
        value = bool(value)
        if self._quick_jumper == value:
            return
        self._quick_jumper = value
        self._sync_widgets()
        self.request_layout()

    @property
    def show_total(self) -> Optional[Callable[[int, Tuple[int, int]], str]]:
        """总条数文本格式化函数 ``fn(total, range) -> str``；None 不显示。"""
        return self._show_total

    @show_total.setter
    def show_total(self, value: Optional[Callable[[int, Tuple[int, int]], str]]):
        if value is not None and not callable(value):
            raise TypeError("Pagination.show_total 必须是 None 或 (total, range) -> str 函数")
        self._show_total = value
        self.request_layout()

    def _total_range(self) -> Tuple[int, int]:
        if self._total <= 0:
            return (0, 0)
        start = (self._current - 1) * self._page_size + 1
        return (start, min(self._total, start + self._page_size - 1))

    def _total_text(self) -> Optional[str]:
        if self._show_total is None:
            return None
        return self._show_total(self._total, self._total_range())

    @property
    def effective_btn_size(self) -> int:
        """页码按钮尺寸（用户值优先于 size 档位默认值）。"""
        if self.btn_size is not None:
            return int(self.btn_size)
        return pagination_metrics(self.size)["btn_size"]

    @property
    def effective_gap(self) -> int:
        """按钮间距（用户值优先于 size 档位 metrics 默认值）。"""
        if self.gap is not None:
            return int(self.gap)
        return pagination_metrics(self.size)["gap"]

    @property
    def current(self) -> int:
        return self._current

    @current.setter
    def current(self, value: int):
        page = max(1, min(int(value), self._total_pages))
        if self._current == page:
            return
        self._current = page
        # 页码数量 / 简洁模式文案宽度随 current 变化（几何在 layout 中计算），
        # 只 repaint 会按新几何绘制但 self.width 不更新，越界压邻组件（P1）。
        self.request_layout()

    @property
    def total(self) -> int:
        return self._total

    @total.setter
    def total(self, value: int):
        self._total = max(0, value)
        self._current = max(1, min(self._current, self._total_pages))
        self.request_layout()

    @property
    def page_size(self) -> int:
        return self._page_size

    @page_size.setter
    def page_size(self, value: int):
        self._page_size = max(1, value)
        self._current = max(1, min(self._current, self._total_pages))
        if self._size_inner is not None:
            self._size_inner.value = str(self._page_size)  # type: ignore[attr-defined]
        self.request_layout()

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        self._sync_widgets()
        self.request_repaint()

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        return pagination_metrics(self.size)["font_size"]

    @property
    def on_change(self):
        return self._on_change

    @on_change.setter
    def on_change(self, value):
        self._on_change = value

    @property
    def _total_pages(self) -> int:
        if self._total <= 0:
            return 1
        return math.ceil(self._total / self._page_size)

    @property
    def _has_accessories(self) -> bool:
        """是否有独立于页码行的附属内容（总数文本 / 每页条数 / 跳页输入）。"""
        return self._show_total is not None or self._show_size_changer or self._quick_jumper

    @property
    def _is_empty(self) -> bool:
        """空数据且无附属内容：整个分页器不可见（F-NAV-28，对齐 antd 隐藏）。

        ``total == 0`` 时页码行（页码「1」与上一页/下一页箭头）没有意义，一律不绘制；
        仅当显式配置了 ``show_total`` / ``show_size_changer`` / ``quick_jumper`` 等
        附属内容时才保留容器（否则布局为 0×0，完全不可见）。
        """
        return self._total == 0 and not self._has_accessories

    def __init__(
        self,
        total: int = 0,
        page_size: int = 10,
        current: int = 1,
        on_change: Optional[Callable[[int, int], None]] = None,
        show_total: Optional[Callable[[int, Tuple[int, int]], str]] = None,
        pager_count: int = 7,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        btn_size: Optional[int] = None,
        gap: Optional[int] = None,
        font_size: Optional[int] = None,
        show_size_changer: bool = False,
        quick_jumper: bool = False,
        simple: bool = False,
        page_size_options: Optional[List[int]] = None,
        disabled: bool = False,
        **kwargs,
    ):
        """
        Args:
            total: 数据总条数（为 0 且无附属内容时不渲染页码「1」与箭头，整组件隐藏）
            page_size: 每页显示条数
            current: 当前页码
            on_change: 用户翻页回调，接收 (page, page_size)
            show_total: None 不显示总数；或 fn(total, range) -> str
            pager_count: 页码区最多显示的项数（含首末页与省略号；默认 7，小于 5 按 5 处理）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），决定按钮尺寸/字号的默认值
            btn_size: 页码按钮尺寸（None 使用 size 档位默认值）
            gap: 按钮之间的间距（None 使用 size 档位 metrics 默认值）
            font_size: 字体大小
            show_size_changer: 显示每页条数选择器
            quick_jumper: 显示快速跳页输入框
            simple: 简洁模式（仅上一页 / 页码 / 下一页）
            page_size_options: 每页条数候选（默认 10/20/50/100）
            disabled: 禁用交互（不覆盖 primary 等语义色，AGENTS §6）
            **kwargs: 基类 Component 参数（如 key, id, on_click 等）
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._hovered_pager = -1
        # 键盘焦点所在分页按钮（roving focus；首次获得焦点时对齐当前页）
        self._focus_pager_index = -1
        # 最近一次 layout 的可用宽度（None = 尚未布局，按首选宽度生成几何）
        self._layout_width: Optional[float] = None
        # 总数文本是否放得下（窄约束下放不下时整个省略，不绘制半个元素）
        self._total_shown = True
        self._on_change = on_change
        self._current = 1
        self._total = 0
        self._page_size = 10
        self._show_total = None
        self._show_size_changer = False
        self._quick_jumper = False
        self._size_select: Optional[Component] = None
        self._size_inner: Optional[Component] = None
        self._jump_input: Optional[Component] = None
        self._size_rect: Optional[Tuple[float, float, float, float]] = None
        self._jump_rect: Optional[Tuple[float, float, float, float]] = None
        self._page_size_options: List[int] = []
        self.page_size_options = list(page_size_options or [10, 20, 50, 100])
        self.simple = simple
        self.disabled = disabled

        self.total = total
        self.page_size = page_size
        self.current = max(1, min(current, self._total_pages))
        self.show_total = show_total
        self.pager_count = pager_count
        self.size = self.convert_enum(size, ComponentSize)
        self.btn_size = btn_size
        self.gap = gap
        self.font_size = font_size
        self.show_size_changer = show_size_changer
        self.quick_jumper = quick_jumper
        self._sync_widgets()

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)

        # 焦点：注册 FocusManager + 焦点环（FocusableMixin）；方向键在分页按钮间移动，
        # Enter / Space 翻页（F-NAV-05）。
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_IN, self._on_focus_in)
        self.on(EventType.FOCUS_OUT, self._on_focus_out)

    # ==================== 焦点 / 键盘 ====================

    def _pager_is_actionable(self, key) -> bool:
        """分页按钮是否可激活（省略号 / 越界 prev-next / 当前页不产生翻页）。"""
        if key == "prev":
            return self._current > 1
        if key == "next":
            return self._current < self._total_pages
        return isinstance(key, int)

    def _focusable_pager_indices(self) -> List[int]:
        """可聚焦（可激活）的分页按钮索引，按渲染顺序。"""
        return [
            index
            for index, rect in enumerate(self._get_pager_rects())
            if self._pager_is_actionable(rect[0])
        ]

    def _sync_focus_pager(self) -> None:
        """把焦点索引对齐到分页按钮：无效时优先当前页，其次首个可用按钮。"""
        rects = self._get_pager_rects()
        allowed = self._focusable_pager_indices()
        if self._focus_pager_index in allowed:
            return
        for index, rect in enumerate(rects):
            if rect[0] == self._current and index in allowed:
                self._focus_pager_index = index
                return
        self._focus_pager_index = allowed[0] if allowed else -1

    def _on_focus_in(self, event=None) -> None:
        self._sync_focus_pager()
        self.request_repaint()

    def _on_focus_out(self, event=None) -> None:
        self.request_repaint()

    def _move_focus_pager(self, step: int) -> bool:
        """在可激活按钮间循环移动（跳过省略号 / 越界箭头）。"""
        allowed = self._focusable_pager_indices()
        if not allowed:
            return False
        self._sync_focus_pager()
        if self._focus_pager_index not in allowed:
            self._focus_pager_index = allowed[0]
        else:
            position = allowed.index(self._focus_pager_index)
            self._focus_pager_index = allowed[(position + step) % len(allowed)]
        self.request_repaint()
        return True

    def _activate_pager(self, key) -> None:
        """激活分页按钮：与鼠标按下同一套翻页语义（含 on_change 回调）。"""
        new_page = self._current
        if key == "prev":
            new_page = self._current - 1
        elif key == "next":
            new_page = self._current + 1
        elif isinstance(key, int):
            new_page = key
        else:
            return
        self._apply_user_page(new_page, focus_key=key)

    def _apply_user_page(self, new_page: int, focus_key=None) -> bool:
        """用户翻页的唯一出口：更新页码、请求重排（页码/简洁模式文本宽度会变）、
        回调并同步焦点索引。"""
        if new_page == self._current or not (1 <= new_page <= self._total_pages):
            return False
        # 走 current setter：成功更新后由它统一 request_layout，
        # 避免各交互路径只 repaint 导致宽度/几何陈旧（选中页 6 后 > 被裁掉）。
        self.current = new_page
        if focus_key is not None:
            self._focus_pager_with_key(focus_key)
        if self._on_change:
            self._on_change(new_page, self._page_size)
        self.request_repaint()
        return True

    def _focus_pager_with_key(self, key) -> None:
        """把焦点索引对齐到指定分页按钮键（翻页后按钮列表位置可能变化）。"""
        for index, rect in enumerate(self._get_pager_rects()):
            if rect[0] == key:
                self._focus_pager_index = index
                return
        self._sync_focus_pager()

    def _handle_key_down(self, event) -> None:
        """键盘导航：方向键移动焦点并翻页（与 RadioGroup/Tabs 同一自动激活语义），
        Enter / Space 激活当前焦点按钮（重复确认幂等，F-NAV-05）。"""
        if event.target is not self or self.disabled or not self.is_focused() or self._is_empty:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        handled = True
        if name in ("ArrowLeft", "ArrowUp", "PageUp"):
            self._move_focus_pager(-1)
            self._activate_focused_pager()
        elif name in ("ArrowRight", "ArrowDown", "PageDown"):
            self._move_focus_pager(1)
            self._activate_focused_pager()
        elif name in ("Enter", "Space"):
            self._activate_focused_pager()
        else:
            handled = False
        if handled:
            event.stop_propagation()

    def _activate_focused_pager(self) -> None:
        """激活键盘焦点所在分页按钮（按 ``_get_pager_rects`` 下标）。"""
        rects = self._get_pager_rects()
        self._sync_focus_pager()
        if 0 <= self._focus_pager_index < len(rects):
            self._activate_pager(rects[self._focus_pager_index][0])

    def _paint_focus_ring_at_pager(self, context: IGraphicsContext, offset_x: float) -> None:
        """在焦点分页按钮处绘制统一焦点环（仅聚焦时，绘制期属性）。"""
        if self.disabled or not self.is_focused():
            return
        rects = self._get_pager_rects()
        self._sync_focus_pager()
        if not (0 <= self._focus_pager_index < len(rects)):
            return
        _, rx, ry, rw, rh = rects[self._focus_pager_index]
        self.paint_focus_ring(
            context,
            Rect(offset_x + rx, ry, rw, rh),
            radius=float(resolve_component_tokens("Pagination", self.size)["item_border_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（AGENTS §18，视觉外扩不扩大命中）。"""
        return focus_ring_bounds(self.width, self.height)

    def _get_pagers(self) -> List:
        """按首选 ``pager_count`` 生成的页码项（总数恒 ≤ ``max(5, pager_count)``）。

        ``pager_count`` 含首末页与省略号：总页数超出时恒返回同样数量的项
        （默认 7：``1 2 3 4 5 … 末页`` / ``1 … 中间3页 … 末页`` / ``1 … 末页-4..末页``），
        这样换页时页码行宽度不抖动。
        """
        count = max(5, int(self.pager_count))
        return self._compute_pagers(self._total_pages, self._current, count)

    def _compute_pagers(self, total_pages: int, current: int, count: int) -> List:
        """生成总项数恰为 ``count``（总页数更少时为全部页码）的页码项列表。"""
        if total_pages <= 0:
            return []
        count = max(5, int(count))
        if total_pages <= count:
            return list(range(1, total_pages + 1))
        current = max(1, min(int(current), total_pages))
        window = count - 2
        if current <= window:
            # 靠近首页：1..window + 省略号 + 末页
            return [*range(1, window + 1), "next_ellipsis", total_pages]
        if current > total_pages - window:
            # 靠近末页：首页 + 省略号 + 末页-window+1..末页
            start = total_pages - window + 1
            return [1, "prev_ellipsis", *range(start, total_pages + 1)]
        # 中间：首页 + 省略号 + 居中连续页码 + 省略号 + 末页
        middle = count - 4
        start = current - (middle - 1) // 2
        start = max(2, min(start, total_pages - middle))
        return [1, "prev_ellipsis", *range(start, start + middle), "next_ellipsis", total_pages]

    def _fit_pagers(self, target: int) -> List:
        """窄约束下缩减页码项，使总项数不超过 ``target``（仍含当前页）。"""
        total_pages = self._total_pages
        if total_pages <= 0 or target <= 0:
            return []
        if target >= total_pages:
            return list(range(1, total_pages + 1))
        if target >= 5:
            return self._compute_pagers(total_pages, self._current, target)
        current = max(1, min(self._current, total_pages))
        if target >= 3:
            # 极窄时退化为「首页 / 当前页 / 末页」，保持元素完整可点
            items: List = [1]
            if current not in (1, total_pages):
                items.append(current)
            if total_pages not in items:
                items.append(total_pages)
            return items[:target]
        return [current]

    def _fitted_pagers(self) -> Optional[List]:
        """按当前布局可用宽度适配的页码项；返回 None 表示页码行整体放不下。"""
        if self._total == 0:
            return None
        full = self._get_pagers()
        if self._layout_width is None:
            return full
        btn = self.effective_btn_size
        gap = self.effective_gap
        step = btn + gap
        if step <= 0:
            return full
        available = self._layout_width - self._get_offset_x()
        if available < btn - 1e-6:
            return None
        max_slots = int(math.floor((available + gap) / step + 1e-9))
        full_slots = len(full) + 2
        if max_slots >= full_slots:
            return full
        if max_slots < 2:
            return None
        return self._fit_pagers(max_slots - 2)

    def _simple_label(self) -> str:
        """简洁模式的中间文本：``当前页 / 总页数``。"""
        return f"{self._current} / {self._total_pages}"

    def _simple_blocks(self) -> List[Tuple]:
        """简洁模式三块区域的首选几何：上一页 / 中间文本 / 下一页。"""
        btn = self.effective_btn_size
        gap = self.effective_gap
        metrics = pagination_metrics(self.size)
        label_w = max(
            float(btn),
            self._measure_text_width(self._simple_label(), self.effective_font_size)
            + 2 * metrics["simple_label_pad"],
        )
        return [
            ("prev", 0.0, 0.0, float(btn), float(btn)),
            (self._current, btn + gap, 0.0, label_w, float(btn)),
            ("next", btn + gap + label_w + gap, 0.0, float(btn), float(btn)),
        ]

    def _simple_rects(self) -> List[Tuple]:
        """简洁模式的可见区域（按可用宽度只保留完整放得下的前缀块）。

        中间文本宽度按实际测量结果计算（页码从 1 位变 2 位时不会与下一页按钮重叠）。
        """
        blocks = self._simple_blocks()
        if self._layout_width is None:
            return blocks
        available = self._layout_width - self._get_offset_x()
        if available <= 0:
            return []
        gap = self.effective_gap
        rects: List[Tuple] = []
        x = 0.0
        for key, _x, y, w, h in blocks:
            if x + w > available + 1e-6:
                break
            rects.append((key, x, y, w, h))
            x += w + gap
        return rects

    def _get_pager_rects(self) -> List[Tuple]:
        """返回按钮的本地坐标矩形列表（相对于组件左上角）。

        ``total == 0`` 时没有可翻页内容，页码行不存在（返回空列表，F-NAV-28）。
        """
        if self._total == 0:
            return []
        if self.simple:
            return self._simple_rects()
        pagers = self._fitted_pagers()
        if pagers is None:
            return []
        btn_size = self.effective_btn_size
        gap = self.effective_gap
        x = 0.0
        y = 0.0

        rects: List[Tuple] = []
        prev_w = btn_size
        rects.append(("prev", x, y, prev_w, btn_size))
        x += prev_w + gap

        for p in pagers:
            if isinstance(p, str):
                w = btn_size
                rects.append((p, x, y, w, btn_size))
            else:
                w = btn_size
                rects.append((p, x, y, w, btn_size))
            x += w + gap

        next_w = btn_size
        rects.append(("next", x, y, next_w, btn_size))

        return rects

    def _get_total_width(self) -> float:
        """首选宽度（不含窄约束适配；供 get_preferred_size / resize 触发重排）。"""
        btn_size = self.effective_btn_size
        metrics = pagination_metrics(self.size)
        offset_x = self._preferred_offset_x()
        extra_gap = float(metrics["extra_gap"])

        if self.simple:
            if self._total == 0:
                # 空数据无页码行，只剩可能的总数文本（F-NAV-28）
                return float(offset_x)
            last = self._simple_blocks()[-1]
            return float(offset_x + last[1] + last[3])

        width = offset_x
        if self._total > 0:
            pagers = self._get_pagers()
            width += (len(pagers) + 2) * btn_size + (len(pagers) + 1) * self.effective_gap
        # 附属内容之间保留 extra_gap；空数据时首个附属内容前不留前导空隙
        if self._show_size_changer:
            if width > 0:
                width += extra_gap
            width += metrics["size_select_width"]
        if self._quick_jumper:
            if width > 0:
                width += extra_gap
            width += self._jump_total_width()
        return float(width)

    def _jump_total_width(self) -> float:
        metrics = pagination_metrics(self.size)
        return (
            self._jump_label_width("跳至")
            + float(metrics["jump_gap"])
            + float(metrics["jump_input_width"])
            + float(metrics["jump_gap"])
            + self._jump_label_width("页")
        )

    def _jump_label_width(self, text: str) -> float:
        return self._measure_text_width(text, self.effective_font_size)

    def _widget_height(self) -> int:
        """每页条数选择器 / 跳页输入框的高度：与页码按钮等高。"""
        return self.effective_btn_size

    def _jump_inner(self) -> Optional[Component]:
        children = getattr(self._jump_input, "_children", None) or []
        return children[0] if children else None

    def _sync_widget_height(self) -> None:
        """让附加控件的首选高度 / 字号跟随页码按钮（size / font_size 档位变化后仍一致）。"""
        height = self._widget_height()
        font_size = self.effective_font_size
        for box, inner in ((self._size_select, self._size_inner), (self._jump_input, self._jump_inner())):
            if box is None:
                continue
            if box.preferred_height != height:
                box.preferred_height = height
            if inner is not None:
                if inner.preferred_height != height:
                    inner.preferred_height = height
                if hasattr(inner, "font_size") and inner.font_size != font_size:
                    inner.font_size = font_size

    @property
    def page_size_options(self) -> List[int]:
        """每页条数候选（默认 10/20/50/100，运行期可替换）。"""
        return list(self._page_size_options)

    @page_size_options.setter
    def page_size_options(self, value: Optional[List[int]]):
        options = [int(item) for item in (value or [10, 20, 50, 100])]
        if options == self._page_size_options:
            return
        self._page_size_options = options
        if self._size_inner is not None:
            cast(Any, self._size_inner).options = [
                {"label": f"{size} 条/页", "value": str(size)} for size in options
            ]
        self.request_layout()

    def _sync_widgets(self) -> None:
        """按 show_size_changer / quick_jumper 创建或移除附加控件。"""
        from ..form.input import Input
        from ..form.select import Select
        from ..layouts.sized_box import SizedBox

        height = self._widget_height()
        font_size = self.effective_font_size
        metrics = pagination_metrics(self.size)

        if self._show_size_changer and self._size_select is None:
            inner = Select(
                options=[{"label": f"{size} 条/页", "value": str(size)} for size in self.page_size_options],
                value=str(self._page_size),
                size="small",
                height=height,
                font_size=font_size,
                on_change=self._on_size_changed,
            )
            self._size_inner = inner
            self._size_select = SizedBox(width=metrics["size_select_width"], height=height, child=inner)
            self.add_child(self._size_select)
        elif not self._show_size_changer and self._size_select is not None:
            self.remove_child(self._size_select)
            self._size_select = None
            self._size_inner = None

        if self._quick_jumper and self._jump_input is None:
            inner_input = Input(
                size="small", height=height, font_size=font_size, placeholder="", on_press_enter=self._on_jump_submit
            )
            self._jump_input = SizedBox(width=metrics["jump_input_width"], height=height, child=inner_input)
            self.add_child(self._jump_input)
        elif not self._quick_jumper and self._jump_input is not None:
            self.remove_child(self._jump_input)
            self._jump_input = None

        for widget in (self._size_select, self._jump_input):
            if widget is not None:
                if self.simple and widget.visible:
                    widget.visible = False
                child = widget._children[0] if getattr(widget, "_children", None) else None
                if child is not None and hasattr(child, "disabled"):
                    child.disabled = self.disabled

    def _on_size_changed(self, value, option=None):
        try:
            size = int(value)
        except (TypeError, ValueError):
            return
        size = max(1, size)
        if size == self._page_size:
            return
        self._page_size = size
        self._current = 1
        if self._size_inner is not None:
            self._size_inner.value = str(size)  # type: ignore[attr-defined]
        self.request_layout()
        self.request_repaint()
        if self._on_change:
            self._on_change(self._current, self._page_size)

    def _on_jump_submit(self, event=None):
        inner = self._jump_input._children[0] if self._jump_input is not None else None
        if inner is None:
            return
        try:
            page = int(str(getattr(inner, "value", "")).strip())
        except (TypeError, ValueError):
            setattr(inner, "value", "")
            return
        page = max(1, min(page, self._total_pages))
        setattr(inner, "value", "")
        self._apply_user_page(page)

    def _handle_mouse_move(self, event):
        if not self.enabled or not hasattr(event, "mouse") or not event.mouse:
            return
        local_x, local_y = event.local_x, event.local_y
        offset_x = self._get_offset_x()
        rects = self._get_pager_rects()
        found = -1
        for i, (key, rx, ry, rw, rh) in enumerate(rects):
            if offset_x + rx <= local_x < offset_x + rx + rw and ry <= local_y < ry + rh:
                if key == "prev" and self._current > 1:
                    found = i
                elif key == "next" and self._current < self._total_pages:
                    found = i
                elif isinstance(key, int) and key != self._current:
                    found = i
                break
        if found != self._hovered_pager:
            self._hovered_pager = found
            self.set_cursor(CursorType.HAND if found >= 0 else CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_leave(self, event):
        if self._hovered_pager != -1:
            self._hovered_pager = -1
            self.set_cursor(CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_down(self, event):
        if not self.enabled or not hasattr(event, "mouse") or not event.mouse:
            return
        local_x, local_y = event.local_x, event.local_y
        offset_x = self._get_offset_x()
        rects = self._get_pager_rects()
        for index, (key, rx, ry, rw, rh) in enumerate(rects):
            if offset_x + rx <= local_x < offset_x + rx + rw and ry <= local_y < ry + rh:
                # 鼠标点击同步键盘焦点索引（roving focus），随后请求焦点
                self._focus_pager_index = index
                self.request_focus()
                new_page = self._current
                if key == "prev":
                    new_page = self._current - 1
                elif key == "next":
                    new_page = self._current + 1
                elif isinstance(key, int):
                    new_page = key
                self._apply_user_page(new_page, focus_key=key)
                break

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._is_empty:
            # 空数据且无附属内容：不占布局（整组件不可见，F-NAV-28）
            return (0.0, 0.0)
        return (self._get_total_width(), self.effective_btn_size)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width, self.height = constraints.constrain(pref_w, pref_h)
        self._layout_width = self.width
        self._total_shown = self._compute_total_shown(self.width)
        self._layout_widgets()
        return (self.width, self.height)

    def _compute_total_shown(self, width: float) -> bool:
        """总数文本是否完整放得进当前布局宽度。"""
        text = self._total_text()
        if text is None:
            return False
        if not math.isfinite(width):
            return True
        text_w, _ = self._measure_text(text, self.effective_font_size)
        return text_w <= width + 1e-6

    def _layout_widgets(self) -> None:
        self._size_rect = None
        self._jump_rect = None
        self._jump_prefix_rect = None
        self._jump_suffix_rect = None
        # 简洁模式 / 窄约束适配都在布局阶段同步可见性（visible 同时控制绘制与子控件命中）
        if self.simple:
            for box in (self._size_select, self._jump_input):
                if box is not None and box.visible:
                    box.visible = False
            return
        self._sync_widget_height()
        metrics = pagination_metrics(self.size)
        jump_gap = float(metrics["jump_gap"])
        extra_gap = float(metrics["extra_gap"])
        offset_x = self._get_offset_x()
        limit = self._layout_width if self._layout_width is not None else self.width
        x = offset_x
        if self._total > 0:
            rects = self._get_pager_rects()
            if rects:
                x = offset_x + max(rx + rw for _key, rx, _ry, rw, _rh in rects)

        def _with_gap(pos: float) -> float:
            return pos + extra_gap if pos > 0 else pos

        if self._size_select is not None:
            size_x = _with_gap(x)
            size_w = float(metrics["size_select_width"])
            if size_x + size_w <= limit + 1e-6:
                w, h = self._size_select.layout(
                    BoxConstraints.tight(size_w, self._widget_height())
                )
                self._size_select.set_bounds_internal(size_x, (self.height - h) / 2, w, h)
                self._size_rect = (size_x, (self.height - h) / 2, w, h)
                if not self._size_select.visible:
                    self._size_select.visible = True
                x = size_x + w
            else:
                if self._size_select.visible:
                    self._size_select.visible = False
        if self._jump_input is not None:
            jump_x = _with_gap(x)
            if jump_x + self._jump_total_width() <= limit + 1e-6:
                prefix_w, prefix_h = self._measure_text("跳至", self.effective_font_size)
                self._jump_prefix_rect = (
                    jump_x,
                    (self.height - prefix_h) / 2,
                    prefix_w,
                    prefix_h,
                )
                input_x = jump_x + prefix_w + jump_gap
                w, h = self._jump_input.layout(
                    BoxConstraints.tight(float(metrics["jump_input_width"]), self._widget_height())
                )
                self._jump_input.set_bounds_internal(input_x, (self.height - h) / 2, w, h)
                self._jump_rect = (input_x, (self.height - h) / 2, w, h)
                suffix_x = input_x + w + jump_gap
                suffix_w, suffix_h = self._measure_text("页", self.effective_font_size)
                self._jump_suffix_rect = (
                    suffix_x,
                    (self.height - suffix_h) / 2,
                    suffix_w,
                    suffix_h,
                )
                if not self._jump_input.visible:
                    self._jump_input.visible = True
            else:
                if self._jump_input.visible:
                    self._jump_input.visible = False

    def render(self, context: IGraphicsContext):
        # 空数据且无附属内容：整个组件不绘制（antd 空数据隐藏，F-NAV-28）
        if self._is_empty:
            return
        if self._total_shown and self._total_text() is not None:
            self._render_total(context)
        if self.simple:
            if self._total > 0:
                self._render_simple(context)
                # focus-visible：焦点环最后绘制（绘制期属性，不触发布局）
                self._paint_focus_ring_at_pager(context, self._get_offset_x())
            return
        # total == 0 时页码行不存在，只保留附属内容（总数 / 每页条数 / 跳页）
        if self._total > 0:
            self._render_pagers(context)
        self._render_widgets(context)
        self._paint_focus_ring_at_pager(context, self._get_offset_x())

    def _render_simple(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Pagination", self.size)
        active_font = Font(size=self.effective_font_size, weight=int(tokens["active_font_weight"]))
        offset_x = self._get_offset_x()

        for i, (key, rx, ry, rw, rh) in enumerate(self._simple_rects()):
            is_hovered = i == self._hovered_pager
            if key in ("prev", "next"):
                is_disabled = (not self.enabled) or (key == "prev" and self._current <= 1) or (
                    key == "next" and self._current >= self._total_pages
                )
                if is_disabled:
                    # antd 语义：禁用箭头用 textDisabled（F-NAV-24）
                    icon_color = tokens["item_disabled_color"]
                elif is_hovered:
                    icon_color = tokens["item_hover_color"]
                else:
                    icon_color = tokens["item_color"]
                # 与完整模式同一套箭头字形（矢量图标按槽位居中，不用文字字形，避免偏下/偏小）
                arrow_s = float(pagination_metrics(self.size)["arrow_size"])
                arrow_x = offset_x + rx + (rw - arrow_s) / 2
                arrow_y = ry + (rh - arrow_s) / 2
                icon_factory = Left if key == "prev" else Right
                paint_glyph_cached(
                    context,
                    self,
                    ("arrow", key),
                    lambda: icon_factory(size=arrow_s, color=icon_color),
                    arrow_x,
                    arrow_y,
                    arrow_s,
                    color=icon_color,
                )
                continue

            # 简洁模式的中间文本即当前页：disabled 只禁交互，不覆盖 primary 语义色
            text_color = tokens["item_active_color"]
            text = self._simple_label()
            btn_font = active_font
            tw, th = self._measure_text(text, self.effective_font_size)
            context.draw_text(
                text,
                Rect(offset_x + rx + (rw - tw) / 2, ry + (rh - th) / 2, tw, th),
                btn_font,
                text_color,
            )

    def _render_widgets(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Pagination", self.size)
        font = Font(size=self.effective_font_size, weight=int(tokens["font_weight"]))
        color = tokens["widget_color"]
        if self._jump_prefix_rect is not None:
            x, y, w, h = self._jump_prefix_rect
            context.draw_text("跳至", Rect(x, y, w, h), font, color)
        if self._jump_suffix_rect is not None:
            x, y, w, h = self._jump_suffix_rect
            context.draw_text("页", Rect(x, y, w, h), font, color)
        if self._size_select is not None and self._size_select.visible:
            self._size_select.paint(context)
        if self._jump_input is not None and self._jump_input.visible:
            self._jump_input.paint(context)

    def _render_total(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Pagination", self.size)
        font = Font(size=self.effective_font_size, weight=int(tokens["font_weight"]))
        text_color = tokens["total_color"]
        text = self._total_text() or ""
        tw, th = self._measure_text(text, self.effective_font_size)
        text_rect = Rect(0, (self.height - th) / 2, tw, th)
        context.draw_text(text, text_rect, font, text_color)

    def _measure_text(self, text: str, font_size: int, font_weight: Optional[int] = None) -> Tuple[float, float]:
        """使用平台渲染器精确测量文本宽高，返回 (width, height)"""
        if font_weight is None:
            font_weight = int(resolve_component_tokens("Pagination", self.size)["font_weight"])
        with self.measure_context() as mctx:
            if mctx:
                try:
                    font = Font(size=font_size, weight=font_weight)
                    measured_width, measured_height = mctx.measure_text(text, font)
                    return (measured_width, measured_height)
                except Exception:
                    pass
        width = int(estimate_text_width(text, font_size))
        return (width, font_size)

    def _measure_text_width(self, text: str, font_size: int) -> float:
        """使用平台渲染器精确测量文本宽度"""
        w, _ = self._measure_text(text, font_size)
        return w

    def _preferred_offset_x(self) -> float:
        """首选总条数文本区域宽度（文本宽 + ``total_gap`` 留白，与约束无关）。"""
        text = self._total_text()
        if text is None:
            return 0.0
        total_gap = float(pagination_metrics(self.size)["total_gap"])
        return self._measure_text_width(text, self.effective_font_size) + total_gap

    def _get_offset_x(self) -> float:
        """当前布局下总条数文本的实际宽度偏移；文本放不下被省略时为 0。"""
        if not self._total_shown:
            return 0.0
        return self._preferred_offset_x()

    def _render_pagers(self, context: IGraphicsContext):
        rects = self._get_pager_rects()
        offset_x = self._get_offset_x()

        tokens = resolve_component_tokens("Pagination", self.size)
        font = Font(size=self.effective_font_size, weight=int(tokens["font_weight"]))
        active_font = Font(size=self.effective_font_size, weight=int(tokens["active_font_weight"]))

        primary_color = tokens["item_active_color"]
        border_default = tokens["item_border"]
        text_primary_tok = tokens["item_color"]
        text_disabled_tok = tokens["item_disabled_color"]
        border_width = int(tokens["border_width"])
        item_radius = float(tokens["item_border_radius"])

        for i, (key, rx, ry, rw, rh) in enumerate(rects):
            rx_abs = offset_x + rx
            ry_abs = ry
            is_active = isinstance(key, int) and key == self._current
            is_hovered = i == self._hovered_pager
            is_disabled = (not self.enabled) or (key == "prev" and self._current <= 1) or (
                key == "next" and self._current >= self._total_pages
            )

            if is_active:
                # antd：激活项用 itemActiveBg / itemActiveColor（悬停转 itemActiveColorHover）；
                # disabled 只禁交互、不覆盖语义色（F-NAV-24 / AGENTS §6）
                bg_color = (
                    tokens["item_active_bg_disabled"] if is_disabled else tokens["item_active_bg"]
                )
                if is_disabled:
                    text_color = tokens["item_active_color_disabled"]
                elif is_hovered:
                    text_color = tokens["item_active_color_hover"]
                else:
                    text_color = primary_color
                btn_font = active_font
            elif is_hovered and not is_disabled:
                bg_color = tokens["item_link_bg"]
                text_color = tokens["item_hover_color"]
                btn_font = font
            elif is_disabled:
                bg_color = tokens["item_bg"]
                text_color = text_disabled_tok
                btn_font = font
            else:
                bg_color = tokens["item_bg"]
                text_color = text_primary_tok
                btn_font = font

            btn_rect = Rect(rx_abs, ry_abs, rw, rh)

            # 边框颜色：激活项转 primary（§3.2 selected「primary 文字/边框」）；
            # 悬停/其余项保持浅色边框（EP 语义不靠底色分层）
            border_color = primary_color if is_active else border_default

            context.draw_rectangle(
                btn_rect,
                fill_color=bg_color,
                border_color=border_color,
                border_width=border_width,
                radius=item_radius,
            )

            if key == "prev" or key == "next":
                arrow_s = float(pagination_metrics(self.size)["arrow_size"])
                arrow_x = offset_x + rx + (rw - arrow_s) / 2
                arrow_y = ry + (rh - arrow_s) / 2
                icon_color = (
                    tokens["item_hover_color"]
                    if is_hovered and not is_disabled
                    else (text_disabled_tok if is_disabled else text_primary_tok)
                )
                icon_factory = Left if key == "prev" else Right
                paint_glyph_cached(
                    context,
                    self,
                    ("arrow", key),
                    lambda: icon_factory(size=arrow_s, color=icon_color),
                    arrow_x,
                    arrow_y,
                    arrow_s,
                    color=icon_color,
                )
            else:
                if isinstance(key, str):
                    label = "..."
                else:
                    label = str(key)

                tw, th = self._measure_text(label, self.effective_font_size)
                text_rect = Rect(rx_abs + (rw - tw) / 2, ry_abs + (rh - th) / 2, tw, th)
                context.draw_text(label, text_rect, btn_font, text_color)
