"""Console P1-1：无日志时绘制统一空态（GUIDE_design §3.4）。

空态只由 ``_lines`` 是否存在驱动：空 Console 首帧绘制「暂无日志 + 说明」，
写入日志后让位给行文本，``clear()`` 清空后重新出现。
"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Console, Window


def _mount(width=320, height=160):
    console = Console()
    window = Window(title="console-empty-state", width=width, height=height, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    return console, window, runner


def _dispose(window, runner):
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


def test_empty_console_draws_empty_state_on_first_pump():
    console, window, runner = _mount()
    try:
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "暂无日志" in texts
        assert "日志输出会显示在这里" in texts
    finally:
        _dispose(window, runner)


def test_empty_state_disappears_after_writing_a_line():
    console, window, runner = _mount()
    try:
        runner.pump_frame()
        console.write("hello")
        texts = runner.pump_frame().texts()
        assert "hello" in texts
        assert "暂无日志" not in texts
        assert "日志输出会显示在这里" not in texts
    finally:
        _dispose(window, runner)


def test_empty_state_returns_after_clear():
    console, window, runner = _mount()
    try:
        console.write("hello")
        assert "hello" in runner.pump_frame().texts()

        console.clear()
        texts = runner.pump_frame().texts()
        assert "暂无日志" in texts
        assert "日志输出会显示在这里" in texts
        assert "hello" not in texts
    finally:
        _dispose(window, runner)
