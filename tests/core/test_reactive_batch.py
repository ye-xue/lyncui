"""测试响应式系统新增功能

验证 batch 批量更新、untrack 取消追踪、循环依赖检测、异常回滚等
"""

import threading

from lyncui import create_effect, create_memo, create_signal
from lyncui.core import is_reactive
from lyncui.core.reactive import batch, untrack

# ============================================================
# batch 批量更新
# ============================================================


def test_batch_multiple_signals():
    """batch 中修改多个 signal，effect 只执行一次"""
    count, set_count = create_signal(0)
    name, set_name = create_signal("")

    results = []
    create_effect(lambda: results.append((count(), name())))

    with batch():
        set_count(1)
        set_name("hello")

    # effect 初始执行一次，batch 退出后再执行一次（共 2 次）
    assert len(results) == 2
    assert results[0] == (0, "")
    assert results[1] == (1, "hello")


def test_batch_same_signal_multiple_sets():
    """batch 中多次设置同一个 signal，只拿最终值通知"""
    count, set_count = create_signal(0)

    values = []
    create_effect(lambda: values.append(count()))

    with batch():
        set_count(1)
        set_count(2)
        set_count(3)

    assert values == [0, 3], f"预期 [0, 3]，实际 {values}"


def test_batch_nested():
    """嵌套 batch，最外层退出后才统一通知"""
    count, set_count = create_signal(0)

    values = []
    create_effect(lambda: values.append(count()))

    with batch():
        set_count(1)
        with batch():
            set_count(2)
        set_count(3)

    assert values == [0, 3], f"嵌套 batch 预期 [0, 3]，实际 {values}"


def test_batch_memo():
    """batch 中修改 signal，memo 只在求出最终值时才计算"""
    a, set_a = create_signal(1)
    b, set_b = create_signal(2)
    c = create_memo(lambda: a() + b())

    results = []
    create_effect(lambda: results.append(c()))

    with batch():
        set_a(10)
        set_b(20)

    assert results == [3, 30], f"预期 [3, 30]，实际 {results}"


def test_batch_outside_normal():
    """batch 外正常单次修改，依旧每次触发"""
    count, set_count = create_signal(0)

    values = []
    create_effect(lambda: values.append(count()))

    set_count(10)
    set_count(20)

    assert values == [0, 10, 20], f"预期 [0, 10, 20]，实际 {values}"


def test_batch_no_changes():
    """空 batch 不产生副作用"""
    count, set_count = create_signal(42)

    values = []
    create_effect(lambda: values.append(count()))

    with batch():
        pass

    assert values == [42], f"预期 [42]，实际 {values}"


# ============================================================
# untrack 取消依赖追踪
# ============================================================


def test_untrack_basic():
    """untrack 读取时不建立依赖"""
    count, set_count = create_signal(0)

    values = []
    create_effect(lambda: values.append(untrack(count)))

    values.clear()

    set_count(1)
    set_count(2)

    assert len(values) == 0, f"untrack 后不应触发 effect，实际 {values}"


def test_untrack_mixed():
    """untrack 和普通读取混合使用"""
    a, set_a = create_signal(0)
    b, set_b = create_signal(0)

    tracked = []
    untracked = []

    create_effect(lambda: (tracked.append(a()), untracked.append(untrack(b))))

    tracked.clear()
    untracked.clear()

    # 修改 a（被追踪），trigger effect
    set_a(1)
    assert len(tracked) == 1
    assert len(untracked) == 1

    # 修改 b（untrack），不 trigger
    set_b(2)
    assert len(tracked) == 1, "b 变化不应触发"
    assert len(untracked) == 1


def test_untrack_memo():
    """untrack 读取 memo 时不建立依赖"""
    a, set_a = create_signal(0)
    double = create_memo(lambda: a() * 2)

    values = []
    create_effect(lambda: values.append((a(), untrack(double))))

    values.clear()

    set_a(5)
    assert len(values) == 1
    assert values[0] == (5, 10)


def test_untrack_no_effect():
    """untrack 在 effect 外调用不影响全局 context"""
    count, set_count = create_signal(42)

    result = untrack(count)
    assert result == 42

    values = []
    create_effect(lambda: values.append(count()))
    assert values == [42]


# ============================================================
# 循环依赖检测
# ============================================================


def test_cycle_detection_simple():
    """简单的自引用循环依赖"""
    a, set_a = create_signal(1)

    try:
        c = create_memo(lambda: a() + c())
        c()
        assert False, "应抛出 RuntimeError"
    except RuntimeError:
        pass


def test_cycle_detection_indirect():
    """间接循环依赖 A→B→A"""
    x, set_x = create_signal(1)

    try:
        y = create_memo(lambda: x() + z())
        z = create_memo(lambda: x() + y())
        y()
        assert False, "应抛出 RuntimeError"
    except RuntimeError:
        pass


def test_cycle_no_false_positive():
    """正常的链式依赖不应触发循环检测"""
    a, set_a = create_signal(2)
    b = create_memo(lambda: a() * 3)
    c = create_memo(lambda: b() + 1)

    assert c() == 7

    set_a(5)
    assert c() == 16


# ============================================================
# 异常回滚
# ============================================================


def test_memo_exception_rollback():
    """memo 计算抛异常时，旧依赖保持不变"""
    a, set_a = create_signal(1)
    error_flag, set_error = create_signal(False)

    c = create_memo(lambda: a() // 0 if error_flag() else a() * 2)

    assert c() == 2

    set_error(True)
    try:
        c()
    except ZeroDivisionError:
        pass

    # 异常后，旧依赖应保持
    set_error(False)
    set_a(5)
    assert c() == 10

    set_a(3)
    assert c() == 6


def test_effect_exception_rollback():
    """effect 已成功执行后，再次抛异常时应回滚到旧依赖"""
    a, set_a = create_signal(1)
    b, set_b = create_signal(0)

    fail_next = [False]
    values = []

    def my_effect():
        values.append(a())
        if fail_next[0]:
            raise ValueError("effect error")
        values.append(b())

    create_effect(my_effect)

    # 修改 b，验证 effect 被触发（依赖正常）
    values.clear()
    set_b(100)
    assert values == [1, 100]

    # 让 effect 失败
    values.clear()
    fail_next[0] = True
    try:
        set_a(2)
    except ValueError:
        pass

    # 回滚后，旧的依赖（a, b）被恢复
    fail_next[0] = False
    values.clear()
    set_b(200)
    assert values == [2, 200]

    # 再验证 a 的依赖也保持
    values.clear()
    set_a(5)
    assert values == [5, 200]


# ============================================================
# is_reactive 兼容
# ============================================================


def test_is_reactive_compatibility():
    """batch 和 untrack 本身不是响应式值"""
    assert not is_reactive(batch)
    assert not is_reactive(untrack)


# ============================================================
# 综合场景
# ============================================================


def test_complex_scenario():
    """综合场景：多级链式 + batch"""
    price, set_price = create_signal(100)
    quantity, set_quantity = create_signal(2)
    discount, set_discount = create_signal(0.1)

    subtotal = create_memo(lambda: price() * quantity())
    total = create_memo(lambda: subtotal() * (1 - discount()))

    values = []
    create_effect(lambda: values.append(total()))

    with batch():
        set_price(200)
        set_quantity(3)
        set_discount(0.2)

    # 初始 total = 100*2*0.9 = 180，batch 后 total = 200*3*0.8 = 480
    assert values == [180, 480], f"预期 [180, 480]，实际 {values}"


# ============================================================
# Effect 异常隔离（❶）
# ============================================================


def test_effect_exception_isolation():
    """单个 effect 抛异常不影响同批次其他 effect 执行"""
    a, set_a = create_signal(0)
    results = []

    create_effect(lambda: results.append(("first", a())))

    def bad_effect():
        if a() >= 1:
            raise ValueError("boom")

    create_effect(bad_effect)
    create_effect(lambda: results.append(("third", a())))

    results.clear()
    set_a(1)  # bad_effect 抛异常，但 first/third 应正常执行

    assert ("first", 1) in results, f"first 应执行: {results}"
    assert ("third", 1) in results, f"third 应执行: {results}"


def test_batch_effect_exception_no_signal_loss():
    """batch 中 effect 抛异常时，其他 effect 仍执行，信号变更不丢失"""
    a, set_a = create_signal(0)
    b, set_b = create_signal(0)
    results = []

    create_effect(lambda: results.append(("a", a())))

    def bad_effect():
        _ = b()
        if b() >= 1:
            raise ValueError("boom")

    create_effect(bad_effect)
    create_effect(lambda: results.append(("b", b())))

    results.clear()
    with batch():
        set_a(1)
        set_b(1)

    assert ("a", 1) in results, f"a effect 应执行: {results}"
    assert ("b", 1) in results, f"b effect 应执行（信号未丢失）: {results}"


# ============================================================
# 反馈循环防护（❷）
# ============================================================


def test_feedback_loop_detection():
    """effect 写入自身依赖的信号触发反馈循环检测"""
    c, set_c = create_signal(0)

    try:
        create_effect(lambda: set_c(c() + 1))  # 读 c 写 c → 无限循环
        assert False, "应抛出 RuntimeError"
    except RuntimeError as e:
        assert "反馈循环" in str(e), f"错误信息不匹配: {e}"


def test_write_during_effect_deferred():
    """effect 执行期间的信号写入延迟到通知结束处理，不同步重入"""
    x, set_x = create_signal(0)
    y, set_y = create_signal(0)
    b_count = [0]

    # B: 依赖 x，不写
    create_effect(lambda: (b_count.__setitem__(0, b_count[0] + 1), x())[1])
    b_count[0] = 0

    # A: 依赖 y，写 x（不读 x → 无反馈）
    def a_effect():
        set_x(y())

    create_effect(a_effect)
    b_count[0] = 0

    set_y(5)  # A 重跑 → 写 x=5 → B 排队 → drain 阶段执行一次
    assert b_count[0] == 1, f"B 应执行 1 次（drain 阶段），实际 {b_count[0]}"


# ============================================================
# 主线程约束（❸）
# ============================================================


def test_set_value_main_thread_only():
    """set_value 在非主线程调用抛 AssertionError"""
    a, set_a = create_signal(0)
    errors = []

    def worker():
        try:
            set_a(1)
        except AssertionError as e:
            errors.append(str(e))

    t = threading.Thread(target=worker)
    t.start()
    t.join()

    assert len(errors) == 1, f"应抛 AssertionError，实际: {errors}"
    assert "main-thread only" in errors[0]


def test_get_value_main_thread_only():
    """signal getter 在非主线程调用抛 AssertionError"""
    a, _ = create_signal(0)
    errors = []

    def worker():
        try:
            a()
        except AssertionError as e:
            errors.append(str(e))

    t = threading.Thread(target=worker)
    t.start()
    t.join()

    assert len(errors) == 1, f"应抛 AssertionError，实际: {errors}"
    assert "main-thread only" in errors[0]


# ============================================================
# 执行顺序稳定性（❹）
# ============================================================


def test_effect_execution_order():
    """effect 按订阅注册顺序执行（插入序，非哈希序）"""
    a, set_a = create_signal(0)
    order = []

    create_effect(lambda: (order.append("first"), a())[1])
    create_effect(lambda: (order.append("second"), a())[1])
    create_effect(lambda: (order.append("third"), a())[1])

    order.clear()
    set_a(1)

    assert order == ["first", "second", "third"], f"执行顺序错误: {order}"


# ============================================================
# store 写入重入与毒化态恢复（2026-11-10 架构审查修复）
# ============================================================


def test_store_write_during_effect_deferred():
    """effect 内写 store（内部 batch 路径）不得同步重入通知循环"""
    from lyncui import create_store

    store, _set_store = create_store({"n": 0})
    s, set_s = create_signal(0)
    order = []

    create_effect(lambda: order.append(("store", store.n)))

    def writer():
        order.append(("start", s()))
        if s():
            store.n = 1
        order.append(("end", s()))

    create_effect(writer)
    order.clear()
    set_s(1)

    # store effect 必须在 writer 执行结束之后才运行（写入延迟入队，不同步重入）
    assert order == [("start", 1), ("end", 1), ("store", 1)], f"执行顺序错误: {order}"


def test_feedback_loop_recovery_clears_queue():
    """反馈循环 RuntimeError 后，无关信号的写入仍可正常通知（队列不毒化）"""
    a, set_a = create_signal(0)
    mode = [False]

    def eff():
        v = a()
        if mode[0]:
            set_a(v + 1)

    create_effect(eff)
    mode[0] = True
    try:
        set_a(1)
        assert False, "应抛出 RuntimeError"
    except RuntimeError:
        pass

    b, set_b = create_signal(0)
    hits = []
    create_effect(lambda: hits.append(b()))
    hits.clear()
    set_b(1)
    assert hits == [1], f"无关信号写入应正常通知，实际 {hits}"


# ============================================================
# setter API（❻）
# ============================================================


def test_setter_update_api():
    """setter.update(updater) 显式更新 API"""
    count, set_count = create_signal(0)

    set_count.update(lambda c: c + 1)
    assert count() == 1

    set_count.update(lambda c: c * 10)
    assert count() == 10


def test_setter_stores_callable_value():
    """setter 直接接受可调用值，不被误当作 updater 调用"""
    cb, set_cb = create_signal(None)

    def my_handler():
        return "called"

    set_cb(my_handler)
    assert cb() is my_handler  # 存入函数本身，而非调用结果
    assert cb()() == "called"  # 手动调用才执行


# ============================================================
# set_value 变更检测（❼）
# ============================================================


class _EqRaises:
    """__eq__ 抛异常的值类型（模拟 numpy 数组逐元素比较）"""

    def __eq__(self, other):
        raise ValueError("truth value is ambiguous")


def test_set_value_eq_exception_treated_as_changed():
    """__eq__ 抛异常时按"已变更"处理，不传播异常"""
    a, set_a = create_signal(_EqRaises())
    triggered = [0]

    create_effect(lambda: (triggered.__setitem__(0, triggered[0] + 1), a())[1])
    triggered[0] = 0

    set_a(_EqRaises())  # 不同对象，__eq__ 抛 ValueError → 按"已变更"处理
    assert triggered[0] == 1, f"应触发通知，实际 {triggered[0]}"


def test_set_value_is_short_circuit():
    """同一对象（is）直接跳过，不调用 __eq__，不触发通知"""
    eq_called = [0]

    class TrackedEq:
        def __eq__(self, other):
            eq_called[0] += 1
            return True

    obj = TrackedEq()
    a, set_a = create_signal(obj)
    triggered = [0]

    create_effect(lambda: (triggered.__setitem__(0, triggered[0] + 1), a())[1])
    triggered[0] = 0

    set_a(obj)  # 同一对象 → is 短路 → 不通知
    assert triggered[0] == 0, f"同一对象不应触发通知，实际 {triggered[0]}"
    assert eq_called[0] == 0, f"__eq__ 不应被调用，实际调用 {eq_called[0]} 次"


# ============================================================
# Owner 树与嵌套 Effect（❽）
# ============================================================


def test_nested_effect_parent_rerun_disposes_child():
    """父 effect 重新执行时，旧子 effect 被销毁，新子 effect 被创建"""
    outer_count = [0]
    inner_count = [0]
    outer_sig, set_outer = create_signal(0)
    inner_dep, set_inner_dep = create_signal(100)

    def outer_effect():
        _ = outer_sig()
        outer_count[0] += 1
        create_effect(lambda: (inner_count.__setitem__(0, inner_count[0] + 1), inner_dep())[1])

    create_effect(outer_effect)
    assert outer_count[0] == 1
    assert inner_count[0] == 1

    inner_count[0] = 0
    set_outer(1)  # 外层重跑 → 旧子销毁 → 新子创建执行
    assert outer_count[0] == 2, f"outer 应执行 2 次，实际 {outer_count[0]}"
    assert inner_count[0] == 1, f"新 inner 应执行 1 次，实际 {inner_count[0]}"

    # 旧子已销毁，新子响应 inner_dep
    inner_count[0] = 0
    set_inner_dep(200)
    assert inner_count[0] == 1, f"只有新子应执行 1 次，实际 {inner_count[0]}"


def test_nested_effect_no_zombie_subscription():
    """父 effect 重跑后，旧子 effect 不再响应信号变化（无僵尸订阅）"""
    sig, set_sig = create_signal(0)
    inner_exec = [0]
    outer_sig, set_outer = create_signal(0)

    def outer_effect():
        _ = outer_sig()
        create_effect(lambda: (inner_exec.__setitem__(0, inner_exec[0] + 1), sig())[1])

    create_effect(outer_effect)
    inner_exec[0] = 0

    set_outer(1)  # 重跑：旧子销毁，新子创建
    inner_exec[0] = 0

    set_sig(99)
    assert inner_exec[0] == 1, f"应只有 1 个子 effect 响应，实际 {inner_exec[0]}"


def test_nested_effect_cleanup_cascade():
    """父 effect dispose 时，子 effect 的 cleanup_fn 被级联调用"""
    child_cleanup = [0]
    parent_sig, set_parent = create_signal(0)

    def parent_effect():
        _ = parent_sig()

        def child_fn():
            return lambda: child_cleanup.__setitem__(0, child_cleanup[0] + 1)

        create_effect(child_fn)

    parent_cleanup = create_effect(parent_effect)
    set_parent(1)  # 重跑产生旧子（其 cleanup 应在 dispose 时调用）

    child_cleanup[0] = 0
    parent_cleanup()  # dispose 父 → 级联 dispose 子 → 子 cleanup_fn 调用

    assert child_cleanup[0] == 1, f"子 cleanup 应被调用 1 次，实际 {child_cleanup[0]}"
