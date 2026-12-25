"""
Carousel 轮播图组件
在有限空间内循环播放同一类型的图片/内容
"""

from typing import Callable, List, Optional, Tuple

from ...core import Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import (
    FocusableMixin,
    focus_ring_bounds,
    paint_focus_ring,
    register_focusable,
    unregister_focusable,
)
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import carousel_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..motion import (
    MotionValue,
    animation_manager_of,
    dispose_motion_values,
    motion_curve,
    revive_motion_values,
    should_animate,
)
from .icons import Left, Right

# antd Carousel 基于 react-slick，默认切换速度 speed=500ms（effect=scrollx 平移）。
# 属 antd 规格常量（主题 duration_* 无 0.5s 档），在此命名并注明来源。
_SWITCH_DURATION = 0.5


class Carousel(FocusableMixin, Component):
    """
    轮播图组件

    特性：
    - 支持自动播放
    - 支持指示器
    - 支持前后切换箭头
    - 支持悬停暂停
    - 支持切换回调
    - 指示点可聚焦（FocusableMixin）+ 键盘 ←/→ 移动 + Enter/Space 切换

    用法：
        Carousel(
            children=[
                Image(src="1.png"),
                Image(src="2.png"),
                Image(src="3.png"),
            ],
            autoplay=True,
            interval=3.0,
        )
    """

    # ── 声明式属性（reactive_attr）──
    arrows = reactive_attr(default=False, invalidates="layout")

    # 切换动画在绘制期对轮播项子树施加平移：动画期间禁止按布局坐标剔除子树
    # （AGENTS §18 / 审计 §6：绘制期变换三件套）；静态帧恢复默认剔除。
    _allows_subtree_culling = True

    _current_index: int
    _autoplay: bool
    # 切换动画状态（绘制期平移 + clip；动画帧只 request_repaint）
    _switch_from: int
    _switch_direction: int
    _switch_ctrl: AnimationController
    _switch_curved: CurvedAnimation
    _switch_active: bool

    @property
    def current_index(self) -> int:
        """当前显示项索引（只读查询；切换请用 go_to/next/prev）。"""
        return self._current_index

    @property
    def after_change(self) -> Optional[Callable[[int], None]]:
        """切换完成回调（仅实际索引变化时触发；可运行时替换/置 None）。"""
        return self._on_change

    @after_change.setter
    def after_change(self, value: Optional[Callable[[int], None]]):
        self._on_change = value

    @property
    def autoplay(self) -> bool:
        return self._autoplay

    @autoplay.setter
    def autoplay(self, value: bool):
        if self._autoplay == value:
            return
        self._autoplay = value
        if value:
            self._start_autoplay()
        else:
            self._stop_autoplay()

    @property
    def interval(self) -> float:
        return self._interval

    @interval.setter
    def interval(self, value: float):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"Carousel.interval 必须是大于 0 的秒数，收到 {value!r}")
        converted = float(value)
        if getattr(self, "_interval", None) == converted:
            return
        self._interval = converted
        if self._autoplay_timer_id is not None:
            # 间隔变化时重启定时器；hover 暂停期间不重启（移出后再恢复）
            self._stop_autoplay()
            if not getattr(self, "_hovered", False):
                self._start_autoplay()

    # dots 保留手写 property：setter 需同步指示点焦点注册（运行期开关可聚焦性）
    _dots: bool

    @property
    def dots(self) -> bool:
        """是否显示指示点（指示点同时是键盘可聚焦的切换控件）。"""
        return self._dots

    @dots.setter
    def dots(self, value: bool):
        value = bool(value)
        if self._dots == value:
            return
        self._dots = value
        self._sync_focusable_registration()
        self.request_repaint()

    _items: List[Component]

    @property
    def items(self):
        """轮播项只读查询（构造时通过 ``children=`` 传入）。"""
        return self._items

    def set_children(self, value: Optional[List[Component]]):
        """替换轮播项（保留箭头等内部子组件；旧项走树卸载语义）。"""
        self._stop_switch_anim()
        old_items = list(self._items)
        new_items = list(value or [])
        for item in old_items:
            if item not in new_items and item in self._children:
                self.remove_child(item)
        self._items = new_items
        for item in new_items:
            if item not in self._children:
                self.add_child(item)
        if self._items:
            self._current_index = min(self._current_index, len(self._items) - 1)
        else:
            self._current_index = 0
        self._sync_focus_dot_index()
        self._sync_focusable_registration()
        self.request_layout()
        self.request_repaint()

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        current_index: int = 0,
        autoplay: bool = False,
        interval: float = 3.0,
        arrows: bool = False,
        dots: bool = True,
        after_change: Optional[Callable[[int], None]] = None,
        **kwargs,
    ):
        """
        Args:
            children: 轮播项列表（Component 列表）
            current_index: 初始显示项索引（后续切换用 go_to/next/prev）
            autoplay: 是否自动播放（默认 False）
            interval: 自动播放间隔（秒）
            arrows: 是否显示切换箭头（默认 False）
            dots: 是否显示指示器（默认 True）
            after_change: 切换完成回调，接收当前索引
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._hovered_arrow: Optional[str] = None
        self._hovered_indicator = -1
        self._hovered = False
        self._autoplay = False
        self._autoplay_timer_id: Optional[int] = None
        # dots setter 相等守卫读取该字段（super 之后、setter 之前初始化）
        self._dots: bool = True
        # 键盘焦点指示点索引（-1 = 尚未对齐，FOCUS_IN 时对齐到当前项）
        self._focus_dot_index = -1
        # 箭头颜色由 _render_arrows 每帧从当前主题解析，构造期不缓存主题值
        self._arrow_left = Left(size=24)
        self._arrow_right = Right(size=24)
        self._items = []
        self._current_index = 0
        # antd 指示条激活宽度 / 箭头透明度 0.3s 过渡（motionDurationSlow）
        self._dot_width_motion = MotionValue(
            self, initial=1.0, duration="slow", curve="default"
        )
        self._arrow_left_motion = MotionValue(
            self, initial=0.0, duration="slow", curve="default"
        )
        self._arrow_right_motion = MotionValue(
            self, initial=0.0, duration="slow", curve="default"
        )
        self._motion_values = [
            self._dot_width_motion,
            self._arrow_left_motion,
            self._arrow_right_motion,
        ]
        # 切换动画：layout 阶段已排好全部 items，动画只做绘制期平移 + clip
        self._switch_from = 0
        self._switch_direction = 1
        self._switch_ctrl = AnimationController(0.0)
        self._switch_curved = CurvedAnimation(self._switch_ctrl, Curves.ease_in_out)
        self._switch_ctrl.add_listener(self._on_switch_frame)
        self._switch_active = False

        self.set_children(children or [])
        self._children.append(self._arrow_left)
        self._children.append(self._arrow_right)
        self._arrow_left.parent = self
        self._arrow_right.parent = self
        self._current_index = max(0, min(current_index, len(self._items) - 1)) if self._items else 0
        # interval 必须先于 autoplay 赋值：autoplay setter 会读取 _interval
        self.interval = interval
        self.autoplay = autoplay
        self.arrows = arrows
        self.dots = dots
        self._on_change = after_change

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)

        # 焦点：指示点注册 FocusManager（FocusableMixin）+ Enter / Space 切换
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_IN, self._handle_focus_in)

    def mount(self):
        super().mount()
        self._start_autoplay()

    def unmount(self):
        self._stop_autoplay()
        self._stop_switch_anim()
        super().unmount()

    def _start_autoplay(self):
        """启动自动轮播定时器（非动画帧循环，空闲零渲染）。"""
        if not self._is_mounted:
            return
        if not (self._autoplay and len(self._items) >= 2):
            return
        if self._autoplay_timer_id is not None:
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None)
        if window is not None and timer_manager is not None:
            self._autoplay_timer_id = timer_manager.set_interval(
                self._on_autoplay_tick, int(self._interval * 1000)
            )

    def _stop_autoplay(self):
        if self._autoplay_timer_id is None:
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None)
        if window is not None and timer_manager is not None:
            timer_manager.kill_timer(self._autoplay_timer_id)
        self._autoplay_timer_id = None

    def _on_autoplay_tick(self):
        self.next()

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self.disabled:
            # 禁用后不显示可点击箭头 / 指示点手型
            if self._hovered_arrow is not None or self._hovered_indicator >= 0:
                self._hovered_arrow = None
                self._hovered_indicator = -1
                self.set_cursor(CursorType.ARROW)
                self.request_repaint()
            return
        if not self._hovered:
            self._hovered = True
            if self._autoplay_timer_id is not None:
                self._stop_autoplay()
        local_x, local_y = event.local_x, event.local_y

        old_arrow = self._hovered_arrow
        self._hovered_arrow = self._arrow_index_at(local_x, local_y)

        old_ind = self._hovered_indicator
        self._hovered_indicator = self._dot_index_at(local_x, local_y)

        if old_arrow != self._hovered_arrow or old_ind != self._hovered_indicator:
            self.set_cursor(
                CursorType.HAND if (self._hovered_arrow or self._hovered_indicator >= 0) else CursorType.ARROW
            )
            self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered_arrow = None
        self._hovered_indicator = -1
        self._hovered = False
        self.set_cursor(CursorType.ARROW)
        if self._autoplay:
            self._start_autoplay()
        self.request_repaint()

    def _handle_mouse_down(self, event):
        """按下切换：指示点 / 箭头用坐标直判（不依赖先前的 MOUSE_MOVE 悬停态）。"""
        if not hasattr(event, "mouse") or not event.mouse or self.disabled:
            return
        local_x, local_y = event.local_x, event.local_y
        arrow = self._arrow_index_at(local_x, local_y)
        if arrow == "left":
            self.prev()
            self._focus_dot_index = self._current_index
        elif arrow == "right":
            self.next()
            self._focus_dot_index = self._current_index
        else:
            index = self._dot_index_at(local_x, local_y)
            if index < 0:
                return
            self._focus_dot_index = index
            self.go_to(index)
        # 鼠标切换与键盘共用焦点环：请求焦点并同步指示点焦点
        self._sync_focus_dot_index()
        self.request_focus()
        self.request_repaint()
        event.stop_propagation()

    # ==================== 焦点 / 键盘（指示点） ====================

    def _is_focusable_carousel(self) -> bool:
        """显示指示点且有轮播项时才参与焦点遍历（空轮播 / 关闭指示点不可聚焦）。"""
        return self._dots and bool(self._items)

    def _register_focus(self) -> None:
        """挂载时注册 FocusManager：无指示点 / 无轮播项不注册。"""
        if not self._is_focusable_carousel():
            return
        super()._register_focus()

    def _sync_focusable_registration(self) -> None:
        """轮播项 / 指示点可见性变化后同步 FocusManager 注册（未挂载时 no-op）。"""
        if not getattr(self, "_is_mounted", False):
            return
        if self._is_focusable_carousel():
            register_focusable(self)
        else:
            unregister_focusable(self)

    def _sync_focus_dot_index(self) -> None:
        """把键盘焦点索引对齐到有效指示点（无效时回落到当前项）。"""
        count = len(self._items) if self._dots else 0
        if count <= 0:
            self._focus_dot_index = -1
            return
        if 0 <= self._focus_dot_index < count:
            return
        self._focus_dot_index = max(0, min(self._current_index, count - 1))

    def _handle_focus_in(self, event):
        """获得焦点：焦点索引对齐当前指示点并重绘焦点环。"""
        self._sync_focus_dot_index()
        self.request_repaint()

    def _move_focus_dot(self, step: int) -> None:
        """在指示点间循环移动键盘焦点（不切换轮播项，Enter / Space 才切换）。"""
        count = len(self._items) if self._dots else 0
        if count <= 0:
            return
        self._sync_focus_dot_index()
        self._focus_dot_index = (self._focus_dot_index + step) % count
        self.request_repaint()

    def _activate_focused_dot(self) -> None:
        """Enter / Space：切换到当前键盘焦点指示点（复用 go_to）。"""
        if self.disabled or not self._dots:
            return
        self._sync_focus_dot_index()
        if 0 <= self._focus_dot_index < len(self._items):
            self.go_to(self._focus_dot_index)

    def _handle_key_down(self, event):
        """键盘导航：←/↑ 与 →/↓ 移动指示点焦点，Enter / Space 切换（禁用不响应）。"""
        if self.disabled or not self.is_focused() or not hasattr(event, "key"):
            return
        if getattr(event, "target", None) is not self:
            return
        key_name = event.key.key_name
        if key_name in ("ArrowLeft", "ArrowUp"):
            self._move_focus_dot(-1)
        elif key_name in ("ArrowRight", "ArrowDown"):
            self._move_focus_dot(1)
        elif key_name in ("Enter", "Space"):
            self._activate_focused_dot()
        else:
            return
        event.stop_propagation()

    def go_to(self, index: int):
        n = len(self._items)
        if n == 0:
            return
        new_idx = index % n
        if new_idx != self._current_index:
            previous = self._current_index
            self._current_index = new_idx
            self._dot_width_motion.snap_to(0.0)
            self._dot_width_motion.set_target(1.0)
            if self._on_change is not None:
                self._on_change(new_idx)
            self._start_switch_anim(previous)
            # 首帧前（尚未布局）切项仍需一次布局把 items 尺寸落位；动画帧绝不 layout
            if self.width <= 0.0:
                self.request_layout()
        self.request_repaint()

    # ==================== 切换动画（绘制期平移 + clip） ====================

    @staticmethod
    def _calc_switch_direction(previous: int, current: int, count: int) -> int:
        """按最短路径选择滑动方向（+1 = 新项从右侧进入，-1 = 从左侧进入）。"""
        forward = (current - previous) % count
        return 1 if forward <= count - forward else -1

    def _start_switch_anim(self, previous: int) -> None:
        """启动 0.5s 切换动画；无 manager / 动效关闭直接落终值（不注册动画）。"""
        self._switch_from = previous
        self._switch_direction = self._calc_switch_direction(
            previous, self._current_index, len(self._items)
        )
        manager = animation_manager_of(self)
        if manager is None or not should_animate():
            self._switch_active = False
            self._switch_from = self._current_index
            self._allows_subtree_culling = True
            return
        self._switch_curved._curve = motion_curve("default")
        self._switch_ctrl.duration = _SWITCH_DURATION
        self._switch_ctrl.reset()
        self._switch_ctrl.forward()
        self._switch_active = True
        self._allows_subtree_culling = False
        manager.register(self._switch_ctrl)

    def _stop_switch_anim(self) -> None:
        """停止并注销切换动画（卸载 / 降级路径）。"""
        self._switch_active = False
        self._allows_subtree_culling = True
        self._switch_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self._switch_ctrl)

    def _on_switch_frame(self) -> None:
        """controller listener：逐帧只请求重绘（分层渲染脏标记依赖，AGENTS §8.5）。"""
        if not self._switch_ctrl.is_animation_active():
            self._switch_active = False
            self._switch_from = self._current_index
            self._allows_subtree_culling = True
        self.request_repaint()

    def _switch_progress(self) -> float:
        """当前切换进度（0→1；未在动画中返回 1）。"""
        if not self._switch_active or not self._switch_ctrl.is_animation_active():
            return 1.0
        return max(0.0, min(1.0, self._switch_curved.value))

    def next(self):
        n = len(self._items)
        if n == 0:
            return
        self.go_to((self._current_index + 1) % n)

    def prev(self):
        n = len(self._items)
        if n == 0:
            return
        self.go_to((self._current_index - 1) % n)

    def get_preferred_size(self) -> Tuple[float, float]:
        return (400, 200)

    def _arrow_rects(self) -> Tuple[Rect, Rect]:
        """左右箭头矩形（布局/绘制/命中唯一来源；窄宽时钳制在布局矩形内）。"""
        # 箭头尺寸走 carousel metrics（P3 死 key 接通，默认 24 = 原字面量）
        arrow_s = float(carousel_metrics()["arrow_size"])
        arrow_y = (self.height - arrow_s) / 2.0
        left_x = min(8.0, max(0.0, self.width - arrow_s))
        right_x = max(0.0, self.width - 8.0 - arrow_s)
        return (Rect(left_x, arrow_y, arrow_s, arrow_s), Rect(right_x, arrow_y, arrow_s, arrow_s))

    def _indicator_rects(self) -> List[Rect]:
        """指示条矩形（16×3 / 激活 24×3），绘制与命中共用。"""
        metrics = carousel_metrics()
        active_w = float(metrics["dot_size_active"])
        inactive_w = float(metrics["dot_size_inactive"])
        height = float(metrics["dot_height"])
        gap = float(metrics["dot_gap"])
        n = len(self._items)
        widths = [active_w if i == self._current_index else inactive_w for i in range(n)]
        total_w = sum(widths) + (n - 1) * gap
        x = max(0.0, (self.width - total_w) / 2.0)
        cy = self.height - float(metrics["indicator_offset"])
        rects: List[Rect] = []
        for width in widths:
            rects.append(Rect(x, cy - height / 2, width, height))
            x += width + gap
        return rects

    @staticmethod
    def _rect_hit(rect: Rect, x: float, y: float) -> bool:
        return rect.x <= x <= rect.x + rect.width and rect.y <= y <= rect.y + rect.height

    def _arrow_index_at(self, x: float, y: float) -> Optional[str]:
        """箭头命中的方向（"left"/"right"/None）：视觉矩形即命中（24 已 ≥24）。"""
        if not self.arrows or not self._items:
            return None
        left_rect, right_rect = self._arrow_rects()
        if contains_hit(expand_hit_rect(left_rect.x, left_rect.y, left_rect.width, left_rect.height), x, y):
            return "left"
        if contains_hit(expand_hit_rect(right_rect.x, right_rect.y, right_rect.width, right_rect.height), x, y):
            return "right"
        return None

    def _dot_visual_rects(self) -> List[Tuple[int, Rect]]:
        """各指示条的视觉矩形（绘制与命中共用同一几何；越界点跳过）。"""
        rects: List[Tuple[int, Rect]] = []
        for i, rect in enumerate(self._indicator_rects()):
            if rect.x < 0 or rect.x + rect.width > self.width:
                continue
            rects.append((i, rect))
        return rects

    def _dot_index_at(self, x: float, y: float) -> int:
        """指示点命中的索引（-1 = 未命中）：视觉矩形优先，外扩区按中心最近归属。

        视觉 10/6 < 24，故以视觉矩形中心为基准用 ``expand_hit_rect`` 外扩到 ≥24；
        相邻点外扩区重叠时选视觉中心最近者，保证方向语义稳定（AGENTS §18）。
        """
        if not self.dots or not self._items:
            return -1
        visual_hit = -1
        best_index = -1
        best_distance = float("inf")
        for index, rect in self._dot_visual_rects():
            if self._rect_hit(rect, x, y):
                visual_hit = index
                break
            hit_rect = expand_hit_rect(rect.x, rect.y, rect.width, rect.height)
            if not contains_hit(hit_rect, x, y):
                continue
            cx = rect.x + rect.width / 2
            cy = rect.y + rect.height / 2
            distance = (x - cx) ** 2 + (y - cy) ** 2
            if distance < best_distance:
                best_distance = distance
                best_index = index
        return visual_hit if visual_hit >= 0 else best_index

    def on_mount(self):
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        dispose_motion_values(self)
        super().on_unmount()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))

        if self._items:
            # 切换动画需要在绘制期同时绘制出场/入场两项，因此 layout 阶段把全部
            # items 排到同一矩形（tight 0,0,w,h）；切换动画不再触发任何布局。
            child_constraints = BoxConstraints.tight(self.width, self.height)
            for item in self._items:
                item.layout(child_constraints)
                item.set_bounds_internal(0, 0, self.width, self.height)

        if self.arrows:
            left_rect, right_rect = self._arrow_rects()
            self._arrow_left.size = left_rect.width
            self._arrow_right.size = right_rect.width
            self._arrow_left.layout(BoxConstraints.tight(left_rect.width, left_rect.height))
            self._arrow_left.set_bounds_internal(left_rect.x, left_rect.y, left_rect.width, left_rect.height)
            self._arrow_right.layout(BoxConstraints.tight(right_rect.width, right_rect.height))
            self._arrow_right.set_bounds_internal(right_rect.x, right_rect.y, right_rect.width, right_rect.height)

        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if not self._items:
            return

        if self._switch_active and self._switch_ctrl.is_animation_active():
            self._render_switch(context)
        else:
            self._switch_active = False
            self._allows_subtree_culling = True
            # current 已通过 set_bounds_internal(0,0,...) 定位
            self._items[self._current_index].paint(context)

        if self.arrows and self._items:
            self._render_arrows(context)

        if self.dots and self._items:
            self._render_indicators(context)

        # focus-visible：焦点环绘制在键盘焦点指示点外（未聚焦零绘制）
        if self._dots and self._items:
            self._render_focus_ring(context)

    def _render_focus_ring(self, context: IGraphicsContext) -> None:
        """绘制键盘焦点指示点的统一焦点环（F-C4-01 / F-DB-04 邻近项）。"""
        if not self.is_focused() or not self.is_focus_visible():
            return
        self._sync_focus_dot_index()
        for index, rect in self._dot_visual_rects():
            if index != self._focus_dot_index:
                continue
            radius = max(rect.width, rect.height) / 2.0
            paint_focus_ring(
                context,
                Rect(rect.x, rect.y, rect.width, rect.height),
                radius,
                border_width=theme_manager.current_theme.line_width,
            )
            break

    def _render_switch(self, context: IGraphicsContext):
        """切换动画：绘制期平移 + clip（react-slick scrollx 等价）。

        出场项沿切换方向移出布局矩形，入场项从对侧滑入；两者都在 clip 内绘制，
        动画帧只 request_repaint（不触发布局，AGENTS §8.7）。
        """
        progress = self._switch_progress()
        width = max(0.0, self.width)
        height = max(0.0, self.height)
        outgoing = self._items[self._switch_from]
        incoming = self._items[self._current_index]
        context.save_clip()
        context.clip_rect(0, 0, width, height)
        try:
            context.save()
            context.translate(-self._switch_direction * progress * width, 0)
            try:
                outgoing.paint(context)
            finally:
                context.restore()
            context.save()
            context.translate(self._switch_direction * (1.0 - progress) * width, 0)
            try:
                incoming.paint(context)
            finally:
                context.restore()
        finally:
            context.restore_clip()

    def find_component_at(self, x: float, y: float):
        """命中跟随当前项的**终值**布局位置（绘制期平移不改变命中，AGENTS §18）。

        轮播项在 layout 中全部排到同一矩形；非当前项不参与命中，避免切换动画
        期间把事件派发给不可见项。箭头 / 指示点由本组件的鼠标处理器统一处理：
        这两类交互区优先命中自身（AGENTS §9.2 拦截子组件用 hit-testing ——
        轮播项 Text 的鼠标 handler 会 stop_propagation，不下探则收不到事件）。
        """
        if not self.visible or not self.contains_point(x, y):
            return None
        if self._arrow_index_at(x, y) is not None or self._dot_index_at(x, y) >= 0:
            return self
        if self._items:
            current = self._items[self._current_index]
            if current.visible:
                result = current.find_component_at(x - current.offset_x, y - current.offset_y)
                if result:
                    return result
        return self

    def _render_arrows(self, context: IGraphicsContext):
        # antd 语义：箭头为白色，常规 opacity 0.4，悬停 1.0（0.3s 过渡）
        tokens = resolve_component_tokens("Carousel")
        left_active = self._hovered_arrow == "left"
        right_active = self._hovered_arrow == "right"
        self._arrow_left_motion.set_target(1.0 if left_active else 0.0)
        self._arrow_right_motion.set_target(1.0 if right_active else 0.0)
        base_alpha = 102  # 0.4 × 255
        left_progress = max(0.0, min(1.0, self._arrow_left_motion.value))
        right_progress = max(0.0, min(1.0, self._arrow_right_motion.value))
        left_base = tokens["arrow_active"] if left_active else tokens["arrow"]
        right_base = tokens["arrow_active"] if right_active else tokens["arrow"]
        self._arrow_left.color = left_base.with_alpha(
            int(base_alpha + (255 - base_alpha) * left_progress)
        )
        self._arrow_right.color = right_base.with_alpha(
            int(base_alpha + (255 - base_alpha) * right_progress)
        )
        self._arrow_left.paint(context)
        self._arrow_right.paint(context)

    def _render_indicators(self, context: IGraphicsContext):
        n = len(self._items)
        # 局部坐标：原点 (0,0) 已由 render() 的 translate 应用
        metrics = carousel_metrics()
        tokens = resolve_component_tokens("Carousel")
        rects = self._indicator_rects()
        inactive_w = float(metrics["dot_size_inactive"])
        active_w = float(metrics["dot_size_active"])
        width_progress = max(0.0, min(1.0, self._dot_width_motion.value))

        for i in range(n):
            if i >= len(rects):
                break
            base_rect = rects[i]
            is_active = i == self._current_index
            is_hovered = i == self._hovered_indicator

            if is_active:
                dot_color = tokens["indicator_active"]
                width = inactive_w + (active_w - inactive_w) * width_progress
            else:
                alpha = 191 if is_hovered else 51  # 0.75 / 0.2
                dot_base = tokens["indicator_hover"] if is_hovered else tokens["indicator"]
                dot_color = dot_base.with_alpha(alpha)
                width = base_rect.width

            # 激活条宽度动画围绕原矩形中心展开
            x = base_rect.x + (base_rect.width - width) / 2
            # 窄宽/多指示点：放不下的点不绘制（禁止画到布局矩形外）
            if x < 0 or x + width > self.width:
                continue
            dot_rect = Rect(x, base_rect.y, width, base_rect.height)
            context.draw_rectangle(dot_rect, fill_color=dot_color, radius=base_rect.height / 2)
