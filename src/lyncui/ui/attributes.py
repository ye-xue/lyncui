"""
声明式属性系统（reactive_attr）

把 AGENTS.md §11/§12 的"文档约定正确性"移进框架机制：组件只需声明属性，
构造器直接赋值即可，无需 super 前置字段初始化与手写 getter/setter 样板。

    class Tag(Component):
        text     = reactive_attr(default="", invalidates="layout")
        type     = reactive_attr(default=ComponentType.DEFAULT, invalidates="repaint",
                                 enum=ComponentType)
        closable = reactive_attr(default=False, invalidates="layout")

        def __init__(self, text="", type=..., closable=False, **kwargs):
            super().__init__(**kwargs)
            self.text = text
            self.type = type
            self.closable = closable       # 直接赋值；无需前置初始化

`ReactiveAttr.__set__` 顺序（与实现一致）：

1. **响应式检测**（``is_reactive``）：
   - 响应式 getter → 走 ``bind()`` 管道（订阅记录进 ``_reactive_bindings``，
     与 property 包装 setter 同一套语义：unmount 清理订阅保留 getter，
     mount 自动重建；运行时切换静态值自动解绑）；每次解析出的纯值再走
     ``_raw_setter``（下述 2–4 步）
   - 静态值 → 直接进入 ``_raw_setter``
2. **enum 转换**（``_raw_setter`` 内，``enum=`` 参数经 ``instance.convert_enum``）
   与 **值归一化**（``coerce=`` 参数，如颜色经 ``coerce_color`` 转 ``Color``）
3. **相等守卫**（转换后读 ``instance.__dict__``；未设置时跳过）→ 值未变则 no-op
4. **存储 + 失效通知**：存入 ``instance.__dict__[name]``，按 ``invalidates``
   调 ``request_layout()`` / ``request_repaint()``

惰性存储（未赋值读取返回 ``default``）消除了"setter 依赖的字段必须前置初始化"
陷阱。``Optional`` 属性用 ``default=None``：未赋值读取为 None，显式赋值 None
也会被记录（后续可切换为其他值）。

注意：``Component.__init_subclass__`` 的 ``_wrap_property_setter`` 只包装
property 对象，ReactiveAttr descriptor 天然跳过（有测试锁定该行为）；
响应式检测由 descriptor ``__set__`` 内部承担，复用 ``core/binding.py`` 机制。
"""

from typing import Any, Callable, Generic, Optional, Type, TypeVar, cast

from ..core import Color
from ..core.reactive import is_reactive
from ._color import ColorLike, coerce_color

T = TypeVar("T")

# 允许的失效类型
_INVALIDATES = ("layout", "repaint", None)


class ReactiveAttr(Generic[T]):
    """声明式属性 descriptor（由 ``reactive_attr()`` 创建，用户不直接实例化）"""

    def __init__(
        self,
        default: T,
        *,
        invalidates: Optional[str] = "repaint",
        enum: Optional[Type] = None,
        coerce: Optional[Callable[[Any], Any]] = None,
    ):
        if invalidates not in _INVALIDATES:
            raise ValueError(
                f"reactive_attr 的 invalidates 必须是 'layout' / 'repaint' / None，收到 {invalidates!r}"
            )
        self._default = default
        self._invalidates = invalidates
        self._enum = enum
        self._coerce = coerce
        self._name: Optional[str] = None

    def __set_name__(self, owner: Type, name: str) -> None:
        self._name = name

    # ---------------- 读取 ----------------

    def __get__(self, instance: Optional[Any], owner: Optional[Type] = None) -> T:
        if instance is None:
            return cast(T, self)
        data = instance.__dict__
        name = self._name
        if name in data:
            return cast(T, data[name])
        return self._default

    # ---------------- 写入 ----------------

    def __set__(self, instance: Any, value: Any) -> None:
        if is_reactive(value):
            self._bind(instance, value)
            return
        # 静态值：清理可能存在的旧绑定（运行时从响应式切换回静态值）
        bindings = getattr(instance, "_reactive_bindings", None)
        if bindings is not None:
            if (old := bindings.pop(self._name, None)) is not None:
                old.cleanup()
        detached = getattr(instance, "_detached_bindings", None)
        if detached is not None:
            detached.pop(self._name, None)
        self._raw_setter(instance, value)

    @staticmethod
    def _equal(old: Any, new: Any) -> bool:
        if old is new:
            return True
        try:
            return bool(old == new)
        except Exception:
            return False

    def _convert(self, instance: Any, value: Any) -> Any:
        if self._enum is not None:
            convert = getattr(instance, "convert_enum", None)
            if convert is not None:
                value = convert(value, self._enum)
        if self._coerce is not None:
            value = self._coerce(value)
        return value

    def _raw_setter(self, instance: Any, value: Any) -> None:
        """直接写入已解析的值（绑定 effect 经 binding.py 的 ``_raw_setter`` 协议调用）

        不做响应式判断、不解绑旧绑定：仅供 bind 管道写入解析后的静态值。
        """
        converted = self._convert(instance, value)
        data = instance.__dict__
        name = self._name
        if name is not None and name in data and self._equal(data[name], converted):
            return
        data[name] = converted
        self._invalidate(instance)

    def _invalidate(self, instance: Any) -> None:
        if self._invalidates == "layout":
            request = getattr(instance, "request_layout", None)
            if request is not None:
                request()
        elif self._invalidates == "repaint":
            request = getattr(instance, "request_repaint", None)
            if request is not None:
                request()

    def _bind(self, instance: Any, getter: Callable[[], Any]) -> None:
        """响应式绑定：与 ``_wrap_property_setter`` 同一套语义"""
        from .core import ReactiveBinding

        if not hasattr(instance, "_reactive_bindings"):
            raise RuntimeError(
                f"reactive_attr {self._name!r} 收到响应式 getter 时组件须已完成基类初始化"
                "（请在 super().__init__() 之后再赋值响应式值）"
            )
        bindings = instance._reactive_bindings
        name = self._name
        assert name is not None, "ReactiveAttr 未注册到类（__set_name__ 未调用）"
        if (old := bindings.pop(name, None)) is not None:
            old.cleanup()
        instance._detached_bindings.pop(name, None)

        from ..core.binding import bind

        cleanup = bind(instance, **{name: getter})
        bindings[name] = ReactiveBinding(cleanup=cleanup, getter=getter)


def reactive_attr(
    default: T = None,  # type: ignore[assignment]
    *,
    invalidates: Optional[str] = "repaint",
    enum: Optional[Type] = None,
    coerce: Optional[Callable[[Any], Any]] = None,
) -> T:
    """声明响应式属性（descriptor 工厂，返回值类型化为 T 以支持类属性注解）

    Args:
        default: 未赋值时的默认值（惰性存储）
        invalidates: 变更后的失效方式：``"layout"`` / ``"repaint"`` / ``None``
        enum: 可选枚举类型；赋值时经 ``instance.convert_enum(value, enum)`` 转换
        coerce: 可选值归一化函数；在 enum 转换之后执行（如颜色 ``coerce_color``）

    Returns:
        类型化为 ``T`` 的 descriptor（类属性注解成立；运行时是真 descriptor）

    使用示例：
        class Tag(Component):
            text = reactive_attr(default="", invalidates="layout")
            type = reactive_attr(default=ComponentType.DEFAULT, invalidates="repaint",
                                 enum=ComponentType)
            color = color_attr(default=None)
    """
    return cast(T, ReactiveAttr(default, invalidates=invalidates, enum=enum, coerce=coerce))


def color_attr(
    default: Optional[Color] = None,
    *,
    invalidates: Optional[str] = "repaint",
) -> Optional[Color]:
    """声明颜色属性：赋值时把 ``ColorLike``（Color / hex / rgb / 元组）归一化为 ``Color``。

    与 ``reactive_attr`` 共享相等守卫、失效通知与响应式绑定；非法颜色在赋值时
    抛 ``ValueError``，不会留到绘制期。
    """
    return reactive_attr(default=default, invalidates=invalidates, coerce=coerce_color)


__all__ = ["ColorLike", "ReactiveAttr", "color_attr", "reactive_attr"]
