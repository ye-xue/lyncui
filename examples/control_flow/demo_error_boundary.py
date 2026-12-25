"""
ErrorBoundary 错误边界演示

演示内容：
1. 子树 effect 抛异常 → 最近边界显示 fallback(e)，界面其余部分继续工作
2. 控制流 builder 构造期异常 → fallback(e)
3. reset() 清除错误状态并重建子树
4. 嵌套边界：内层异常由内层处理，外层不受影响

注意：ErrorBoundary 捕获子树 effect 与控制流 builder 异常，
不捕获用户事件回调（on_click 等）中的异常。
"""

from lyncui import (
    Button,
    Column,
    ErrorBoundary,
    ListView,
    Row,
    Text,
    Window,
    create_effect,
    create_memo,
    create_signal,
)


def create_demo_window():
    window = Window(title="ErrorBoundary 错误边界演示", width=780, height=780)

    # ==================== 1. effect 异常 ====================
    effect_trigger, set_effect_trigger = create_signal(False)

    def build_effect_child():
        def watch():
            if effect_trigger():
                raise RuntimeError("effect 中主动抛出的异常")

        create_effect(watch)
        return Text(text="effect 正常：点击「触发 effect 异常」", type="success")

    effect_boundary = ErrorBoundary(
        child=build_effect_child,
        fallback=lambda exc: Column(
            children=[
                Text(text=f"已捕获 effect 异常：{exc}", type="danger"),
                Text(text="点击「修复并重置」恢复子树", font_size=12, color="info"),
            ],
            spacing=4,
            cross_axis_align="start",
        ),
    )

    def trigger_effect_error(event):
        set_effect_trigger(True)

    def reset_effect_error(event):
        set_effect_trigger(False)
        effect_boundary.reset()

    # ==================== 2. builder 构造异常 ====================
    build_trigger, set_build_trigger = create_signal(False)

    def build_child():
        if build_trigger():
            raise ValueError("builder 构造期主动抛出的异常")
        return Text(text="builder 正常：点击「触发构建异常」", type="success")

    builder_boundary = ErrorBoundary(
        child=build_child,
        fallback=lambda exc: Column(
            children=[
                Text(text=f"已捕获构建期异常：{exc}", type="danger"),
                Text(text="点击「修复并重置」恢复子树", font_size=12, color="info"),
            ],
            spacing=4,
            cross_axis_align="start",
        ),
    )

    def trigger_build_error(event):
        set_build_trigger(True)
        builder_boundary.child = build_child  # 强制重建 → builder 抛错

    def reset_build_error(event):
        set_build_trigger(False)
        builder_boundary.reset()

    # ==================== 3. 嵌套边界 ====================
    inner_trigger, set_inner_trigger = create_signal(False)

    def build_inner_child():
        def watch():
            if inner_trigger():
                raise ValueError("内层 effect 异常")

        create_effect(watch)
        return Text(text="内层子树正常", type="success")

    inner_boundary = ErrorBoundary(
        child=build_inner_child,
        fallback=lambda exc: Text(text=f"内层边界捕获：{exc}", type="danger"),
    )
    outer_boundary = ErrorBoundary(
        child=lambda: Column(
            children=[
                Text(text="外层子树正常", type="success"),
                inner_boundary,
            ],
            spacing=4,
            cross_axis_align="start",
        ),
        fallback=lambda exc: Text(text=f"外层边界捕获：{exc}", type="danger"),
    )

    outer_state = create_memo(
        lambda: "外层 error() = None（内层异常未冒泡）"
        if outer_boundary.error() is None
        else f"外层 error() = {outer_boundary.error()}"
    )

    def trigger_inner_error(event):
        set_inner_trigger(True)

    def reset_inner_error(event):
        set_inner_trigger(False)
        inner_boundary.reset()

    content = Column(
        children=[
            Text("ErrorBoundary 错误边界", font_size=24, strong=True),
            Text(
                "边界捕获 effect / builder 异常并显示 fallback；reset() 清除错误并重建。",
                font_size=12,
                color="info",
            ),
            Text("1  effect 异常", font_size=18, strong=True),
            effect_boundary,
            Row(
                children=[
                    Button(text="触发 effect 异常", on_click=trigger_effect_error),
                    Button(text="修复并重置", on_click=reset_effect_error),
                ],
                spacing=8,
            ),
            Text("2  builder 构造异常", font_size=18, strong=True),
            builder_boundary,
            Row(
                children=[
                    Button(text="触发构建异常", on_click=trigger_build_error),
                    Button(text="修复并重置", on_click=reset_build_error),
                ],
                spacing=8,
            ),
            Text("3  嵌套边界（最近优先）", font_size=18, strong=True),
            outer_boundary,
            Text(outer_state, font_size=12, color="info"),
            Row(
                children=[
                    Button(text="触发内层异常", on_click=trigger_inner_error),
                    Button(text="修复并重置", on_click=reset_inner_error),
                ],
                spacing=8,
            ),
        ],
        spacing=10,
        cross_axis_align="stretch",
    )

    window.add_child(ListView(padding=20, child=content))
    return window


if __name__ == "__main__":
    create_demo_window().run()
