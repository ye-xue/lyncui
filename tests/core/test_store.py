"""createStore（细粒度 Proxy store）测试

覆盖：路径通知精确性 / 懒包装身份稳定 / 结构信号 / dict-list 混合 /
快照读语义 / batch 合并通知 / 主线程断言 / set_store 家族
（路径 set、合并写、produce、reconcile、unwrap）。
"""

import threading

import pytest

from tiny_gui.core import (
    StoreNode,
    batch,
    create_effect,
    create_memo,
    create_store,
    is_reactive,
    is_store,
    produce,
    reconcile,
    unwrap,
)

# ============================================================
# M1-1：代理与路径级通知
# ============================================================


def test_path_notification_precision():
    """改 a.b.c 不触发只订阅 a.b.d 的 effect"""
    data, _ = create_store({"a": {"b": {"c": 1, "d": 1}}})

    c_runs = []
    d_runs = []
    create_effect(lambda: c_runs.append(data["a"]["b"]["c"]))
    create_effect(lambda: d_runs.append(data["a"]["b"]["d"]))

    data["a"]["b"]["c"] = 2

    assert c_runs == [1, 2], "订阅 c 的 effect 应重跑一次"
    assert d_runs == [1], "只订阅 d 的 effect 不应被触发"


def test_sibling_key_isolation():
    """顶层兄弟 key 之间互不干扰"""
    data, _ = create_store({"x": 1, "y": 1})

    x_runs = []
    y_runs = []
    create_effect(lambda: x_runs.append(data["x"]))
    create_effect(lambda: y_runs.append(data["y"]))

    data["x"] = 10

    assert x_runs == [1, 10]
    assert y_runs == [1]


def test_nested_wrapper_identity_stable():
    """嵌套懒包装身份稳定：同一路径多次读取返回同一 wrapper"""
    data, _ = create_store({"todos": [{"id": 1}, {"id": 2}], "meta": {"n": 0}})

    assert data["todos"] is data["todos"]
    assert data["todos"][0] is data["todos"][0]
    assert data["todos"][0] is data.todos[0]
    assert data["meta"] is data.meta


def test_list_structure_change_notifies_len():
    """list 结构变化（append/remove）通知 len 订阅者"""
    data, _ = create_store({"items": [1, 2]})

    runs = []
    create_effect(lambda: runs.append(len(data["items"])))
    assert runs == [2]

    data["items"].append(3)
    assert runs == [2, 3], "append 应通知 len 订阅者"

    data["items"].remove(1)
    assert runs == [2, 3, 2], "remove 应通知 len 订阅者"


def test_index_shift_notifies_existing_index_subscribers():
    """insert 导致既有 index 内容移位时，index 订阅者收到通知"""
    data, _ = create_store({"items": ["a", "b"]})

    first_runs = []
    create_effect(lambda: first_runs.append(data["items"][0]))

    data["items"].insert(0, "z")
    assert first_runs == ["a", "z"], "insert(0) 后 index 0 订阅者应看到新值"


def test_element_replacement_notifies_index_but_not_len():
    """元素替换通知该 index 订阅者，但不 bump 结构（len 订阅者不重跑）"""
    data, _ = create_store({"items": ["a", "b"]})

    len_runs = []
    zero_runs = []
    create_effect(lambda: len_runs.append(len(data["items"])))
    create_effect(lambda: zero_runs.append(data["items"][0]))

    data["items"][0] = "A"

    assert zero_runs == ["a", "A"]
    assert len_runs == [2], "元素替换不是结构变化，len 订阅者不应重跑"


def test_dict_key_add_and_delete_notifies_structure():
    """dict 增删键 bump 结构信号（keys/len 订阅者重跑）"""
    data, _ = create_store({"m": {"a": 1}})

    keys_runs = []
    create_effect(lambda: keys_runs.append(sorted(data["m"].keys())))

    data["m"]["b"] = 2
    assert keys_runs == [["a"], ["a", "b"]]

    del data["m"]["a"]
    assert keys_runs == [["a"], ["a", "b"], ["b"]]


def test_dict_list_mixed_read_write():
    """dict/list 混合结构的读写与路径 set"""
    data, set_data = create_store(
        {
            "board": {
                "columns": [
                    {"name": "todo", "cards": [{"id": 1}, {"id": 2}]},
                    {"name": "done", "cards": []},
                ]
            }
        }
    )

    assert data["board"]["columns"][0]["cards"][1]["id"] == 2

    data["board"]["columns"][0]["cards"][1]["id"] = 20
    assert data["board"]["columns"][0]["cards"][1]["id"] == 20

    set_data("board", "columns", 0, "cards", 1, "id", 30)
    assert data["board"]["columns"][0]["cards"][1]["id"] == 30

    cards = data["board"]["columns"][1]["cards"]
    assert is_store(cards)
    assert len(cards) == 0
    cards.append({"id": 3})
    assert len(data["board"]["columns"][1]["cards"]) == 1


def test_snapshot_read_semantics():
    """标量读取是快照（不是 getter）：后续变更不影响已捕获的标量"""
    data, set_data = create_store({"x": 1, "obj": {"y": 1}})

    captured = data["obj"]["y"]
    set_data("obj", {"y": 2})
    assert captured == 1, "标量快照不随后续写入变化"

    # store 本身不是响应式 getter
    assert is_reactive(data) is False
    assert is_reactive(data["x"]) is False


def test_store_type_guards():
    """is_store / StoreNode / unwrap 类型守卫"""
    data, _ = create_store({"a": [1]})
    assert is_store(data)
    assert is_store(data["a"])
    assert isinstance(data, StoreNode)
    assert not is_store([1, 2])
    assert not is_store({"a": 1})


def test_batch_merges_notifications():
    """batch 内多次突变只通知一次（读到最终值）"""
    data, _ = create_store({"n": 0})

    runs = []
    create_effect(lambda: runs.append(data["n"]))

    with batch():
        data["n"] = 1
        data["n"] = 2
        data["n"] = 3

    assert runs == [0, 3], "batch 退出时统一通知，effect 只执行一次"


def test_memo_path_subscription():
    """memo 内读取 store 路径自动建立订阅"""
    data, _ = create_store({"user": {"name": "Alice", "age": 30}})

    name = create_memo(lambda: data["user"]["name"])
    assert name() == "Alice"

    data["user"]["name"] = "Bob"
    assert name() == "Bob"


def test_main_thread_assertion_on_write():
    """后台线程写入 store 触发主线程断言"""
    data, _ = create_store({"n": 0})
    errors = []

    def worker():
        try:
            data["n"] = 1
        except AssertionError as exc:
            errors.append(str(exc))

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()

    assert errors, "后台线程写入应触发断言"
    assert data["n"] == 0, "断言失败前不应落盘"


# ============================================================
# M1-2：set_store 路径 setter / produce / reconcile / unwrap
# ============================================================


def test_set_store_path_set():
    """set_store(0, "done", True) 路径 set"""
    todos, set_todos = create_store(
        [{"id": 1, "text": "A", "done": False}, {"id": 2, "text": "B", "done": False}]
    )

    set_todos(0, "done", True)
    assert todos[0]["done"] is True
    assert todos[1]["done"] is False

    set_todos(1, "text", "B2")
    assert todos[1]["text"] == "B2"


def test_set_store_merge_write():
    """set_store(0, {...}) 对 dict 做浅合并（逐 key 通知）"""
    todos, set_todos = create_store([{"id": 1, "text": "A", "done": False}])

    text_runs = []
    done_runs = []
    create_effect(lambda: text_runs.append(todos[0]["text"]))
    create_effect(lambda: done_runs.append(todos[0]["done"]))

    set_todos(0, {"done": True, "id": 1})

    assert todos[0]["done"] is True
    assert todos[0]["text"] == "A", "未提及的键保持原值"
    assert done_runs == [False, True]
    assert text_runs == ["A"], "合并写未变化的键不应通知"


def test_set_store_root_replacement():
    """set_store(dict/list) 整体替换根容器并通知既有订阅"""
    data, set_data = create_store({"n": 1})

    runs = []
    create_effect(lambda: runs.append(data["n"]))

    set_data({"n": 5})
    assert runs == [1, 5]
    assert data["n"] == 5


def test_produce_batch_mutation_precise_notification():
    """produce 批量突变后只通知变化的叶子路径"""
    data, set_data = create_store({"a": {"b": {"c": 1, "d": 1}}})

    c_runs = []
    d_runs = []
    create_effect(lambda: c_runs.append(data["a"]["b"]["c"]))
    create_effect(lambda: d_runs.append(data["a"]["b"]["d"]))

    set_data(produce(lambda draft: draft["a"]["b"].update({"c": 5})))

    assert c_runs == [1, 5]
    assert d_runs == [1], "未变化的叶子不应通知"


def test_produce_list_append_and_remove():
    """produce 在 list 上的增删落盘并通知结构订阅者"""
    todos, set_todos = create_store([{"id": 1, "text": "A"}])

    len_runs = []
    create_effect(lambda: len_runs.append(len(todos)))

    set_todos(produce(lambda draft: draft.append({"id": 2, "text": "B"})))
    assert len(todos) == 2
    assert len_runs == [1, 2]

    set_todos(produce(lambda draft: draft.pop(0)))
    assert len(todos) == 1
    assert todos[0]["id"] == 2
    assert len_runs == [1, 2, 1]


def test_produce_returns_marker_and_validates_callable():
    """produce 返回标记对象；非 callable 抛 TypeError"""
    marker = produce(lambda draft: None)
    assert not isinstance(marker, (dict, list))
    with pytest.raises(TypeError):
        produce(123)  # type: ignore[arg-type]


def test_reconcile_reference_reuse():
    """reconcile：内容未变的子节点保留原 wrapper（引用保留）"""
    data, set_data = create_store({"items": [{"id": 1, "n": 1}, {"id": 2, "n": 2}]})

    first = data["items"][0]
    second = data["items"][1]

    set_data(reconcile({"items": [{"id": 1, "n": 1}, {"id": 2, "n": 99}]}))

    assert data["items"][0] is first, "内容未变的项应保留 wrapper"
    assert data["items"][1] is second, "同 key 的项 wrapper 也应保留（内容原地更新）"
    assert data["items"][1]["n"] == 99


def test_reconcile_reorder_keeps_child_proxies():
    """reconcile 按 key 对齐重排：子代理随 raw 身份移到新索引，不失效"""
    data, set_data = create_store({"items": [{"id": 1, "n": 1}, {"id": 2, "n": 2}]})

    first = data["items"][0]
    second = data["items"][1]

    set_data(reconcile({"items": [{"id": 2, "n": 2}, {"id": 1, "n": 1}]}))

    assert data["items"][0] is second, "重排后的索引应指向随 raw 移动的 wrapper"
    assert data["items"][1] is first
    assert first.is_detached is False, "未变项的子代理在重排后保持有效"
    assert second.is_detached is False

    first["n"] = 10
    assert data["items"][1]["n"] == 10, "旧代理写入仍落在 store 当前树中"


def test_reconcile_replaces_when_type_changes():
    """reconcile：类型变化（dict → 标量）替换子代理"""
    data, set_data = create_store({"items": [{"id": 1, "n": 1}]})
    first = data["items"][0]

    set_data(reconcile({"items": [42]}))

    assert data["items"][0] == 42
    assert not is_store(data["items"][0])
    assert first._raw == {"id": 1, "n": 1}, "旧代理底层数据不被修改"


def test_reconcile_resizes_list():
    """reconcile：列表变长/变短时正确增删并通知结构订阅者"""
    data, set_data = create_store({"items": [{"id": 1}, {"id": 2}]})

    len_runs = []
    create_effect(lambda: len_runs.append(len(data["items"])))

    set_data(reconcile({"items": [{"id": 1}, {"id": 2}, {"id": 3}]}))
    assert len(data["items"]) == 3

    set_data(reconcile({"items": [{"id": 3}]}))
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == 3

    assert len_runs == [2, 3, 1]


def test_reconcile_dict_keys_added_removed():
    """reconcile：dict 键增删正确处理"""
    data, set_data = create_store({"m": {"a": 1, "b": 2}})

    set_data(reconcile({"m": {"b": 20, "c": 3}}))

    assert sorted(data["m"].keys()) == ["b", "c"]
    assert data["m"]["b"] == 20
    assert data["m"]["c"] == 3


def test_unwrap_returns_raw_and_does_not_notify():
    """unwrap 返回原始引用，绕过代理写入不产生通知"""
    data, _ = create_store({"n": 1})

    runs = []
    create_effect(lambda: runs.append(data["n"]))

    raw = unwrap(data)
    assert raw == {"n": 1}
    assert isinstance(raw, dict) and not is_store(raw)

    raw["n"] = 99  # 绕过代理直接改原始数据
    assert runs == [1], "unwrap 写路径不通知（仅用于序列化/调试）"
    assert data["n"] == 99, "代理读取反映原始数据的最新值"


def test_unwrap_nested_store():
    """unwrap 支持嵌套代理与非 store 值"""
    data, _ = create_store({"items": [{"id": 1}]})

    assert unwrap(data["items"]) == [{"id": 1}]
    assert unwrap("plain") == "plain"
    assert unwrap(42) == 42


def test_store_get_with_default_and_later_add():
    """dict store 的 get()：缺失返回默认值，后续新增可触发订阅者重跑"""
    data, _ = create_store({"m": {}})

    runs = []
    create_effect(lambda: runs.append(data["m"].get("k", "缺省")))
    assert runs == ["缺省"]

    data["m"]["k"] = "值"
    assert runs == ["缺省", "值"], "新增 key 应通知已订阅该 key 的读者"


def test_list_setattr_raises_and_dict_setattr_works():
    """list store 不支持属性赋值；dict store 支持 store.key = value"""
    data, _ = create_store({"m": {}, "items": []})

    data["m"].answer = 42
    assert data["m"]["answer"] == 42

    with pytest.raises(AttributeError):
        data["items"].foo = 1


def test_negative_index_read_and_write():
    """list store 负索引读写与正索引等价（信号表用正索引）"""
    data, _ = create_store({"items": ["a", "b", "c"]})

    assert data["items"][-1] == "c"
    data["items"][-1] = "C"
    assert data["items"][2] == "C"

    runs = []
    create_effect(lambda: runs.append(data["items"][-1]))
    data["items"][-1] = "Z"
    assert runs == ["C", "Z"], "负索引与正索引订阅同一路径"


def test_wholesale_replacement_changes_wrapper_identity():
    """整体替换容器：wrapper 身份变化（旧代理解绑，新读取得到新代理）"""
    data, _ = create_store({"items": [{"id": 1, "n": 1}]})

    first = data["items"][0]
    data["items"][0] = {"id": 1, "n": 2}

    second = data["items"][0]
    assert second is not first, "整体替换应产生新的子代理身份"
    assert second["n"] == 2
    assert second is data["items"][0], "替换后身份仍然稳定"


def test_wholesale_replacement_notifies_deep_subscribers():
    """整体替换容器：其后代路径的订阅者也会被通知并读到新数据"""
    data, _ = create_store({"item": {"n": 1}})

    runs = []
    create_effect(lambda: runs.append(data["item"]["n"]))

    data["item"] = {"n": 2}
    assert runs == [1, 2], "深层订阅者应被通知"

    data["item"] = {"n": 3}
    assert runs == [1, 2, 3]


# ============================================================
# T4.6：子代理失效边界 / 键名与方法名冲突
# ============================================================


def test_child_proxy_invalid_after_parent_replacement():
    """父容器整体替换后：已持有子代理读取为脱离快照，写入被禁止"""
    data, _ = create_store({"item": {"n": 1}})
    child = data["item"]
    assert child["n"] == 1

    data["item"] = {"n": 2}

    assert child.is_detached is True
    assert child["n"] == 1, "读取返回脱离快照（不静默跟随新容器）"
    with pytest.raises(RuntimeError, match="子代理已失效"):
        child["n"] = 3
    # 通过父 store 重新读取得到可用的新代理
    assert data["item"]["n"] == 2
    assert data["item"].is_detached is False


def test_child_proxy_invalid_after_key_delete():
    data, _ = create_store({"item": {"n": 1}})
    child = data["item"]

    del data["item"]

    assert child.is_detached is True
    with pytest.raises(RuntimeError, match="子代理已失效"):
        del child["n"]


def test_child_proxy_invalid_after_list_structural_change():
    """列表 insert/remove 导致 index 位移：旧 index 子代理失效（写入禁止）"""
    data, _ = create_store({"items": [{"id": 1}, {"id": 2}]})
    first = data["items"][0]

    data["items"].insert(0, {"id": 0})

    assert first.is_detached is True
    assert first["id"] == 1, "旧代理读取为脱离快照"
    with pytest.raises(RuntimeError, match="子代理已失效"):
        first["id"] = 9
    assert data["items"][1]["id"] == 1


def test_reconcile_keeps_child_proxy_when_container_preserved():
    """reconcile 原地更新（容器类型不变、未重排）：已持有的子代理保持有效"""
    data, set_data = create_store({"item": {"n": 1}})
    child = data["item"]

    set_data(reconcile({"item": {"n": 2}}))

    assert child["n"] == 2
    assert data["item"] is child


def test_root_replacement_keeps_root_proxy_but_invalidates_children():
    """set_store(整表替换)：根代理继续有效，旧子代理失效"""
    data, set_data = create_store({"item": {"n": 1}})
    child = data["item"]

    set_data({"item": {"n": 2}})

    assert data["item"]["n"] == 2
    assert child["n"] == 1
    with pytest.raises(RuntimeError, match="子代理已失效"):
        child["n"] = 3


def test_unwrap_is_escape_hatch_for_stale_proxy():
    """unwrap 是显式逃逸口：返回旧 raw，不做失效检查"""
    data, _ = create_store({"item": {"n": 1}})
    child = data["item"]
    data["item"] = {"n": 2}

    assert unwrap(child) == {"n": 1}


def test_store_key_conflicts_with_methods_use_getitem():
    """键名与方法名冲突：属性读取命中方法，同名键走 store[key]（T4.6 文档化）"""
    data, _ = create_store({"items": [1, 2], "get": "v", "keys": "k"})

    assert callable(data.items)  # 属性读取命中代理方法
    assert list(data["items"]) == [1, 2]
    assert data["get"] == "v"
    assert data["keys"] == "k"

    # 写入仍按键写入（不与方法冲突）
    data.items = [3]
    assert list(data["items"]) == [3]
