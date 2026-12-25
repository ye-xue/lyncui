"""Headless 多窗口测试驱动

组合 ``App`` + 每窗 ``HeadlessRunner``：窗口通过 ``App.create_window(open=False)``
构造（共享 App.event_loop），由 ``HeadlessRunner`` 注入 HeadlessWindow/Renderer
并 mount，再经 ``App.attach_window()`` 登记。避免创建真实平台窗口。

用法::

    app_runner = HeadlessAppRunner()
    win = app_runner.create_window(title="A", width=240, height=160, child=Text("A"))
    app_runner.pump_frame(win)
    app_runner.close()
"""

from typing import TYPE_CHECKING, Any, Dict, Optional

from ..headless.message_loop import HeadlessMessageLoop
from .runner import HeadlessRunner

if TYPE_CHECKING:
    from ...ui.application import App
    from ...ui.window import Window


class HeadlessAppRunner:
    """驱动多窗口 App 的 headless 组合器（测试专用）。"""

    def __init__(self, app: Optional["App"] = None) -> None:
        from ...ui.application import App

        self.app = app if app is not None else App(message_loop=HeadlessMessageLoop())
        self._runners: Dict["Window", HeadlessRunner] = {}

    def create_window(self, **window_kwargs: Any) -> "Window":
        """构造窗口并挂载 headless 平台窗口，登记到 App。"""
        window = self.app.create_window(open=False, **window_kwargs)
        self.attach(window)
        return window

    def attach(self, window: "Window") -> HeadlessRunner:
        """为已有窗口注入 HeadlessRunner 并登记到 App。"""
        runner = HeadlessRunner(window)
        runner.setup()
        self.app.attach_window(window)
        self._runners[window] = runner
        return runner

    def runner_for(self, window: "Window") -> HeadlessRunner:
        runner = self._runners.get(window)
        if runner is None:
            raise KeyError("window is not managed by this HeadlessAppRunner")
        return runner

    def pump_once(self) -> bool:
        """泵一条 headless 平台消息并处理 App 队列。"""
        return self.app.pump_once()

    def pump_frame(self, window: "Window", reset: bool = True):
        """驱动指定窗口的一帧绘制。"""
        return self.runner_for(window).pump_frame(reset=reset)

    def context(self, window: "Window"):
        """指定窗口的共享 headless paint context。"""
        return self.runner_for(window).context

    def close(self) -> None:
        """卸载所有 runner 并关闭 App（幂等）。"""
        for runner in list(self._runners.values()):
            runner.teardown()
        self._runners.clear()
        self.app.shutdown()

    def __enter__(self) -> "HeadlessAppRunner":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
        return None


__all__ = ["HeadlessAppRunner"]
