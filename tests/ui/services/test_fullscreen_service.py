"""Fullscreen 服务（全屏命令式入口）

- ``window.fullscreen.enter(child=...)`` 创建并采用到 ``fullscreen`` 层；
- ``exit()`` 保留实例与层，可再次 enter；单实例复用、child 可替换；
- 窗口关闭清理视图与层。
"""

import pytest

from lyncui.ui import Column, Text, Window
from lyncui.ui.feedback.fullscreen import Fullscreen
from lyncui.ui.services.fullscreen import FullscreenService


def _make_window(headless_runner, content=None):
    win = Window(title="fullscreen-service", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestEnterExit:
    def test_enter_creates_fullscreen_layer_entry(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Text(text="全屏内容")

        view = win.fullscreen.enter(child=content)
        runner.pump_frame()

        assert isinstance(view, Fullscreen)
        assert view.active is True
        assert view.visible is True
        assert view in list(win.overlays)
        assert content.parent is view
        assert view._child is content

        layer = win.overlay_host.layer_for(view)
        assert layer is not None and layer.name == "fullscreen"

    def test_exit_keeps_instance_and_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        view = win.fullscreen.enter(child=Text(text="内容"))
        runner.pump_frame()
        layer = win.overlay_host.layer_for(view)

        win.fullscreen.exit()
        runner.pump_frame()

        assert view.active is False
        assert win.fullscreen.is_active is False
        assert win.overlay_host.layer_for(view) is layer
        assert view._is_mounted is True

    def test_enter_after_exit_reuses_instance(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = win.fullscreen.enter(child=Text(text="内容"))
        runner.pump_frame()
        layer = win.overlay_host.layer_for(first)

        win.fullscreen.exit()
        runner.pump_frame()
        second = win.fullscreen.enter()
        runner.pump_frame()

        assert second is first
        assert first.active is True
        assert win.fullscreen.is_active is True
        assert win.overlay_host.layer_for(first) is layer

    def test_toggle_flips_state(self, headless_runner):
        win, runner = _make_window(headless_runner)
        view = win.fullscreen.enter(child=Text(text="内容"))
        runner.pump_frame()

        win.fullscreen.toggle()
        assert view.active is False
        win.fullscreen.toggle()
        assert view.active is True

    def test_toggle_without_enter_is_noop(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        win.fullscreen.toggle()
        assert win.fullscreen.is_active is False


class TestChildReplacement:
    def test_enter_with_new_child_replaces_subtree(self, headless_runner):
        win, runner = _make_window(headless_runner)
        old_child = Text(text="旧内容")
        new_child = Text(text="新内容")

        view = win.fullscreen.enter(child=old_child)
        runner.pump_frame()
        same = win.fullscreen.enter(child=new_child)
        runner.pump_frame()

        assert same is view
        assert view._child is new_child
        assert new_child.parent is view
        assert new_child in view.children
        assert old_child not in view.children
        assert old_child.parent is None
        assert old_child._is_mounted is False

    def test_same_child_is_not_reattached(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Text(text="内容")
        view = win.fullscreen.enter(child=content)
        runner.pump_frame()

        win.fullscreen.enter(child=content)
        runner.pump_frame()

        assert view.children.count(content) == 1
        assert view._child is content


class TestLifecycle:
    def test_on_exit_callback(self, headless_runner):
        win, runner = _make_window(headless_runner)
        events = []
        win.fullscreen.enter(child=Text(text="内容"), on_exit=lambda: events.append("exit"))
        runner.pump_frame()

        win.fullscreen.exit()
        assert events == ["exit"]

    def test_window_close_disposes_view(self, headless_runner):
        win, runner = _make_window(headless_runner)
        view = win.fullscreen.enter(child=Text(text="内容"))
        runner.pump_frame()

        win.close()

        assert win.overlay_host.layer_for(view) is None
        assert view._is_mounted is False
        with pytest.raises(RuntimeError):
            win.fullscreen.enter()

    def test_owner_unmount_recreates_instance(self, headless_runner):
        win, runner = _make_window(headless_runner)
        page = Column(children=[Text(text="page")])
        win.add_child(page)

        first = win.fullscreen.enter(child=Text(text="内容"), owner=page)
        runner.pump_frame()

        win.remove_child(page)
        runner.pump_frame()
        assert win.overlay_host.layer_for(first) is None

        second = win.fullscreen.enter(child=Text(text="新内容"))
        runner.pump_frame()
        assert second is not first
        assert second._is_mounted is True
        assert win.overlay_host.layer_for(second).name == "fullscreen"

    def test_service_is_per_window(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        service = win._services.get("fullscreen")
        assert isinstance(service, FullscreenService)
        assert service.window is win
