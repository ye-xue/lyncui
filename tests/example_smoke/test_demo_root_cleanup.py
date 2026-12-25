"""E10c：demo_lifecycle 的 create_root / on_cleanup 清理顺序与幂等。"""

from examples.core import demo_lifecycle
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button


def _click(window, runner, text):
    stack = [window]
    while stack:
        node = stack.pop()
        if isinstance(node, Button) and node.text == text:
            node.on_click(None)
            runner.pump_frame()
            return
        stack.extend(getattr(node, "_children", []))
    raise AssertionError(f"button {text!r} not found")


def _root_lines(capsys):
    return [line for line in capsys.readouterr().out.splitlines() if line.startswith("[RootScope]")]


def test_create_root_cleanup_order_and_idempotence(capsys):
    window = demo_lifecycle.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    try:
        _click(window, runner, "更新全局 count")
        _click(window, runner, "更新全局 count")
        assert "[RootScope] effect 运行: count=2" in _root_lines(capsys)

        _click(window, runner, "dispose_root()（模拟离开页面）")
        lines = _root_lines(capsys)
        assert lines[-2:] == [
            "[RootScope] on_cleanup -> effect 清理",
            "[RootScope] on_cleanup -> root 清理",
        ]

        # dispose 后 effect 已停止：更新 count 不再产生 effect 运行/清理
        _click(window, runner, "更新全局 count")
        assert _root_lines(capsys) == []
    finally:
        window.overlay_host.clear()
        window.unmount()
        runner.teardown()

    # 卸载兜底：owner.dispose 幂等，不会重复清理
    assert _root_lines(capsys) == []
