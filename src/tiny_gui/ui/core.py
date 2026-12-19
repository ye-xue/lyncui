"""
UI组件核心
包含Component基类和BoxConstraints约束系统
"""

from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple, Type, TypeVar, Union, cast

from ..core.binding import get_attr_setter
from ..core.context import ContextNode, context_scope, current_context_node
from ..core.events import Event, EventType
from ..core.logger import logger
from ..core.reactive import Owner, create_owner, is_reactive, owner_scope, untrack
from ..platform.rendering import IGraphicsContext
from ..platform.window import CursorType
from ..theme import Theme, theme_scope

if TYPE_CHECKING:
    from .window import Window

E = TypeVar("E", bound=Enum)

#: ``Component.layer`` 的「未设置」哨兵：区分「未传 layer」与「显式 layer=None（内联）」
_UNSET_LAYER: Any = object()


class BoxConstraints:
    """盒模型约束（Flutter 风格）"""

    def __init__(
        self,
        min_width: float = 0,
        max_width: float = float("inf"),
        min_height: float = 0,
        max_height: float = float("inf"),
    ):
        """
        Args:
            min_width: 最小宽度
            max_width: 最大宽度（float('inf') 表示无限制）
            min_height: 最小高度
            max_height: 最大高度（float('inf') 表示无限制）
        """
        self.min_width = min_width
        self.max_width = max_width
        self.min_height = min_height
        self.max_height = max_height

    def constrain(self, width: float, height: float) -> Tuple[float, float]:
        """根据约束限制尺寸"""
        constrained_width = max(self.min_width, min(width, self.max_width))
        constrained_height = max(self.min_height, min(height, self.max_height))
        return (constrained_width, constrained_height)

    def is_tight(self) -> bool:
        """是否是严格约束（min == max）"""
        return self.min_width == self.max_width and self.min_height == self.max_height

    @staticmethod
    def tight(width: float, height: float) -> "BoxConstraints":
        """创建严格约束"""
        return BoxConstraints(min_width=width, max_width=width, min_height=height, max_height=height)

    @staticmethod
    def loose(width: float, height: float) -> "BoxConstraints":
        """创建宽松约束"""
        return BoxConstraints(min_width=0, max_width=width, min_height=0, max_height=height)

    @staticmethod
    def expand() -> "BoxConstraints":
        """创建无限扩展约束"""
        return BoxConstraints(min_width=0, max_width=float("inf"), min_height=0, max_height=float("inf"))

    # ---- 便捷属性 ----

    @property
    def has_bounded_width(self) -> bool:
        """宽度是否有上界"""
        return self.max_width < float("inf")

    @property
    def has_bounded_height(self) -> bool:
        """高度是否有上界"""
        return self.max_height < float("inf")

    @property
    def has_tight_width(self) -> bool:
        """宽度是否为严格约束"""
        return self.min_width == self.max_width

    @property
    def has_tight_height(self) -> bool:
        """高度是否为严格约束"""
        return self.min_height == self.max_height

    @property
    def max_width_finite(self) -> float:
        """最大宽度（无限时返回 0）"""
        return self.max_width if self.max_width < float("inf") else 0

    @property
    def max_height_finite(self) -> float:
        """最大高度（无限时返回 0）"""
        return self.max_height if self.max_height < float("inf") else 0

    # ---- 约束变换方法 ----

    def tighten(self, width: Optional[float] = None, height: Optional[float] = None) -> "BoxConstraints":
        """将约束收紧为严格约束

        传入的值会同时设为 min 和 max，使该轴变为 tight。
        不传的轴保持原约束不变。

        Args:
            width: 要收紧的宽度值，None 表示不收紧
            height: 要收紧的高度值，None 表示不收紧

        Returns:
            新的 BoxConstraints
        """
        return BoxConstraints(
            min_width=width if width is not None else self.min_width,
            max_width=width if width is not None else self.max_width,
            min_height=height if height is not None else self.min_height,
            max_height=height if height is not None else self.max_height,
        )

    def loosen(self) -> "BoxConstraints":
        """放宽约束，将 min 设为 0

        Returns:
            新的 BoxConstraints，min_width 和 min_height 均为 0
        """
        return BoxConstraints(
            min_width=0,
            max_width=self.max_width,
            min_height=0,
            max_height=self.max_height,
        )

    def enforce(self, constraints: "BoxConstraints") -> "BoxConstraints":
        """用另一个约束对当前约束取交集（Flutter BoxConstraints.enforce）

        将当前约束的 min/max 各自 clamp 到给定约束范围内。

        Args:
            constraints: 要强制执行的约束

        Returns:
            新的 BoxConstraints
        """

        def _clamp(value: float, low: float, high: float) -> float:
            return max(low, min(value, high))

        return BoxConstraints(
            min_width=_clamp(self.min_width, constraints.min_width, constraints.max_width),
            max_width=_clamp(self.max_width, constraints.min_width, constraints.max_width),
            min_height=_clamp(self.min_height, constraints.min_height, constraints.max_height),
            max_height=_clamp(self.max_height, constraints.min_height, constraints.max_height),
        )

    def deflate(self, left: float = 0, top: float = 0, right: float = 0, bottom: float = 0) -> "BoxConstraints":
        """缩小约束（减去边距）

        Args:
            left: 左侧缩减量
            top: 顶部缩减量
            right: 右侧缩减量
            bottom: 底部缩减量

        Returns:
            新的 BoxConstraints
        """
        return BoxConstraints(
            min_width=max(0, self.min_width - left - right),
            max_width=max(0, self.max_width - left - right),
            min_height=max(0, self.min_height - top - bottom),
            max_height=max(0, self.max_height - top - bottom),
        )

    def __repr__(self):
        return (
            f"BoxConstraints(min_w={self.min_width}, max_w={self.max_width}, "
            f"min_h={self.min_height}, max_h={self.max_height})"
        )


class Key:
    """
    组件标识键（用户侧标识元数据）

    与 Flutter Key 的语义不同：当前框架的列表复用/重建由 For 自身的
    `key=` 函数驱动，`Component.key` 不参与组件 diff。本类用于为组件提供
    稳定的用户侧标识（如测试定位、业务侧查找），通过 ``Component.key`` 读写。

    用法:
        Key('item_1')
        Text(text='A', key='item_a')
    """

    def __init__(self, value: Optional[str] = None):
        """
        Args:
            value: 键值（None 表示未设置）
        """
        self._value = value
        self._key_type = "value"

    @property
    def value(self) -> Optional[str]:
        return self._value

    def __eq__(self, other):
        if not isinstance(other, Key):
            return False
        return self._key_type == other._key_type and self._value == other._value

    def __hash__(self):
        return hash((self._key_type, self._value))

    def __repr__(self):
        return f"Key({self._value!r})"


@dataclass
class ReactiveBinding:
    """响应式属性绑定的统一记录。

    将原先分散在 ``_reactive_binding_map`` / ``_reactive_subscriptions`` /
    ``_reactive_getter_map`` 三个数据结构中的同一逻辑关切合并为单一 dict 的值类型。

    Attributes:
        cleanup: 解绑时调用的清理函数（由 ``bind()`` 返回）。
        getter: 响应式值的 getter 函数（Signal/Memo getter）。
            unmount 时保留到 ``_detached_bindings``，再次 mount 时据此重建订阅
            （绑定可重建语义）。
    """

    cleanup: Callable[[], None]
    getter: Callable[[], object]


def _wrap_property_setter(cls, prop_name, prop_obj):
    original_fset: Callable[[Any, Any], None] = prop_obj.fset

    if getattr(original_fset, "_is_reactive_wrapped", False):
        return

    def wrapped_setter(self, value):
        from ..core.reactive import is_reactive

        if is_reactive(value):
            # 清理旧绑定（如果存在）
            if (old := self._reactive_bindings.pop(prop_name, None)) is not None:
                old.cleanup()
            # 运行时切换为新的响应式值：丢弃卸载时保留的旧 getter
            self._detached_bindings.pop(prop_name, None)

            from ..core.binding import bind

            cleanup = bind(self, **{prop_name: value})
            self._reactive_bindings[prop_name] = ReactiveBinding(cleanup=cleanup, getter=value)
        else:
            # 非响应式值：清理可能存在的旧绑定后直接赋值
            if (old := self._reactive_bindings.pop(prop_name, None)) is not None:
                old.cleanup()
            self._detached_bindings.pop(prop_name, None)

            original_fset(self, value)

    setattr(wrapped_setter, "_is_reactive_wrapped", True)
    setattr(wrapped_setter, "_original_fset", original_fset)

    new_prop = property(prop_obj.fget, wrapped_setter, prop_obj.fdel, prop_obj.__doc__)
    setattr(cls, prop_name, new_prop)


class Component:
    """
    组件基类 - Flutter 风格布局系统
    """

    #: 组件默认放置层（None = 内联渲染）。子类可覆盖：
    #: ``Modal.default_layer = "modal"``。用户构造参数 ``layer=`` 优先。
    default_layer: Optional[str] = None

    #: 浮层实例是否已被 dispose（终态）：True 时再次 adopt 抛错（O2.2）
    _overlay_disposed: bool = False
    #: 视口剔除的保守余量（逻辑像素）：兼容部分组件在自身布局矩形外的小幅溢出绘制
    #: （如 Slider/Progress 紧贴边界的附属文本）。完全落在余量之外的叶子才会被剔除。
    _VIEWPORT_CULL_MARGIN = 64.0

    #: 是否允许其子树参与视口剔除。对子树施加绘制期变换的效果组件
    #: （如 Transform）置为 False：子组件的布局坐标不再代表实际绘制
    #: 位置，剔除会误伤。
    _allows_subtree_culling = True

    #: ThemeScope 注入的固定主题（仅 ThemeScope 覆盖；普通组件为 None）。
    #: 子组件在挂载时沿 logical_parent 链解析为 ``_resolved_theme``。
    _theme_override: Optional[Theme] = None

    #: 交互惰性（退场中的旧路由页）：仍挂载、仍绘制，但不参与命中 / 焦点 /
    #: 键盘分发。由拥有该树的路由视图维护；普通组件恒为 False。
    _inert: bool = False

    # 显式标记：Window 子类重写为 True，用于替代 hasattr(x, 'focus_manager') 判别
    _is_window = False

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

        for name in dir(cls):
            if name.startswith("_"):
                continue

            attr = getattr(cls, name, None)
            if isinstance(attr, property) and attr.fset is not None:
                _wrap_property_setter(cls, name, attr)

    @classmethod
    def _wrap_own_properties(cls):
        for name in list(dir(cls)):
            if name.startswith("_"):
                continue
            attr = cls.__dict__.get(name)
            if isinstance(attr, property) and attr.fset is not None:
                _wrap_property_setter(cls, name, attr)

    def __init__(self, **kwargs):
        """
        Args:
            **kwargs: 基类参数，支持：
                - key: 组件标识键
                - id: 组件标识字符串
                - disabled: 是否禁用（默认 False）
                - on_click: 点击事件回调（接收 Event）
                - on_hover_enter: 鼠标移入事件回调（接收 Event）
                - on_hover_leave: 鼠标移出事件回调（接收 Event）
                - on_key_down: 键盘按下事件回调（接收 Event）
                - on_key_up: 键盘释放事件回调（接收 Event）
                - on_modifiers_changed: 修饰键状态变化事件回调（接收 Event）
                - on_mouse_down: 鼠标按下事件回调（接收 Event）
                - on_mouse_up: 鼠标释放事件回调（接收 Event）
                - on_mouse_move: 鼠标移动事件回调（接收 Event）
                - on_mouse_wheel: 鼠标滚轮事件回调（接收 Event）
                - on_double_click: 双击事件回调（接收 Event）
                - on_context_menu: 右键菜单事件回调（接收 Event）
                - on_focus: 获得焦点事件回调（接收 Event）
                - on_blur: 失去焦点事件回调（接收 Event）
        """
        # 响应式属性绑定：{prop_name: ReactiveBinding(cleanup, getter)}
        self._reactive_bindings: Dict[str, ReactiveBinding] = {}
        # 卸载后保留的绑定 getter（{prop_name: getter}），再次 mount 时重建订阅
        self._detached_bindings: Dict[str, Callable] = {}
        # 生命周期副作用清理函数列表（由 create_effect 创建，非属性绑定）
        self._effect_cleanups: list = []
        # 组件生命周期 owner：on_mount 内 on_cleanup 的注册目标（unmount 时 dispose）
        self._lifecycle_owner: Optional[Owner] = None
        # context 作用域节点：mount 时捕获（子树继承 / 晚到 builder 重建恢复用）
        self._context_node: Optional[ContextNode] = None

        self.parent = None
        # 放置策略（O2.1）：未设置（_UNSET_LAYER）= 使用 default_layer；
        # 显式 None = 内联；字符串 = 宿主命名层。默认未设置。
        self._layer: Any = _UNSET_LAYER
        # 声明父（logical parent）：未采用（adopt）时为 None，读取时回退到 parent。
        # 浮层被宿主移入 OverlayLayer 后 parent 变成层，声明关系由本字段保留：
        # context / 事件冒泡 / 生命周期所有权沿它，layout / paint / hit-test 沿 parent。
        self._logical_parent: Optional["Component"] = None
        # 被采用子组件的反向索引（派生缓存，唯一写入点是 _set_logical_parent）。
        # 只读投影 logical_children 用；不得驱动 layout / mount / unmount。
        self._logical_children: List["Component"] = []

        self.offset_x: float = 0
        self.offset_y: float = 0
        self.width: float = 0
        self.height: float = 0
        self._visible = True
        self._disabled = False
        # 首选尺寸：None 表示自适应（由子组件/约束决定），数值表示固定尺寸
        self._preferred_width: Optional[float] = None
        self._preferred_height: Optional[float] = None
        self._children: List["Component"] = []

        self.x: float = 0
        self.y: float = 0
        self._position_dirty: bool = True

        self._is_mounted = False
        # 所属 Window 缓存：mount 时由父组件推导，卸载完成后清空。
        # 组件归属必须由树解析；不得读取 active/current window 全局。
        self._owner_window: "Optional[Window]" = None

        # 子树主题：挂载时沿 logical_parent 解析（ThemeScope 固定主题），
        # 绘制 / 挂载 / 事件回调期间经 theme_scope 临时覆盖 current_theme。
        self._resolved_theme: Optional[Theme] = None

        self._event_callbacks = {}

        self._capture_callbacks = {}

        # ===== 标识 =====
        self.id: Optional[str] = kwargs.get("id", None)

        key_arg = kwargs.get("key", None)
        if key_arg is not None and not isinstance(key_arg, Key):
            key_arg = Key(str(key_arg))
        self._key: Optional[Key] = key_arg

        # 便捷回调统一在下方按固定名单接入；其余未知 on_* 参数不得静默吞掉
        known_callback_attrs = {attr for attr, _ in self._CONVENIENCE_EVENT_HANDLERS}
        for prop_name, value in kwargs.items():
            if prop_name in ("id", "key") or prop_name in known_callback_attrs:
                continue
            # property（含包装 setter）与 reactive_attr 共用同一识别通道（T4.5）
            if get_attr_setter(type(self), prop_name) is None:
                raise ValueError(f"未知属性 {prop_name}")
            setattr(self, prop_name, value)

        # ===== 常用事件回调 =====
        self.on_click: Optional[Callable] = kwargs.get("on_click", None)
        self.on_hover_enter: Optional[Callable] = kwargs.get("on_hover_enter", None)
        self.on_hover_leave: Optional[Callable] = kwargs.get("on_hover_leave", None)
        self.on_key_down: Optional[Callable] = kwargs.get("on_key_down", None)
        self.on_key_up: Optional[Callable] = kwargs.get("on_key_up", None)
        self.on_modifiers_changed: Optional[Callable] = kwargs.get("on_modifiers_changed", None)
        self.on_mouse_down: Optional[Callable] = kwargs.get("on_mouse_down", None)
        self.on_mouse_up: Optional[Callable] = kwargs.get("on_mouse_up", None)
        self.on_mouse_move: Optional[Callable] = kwargs.get("on_mouse_move", None)
        self.on_mouse_wheel: Optional[Callable] = kwargs.get("on_mouse_wheel", None)
        self.on_double_click: Optional[Callable] = kwargs.get("on_double_click", None)
        self.on_context_menu: Optional[Callable] = kwargs.get("on_context_menu", None)
        self.on_focus: Optional[Callable] = kwargs.get("on_focus", None)
        self.on_blur: Optional[Callable] = kwargs.get("on_blur", None)

        self._auto_register_convenience_callbacks()

    @property
    def visible(self) -> bool:
        return self._visible

    @visible.setter
    def visible(self, value: bool):
        if self._visible == value:
            return
        self._visible = value
        self.request_layout()

    @property
    def enabled(self) -> bool:
        """只读查询：组件是否启用（``not disabled``）。

        公开的禁用状态源是 ``disabled``（与 Ant Design 一致）；``enabled``
        仅供内部/测试读取，禁止赋值（构造参数同样使用 ``disabled=``）。
        """
        return not self._disabled

    @property
    def disabled(self) -> bool:
        """是否禁用（唯一的公开禁用状态源，默认 False）。"""
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        self.request_repaint()

    @property
    def preferred_width(self) -> Optional[float]:
        """首选宽度（None 表示自适应，由子组件/约束决定）。

        所有需要指定固定宽度的组件（SizedBox/Container/Positioned 等）
        统一通过此属性设置，避免各组件自定义 fixed_width 模式。
        """
        return self._preferred_width

    @preferred_width.setter
    def preferred_width(self, value: Optional[float]):
        if self._preferred_width != value:
            self._preferred_width = value
            self.request_layout()

    @property
    def preferred_height(self) -> Optional[float]:
        """首选高度（None 表示自适应，由子组件/约束决定）。

        所有需要指定固定高度的组件（SizedBox/Container/Positioned 等）
        统一通过此属性设置，避免各组件自定义 fixed_height 模式。
        """
        return self._preferred_height

    @preferred_height.setter
    def preferred_height(self, value: Optional[float]):
        if self._preferred_height != value:
            self._preferred_height = value
            self.request_layout()

    @property
    def key(self) -> Optional["Key"]:
        return self._key

    @key.setter
    def key(self, value):
        if value is not None and not isinstance(value, Key):
            value = Key(str(value))
        self._key = value

    @property
    def children(self) -> list:
        """
        获取子组件列表（只读）

        ✅ 返回副本，防止外部直接修改
        如需添加/移除子组件，请使用 add_child() 和 remove_child()

        Returns:
            子组件列表的副本
        """
        return self._children.copy()

    # ==================== 放置策略（O2.1） ====================

    @property
    def layer(self) -> Optional[str]:
        """显式放置层（``None`` 表示未显式设置；显式 ``layer=None`` 为内联）。

        放置策略不是布局属性：``layer`` 变化时由浮层宿主 / 声明式包装器
        （``Overlay`` / ``Dialog`` 等）重新采用；普通组件忽略本属性。
        """
        if self._layer is _UNSET_LAYER:
            return None
        return cast(Optional[str], self._layer)

    @layer.setter
    def layer(self, value: Optional[str]):
        if value is not None and not isinstance(value, str):
            raise TypeError(f"layer must be a string or None, got {type(value).__name__}")
        if self._layer is value or (self._layer is not _UNSET_LAYER and self._layer == value):
            return
        self._layer = value
        self._on_layer_changed()
        self.request_layout()

    @property
    def effective_layer(self) -> Optional[str]:
        """最终生效的放置层：显式 ``layer`` → ``default_layer`` → ``None``（内联）。"""
        if self._layer is not _UNSET_LAYER:
            return cast(Optional[str], self._layer)
        return self.default_layer

    @property
    def _layer_is_explicit(self) -> bool:
        """是否显式传过 ``layer=``（含显式 ``None`` = 强制内联）。"""
        return self._layer is not _UNSET_LAYER

    def _on_layer_changed(self) -> None:
        """放置层变化钩子（子类：重新采用 / 切换内联-浮层模式）。"""

    @property
    def logical_parent(self) -> "Optional[Component]":
        """声明父（logical parent）：组件"在哪里声明"，而非"被谁布局/绘制"。

        - 未采用（adopt）的普通组件：``logical_parent is parent``（零行为变化）；
        - 被浮层宿主采用的组件：``parent`` 是 ``OverlayLayer``（宿主父，负责
          layout / paint / hit-test），``logical_parent`` 保留声明者（负责
          context、事件冒泡、生命周期所有权）。

        本属性只读；框架内部经 ``_set_logical_parent`` 在 adopt / dispose 时维护。
        """
        if self._logical_parent is not None:
            return self._logical_parent
        return self.parent

    @property
    def logical_children(self) -> List["Component"]:
        """声明子组件（只读投影），与宿主子组件 ``children`` 分离。

        包含两类：仍在宿主树中的普通子组件（``logical_parent is self``），
        以及已被浮层宿主采用、不再位于 ``self._children`` 的声明子组件。

        **禁止**用本属性驱动 layout / mount / unmount（会与宿主树重复遍历，
        造成双挂载/双卸载）；它只服务声明关系查询（devtools、级联、
        语义校验）。
        """
        result: List["Component"] = [
            child for child in self.all_children if child.logical_parent is self
        ]
        for child in self._logical_children:
            if child.logical_parent is self and child not in result:
                result.append(child)
        return result

    def _set_logical_parent(self, parent: "Optional[Component]") -> None:
        """设置声明父（框架内部：浮层 adopt / dispose 使用，不对外公开）。

        维护 ``_logical_children`` 反向索引（派生缓存），保证
        ``logical_children`` 与 ``logical_parent`` 始终互为镜像。
        """
        if self._logical_parent is parent:
            return
        if parent is self:
            raise ValueError("Component cannot be its own logical parent")
        old = self._logical_parent
        if old is not None:
            try:
                old._logical_children.remove(self)
            except ValueError:
                pass
        self._logical_parent = parent
        if parent is not None and self not in parent._logical_children:
            parent._logical_children.append(self)

    @property
    def virtual_children(self) -> List["Component"]:
        """
        获取虚拟子组件列表（可被子类重写）

        虚拟子组件是不在children列表中，但需要参与布局和事件处理的组件。
        例如：RouterView的current_component、TabView的当前激活tab等。

        Returns:
            虚拟子组件列表，默认为空
        """
        return []

    @property
    def all_children(self) -> List["Component"]:
        """
        获取所有子组件（包括实际子组件和虚拟子组件）

        Returns:
            完整的子组件列表
        """
        # 性能优化：virtual_children 为空时避免 list 拼接分配
        virtual = self.virtual_children
        if not virtual:
            return self._children.copy()
        return self._children + virtual

    def get_window_manager(self):
        """
        获取平台窗口实例（通过父组件链查找）

        架构重构后：Window 不再持有 `wm`（WindowsWindowManager 已作为内部助手
        不对外暴露）。本方法返回根 Window 持有的 ``_platform_window``（IWindow 实现），
        供需要直接与平台窗口交互的组件使用（如 router_view 注册事件）。

        Returns:
            平台窗口实例（IWindow），如果找不到则返回 None
        """
        parent = self.parent
        while parent:
            if getattr(parent, "_is_window", False):
                return getattr(parent, "_platform_window", None)
            parent = parent.parent
        return None

    def get_router(self):
        """
        获取路由器实例（通过父组件链向上查找 RouterView）

        任何作为 RouterView 后代的组件都可以通过此方法获取路由器，
        无需在构造函数中接收 router 参数。类似 Vue 的 inject 机制。

        Returns:
            Router 实例，如果当前组件不在 RouterView 内则返回 None
        """
        from .router_view import RouterView  # 惰性导入，避免循环依赖

        node = self.parent
        while node:
            if isinstance(node, RouterView):
                return node.get_router()
            # Window(router=...) 等宿主把 router 挂在 _router 字段：
            # 与 RouterView.get_router 的父链回退同口径，任意后代都能取到。
            node_router = getattr(node, "_router", None)
            if node_router is not None:
                return node_router
            node = node.parent
        return None

    def get_root_window(self) -> "Optional[Window]":
        """
        获取所属的 Window 实例

        多窗口架构下按树解析：mount 时缓存的 owner → parent 链 →
        logical_parent 链。未挂载且不在树中的组件返回 None。
        不得回退到 active/current window 全局（那会把 A 窗口的组件
        错误归属到后创建的 B 窗口）。

        Returns:
            Window 实例，如果找不到则返回 None
        """
        if getattr(self, "_is_window", False):
            return cast("Window", self)

        owner = getattr(self, "_owner_window", None)
        if owner is not None:
            return cast("Window", owner)

        # 回退到父链遍历（覆盖动态挂载 / 尚未写入缓存的情况）
        parent = getattr(self, "parent", None)
        while parent:
            if getattr(parent, "_is_window", False):
                return cast("Window", parent)
            owner = getattr(parent, "_owner_window", None)
            if owner is not None:
                return cast("Window", owner)
            parent = getattr(parent, "parent", None)

        # 浮层被宿主 adopt 后 parent 是层；声明归属仍沿 logical_parent
        logical = getattr(self, "_logical_parent", None)
        while logical:
            if getattr(logical, "_is_window", False):
                return cast("Window", logical)
            owner = getattr(logical, "_owner_window", None)
            if owner is not None:
                return cast("Window", owner)
            logical = getattr(logical, "_logical_parent", None)

        return None

    def request_focus(self):
        if (window := self.get_root_window()) is not None:
            window.focus_manager.request_focus(self)

    @property
    def renderer(self):
        """获取渲染器实例（从所属 Window 获取）。

        子组件不再持有独立的 renderer 实例，统一通过父链查找 Window 获取。
        Window 作为根节点会重写此属性返回自身持有的 renderer。
        """
        if (window := self.get_root_window()) is not None:
            return window._renderer
        return None

    @contextmanager
    def measure_context(self):
        """获取文本测量上下文（自动管理生命周期）。

        封装"找窗口 + 创建/释放 measure context"流程，使组件层无需直接
        访问 Windows 句柄（hwnd）或 renderer 内部细节。

        找不到可用窗口时 yield None，由调用方走降级路径（与原行为一致）。

        用法::

            with self.measure_context() as ctx:
                if ctx:
                    widths = ctx.measure_text_cumulative(text, font)
                else:
                    widths = [...]  # 降级估算

        Yields:
            测量上下文对象，或 None（无可用窗口时）
        """
        window = self.get_root_window()
        if not (window and hasattr(window, "hwnd") and window.hwnd):
            yield None
            return
        hwnd = window.hwnd
        renderer = window.renderer
        context = renderer.create_measure_context(hwnd)
        try:
            yield context
        finally:
            renderer.release_measure_context(hwnd, context)

    def set_cursor(self, cursor_type: CursorType):
        """
        设置鼠标光标形状

        Args:
            cursor_type: 光标类型（CursorType 枚举）
                - CursorType.ARROW: 箭头（默认）
                - CursorType.IBEAM: 文本输入（I型光标）
                - CursorType.HAND: 手型（链接/按钮）
                - CursorType.WAIT: 等待（沙漏/转圈）
                - CursorType.CROSS: 十字光标
                - CursorType.SIZE_NS: 南北调整大小
                - CursorType.SIZE_WE: 东西调整大小
                - CursorType.SIZE_NWSE: 西北-东南调整大小
                - CursorType.SIZE_NESW: 东北-西南调整大小
                - CursorType.NO: 禁止（圆圈斜杠）
                - CursorType.MOVE: 移动（四向箭头）
        """
        root = self.get_root_window()
        if root and hasattr(root, "set_cursor"):
            root.set_cursor(cursor_type)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """
        Flutter 风格的布局方法 - 唯一的布局入口

        核心原则：
        1. Constraints go down - 父组件向下传递约束
        2. Sizes go up - 子组件向上返回尺寸
        3. Parent sets position - 父组件决定子组件位置

        布局流程：
        - 接收父组件的约束
        - 如果有子组件，为它们创建约束并调用它们的 layout()
        - 根据自身内容和子组件尺寸计算自己的大小
        - 设置 self.width 和 self.height
        - 返回 (width, height)

        Args:
            constraints: 父级传递的约束（min_width, max_width, min_height, max_height）

        Returns:
            (width, height) - 组件的实际尺寸

        Example:
            # 简单组件：直接根据约束设置尺寸
            def layout(self, constraints):
                self.width = min(100, constraints.max_width)
                self.height = 30
                return (self.width, self.height)

            # 容器组件：先布局子组件，再计算自己的尺寸
            def layout(self, constraints):
                for child in self.children:
                    child_layout = child.layout(child_constraints)
                # 根据子组件尺寸计算自己
                self.width = calculated_width
                self.height = calculated_height
                return (self.width, self.height)
        """
        # 默认实现：使用固定尺寸，受约束限制
        default_width = 100.0
        default_height = 30.0
        self.width, self.height = constraints.constrain(default_width, default_height)
        return (self.width, self.height)

    def get_preferred_size(self) -> Tuple[float, float]:
        """返回组件首选尺寸（(宽度, 高度)，未指定时返回 (0, 0) 表示自适应）。

        父组件在布局时调用子组件的 get_preferred_size() 获取其首选尺寸，
        再结合约束决定最终尺寸（Flutter 约束驱动模型的"尺寸向上传递"）。
        默认返回 (0, 0)；需要指定固有尺寸的组件（Button、Input 等）应重写此方法。
        """
        return (0.0, 0.0)

    def set_bounds_internal(self, offset_x: float, offset_y: float, width: float, height: float):
        """内部设置位置和大小（不触发脏标记，用于布局引擎，使用浮点数坐标）。

        渲染采用局部坐标模型（render 内 translate(offset_x, offset_y)），
        此处无需同步绝对坐标；仅当 offset 变化或父级位置待重算时标记
        _position_dirty，由 get_absolute_position / update_absolute_position
        惰性重算 x/y。
        """
        offset_changed = (self.offset_x != offset_x or self.offset_y != offset_y)

        self.offset_x = offset_x
        self.offset_y = offset_y
        self.width = width
        self.height = height

        if offset_changed or (self.parent and self.parent._position_dirty):
            self._position_dirty = True

    def request_layout(self):
        """
        ✅ Flutter风格：请求重新布局

        当组件的布局属性（尺寸、边距等）发生变化时调用此方法。
        在Flutter中，这通过markNeedsLayout()实现。

        布局变化必然触发重绘，因此同时标记 _needs_layout 和请求重绘。

        请求经 Window.request_layout_from() 统一处理：分层渲染时会把脏标记
        归因到组件所属层（浮层层 / base 层），单层渲染器行为不变。
        """
        # ✅ 未挂载的组件（如 __init__ 阶段）不应触发重绘，避免无限循环
        if not getattr(self, "_is_mounted", False):
            return
        if (window := self.get_root_window()) and getattr(window, "hwnd", None):
            window.request_layout_from(self)

    def request_repaint(self):
        """
        ✅ Flutter风格：请求重绘

        当组件的视觉状态发生变化但布局不变时调用此方法。
        在Flutter中，这通过markNeedsPaint()实现。

        与 request_layout 的区别：仅触发重绘，不触发布局计算。
        适用于颜色变化、hover 状态等不影响尺寸的场景。

        请求经 Window.request_repaint_from() 统一处理：分层渲染时会把脏标记
        归因到组件所属层（浮层层 / base 层），单层渲染器行为不变。

        Windows 会自动合并多次调用，在消息队列空闲时处理。

        重要：如果在绘制周期内调用（_painting=True），跳过 invalidate_rect，
        因为绘制已经在进行中，重复 invalidate 会导致紧循环（WM_PAINT 不断产生）。
        """
        # ✅ 未挂载的组件（如 __init__ 阶段）不应触发重绘，避免无限循环
        if not getattr(self, "_is_mounted", False):
            return
        if (window := self.get_root_window()) and getattr(window, "hwnd", None):
            window.request_repaint_from(self)

    def on_timer(self, timer_id: int):
        """
        ✅ 定时器事件回调（默认空实现，子类可重写）

        当组件有自己的定时器时，Window会调用此方法。
        子类应该重写此方法来处理自己的定时器事件。

        Args:
            timer_id: 定时器ID
        """
        pass

    def render(self, context: IGraphicsContext):
        """渲染组件 - 子类实现

        局部坐标模型：render 在组件自身坐标系（左上角为原点）内绘制，
        框架会在调用前通过 paint() 完成 translate(offset_x, offset_y) 定位，
        组件内不得再做坐标平移（效果组件叠加的变换除外）。
        """
        pass

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界（局部坐标 x, y, width, height），默认即布局尺寸。

        视口剔除（``paint`` 中的窗口可见区检查）使用该边界判断组件是否需要绘制。
        会在自身布局矩形之外绘制的效果组件（如 Shadow / Transform）**必须**重写
        本方法并返回包含溢出部分的保守边界，避免被误剔除。
        """
        return (0.0, 0.0, self.width, self.height)

    def _is_outside_viewport(self) -> bool:
        """组件（含绘制边界）完全在窗口可见区外时返回 True（视口剔除）。

        可见区由 Window 在每帧绘制前写入 ``_paint_clip_size``；未设置（如组件
        在窗口外独立使用、无头断言）时不做剔除。命中测试不受影响（仅跳过绘制）。

        仅对**无子组件**的叶子节点剔除：子组件可能在父容器布局矩形之外绘制
        （Badge 角标溢出、Stack 定位等），父容器必须先递归到子节点，由子节点
        自己的 ``paint_bounds`` 决定是否可见。祖先若对子树施加绘制期变换
        （``_allows_subtree_culling=False``，如 Transform），则不剔除其子树。
        """
        if self._children or self.virtual_children:
            return False
        window = self.get_root_window()
        if window is None or window is self:
            return False
        clip = getattr(window, "_paint_clip_size", None)
        if not isinstance(clip, tuple):
            return False
        clip_w, clip_h = clip
        x, y = self.get_absolute_position()
        bx, by, bw, bh = self.paint_bounds()
        m = self._VIEWPORT_CULL_MARGIN
        outside = x + bx + bw <= -m or y + by + bh <= -m or x + bx >= clip_w + m or y + by >= clip_h + m
        if not outside:
            return False
        # 祖先带绘制期变换时，布局坐标不代表实际绘制位置（如 Transform 平移进视口）
        parent = self.parent
        while parent is not None:
            if not parent._allows_subtree_culling:
                return False
            parent = parent.parent
        return True

    def paint(self, context: IGraphicsContext):
        """框架级绘制入口：负责组件定位，render 只绘制局部坐标。

        渲染的唯一入口：save → translate(offset_x, offset_y) → render → restore。
        Window 与所有容器通过 child.paint() 递归绘制；可见性检查统一收敛于此。
        完全位于窗口可见区外的叶子组件在此被剔除（渲染目标本就裁剪不可见内容，
        跳过的是纯开销）；容器继续递归，由子节点各自的 ``paint_bounds`` 决定可见性，
        效果组件通过 ``paint_bounds`` 声明溢出（如 Shadow / Transform / Badge）。
        效果组件如需叠加变换，在 render 内完成即可（paint 的 restore 会兜底清除）。
        """
        if self._resolved_theme is None:
            self._paint(context)
        else:
            with theme_scope(self._resolved_theme):
                self._paint(context)

    def _paint(self, context: IGraphicsContext):
        """实际绘制段（paint 的快速路径：普通组件不创建主题作用域）"""
        if not self.visible:
            return
        if self._is_outside_viewport():
            return
        context.save()
        context.translate(self.offset_x, self.offset_y)
        self.render(context)
        context.restore()
    # ==================== 生命周期方法 ====================

    def before_mount(self):
        """
        组件挂载前调用（可选重写）

        在组件添加到组件树但尚未显示时调用。
        适合用于：
        - 数据预加载/初始化
        - 参数验证
        - 资源预分配
        - 设置初始状态

        注意：此方法只会被调用一次，在 on_mount() 之前
        """
        pass

    def on_mount(self):
        """
        组件挂载时调用（可选重写）

        在组件首次添加到组件树并显示后调用。
        适合用于：
        - 启动定时器/动画
        - 建立外部连接（WebSocket、API等）
        - 注册全局事件监听
        - 初始化副作用

        注意：此方法只会被调用一次
        """
        pass

    def on_unmount(self):
        """
        组件卸载前调用（可选重写）

        在组件从组件树移除前调用。
        适合用于：
        - 停止定时器/动画
        - 断开外部连接
        - 取消全局事件监听
        - 清理副作用

        注意：cleanup()会自动调用此方法
        """
        pass

    def on_window_resize(self, new_width: int, new_height: int, old_width: int, old_height: int):
        """窗口尺寸变化时调用（可选重写）

        当窗口尺寸发生变化时，Window 会递归通知所有子组件。
        子类可重写此方法根据窗口尺寸做条件布局切换等响应式操作。

        Args:
            new_width: 新的窗口逻辑宽度
            new_height: 新的窗口逻辑高度
            old_width: 变化前的窗口逻辑宽度
            old_height: 变化前的窗口逻辑高度

        Example:
            class ResponsiveLayout(Component):
                def on_window_resize(self, new_w, new_h, old_w, old_h):
                    if new_w < 768:
                        self.switch_to_mobile_layout()
                    else:
                        self.switch_to_desktop_layout()
        """
        pass

    @staticmethod
    def convert_enum(value, enum_class: Type[E]) -> E:
        """
        通用的 Enum 转换方法

        将字符串或 Enum 值转换为指定的 Enum 类型。
        如果转换失败，抛出 ValueError 并列出所有可用的枚举值。

        Args:
            value: 要转换的值（可以是字符串或 Enum）
            enum_class: Enum 类

        Returns:
            转换后的 Enum 值

        Raises:
            ValueError: 如果值无法转换为对应的 Enum 类型

        Example:
            from tiny_gui.ui.enums import ComponentType

            # 字符串转 Enum
            text_type = Component.convert_enum("primary", ComponentType)

            # Enum 直接返回
            text_type = Component.convert_enum(ComponentType.PRIMARY, ComponentType)

        响应式 getter（Signal/Memo）原样返回：构造器中的
        ``self.type = self.convert_enum(type, ComponentType)`` 模式对静态值与
        响应式 getter 均成立——getter 交由属性绑定管道（descriptor / 包装 setter）
        求值后，再以解析出的值重新进入转换。
        """
        if is_reactive(value):
            return cast(E, value)
        if isinstance(value, enum_class):
            return value
        if isinstance(value, str):
            # 统一容错：大小写、kebab-case、snake_case 与 camelCase 视为等价
            # （AntD 字面值如 ``topRight`` 与 Python 常用 ``top_right`` 均可）
            normalized = value.strip().replace("-", "").replace("_", "").lower()
            for member in enum_class:
                candidate = str(member.value).replace("-", "").replace("_", "").lower()
                if candidate == normalized or member.name.lower() == normalized:
                    return member
        valid_values = [e.value for e in enum_class]
        raise ValueError(f"'{value}' 不是有效的 {enum_class.__name__} 值。 可用值: {valid_values}")

    def mount(self):
        """
        手动触发挂载生命周期

        通常在组件添加到窗口时由框架自动调用。
        如果需要手动控制，可以调用此方法。

        生命周期顺序：
        1. before_mount() - 挂载前（数据预加载、验证等）
        2. 重建响应式属性绑定（unmount 时保留了 getter，见下）
        3. on_mount() - 挂载后（启动定时器、建立连接等）
        4. 递归挂载子组件

        绑定语义（绑定可重建）：属性绑定在构造时建立；unmount 时仅清理订阅
        （保留 getter）；再次 mount 时自动按保留的 getter 重建订阅。因此同一
        实例可以安全地"移除→重新加入"组件树并继续响应数据变化。
        """
        if not self._is_mounted:
            # 0. 捕获所属 Window（父组件已挂载时其缓存已就绪；Window 自身返回自身）
            if getattr(self, "_is_window", False):
                self._owner_window = cast("Window", self)
            else:
                parent = getattr(self, "parent", None)
                if parent is None:
                    self._owner_window = None
                elif getattr(parent, "_is_window", False):
                    self._owner_window = cast("Window", parent)
                else:
                    resolver = getattr(parent, "get_root_window", None)
                    self._owner_window = resolver() if callable(resolver) else None

            # 1. 捕获挂载时的 context 作用域节点（供晚到的 builder 重建恢复），
            #    整个挂载遍历在该作用域内执行（子树沿组件树继承 context）；
            #    同时解析子树主题（ThemeScope 固定主题）并在挂载期间生效，
            #    保证 on_mount 内创建的组件读到正确主题。
            self._resolved_theme = self._effective_theme()
            self._context_node = current_context_node()
            with theme_scope(self._resolved_theme), context_scope(self._context_node):
                # 1. 调用挂载前钩子
                self.before_mount()

                # 2. 标记为已挂载
                self._is_mounted = True

                # 3. 创建组件生命周期 owner（on_cleanup / 子树 owner / 重建的
                #    memo 都归属这里），后续绑定重建与 on_mount 在同一作用域内
                self._lifecycle_owner = create_owner()
                with owner_scope(self._lifecycle_owner):
                    # 3.1 重建卸载时保留的属性绑定（绑定可重建语义）；已随旧
                    #     owner 销毁的 memo 按 compute_fn 重建（ADR 0001）
                    if self._detached_bindings:
                        from ..core.binding import bind
                        from ..core.reactive import revive_memo_getter

                        detached = self._detached_bindings
                        self._detached_bindings = {}
                        for prop_name, getter in detached.items():
                            getter = revive_memo_getter(getter)
                            cleanup = bind(self, **{prop_name: getter})
                            self._reactive_bindings[prop_name] = ReactiveBinding(cleanup=cleanup, getter=getter)

                    # 3.2 调用挂载后钩子（on_cleanup 注册到生命周期 owner）
                    self.on_mount()

                # 5. 递归挂载子组件
                for child in self.all_children:
                    if hasattr(child, "mount"):
                        child.mount()

    def _run_builder(
        self,
        builder: Callable[..., Any],
        *args: Any,
        _keep_owner: bool = False,
        _owner: Optional[Owner] = None,
        **kwargs: Any,
    ) -> Any:
        """在组件捕获的 context 作用域内执行 builder（控制流组件内部用）

        mount 遍历期间由 mount() 的 context_scope 自然覆盖；此方法保证
        「mount 之后由信号触发的晚到重建」（Show 的 when 翻转、Switch 分支
        切换、For 数据刷新等）仍能读到正确的 context。

        默认在 untrack 中执行：晚到重建发生在控制流内部 effect（when/each
        的属性绑定 effect、For 的结构订阅 effect）的执行上下文中，builder 内
        创建的 memo/effect 若注册为该 effect 的子 owner，会在其下次重跑时被
        ``_dispose_children()`` 级联销毁——被复用的行/子组件（For keyed 复用、
        Index 按索引复用、Show 非 keyed 保留）随即变成"可见但永不更新"的僵尸。

        _owner 给定时在 ``owner_scope(_owner)`` 内执行（不 untrack）：控制流为
        每个存活子树持有独立 owner（见 ADR 0001），builder 内创建的
        memo/effect 归属该 owner，行/分支销毁时级联释放；同时
        ``_current_owner`` 被替换为该 owner，不会污染外层 effect 的依赖。

        _keep_owner=True 时保留调用方的 owner 上下文（不 untrack）：ErrorBoundary
        在 ``owner_scope(边界 owner)`` 内构建子树，依赖 builder 内创建的
        effect 注册到该边界 owner 做错误路由（owner 链 error_handler）。
        """
        # ThemeScope 的 builder 属于「子树」，在自身主题下执行；普通组件的
        # builder 在挂载时解析出的作用域主题下执行（晚到重建同样正确）。
        builder_theme = self._theme_override if self._theme_override is not None else self._resolved_theme
        with theme_scope(builder_theme), context_scope(self._effective_context_node()):
            if _keep_owner:
                return builder(*args, **kwargs)
            if _owner is not None:
                with owner_scope(_owner):
                    return builder(*args, **kwargs)
            return untrack(lambda: builder(*args, **kwargs))

    def _create_subtree_owner(self) -> Owner:
        """为控制流子树创建 owner（挂到组件 lifecycle owner 下兜底级联）"""
        owner = create_owner()
        if self._lifecycle_owner is not None:
            self._lifecycle_owner.add_child(owner)
        return owner

    @staticmethod
    def _release_subtree_owner(owner: Optional[Owner]) -> None:
        """释放控制流子树 owner（幂等；从父 owner 子列表摘除以避免残留）"""
        if owner is None:
            return
        parent = owner._parent
        if parent is not None:
            try:
                parent._children.remove(owner)
            except ValueError:
                pass
        owner.dispose()

    def _build_single_child(
        self,
        builder: Callable[..., Any],
        *args: Any,
        kwargs: Optional[Dict[str, Any]] = None,
        label: str = "builder",
        error_cls: Type[Exception] = TypeError,
        allow_none: bool = False,
    ) -> Tuple[Optional["Component"], Optional[Owner]]:
        """在独立子树 owner 内执行 builder，校验并返回 (子组件, owner)。

        控制流组件共用：失败时释放 owner 并原样抛出；``allow_none=True`` 时
        builder 返回 None 表示放弃该分支，返回 ``(None, None)``；其余非
        Component 返回值按 ``error_cls`` 抛出（消息含 ``label`` 与类型名）。
        """
        owner = self._create_subtree_owner()
        try:
            child = self._run_builder(builder, *args, **(kwargs or {}), _owner=owner)
        except Exception:
            self._release_subtree_owner(owner)
            raise
        if child is None and allow_none:
            self._release_subtree_owner(owner)
            return None, None
        if not isinstance(child, Component):
            self._release_subtree_owner(owner)
            note = "（或 None 表示放弃该分支）" if allow_none else ""
            raise error_cls(
                f"{type(self).__name__} 的 {label} 必须返回 Component 实例{note}，"
                f"实际返回: {type(child).__name__}"
            )
        return child, owner

    def _effective_theme(self) -> Optional[Theme]:
        """本组件生效的子树主题（ThemeScope 作用域）

        沿 ``logical_parent``（声明链）向上找最近的 ``ThemeScope``；被浮层宿主
        采用的子树仍继承声明处的主题（与 context 语义一致）。普通树返回
        ``None``，表示跟随 ``theme_manager.current_theme``（全局主题）。
        """
        node: Optional["Component"] = self.logical_parent
        while node is not None:
            theme = getattr(node, "_theme_override", None)
            if theme is not None:
                return cast(Theme, theme)
            node = getattr(node, "logical_parent", None)
        return None

    def _effective_context_node(self) -> Optional[ContextNode]:
        """本组件生效的 context 作用域节点

        优先返回挂载时捕获的节点；未捕获（绕过基类 mount 的效果包装组件、
        以命令式 show_overlay 挂载的浮层等）时沿**声明父链**（``logical_parent``）
        向上取最近祖先节点的节点——被采用到独立浮层层的子树仍能读取声明处的
        Provider（O1.1：context 沿声明关系，不沿宿主父）。
        """
        node: Optional[Component] = self
        while node is not None:
            if node._context_node is not None:
                return node._context_node
            node = node.logical_parent
        return None

    def _mount_child(self, child: "Component") -> None:
        """在组件生效的 context 作用域内挂载子组件（晚到重建 / 动态新增用）

        挂载遍历期间由 mount() 的 context_scope 覆盖；控制流组件在 mount
        之后重建、运行时动态 add_child 等路径经此恢复作用域，保证子树
        挂载时捕获到正确的 context 节点。
        """
        if self._is_mounted and hasattr(child, "mount"):
            with theme_scope(self._resolved_theme), context_scope(self._effective_context_node()):
                child.mount()

    def unmount(self):
        """
        组件卸载时的统一清理入口

        这个方法会：
        1. 递归卸载子组件（如果已挂载）
        2. 调用 on_unmount() 钩子（如果已挂载）
        3. 清理响应式订阅（始终执行；属性绑定的 getter 保留，供再次 mount 重建）
        4. 停止动画/定时器（始终执行）

        绑定语义（绑定可重建）：unmount 仅清理订阅，不丢弃属性绑定的 getter；
        再次 mount 时自动重建订阅，组件从"可见但永不更新"的僵尸状态中恢复。
        生命周期 effect（``create_effect``）仍是销毁语义，由组件在 on_mount
        中按需重新创建。

        异常策略：子组件 ``unmount`` / 自身 ``on_unmount`` 抛出的异常记录日志后
        继续，不向调用方传播——单个组件失败不得阻断整棵树的卸载与清理段。
        """
        # 1. 如果已挂载，递归卸载子组件并调用钩子
        if self._is_mounted:
            try:
                # 迭代快照：子组件 unmount 可能经浮层生命周期级联移除其他树节点
                # （owner 销毁名下浮层 → OverlayHost 从 _children 摘层）
                for child in list(self.all_children):
                    if hasattr(child, "unmount"):
                        try:
                            child.unmount()
                        except Exception:
                            logger.exception(
                                "Error unmounting child %s of %s",
                                type(child).__name__,
                                type(self).__name__,
                            )

                # 调用自身的卸载钩子（子树主题作用域内，与 mount / paint 一致）
                try:
                    with theme_scope(self._resolved_theme):
                        self.on_unmount()
                except Exception:
                    logger.exception("Error in on_unmount of %s", type(self).__name__)
            finally:
                # 钩子失败也必须完成状态翻转与清理段
                self._is_mounted = False
                try:
                    self._detach_from_window()
                except Exception:
                    logger.exception("Error detaching %s from window", type(self).__name__)
                self._cleanup_after_unmount()
        else:
            self._cleanup_after_unmount()

    def _detach_from_window(self) -> None:
        """释放焦点/鼠标捕获并沿 ``logical_parent`` 级联销毁名下浮层。"""
        window = self.get_root_window()
        if window is None:
            return
        fm = window.focus_manager
        if fm.get_mouse_capture() is self:
            fm.release_mouse_capture(self)
        if fm.get_focused() is self:
            fm.clear_focus()
        fm.unregister(self)
        # 生命周期所有权（O1.3）：浮层被采用后已脱离本组件的 ``_children``，
        # 无法随树卸载；按 logical_parent 级联销毁名下浮层（含 release 保留实例）。
        # 必须同时覆盖最近宿主（嵌套 OverlayHost）与根宿主：嵌套宿主采用的
        # 条目只登记在嵌套账本里，根宿主 dispose_owned_by 看不到 → 幽灵条目。
        from .overlay.host import OverlayHost

        hosts: List[Any] = []
        nearest_host = OverlayHost.of(self)
        if nearest_host is not None:
            hosts.append(nearest_host)
        root_host = getattr(window, "overlay_host", None)
        if root_host is not None and root_host not in hosts:
            hosts.append(root_host)
        for registered_host in hosts:
            dispose_owned = getattr(registered_host, "dispose_owned_by", None)
            if dispose_owned is not None:
                dispose_owned(self)
        # 自身被宿主采用时：摘层（unmount 已把 _is_mounted 置 False，不会递归）。
        # terminal=False：组件 unmount 后可重新 mount / 内联复用，不进入终态。
        host = root_host
        is_overlay_component = getattr(host, "is_overlay_component", None)
        if host is not None and callable(is_overlay_component) and is_overlay_component(self):
            host.dispose(self, terminal=False)

    def _cleanup_after_unmount(self) -> None:
        """卸载清理段：每一步独立捕获异常，保证后续步骤一定执行。"""
        # 属性绑定：清理订阅但保留 getter，供再次 mount 时重建（绑定可重建语义）
        self._detached_bindings = {}
        for prop_name, binding in self._reactive_bindings.items():
            try:
                binding.cleanup()
            except Exception as e:
                logger.warning("Error cleaning up reactive binding: %s", e)
            self._detached_bindings[prop_name] = binding.getter
        self._reactive_bindings.clear()
        # 组件生命周期 owner：执行 on_cleanup 注册的清理（销毁语义）
        if self._lifecycle_owner is not None:
            owner = self._lifecycle_owner
            self._lifecycle_owner = None
            try:
                owner.dispose()
            except Exception:
                logger.exception("Error disposing lifecycle owner of %s", type(self).__name__)
        # 生命周期副作用清理
        for cleanup in self._effect_cleanups:
            try:
                cleanup()
            except Exception as e:
                logger.warning("Error cleaning up effect: %s", e)
        self._effect_cleanups.clear()
        # 停止动画/定时器
        if hasattr(self, "_stop_animation"):
            try:
                self._stop_animation()
            except Exception as e:
                logger.warning("Error stopping animation: %s", e)
        # 卸载完成后清空归属缓存（_detach_from_window 已在上方使用过它）
        self._owner_window = None

    def _validate_child_owner(self, child: "Component") -> None:
        """挂载组件不得跨窗口 reparent（0.10 明确报错，文档给重建路径）。"""
        if not self._is_mounted or not getattr(child, "_is_mounted", False):
            return
        parent_window = self.get_root_window()
        child_window = child.get_root_window()
        if parent_window is not None and child_window is not None and parent_window is not child_window:
            raise ValueError(
                "cannot reparent a mounted component across windows; "
                "unmount/remove it first, then create or remount it in the target window"
            )

    def create_effect(self, fn) -> Callable[[], None]:
        """
        ✅ 在组件内创建副作用，自动绑定到组件生命周期

        当组件销毁时，会自动清理由此方法创建的所有 effect。
        无需手动管理订阅列表，避免内存泄漏。

        effect 以 detached 模式创建：不注册为外层 owner 树的 child，
        因此不会被任何外层 effect 重跑时的级联清理误杀——生命周期
        完全归组件自身（unmount 时统一清理）。

        Args:
            fn: 副作用函数，可以返回清理函数

        Returns:
            清理函数（也可以不保存，组件销毁时会自动清理）

        Example:
            class MyComponent(Component):
                def on_mount(self):
                    # 自动绑定到组件生命周期
                    self.create_effect(lambda: print(f"Count: {count()}"))
        """
        from ..core import create_effect

        cleanup = create_effect(fn, detached=True)
        self._effect_cleanups.append(cleanup)
        return cleanup

    def handle_event(self, event: Event):
        """
        内部事件处理方法（由 Window 事件分发系统调用）

        根据 event.event_phase 调用对应阶段的回调：
        - CAPTURING_PHASE: 调用 _capture_callbacks
        - AT_TARGET / BUBBLING_PHASE: 调用 _event_callbacks

        与 Web addEventListener 行为一致：on() 注册的回调
        在目标阶段和冒泡阶段都会被调用。

        Args:
            event: 事件对象
        """
        event.current_target = self

        with theme_scope(self._resolved_theme):
            if event.event_phase == Event.CAPTURING_PHASE:
                callbacks = self._capture_callbacks.get(event.type)
            else:
                callbacks = self._event_callbacks.get(event.type)
            if callbacks:
                for cb in list(callbacks):
                    try:
                        cb(event)
                    except Exception as e:
                        logger.error("Error in event handler for %s: %s", type(self).__name__, e)

    #: 便捷事件回调注册表：(回调属性名, 事件类型)
    #: 所有便捷回调统一接收原生 ``Event``；业务回调（on_change 等）载荷由各组件定义。
    _CONVENIENCE_EVENT_HANDLERS = (
        ("on_click", EventType.MOUSE_CLICK),
        ("on_hover_enter", EventType.MOUSE_ENTER),
        ("on_hover_leave", EventType.MOUSE_LEAVE),
        ("on_key_down", EventType.KEY_DOWN),
        ("on_key_up", EventType.KEY_UP),
        ("on_modifiers_changed", EventType.MODIFIERS_CHANGED),
        ("on_focus", EventType.FOCUS_IN),
        ("on_blur", EventType.FOCUS_OUT),
        ("on_mouse_down", EventType.MOUSE_DOWN),
        ("on_mouse_up", EventType.MOUSE_UP),
        ("on_mouse_move", EventType.MOUSE_MOVE),
        ("on_mouse_wheel", EventType.MOUSE_WHEEL),
        ("on_double_click", EventType.MOUSE_DOUBLE_CLICK),
        ("on_context_menu", EventType.CONTEXT_MENU),
    )

    def _auto_register_convenience_callbacks(self):
        """把便捷事件回调接入事件系统。

        无论构造时回调是否为 None 都注册转发器：回调可在运行期赋值、替换或
        重置为 None（始终读取当前属性值）；禁用状态统一由 ``disabled`` 判定。
        """
        for attr, event_type in self._CONVENIENCE_EVENT_HANDLERS:
            self.on(event_type, self._make_convenience_handler(attr))

    def _is_interaction_blocked(self) -> bool:
        """便捷事件回调的交互拦截钩子（默认只看 ``disabled``）。

        加载态等临时阻塞可重写（如 ``Button.loading``），不改变 ``disabled`` 状态源。
        """
        return self._disabled

    def _make_convenience_handler(self, attr: str):
        def handler(event):
            if self._is_interaction_blocked():
                return
            callback = getattr(self, attr, None)
            if callback:
                callback(event)

        setattr(handler, "_is_convenience_handler", True)
        return handler

    def on(
        self,
        event_type: Union["EventType", Sequence["EventType"]],
        callback: Callable[[Event], None],
        capture: bool = False,
    ):
        """
        注册事件监听器（与 Web addEventListener 行为一致，支持同一事件多个监听器）

        默认注册的回调在目标阶段（AT_TARGET）和冒泡阶段（BUBBLING_PHASE）都会被调用。
        设置 capture=True 时，回调只在捕获阶段（CAPTURING_PHASE）被调用。

        同一组件对同一事件类型可以注册多个回调，按注册顺序依次触发，互不覆盖。

        Args:
            event_type: 事件类型，支持单个类型或类型序列
            callback: 回调函数，接收Event对象
            capture: 是否在捕获阶段触发（默认 False，与 Web addEventListener 一致）
                     调用 event.stop_propagation() 可阻止事件继续传播

        Example:
            # 目标+冒泡阶段（默认，与 Web addEventListener 一致）
            component.on(EventType.MOUSE_DOWN, self._on_click)

            # 捕获阶段
            component.on(EventType.MOUSE_DOWN, self._on_click_capture, capture=True)

            # 同一事件多个监听器（不会互相覆盖）
            component.on(EventType.MOUSE_DOWN, handler_a)
            component.on(EventType.MOUSE_DOWN, handler_b)
        """
        target = self._capture_callbacks if capture else self._event_callbacks
        if isinstance(event_type, Sequence):
            for et in event_type:
                target.setdefault(et, []).append(callback)
        else:
            target.setdefault(event_type, []).append(callback)

    def off(self, event_type: Union["EventType", Sequence["EventType"]], callback: Optional[Callable] = None, capture: bool = False):
        """
        移除事件监听器

        Args:
            event_type: 事件类型，支持单个类型或类型序列
            callback: 要移除的特定回调；None 时移除该事件类型的全部回调
            capture: 是否移除捕获阶段的监听器（默认 False）
        """
        target = self._capture_callbacks if capture else self._event_callbacks
        if isinstance(event_type, Sequence):
            for et in event_type:
                self._off_single(target, et, callback)
        else:
            self._off_single(target, event_type, callback)

    @staticmethod
    def _off_single(target: dict, event_type: "EventType", callback: Optional[Callable] = None):
        if callback is None:
            target.pop(event_type, None)
            return
        callbacks = target.get(event_type)
        if not callbacks:
            return
        try:
            callbacks.remove(callback)
        except ValueError:
            pass
        if not callbacks:
            target.pop(event_type, None)

    def find_component_at(self, x: float, y: float) -> Optional["Component"]:
        if not self.visible or self._inert or not self.contains_point(x, y):
            return None

        # 性能优化：避免每次 mousemove 都拼接 all_children 列表。
        # 大多数组件 virtual_children 为空，直接遍历 _children 即可。
        virtual = self.virtual_children
        if virtual:
            children = self._children + virtual
        else:
            children = self._children

        for child in reversed(children):
            child_x = x - child.offset_x
            child_y = y - child.offset_y
            result = child.find_component_at(child_x, child_y)
            if result:
                return result

        return self

    def contains_point(self, x: float, y: float) -> bool:
        """检查点是否在组件内（使用局部坐标系，支持浮点数坐标）"""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def get_absolute_position(self) -> Tuple[float, float]:
        """
        获取组件的绝对位置（相对于窗口客户区）

        Returns:
            (x, y) 绝对坐标（浮点数）
        """
        if not self._position_dirty:
            return (self.x, self.y)

        abs_x: float = self.offset_x
        abs_y: float = self.offset_y
        parent = self.parent
        while parent:
            abs_x += parent.offset_x
            abs_y += parent.offset_y
            parent = parent.parent

        self.x = abs_x
        self.y = abs_y
        self._position_dirty = False

        return (abs_x, abs_y)

    def update_absolute_position(self, force: bool = False):
        """
        强制更新绝对坐标缓存

        在布局完成后调用，确保所有组件的绝对坐标都是最新的。
        通常由Window或根容器在布局阶段结束后调用。

        性能优化：利用 _position_dirty 剪枝，跳过位置未变的整个子树。
        set_bounds_internal 在 offset 变化时标记 dirty，确保变更不会被跳过。
        若自身位置变化，强制标记子组件 dirty（子组件的绝对坐标依赖父坐标）。

        注意：滚动容器的偏移已在 set_bounds_internal 时烤进子组件的 offset，
        此处直接用 `parent.x + offset_x` 即可，无需额外的滚动偏移修正。

        Args:
            force: 强制遍历整个子树。布局后根节点调用时应传 True，因为布局过程中
                set_bounds_internal 的 dirty 标记时机无法覆盖所有情况（例如子组件
                offset 未变但其父组件位置变化的场景），强制遍历可确保整棵树的绝对
                坐标与最新布局一致。targeted 调用（如滚动）可保持 False 以利用剪枝。
        """
        if not force and not self._position_dirty:
            return  # 位置已正确，跳过整个子树

        old_x, old_y = self.x, self.y

        if self.parent:
            self.x = self.parent.x + self.offset_x
            self.y = self.parent.y + self.offset_y
        else:
            self.x = self.offset_x
            self.y = self.offset_y

        self._position_dirty = False

        # 若位置变化，强制子组件重算（set_bounds_internal 可能已将它们标记为非脏，
        # 但那是基于旧的父坐标）
        position_changed = (self.x != old_x or self.y != old_y)
        if position_changed:
            virtual = self.virtual_children
            for child in self._children:
                child._position_dirty = True
            if virtual:
                for child in virtual:
                    child._position_dirty = True

        # 递归到子组件（子组件通过自身的 _position_dirty 剪枝）
        virtual = self.virtual_children
        for child in self._children:
            child.update_absolute_position(force=force)
        if virtual:
            for child in virtual:
                child.update_absolute_position(force=force)

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        """
        ✅ 命中测试：检查鼠标是否在该组件范围内

        Args:
            window_mouse_x: 鼠标X坐标（相对于窗口客户区）
            window_mouse_y: 鼠标Y坐标（相对于窗口客户区）

        Returns:
            True 如果鼠标在组件范围内，否则 False
        """
        # 确保绝对坐标是最新的
        if self._position_dirty:
            self.get_absolute_position()

        return self.x <= window_mouse_x < self.x + self.width and self.y <= window_mouse_y < self.y + self.height

    def add_child(self, child: "Component"):
        """添加子组件。

        挂载传播：父组件已挂载时子组件立即挂载（与 remove_child 的自动
        unmount 对称），保证运行期动态新增子树（浮层重建、懒加载组件等）
        的 request_repaint/request_layout 不被 _is_mounted 守卫吞掉。
        """
        self._validate_child_owner(child)
        child.parent = self
        self._children.append(child)
        self._mount_child(child)

    def remove_child(self, child: "Component"):
        if child in self._children:
            if hasattr(child, "unmount") and getattr(child, "_is_mounted", False):
                child.unmount()
            self._children.remove(child)
            child.parent = None

    def detach_child(self, child: "Component"):
        """从子组件列表摘除但**不卸载**（跨树转移用）。

        用于把仍存活的子组件转移到新父组件，保留挂载状态、绑定与焦点：
        摘除后应尽快用 ``add_child`` / ``insert_child`` 挂到新父组件。
        销毁语义请用 ``remove_child``。

        单子组件包装器（Opacity / Transform / ClipRect 等）除 ``_children``
        外还持有 ``_child`` 引用，需同步清空，避免旧父组件继续绘制/布局已
        转移的子树。
        """
        if child in self._children:
            self._children.remove(child)
        if getattr(self, "_child", None) is child:
            # setattr 避免在基类上声明 _child 属性（子类已有各自的 Optional 标注）
            setattr(self, "_child", None)
        if child.parent is self:
            child.parent = None

    def clear_children(self):
        """
        清空所有子组件

        ✅ 会正确清理每个子组件的生命周期和 parent 引用
        """
        # 迭代快照：unmount 可能通过浮层宿主移除其他子组件（如 Select 清理下拉浮层）
        for child in list(self._children):
            # ✅ 如果子组件已挂载，先调用unmount生命周期
            if hasattr(child, "unmount") and getattr(child, "_is_mounted", False):
                child.unmount()
            # 清理parent引用
            child.parent = None
        self._children.clear()

    def insert_child(self, index: int, child: "Component"):
        """
        在指定位置插入子组件（支持负数索引）

        挂载传播：父组件已挂载时子组件立即挂载（同 add_child）。
        """
        self._validate_child_owner(child)
        child.parent = self
        self._children.insert(index, child)
        self._mount_child(child)

    def remove_child_at(self, index: int) -> "Component":
        """
        按索引移除子组件

        Args:
            index: 要移除的子组件的索引（支持负数索引）

        Returns:
            被移除的子组件
        """
        child = self._children[index]
        if hasattr(child, "unmount") and getattr(child, "_is_mounted", False):
            child.unmount()
        del self._children[index]
        child.parent = None
        return child

    def replace_child(self, old_child: "Component", new_child: "Component"):
        """
        替换子组件：用 new_child 替换 old_child

        旧组件若已挂载则卸载（unmount 为终态，勿复用）；父组件已挂载时
        新组件立即挂载（挂载传播，同 add_child）。
        """
        self._validate_child_owner(new_child)
        index = self._children.index(old_child)
        if hasattr(old_child, "unmount") and getattr(old_child, "_is_mounted", False):
            old_child.unmount()
        old_child.parent = None

        new_child.parent = self
        self._children[index] = new_child
        self._mount_child(new_child)

    def swap_children(self, i: int, j: int):
        """
        交换两个子组件的位置

        Args:
            i: 第一个子组件的索引（支持负数索引）
            j: 第二个子组件的索引（支持负数索引）
        """
        self._children[i], self._children[j] = self._children[j], self._children[i]


Component._wrap_own_properties()
