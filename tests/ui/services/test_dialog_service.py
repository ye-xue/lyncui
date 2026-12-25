"""Modal 服务（O3.4）

- ``window.modal.confirm/info/alert`` 返回 ``OverlayHandle``，结果走回调；
- 与自定义 ``Modal`` 共用 ``"modal"`` 层与 z 序；
- ``owner`` 页面级：页面卸载即销毁；默认 Window 级；
- 窗口关闭清理未关闭对话框。
"""

import pytest

from lyncui.ui import Column, Modal, Text, Window
from lyncui.ui.enums import ButtonColor, ModalType
from lyncui.ui.overlay import OverlayHandle
from lyncui.ui.overlay.component import COMMAND_DESTROY_DELAY_MS, destroy_component_from_window
from lyncui.ui.services.dialog import ModalService


def _make_window(headless_runner, content=None):
    win = Window(title="dialog-service", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestConfirm:
    def test_confirm_opens_in_modal_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)

        handle = win.modal.confirm("确认删除？", on_ok=lambda e=None: None)
        runner.pump_frame()

        assert isinstance(handle, OverlayHandle)
        assert handle.is_open is True
        dialog = handle.component
        assert isinstance(dialog, Modal)
        layer = win.overlay_host.layer_for(dialog)
        assert layer is not None and layer.name == "modal"
        assert dialog.visible is True

    def test_confirm_callbacks_and_close(self, headless_runner):
        win, runner = _make_window(headless_runner)
        events = []
        handle = win.modal.confirm(
            "确认？",
            on_ok=lambda e=None: events.append("confirm"),
            on_cancel=lambda e=None: events.append("cancel"),
            after_open_change=lambda is_open: events.append("close") if not is_open else None,
        )
        runner.pump_frame()
        dialog = handle.component

        dialog._handle_ok()
        runner.pump_frame()

        assert events == ["confirm", "close"]
        assert dialog.visible is False

    def test_cancel_callback(self, headless_runner):
        win, runner = _make_window(headless_runner)
        events = []
        handle = win.modal.confirm(
            "确认？",
            on_cancel=lambda e=None: events.append("cancel"),
            after_open_change=lambda is_open: events.append("close") if not is_open else None,
        )
        runner.pump_frame()

        handle.component._handle_cancel()
        runner.pump_frame()

        assert events == ["cancel", "close"]


class TestInfoAndAlert:
    def test_info_single_button(self, headless_runner):
        win, runner = _make_window(headless_runner)
        events = []
        handle = win.modal.info("保存成功", on_ok=lambda e=None: events.append("ok"))
        runner.pump_frame()

        assert handle.is_open is True
        handle.component._handle_ok()
        runner.pump_frame()

        assert events == ["ok"]
        assert handle.component.visible is False

    def test_alert_uses_info_semantics(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.info("注意", ok_text="知道了")
        runner.pump_frame()

        dialog = handle.component
        assert win.overlay_host.layer_for(dialog).name == "modal"
        assert dialog.ok_text == "知道了"


class TestModalLayerSharing:
    def test_service_dialog_and_custom_dialog_share_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        service_handle = win.modal.info("服务框")
        custom = Modal(title="自定义", content="内容")
        custom.show()
        runner.pump_frame()

        service_layer = win.overlay_host.layer_for(service_handle.component)
        custom_layer = win.overlay_host.layer_for(custom)
        assert service_layer is custom_layer
        assert service_layer.children == [service_handle.component, custom]
        assert win.find_component_at(5, 5) is custom  # 后入栈在上


class TestOwnership:
    def test_page_owner_disposed_on_unmount(self, headless_runner):
        page = Column(children=[Text("page")])
        win, runner = _make_window(headless_runner, page)

        handle = win.modal.confirm("页面级", owner=page)
        runner.pump_frame()
        dialog = handle.component
        assert dialog.logical_parent is page

        win.remove_child(page)
        runner.pump_frame()

        assert win.overlay_host.layer_for(dialog) is None
        assert dialog._is_mounted is False

    def test_default_owner_is_window(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.info("窗口级")
        runner.pump_frame()
        assert handle.component.logical_parent is win

    def test_window_close_disposes_open_dialogs(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = win.modal.info("一")
        second = win.modal.confirm("二")
        runner.pump_frame()
        dialogs = [first.component, second.component]

        win.close()

        for dialog in dialogs:
            assert win.overlay_host.layer_for(dialog) is None
            assert dialog._is_mounted is False
        with pytest.raises(RuntimeError):
            win.modal.info("关闭后")

    def test_two_windows_isolated(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)
        win_a.modal.info("A")
        runner_a.pump_frame()
        runner_b.pump_frame()

        assert win_a.modal is not win_b.modal
        assert win_b.overlays == ()
        win_a.close()
        win_b.close()


class TestServiceRegistration:
    def test_service_is_per_window(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        service = win._services.get("modal")
        assert isinstance(service, ModalService)
        assert service.window is win


class TestTypedConvenience:
    @pytest.mark.parametrize(
        "method,expected_type,expected_title",
        [
            ("success", ModalType.SUCCESS, "成功"),
            ("warning", ModalType.WARNING, "警告"),
            ("error", ModalType.ERROR, "错误"),
        ],
    )
    def test_typed_dialog_defaults_to_modal(
        self, headless_runner, method, expected_type, expected_title
    ):
        win, runner = _make_window(headless_runner)
        handle = getattr(win.modal, method)("内容")
        runner.pump_frame()

        dialog = handle.component
        assert isinstance(dialog, Modal)
        assert dialog.type is expected_type
        assert dialog.title == expected_title
        assert win.overlay_host.layer_for(dialog).name == "modal"

    def test_typed_dialog_accepts_dialog_kwargs(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.success(
            "完成",
            title="已保存",
            panel_width=420,
            mask_closable=True,
        )
        runner.pump_frame()

        dialog = handle.component
        assert dialog.title == "已保存"
        assert dialog.effective_panel_width == 420
        assert dialog.mask_closable is True

    def test_confirm_accepts_dialog_kwargs(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.confirm("确认？", panel_width=460)
        runner.pump_frame()
        assert handle.component.effective_panel_width == 460


class TestCreate:
    def test_create_uses_child_over_content(self, headless_runner):
        win, runner = _make_window(headless_runner)
        child = Text(text="自定义内容")
        handle = win.modal.create(child, title="自定义")
        runner.pump_frame()

        dialog = handle.component
        assert dialog._custom_child is child
        assert dialog.content == ""
        assert dialog.title == "自定义"
        assert win.overlay_host.layer_for(dialog).name == "modal"

    def test_create_forwards_dialog_kwargs(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.create(
            Text(text="内容"),
            panel_width=500,
            closable=False,
        )
        runner.pump_frame()

        dialog = handle.component
        assert dialog.effective_panel_width == 500
        assert dialog.closable is False


class TestAutoDestroy:
    def test_typed_dialog_destroyed_after_close_delay(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        captured = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            captured["callback"] = callback
            captured["interval_ms"] = interval_ms
            return 1

        monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)
        handle = win.modal.success("完成")
        runner.pump_frame()

        dialog = handle.component
        dialog.hide()
        runner.pump_frame()
        assert captured["interval_ms"] == COMMAND_DESTROY_DELAY_MS

        captured["callback"]()
        assert win.overlay_host.layer_for(dialog) is None
        assert dialog._is_mounted is False


class TestCommandParity:
    """原命令式入口的行为对齐（自动挂载 / 回调 / 延迟销毁）。"""

    def test_info_auto_mounts_into_modal_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        handle = win.modal.info("内容", title="提示")
        runner.pump_frame()

        dialog = handle.component
        assert dialog._is_mounted is True
        assert dialog.visible is True
        assert dialog not in win.overlay_host.base_layer.children
        assert dialog in list(win.overlays)
        entry = win.overlay_host._get_entry(dialog)
        assert entry is not None
        assert entry.barrier is True
        assert entry.layer_name == "modal"

    @pytest.mark.parametrize(
        "method,expected",
        [
            ("info", ModalType.INFO),
            ("confirm", ModalType.CONFIRM),
        ],
    )
    def test_command_types(self, headless_runner, method, expected):
        win, runner = _make_window(headless_runner)
        handle = getattr(win.modal, method)("c", title="t")
        runner.pump_frame()
        assert handle.component.type is expected

    def test_on_close_fires_on_hide(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        dialog = win.modal.info("c", title="t", after_open_change=lambda is_open: closed.append(1) if not is_open else None).component
        runner.pump_frame()

        dialog.hide()
        dialog._on_animation_settled(False)
        assert closed == [1]
        assert dialog._visible is False

    def test_handle_close_also_schedules_destroy(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        captured = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            captured["callback"] = callback
            captured["interval_ms"] = interval_ms
            return 1

        monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)
        handle = win.modal.info("c", title="t")
        dialog = handle.component
        runner.pump_frame()

        handle.close()
        dialog._on_animation_settled(False)
        assert dialog._visible is False
        assert handle.is_adopted is False
        assert captured["interval_ms"] == COMMAND_DESTROY_DELAY_MS

        captured["callback"]()
        assert win.overlay_host.layer_for(dialog) is None

    def test_re_show_within_delay_prevents_destroy(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        captured = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            captured["callback"] = callback
            captured["interval_ms"] = interval_ms
            return 1

        monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)
        dialog = win.modal.info("c", title="t").component
        runner.pump_frame()

        dialog.hide()
        dialog._on_animation_settled(False)
        dialog.show()
        captured["callback"]()

        assert win.overlay_host.layer_for(dialog) is not None
        assert dialog._is_mounted is True
        assert dialog._visible is True

    def test_destroy_is_idempotent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        dialog = win.modal.info("c", title="t").component
        runner.pump_frame()

        dialog.hide()
        destroy_component_from_window(dialog)
        destroy_component_from_window(dialog)

        assert dialog.parent is None
        assert dialog._is_mounted is False


class TestConfigObject:
    def test_confirm_accepts_config_dict(self, headless_runner):
        win, runner = _make_window(headless_runner)
        events = []
        handle = win.modal.confirm(
            {
                "title": "删除",
                "content": "确认删除？",
                "ok_text": "删除",
                "ok_type": "danger",
                "on_ok": lambda e=None: events.append("ok"),
                "on_cancel": lambda e=None: events.append("cancel"),
            }
        )
        runner.pump_frame()
        dialog = handle.component
        assert dialog.title == "删除"
        assert dialog.content == "确认删除？"
        assert dialog.ok_text == "删除"
        assert dialog.ok_type == ButtonColor.DANGER
        dialog._handle_ok()
        assert events == ["ok"]

    def test_confirm_dict_and_kwargs_merge(self, headless_runner):
        win, _ = _make_window(headless_runner)
        handle = win.modal.confirm({"content": "内容", "title": "标题"}, ok_text="好的")
        assert handle.component.title == "标题"
        assert handle.component.ok_text == "好的"

    def test_info_success_warning_error_accept_config(self, headless_runner):
        win, runner = _make_window(headless_runner)
        for method, title in (("info", "提示"), ("success", "成功"), ("warning", "警告"), ("error", "错误")):
            handle = getattr(win.modal, method)({"content": "内容"})
            runner.pump_frame()
            assert handle.component.title == title
    def test_unknown_config_key_rejected(self, headless_runner):
        win, _ = _make_window(headless_runner)
        try:
            win.modal.confirm({"context": "x"})
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("未知 config 键应抛 ValueError")

    def test_position_and_keyword_content_conflict(self, headless_runner):
        win, _ = _make_window(headless_runner)
        try:
            win.modal.confirm("位置内容", content="关键字内容")
        except TypeError:
            pass
        else:  # pragma: no cover
            raise AssertionError("content 重复提供应抛 TypeError")

    def test_modal_component_ok_type_danger(self):
        dialog = Modal(title="T", content="C", type="confirm", ok_type="danger")
        assert dialog.ok_type == ButtonColor.DANGER
        dialog.ok_type = "primary"
        assert dialog.ok_type == ButtonColor.PRIMARY
        try:
            dialog.ok_type = "nonsense"
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 ok_type 应抛 ValueError")
