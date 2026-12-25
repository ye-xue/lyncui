"""
演示事件循环的优先级功能

展示不同优先级的任务如何按顺序执行
"""

from lyncui.core import EventLoop, TaskPriority


def main():
    print("=" * 60)
    print("事件循环优先级功能演示")
    print("=" * 60)

    loop = EventLoop()
    execution_log = []

    # 模拟不同优先级的任务
    print("\n1. 提交各种优先级的任务...")

    # 低优先级：后台数据预加载
    loop.post_event(lambda: execution_log.append("[L] 后台数据预加载完成"), TaskPriority.LOW)

    # 普通优先级：UI更新
    loop.post_event(lambda: execution_log.append("[N] UI界面更新"), TaskPriority.NORMAL)

    # 高优先级：用户点击事件
    loop.post_event(lambda: execution_log.append("[H] 用户点击按钮"), TaskPriority.HIGH)

    # 立即执行：紧急错误处理
    loop.post_event(lambda: execution_log.append("[!] 紧急错误处理"), TaskPriority.IMMEDIATE)

    # 空闲优先级：日志记录
    loop.post_event(lambda: execution_log.append("[I] 记录操作日志"), TaskPriority.IDLE)

    # 再添加一些同优先级的任务来测试FIFO
    loop.post_event(lambda: execution_log.append("[N] UI动画更新"), TaskPriority.NORMAL)

    loop.post_event(lambda: execution_log.append("[H] 用户滚动列表"), TaskPriority.HIGH)

    print(f"   已提交 {len(execution_log) + 7} 个任务（实际提交了7个）")

    print("\n2. 按优先级处理任务...")
    count = loop.process_events()
    print(f"   处理了 {count} 个任务\n")

    print("3. 任务执行顺序：")
    print("-" * 60)
    for i, log in enumerate(execution_log, 1):
        print(f"   {i}. {log}")
    print("-" * 60)

    print("\n4. 优先级说明：")
    print("   [!] IMMEDIATE (0) - 立即执行，最高优先级")
    print("   [H] HIGH (1)      - 高优先级，用户交互事件")
    print("   [N] NORMAL (2)    - 普通优先级，一般UI更新（默认）")
    print("   [L] LOW (3)       - 低优先级，后台任务")
    print("   [I] IDLE (4)      - 空闲优先级，最低优先级")

    print("\n5. 关键特性：")
    print("   [x] 高优先级任务先于低优先级任务执行")
    print("   [x] 同优先级任务按FIFO（先进先出）顺序执行")
    print("   [x] 使用最小堆（heapq）实现高效的优先级队列")
    print("   [x] 线程安全，支持并发提交任务")

    print("\n" + "=" * 60)
    print("演示完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
