"""测试事件循环的优先级功能"""

from lyncui.core.event_loop import EventLoop, TaskPriority


def test_priority_ordering():
    """测试任务按优先级顺序执行"""
    loop = EventLoop()
    execution_order = []

    loop.post_event(lambda: execution_order.append("LOW"), TaskPriority.LOW)
    loop.post_event(lambda: execution_order.append("IMMEDIATE"), TaskPriority.IMMEDIATE)
    loop.post_event(lambda: execution_order.append("NORMAL"), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append("HIGH"), TaskPriority.HIGH)
    loop.post_event(lambda: execution_order.append("IDLE"), TaskPriority.IDLE)

    loop.process_events()

    expected_order = ["IMMEDIATE", "HIGH", "NORMAL", "LOW", "IDLE"]
    assert execution_order == expected_order, f"期望 {expected_order}, 实际 {execution_order}"


def test_fifo_within_same_priority():
    """测试同优先级任务按FIFO顺序执行"""
    loop = EventLoop()
    execution_order = []

    loop.post_event(lambda: execution_order.append(1), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append(2), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append(3), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append(4), TaskPriority.NORMAL)

    loop.process_events()

    expected_order = [1, 2, 3, 4]
    assert execution_order == expected_order, f"期望 {expected_order}, 实际 {execution_order}"


def test_mixed_priority_and_fifo():
    """测试混合优先级和FIFO顺序"""
    loop = EventLoop()
    execution_order = []

    loop.post_event(lambda: execution_order.append("N1"), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append("H1"), TaskPriority.HIGH)
    loop.post_event(lambda: execution_order.append("N2"), TaskPriority.NORMAL)
    loop.post_event(lambda: execution_order.append("H2"), TaskPriority.HIGH)
    loop.post_event(lambda: execution_order.append("I1"), TaskPriority.IMMEDIATE)

    loop.process_events()

    expected_order = ["I1", "H1", "H2", "N1", "N2"]
    assert execution_order == expected_order, f"期望 {expected_order}, 实际 {execution_order}"


def test_default_priority():
    """测试默认优先级为NORMAL"""
    loop = EventLoop()
    execution_order = []

    loop.post_event(lambda: execution_order.append("default"))
    loop.post_event(lambda: execution_order.append("high"), TaskPriority.HIGH)
    loop.post_event(lambda: execution_order.append("low"), TaskPriority.LOW)

    loop.process_events()

    expected_order = ["high", "default", "low"]
    assert execution_order == expected_order, f"期望 {expected_order}, 实际 {execution_order}"


def test_priority_enum_values():
    """测试优先级枚举值"""
    assert TaskPriority.IMMEDIATE == 0
    assert TaskPriority.HIGH == 1
    assert TaskPriority.NORMAL == 2
    assert TaskPriority.LOW == 3
    assert TaskPriority.IDLE == 4

    assert TaskPriority.IMMEDIATE < TaskPriority.HIGH
    assert TaskPriority.HIGH < TaskPriority.NORMAL
    assert TaskPriority.NORMAL < TaskPriority.LOW
    assert TaskPriority.LOW < TaskPriority.IDLE


def test_get_stats_with_priority():
    """测试统计信息包含优先级分布"""
    loop = EventLoop()

    loop.post_event(lambda: None, TaskPriority.HIGH)
    loop.post_event(lambda: None, TaskPriority.HIGH)
    loop.post_event(lambda: None, TaskPriority.NORMAL)
    loop.post_event(lambda: None, TaskPriority.NORMAL)
    loop.post_event(lambda: None, TaskPriority.NORMAL)
    loop.post_event(lambda: None, TaskPriority.LOW)

    stats = loop.get_stats()

    assert stats["queue_size"] == 6
    assert stats["priority_distribution"]["HIGH"] == 2
    assert stats["priority_distribution"]["NORMAL"] == 3
    assert stats["priority_distribution"]["LOW"] == 1
