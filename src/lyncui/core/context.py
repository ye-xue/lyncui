"""
SolidJS 风格 Context：跨层级依赖注入

核心特性：
1. create_context(default) → Context：上下文令牌；default 为找不到 Provider
   时的回退值（对齐 SolidJS createContext）。
2. Provider（ui/control_flow/provider.py）挂载时把 (context → value) 压入
   作用域链；子树内 use_context(context) 沿链查找**最近** Provider，
   未命中返回 default（嵌套 Provider 内层优先）。
3. 作用域链是显式的不变链表（ContextNode：values + parent），由
   ``context_scope(node)`` 在挂载遍历 / builder 执行期间设置 ambient 节点。
   查找基于「挂载遍历 + builder 执行期的作用域节点」而非 owner 链——
   本框架的 owner 树不镜像组件树（§1/§4），因此必须显式维护作用域链。
4. 调用契约（对齐 Solid 习惯用法）：use_context 在 **setup 阶段**调用
   （类组件 on_mount 内 / 控制流 builder 内），返回值
   一次性捕获。细粒度响应由值内的 Signal/store 承担：
   推荐 Provider(value=store_proxy) 或 value 为含 getter 的容器，
   消费侧把读取放进 create_memo / 组件属性绑定。
5. 晚到重建支持：组件挂载时捕获当时的节点（``Component._context_node``），
   控制流组件在 mount 之后由信号触发的 builder 重建经
   ``Component._run_builder`` 恢复该节点，保证读到正确的 context。

使用示例：
    ThemeContext = create_context("light")

    # 提供（子树内可读）
    Provider(
        context=ThemeContext,
        value="dark",
        child=lambda: Layout(),
    )

    # 消费（on_mount / builder 内）
    theme = use_context(ThemeContext)   # -> "dark"

注意：
- use_context 只能在 setup 阶段调用；在 render/paint 或普通事件回调中调用
  时作用域已退出，返回 default（显式契约，不做 owner 链回退猜测）。
- 与 reactive.py 一致，仅限主线程使用。
"""

from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional


class Context:
    """上下文令牌（由 :func:`create_context` 创建，不直接实例化）"""

    _next_id: int = 0

    def __init__(self, default: Any = None, name: Optional[str] = None):
        Context._next_id += 1
        self._id = Context._next_id
        self._default = default
        self._name = name

    @property
    def default(self) -> Any:
        """未命中 Provider 时的回退值"""
        return self._default

    @property
    def name(self) -> str:
        return self._name if self._name is not None else f"Context#{self._id}"

    def __repr__(self) -> str:
        return f"Context({self.name})"


class ContextNode:
    """作用域链节点：{context: value} + 父节点（不可变链表，Provider 派生）

    组件挂载时捕获当前节点（``Component._context_node``），
    子树 lookup 沿 parent 链向上查找。
    """

    __slots__ = ("values", "parent")

    def __init__(self, values: Dict[Context, Any], parent: Optional["ContextNode"]):
        self.values = values
        self.parent = parent

    def __repr__(self) -> str:
        return f"ContextNode({list(self.values)}, parent={'...' if self.parent else None})"


# 当前 ambient 作用域节点（挂载遍历 / builder 执行期间设置）
_current_context_node: Optional[ContextNode] = None


def current_context_node() -> Optional[ContextNode]:
    """当前作用域节点（组件 mount 时捕获，框架内部用）"""
    return _current_context_node


@contextmanager
def context_scope(node: Optional[ContextNode]) -> Iterator[None]:
    """在指定作用域节点下执行代码（框架内部用：挂载遍历 / builder 调用）"""
    global _current_context_node
    prev = _current_context_node
    _current_context_node = node
    try:
        yield
    finally:
        _current_context_node = prev


def create_context(default: Any = None, *, name: Optional[str] = None) -> Context:
    """创建上下文令牌 - SolidJS 风格

    使用示例：
        ThemeContext = create_context("light")

        # Provider 内提供值
        Provider(context=ThemeContext, value="dark", child=lambda: ...)

        # 子树内消费（setup 阶段）
        theme = use_context(ThemeContext)

    Args:
        default: 未命中任何 Provider 时的回退值
        name: 调试用名称（可选，默认 "Context#N"）

    Returns:
        Context 令牌
    """
    return Context(default, name)


def provide_context(context: Context, value: Any, parent: Optional[ContextNode]) -> ContextNode:
    """派生作用域节点（Provider 调用，框架内部 API）

    基于 parent（通常是 Provider 组件挂载时捕获的 ``_context_node``）
    创建包含 (context → value) 的新节点。
    """
    if not isinstance(context, Context):
        raise TypeError(
            f"provide_context 的 context 必须是 create_context 的返回值，收到 {type(context).__name__}"
        )
    return ContextNode({context: value}, parent)


def use_context(context: Context) -> Any:
    """读取上下文值 - SolidJS 风格

    沿当前作用域链查找最近的 Provider 注入值；未命中返回 context.default。

    使用时机（setup 阶段）：
    - 类组件 on_mount 内
    - 控制流 builder 内（Show / For / Switch / Provider 等）
    - 其他组件挂载期间调用的 builder

    细粒度响应：把 Signal/store 放入 value，消费侧在 create_memo /
    属性绑定中读取（use_context 本身返回的是读取瞬间的值）。

    使用示例：
        theme = use_context(ThemeContext)
        Text(text=create_memo(lambda: f"主题: {theme['current']()}"))

    Args:
        context: create_context 创建的令牌

    Returns:
        最近 Provider 注入的值，或 context.default

    Raises:
        TypeError: context 不是 Context 令牌
    """
    if not isinstance(context, Context):
        raise TypeError(
            f"use_context 的参数必须是 create_context 的返回值，收到 {type(context).__name__}。"
            f"（若使用 Context.Provider 形态，请直接传令牌对象而非组件）"
        )
    node = _current_context_node
    while node is not None:
        if context in node.values:
            return node.values[context]
        node = node.parent
    return context.default


__all__ = [
    "Context",
    "ContextNode",
    "create_context",
    "use_context",
    # 框架内部 API（Provider / 组件基类使用）
    "context_scope",
    "current_context_node",
    "provide_context",
]
