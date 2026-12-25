"""
SolidJS 风格的响应式数据系统

核心特性：
1. create_signal - 返回 (getter, setter) 元组，setter 附带 .update(updater) 方法
2. create_memo - 自动追踪依赖的计算属性
3. create_effect - 副作用管理，支持嵌套 owner 树（detached 模式可脱离外层 owner，由调用方自行管理生命周期）
4. 细粒度更新 - 每个订阅独立，无需虚拟 DOM
5. 依赖追踪 - 读取时自动建立依赖关系
6. 批量更新 - batch 上下文管理器
7. 反馈循环防护 - effect 执行期间的写入延迟到当前通知结束统一处理
8. on - 指定依赖的监听包装器（收窄依赖 + 新旧值 + defer 惰性）

设计原则：
- 通过函数调用访问值（而非 .value 属性）
- 读取时自动追踪依赖
- 变化时只通知相关订阅者
- 单个 effect 异常不影响其他 effect（记录日志后继续）
- 主线程独占：写路径与读路径同样校验主线程

使用示例：
    # 创建信号
    count, set_count = create_signal(0)

    # 读取值（在 Memo/Effect 中会自动追踪）
    print(count())  # 0

    # 设置值（直接赋值，可调用值也能正常存入）
    set_count(10)
    print(count())  # 10

    # 使用 updater 函数更新（显式 .update 方法，避免与可调用值歧义）
    set_count.update(lambda c: c + 1)
    print(count())  # 11

    # 计算属性（自动追踪 count）
    double = create_memo(lambda: count() * 2)
    print(double())  # 22

    # 副作用（自动追踪依赖）
    cleanup = create_effect(lambda: print(f"Count: {count()}"))
"""

import threading
from contextlib import contextmanager
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    Iterable,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
    TypeVar,
    Union,
    cast,
)

from .logger import logger

T = TypeVar("T")

# 响应式系统依赖模块级全局状态（_current_owner / _batch_depth / _batched_signals /
# _notifying），仅限主线程使用——后台线程读取 signal getter 会污染 _current_owner
# 导致依赖追踪错乱，写路径同理。模块加载时记录主线程，运行时断言把隐性约束变显性。
_main_thread = threading.current_thread()


# 全局依赖追踪上下文
_current_owner: Optional["Owner"] = None

# 批量更新控制
_batch_depth: int = 0
_batched_signals: Set["SignalNode"] = set()

# 通知状态控制：effect 执行期间触发的 signal 写入延迟到当前通知结束统一处理，
# 避免同步递归通知导致栈溢出或兄弟 effect 重复执行（SolidJS 的 "write during update" 处理）。
_notifying: bool = False

# effect 执行深度：首次执行（不经通知循环）期间的写入同样必须延迟入队，
# 否则会同步重入当前 effect（store 写入经 batch 退出触发排空的路径）。
_execution_depth: int = 0

# 排空重入守卫：排空期间不得再次进入排空循环（否则迭代计数被重置、反馈循环防护失效）。
_draining: bool = False

# 反馈循环防护：effect 写入信号→触发通知→effect 再次执行→再写入... 的最大迭代次数。
# 超过此值时抛出 RuntimeError，避免无限循环耗尽资源。
_MAX_UPDATE_ITERATIONS: int = 100


@contextmanager
def batch():
    """
    批量更新上下文管理器

    在 with 块中多次修改 signal，只会在退出时统一通知所有订阅者。
    避免中间状态导致的不必要重复计算和副作用执行。

    使用示例：
        count, set_count = create_signal(0)
        name, set_name = create_signal("")

        with batch():
            set_count(1)
            set_name("hello")
        # 退出时统一通知，effect 只执行一次
    """
    global _batch_depth
    _batch_depth += 1
    try:
        yield
    finally:
        _batch_depth -= 1
        # 通知期 / effect 执行期内的写入已入队，由外层通知循环统一排空；
        # 此处立即排空会重入正在执行的 effect 并绕过反馈循环计数。
        if _batch_depth == 0 and not _notifying and _execution_depth == 0:
            _drain_pending()


def _collect_effects(owners: Iterable["Owner"], visited: Optional[Set["Owner"]] = None) -> List["EffectNode"]:
    """递归收集所有受影响的 EffectNode（包括通过 MemoNode 间接依赖的）"""
    if visited is None:
        visited = set()
    effects: List["EffectNode"] = []
    for owner in owners:
        if owner in visited:
            continue
        visited.add(owner)
        if isinstance(owner, EffectNode):
            effects.append(owner)
        elif isinstance(owner, MemoNode):
            effects.extend(_collect_effects(owner._owned.keys(), visited))
    return effects


def _route_error(owner: "Owner", exc: BaseException) -> bool:
    """沿 owner 链把异常路由到最近的 error_handler；命中返回 True

    ErrorBoundary 场景：子树 effect 抛错 → 边界切换 fallback。
    未命中时调用方回退到日志（绝不静默吞异常）。
    """
    node: Optional["Owner"] = owner
    while node is not None:
        handler = getattr(node, "error_handler", None)
        if handler is not None:
            try:
                handler(exc)
            except Exception as e:
                logger.error("Error in error handler: %s", e)
                return False
            return True
        node = node._parent
    return False


def _safe_execute(effect: "EffectNode") -> None:
    """执行单个 effect，捕获异常并记录日志，避免单个 effect 失败中断整批通知。

    异常优先沿 owner 链路由到 error_handler（ErrorBoundary）；未命中时记录日志。
    注意：effect 内部的依赖回滚逻辑（EffectNode.execute 的 except 分支）仍会执行，
    此处的捕获仅用于阻止异常向上传播中断同一批次的其他 effect。
    """
    try:
        effect.execute()
    except Exception as e:
        if _route_error(effect, e):
            return
        logger.error("Error executing effect: %s", e)


def _execute_affected(owners: Iterable["Owner"]) -> None:
    """统一通知执行路径：标记 memo 脏 → 收集 → 执行受影响 effects。

    批量排空与单信号立即通知共用本函数（通知语义唯一实现）。
    快路径：全部订阅者均为 EffectNode（无 MemoNode 中间层）时直接执行，
    跳过 _collect_effects 的递归收集与 set 分配（动画等高频场景）。
    """
    owner_list = list(owners)
    has_memo = False
    for owner in owner_list:
        if isinstance(owner, MemoNode):
            has_memo = True
            break

    if not has_memo:
        for owner in owner_list:
            if isinstance(owner, EffectNode):
                _safe_execute(owner)
        return

    # 第一阶段：标记所有 MemoNode 为脏（递归传播）
    for owner in owner_list:
        if isinstance(owner, MemoNode):
            owner.mark_dirty()
    # 第二阶段：递归收集并执行所有受影响的 EffectNode（含 memo 间接依赖）
    for effect in _collect_effects(set(owner_list)):
        _safe_execute(effect)


def _drain_pending() -> None:
    """处理所有待处理的信号变更，循环直到稳定。

    effect 执行期间产生的新的 signal 写入会被延迟（_notifying=True 时写入入队），
    在当前批次处理完成后继续处理。通过迭代计数器防止反馈循环导致无限循环。
    """
    global _notifying, _draining

    if _draining or not _batched_signals:
        return

    prev_notifying = _notifying
    _notifying = True
    _draining = True
    iterations = 0
    try:
        while _batched_signals:
            iterations += 1
            if iterations > _MAX_UPDATE_ITERATIONS:
                raise RuntimeError(
                    f"检测到响应式反馈循环：effect 执行期间持续写入信号，"
                    f"迭代次数超过 {_MAX_UPDATE_ITERATIONS}。请检查 effect 是否在自身"
                    f"或循环依赖的信号上写入。可使用 untrack 包裹读取，或调整写入时机"
                    f"（如延迟到 effect 外部、使用 batch 等）。"
                )

            # 取出当前批次的信号（清空后，执行期间产生的新写入会重新入队，下一轮处理）
            signals_to_process = list(_batched_signals)
            _batched_signals.clear()

            # 收集所有受影响的 owner（去重，保留插入序以保证执行顺序稳定）
            all_owners: Dict[Owner, None] = {}
            for signal in signals_to_process:
                for owner in signal._owned:
                    all_owners[owner] = None

            _execute_affected(all_owners)
    except BaseException:
        # 反馈循环等异常中断排空：清空待处理队列。否则残留信号会在后续任意
        # 无关写入时被排空并再次触发同一异常（毒化态，无法恢复）。
        _batched_signals.clear()
        raise
    finally:
        _draining = False
        _notifying = prev_notifying


class Owner:
    """
    所有者上下文 - 用于追踪依赖关系与生命周期

    SolidJS 风格：每个 Memo/Effect 都是一个 Owner
    当读取 Signal 时，会自动将当前 Owner 添加到 Signal 的订阅者列表

    Owner 树：在自身执行上下文中创建的子 Effect/Memo 会注册为 child，
    父级重新执行或 dispose 时级联清理子级，避免僵尸订阅与内存泄漏。

    注意：响应式系统依赖全局状态（_current_owner 等），仅限主线程使用，
    多线程操作可能导致依赖追踪错乱。
    """

    def __init__(self):
        self._sources: Set[Union["SignalNode", "MemoNode"]] = set()  # 我依赖的 signals/memo
        self._owned: Dict["Owner", None] = {}  # 依赖我的 owners（插入序，保证执行顺序稳定）
        self._children: List["Owner"] = []  # 在自身上下文中创建的子 owners
        self._parent: Optional["Owner"] = None
        self._disposed = False
        # on_cleanup 注册的清理函数（effect 重跑前 / dispose 时执行）
        self._cleanups: List[Callable[[], None]] = []
        # 错误路由：子树内 effect 异常时沿 owner 链查找最近 handler（ErrorBoundary）
        self.error_handler: Optional[Callable[[BaseException], Any]] = None

    def on_cleanup(self, fn: Callable[[], None]) -> None:
        """注册清理函数到当前 owner（effect 重跑前 / owner dispose 时执行）

        用户 API 为模块级 :func:`on_cleanup`，此方法供 owner 实现内部调用。
        """
        if not callable(fn):
            raise TypeError(f"on_cleanup 需要可调用对象，收到 {type(fn).__name__}")
        self._cleanups.append(fn)

    def _run_cleanups(self) -> None:
        """执行并清空已注册的清理函数（单次失败不中断其余清理）"""
        cleanups = self._cleanups
        self._cleanups = []
        for fn in cleanups:
            try:
                fn()
            except Exception as e:
                logger.error("Error in cleanup: %s", e)

    def add_source(self, source: "Union[SignalNode, MemoNode]"):
        """添加依赖源"""
        self._sources.add(source)
        source._add_owned(self)

    def remove_source(self, source: "Union[SignalNode, MemoNode]"):
        """移除依赖源"""
        self._sources.discard(source)
        source._remove_owned(self)

    def clear_sources(self):
        """清除所有依赖源"""
        for source in self._sources:
            source._remove_owned(self)
        self._sources.clear()

    def _track(self, fn: Callable[[], T]) -> T:
        """在自身 owner 上下文中执行 fn 并重建依赖。

        清空旧依赖 → 切换 ``_current_owner`` 执行（读取时经 ``add_source``
        重新注册）→ 失败时恢复旧依赖并原样抛错。
        """
        global _current_owner

        old_sources = self._sources.copy()
        self.clear_sources()

        prev_owner = _current_owner
        _current_owner = self
        try:
            return fn()
        except Exception:
            self.clear_sources()
            for source in old_sources:
                source._add_owned(self)
            self._sources = old_sources
            raise
        finally:
            _current_owner = prev_owner

    def _add_owned(self, owner: "Owner"):
        """添加订阅者"""
        self._owned[owner] = None

    def _remove_owned(self, owner: "Owner"):
        """移除订阅者"""
        self._owned.pop(owner, None)

    def add_child(self, child: "Owner"):
        """注册子 owner（在自身执行上下文中创建的 Effect/Memo）

        子 owner 的生命周期绑定到父级：父级重新执行前会先 dispose 旧子级，
        父级自身 dispose 时级联清理所有子级。
        """
        self._children.append(child)
        child._parent = self

    def dispose(self):
        """销毁此 owner：级联清理子 owners、执行子类清理钩子、解除依赖。

        幂等：重复调用安全。由 create_effect/create_memo 返回的 cleanup 触发，
        或被父 owner 级联调用。
        """
        if self._disposed:
            return
        self._disposed = True
        # 级联清理子 owners（先于自身依赖解除，确保子级 cleanup 能访问到父级状态）
        self._dispose_children()
        # on_cleanup 注册的清理函数
        self._run_cleanups()
        # 子类清理钩子（如 EffectNode 执行 cleanup_fn）
        self._on_dispose()
        # 解除自身依赖
        self.clear_sources()
        self._parent = None

    def _dispose_children(self):
        """级联清理所有子 owners"""
        for child in list(self._children):
            child.dispose()
        self._children.clear()

    def _on_dispose(self):
        """子类覆盖：额外的清理逻辑（如执行 cleanup_fn）"""
        pass


class SignalNode(Generic[T]):
    """
    信号节点 - SolidJS 风格的信号内部实现

    不直接暴露给用户，用户通过 getter/setter 访问
    """

    def __init__(self, initial_value: T):
        self._value = initial_value
        self._owned: Dict[Owner, None] = {}  # 订阅此信号的 owners（插入序）

    def get_value(self) -> T:
        """获取值（在 Owner 上下文中调用时会建立依赖）"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if _current_owner is not None:
            _current_owner.add_source(self)
        return self._value

    def set_value(self, new_value: T):
        """设置值并通知所有订阅者"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        # is 短路：同一对象直接跳过（覆盖 numpy 等重载 __eq__ 的类型，以及避免对
        # 不可哈希/重载 __eq__ 的值触发异常）。注意：对可变容器的就地修改无法感知，
        # 需替换为新对象或显式调用 setter。
        if self._value is new_value:
            return
        try:
            if self._value == new_value:
                return
        except Exception:
            # __eq__ 抛错（如 numpy 数组逐元素比较返回数组、无法取 bool）按"已变更"处理
            pass
        self._value = new_value
        self._notify()

    def _add_owned(self, owner: Owner):
        """添加订阅者"""
        self._owned[owner] = None

    def _remove_owned(self, owner: Owner):
        """移除订阅者"""
        self._owned.pop(owner, None)

    def _notify(self):
        """通知所有订阅者"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        # 批量中、effect 通知期间或 effect 执行期间：延迟到当前批/通知结束统一处理，
        # 避免同步递归通知导致栈溢出或兄弟 effect 重复执行
        if _batch_depth > 0 or _notifying or _execution_depth > 0:
            _batched_signals.add(self)
            return

        self._notify_immediate()
        # 处理执行期间累积的新写入（反馈循环由 _drain_pending 内部计数器防护）
        if _batched_signals:
            _drain_pending()

    def _notify_immediate(self):
        """立即通知所有订阅者（单信号路径）"""
        global _notifying

        # 插入序拷贝，避免迭代期间被修改
        all_owners = list(self._owned.keys())

        prev_notifying = _notifying
        _notifying = True
        try:
            _execute_affected(all_owners)
        finally:
            _notifying = prev_notifying


def create_signal(initial_value: T) -> Tuple[Callable[[], T], Callable[[T], None]]:
    """
    创建信号 - SolidJS 风格

    返回 (getter, setter) 元组：
    - getter: 无参函数，返回值。在 Memo/Effect 中调用时自动追踪依赖
    - setter: 单参函数，设置新值并触发更新。附带 .update(updater) 方法用于
      基于旧值更新。setter 直接接受任意值（包括可调用值），不再用 callable()
      推断——避免存储回调/函数对象时被误当作 updater 调用。

    使用示例：
        count, set_count = create_signal(0)

        # 读取
        print(count())  # 0

        # 设置（直接赋值，可调用值也能正常存入）
        set_count(10)
        print(count())  # 10

        # 使用 updater 函数更新（显式 .update，避免与可调用值歧义）
        set_count.update(lambda c: c + 1)
        print(count())  # 11

        # 在 Memo 中使用（自动追踪）
        double = create_memo(lambda: count() * 2)

    Args:
        initial_value: 初始值

    Returns:
        (getter, setter) 元组，setter 附带 .update(updater) 方法
    """
    node = SignalNode(initial_value)

    def getter() -> T:
        return node.get_value()

    # ✅ 添加标识，方便识别这是 Signal getter
    getter._is_reactive_getter = True  # type: ignore[attr-defined]
    # 诊断用私有元数据（测试/泄漏排查可观察订阅者数量）
    getter._signal_node = node  # type: ignore[attr-defined]

    def setter(new_value: T):
        node.set_value(new_value)

    def update(updater: Callable[[T], T]):
        """使用 updater 函数基于当前值更新

        显式 API，避免 setter 用 callable() 推断时与可调用值（回调、函数对象）混淆。

        使用示例：
            count, set_count = create_signal(0)
            set_count.update(lambda c: c + 1)  # 0 → 1
        """
        node.set_value(updater(node.get_value()))

    # ✅ 附挂 .update 方法到 setter，保持 (getter, setter) 元组接口不变
    setter.update = update  # type: ignore[attr-defined]

    return getter, setter


class MemoNode(Owner, Generic[T]):
    """
    计算属性节点 - SolidJS 风格

    特性：
    1. 懒加载 - 只在首次访问或依赖变化时计算
    2. 自动依赖追踪 - 读取信号时自动建立依赖
    3. 缓存结果 - 避免重复计算
    4. 细粒度更新 - 只通知依赖此 memo 的 effects
    5. Owner 树 - 计算过程中创建的子 Effect/Memo 绑定到本节点生命周期

    使用示例：
        count, _ = create_signal(0)
        double = create_memo(lambda: count() * 2)

        count_setter(5)
        print(double())  # 10，自动重新计算
    """

    def __init__(self, compute_fn: Callable[[], T]):
        super().__init__()
        self._compute_fn = compute_fn
        self._value: Optional[T] = None
        self._dirty = True
        self._computing = False
        # 注册到外层 owner（如果在 owner 上下文中创建）
        if _current_owner is not None:
            _current_owner.add_child(self)

    def get_value(self) -> T:
        """获取值（在 Owner 上下文中调用时会建立依赖）"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if self._disposed:
            # 已销毁的 memo 不再更新依赖：静默返回缓存值会表现为"永久冻结"，
            # 显式报错让调用方改用新 owner 重建（见 ADR 0001）
            raise RuntimeError(
                "Memo 已随其 owner 销毁，不能继续读取。请在有效 owner 作用域内"
                "重建 memo，或把 memo 创建在更长生命周期（如 create_root）中"
            )
        if _current_owner is not None:
            _current_owner.add_source(self)

        if self._dirty:
            self._recompute()
        return self._value  # type: ignore[return-value]

    def _recompute(self):
        """重新计算值，并建立依赖关系"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if self._computing:
            raise RuntimeError(
                "检测到循环依赖：Memo 在计算过程中再次访问自身。请检查 memo 之间是否存在循环引用。"
            )

        self._computing = True

        # 重新计算前，清理上一轮创建的子 owners（SolidJS 行为：子级在父重算时销毁重建）
        self._dispose_children()
        # 执行上一轮 on_cleanup 注册的清理函数
        self._run_cleanups()

        try:
            self._value = self._track(self._compute_fn)
        finally:
            self._computing = False

        self._dirty = False

    def mark_dirty(self):
        """标记为脏，下次访问时重新计算"""
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if not self._dirty:
            self._dirty = True
            # 递归标记所有依赖此 MemoNode 的 MemoNode 为脏
            all_owners = list(self._owned.keys())
            for owner in all_owners:
                if isinstance(owner, MemoNode):
                    owner.mark_dirty()


def create_memo(compute_fn: Callable[[], T]) -> Callable[[], T]:
    """
    创建计算属性 - SolidJS 风格

    返回一个 getter 函数，调用时自动追踪依赖并缓存结果。

    使用示例：
        count, set_count = create_signal(0)
        double = create_memo(lambda: count() * 2)

        print(double())  # 0
        set_count(5)
        print(double())  # 10，自动重新计算

    Args:
        compute_fn: 计算函数，无参数，返回值

    Returns:
        getter 函数，无参数，返回计算结果
    """
    node = MemoNode(compute_fn)

    def getter() -> T:
        return node.get_value()

    # ✅ 添加标识，方便识别这是 Memo getter
    getter._is_reactive_getter = True  # type: ignore[attr-defined]
    # 私有元数据：绑定层据此识别 memo 并在 owner 销毁后按 compute_fn 重建
    # （remount 语义，见 ADR 0001）。不改变 getter 的可调用公开接口。
    getter._memo_node = node  # type: ignore[attr-defined]
    getter._memo_compute_fn = compute_fn  # type: ignore[attr-defined]

    return getter


def revive_memo_getter(getter: Callable[[], Any]) -> Callable[[], Any]:
    """返回可用的 memo getter：已 dispose 时按 compute_fn 重建

    用于组件 remount 重建属性绑定（ADR 0001 方案 B）。非 memo getter、
    仍然存活的 memo、或无法重建的 getter 原样返回；已 dispose 却缺少
    compute_fn 时抛 RuntimeError（不静默冻结）。
    """
    node = getattr(getter, "_memo_node", None)
    if node is None or not node._disposed:
        return getter
    compute_fn = getattr(getter, "_memo_compute_fn", None)
    if compute_fn is None:
        raise RuntimeError(
            "属性绑定的 memo 已销毁且缺少 compute_fn，无法在 remount 时重建。"
            "请检查 memo 的创建方式"
        )
    # 在调用方当前 owner 上下文中创建（Component.mount 会在新 lifecycle owner
    # 作用域内调用），使重建后的 memo 继续随组件生命周期清理。
    return create_memo(compute_fn)


class EffectNode(Owner):
    """
    副作用节点 - SolidJS 风格

    特性：
    1. 自动追踪依赖的信号
    2. 依赖变化时重新执行
    3. 返回清理函数
    4. Owner 树 - effect 执行过程中创建的子 Effect/Memo 绑定到本节点生命周期，
       重新执行或 dispose 时级联清理

    使用示例：
        count, set_count = create_signal(0)

        cleanup = create_effect(lambda: print(f"Count changed to: {count()}"))

        set_count(1)  # 自动打印 "Count changed to: 1"
        cleanup()  # 停止监听
    """

    def __init__(self, fn: Callable[[], Optional[Callable[[], None]]]):
        super().__init__()
        self._fn = fn
        self._cleanup_fn: Optional[Callable[[], None]] = None
        # 注册到外层 owner（如果在 owner 上下文中创建）
        if _current_owner is not None:
            _current_owner.add_child(self)
        # 立即执行一次
        self.execute()

    def _on_dispose(self):
        """销毁时执行清理函数"""
        if self._cleanup_fn:
            try:
                self._cleanup_fn()
            except Exception as e:
                logger.error("Error in effect cleanup: %s", e)
            self._cleanup_fn = None

    def execute(self):
        """执行副作用函数"""
        global _execution_depth

        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"

        if self._disposed:
            # 已销毁的 effect 不得再执行：通知时遍历的是订阅者快照，排在后面的
            # effect 可能已被先执行的 effect 级联清理，重跑会导致订阅复活
            return

        # 重新执行前，清理上一轮创建的子 owners（SolidJS 行为：父 effect 重跑时
        # 子 effect 销毁重建，避免僵尸订阅与内存泄漏）
        self._dispose_children()

        # 执行清理函数（如果有）
        if self._cleanup_fn:
            try:
                self._cleanup_fn()
            except Exception as e:
                logger.error("Error in effect cleanup: %s", e)
            self._cleanup_fn = None

        # 执行上一轮 on_cleanup 注册的清理函数
        self._run_cleanups()

        _execution_depth += 1
        try:
            result = self._track(self._fn)
        finally:
            _execution_depth -= 1
        if callable(result):
            self._cleanup_fn = result

        # 顶层执行（create_effect 首跑）期间的写入已入队：结束后统一排空，
        # 避免在 effect 自身执行中途同步重入
        if _execution_depth == 0 and not _notifying and _batch_depth == 0 and _batched_signals:
            _drain_pending()


def create_effect(fn: Callable[[], None], *, detached: bool = False) -> Callable[[], None]:
    """
    创建副作用 - SolidJS 风格

    立即执行一次，并在依赖变化时重新执行。

    使用示例：
        count, set_count = create_signal(0)

        cleanup = create_effect(lambda: print(f"Count: {count()}"))

        set_count(1)  # 自动打印 "Count: 1"
        cleanup()  # 停止监听

    Args:
        fn: 副作用函数，无参数。可以返回一个清理函数。
        detached: 是否脱离外层 owner 树。默认 False 时遵循 SolidJS 嵌套语义：
            在 effect/memo 执行期间创建的 effect 会注册为其 child，
            外层重跑或 dispose 时级联清理。detached=True 时不注册为外层
            owner 的 child——生命周期完全由返回的清理函数控制，不会被外层
            effect 重跑时的 ``_dispose_children()`` 误杀。框架内部入口
            （bind 的属性绑定、组件 on_mount 的生命周期 effect、控制流组件
            的订阅）必须使用 detached=True：组件自有 effect 的所有权归
            组件自身，而非瞬态响应式上下文。

    Returns:
        清理函数，调用后停止监听（并级联清理在此 effect 内创建的子 Effect/Memo）
    """
    global _current_owner
    if detached:
        saved_owner = _current_owner
        _current_owner = None
        try:
            node = EffectNode(fn)
        finally:
            _current_owner = saved_owner
    else:
        node = EffectNode(fn)

    def cleanup():
        # dispose：级联清理子 owners + 执行 cleanup_fn + 解除依赖
        node.dispose()

    return cleanup


def untrack(fn: Callable[[], T]) -> T:
    """
    在读取 Signal/Memo 时不建立依赖追踪

    用于在 effect 或 memo 中读取响应式值但不建立依赖关系。

    使用示例：
        count, set_count = create_signal(0)

        def log_count():
            # tracked：count 变化会触发此 effect
            tracked_value = count()
            # untracked：读取 count 但不建立依赖
            untracked_value = untrack(count)
            logger.debug(f"tracked={tracked_value}, untracked={untracked_value}")

        create_effect(log_count)

    Args:
        fn: 要执行的函数（通常是无参 getter，如 count）

    Returns:
        函数的返回值
    """
    global _current_owner
    saved_owner = _current_owner
    _current_owner = None
    try:
        return fn()
    finally:
        _current_owner = saved_owner


def create_root(fn: Callable[[], T]) -> Callable[[], None]:
    """
    在独立 owner 下执行 fn，返回 disposer - SolidJS 风格

    用于脱离组件树的生命周期入口（全局订阅、后台数据监听等）：
    fn 内部创建的 effect / memo / on_cleanup 全部归属新建的 root owner，
    调用返回的 disposer 时级联清理。

    使用示例：
        dispose = create_root(lambda: create_effect(lambda: print(count())))
        dispose()  # 停止监听并清理 root 内创建的所有子级

    Args:
        fn: 无参函数，在独立 owner 上下文中执行

    Returns:
        disposer：调用后级联清理 root 内创建的所有子 owners 与 on_cleanup
    """
    owner = Owner()
    global _current_owner
    prev_owner = _current_owner
    _current_owner = owner
    try:
        fn()
    finally:
        _current_owner = prev_owner
    return owner.dispose


def on_cleanup(fn: Callable[[], None]) -> None:
    """
    注册清理函数到当前 owner - SolidJS 风格

    在 create_effect / create_memo / create_root / 组件 on_mount 上下文中可用：
    - effect：重跑前与 dispose 时执行
    - memo：重算前与 dispose 时执行
    - create_root：dispose 时执行
    - 组件 on_mount：组件卸载时执行

    无 current owner 时 raise RuntimeError（显式失败优于静默泄漏）。

    使用示例：
        create_effect(lambda: on_cleanup(lambda: print("cleanup")))

    Args:
        fn: 无参清理函数
    """
    if _current_owner is None:
        raise RuntimeError(
            "on_cleanup 必须在 owner 上下文内调用（create_effect / create_memo / "
            "create_root / 组件 on_mount）"
        )
    _current_owner.on_cleanup(fn)


@contextmanager
def owner_scope(owner: "Owner"):
    """在指定 Owner 上下文中执行代码（框架内部用：组件 on_mount 生命周期等）

    on_cleanup 注册到该 owner；owner 内创建的 effect/memo 归属语义与外层一致。
    """
    global _current_owner
    prev_owner = _current_owner
    _current_owner = owner
    try:
        yield
    finally:
        _current_owner = prev_owner


def create_owner() -> "Owner":
    """创建一个独立 Owner（供组件等宿主绑定生命周期清理，配合 owner_scope 使用）"""
    return Owner()


# on() 包装器的哨兵：区分"尚未运行过"（prev 值未知）与"上次值恰为 None"
_UNSET = object()


def on(
    deps: Union[Callable[[], T], Sequence[Callable[[], Any]]],
    fn: Callable[[Any, Any, Any], Any],
    *,
    defer: bool = False,
) -> Callable[[], Any]:
    """
    指定依赖的监听包装器 - SolidJS 风格

    返回一个包装函数，传给 create_effect / create_memo 使用。

    使用示例：
        count, set_count = create_signal(0)

        # 即时：首次执行一次，之后每次变化触发
        cleanup = create_effect(
            on(count, lambda v, prev, _: print(f"{prev} -> {v}"))
        )

        # defer 惰性（≈ Vue watch 默认行为）：首次只记录，变化时才触发
        cleanup = create_effect(
            on(count, lambda v, prev, _: print(f"{prev} -> {v}"), defer=True)
        )

        # 多源：任一变化触发，input / prev_input 为列表
        create_effect(on([a, b], lambda vals, prevs, _: print(vals)))

        # 组件内使用（随组件 unmount 自动清理）
        # self.create_effect(on(count, self._on_count_changed, defer=True))

    特性：
    1. 依赖收窄 - effect 的依赖只有 deps；fn 在 untrack 中执行，
       其内部读取不会建立依赖（与 SolidJS 的 on 行为一致）
    2. 新旧值 - fn 以 (input, prev_input, prev_value) 三参数调用：
       input 为本次源值（多源为列表），prev_input 为上次源值，
       prev_value 为上次 fn 的返回值；首轮 prev_input / prev_value 为 None
    3. defer - True 时首次执行只记录初始值不调用 fn，
       第二次触发时 prev_input 即创建时的初始值
    4. 不做等值过滤 - 每次触发都执行 fn，信号层 set_value 已做
       is/== 短路，与 SolidJS 行为一致

    注意：fn 返回可调用值时，会按 create_effect 的约定成为 effect
    清理函数（重跑前与 dispose 时执行），同时该返回值也是下一次的 prev_value。

    Args:
        deps: 单个 getter 或 getter 列表/元组（signal/memo/任意无参函数）
        fn: 回调函数，(input, prev_input, prev_value) -> 任意值
        defer: 首次执行是否跳过 fn（只记录初始值）

    Returns:
        包装函数，传给 create_effect / create_memo 作为计算函数
    """
    if isinstance(deps, (list, tuple)):
        single = False
        dep_list: List[Callable[[], Any]] = list(deps)
    else:
        single = True
        dep_list = [cast(Callable[[], Any], deps)]
    for dep in dep_list:
        if not callable(dep):
            raise TypeError(f"on() 的 dep 必须是可调用 getter，收到 {type(dep).__name__}")
    if not callable(fn):
        raise TypeError(f"on() 的 fn 必须是可调用对象，收到 {type(fn).__name__}")

    prev_input: Any = _UNSET
    prev_value: Any = _UNSET

    def wrapped() -> Any:
        nonlocal prev_input, prev_value

        # 在追踪上下文中读取 deps：effect 的依赖被收窄为 deps 本身
        values = [dep() for dep in dep_list]
        current = values[0] if single else values

        # defer 首跳：只记录初始值，不调用 fn
        if defer and prev_input is _UNSET:
            prev_input = current
            return None

        result = untrack(
            lambda: fn(
                current,
                None if prev_input is _UNSET else prev_input,
                None if prev_value is _UNSET else prev_value,
            )
        )
        prev_input = current
        prev_value = result
        return result

    return wrapped


def is_reactive(value: Any) -> bool:
    """
    判断一个值是否是响应式的（Signal 或 Memo getter）

    Args:
        value: 要检查的值

    Returns:
        如果是响应式 getter 返回 True，否则 False

    使用示例：
        count, _ = create_signal(0)
        double = create_memo(lambda: count() * 2)

        is_reactive(count)   # True
        is_reactive(double)  # True
        is_reactive("hello") # False
        is_reactive(123)     # False
        is_reactive(lambda: 1) # False (普通 lambda 不是响应式)
    """
    if not callable(value):
        return False

    # ✅ 检查是否有响应式标识
    return getattr(value, "_is_reactive_getter", False)


__all__ = [
    "create_signal",
    "create_memo",
    "create_effect",
    "create_root",
    "on_cleanup",
    "on",
    "batch",
    "is_reactive",
    # 工具函数
    "untrack",
]
