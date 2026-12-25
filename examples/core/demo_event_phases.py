"""
事件三阶段演示（捕获 → 目标 → 冒泡）

演示内容：
1. 嵌套组件上的 MOUSE_DOWN 派发顺序：捕获阶段由外到内，目标阶段，再由内到外冒泡
2. on(event, cb, capture=True) 只在捕获阶段触发；普通 on() 在目标 + 冒泡阶段触发
3. event.stop_propagation() 在捕获阶段中止：目标与冒泡阶段全部跳过
4. event.stop_propagation() 在冒泡阶段中止：外层冒泡不再执行

日志由外层捕获处理器在每次点击目标时重置；点击页面其它按钮不会重置。
"""

from lyncui import (
    Button,
    Column,
    Container,
    ListView,
    Row,
    Text,
    Window,
    create_memo,
    create_signal,
)
from lyncui.core.events import EventType
from lyncui.theme import theme_manager


def create_demo_window():
    window = Window(title="事件三阶段演示", width=780, height=760)

    capture_stop, set_capture_stop = create_signal(False)
    bubble_stop, set_bubble_stop = create_signal(False)
    log_lines, set_log_lines = create_signal(["（点击嵌套区域中的按钮开始）"])

    def append_log(line):
        set_log_lines.update(lambda lines: [*lines, line][-9:])

    # 外层捕获：每次点击目标时重置日志
    def on_outer_capture(event):
        set_log_lines(["1 outer  捕获阶段（每次点击重置日志）"])

    def on_middle_capture(event):
        append_log("2 middle 捕获阶段")
        if capture_stop():
            append_log("   └ stop_propagation()：目标与冒泡阶段被跳过")
            event.stop_propagation()

    def on_target(event):
        append_log(f"3 target 目标阶段（local=({event.local_x:.0f}, {event.local_y:.0f})）")

    def on_middle_bubble(event):
        append_log("4 middle 冒泡阶段")
        if bubble_stop():
            append_log("   └ stop_propagation()：外层冒泡被跳过")
            event.stop_propagation()

    def on_outer_bubble(event):
        append_log("5 outer  冒泡阶段")

    def toggle_capture(event):
        set_capture_stop.update(lambda value: not value)

    def toggle_bubble(event):
        set_bubble_stop.update(lambda value: not value)

    def clear_log(event):
        set_log_lines(["（已清空）"])

    target = Button(text="点击我（目标）")

    inner = Container(
        padding=24,
        color=theme_manager.current_theme.primary_bg,
        border_radius=6,
        alignment="center",
        child=target,
    )
    middle = Container(
        padding=24,
        color=theme_manager.current_theme.fill_tertiary,
        border_radius=6,
        child=inner,
    )
    outer = Container(
        padding=24,
        color=theme_manager.current_theme.fill_secondary,
        border_radius=6,
        child=middle,
    )

    outer.on(EventType.MOUSE_DOWN, on_outer_capture, capture=True)
    outer.on(EventType.MOUSE_DOWN, on_outer_bubble)
    middle.on(EventType.MOUSE_DOWN, on_middle_capture, capture=True)
    middle.on(EventType.MOUSE_DOWN, on_middle_bubble)
    target.on(EventType.MOUSE_DOWN, on_target)

    capture_btn_text = create_memo(lambda: f"捕获阶段拦截：{'开' if capture_stop() else '关'}")
    bubble_btn_text = create_memo(lambda: f"冒泡阶段拦截：{'开' if bubble_stop() else '关'}")

    content = Column(
        children=[
            Text("事件三阶段（捕获 → 目标 → 冒泡）", font_size=24, strong=True),
            Text(
                "预期顺序：1 outer 捕获 → 2 middle 捕获 → 3 target → 4 middle 冒泡 → 5 outer 冒泡",
                font_size=12,
                color="info",
            ),
            Row(
                children=[
                    Button(text=capture_btn_text, on_click=toggle_capture),
                    Button(text=bubble_btn_text, on_click=toggle_bubble),
                    Button(text="清空日志", on_click=clear_log),
                ],
                spacing=8,
            ),
            outer,
            Text("事件日志", font_size=14, strong=True),
            Text(create_memo(lambda: "\n".join(log_lines())), font_size=12),
        ],
        spacing=10,
        cross_axis_align="stretch",
    )

    window.add_child(ListView(padding=20, child=content))
    return window


if __name__ == "__main__":
    create_demo_window().run()
