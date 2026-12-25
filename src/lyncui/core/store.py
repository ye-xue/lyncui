"""
SolidJS 风格 createStore：细粒度 Proxy store

核心特性：
1. create_store(initial) → (store, set_store)：
   store 为响应式代理，在 tracking scope（create_memo / create_effect）内读取
   自动建立**路径级订阅**；写入只通知订阅了该路径（及结构版本）的订阅者。
2. 写路径只通知叶子路径：改 `store.a.b.c` 不触发只订阅 `store.a.b.d` 的 effect。
3. 结构信号：list 的 append/insert/remove/pop/删元素、dict 的增删键都会 bump
   节点结构版本，`len()` / 迭代 / `keys()` 读取订阅结构版本。
4. 嵌套容器按需懒包装为子 StoreNode，每节点缓存 wrapper，保证
   `store["todos"][0] is store["todos"][0]`（keyed 复用与用户态身份判定的前提）。
5. set_store 家族（对齐 Solid setStore）：
   - `set_store(0, "done", True)`                 路径 set
   - `set_store(0, {"done": True, "text": "..."})  合并写（浅合并）
   - `set_store(produce(lambda draft: ...))`       draft 批量突变（浅 diff 落盘）
   - `set_store(reconcile(new_data))`              引用保留式整体替换
6. unwrap(store) 返回原始数据引用（仅用于序列化/调试）。
7. 与 batch 集成：`with batch():` 内多次突变退出时统一通知。

注意：
- store 不是 getter，`is_reactive(store)` 为 False；`Text(text=store.x)` 是构造时
  快照（非响应式）。需要响应式透传时使用 memo 模式：
  `Text(text=create_memo(lambda: store.x.y))`。
- 与 reactive.py 一致，仅限主线程使用（读路径经 SignalNode 断言主线程）。

设计原则：
- 读取时自动追踪依赖，写入时只通知相关订阅者
- 每个 (node, key) 一个 SignalNode 作为「值信号」，节点自身一个 SignalNode 作为
  「结构信号」（版本号），复用 reactive.py 的批量/通知/主线程机制
"""

import threading
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Union

from .reactive import SignalNode, _main_thread, batch, untrack

_MISSING = object()


# ============================================================
# set_store 特殊标记（produce / reconcile）
# ============================================================


class _Produce:
    """produce(fn) 标记对象：由 set_store 识别后执行 draft 突变"""

    __slots__ = ("fn",)

    def __init__(self, fn: Callable[[Any], None]):
        if not callable(fn):
            raise TypeError(f"produce 需要可调用对象（draft 突变函数），收到 {type(fn).__name__}")
        self.fn = fn


class _Reconcile:
    """reconcile(data) 标记对象：由 set_store 识别后做引用保留式替换"""

    __slots__ = ("data",)

    def __init__(self, data: Any):
        self.data = data


def produce(fn: Callable[[Any], None]) -> _Produce:
    """包装 draft 突变函数，供 ``set_store(produce(fn))`` 使用

    draft 是当前数据的可写快照（dict/list 深拷贝），fn 返回后与原树做
    浅 diff，只对变化的叶子路径落盘并通知。

    使用示例：
        todos, set_todos = create_store([])
        set_todos(produce(lambda draft: draft.append({"id": 1, "text": "学习"})))
    """
    return _Produce(fn)


def reconcile(data: Any) -> _Reconcile:
    """包装整体替换数据，供 ``set_store(reconcile(data))`` 使用

    按 key/索引递归做浅层 diff：内容未变的子节点保留原 wrapper（引用保留），
    避免下游订阅全部失效重建。
    """
    return _Reconcile(data)


def _snapshot(value: Any) -> Any:
    """递归快照 dict/list（标量按引用传递），用于 produce draft"""
    if isinstance(value, dict):
        return {key: _snapshot(child) for key, child in value.items()}
    if isinstance(value, list):
        return [_snapshot(child) for child in value]
    return value


def _safe_equal(a: Any, b: Any) -> bool:
    """相等比较（__eq__ 异常时按"不相等"处理，与 SignalNode 语义一致）"""
    if a is b:
        return True
    try:
        return bool(a == b)
    except Exception:
        return False


def _normalize(value: Any) -> Any:
    """写入前解包 StoreNode（允许把 store 代理写回 store）"""
    if isinstance(value, StoreNode):
        return value._raw
    return value


# ============================================================
# StoreNode：响应式容器代理
# ============================================================


class StoreNode:
    """响应式 store 代理节点，包装一个 dict 或 list

    用户不直接构造（由 create_store / 嵌套懒包装创建）。
    读取标量返回原值；读取嵌套 dict/list 返回按 key 缓存的子 StoreNode，
    保证同一路径多次读取得到同一 wrapper。

    **子代理失效边界**：父容器被整体替换、删除，或列表发生结构性插入/删除
    （含无法按 key 对齐的索引式重排）后，旧子代理即失效（其 raw 已不属于
    store 当前树）：
    - **读取**返回脱离树的快照（仍是旧 raw，不再反映 store 后续变化）；
    - **写入/结构操作**（赋值、删除、append/insert/remove/pop/clear、
      set_store 路径下钻等）抛 ``RuntimeError``，避免静默写孤儿数据。
    需要继续操作时请通过父 store 重新读取获得新代理。
    ``reconcile`` 在容器类型不变时原地更新；按 key 对齐的列表重排只移动索引，
    wrapper 随 raw 身份移动到新索引，已持有的子代理同样保持有效；
    ``unwrap`` 是显式逃逸口（返回 raw，不做失效检查）。

    **键名与方法名冲突**：``store.items`` 等属性读取优先命中代理方法；
    dict 中与代理方法同名的键请用 ``store["items"]`` / ``store.get("items")``
    读取（写入 ``store.items = ...`` 仍按键写入）。
    """

    # 类级类型声明（__init__ 用 object.__setattr__ 赋值，mypy 需显式注解）
    _raw: Union[dict, list]
    _key_signals: Dict[Any, SignalNode]
    _children: Dict[Any, "StoreNode"]
    _self_signal: SignalNode
    _detached: bool

    def __init__(self, raw: Union[dict, list]):
        object.__setattr__(self, "_raw", raw)
        # key → SignalNode("值信号"，set_value 时只通知订阅该 key 的 owners)
        object.__setattr__(self, "_key_signals", {})
        # key → 子 StoreNode（懒创建，缓存保证身份稳定）
        object.__setattr__(self, "_children", {})
        # 结构信号（版本号）：len/迭代/keys 读取订阅，结构性变化时 bump
        object.__setattr__(self, "_self_signal", SignalNode(0))
        # 父容器替换/重排后旧代理失效（见类 docstring「子代理失效边界」）
        object.__setattr__(self, "_detached", False)

    def _ensure_live(self) -> None:
        if self._detached:
            raise RuntimeError(
                "Store 子代理已失效：父容器已被替换/删除或列表发生结构性变化；"
                "读取返回脱离快照，写入已禁止。请通过父 store 重新读取"
            )

    @property
    def is_detached(self) -> bool:
        """子代理是否已脱离 store 当前树（读取为快照，写入禁止）"""
        return self._detached

    # ---------------- 读取 ----------------

    def _signal_for(self, key: Any) -> SignalNode:
        sig = self._key_signals.get(key)
        if sig is None:
            raw = self._raw
            if isinstance(raw, dict):
                value = raw[key] if key in raw else _MISSING
            elif isinstance(key, int) and -len(raw) <= key < len(raw):
                value = raw[key]
            else:
                value = _MISSING
            sig = SignalNode(value)
            self._key_signals[key] = sig
        return sig

    @staticmethod
    def _normalize_index(key: Any, length: int) -> Any:
        """负索引转正（信号表键统一用非负索引）"""
        if isinstance(key, int) and not isinstance(key, bool) and -length <= key < 0:
            return length + key
        return key

    def _read(self, key: Any) -> Any:
        """读取子项：注册当前订阅者到 key 值信号 + 主线程断言"""
        raw = self._raw
        if isinstance(raw, dict):
            if key not in raw:
                raise KeyError(key)
        else:
            key = self._normalize_index(key, len(raw))
            if not isinstance(key, int) or not (0 <= key < len(raw)):
                raise IndexError(key)
        value = raw[key]
        self._signal_for(key).get_value()
        if isinstance(value, (dict, list)):
            return self._child(key)
        return value

    def _child(self, key: Any) -> "StoreNode":
        """获取（或懒创建）key 对应的子 wrapper，保证身份稳定"""
        if not isinstance(self._raw, dict):
            key = self._normalize_index(key, len(self._raw))
        value = self._raw[key]
        child = self._children.get(key)
        if child is None or child._raw is not value:
            # 底层容器已被替换（正常写入路径会先 _drop_child，此处兜底）：重建 wrapper
            child = StoreNode(value)
            self._children[key] = child
        return child

    def __getitem__(self, key: Any) -> Any:
        return self._read(key)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raw = object.__getattribute__(self, "_raw")
        if isinstance(raw, dict) and name in raw:
            return object.__getattribute__(self, "_read")(name)
        raise AttributeError(f"Store 中不存在键 {name!r}")

    def __len__(self) -> int:
        self._self_signal.get_value()
        return len(self._raw)

    def __iter__(self) -> Iterator[Any]:
        raw = self._raw
        self._self_signal.get_value()
        if isinstance(raw, list):
            for index in range(len(raw)):
                yield self._read(index)
        else:
            for key in list(raw.keys()):
                yield key

    def __contains__(self, item: Any) -> bool:
        self._self_signal.get_value()
        return item in self._raw

    def keys(self) -> List[Any]:
        raw = self._raw
        if not isinstance(raw, dict):
            raise AttributeError("keys() 仅适用于 dict store")
        self._self_signal.get_value()
        return list(raw.keys())

    def values(self) -> List[Any]:
        raw = self._raw
        if not isinstance(raw, dict):
            raise AttributeError("values() 仅适用于 dict store")
        self._self_signal.get_value()
        return [self._read(key) for key in list(raw.keys())]

    def items(self) -> List[Tuple[Any, Any]]:
        raw = self._raw
        if not isinstance(raw, dict):
            raise AttributeError("items() 仅适用于 dict store")
        self._self_signal.get_value()
        return [(key, self._read(key)) for key in list(raw.keys())]

    def get(self, key: Any, default: Any = None) -> Any:
        raw = self._raw
        if not isinstance(raw, dict):
            raise AttributeError("get() 仅适用于 dict store")
        if key in raw:
            return self._read(key)
        # 订阅该 key：后续新增时可触发订阅者重跑
        self._signal_for(key).get_value()
        return default

    # ---------------- 写入 ----------------

    def _set(self, key: Any, value: Any) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        value = _normalize(value)
        with batch():
            self._set_inner(key, value)

    def _set_inner(self, key: Any, value: Any) -> None:
        raw = self._raw
        if isinstance(raw, dict):
            exists = key in raw
            old = raw[key] if exists else _MISSING
        else:
            key = self._normalize_index(key, len(raw))
            exists = isinstance(key, int) and 0 <= key < len(raw)
            old = raw[key] if exists else _MISSING

        if exists and old is value:
            return

        if not exists and isinstance(raw, list):
            raise IndexError(f"list store 写入越界索引：{key!r}")

        raw[key] = value

        # 容器整体替换 = 身份变化：丢弃旧 wrapper 并通知其后代订阅者
        # （订阅者重跑后经路径读到新 wrapper）；标量替换同样丢弃旧 wrapper
        self._drop_child(key)

        sig = self._key_signals.get(key)
        if sig is None:
            sig = SignalNode(old if old is not _MISSING else value)
            self._key_signals[key] = sig
        sig.set_value(value)

        if not exists:
            self._bump_self()

    def __setitem__(self, key: Any, value: Any) -> None:
        self._set(key, value)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        raw = object.__getattribute__(self, "_raw")
        if isinstance(raw, dict):
            object.__getattribute__(self, "_set")(name, value)
        else:
            raise AttributeError(
                f"不能为 Store 列表设置属性 {name!r}；请使用索引赋值 / append / insert"
            )

    def __delitem__(self, key: Any) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        raw = self._raw
        if isinstance(raw, dict):
            if key not in raw:
                raise KeyError(key)
        else:
            key = self._normalize_index(key, len(raw))
            if not isinstance(key, int) or not (0 <= key < len(raw)):
                raise IndexError(key)
        with batch():
            self._delete_key(key)

    def append(self, value: Any) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if not isinstance(self._raw, list):
            raise AttributeError("append 仅适用于 list store")
        with batch():
            self._raw.append(_normalize(value))
            self._bump_self()

    def insert(self, index: int, value: Any) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if not isinstance(self._raw, list):
            raise AttributeError("insert 仅适用于 list store")
        with batch():
            self._raw.insert(index, _normalize(value))
            self._drop_children_from(index)
            self._notify_index_shift(index)
            self._bump_self()

    def remove(self, value: Any) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if not isinstance(self._raw, list):
            raise AttributeError("remove 仅适用于 list store")
        with batch():
            index = self._raw.index(_normalize(value))
            self._raw.pop(index)
            self._drop_children_from(index)
            self._notify_index_shift(index)
            self._bump_self()

    def pop(self, index: int = -1) -> Any:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if not isinstance(self._raw, list):
            raise AttributeError("pop 仅适用于 list store")
        with batch():
            value = self._raw.pop(index)
            real_index = index if index >= 0 else len(self._raw) + index
            self._drop_children_from(real_index)
            self._notify_index_shift(real_index)
            self._bump_self()
        return value

    def clear(self) -> None:
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        with batch():
            self._raw.clear()
            self._invalidate_tree(detach=False)
            self._bump_self()

    # ---------------- 内部：结构与通知 ----------------

    def _bump_self(self) -> None:
        """结构版本号 +1 并通知（untrack 包裹，避免污染当前 owner 的依赖）"""
        self._ensure_live()
        sig = self._self_signal
        untrack(lambda: sig.set_value(sig.get_value() + 1))

    def _notify_index_shift(self, start: int) -> None:
        """结构性插入/删除后，通知 index >= start 的既有值信号（内容已移位）"""
        if start < 0:
            start = 0
        raw = self._raw
        for key, sig in list(self._key_signals.items()):
            if not isinstance(key, int):
                continue
            if key < start:
                continue
            if 0 <= key < len(raw):
                sig.set_value(raw[key])
            else:
                sig.set_value(object())  # 已不存在：通知后由订阅者重建

    def _invalidate_tree(self, detach: bool = True) -> None:
        """wrapper 即将被丢弃：清空信号表并递归通知后代路径订阅者重新读取

        先清空再通知：订阅者重跑时经路径读到的是新 wrapper，新建的信号
        会写入清空后的信号表（避免"通知期间新建信号被随后清掉"的订阅丢失）。

        Args:
            detach: True（默认）表示本节点已离开 store 当前树（旧子代理失效）；
                False 用于根节点原地替换（同一代理继续代表新数据）。
        """
        if detach:
            object.__setattr__(self, "_detached", True)
        signals = list(self._key_signals.values())
        children = list(self._children.values())
        self._key_signals.clear()
        self._children.clear()
        for child in children:
            child._invalidate_tree()
        for sig in signals:
            sig.set_value(object())

    def _drop_child(self, key: Any) -> None:
        """丢弃 key 对应子 wrapper（整体替换/删除时调用）并通知其后代订阅者"""
        child = self._children.pop(key, None)
        if child is not None:
            child._invalidate_tree()

    def _drop_children_from(self, start: int) -> None:
        """list 结构性插入/删除后，丢弃 index >= start 的既有子 wrapper（身份已变化）"""
        if start < 0:
            start = 0
        for key in [k for k in self._children if isinstance(k, int) and k >= start]:
            self._drop_child(key)

    def _delete_key(self, key: Any) -> None:
        """内部删除（produce/reconcile diff 使用），不抛 KeyError"""
        raw = self._raw
        if isinstance(raw, dict):
            raw.pop(key, None)
            self._drop_child(key)
        elif isinstance(key, int) and -len(raw) <= key < len(raw):
            real_index = key if key >= 0 else len(raw) + key
            raw.pop(real_index)
            self._drop_children_from(real_index)
            self._notify_index_shift(real_index)
        sig = self._key_signals.pop(key, None)
        if sig is not None:
            sig.set_value(object())
        self._bump_self()

    def _append_raw(self, value: Any) -> None:
        assert isinstance(self._raw, list)
        self._raw.append(_normalize(value))
        self._bump_self()

    def _pop_last(self) -> Any:
        assert isinstance(self._raw, list)
        value = self._raw.pop()
        self._drop_children_from(len(self._raw))
        self._notify_index_shift(len(self._raw))
        self._bump_self()
        return value

    # ---------------- 内部：导航与 diff ----------------

    def _descend(self, key: Any) -> "StoreNode":
        """按路径下钻到子容器节点（不建立订阅），路径不存在/非容器时报错"""
        self._ensure_live()
        raw = self._raw
        if isinstance(raw, dict):
            if key not in raw:
                raise KeyError(f"set_store 路径不存在：{key!r}")
        else:
            if not isinstance(key, int) or not (-len(raw) <= key < len(raw)):
                raise IndexError(f"set_store 路径越界：{key!r}")
        value = raw[key]
        if not isinstance(value, (dict, list)):
            raise TypeError(f"set_store 路径 {key!r} 不是容器（{type(value).__name__}），无法继续下钻")
        return self._child(key)

    def _diff_apply(self, draft: Any) -> None:
        """把 produce draft 与原树的浅 diff 落盘（只通知变化的叶子路径）"""
        raw = self._raw
        if isinstance(raw, dict) and isinstance(draft, dict):
            self._apply_dict_diff(draft, self._diff_value)
        elif isinstance(raw, list) and isinstance(draft, list):
            self._apply_list_diff(draft, self._diff_value)

    def _apply_dict_diff(self, data: dict, merge_value: Callable[[Any, Any, Any], None]) -> None:
        """dict 容器的差异落盘骨架（produce diff / reconcile 共用）"""
        raw = self._raw
        assert isinstance(raw, dict)
        for key in [k for k in list(raw.keys()) if k not in data]:
            self._delete_key(key)
        for key, value in data.items():
            if key not in raw:
                self._set(key, value)
            else:
                merge_value(key, raw[key], value)

    def _apply_list_diff(self, data: list, merge_value: Callable[[Any, Any, Any], None]) -> None:
        """list 容器的差异落盘骨架（produce diff / reconcile 共用）"""
        raw = self._raw
        assert isinstance(raw, list)
        while len(raw) > len(data):
            self._pop_last()
        for index, value in enumerate(data):
            if index < len(raw):
                merge_value(index, raw[index], value)
            else:
                self._append_raw(value)

    def _diff_value(self, key: Any, old: Any, new: Any) -> None:
        if isinstance(old, dict) and isinstance(new, dict):
            self._child(key)._diff_apply(new)
        elif isinstance(old, list) and isinstance(new, list):
            self._child(key)._diff_apply(new)
        elif not _safe_equal(old, new):
            self._set(key, new)

    def _apply_produce(self, fn: Callable[[Any], None]) -> None:
        self._ensure_live()
        draft = _snapshot(self._raw)
        fn(draft)
        # batch：内部多次落盘只在结束时统一通知（订阅者读到最终状态）
        with batch():
            self._diff_apply(draft)

    def _reconcile_apply(self, data: Any) -> None:
        """reconcile：引用保留式整体替换（内容相等的子节点保留原 wrapper）

        batch 包裹：递归 diff 的多次落盘在结束时统一通知。
        """
        self._ensure_live()
        with batch():
            self._reconcile_apply_inner(data)

    def _reconcile_apply_inner(self, data: Any) -> None:
        data = _normalize(data)
        raw = self._raw
        if isinstance(raw, dict) and isinstance(data, dict):
            self._apply_dict_diff(data, self._reconcile_value)
        elif isinstance(raw, list) and isinstance(data, list):
            self._reconcile_list(data)
        elif type(raw) is not type(data):
            self._replace_root(data)
        elif not _safe_equal(raw, data):
            self._replace_root(data)

    @staticmethod
    def _list_key_field(old: List[Any], new: List[Any]) -> Optional[str]:
        """探测列表项的稳定 key 字段（Solid reconcile 默认 id，其次 key）"""
        for field in ("id", "key"):
            if old and new and all(isinstance(item, dict) and field in item for item in list(old) + list(new)):
                return field
        return None

    @classmethod
    def _match_order(cls, old: List[Any], new: List[Any]) -> Optional[List[int]]:
        """按 key 把 new 位置映射到 old 索引（无法匹配时返回 None）"""
        field = cls._list_key_field(old, new)
        if field is None:
            return None
        positions: Dict[Any, List[int]] = {}
        for index, item in enumerate(old):
            positions.setdefault(item[field], []).append(index)
        order: List[int] = []
        for item in new:
            bucket = positions.get(item[field])
            if not bucket:
                return None
            order.append(bucket.pop(0))
        return order

    def _reconcile_list(self, data: List[Any]) -> None:
        """列表 reconcile：能按 key 对齐时原地重排（保留 raw 引用），否则索引式 diff"""
        raw = self._raw
        assert isinstance(raw, list)
        if len(raw) == len(data):
            order = self._match_order(raw, data)
            if order is not None:
                changed_order = order != list(range(len(raw)))
                if changed_order:
                    self._raw[:] = [raw[index] for index in order]
                    self._rekey_children_after_reorder()
                    self._notify_index_shift(0)
                    self._bump_self()
                for index, value in enumerate(data):
                    self._reconcile_value(index, self._raw[index], value)
                return
        self._apply_list_diff(data, self._reconcile_value)

    def _rekey_children_after_reorder(self) -> None:
        """列表重排后按 raw 身份把子 wrapper 移到新索引（引用保留语义）

        ``reconcile`` 的引用保留承诺要求未变项保留子代理：重排只是索引位移，
        旧 wrapper 的 raw 仍在当前树中，因此移动 wrapper 而不是让它失效
        （旧的行为会丢弃全部 wrapper，导致已持有 item 代理的闭包写入抛
        ``RuntimeError``，如 ``For`` 行内 ``on_click``）。
        """
        raw = self._raw
        assert isinstance(raw, list)
        buckets: Dict[int, List["StoreNode"]] = {}
        for child in self._children.values():
            buckets.setdefault(id(child._raw), []).append(child)
        new_children: Dict[Any, "StoreNode"] = {}
        for index, value in enumerate(raw):
            bucket = buckets.get(id(value))
            if bucket:
                new_children[index] = bucket.pop(0)
        # 未匹配的 wrapper 不会出现在新映射中；reorder 分支是排列，正常不会发生
        self._children = new_children

    def _reconcile_value(self, key: Any, old: Any, new: Any) -> None:
        if isinstance(old, dict) and isinstance(new, dict):
            self._child(key)._reconcile_apply(new)
        elif isinstance(old, list) and isinstance(new, list):
            self._child(key)._reconcile_apply(new)
        elif _safe_equal(old, new):
            return  # 内容相等（含同一引用）：保留原引用（引用保留语义）
        else:
            self._set(key, new)

    def _replace_root(self, value: Any) -> None:
        """整体替换根容器（保持 StoreNode 身份，通知旧路径订阅者）"""
        self._ensure_live()
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        value = _normalize(value)
        if not isinstance(value, (dict, list)):
            raise TypeError(f"store 根节点必须是 dict 或 list，收到 {type(value).__name__}")
        with batch():
            self._raw = value
            self._invalidate_tree(detach=False)
            self._bump_self()

    def __repr__(self) -> str:
        return f"StoreNode({self._raw!r})"


def is_store(value: Any) -> bool:
    """类型守卫：判断值是否是 StoreNode 代理"""
    return isinstance(value, StoreNode)


def unwrap(value: Any) -> Any:
    """返回 store 代理的原始数据引用（脱离代理）

    仅用于序列化/调试；对嵌套 store 代理返回其底层原始容器。
    传入非 store 值时原样返回。
    """
    if isinstance(value, StoreNode):
        return value._raw
    return value


# ============================================================
# create_store / set_store
# ============================================================


def create_store(initial: Union[dict, list]) -> Tuple[StoreNode, Callable[..., None]]:
    """创建细粒度响应式 store - SolidJS 风格

    返回 (store, set_store)：
    - store: 响应式代理，读取自动建立路径级订阅
    - set_store: 路径 setter，支持多种形态（set / 合并写 / produce / reconcile）

    使用示例：
        todos, set_todos = create_store([{"id": 1, "text": "学习", "done": False}])

        # 读取（在 memo/effect 中自动追踪路径）
        label = create_memo(lambda: todos[0]["text"])

        # 写入（只通知订阅了对应路径的订阅者）
        todos[0]["done"] = True
        set_todos(0, "done", False)
        set_todos(0, {"text": "新文本"})              # 浅合并
        set_todos(produce(lambda d: d.append({"id": 2, "text": "编码"})))
        set_todos(reconcile([{"id": 1, "text": "学习", "done": False}]))

        # 原始数据（序列化/调试）
        raw = unwrap(todos)

    Args:
        initial: 初始数据，必须是 dict 或 list

    Returns:
        (store, set_store) 元组
    """
    if not isinstance(initial, (dict, list)):
        raise TypeError(f"create_store 的初始值必须是 dict 或 list，收到 {type(initial).__name__}")

    root = StoreNode(initial)

    def set_store(*args: Any) -> None:
        assert threading.current_thread() is _main_thread, "reactive system is main-thread only"
        if len(args) == 0:
            raise TypeError("set_store 至少需要一个参数")

        value = args[-1]

        # 根级特殊标记 / 整体替换
        if len(args) == 1:
            if isinstance(value, _Produce):
                root._apply_produce(value.fn)
            elif isinstance(value, _Reconcile):
                root._reconcile_apply(value.data)
            else:
                root._replace_root(value)
            return

        # 路径写：args[:-2] 为导航路径，args[-2] 为目标 key
        parent = root
        for key in args[:-2]:
            parent = parent._descend(key)
        key = args[-2]

        # 目标位置的当前原始值（dict 键 / list 索引均支持）
        target_raw = None
        if isinstance(parent._raw, dict):
            target_raw = parent._raw.get(key)
        elif isinstance(parent._raw, list) and isinstance(key, int) and -len(parent._raw) <= key < len(parent._raw):
            target_raw = parent._raw[key]

        if isinstance(value, _Produce):
            parent._descend(key)._apply_produce(value.fn)
        elif isinstance(value, _Reconcile):
            parent._descend(key)._reconcile_apply(value.data)
        elif isinstance(value, dict) and isinstance(target_raw, dict):
            # 合并写：对已存在的 dict 做浅合并（逐 key 通知）
            target = parent._descend(key)
            for child_key, child_value in value.items():
                target._set(child_key, child_value)
        else:
            parent._set(key, value)

    return root, set_store


__all__ = [
    "StoreNode",
    "create_store",
    "is_store",
    "produce",
    "reconcile",
    "unwrap",
]
