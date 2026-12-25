"""
响应式系统完整演示 —— 一个文件看懂 lyncui 响应式（SolidJS 风格）

Part 1  基础原语   create_signal / create_memo / create_effect
Part 2  组件绑定   getter 传入组件自动订阅 / bind() 显式绑定 / unmount 自动清理
Part 3  on() 监听  收窄依赖 + 新旧值 + defer 惰性（≈ Vue watch）
Part 4  工具函数   batch / untrack / is_reactive
Part 5  窗口实战   计数器：signal → memo → UI 一条链

运行：
    python examples/core/demo_reactive.py             # 控制台演示 + GUI 窗口
    python examples/core/demo_reactive.py --no-gui    # 仅控制台演示
"""

import sys

from lyncui.core import (
    batch,
    bind,
    create_effect,
    create_memo,
    create_signal,
    is_reactive,
    on,
    untrack,
)
from lyncui.ui import Button, Column, Text, Window

# ═══════════════════════════════════════════════════════════
#  Part 1: 基础原语
# ═══════════════════════════════════════════════════════════


def example_1_signal():
    print("=" * 60)
    print("示例 1: create_signal —— 独立响应式状态")
    print("=" * 60)

    # 返回 (getter, setter) 元组：读用函数调用，写用 setter
    count, set_count = create_signal(0)
    name, set_name = create_signal("Alice")

    print(f"  初始: count={count()}, name={name()!r}")

    set_count(10)
    set_name("Bob")
    print(f"  写入后: count={count()}, name={name()!r}")

    # .update(updater)：基于旧值更新
    set_count.update(lambda c: c + 5)
    print(f"  update(+5) 后: count={count()}")
    print("[OK] signal 演示完成\n")


def example_2_memo():
    print("=" * 60)
    print("示例 2: create_memo —— 派生状态（懒加载 + 缓存）")
    print("=" * 60)

    count, set_count = create_signal(2)

    double = create_memo(lambda: count() * 2)
    quadruple = create_memo(lambda: double() * 2)  # 链式依赖自动追踪

    print(f"  count={count()}, double={double()}, quadruple={quadruple()}")

    set_count(3)
    print(f"  set_count(3) 后: double={double()}, quadruple={quadruple()}")

    print(f"  再次读取 quadruple（使用缓存，不重算）: {quadruple()}")
    print("[OK] memo 演示完成\n")


def example_3_multi_and_conditional():
    print("=" * 60)
    print("示例 3: 多依赖 与 条件逻辑")
    print("=" * 60)

    first, set_first = create_signal("John")
    last, set_last = create_signal("Doe")
    full_name = create_memo(lambda: f"{first()} {last()}")  # 追踪两个信号

    count, set_count = create_signal(5)
    parity = create_memo(lambda: "even" if count() % 2 == 0 else "odd")

    print(f"  {full_name()}，{count()} is {parity()}")

    set_first("Jane")
    set_count(10)
    print(f"  更新后: {full_name()}，{count()} is {parity()}")
    print("[OK] 多依赖/条件演示完成\n")


def example_4_effect():
    print("=" * 60)
    print("示例 4: create_effect —— 副作用与清理")
    print("=" * 60)

    count, set_count = create_signal(0)
    logs = []

    # 创建即执行一次；读取了 count，依赖变化时自动重跑；返回 cleanup 用于停止
    cleanup = create_effect(lambda: logs.append(f"count={count()}"))
    print(f"  创建即执行: {logs}")

    set_count(1)
    print(f"  变化后: {logs}")

    cleanup()
    set_count(2)
    print(f"  cleanup() 后 set_count(2): {logs}（不再增长）")

    # fn 返回的函数是清理函数：每次重跑前与停止时执行
    timers = []

    def setup_timer():
        timers.append(f"setup({count()})")

        def teardown():
            timers.append(f"teardown({count()})")

        return teardown

    stop = create_effect(setup_timer)
    set_count(3)
    stop()
    print(f"  清理函数执行时机: {timers}")
    print("[OK] effect 演示完成\n")


# ═══════════════════════════════════════════════════════════
#  Part 2: 组件绑定
# ═══════════════════════════════════════════════════════════


def example_5_auto_bind():
    print("=" * 60)
    print("示例 5: getter 传入组件 —— 自动订阅（最常用）")
    print("=" * 60)

    name, set_name = create_signal("王小明")
    level, set_level = create_signal(3)
    level_display = create_memo(lambda: f"等级: {'⭐' * level()}")

    # signal / memo 的 getter 直接赋给组件属性，框架自动创建订阅
    name_label = Text(text=name, font_size=20, strong=True)
    level_label = Text(text=level_display, font_size=14)
    static_label = Text(text="我是静态文本", font_size=14)  # 静态值不订阅

    print(f"  姓名: {name_label.text}")
    # GUI 文本保留 ⭐（DirectWrite 可渲染）；控制台用 ASCII 替代，避免 GBK 编码错误
    level_console = level_label.text.replace("⭐", "*")
    print(f"  {level_console}")
    print(f"  {static_label.text}")

    set_name("李雷")
    set_level(5)
    print("  --- 信号更新后 ---")
    print(f"  姓名: {name_label.text}")
    level_console = level_label.text.replace("⭐", "*")
    print(f"  {level_console}")
    print(f"  {static_label.text}（静态值保持不变）")
    print("[OK] 自动订阅演示完成\n")


def example_6_unmount_cleanup():
    print("=" * 60)
    print("示例 6: 组件 unmount 自动取消订阅")
    print("=" * 60)

    count, set_count = create_signal(0)
    label = Text(text=count, font_size=18)

    print(f"  初始: {label.text}")

    set_count(1)
    print(f"  更新: {label.text}")

    label.unmount()
    set_count(999)
    print(f"  unmount 后 set_count(999): {label.text}（保持不变，不再响应）")
    print("[OK] unmount 清理演示完成\n")


def example_7_bind_api():
    print("=" * 60)
    print("示例 7: bind() 显式绑定 —— 任意属性 / 运行时切换信号源")
    print("=" * 60)

    count, set_count = create_signal(0)
    font_size, set_font_size = create_signal(14)
    comp = Text(text="等待中...", font_size=14)

    # 显式桥接多个属性，返回解绑函数
    unbind = bind(comp, text=count, font_size=font_size)
    print(f"  bind 后: text={comp.text!r}, font_size={comp.font_size}")

    set_count(5)
    set_font_size(20)
    print(f"  更新后: text={comp.text!r}, font_size={comp.font_size}")

    # 解绑后不再响应；也可重新 bind 到别的信号实现运行时切换
    unbind()
    set_count(99)
    print(f"  unbind 后 set_count(99): text={comp.text!r}（保持不变）")

    other, set_other = create_signal("新信号源")
    bind(comp, text=other)
    print(f"  重新绑定 other: text={comp.text!r}")
    set_other("切换成功")
    print(f"  set_other 后: text={comp.text!r}")
    print("[OK] bind() 演示完成\n")


# ═══════════════════════════════════════════════════════════
#  Part 3: on() 监听
# ═══════════════════════════════════════════════════════════


def example_8_on_basic():
    print("=" * 60)
    print("示例 8: on() 监听 —— 即时 与 defer 惰性（≈ Vue watch）")
    print("=" * 60)

    count, set_count = create_signal(0)

    # 即时：首轮执行一次（prev 为 None），之后每次变化触发
    create_effect(on(count, lambda v, prev, pv: print(f"  [即时] count: {prev} -> {v}")))
    set_count(5)

    # defer=True：首轮只记录初始值不回调（≈ Vue watch 默认行为），
    # 第二次触发时 prev_input 即创建时的初始值
    create_effect(
        on(count, lambda v, prev, pv: print(f"  [defer] count: {prev} -> {v}"), defer=True)
    )
    print("  （[defer] 创建后未触发 —— 首跳）")
    set_count(9)
    print("[OK] on() 基础演示完成\n")


def example_9_on_prev_multi():
    print("=" * 60)
    print("示例 9: on() 进阶 —— prev_value 链 与 多源监听")
    print("=" * 60)

    count, set_count = create_signal(1)

    def on_change(value, prev_input, prev_result):
        # prev_result 是上次 on_change 的返回值（首轮为 None）
        print(f"  value={value}, prev_input={prev_input}, prev_result={prev_result}")
        return value * 2  # 返回值成为下一次触发的 prev_value

    create_effect(on(count, on_change))
    set_count(2)  # prev_result = 2（首轮返回 1*2）
    set_count(3)  # prev_result = 4

    # 多源：任一变化触发，input / prev_input 为列表
    width, set_width = create_signal(100)
    height, set_height = create_signal(50)
    create_effect(
        on([width, height], lambda size, prev, pv: print(f"  尺寸: {prev} -> {size}"))
    )
    set_width(120)

    print("[OK] on() 进阶演示完成\n")


def example_10_on_narrow_cleanup():
    print("=" * 60)
    print("示例 10: on() 依赖收窄 与 清理函数")
    print("=" * 60)

    count, set_count = create_signal(0)
    keyword, set_keyword = create_signal("初始")

    # 依赖收窄：effect 只依赖 count；fn 内读 keyword 不建立依赖
    stop_narrow = create_effect(
        on(count, lambda v, prev, pv: print(f"  count={v}, keyword={keyword()!r}"))
    )
    set_keyword("更新")  # 不触发（依赖已收窄）
    set_count(1)  # 触发，且读到最新 keyword
    stop_narrow()  # 停止，避免下面清理演示的写入再次触发

    # fn 返回的函数成为清理函数：每次重跑前与 stop 时执行
    logs = []

    def watch(value, prev_input, prev_value):
        logs.append(f"监听 {value}")

        def cleanup():
            logs.append(f"清理 {value}")

        return cleanup

    stop = create_effect(on(count, watch))
    set_count(2)
    stop()
    set_count(3)
    print(f"  清理时机记录: {logs}")
    print("[OK] on() 收窄/清理演示完成\n")


def example_11_on_component():
    print("=" * 60)
    print("示例 11: 组件内 on() —— unmount 自动清理")
    print("=" * 60)

    count, set_count = create_signal(0)
    label = Text(text="点击次数: 0")

    # 组件内监听信号：回调写入组件属性，随组件 unmount 自动停止
    def sync_label(value, prev_input, prev_value):
        label.text = f"点击次数: {value}"

    label.create_effect(on(count, sync_label, defer=True))

    set_count(1)
    set_count(5)
    print(f"  label.text = {label.text!r}")

    label.unmount()
    set_count(99)
    print(f"  unmount 后 set_count(99): {label.text!r}（不再更新）")
    print("[OK] 组件内 on() 演示完成\n")


# ═══════════════════════════════════════════════════════════
#  Part 4: 工具函数
# ═══════════════════════════════════════════════════════════


def example_12_batch_untrack():
    print("=" * 60)
    print("示例 12: batch 批量更新 与 untrack 无追踪读取")
    print("=" * 60)

    count, set_count = create_signal(0)
    name, set_name = create_signal("Alice")
    logs = []

    create_effect(on(count, lambda v, prev, pv: logs.append(v), defer=True))
    with batch():
        set_count(1)
        set_count(2)
        set_name("Bob")
    print(f"  batch 内写 2 次 count，effect 只在退出时触发一次: {logs}")

    # untrack：读取响应式值但不建立依赖 —— 无依赖的 effect 创建后不再重跑
    snapshots = []
    create_effect(lambda: snapshots.append(untrack(count)))
    print(f"  创建时记录: {snapshots}")

    set_count(3)
    print(f"  set_count(3) 后（无依赖不再重跑）: {snapshots}")
    print("[OK] 工具函数演示完成\n")


def example_13_is_reactive():
    print("=" * 60)
    print("示例 13: is_reactive 识别响应式值")
    print("=" * 60)

    count, set_count = create_signal(0)
    double = create_memo(lambda: count() * 2)

    print(f"  count (Signal):       is_reactive={is_reactive(count)}")
    print(f"  double (Memo):        is_reactive={is_reactive(double)}")
    print(f"  'Hello' (字符串):     is_reactive={is_reactive('Hello')}")
    print(f"  lambda: 1 (普通函数): is_reactive={is_reactive(lambda: 1)}")
    print()
    print("  组件属性绑定正是靠这套标识自动创建订阅：getter 传给组件即可")
    print("[OK] 响应式标识演示完成\n")


# ═══════════════════════════════════════════════════════════
#  Part 5: 窗口实战
# ═══════════════════════════════════════════════════════════


def create_demo_window():
    count, set_count = create_signal(0)
    double = create_memo(lambda: count() * 2)

    window = Window(
        title="响应式演示 - 计数器",
        width=450,
        height=280,
        children=[
            Column(
                padding=24,
                spacing=16,
                children=[
                    Text(text="计数器示例", font_size=24, strong=True),
                    Text(text=count, font_size=24),  # signal 绑定：点击自动更新
                    Text(text=double, color="info", font_size=16),  # memo 派生
                    Button(
                        text="+1",
                        type="primary",
                        on_click=lambda e: set_count(count() + 1),
                    ),
                ],
            )
        ],
    )
    return window


def demo_window():
    print("=" * 60)
    print("Part 5: 窗口实战 —— 计数器（signal → memo → UI 一条链）")
    print("=" * 60)

    create_demo_window().run()


# ═══════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════


def main(run_window: bool = True):
    print()
    print("=" * 60)
    print("lyncui 响应式系统演示 —— 一个文件看懂响应式")
    print("=" * 60)
    print()

    print(">>> Part 1: 基础原语（create_signal / create_memo / create_effect）\n")
    example_1_signal()
    example_2_memo()
    example_3_multi_and_conditional()
    example_4_effect()

    print(">>> Part 2: 组件绑定（getter 自动订阅 / bind() / 生命周期清理）\n")
    example_5_auto_bind()
    example_6_unmount_cleanup()
    example_7_bind_api()

    print(">>> Part 3: on() 监听（收窄依赖 / 新旧值 / defer 惰性）\n")
    example_8_on_basic()
    example_9_on_prev_multi()
    example_10_on_narrow_cleanup()
    example_11_on_component()

    print(">>> Part 4: 工具函数（batch / untrack / is_reactive）\n")
    example_12_batch_untrack()
    example_13_is_reactive()

    print("=" * 60)
    print("控制台演示全部完成！")
    print("=" * 60)
    print()
    print("核心要点：")
    print("  1. create_signal 返回 (getter, setter)，用 count() 读、set_count(x) 写")
    print("  2. getter 直接传给组件属性即可自动订阅，unmount 自动清理")
    print("  3. create_effect(fn) ≈ Vue watchEffect；create_effect(on(dep, fn, defer=True)) ≈ Vue watch")
    print("  4. 派生数据用 create_memo（有缓存），不要用 effect 手动同步")
    print("  5. 组件内用 self.create_effect(...) / self.create_effect(on(...))，随 unmount 清理")

    if run_window:
        print()
        print("启动窗口演示（关闭窗口即结束）...")
        demo_window()
    else:
        print()
        print("（--no-gui 模式：跳过 Part 5 窗口演示）")


if __name__ == "__main__":
    main(run_window="--no-gui" not in sys.argv)
