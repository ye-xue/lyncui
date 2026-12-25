"""
组件生命周期示例

展示：
1. on_mount / on_unmount / before_mount 生命周期钩子
2. 响应式系统与生命周期的自动集成（create_effect 自动清理）
3. create_root + on_cleanup：脱离组件树的生命周期入口与显式 dispose_root()
"""

from lyncui.core import create_effect, create_memo, create_root, create_signal, on_cleanup, run_in_background
from lyncui.theme import theme_manager
from lyncui.ui import Button, Column, Container, Row, Show, SizedBox, Text, Window


class TimerComponent(Text):
    """
    定时器组件示例

    演示如何在 on_mount 中启动定时器，在 on_unmount 中停止
    """

    def __init__(self, **kwargs):
        super().__init__(text="Timer: 0", **kwargs)
        self.counter = 0
        self._timer_id = None

    def on_mount(self):
        print("[TimerComponent] Mounted - 启动定时器")

        window = self.get_root_window()
        if window is None:
            return

        def on_tick():
            self.counter += 1
            self.text = f"Timer: {self.counter}"
            self.request_repaint()

            if self._is_mounted:
                self._timer_id = window.timer_manager.set_timer(on_tick, 1000)

        self._timer_id = window.timer_manager.set_timer(on_tick, 1000)

    def on_unmount(self):
        print(f"[TimerComponent] Unmounted - 停止定时器 (counter={self.counter})")

        if self._timer_id:
            window = self.get_root_window()
            if window is not None:
                window.timer_manager.kill_timer(self._timer_id)
            self._timer_id = None


class ConnectionComponent(Text):
    """
    模拟外部连接组件

    演示如何管理外部资源（如WebSocket、API连接等）
    """

    def __init__(self, **kwargs):
        super().__init__(text="Status: Initializing...", type="warning", **kwargs)
        self.connected = False
        self.data_loaded = False

    def before_mount(self):
        print("[ConnectionComponent] Before Mount - 预加载数据...")

        import threading

        def preload():
            import time

            time.sleep(0.5)
            self.data_loaded = True
            print("[ConnectionComponent] 数据预加载完成！")

        thread = threading.Thread(target=preload, daemon=True)
        thread.start()

    def on_mount(self):
        print("[ConnectionComponent] Mounted - 建立连接...")

        def connect():
            import time

            while not self.data_loaded:
                time.sleep(0.1)

            time.sleep(0.5)
            return True

        run_in_background(
            fn=connect,
            on_complete=lambda _: self._on_connected(),
        )

    def _on_connected(self):
        self.connected = True
        self.text = "Status: Connected ✓"
        self.type = "success"
        self.request_repaint()
        print("[ConnectionComponent] 连接成功！")

    def on_unmount(self):
        print("[ConnectionComponent] Unmounted - 断开连接")

        if self.connected:
            self.connected = False
            print("[ConnectionComponent] 连接已断开")


class EffectCounterComponent(Container):
    """
    响应式 + 生命周期集成组件

    演示 create_effect 在 on_mount 时创建，on_unmount 时自动清理。
    视觉内容由 Container / Column / Text 组合，不手写 render / layout。
    """

    def __init__(self):
        effect_text = Text(text="effect 尚未运行", font_size=13, color="info")
        super().__init__(
            width=300,
            height=200,
            color=theme_manager.current_theme.bg_layout,
            border_color=theme_manager.current_theme.border,
            border_width=1,
            padding=16,
            child=Column(
                children=[
                    Text(text="Effect 计数器", font_size=14, strong=True),
                    SizedBox(height=8),
                    effect_text,
                ],
                spacing=0,
                cross_axis_align="start",
            ),
        )
        self.count, self.set_count = create_signal(0)
        self.effect_count = 0
        self._effect_text = effect_text

    def on_mount(self):
        print("[EffectCounterComponent] Mounted - 创建 effect")

        self.create_effect(lambda: self._on_count_change())

        print("[EffectCounterComponent] Effect created, will auto-cleanup on unmount")

    def _on_count_change(self):
        self.effect_count += 1
        current_count = self.count()
        print(f"[EffectCounterComponent] Count changed to {current_count} (effect executed {self.effect_count} times)")
        self._effect_text.text = f"effect 执行 {self.effect_count} 次（count = {current_count}）"

    def on_unmount(self):
        print(f"[EffectCounterComponent] Unmounting (effect was executed {self.effect_count} times)")


class RootScopePanel(Column):
    """create_root + on_cleanup：脱离组件树的生命周期入口

    - root 内创建的 effect / on_cleanup 全部归属独立的 root owner；
    - ``dispose_root()`` 级联清理，清理顺序：effect 清理 → root 清理；
    - 组件卸载时兜底 dispose（owner.dispose 幂等，不会重复清理）。
    """

    def __init__(self, **kwargs):
        super().__init__(spacing=6, **kwargs)
        self._count = None
        self._set_count = None
        self._dispose_root = None
        self._root_disposed = False
        self.status_text = Text(text="root scope 尚未创建", font_size=12, color="info")
        self.add_child(Text(text="create_root / on_cleanup", font_size=14, strong=True))
        self.add_child(
            Row(
                children=[
                    Button(text="更新全局 count", size="small", on_click=self._bump),
                    SizedBox(width=8),
                    Button(color='danger', variant='filled', text="dispose_root()（模拟离开页面）", size="small", on_click=self._dispose),
                ]
            )
        )
        self.add_child(self.status_text)

    def on_mount(self):
        self._setup_root()

    def _setup_root(self):
        count, set_count = create_signal(0)
        self._count = count
        self._set_count = set_count

        def watch():
            value = count()
            print(f"[RootScope] effect 运行: count={value}")
            on_cleanup(lambda: print("[RootScope] on_cleanup -> effect 清理"))
            self.status_text.text = f"effect 运行中：count = {value}（root owner）"

        def setup():
            create_effect(watch)
            on_cleanup(lambda: print("[RootScope] on_cleanup -> root 清理"))

        self._dispose_root = create_root(setup)
        self._root_disposed = False

    def _bump(self, event):
        if self._count is None:
            self._setup_root()
            return
        self._set_count(self._count() + 1)

    def _dispose(self, event):
        if self._dispose_root is not None and not self._root_disposed:
            self._dispose_root()
            self._root_disposed = True
            self.status_text.text = "root 已 dispose：effect 已停止，再更新 count 不会触发 effect"

    def on_unmount(self):
        if self._dispose_root is not None and not self._root_disposed:
            self._dispose_root()
            self._root_disposed = True


def create_demo_window():
    show_timer, set_show_timer = create_signal(True)
    show_connection, set_show_connection = create_signal(False)
    show_effect, set_show_effect = create_signal(False)

    effect_comp = EffectCounterComponent()

    window = Window(
        title="组件生命周期示例",
        width=500,
        height=500,
        children=[
            Column(
                children=[
                    Text(text="组件生命周期管理", font_size=24, strong=True),
                    SizedBox(height=30),
                    Row(
                        children=[
                            Button(
                                text="显示/隐藏 Timer",
                                on_click=lambda e: set_show_timer(not show_timer()),
                                type="primary",
                            ),
                            SizedBox(width=15),
                            Button(color='info', variant='solid', text="显示/隐藏 Connection", on_click=lambda e: set_show_connection(not show_connection())),
                            SizedBox(width=15),
                            Button(color='warning', variant='solid', text="显示/隐藏 Effect", on_click=lambda e: (
                                    set_show_effect(not show_effect()),
                                    effect_comp.set_count(effect_comp.count() + 1),
                                )),
                        ]
                    ),
                    SizedBox(height=30),
                    Column(
                        children=[
                            Text(text=create_memo(lambda: "Timer组件已挂载" if show_timer() else "Timer组件未挂载"), font_size=14, type="success"),
                            Show(when=show_timer, builder=lambda: TimerComponent(font_size=14, color="primary")),
                            SizedBox(height=10),
                            Text(text=create_memo(
                                    lambda: "Connection组件已挂载" if show_connection() else "Connection组件未挂载"
                                ), font_size=14, type="success"),
                            Show(when=show_connection, builder=lambda: ConnectionComponent(font_size=14)),
                            SizedBox(height=10),
                            Text(text=create_memo(
                                    lambda: "Effect组件已挂载" if show_effect() else "Effect组件未挂载"
                                ), font_size=14, type="success"),
                            Show(when=show_effect, builder=lambda: effect_comp),
                        ],
                        padding=20,
                    ),
                    SizedBox(height=20),
                    RootScopePanel(),
                    SizedBox(height=20),
                    Text(text="观察控制台输出，查看生命周期调用", font_size=12, color="info"),
                    SizedBox(height=5),
                    Text(text="关闭窗口时会卸载组件树并触发所有组件的 on_unmount", font_size=12, color="info"),
                ],
                padding=30,
            )
        ],
    )
    return window


def main():
    print("=" * 60)
    print("组件生命周期示例")
    print("=" * 60)
    print("\n提示:")
    print("- Timer 组件：on_mount 启动定时器，on_unmount 停止")
    print("- Connection 组件：before_mount 预加载，on_mount 建立连接，on_unmount 断开")
    print("- EffectCounter 组件：on_mount 创建 effect，on_unmount 自动清理")
    print("- RootScopePanel：create_root 内的 effect/on_cleanup，dispose_root() 时级联清理")
    print("- 点击按钮切换组件显示，观察生命周期调用")
    print("- 关闭窗口时会自动清理所有资源\n")

    create_demo_window().run()


if __name__ == "__main__":
    main()
