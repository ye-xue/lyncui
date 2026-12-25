"""Modal 服务（裸模态命令式入口）

- ``window.modal_mask.show(child=...)`` 返回 ``OverlayHandle``，落在 ``modal`` 层；
- 关闭后延迟自动销毁；``after_open_change`` 在销毁前回调；
- 窗口关闭清理未关闭的模态。
"""

import pytest

from lyncui.ui import Text, Window
from lyncui.ui.feedback.modal import ModalMask
from lyncui.ui.overlay import OverlayHandle
from lyncui.ui.overlay.component import COMMAND_DESTROY_DELAY_MS
from lyncui.ui.services.modal import ModalMaskService


def _make_window(headless_runner, content=None):
    win = Window(title="modal-service", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


@pytest.fixture
def capture_timer(win, monkeypatch):
    captured = {}

    def fake_set_timer(callback, interval_ms, priority=None):
        captured["callback"] = callback
        captured["interval_ms"] = interval_ms
        return 1

    monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)
    return captured


@pytest.fixture
def win(headless_runner):
    w, _ = _make_window(headless_runner)
    return w


class TestShow:
    def test_shows_modal_in_modal_layer(self, win):
        handle = win.modal_mask.show(child=Text(text="面板"))

        assert isinstance(handle, OverlayHandle)
        modal = handle.component
        assert isinstance(modal, ModalMask)
        assert modal._is_mounted is True
        assert modal.visible is True
        assert modal in list(win.overlays)

        layer = win.overlay_host.layer_for(modal)
        assert layer is not None and layer.name == "modal"
        entry = win.overlay_host._get_entry(modal)
        assert entry is not None
        assert entry.barrier is True

    def test_options_forwarded(self, win):
        handle = win.modal_mask.show(
            child=Text(text="面板"),
            mask_closable=True,
            mask_opacity=0.8,
        )

        modal = handle.component
        assert modal.mask_closable is True
        assert modal.mask_opacity == 0.8

    @pytest.mark.parametrize("value,expected", [(1.5, 1.0), (-0.2, 0.0)])
    def test_mask_opacity_clamped(self, win, value, expected):
        handle = win.modal_mask.show(child=Text(text="面板"), mask_opacity=value)
        assert handle.component.mask_opacity == expected

    def test_owner_is_logical_parent(self, win):
        page = Text(text="page")
        win.add_child(page)
        handle = win.modal_mask.show(child=Text(text="面板"), owner=page)
        assert handle.component.logical_parent is page


class TestCloseAndDestroy:
    def test_close_fires_callback_and_destroys(self, win, capture_timer):
        closed = []
        handle = win.modal_mask.show(child=Text(text="面板"), after_open_change=lambda is_open: closed.append(1) if not is_open else None)
        modal = handle.component

        modal.hide()
        modal._on_animation_settled(False)
        assert closed == [1]
        assert capture_timer["interval_ms"] == COMMAND_DESTROY_DELAY_MS

        capture_timer["callback"]()
        assert win.overlay_host.layer_for(modal) is None
        assert modal._is_mounted is False
        assert modal not in list(win.overlays)

    def test_handle_close_path(self, win, capture_timer):
        handle = win.modal_mask.show(child=Text(text="面板"))
        modal = handle.component

        handle.close()
        modal._on_animation_settled(False)
        assert modal._visible is False
        assert handle.is_adopted is False

        capture_timer["callback"]()
        assert win.overlay_host.layer_for(modal) is None

    def test_no_window_leak_after_destroy(self, win, capture_timer):
        before = len(win.overlays)
        handle = win.modal_mask.show(child=Text(text="面板"))
        modal = handle.component
        assert len(win.overlays) == before + 1

        modal.hide()
        modal._on_animation_settled(False)
        capture_timer["callback"]()
        assert len(win.overlays) == before


class TestLifecycle:
    def test_window_close_disposes_open_modals(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        first = win.modal_mask.show(child=Text(text="一"))
        second = win.modal_mask.show(child=Text(text="二"))
        modals = [first.component, second.component]

        win.close()

        for modal in modals:
            assert win.overlay_host.layer_for(modal) is None
            assert modal._is_mounted is False
        with pytest.raises(RuntimeError):
            win.modal_mask.show(child=Text(text="关闭后"))

    def test_service_is_per_window(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        service = win._services.get("modal_mask")
        assert isinstance(service, ModalMaskService)
        assert service.window is win
