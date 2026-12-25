"""
Disabled 禁用包装组件

将子组件包裹在禁用状态中：
- 禁用时鼠标移入显示禁止光标
- 禁用时在子组件上方绘制灰色半透明遮罩
- 禁用时阻止子组件的鼠标事件
- 支持响应式数据控制启用/禁用状态

用法：
    # 静态禁用
    Disabled(disabled=True, child=Button(text="不可点击"))

    # 响应式禁用（传入 Signal getter，基类自动绑定）
    is_disabled, set_disabled = create_signal(True)
    Disabled(disabled=is_disabled, child=Button(text="按钮"))
"""

from typing import Dict, List, Optional

from ...core import Color, Rect
from ...core.events import EventType
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._mask import resolve_mask_radius
from ..attributes import color_attr
from ..core import BoxConstraints, Component


class Disabled(Component):
    """
    禁用包装组件

    将子组件包裹在禁用状态中，禁用时：
    1. 鼠标移入显示禁止光标（CursorType.NO）
    2. 在子组件上方绘制灰色半透明遮罩
    3. 阻止子组件接收鼠标事件

    支持响应式数据控制启用/禁用状态。
    disabled 是 property，传入 Signal getter 时基类自动绑定响应式。

    与直接设置组件 enabled 属性的区别：
    - Disabled 是独立的包装组件，可以包裹任何组件
    - 提供灰色半透明遮罩的视觉效果
    - disabled property 支持响应式自动绑定

    """

    # ── 声明式属性（reactive_attr）──
    mask_color: Optional[Color] = color_attr(default=None)

    # disabled 保留手写 property：setter 需同步子组件 enabled 状态
    _disabled: bool
    # mask_opacity 保留手写 property：setter 含 0.0~1.0 钳制
    _mask_opacity: float

    def __init__(
        self,
        disabled: bool = True,
        child: Optional[Component] = None,
        children: Optional[List[Component]] = None,
        mask_color: Optional[ColorLike] = None,
        mask_opacity: float = 0.05,
        key=None,
    ):
        """
        Args:
            disabled: 是否禁用（布尔值或 Signal/Memo getter）
            child: 单个子组件
            children: 多个子组件列表
            mask_color: 遮罩颜色（None 时使用主题语义色 ``bg_mask``，主题切换自动跟随）
            mask_opacity: 遮罩透明度（0.0 ~ 1.0）
            key: 组件标识键
        """
        super().__init__(key=key)

        # disabled/mask_opacity setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._disabled = True
        self._mask_opacity = 0.05

        # 传播账本：记录「由本包装器改写」的子组件原值，启用时按原值恢复（不覆盖
        # 子组件自身的 disabled 与响应式绑定）。构造期先关闭传播，子树加入完成后再统一同步。
        self._propagation_ready = False
        self._propagated_disabled: Dict[Component, bool] = {}

        # 纯内部状态（无 property）
        self._hovered = False
        self.padding = 0
        self.spacing = 0

        if child:
            self.add_child(child)
        if children:
            for item in children:
                self.add_child(item)

        # property 参数走 setter，触发响应式绑定和子组件状态更新
        # Color 实例直接持有，渲染层无需再做 Color.from_hex 转换
        self.mask_color = mask_color  # type: ignore[assignment]
        # mask_opacity setter 有 max/min 钳制，必须走 setter
        self.mask_opacity = mask_opacity
        self._propagation_ready = True
        self.disabled = disabled
        # 构造期 _disabled 预置 True：disabled=True 时 setter 被相等守卫跳过，这里补一次同步
        self._update_children_enabled()

        # ✅ 在捕获阶段拦截鼠标事件：禁用时阻止事件传播到子组件，并统一管理光标
        # 这样子组件无需任何特殊处理，也不会因 MOUSE_LEAVE 重置光标导致抖动
        self.on(
            [
                EventType.MOUSE_ENTER,
                EventType.MOUSE_LEAVE,
                EventType.MOUSE_MOVE,
                EventType.MOUSE_DOWN,
                EventType.MOUSE_UP,
                EventType.MOUSE_CLICK,
                EventType.MOUSE_DOUBLE_CLICK,
                EventType.MOUSE_TRIPLE_CLICK,
                EventType.MOUSE_WHEEL,
                EventType.CONTEXT_MENU,
            ],
            self._capture_mouse_event,
            capture=True,
        )

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        if self._disabled == value:
            return
        self._disabled = value
        self._update_children_enabled()
        self.request_repaint()

    @property
    def effective_mask_color(self) -> Color:
        """最终生效的遮罩颜色（未指定时使用主题语义色 ``bg_mask``）。

        遮罩使用语义 mask token（两套主题下均为深色半透明）而非中性 fill token：
        fill token 在暗色主题偏白，会提亮被禁用内容（F-PR-06）。
        """
        if self.mask_color is not None:
            return self.mask_color
        return theme_manager.current_theme.bg_mask

    @property
    def effective_mask_radius(self) -> float:
        """最终生效的遮罩圆角：继承单子组件的实际圆角，否则用主题 ``border_radius``。

        默认直角会把圆角子组件（Button / Card / Console 等）切成生硬直角块
        （F-PR-06）；显式提供 ``effective_border_radius`` 的子组件优先，其次其
        ``border_radius``，都没有时回退主题表面圆角。
        """
        visible_children = [child for child in self._children if child.visible]
        if len(visible_children) == 1:
            return resolve_mask_radius(visible_children[0])
        return resolve_mask_radius(None)

    @property
    def mask_opacity(self) -> float:
        return self._mask_opacity

    @mask_opacity.setter
    def mask_opacity(self, value: float):
        if self._mask_opacity == value:
            return
        self._mask_opacity = max(0.0, min(1.0, value))
        self.request_repaint()

    # ==================== 子孙禁用传播 ====================

    @staticmethod
    def _has_reactive_disabled(component: Component) -> bool:
        """子组件是否把 ``disabled`` 绑定到响应式源。

        绑定优先：静态赋值会走 ``_wrap_property_setter`` 清理订阅，永久破坏
        子组件自身的 Signal/Memo 绑定，因此这类组件由绑定决定状态。
        """
        bindings = getattr(component, "_reactive_bindings", None) or {}
        if "disabled" in bindings:
            return True
        detached = getattr(component, "_detached_bindings", None) or {}
        return "disabled" in detached

    def _update_children_enabled(self):
        """按当前状态同步子树：禁用时改写并记账，启用时按原值恢复。

        只改写「由本包装器改写」的组件（``_propagated_disabled`` 记录原值），
        启用时恢复原值而不是统一写 False，避免破坏子组件自身的禁用状态。
        """
        if not getattr(self, "_propagation_ready", False):
            return
        if self._disabled:
            for child in self._children:
                self._disable_subtree(child)
        else:
            self._restore_disabled()

    def _disable_subtree(self, component: Component):
        if not self._has_reactive_disabled(component):
            if component not in self._propagated_disabled:
                self._propagated_disabled[component] = component.disabled
            if not component.disabled:
                component.disabled = True
        for child in component._children:
            self._disable_subtree(child)

    def _restore_disabled(self):
        entries = list(self._propagated_disabled.items())
        self._propagated_disabled.clear()
        for component, prior in entries:
            # 包装期间改为响应式绑定：交还绑定，不再静态回写
            if self._has_reactive_disabled(component):
                continue
            if component.disabled != prior:
                component.disabled = prior

    def _propagate_to_new_child(self, child: Component) -> None:
        if self._disabled and getattr(self, "_propagation_ready", False):
            self._disable_subtree(child)

    # ── 动态加入的子树同样需要传播（旧实现只覆盖构造期/挂载期）──

    def add_child(self, child: Component):
        super().add_child(child)
        self._propagate_to_new_child(child)

    def insert_child(self, index: int, child: Component):
        super().insert_child(index, child)
        self._propagate_to_new_child(child)

    def replace_child(self, old_child: Component, new_child: Component):
        super().replace_child(old_child, new_child)
        self._propagated_disabled.pop(old_child, None)
        self._propagate_to_new_child(new_child)

    def _capture_mouse_event(self, event):
        """捕获阶段拦截鼠标事件

        禁用时：
        1. 阻止事件继续传播到子组件（子组件不会收到任何鼠标事件）
        2. 根据事件类型统一管理光标，避免子组件 MOUSE_LEAVE 重置光标导致抖动
        """
        if not self._disabled:
            return

        # 阻止事件继续向下传播到子组件
        event.stop_propagation()

        # 统一管理光标
        if event.type in (EventType.MOUSE_ENTER, EventType.MOUSE_MOVE):
            self._hovered = True
            self.set_cursor(CursorType.NO)
        elif event.type == EventType.MOUSE_LEAVE:
            # 仅当鼠标真正离开 Disabled 范围时才重置光标
            # 鼠标在子组件间移动时也会触发子组件的 MOUSE_LEAVE，此时鼠标仍在 Disabled 内
            mouse = getattr(event, "mouse", None)
            if mouse and not self.hit_test(mouse.x, mouse.y):
                self._hovered = False
                self.set_cursor(CursorType.ARROW)

    def mount(self):
        super().mount()
        if self._is_mounted:
            # mount 时确保子组件状态与当前 disabled 一致
            self._update_children_enabled()

    def layout(self, constraints: BoxConstraints):
        """布局：单子组件透明代理父约束；多子组件按垂直堆叠（内部辅助用法）。"""
        visible_children = [child for child in self._children if child.visible]

        if not visible_children:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        if len(visible_children) == 1:
            # 红线 11：父约束原样下传，自身尺寸取子组件 layout() 返回值
            child = visible_children[0]
            child_width, child_height = child.layout(constraints)
            child.set_bounds_internal(0, 0, child_width, child_height)
            self.width, self.height = constraints.constrain(child_width, child_height)
            return (self.width, self.height)

        sizes = []
        max_child_width = 0.0
        total_height = 0.0
        remaining = constraints.max_height

        for child in visible_children:
            child_constraints = BoxConstraints(
                min_width=constraints.min_width,
                max_width=constraints.max_width,
                min_height=0,
                max_height=remaining,
            )
            child_width, child_height = child.layout(child_constraints)
            sizes.append((child_width, child_height))
            max_child_width = max(max_child_width, child_width)
            total_height += child_height
            if remaining != float("inf"):
                remaining = max(0.0, remaining - child_height)

        total_height += self.spacing * (len(visible_children) - 1)

        current_y = float(self.padding)
        for child, (child_width, child_height) in zip(visible_children, sizes):
            child.set_bounds_internal(float(self.padding), current_y, child_width, child_height)
            current_y += child_height + self.spacing

        total_width = max_child_width + 2 * self.padding
        total_height += 2 * self.padding
        self.width, self.height = constraints.constrain(total_width, total_height)
        return (self.width, self.height)

    def render(self, context):
        # 渲染子组件
        for child in self._children:
            child.paint(context)

        # 禁用时绘制半透明遮罩（局部坐标，原点即组件左上角）
        if self._disabled and self.width > 0 and self.height > 0:
            overlay_rect = Rect(0, 0, self.width, self.height)
            # ✅ effective_mask_color 已是 Color 实例，用 with_alpha 生成带透明度的遮罩
            overlay_color = self.effective_mask_color.with_alpha(int(self.mask_opacity * 255))
            context.draw_rectangle(
                overlay_rect,
                fill_color=overlay_color,
                border_color=None,
                border_width=0,
                radius=self.effective_mask_radius,
            )
