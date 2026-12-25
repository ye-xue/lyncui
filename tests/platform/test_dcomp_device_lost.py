"""T3.3: DComp / D2D 设备丢失恢复测试（注入假 HRESULT，不依赖真实 GPU 重置）。

覆盖：
- EndDraw / Commit 返回设备丢失 HRESULT 时进入统一恢复入口
- 恢复释放设备链与全部层表面、保留当前帧 EndPaint 状态、请求整窗重绘
- 下一帧重新获取设备链，新建层天然 pending（全部重绘）
- 恢复窗口期内超过上限后永久降级到 D2D 单层渲染
- D2D 单层路径识别设备丢失并丢弃渲染目标
"""

import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows Direct2D / DirectComposition only",
)


@pytest.fixture
def dcomp():
    return pytest.importorskip("lyncui.platform.windows.dcomp_renderer")


@pytest.fixture
def d2d():
    return pytest.importorskip("lyncui.platform.windows.d2d_renderer")


def _make_renderer_stub(dcomp):
    """不经过真实 DComp 初始化的渲染器骨架（仅填充恢复路径所需状态）"""
    r = object.__new__(dcomp.DCompRenderer)
    r._compositions = {}
    r._layer_brushes = {}
    r._frame_active = set()
    r._device_bundle = None
    r._device_lost_timestamps = []
    r._layers_disabled = False
    r._shutdown_done = False
    r._factories_acquired = False
    # D2DRenderer 基类资源（cleanup 路径使用）
    r._render_targets = {}
    r._last_size = {}
    r._paint_structs = {}
    r._rt_software = {}
    r._per_hwnd_brushes = {}
    r._shared_strokes = {}
    r._shared_text_formats = {}
    r._shared_text_layouts = SimpleNamespace(clear=lambda: None)
    r._bitmap_cache = {}
    r._image_bitmap_cache = {}
    r._window_scales = {}
    r._frame_start_time = 0.0
    r._last_frame_time = 0.0
    r._fps = 0.0
    r._draw_calls = 0
    return r


def _fake_bundle(value: int):
    return SimpleNamespace(
        dcomp_device=value,
        d2d_device=value + 1,
        dxgi_device=value + 2,
        d3d_device=value + 3,
    )


def _add_composition(r, dcomp, hwnd=1):
    comp = dcomp._WindowComposition()
    comp.root_visual = 100
    comp.target = 101
    layer = dcomp._LayerState()
    layer.surface = 200
    layer.visual = 201
    comp.layers["base"] = layer
    comp.layer_order = ["base"]
    r._compositions[hwnd] = comp
    return comp


class TestDeviceLostRecovery:
    def test_loss_releases_chain_and_rebuilds_next_frame(self, dcomp, monkeypatch):
        r = _make_renderer_stub(dcomp)
        old_bundle = _fake_bundle(10)
        new_bundle = _fake_bundle(20)
        monkeypatch.setattr(dcomp, "_shared_device_bundle", old_bundle)
        r._device_bundle = old_bundle
        _add_composition(r, dcomp)

        # 当前帧尚未 EndPaint
        r._frame_active.add(1)
        r._paint_structs[1] = dcomp.PAINTSTRUCT_D2D()

        released = []
        monkeypatch.setattr(dcomp, "com_release", lambda ptr: released.append(ptr))
        invalidated = []
        monkeypatch.setattr(
            dcomp.user32,
            "InvalidateRect",
            lambda hwnd, rect, erase: invalidated.append((hwnd, rect, erase)) or 1,
        )

        r._handle_device_lost(1, "unit-test")

        assert dcomp._shared_device_bundle is None
        assert r._device_bundle is None
        assert r._compositions == {}
        assert set(released) == {10, 11, 12, 13, 100, 101, 200, 201}
        assert invalidated == [(1, None, False)]
        # BeginPaint 状态保留，end_layered_frame 仍能正常 EndPaint
        assert 1 in r._frame_active
        assert 1 in r._paint_structs

        # 下一帧：重新获取设备链并创建全部层（新建层天然 pending）
        monkeypatch.setattr(dcomp, "_acquire_composition_device", lambda: new_bundle)
        assert r._ensure_device_bundle() is True
        assert r._device_bundle is new_bundle
        assert r.supports_layers is True

        new_comp = _add_composition(r, dcomp)
        assert r.should_paint_layer(1, "base") is True
        assert new_comp.layers["base"].pending is True

    def test_repeated_loss_degrades_to_single_layer(self, dcomp, monkeypatch):
        r = _make_renderer_stub(dcomp)
        monkeypatch.setattr(dcomp, "_shared_device_bundle", None)
        invalidated = []
        monkeypatch.setattr(dcomp.user32, "InvalidateRect", lambda *a: invalidated.append(a) or 1)

        # 固定时钟：4 次丢失均落在恢复窗口内
        clock = [100.0]
        monkeypatch.setattr(dcomp.time, "monotonic", lambda: clock[0])

        for _ in range(4):
            r._handle_device_lost(1, "unit-test")

        assert r.supports_layers is False
        assert r._layers_disabled is True
        assert r._device_bundle is None
        assert len(invalidated) == 4

        # 降级后不再尝试重建设备链
        assert r._ensure_device_bundle() is False


class TestHresultDetection:
    def test_end_draw_device_lost_routes_to_recovery(self, dcomp, d2d, monkeypatch):
        r = _make_renderer_stub(dcomp)
        _add_composition(r, dcomp)
        monkeypatch.setattr(dcomp, "_call_com", lambda *a, **k: d2d.DXGI_ERROR_DEVICE_REMOVED)
        recovered = []
        monkeypatch.setattr(r, "_handle_device_lost", lambda hwnd, source: recovered.append((hwnd, source)))

        r.end_paint_layer(1, "base", SimpleNamespace())

        assert recovered == [(1, "EndDraw(layer=base)")]

    def test_commit_device_lost_routes_to_recovery_after_end_paint(self, dcomp, d2d, monkeypatch):
        r = _make_renderer_stub(dcomp)
        _add_composition(r, dcomp)
        r._device_bundle = _fake_bundle(10)
        r._frame_active.add(1)
        r._paint_structs[1] = dcomp.PAINTSTRUCT_D2D()

        monkeypatch.setattr(dcomp, "_call_com", lambda *a, **k: d2d.DXGI_ERROR_DEVICE_REMOVED)
        events = []
        monkeypatch.setattr(dcomp.user32, "EndPaint", lambda hwnd, ps: events.append("end_paint") or 1)
        monkeypatch.setattr(r, "_handle_device_lost", lambda hwnd, source: events.append(f"recover:{source}"))

        r.end_layered_frame(1)

        # 恢复必须在 EndPaint 之后（cleanup 会释放 paint struct）
        assert events == ["end_paint", "recover:Commit"]

    def test_normal_hresult_is_not_treated_as_device_lost(self, d2d):
        assert d2d.is_device_lost_hresult(d2d.DXGI_ERROR_DEVICE_REMOVED) is True
        assert d2d.is_device_lost_hresult(d2d.DXGI_ERROR_DEVICE_RESET) is True
        assert d2d.is_device_lost_hresult(d2d.DXGI_ERROR_DRIVER_INTERNAL_ERROR) is True
        assert d2d.is_device_lost_hresult(d2d.D2DERR_RECREATE_TARGET) is False
        assert d2d.is_device_lost_hresult(0) is False


class TestD2DDeviceLost:
    def test_end_paint_drops_render_target_and_requests_repaint(self, d2d, monkeypatch):
        r = object.__new__(d2d.D2DRenderer)
        r._render_targets = {1: 123}
        r._per_hwnd_brushes = {}
        r._bitmap_cache = {}
        r._image_bitmap_cache = {}
        r._paint_structs = {}
        r._frame_start_time = 0.0
        r._last_frame_time = 0.0
        r._fps = 0.0

        context = object.__new__(d2d.D2DGraphicsContext)
        context.render_target = 123

        monkeypatch.setattr(d2d, "d2d_rt_end_draw", lambda rt: d2d.DXGI_ERROR_DEVICE_REMOVED)
        monkeypatch.setattr(d2d.D2DGraphicsContext, "dispose", lambda self: None)
        # 假 RT 指针不能交给真实 COM Release
        monkeypatch.setattr(d2d, "com_release", lambda ptr: None)
        invalidated = []
        monkeypatch.setattr(
            d2d.user32,
            "InvalidateRect",
            lambda hwnd, rect, erase: invalidated.append((hwnd, rect, erase)) or 1,
        )

        r.end_paint(1, context)

        assert 1 not in r._render_targets
        assert invalidated == [(1, None, False)]
