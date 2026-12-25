"""
焦点系统演示（FocusManager + 焦点事件 + 原始键盘事件）

演示内容：
1. Tab / Shift+Tab 焦点遍历（Window 自动处理；modal 等 focus_trap 层内不逃逸）
2. request_focus / clear_focus / focus_next / focus_order 命令式 API
3. FOCUS_IN / FOCUS_OUT 事件与 on_focus / on_blur 便捷回调
4. 焦点组件接收原始 KEY_DOWN / KEY_UP 事件

说明：
- Input 在 on_mount 自动注册到 focus_manager；自定义可聚焦组件需自行
  register（本文件的可聚焦面板演示了注册与 MOUSE_DOWN 请求焦点）。
- 键盘事件只派发给当前焦点组件；Tab 在分发前被 Window 拦截为焦点遍历。
"""

from lyncui import (
    Button,
    Column,
    Container,
    Input,
    ListView,
    Row,
    Text,
    Window,
    create_memo,
    create_signal,
)
from lyncui.core.events import EventType
from lyncui.theme import theme_manager


def _key_summary(key) -> str:
    mods = []
    if key.ctrl:
        mods.append("Ctrl")
    if key.shift:
        mods.append("Shift")
    if key.alt:
        mods.append("Alt")
    prefix = "+".join(mods) + "+" if mods else ""
    char = f" ({key.char})" if key.char and key.char.isprintable() else ""
    return f"{prefix}{key.key_name}{char}"


class FocusablePanel(Container):
    """自绘可聚焦面板：注册到 FocusManager，点击请求焦点并记录焦点/键盘事件。"""

    def __init__(self, label, on_event, **kwargs):
        super().__init__(**kwargs)
        self.focus_label = label
        self.on(EventType.MOUSE_DOWN, lambda event: self.request_focus())
        self.on(EventType.FOCUS_IN, on_event)
        self.on(EventType.FOCUS_OUT, on_event)
        self.on(EventType.KEY_DOWN, on_event)
        self.on(EventType.KEY_UP, on_event)

    def on_mount(self):
        super().on_mount()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)


def create_demo_window():
    window = Window(title="焦点系统演示", width=780, height=780)

    focused_label, set_focused_label = create_signal("（无）")
    order_text, set_order_text = create_signal("—")
    log_lines, set_log_lines = create_signal(["（等待事件…）"])
    panel_focused, set_panel_focused = create_signal(False)

    def label_of(component):
        if component is None:
            return "（无）"
        return getattr(component, "focus_label", type(component).__name__)

    def update_focus_state():
        manager = window.focus_manager
        set_focused_label(label_of(manager.get_focused_component()))
        order = manager.focus_order()
        set_order_text(" -> ".join(label_of(c) for c in order) if order else "（空）")

    def append_log(line):
        set_log_lines.update(lambda lines: [*lines, line][-9:])

    def log_key(label, event):
        kind = "KEY_DOWN" if event.type == EventType.KEY_DOWN else "KEY_UP"
        append_log(f"{kind:<10} {label}  {_key_summary(event.key)}")

    def on_focus_event(label, event):
        related = getattr(getattr(event, "focus", None), "related_target", None)
        if event.type == EventType.FOCUS_IN:
            append_log(f"FOCUS_IN   {label}  <-  {label_of(related)}")
        elif event.type == EventType.FOCUS_OUT:
            append_log(f"FOCUS_OUT  {label}  ->  {label_of(related)}")
        update_focus_state()

    def focus_handler(label):
        return lambda event: on_focus_event(label, event)

    def on_panel_event(event):
        if event.type in (EventType.FOCUS_IN, EventType.FOCUS_OUT):
            set_panel_focused(event.type == EventType.FOCUS_IN)
            on_focus_event("可聚焦面板", event)
        else:
            log_key("可聚焦面板", event)

    input_a = Input(
        placeholder="输入框 A（点击或 Tab 聚焦）",
        on_focus=focus_handler("输入框 A"),
        on_blur=focus_handler("输入框 A"),
    )
    input_a.focus_label = "输入框 A"
    input_b = Input(
        placeholder="输入框 B（点击或 Tab 聚焦）",
        on_focus=focus_handler("输入框 B"),
        on_blur=focus_handler("输入框 B"),
    )
    input_b.focus_label = "输入框 B"

    panel_color = create_memo(
        lambda: theme_manager.current_theme.primary_bg
        if panel_focused()
        else theme_manager.current_theme.fill_tertiary
    )
    panel = FocusablePanel(
        "可聚焦面板",
        on_event=on_panel_event,
        width=340,
        height=92,
        color=panel_color,
        border_radius=6,
        alignment="center",
        child=Text(
            "可聚焦面板\n点击我，然后按任意键查看 KEY_DOWN / KEY_UP",
            font_size=12,
        ),
    )

    def focus_component(component):
        return lambda event: window.focus_manager.request_focus(component)

    def clear_focus(event):
        window.focus_manager.clear_focus()

    # Button 在 MOUSE_UP 时按 Web 语义清除焦点；点击「下一个焦点」前先记住
    # 按下瞬间的焦点，否则每次点击都会从“无焦点”重新开始（永远停在 A）。
    focus_before_click = {"component": None}

    def remember_focus(event):
        focus_before_click["component"] = window.focus_manager.get_focused_component()

    def next_focus(event):
        manager = window.focus_manager
        order = manager.focus_order()
        if not order:
            return
        current = focus_before_click["component"]
        focused = manager.get_focused_component()
        if current is None and focused is not None:
            current = focused
        index = order.index(current) + 1 if current in order else 0
        manager.request_focus(order[index % len(order)])
        update_focus_state()

    def refresh_order(event):
        update_focus_state()

    row1 = Row(
        children=[
            Button(text="聚焦输入框 A", on_click=focus_component(input_a)),
            Button(text="聚焦输入框 B", on_click=focus_component(input_b)),
            Button(text="聚焦面板", on_click=focus_component(panel)),
        ],
        spacing=8,
    )
    next_btn = Button(text="下一个焦点（Tab）", on_click=next_focus)
    next_btn.on(EventType.MOUSE_DOWN, remember_focus)
    row2 = Row(
        children=[
            next_btn,
            Button(text="清除焦点", on_click=clear_focus),
            Button(text="刷新焦点顺序", on_click=refresh_order),
        ],
        spacing=8,
    )

    content = Column(
        children=[
            Text("焦点系统（FocusManager）", font_size=24, strong=True),
            Text(
                "按 Tab / Shift+Tab 在可聚焦组件间移动；点击输入框或面板也会请求焦点。",
                font_size=12,
                color="info",
            ),
            input_a,
            input_b,
            panel,
            row1,
            row2,
            Text(
                "按钮点击会按 Web 语义清除焦点；「下一个焦点」会记住点击前的焦点再推进。"
                "Tab / Shift+Tab 由 Window 直接调用 focus_next。",
                font_size=12,
                color="info",
            ),
            Text(create_memo(lambda: f"当前焦点：{focused_label()}"), font_size=14, strong=True),
            Text(create_memo(lambda: f"焦点顺序：{order_text()}"), font_size=12, color="info"),
            Text("事件日志（FOCUS_IN / FOCUS_OUT / 键盘）", font_size=14, strong=True),
            Text(create_memo(lambda: "\n".join(log_lines())), font_size=12),
        ],
        spacing=10,
        cross_axis_align="stretch",
    )

    window.add_child(ListView(padding=20, child=content))
    window.event_loop.post_event(update_focus_state)
    return window


if __name__ == "__main__":
    create_demo_window().run()
