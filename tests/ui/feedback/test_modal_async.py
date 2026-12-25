"""Modal 异步确认 / 自定义 footer / 按钮参数测试。"""

import time

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button, Modal, Row, Window


def _pump_until(win, predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        win.event_loop.process_events()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _mount_modal(modal):
    win = Window(title="t", width=520, height=420, children=[modal])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    modal.show()
    runner.pump_frame()
    return win, runner


class TestModalAsyncConfirm:
    def test_sync_ok_closes_immediately(self):
        modal = Modal(layer=None, title="T", content="C", on_ok=lambda event: None)
        _, runner = _mount_modal(modal)
        try:
            modal._handle_ok()
            assert modal._visible is False
        finally:
            runner.teardown()

    def test_async_success_closes_and_resets_loading(self):
        calls = []

        async def on_ok(event=None):
            calls.append(True)

        modal = Modal(layer=None, title="T", content="C", on_ok=on_ok)
        win, runner = _mount_modal(modal)
        try:
            modal._handle_ok()
            assert modal._ok_pending is True
            assert modal.confirm_loading is True
            assert modal._ok_button.loading is True
            assert _pump_until(win, lambda: modal._ok_pending is False)
            assert calls == [True]
            assert modal._visible is False
            assert modal.confirm_loading is False
        finally:
            runner.teardown()

    def test_async_failure_keeps_open(self):
        async def on_ok(event=None):
            raise RuntimeError("network error")

        modal = Modal(layer=None, title="T", content="C", on_ok=on_ok)
        win, runner = _mount_modal(modal)
        try:
            modal._handle_ok()
            assert _pump_until(win, lambda: modal._ok_pending is False)
            assert modal._visible is True
            assert modal.confirm_loading is False
            assert modal._ok_button.loading is False
        finally:
            runner.teardown()

    def test_repeated_click_debounced(self):
        calls = []

        async def on_ok(event=None):
            calls.append(True)

        modal = Modal(layer=None, title="T", content="C", on_ok=on_ok)
        win, runner = _mount_modal(modal)
        try:
            modal._handle_ok()
            modal._handle_ok()
            modal._handle_ok()
            assert _pump_until(win, lambda: modal._ok_pending is False)
            assert calls == [True]
        finally:
            runner.teardown()

    def test_cancel_while_pending(self):
        async def on_ok(event=None):
            return "late"

        modal = Modal(layer=None, title="T", content="C", on_ok=on_ok)
        win, runner = _mount_modal(modal)
        try:
            modal._handle_ok()
            modal._handle_cancel()
            assert modal._visible is False
            assert modal.confirm_loading is False
            # 迟到的完成回调不能再次改变状态
            _pump_until(win, lambda: not modal._ok_pending)
            assert modal._visible is False
        finally:
            runner.teardown()


class TestModalFooter:
    def test_footer_none_hides_buttons(self):
        modal = Modal(layer=None, title="T", content="C", footer=None)
        _, runner = _mount_modal(modal)
        try:
            assert modal._ok_button is None
            assert modal._cancel_button is None
            assert modal.footer is None
        finally:
            runner.teardown()

    def test_custom_footer_component(self):
        custom = Row(children=[Button(text="自定义操作")])
        modal = Modal(layer=None, title="T", content="C", footer=custom)
        _, runner = _mount_modal(modal)
        try:
            assert modal.footer is custom
            assert custom.parent is not None
        finally:
            runner.teardown()

    def test_ok_and_cancel_button_props(self):
        modal = Modal(
            layer=None,
            title="T",
            content="C",
            type="confirm",
            ok_button_props={"disabled": True},
            cancel_button_props={"disabled": True},
        )
        _, runner = _mount_modal(modal)
        try:
            assert modal._ok_button.disabled is True
            assert modal._cancel_button.disabled is True
            modal.ok_button_props = {"disabled": False}
            assert modal._ok_button.disabled is False
        finally:
            runner.teardown()

    def test_invalid_button_props_rejected(self):
        modal = Modal(layer=None, title="T", content="C")
        try:
            modal.ok_button_props = {"on_click": lambda e: None}
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("ok_button_props 不应允许 on_click")
        try:
            modal.cancel_button_props = {"on_click": lambda e: None}
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("cancel_button_props 不应允许 on_click")

    def test_confirm_loading_initial(self):
        modal = Modal(layer=None, title="T", content="C", confirm_loading=True)
        _, runner = _mount_modal(modal)
        try:
            assert modal.confirm_loading is True
            assert modal._ok_button.loading is True
            modal.confirm_loading = False
            assert modal._ok_button.loading is False
        finally:
            runner.teardown()
