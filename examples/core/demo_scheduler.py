"""
帧调度阶段演示

展示 SchedulerBinding 的三阶段帧调度：
  TRANSIENT   — 动画 ticker 更新（pre-frame）
  PERSISTENT  — 布局 + 绘制
  POST_FRAME  — 帧后回调（测量、清理）

Part 1 — 基本阶段流转
  手动驱动帧生命周期，观察阶段变化

Part 2 — Transient 回调（动画 ticker）
  注册 transient 回调模拟动画 ticker，
  回调中重新注册自身以持续接收帧通知

Part 3 — Post-frame 回调
  帧结束后获取组件尺寸等一次性任务
"""

from lyncui.core.scheduler import SchedulerBinding


def main():
    print("=" * 60)
    print("帧调度阶段演示 (SchedulerBinding)")
    print("=" * 60)

    # ═══════════════════════════════════════════════════════
    #  Part 1: 基本阶段流转
    # ═══════════════════════════════════════════════════════
    print("\nPart 1: 基本阶段流转")
    print("-" * 40)

    scheduler = SchedulerBinding()
    print(f"  初始阶段: {scheduler.phase.name}")

    # TRANSIENT 阶段
    scheduler.handle_begin_frame(0.016)
    print(f"  handle_begin_frame() → {scheduler.phase.name}")

    # PERSISTENT 阶段
    scheduler.set_persistent_phase()
    print(f"  set_persistent_phase() → {scheduler.phase.name}")

    # POST_FRAME 阶段
    scheduler.handle_end_frame()
    print(f"  handle_end_frame() → {scheduler.phase.name}")

    print()
    print("  阶段流转: IDLE → TRANSIENT → PERSISTENT → POST_FRAME → IDLE")

    # ═══════════════════════════════════════════════════════
    #  Part 2: Transient 回调（动画 ticker）
    # ═══════════════════════════════════════════════════════
    print("\nPart 2: Transient 回调（动画 ticker）")
    print("-" * 40)

    scheduler2 = SchedulerBinding()
    tick_log = []
    max_ticks = 5

    def ticker(delta):
        """模拟动画 ticker：每帧执行，重新注册自身以持续接收帧通知"""
        tick_log.append(delta)
        if len(tick_log) < max_ticks:
            # Flutter 风格：ticker 在回调中重新注册自身
            scheduler2.add_transient_callback(ticker)

    scheduler2.add_transient_callback(ticker)

    # 模拟 5 帧渲染循环
    for i in range(max_ticks):
        delta = 0.016 + i * 0.001  # 模拟帧间隔微变
        scheduler2.handle_begin_frame(delta)
        scheduler2.set_persistent_phase()
        scheduler2.handle_end_frame()

    print(f"  Ticker 接收了 {len(tick_log)} 帧通知:")
    for i, dt in enumerate(tick_log):
        print(f"    Frame {i}: delta={dt:.3f}s")

    print()
    print("  关键特性:")
    print("    - transient 回调执行后自动清空")
    print("    - ticker 在回调中重新注册自身以持续接收帧通知")
    print("    - 这与 Flutter 的 scheduleFrameCallback 行为一致")

    # ═══════════════════════════════════════════════════════
    #  Part 3: Post-frame 回调
    # ═══════════════════════════════════════════════════════
    print("\nPart 3: Post-frame 回调")
    print("-" * 40)

    scheduler3 = SchedulerBinding()
    post_log = []

    def measure_component():
        """帧后测量组件尺寸（一次性任务）"""
        post_log.append("measure: component size = (200, 100)")

    def cleanup_animation():
        """帧后清理已完成的动画"""
        post_log.append("cleanup: removed completed animation")

    scheduler3.add_post_frame_callback(measure_component)
    scheduler3.add_post_frame_callback(cleanup_animation)

    # 模拟一帧
    scheduler3.handle_begin_frame(0.016)
    scheduler3.set_persistent_phase()
    # ... 布局和绘制 ...
    scheduler3.handle_end_frame()

    print("  Post-frame 回调执行结果:")
    for log in post_log:
        print(f"    {log}")

    # 验证回调已清空
    print(f"  帧后回调数量: {scheduler3.post_frame_callback_count} (已自动清空)")

    print()
    print("  关键特性:")
    print("    - post-frame 回调在帧结束后执行")
    print("    - 执行后自动清空，适合一次性任务")
    print("    - 常用于：布局测量、动画清理、状态同步")

    # ═══════════════════════════════════════════════════════
    #  总结
    # ═══════════════════════════════════════════════════════
    print("\n" + "=" * 60)
    print("总结")
    print("=" * 60)
    print()
    print("  SchedulerBinding 将每帧分为三个阶段：")
    print()
    print("  TRANSIENT  — 动画 ticker 更新")
    print("               回调自动清空，ticker 需重新注册自身")
    print("               对应 Flutter transientCallbacks")
    print()
    print("  PERSISTENT — 布局 + 绘制")
    print("               核心渲染阶段")
    print("               对应 Flutter persistentCallbacks")
    print()
    print("  POST_FRAME — 帧后回调")
    print("               一次性任务，执行后自动清空")
    print("               对应 Flutter postFrameCallbacks")
    print()
    print("  在 Window._on_paint 中的集成：")
    print("    1. scheduler.handle_begin_frame(delta)  → TRANSIENT")
    print("    2. animation_manager._process_frame()   → 动画更新")
    print("    3. layout + render                      → PERSISTENT")
    print("    4. scheduler.handle_end_frame()         → POST_FRAME")
    print()
    print("=" * 60)


if __name__ == "__main__":
    main()
