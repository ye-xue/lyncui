"""
SolidJS 风格 create_selector：key 化选择原语

核心特性：
1. create_selector(source, key_of=None) → selected(item) 谓词：
   - 在 tracking scope（create_memo / create_effect）内读取 selected(item) 时，
     只订阅**该 item 对应 key** 的独立布尔节点，而非整个列表或 source；
   - source 变化时只通知「旧 key」与「新 key」的订阅者（O(1)，与已订阅
     key 的数量无关），其余订阅者零重跑（对齐 SolidJS createSelector）。
2. source：选中 key 的数据源（通常为 create_signal/create_memo 的 getter）；
   值为 None 表示「未选中任何 key」（对齐 Solid 的 undefined 语义，
   此时所有 selected(item) 均为 False）。
3. key_of：从**条目**提取可哈希 key 的函数（默认恒等：条目本身即 key）；
   source 直接产出 key（若数据源是完整条目，请先派生：
   `create_selector(create_memo(lambda: item()["id"]))`）。
   与 Solid 的差异（有意偏差）：Solid 的 keyOf 是 (key, item) => boolean
   比较器；Python 版改为 key 提取器——与 dict 语义天然一致，实现更简。
4. 首次读取某个 key 时惰性创建该 key 的布尔节点；没有读取过的 key 零开销。
5. owner 生命周期集成：内部驱动 effect 在当前 owner 上下文（组件生命周期 /
   create_root / create_effect）中创建，owner dispose 时级联清理；返回的
   选择器是带 dispose() 方法的可调用对象，供无 owner 场景手动清理。
6. 节点淘汰：``_nodes`` 按读取过的 key 惰性缓存。流式 id（列表行长期增删、
   数据源整表切换）应调用 ``discard(key)`` / ``clear()`` 释放历史 key；
   ``node_count`` 可用于监控增长。淘汰后再次读取会按当前选中态重建节点。

使用示例：
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    # 列表行内（builder 中）读取：只有选中状态翻转的行会重跑
    For(
        each=items,
        key=lambda item: item["id"],
        builder=lambda item: Text(
            text=create_memo(lambda: "✓" if is_selected(item["id"]) else ""),
        ),
    )

    set_selected_id(2)   # 只通知 key=1 与 key=2 的订阅者

注意：
- key 必须可哈希（dict 查找语义）；source 或 key_of 产生不可哈希 key 时
  抛 TypeError（显式失败优于静默错误）。
- 与 reactive.py 一致，仅限主线程使用。
"""

from typing import Any, Callable, Dict, Optional

from .reactive import SignalNode, create_effect

# source 值哨兵：区分「尚未初始化」与「选中值为 None（未选中）」
_UNSET = object()


def _values_equal(a: Any, b: Any) -> bool:
    """相等比较（is 短路；__eq__ 异常按"不相等"处理，与 SignalNode 语义一致）"""
    if a is b:
        return True
    try:
        return bool(a == b)
    except Exception:
        return False


def _validate_key(key: Any) -> Any:
    """校验 key 可哈希（dict 查找语义），不可哈希时给出可操作的错误信息"""
    try:
        hash(key)
    except TypeError:
        raise TypeError(
            f"create_selector: key 必须是可哈希值（dict 查找语义），"
            f"实际为 {type(key).__name__}。请让 key_of/source 返回 str/int/tuple 等，"
            f"或显式转换为稳定标识。"
        )
    return key


class Selector:
    """key 化选择器：可调用谓词 + dispose

    由 :func:`create_selector` 创建，不直接实例化。
    ``selected(item) -> bool`` 在 tracking scope 内读取时只订阅该 item 对应
    key 的布尔节点；非 tracking 场景直接返回当前值（不建立订阅）。
    """

    def __init__(
        self,
        source: Callable[[], Any],
        key_of: Callable[[Any], Any],
    ):
        self._source = source
        self._key_of = key_of
        self._nodes: Dict[Any, SignalNode[bool]] = {}  # key → 该 key 的选中态节点（惰性创建）
        self._current_key: Any = _UNSET
        # 内部驱动 effect：读 source，diff 新旧 key，只写旧/新两个 key 的节点。
        # 在当前 owner 上下文中创建时随 owner 级联清理；无 owner 场景用 dispose()。
        self._cleanup = create_effect(self._refresh)

    def _refresh(self) -> None:
        """source 变化时同步选中态：旧 key 置 False、新 key 置 True（其余零通知）"""
        new_key = _validate_key(self._source())
        old_key = self._current_key
        if old_key is _UNSET:
            # 首跑：只记录当前 key（此时尚无订阅者需要通知）
            self._current_key = new_key
            return
        if _values_equal(old_key, new_key):
            return  # 等值短路：零通知

        old_node = self._nodes.get(old_key)
        if old_node is not None:
            old_node.set_value(False)
        if new_key is not None:
            new_node = self._nodes.get(new_key)
            if new_node is not None:
                new_node.set_value(True)
        self._current_key = new_key

    def _is_current(self, key: Any) -> bool:
        """该 key 当前是否被选中（不建立订阅）"""
        if self._current_key is _UNSET:
            return False
        return _values_equal(key, self._current_key)

    def __call__(self, item: Any) -> bool:
        """读取 item 的选中态（tracking scope 内自动订阅该 key 的节点）"""
        key = _validate_key(self._key_of(item))
        node = self._nodes.get(key)
        if node is None:
            node = SignalNode(self._is_current(key))
            self._nodes[key] = node
        return node.get_value()

    @property
    def node_count(self) -> int:
        """当前缓存的 key 节点数（流式 id 场景可据此监控增长）"""
        return len(self._nodes)

    def discard(self, key: Any) -> None:
        """淘汰单个 key 的节点（流式 id / 行销毁后释放）。

        仅释放选择器内部缓存；已订阅该节点的 effect 不会收到通知，之后
        再读取同一 key 会创建新节点并按当前选中态初始化（订阅关系需重建）。
        """
        self._nodes.pop(_validate_key(key), None)

    def clear(self) -> None:
        """清空全部 key 节点（保留 source 监听与当前选中 key）。

        适用于数据源整表切换后清理历史 key；后续读取按当前选中态重新建节点。
        """
        self._nodes.clear()

    def dispose(self) -> None:
        """停止监听 source（幂等；owner 场景通常无需手动调用）"""
        self._cleanup()

    def __repr__(self) -> str:
        return f"Selector(keys={len(self._nodes)})"


def create_selector(
    source: Callable[[], Any],
    key_of: Optional[Callable[[Any], Any]] = None,
) -> Selector:
    """创建 key 化选择器 - SolidJS 风格

    用于列表选中态等场景：N 个条目各自订阅自己的选中态，
    切换选中项时只重算「旧选中」与「新选中」两个条目（O(1)），
    避免"选中项塞进 signal，整个列表所有行一起重跑"。

    使用示例：
        selected_id, set_selected_id = create_signal(1)
        is_selected = create_selector(selected_id)

        # 行内细粒度读取（create_memo 中）
        create_memo(lambda: is_selected(1))

        # 自定义 key 提取
        is_selected = create_selector(selected_id, key_of=lambda item: item.id)

        # 取消选中（None = 未选中）
        set_selected_id(None)

    Args:
        source: 选中 key 的数据源（signal/memo getter 或任意无参 callable）；
                值为 None 表示未选中任何 key
        key_of: 从条目提取可哈希 key 的函数；默认恒等（条目本身即 key）

    Returns:
        Selector：可调用谓词 selected(item) -> bool，附带 dispose() 方法
    """
    if not callable(source):
        raise TypeError(f"create_selector 的 source 必须是可调用 getter，收到 {type(source).__name__}")
    if key_of is not None and not callable(key_of):
        raise TypeError(f"create_selector 的 key_of 必须是可调用对象，收到 {type(key_of).__name__}")
    if key_of is None:
        key_of = lambda item: item  # noqa: E731 默认恒等提取器
    return Selector(source, key_of)


__all__ = ["Selector", "create_selector"]
