"""公开 API 契约（O0.3）

本文件把 [ADR 0004](../../../docs/adr/0004-overlay-order-authority.md) §4 的目标
公开契约写成**可执行的失败测试**，作为 O1–O5 的实现验收面：

- 已经存在的能力（``show_overlay`` → ``OverlayHandle``、``window.overlays``、
  ``OverlayPlacement``）保持为普通用例，任何回归都直接失败；
- 尚未实现的能力用 ``pytest.mark.xfail(strict=True, reason=...)`` 标记：
  当前必须**以「未实现」方式失败**（ImportError / AttributeError / TypeError），
  实现完成后 strict xfail 会变成 XPASS 失败，强制在对应任务里移除标记；
- 旧公开面（栈 / 条目 / 管理器类名、窗口只读栈入口、类属性浮层身份）
  在 O5 删除，同属本契约。

任务映射：

| 用例组 | 落地任务 |
|:---|:---|
| ``TestOverlayEntryPoints`` / ``TestComponentLayerProperty`` | O2.1 |
| ``TestOverlayHostComponent`` | O1.2 / O2.1 |
| ``TestImperativeHandleContract`` | O2.2 / O2.3 |
| ``TestWindowServices`` | O3.2–O3.5 |
| ``TestLegacyPublicSurfaceRemoved`` | O5.1 / O5.2 |
"""

import inspect

import pytest

from lyncui.ui import Component, OverlayHandle, Text, Window

#: 未实现 API 的固定标记：严格 xfail，完成实现后必须移除
PENDING = pytest.mark.xfail(strict=True, reason="O1–O5 目标 API 尚未实现")


def _make_window():
    # 只做 API 面检查，不驱动事件循环：不需要 HeadlessRunner
    return Window(title="public-api", width=200, height=150)


# ==================== 已经存在的契约（普通用例，回归即失败） ====================


class TestExistingPublicSurface:
    def test_show_overlay_returns_handle(self):
        win = _make_window()
        panel = Text("panel")
        handle = win.show_overlay(panel, layer="modal")
        try:
            assert isinstance(handle, OverlayHandle)
            assert handle.component is panel
            assert handle.is_open is True
            assert handle.is_adopted is True
        finally:
            win.overlay_host.dispose(panel)

    def test_handle_close_hides_and_dispose_removes(self):
        win = _make_window()
        panel = Text("panel")
        handle = win.show_overlay(panel, layer="tooltip")

        handle.close()
        assert handle.is_open is False
        assert handle.is_adopted is False
        assert panel.visible is False

        handle.dispose()
        assert handle.is_open is False
        assert handle.is_adopted is False
        assert win.overlay_host.layer_for(panel) is None

    def test_overlays_is_readonly_tuple(self):
        win = _make_window()
        panel = Text("panel")
        win.show_overlay(panel, layer="tooltip")
        try:
            overlays = win.overlays
            assert isinstance(overlays, tuple)
            assert overlays == (panel,)
        finally:
            win.overlay_host.dispose(panel)

    def test_show_overlay_signature(self):
        params = inspect.signature(Window.show_overlay).parameters
        for name in ("component", "layer", "placement", "barrier", "dismiss_on_outside_click", "owner"):
            assert name in params, f"show_overlay 缺少契约参数 {name}"

    def test_overlay_placement_resolves_geometry(self):
        from lyncui.ui.overlay import OverlayPlacement

        placement = OverlayPlacement(anchor=None, margin=4)
        assert placement.resolve((100, 50), (400, 300))[2].value in ("top", "bottom", "left", "right")

    def test_overlay_placement_exported_from_ui(self):
        from lyncui.ui import OverlayPlacement  # noqa: F401

        assert OverlayPlacement is not None


# ==================== 声明式入口（O2.1） ====================


class TestComponentLayerProperty:
    def test_component_has_layer_property(self):
        component = Text("x")
        assert hasattr(component, "layer")
        assert component.layer is None  # 默认 inline

    def test_component_has_default_layer_class_attribute(self):
        assert hasattr(Component, "default_layer")
        assert Component.default_layer is None


class TestOverlayEntryPoints:
    def test_overlay_wrapper_is_public_component(self):
        from lyncui.ui import Overlay

        assert issubclass(Overlay, Component)
        params = inspect.signature(Overlay).parameters
        for name in ("child", "layer", "placement", "barrier", "dismiss_on_outside_click"):
            assert name in params, f"Overlay 缺少契约参数 {name}"

    def test_overlay_of_resolves_nearest_host(self):
        from lyncui.ui import Overlay
        from lyncui.ui.overlay import OverlayHost

        host = OverlayHost()
        win = _make_window()
        win.add_child(host)
        child = Text("inside-host")
        host.add_child(child)
        assert Overlay.of(child) is host

    def test_dialog_accepts_layer_keyword(self):
        from lyncui.ui import Modal

        dialog = Modal(layer="modal", title="提示", content="内容")
        assert dialog.layer == "modal"
        assert Modal(layer=None, title="内联").effective_layer is None


class TestOverlayHostComponent:
    def test_overlay_host_component_importable(self):
        from lyncui.ui.overlay.host import OverlayHost

        assert issubclass(OverlayHost, Component)
        params = inspect.signature(OverlayHost).parameters
        assert "layers" in params

    def test_host_query_surface_is_split_public_internal(self):
        from lyncui.ui.overlay.host import OverlayHost

        host = OverlayHost()
        # B5：调试/渲染内部查询下沉为下划线方法
        for name in (
            "entries",
            "entry_count",
            "get_entry",
            "get_render_list",
            "content_components",
            "visual_layers",
        ):
            assert not hasattr(host, name), f"OverlayHost 公开面不应再暴露 {name}"
        for name in (
            "_entries",
            "_entry_count",
            "_get_entry",
            "_get_render_list",
            "_content_components",
            "_visual_layers",
        ):
            assert hasattr(host, name), f"OverlayHost 内部查询缺少 {name}"

        # 用户面查询/动词保持
        for name in (
            "of",
            "contains",
            "layer_for",
            "is_overlay_component",
            "base_layer",
            "layers",
            "layer_names",
            "get_layer",
            "adopt",
            "release",
            "dispose",
            "dispose_owned_by",
            "active_overlay_components",
        ):
            assert hasattr(host, name), f"OverlayHost 用户面缺少 {name}"

    def test_overlay_host_exposes_layer_name_set(self):
        from lyncui.ui.overlay.host import OverlayHost

        host = OverlayHost(layers=["message", "modal", "tooltip"])
        names = {layer.name for layer in host.layers}
        # 层名只是预设名单（顺序不决定 z 序）
        assert names == {"message", "modal", "tooltip"}

    def test_overlay_host_adopt_release_dispose(self):
        from lyncui.ui.overlay.host import OverlayHost

        host = OverlayHost()
        panel = Text("panel")
        handle = host.adopt(panel, layer="modal")
        assert handle.component is panel
        host.release(panel)
        assert panel.visible is False
        assert host.layer_for(panel) is not None  # release 保留层
        host.dispose(panel)
        assert host.layer_for(panel) is None


# ==================== 命令式句柄（O2.2 / O2.3） ====================


class TestImperativeHandleContract:
    def test_handle_exposes_ordering_verbs(self):
        win = _make_window()
        handle = win.show_overlay(Text("panel"), layer="tooltip")
        try:
            for name in ("to_front", "to_back"):
                assert callable(getattr(handle, name, None)), f"OverlayHandle 缺少 {name}()"
        finally:
            handle.dispose()

    def test_close_then_reopen_reuses_instance(self):
        win = _make_window()
        panel = Text("panel")
        handle = win.show_overlay(panel, layer="tooltip")
        layer = win.overlay_host.layer_for(panel)
        handle.close()
        assert handle.is_open is False
        win.show_overlay(panel, layer="tooltip")
        assert win.overlay_host.layer_for(panel) is layer
        handle.dispose()

    def test_show_overlay_cannot_steal_component_from_another_host(self):
        from lyncui.ui.overlay import OverlayHost

        win = _make_window()
        inner_host = OverlayHost()
        win.add_child(inner_host)
        panel = Text("panel")
        inner_host.adopt(panel, layer="modal")
        with pytest.raises(ValueError):
            win.show_overlay(panel, layer="modal")


# ==================== 窗口服务（O3.2–O3.5） ====================


class TestWindowServices:
    def test_window_message_service(self):
        win = _make_window()
        win.message.success("保存成功")
        win.message.warning("警告")
        win.message.error("失败")
        win.message.info("提示")

    def test_window_notification_service(self):
        win = _make_window()
        win.notification.open(title="构建完成", description="产物已写入 dist/")

    def test_window_loading_service(self):
        win = _make_window()
        win.loading.show()
        win.loading.hide()

    def test_window_dialog_service(self):
        win = _make_window()
        handle = win.modal.confirm("确认删除？", on_ok=lambda: None, on_cancel=lambda: None)
        assert handle.component is not None
        handle.close()

    def test_services_are_per_window(self):
        win_a = _make_window()
        win_b = _make_window()
        assert win_a.message is not win_b.message
        assert win_a.modal is not win_b.modal
        assert win_a.notification is not win_b.notification
        assert win_a.loading is not win_b.loading


# ==================== 旧公开面移除（O5.1 / O5.2） ====================


class TestLegacyPublicSurfaceRemoved:
    def test_legacy_stack_not_exported_from_core(self):
        import lyncui.core as core

        assert not hasattr(core, "ContentStack")
        assert not hasattr(core, "ContentEntry")
        assert "ContentStack" not in getattr(core, "__all__", ())

    def test_window_has_no_legacy_stack_accessors(self):
        win = _make_window()
        assert not hasattr(win, "content_stack")
        assert not hasattr(win, "overlay_manager")

    def test_legacy_manager_name_not_exported(self):
        import lyncui.ui.overlay as overlay_pkg

        assert not hasattr(overlay_pkg, "OverlayManager")
        assert "OverlayManager" not in getattr(overlay_pkg, "__all__", ())

    def test_overlay_component_is_public_base(self):
        from lyncui.ui import Modal, OverlayComponent

        assert issubclass(Modal, OverlayComponent)

    def test_legacy_overlay_base_import_fails(self):
        with pytest.raises(ImportError):
            from lyncui.ui.feedback._overlay_base import _OverlayComponentBase  # noqa: F401

    def test_overlay_layer_name_class_attribute_removed(self):
        from lyncui.ui import Message, Modal, Notification

        assert not hasattr(Modal, "_overlay_layer_name")
        assert not hasattr(Message, "_overlay_layer_name")
        assert not hasattr(Notification, "_overlay_layer_name")
        assert Modal.default_layer == "modal"
