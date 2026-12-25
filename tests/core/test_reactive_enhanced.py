"""测试增强的响应式系统
验证 create_signal, create_memo, create_effect 等功能
"""

from lyncui.core import create_effect, create_memo, create_signal


def test_signal_basic():
    """测试 create_signal 基本功能"""
    count, set_count = create_signal(0)
    values = []

    cleanup = create_effect(lambda: values.append(count()))

    set_count(1)
    set_count(2)
    set_count(3)

    assert values == [0, 1, 2, 3], f"Expected [0, 1, 2, 3], got {values}"

    # 测试取消订阅
    cleanup()
    set_count(4)
    assert len(values) == 4, "取消订阅后不应再收到通知"


def test_signal_type_safety():
    """测试 create_signal 类型安全"""
    count, set_count = create_signal(0)
    name, set_name = create_signal("test")
    items, set_items = create_signal([])

    c: int = count()
    n: str = name()
    i: list = items()

    assert c == 0
    assert n == "test"
    assert i == []


def test_memo_basic():
    """测试 create_memo 基本功能"""
    count, set_count = create_signal(0)
    double_count = create_memo(lambda: count() * 2)

    assert double_count() == 0

    set_count(5)
    assert double_count() == 10

    set_count(7)
    assert double_count() == 14


def test_memo_multiple_dependencies():
    """测试Memo多依赖"""
    a, set_a = create_signal(2)
    b, set_b = create_signal(3)
    sum_ab = create_memo(lambda: a() + b())

    assert sum_ab() == 5

    set_a(10)
    assert sum_ab() == 13

    set_b(20)
    assert sum_ab() == 30


def test_memo_chained():
    """测试Memo链式依赖"""
    count, set_count = create_signal(1)
    double = create_memo(lambda: count() * 2)
    quadruple = create_memo(lambda: double() * 2)

    assert quadruple() == 4

    set_count(3)
    assert double() == 6
    assert quadruple() == 12


def test_effect_basic():
    """测试Effect基本功能"""
    count, set_count = create_signal(0)
    effects = []

    cleanup = create_effect(lambda: effects.append(count()))

    assert len(effects) == 1, "Effect应该立即执行一次"
    assert effects[0] == 0

    set_count(1)
    assert len(effects) >= 2, "Effect应该追踪变化"

    cleanup()


def test_state_manager_batch():
    """测试批量更新"""
    count, set_count = create_signal(0)
    name, set_name = create_signal("Counter")

    from lyncui.core.reactive import batch

    update_count = 0

    def on_change():
        nonlocal update_count
        update_count += 1

    cleanup_effect = create_effect(lambda: (count(), name(), on_change()))

    # 重置计数
    update_count = 0

    # 批量更新
    with batch():
        set_count(10)
        set_name("Updated")

    assert update_count >= 1, "batch 后应触发 effect"

    cleanup_effect()


def test_state_manager_memo():
    """测试Memo组合"""
    first_name, set_first = create_signal("John")
    last_name, set_last = create_signal("Doe")
    full_name = create_memo(lambda: f"{first_name()} {last_name()}")

    assert full_name() == "John Doe"

    set_first("Jane")
    assert full_name() == "Jane Doe"


def test_signal_api():
    """测试Signal API完整性"""
    value, set_value = create_signal(0)

    assert callable(value), "getter应该是可调用对象"
    assert callable(set_value), "setter应该是可调用对象"
    assert value() == 0, "初始值应为0"

    set_value(42)
    assert value() == 42, "设置后值应为42"
