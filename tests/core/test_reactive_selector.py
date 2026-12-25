"""测试 SolidJS 风格 create_selector：key 化选择原语"""

import pytest

from lyncui import create_effect, create_signal
from lyncui.core import batch, create_root, create_selector


def _subscribe(selector, key, runs):
    """创建一个只订阅 key 选中态的 effect，命中时记录 key"""

    def run():
        selector(key)
        runs.append(key)

    create_effect(run)


def test_selector_basic_flip():
    """选中态翻转：旧 key False、新 key True"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    assert is_selected(1) is True
    assert is_selected(2) is False

    set_selected_id(2)
    assert is_selected(1) is False
    assert is_selected(2) is True


def test_selector_key_of_extractor():
    """key_of 自定义提取器：从条目提取 key"""
    todos = [{"id": 1, "text": "a"}, {"id": 2, "text": "b"}]
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id, key_of=lambda item: item["id"])

    assert is_selected(todos[0]) is True
    assert is_selected(todos[1]) is False

    set_selected_id(2)
    assert is_selected(todos[0]) is False
    assert is_selected(todos[1]) is True


def test_selector_none_means_nothing_selected():
    """source 为 None：未选中任何 key（对齐 Solid undefined 语义）"""
    selected_id, set_selected_id = create_signal(None)
    is_selected = create_selector(selected_id)

    assert is_selected(1) is False

    set_selected_id(1)
    assert is_selected(1) is True

    set_selected_id(None)
    assert is_selected(1) is False


def test_selector_only_old_and_new_key_rerun():
    """O(1) 粒度：50 个订阅者，切换选中只重跑旧/新两个 key 的订阅者"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    runs = []
    for i in range(50):
        _subscribe(is_selected, i, runs)

    assert runs == list(range(50)), "首跑每个 effect 各执行一次"

    runs.clear()
    set_selected_id(25)
    assert sorted(runs) == [1, 25], f"应只有旧/新 key 重跑，实际: {runs}"

    # 再切换：上轮的新 key（25）成为旧 key
    runs.clear()
    set_selected_id(7)
    assert sorted(runs) == [7, 25], f"应只有旧/新 key 重跑，实际: {runs}"

    # 取消选中：只有旧 key 重跑
    runs.clear()
    set_selected_id(None)
    assert runs == [7], f"取消选中应只有旧 key 重跑，实际: {runs}"


def test_selector_equal_key_from_extra_dep_no_notify():
    """source 因额外依赖重跑但 key 未变：等值短路，零通知"""
    key, set_key = create_signal(2)
    tick, set_tick = create_signal(0)

    def source():
        tick()  # 额外依赖：tick 变化会重跑内部驱动 effect
        return key()

    is_selected = create_selector(source)
    runs = []
    _subscribe(is_selected, 2, runs)
    runs.clear()

    set_tick(1)
    assert runs == [], "key 未变不应通知任何订阅者"

    set_key(3)
    assert runs == [2], "key 变化时旧 key 订阅者重跑"


def test_selector_same_value_write_zero_notify():
    """写入相同选中值：signal 层等值短路，零通知"""
    selected_id, set_selected_id = create_signal(2)
    is_selected = create_selector(selected_id)
    runs = []
    _subscribe(is_selected, 2, runs)
    runs.clear()

    set_selected_id(2)
    assert runs == []


def test_selector_read_outside_tracking():
    """非 tracking 读取：直接返回当前值（内部 effect 驱动节点更新）"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    assert is_selected(1) is True
    assert is_selected(2) is False

    set_selected_id(2)
    assert is_selected(2) is True
    assert is_selected(1) is False


def test_selector_batch_single_notification():
    """batch 中切换选中：订阅了旧/新两个 key 的 effect 在同一批只执行一次"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)
    runs = []

    def run():
        is_selected(1)
        is_selected(2)
        runs.append(1)

    create_effect(run)
    runs.clear()

    with batch():
        set_selected_id(2)
    assert runs == [1], f"batch 内应只触发一次，实际: {runs}"


def test_selector_dispose_stops_updates():
    """dispose()：内部 effect 销毁，选中态冻结"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    assert is_selected(1) is True
    is_selected.dispose()

    set_selected_id(2)
    assert is_selected(1) is True, "销毁后旧值冻结"
    assert is_selected(2) is False, "销毁后新 key 不再被选中"


def test_selector_disposed_with_owner():
    """owner dispose 级联清理：create_root 销毁后选择器停止更新"""
    selected_id, set_selected_id = create_signal(1)
    holder = {}

    def setup():
        holder["sel"] = create_selector(selected_id)

    dispose = create_root(setup)
    is_selected = holder["sel"]

    assert is_selected(1) is True
    assert is_selected(2) is False

    dispose()
    set_selected_id(2)
    assert is_selected(1) is True
    assert is_selected(2) is False


def test_selector_unhashable_key_raises():
    """不可哈希 key：显式 TypeError（消费侧与 source 侧）"""
    selected_id, _ = create_signal("a")
    is_selected = create_selector(selected_id)

    with pytest.raises(TypeError, match="可哈希"):
        is_selected(["unhashable"])

    # source 直接返回不可哈希值时，创建阶段即失败
    bad_source, _ = create_signal(["unhashable"])
    with pytest.raises(TypeError, match="可哈希"):
        create_selector(bad_source)


def test_selector_invalid_args():
    """参数校验：source / key_of 必须可调用"""
    with pytest.raises(TypeError, match="source"):
        create_selector(123)  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="key_of"):
        create_selector(lambda: 1, key_of=123)  # type: ignore[arg-type]


def test_selector_repr():
    """repr 展示已创建的 key 节点数"""
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)

    is_selected(1)
    is_selected(2)
    assert "keys=2" in repr(is_selected)


# ============================================================
# T4.6：节点淘汰 / 重置（流式 id 场景）
# ============================================================


def test_node_count_tracks_lazily_created_keys():
    selected_id, _ = create_signal(1)
    is_selected = create_selector(selected_id)

    assert is_selected.node_count == 0
    is_selected(1)
    is_selected(2)
    assert is_selected.node_count == 2

    is_selected(1)  # 已存在的 key 不新增
    assert is_selected.node_count == 2


def test_discard_releases_single_key_and_rebuilds_on_read():
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)
    is_selected(1)
    is_selected(2)
    assert is_selected.node_count == 2

    is_selected.discard(2)
    assert is_selected.node_count == 1
    assert is_selected(2) is False, "淘汰后重读按当前选中态重建"

    set_selected_id(2)
    assert is_selected(2) is True
    assert is_selected(1) is False


def test_clear_drops_all_nodes_and_keeps_current_selection():
    selected_id, set_selected_id = create_signal(1)
    is_selected = create_selector(selected_id)
    for key in range(10):
        is_selected(key)
    assert is_selected.node_count == 10

    is_selected.clear()
    assert is_selected.node_count == 0
    assert is_selected(1) is True
    assert is_selected(0) is False

    set_selected_id(0)
    assert is_selected(0) is True
    assert is_selected(1) is False
