"""T5.3 真实 Windows 后端集成测试（默认跳过，需交互式桌面）

覆盖范围：

1. 真实窗口生命周期：创建 → 布局/绘制 → resize → 最小化/恢复 → 关闭 → 重建；
2. DComp 分层：脏层局部重绘、浮层移除后组表面释放（隐藏层清屏）；
3. 设备丢失注入：真实窗口 + ``_call_com`` 注入 DXGI 设备丢失，下一帧重建；
4. DPI 变化：投递 ``WM_DPICHANGED`` → 事件 → 重布局/缩放传播（真实跨屏 DPI
   切换需要双显示器，见 ``docs/MANUAL_VERIFICATION_WINDOWS.md``）；
5. 窗口销毁后窗口路由表 / 渲染器窗口资源 / 工厂引用计数无泄漏。

运行方式（CI 默认跳过）::

    $env:LYNCUI_REAL_WINDOW_TESTS = "1"
    .venv\\Scripts\\python -m pytest tests/platform/test_real_backend.py -q

或使用 ``pytest --windows-gui``。测试不使用 ``time.sleep`` 同步：事件通过
``Window.event_loop.process_events()`` 显式排空，绘制通过 ``on_paint_requested``
同步驱动。
"""

import ctypes
import sys
from ctypes import wintypes

import pytest

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="真实后端测试仅 Windows"),
    pytest.mark.windows_gui,
]


def _paint(ui):
    """同步驱动一帧绘制并排空事件队列（不使用 sleep）。"""
    ui.on_paint_requested(ui.hwnd)
    ui.event_loop.process_events()


@pytest.fixture
def real_ui_window():
    """创建真实 HWND + UI Window；不可用环境（服务会话/无桌面）跳过。"""
    from lyncui.platform.windows import WindowsWindow
    from lyncui.ui import Text, Window

    ui = None
    pw = None
    try:
        ui = Window(title="T5.3 real backend", width=320, height=240, child=Text("HELLO"))
        pw = WindowsWindow("T5.3 real backend", 320, 240)
    except Exception as exc:  # pragma: no cover - 取决于运行环境
        if ui is not None and ui.renderer is not None:
            ui.renderer.shutdown()
        pytest.skip(f"真实窗口不可用（需交互式桌面）: {exc}")

    ui.attach_platform(pw)
    try:
        yield ui, pw
    finally:
        try:
            if not ui._closed:
                ui.close()
            elif pw.handle is not None:
                pw.destroy()
        finally:
            renderer = ui.renderer
            if renderer is not None:
                renderer.shutdown()


class TestRealWindowLifecycle:
    def test_create_paint_resize_minimize_restore_close(self, real_ui_window):
        from lyncui.platform.windows import window as win_mod

        ui, pw = real_ui_window
        hwnd = ui.hwnd
        assert hwnd and win_mod.user32.IsWindow(hwnd)

        _paint(ui)
        assert ui.width > 0 and ui.height > 0
        stats = ui.renderer.get_performance_stats()
        assert stats["frame_time_ms"] >= 0

        # resize：渲染目标/层表面按新客户区重建，重新布局 + 绘制不抛异常
        pw.set_size(420, 300)
        _paint(ui)
        client = ui.renderer.get_client_rect(hwnd)
        assert client.width > 0 and client.height > 0
        compositions = getattr(ui.renderer, "_compositions", None)
        if compositions is not None:
            assert compositions[hwnd].surface_size == (client.width, client.height)

        # 最小化 / 恢复（真实 ShowWindow 状态，不依赖事件队列）
        pw.show()
        pw.minimize()
        assert pw.is_minimized() is True
        pw.restore()
        assert pw.is_minimized() is False
        _paint(ui)

        # 关闭：路由表 / HWND / 渲染器窗口资源全部释放
        manager = win_mod._get_window_manager()
        ui.close()
        assert ui.hwnd is None
        assert pw.handle is None
        assert hwnd not in manager._windows
        assert not win_mod.user32.IsWindow(hwnd)

        if compositions is not None:
            assert hwnd not in compositions

    def test_recreate_after_close(self, real_ui_window):
        from lyncui.platform.windows import WindowsWindow
        from lyncui.ui import Text, Window

        ui, _pw = real_ui_window
        first_hwnd = ui.hwnd
        _paint(ui)
        ui.close()

        second_ui = Window(title="T5.3 real backend #2", width=280, height=200, child=Text("AGAIN"))
        second_pw = WindowsWindow("T5.3 real backend #2", 280, 200)
        second_ui.attach_platform(second_pw)
        try:
            assert second_ui.hwnd != first_hwnd
            _paint(second_ui)
            assert second_ui.width > 0
        finally:
            if not second_ui._closed:
                second_ui.close()
            second_ui.renderer.shutdown()


class TestRealDpiSwitch:
    def test_wm_dpichanged_updates_state_and_layout(self, real_ui_window, monkeypatch):
        from lyncui.platform.windows.window import WM_DPICHANGED

        ui, pw = real_ui_window
        _paint(ui)

        old_dpi = pw._current_dpi
        events = []
        ui.on_dpi_changed = lambda old_dpi, new_dpi, scale: events.append((old_dpi, new_dpi, scale))

        suggested = wintypes.RECT(0, 0, 480, 360)
        new_dpi = 144
        wparam = new_dpi | (new_dpi << 16)
        result = pw._handle_special_message(WM_DPICHANGED, wparam, ctypes.addressof(suggested))

        assert result == 0
        ui.event_loop.process_events()
        assert pw._current_dpi == new_dpi
        assert events == [(old_dpi, new_dpi, 1.5)]
        assert ui._needs_layout is True

        # 真实跨屏 DPI 切换时 GetDpiForWindow 会返回新 DPI；测试内固定该值，
        # 验证逻辑尺寸 = 物理客户区 / 总缩放，且布局使用新尺寸。
        monkeypatch.setattr(pw, "get_dpi_scale", lambda: 1.5)
        _paint(ui)
        client = ui.renderer.get_client_rect(ui.hwnd)
        assert ui.width == int(client.width / 1.5)
        assert ui.height == int(client.height / 1.5)

    def test_monitor_query_and_move_to_same_monitor(self, real_ui_window):
        ui, pw = real_ui_window
        _paint(ui)

        monitor = pw.get_monitor()
        assert monitor is not None
        assert monitor.id
        assert monitor.work_rect.width > 0 and monitor.work_rect.height > 0
        assert pw.move_to_monitor(monitor.id) is True
        _paint(ui)


class TestRealLayeredRendering:
    def test_dirty_overlay_repaints_only_its_layer(self, real_ui_window, monkeypatch):
        from lyncui.core import Color
        from lyncui.platform.rendering import BASE_LAYER
        from lyncui.ui import Container

        ui, _pw = real_ui_window
        renderer = ui.renderer
        if not renderer.supports_layers:
            pytest.skip("当前渲染器为单层（D2D），分层断言仅 DComp 可用")

        _paint(ui)
        hwnd = ui.hwnd
        comp = renderer._compositions[hwnd]
        assert comp.layer_order == [BASE_LAYER]

        overlay = Container(width=100, height=60, color=Color(255, 0, 0))
        ui.add_child(overlay)
        ui.show_overlay(overlay, layer="modal")
        token = overlay  # 视觉组 token = 条目根组件（ADR 0005）
        ui._needs_layout = True
        _paint(ui)

        assert token in comp.layer_order
        overlay_layer = comp.layers[token]
        base_layer = comp.layers[BASE_LAYER]
        assert overlay_layer.pending is False

        # 仅浮层请求重绘：base 组保持干净，浮层组标脏（局部更新）
        overlay.request_repaint()
        assert overlay_layer.dirty is True
        assert base_layer.pending is False

        begin_calls = []
        original_begin = renderer._begin_surface_draw

        def _spy(surface, update_rect, rt, offset):
            begin_calls.append(update_rect)
            return original_begin(surface, update_rect, rt, offset)

        monkeypatch.setattr(renderer, "_begin_surface_draw", _spy)
        _paint(ui)

        assert len(begin_calls) == 1
        assert begin_calls[0] is not None  # 有脏区 → 局部更新，而非整表面
        assert overlay_layer.pending is False and overlay_layer.dirty is False

        # 浮层移除：组表面释放（隐藏层清屏），不再残留在合成树
        ui.overlay_host.release(overlay)
        ui._needs_layout = True
        _paint(ui)
        assert token not in comp.layer_order
        assert token not in comp.layers
        assert comp.layer_order == [BASE_LAYER]

    def test_device_lost_injection_recovers_next_frame(self, real_ui_window, monkeypatch):
        from lyncui.platform.rendering import BASE_LAYER
        from lyncui.platform.windows import d2d_renderer as d2d
        from lyncui.platform.windows import dcomp_renderer as dcm

        ui, _pw = real_ui_window
        renderer = ui.renderer
        if not renderer.supports_layers:
            pytest.skip("设备丢失分层恢复仅 DComp 路径可用")

        _paint(ui)
        hwnd = ui.hwnd
        assert hwnd in renderer._compositions

        original_call = dcm._call_com

        def injecting_call(com_obj, slot, argtypes, *args):
            if slot == dcm._DC2_COMMIT:
                return d2d.DXGI_ERROR_DEVICE_REMOVED
            return original_call(com_obj, slot, argtypes, *args)

        monkeypatch.setattr(dcm, "_call_com", injecting_call)
        ui.request_repaint()
        _paint(ui)

        # 恢复入口：释放共享设备链与本窗口全部层表面，请求整窗重绘
        assert dcm._shared_device_bundle is None
        assert renderer._compositions == {}
        assert renderer._device_bundle is None

        # 下一帧重新获取设备链并按全部层首绘重建
        monkeypatch.setattr(dcm, "_call_com", original_call)
        ui.request_repaint()
        _paint(ui)

        comp = renderer._compositions[hwnd]
        assert BASE_LAYER in comp.layer_order
        assert all(layer.content_set for layer in comp.layers.values())


class TestRealResourceLifecycle:
    def test_close_releases_window_route_and_factory_reference(self):
        from lyncui.platform.windows import WindowsWindow
        from lyncui.platform.windows import d2d_renderer as d2d
        from lyncui.platform.windows import window as win_mod
        from lyncui.ui import Text, Window

        baseline_refs = d2d._d2d_factory_refcount
        manager = win_mod._get_window_manager()

        ui = Window(title="T5.3 leak", width=240, height=160, child=Text("LEAK"))
        pw = WindowsWindow("T5.3 leak", 240, 160)
        ui.attach_platform(pw)
        hwnd = ui.hwnd
        renderer = ui.renderer
        try:
            _paint(ui)
            assert hwnd in manager._windows
        finally:
            ui.close()
            renderer.shutdown()

        assert hwnd not in manager._windows
        assert not win_mod.user32.IsWindow(hwnd)
        assert hwnd not in getattr(renderer, "_compositions", {})
        assert hwnd not in getattr(renderer, "_render_targets", {})
        assert d2d._d2d_factory_refcount == baseline_refs
