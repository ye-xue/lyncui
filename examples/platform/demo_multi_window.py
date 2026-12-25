"""多窗口演示：一个 App、两个顶层窗口、共享响应式状态。

窗口只是 App 的注册项；关闭任一窗口不影响其他窗口，最后一个窗口关闭
（或点击「退出应用」）时 App 退出并释放进程级资源。
"""

from lyncui import App, Button, Column, Row, Text, create_memo, create_signal


def create_multi_window_app() -> App:
    app = App()
    count, set_count = create_signal(0)
    next_index = [3]

    def make_window(title: str):
        holder = {}

        def open_new_window(event):
            index = next_index[0]
            next_index[0] += 1
            make_window(f"窗口 {index}")

        def close_self(event):
            holder["window"].close()

        holder["window"] = app.create_window(
            title=title,
            width=360,
            height=240,
            child=Column(
                children=[
                    Text(text="多窗口共享同一个 App.event_loop"),
                    Text(text=create_memo(lambda: f"共享计数：{count()}")),
                    Row(
                        children=[
                            Button(text="-1", on_click=lambda e: set_count.update(lambda c: c - 1)),
                            Button(text="+1", on_click=lambda e: set_count.update(lambda c: c + 1)),
                        ]
                    ),
                    Row(
                        children=[
                            Button(text="打开新窗口", on_click=open_new_window),
                            Button(text="关闭本窗口", on_click=close_self),
                            Button(text="退出应用", on_click=lambda event: app.quit()),
                        ]
                    ),
                ]
            ),
        )
        return holder["window"]

    make_window("窗口 1")
    make_window("窗口 2")
    return app


def main():
    app = create_multi_window_app()
    app.run()


if __name__ == "__main__":
    main()
