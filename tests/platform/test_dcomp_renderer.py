"""DirectComposition 分层渲染器测试（Windows 8.1+；不可用时跳过）

覆盖：
- ``is_dcomp_available`` 能力探测（不强制 True——老系统/无 dcomp.dll 时为 False）
- ``DCompRenderer`` 分层协议表面：supports_layers=True、无有效窗口句柄时安全降级、
  cleanup/shutdown 不抛异常
- ``BeginDraw`` updateOffset → RT 变换映射（部分/整表面更新；回归：忽略偏移
  导致更新区内容消失）
- 真实窗口 opt-in 冒烟（``TINY_GUI_REAL_WINDOW_TESTS=1``）：分层归因、层同步、
  脏层独立重绘、浮层移除与清理（CI/服务会话默认跳过）
"""

import os
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DirectComposition 后端仅在 win32")

_REAL_WINDOW_TESTS = os.environ.get("TINY_GUI_REAL_WINDOW_TESTS") == "1"


def _dcomp_available() -> bool:
    try:
        from tiny_gui.platform.windows.dcomp_renderer import is_dcomp_available

        return bool(is_dcomp_available())
    except Exception:
        return False


DCOMP_AVAILABLE = _dcomp_available()


@pytest.fixture
def dcomp_renderer():
    if not DCOMP_AVAILABLE:
        pytest.skip("DirectComposition 不可用（需要 Windows 8.1+ 与 dcomp.dll）")
    from tiny_gui.platform.windows.dcomp_renderer import DCompRenderer

    try:
        renderer = DCompRenderer()
    except Exception as e:  # 设备探测失败（无 D3D11 等）
        pytest.skip(f"DComp 设备创建失败: {e}")
    yield renderer
    renderer.shutdown()


class TestDCompAvailability:
    def test_is_dcomp_available_returns_bool(self):
        from tiny_gui.platform.windows.dcomp_renderer import is_dcomp_available

        assert isinstance(is_dcomp_available(), bool)

    def test_win81_requirement_flag(self):
        # _WIN81_PLUS 为版本判定基准；可用性判定必须包含该条件
        from tiny_gui.platform.windows.dcomp_renderer import is_dcomp_available

        if sys.getwindowsversion()[:2] < (6, 3):
            assert is_dcomp_available() is False


class TestDCompRendererProtocol:
    def test_supports_layers_and_interface(self, dcomp_renderer):
        from tiny_gui.platform.rendering import IRenderer

        assert dcomp_renderer.supports_layers is True
        assert isinstance(dcomp_renderer, IRenderer)
        assert not type(dcomp_renderer).__abstractmethods__

    def test_invalid_hwnd_operations_are_safe(self, dcomp_renderer):
        """无有效窗口句柄时全部操作安全降级（不抛异常、返回空操作上下文）"""
        from tiny_gui.core import Rect
        from tiny_gui.platform.rendering import BASE_LAYER

        dcomp_renderer.mark_layer_dirty(0, BASE_LAYER)
        dcomp_renderer.mark_layer_dirty(0, BASE_LAYER, Rect(0, 0, 10, 10))
        dcomp_renderer.mark_all_layers_dirty(0)
        dcomp_renderer.begin_layered_frame(0, [BASE_LAYER])
        assert dcomp_renderer.should_paint_layer(0, BASE_LAYER) is False
        context = dcomp_renderer.begin_paint_layer(0, BASE_LAYER)
        assert context is not None
        dcomp_renderer.end_paint_layer(0, BASE_LAYER, context)
        dcomp_renderer.end_layered_frame(0)
        dcomp_renderer.cleanup(0)

    def test_damage_rect_conversion(self, dcomp_renderer):
        """逻辑脏区 → 表面 updateRect：保守外扩、钳制、整组退化"""
        from tiny_gui.core import Rect

        update = dcomp_renderer._to_surface_update_rect(Rect(10, 10, 50, 40), 2.0, 934, 569)
        assert update is not None
        # floor(10*2)-3=17；ceil(60*2)+3=123；floor(10*2)-3=17；ceil(50*2)+3=103
        assert (update.left, update.top, update.right, update.bottom) == (17, 17, 123, 103)

        # 近似整表面 → 退化为整表面（None）
        assert dcomp_renderer._to_surface_update_rect(Rect(0, 0, 500, 300), 2.0, 934, 569) is None
        # 完全越界 → None
        assert dcomp_renderer._to_surface_update_rect(Rect(1000, 1000, 10, 10), 2.0, 934, 569) is None
        # 零尺寸表面 → None
        assert dcomp_renderer._to_surface_update_rect(Rect(0, 0, 10, 10), 2.0, 0, 0) is None

    def test_cleanup_and_shutdown_idempotent(self, dcomp_renderer):
        dcomp_renderer.cleanup(12345)
        dcomp_renderer.cleanup(12345)
        # 由 fixture teardown 再做一次 shutdown：此处仅验证不抛异常
        dcomp_renderer.shutdown()
        dcomp_renderer.shutdown()


class TestUpdateOffsetHandling:
    """``BeginDraw`` 的 updateOffset 必须映射为 RT 变换。

    回归背景：曾以"绝对坐标直接绘制"忽略该偏移，由于 DComp 可能把更新
    参考原点放到与请求矩形无关的位置（同一请求实测在 (108,326) 与
    (108,817) 间变化，甚至落在表面可视区之外），部分更新会擦除更新区
    且内容画到错误位置，表现为计数窗口点击后整窗/按钮内容消失。
    """

    @staticmethod
    def _capture(monkeypatch):
        from tiny_gui.platform.windows import dcomp_renderer as dcm

        calls = []
        monkeypatch.setattr(dcm, "d2d_rt_set_transform", lambda rt, m: calls.append((rt, m)))
        return dcm, calls

    def test_partial_update_uses_relative_translation(self, monkeypatch):
        from ctypes import wintypes

        dcm, calls = self._capture(monkeypatch)
        rect = wintypes.RECT(107, 325, 209, 395)
        offset = wintypes.POINT(108, 817)
        dcm.DCompRenderer._apply_update_offset("rt", rect, offset)
        assert len(calls) == 1
        rt, m = calls[0]
        assert rt == "rt"
        # translate(updateOffset − 请求矩形原点) = (108-107, 817-325)
        assert (m._11, m._12, m._21, m._22, m._31, m._32) == (1.0, 0.0, 0.0, 1.0, 1.0, 492.0)

    def test_full_update_translates_by_offset(self, monkeypatch):
        from ctypes import wintypes

        dcm, calls = self._capture(monkeypatch)
        dcm.DCompRenderer._apply_update_offset("rt", None, wintypes.POINT(1, 492))
        assert len(calls) == 1
        _, m = calls[0]
        assert (m._31, m._32) == (1.0, 492.0)

    def test_zero_translation_skips_set_transform(self, monkeypatch):
        from ctypes import wintypes

        dcm, calls = self._capture(monkeypatch)
        # 部分更新：offset 恰好等于请求矩形原点 → 无需平移
        dcm.DCompRenderer._apply_update_offset("rt", wintypes.RECT(107, 325, 209, 395), wintypes.POINT(107, 325))
        # 整表面更新：offset 为 (0,0) → 无需平移
        dcm.DCompRenderer._apply_update_offset("rt", None, wintypes.POINT(0, 0))
        assert calls == []


class TestPartialUpdateClipsDraw:
    """回归：DComp 部分更新（BeginDraw(updateRect)）只限定提交区域，不裁剪
    Direct2D 绘制。若不把上下文裁剪到 updateRect，整棵组件树的半透明绘制
    （斑马纹 / hover 行背景等 alpha 填充）会叠加到更新区外的旧表面像素上，
    表现为「鼠标在第一个表上移动时，第二个表的斑马纹逐帧加深」。
    """

    def test_clip_rect_matches_physical_update_rect(self, monkeypatch):
        from ctypes import wintypes

        from tiny_gui.platform.windows.d2d_context import D2DGraphicsContext
        from tiny_gui.platform.windows.dcomp_renderer_impl import DCompRenderer

        clips = []
        ctx = object.__new__(D2DGraphicsContext)
        ctx.render_target = object()
        ctx._scale = 1.25
        monkeypatch.setattr(
            D2DGraphicsContext,
            "clip_rect",
            lambda self, x, y, w, h: clips.append((x, y, w, h)),
        )
        monkeypatch.setattr(D2DGraphicsContext, "save_clip", lambda self: None)

        rect = wintypes.RECT(19, 209, 1087, 496)
        DCompRenderer._clip_context_to_update_rect(ctx, rect, 1.25)
        assert len(clips) == 1
        x, y, w, h = clips[0]
        assert (x, y, w, h) == pytest.approx((19 / 1.25, 209 / 1.25, (1087 - 19) / 1.25, (496 - 209) / 1.25))

    def test_end_paint_layer_restores_clip_before_dispose(self, dcomp_renderer):
        """局部更新裁剪必须与 dispose 配对（裁剪栈成对，不泄漏到下一帧）。"""
        from tiny_gui.platform.windows.d2d_context import D2DGraphicsContext

        order = []
        ctx = object.__new__(D2DGraphicsContext)
        ctx.render_target = None
        ctx._dcomp_update_clipped = True
        ctx.restore_clip = lambda: order.append("restore_clip")  # type: ignore[method-assign]
        ctx.dispose = lambda: order.append("dispose")  # type: ignore[method-assign]

        dcomp_renderer.end_paint_layer(0, "token", ctx)
        assert order == ["restore_clip", "dispose"]


@pytest.mark.skipif(
    not _REAL_WINDOW_TESTS,
    reason="真实窗口测试需交互式桌面：设置 TINY_GUI_REAL_WINDOW_TESTS=1 启用",
)
class TestDCompRealWindow:
    """opt-in 冒烟：真实（隐藏）窗口驱动完整分层绘制链路"""

    def _build(self, dcomp_renderer):
        from tiny_gui.core import Color
        from tiny_gui.platform.windows import WindowsWindow
        from tiny_gui.ui import Container, Text, Window

        base = Container(width=320, height=240, color=Color(0, 128, 255), child=Text("BASE"))
        win = Window(title="dcomp-test", width=320, height=240, child=base, renderer=dcomp_renderer)
        pw = WindowsWindow("dcomp-test", 320, 240)
        win.attach_platform(pw)
        return win, pw

    def test_resize_rebuilds_with_single_frame_commit(self, dcomp_renderer, monkeypatch):
        """回归：resize 重建层表面期间不得提交空树/无内容树（整窗闪烁根因）。

        结构变更（``RemoveAllVisuals`` / ``AddVisual``）与表面重建必须与
        内容更新合并为帧末单次 Commit。回归背景：曾由 ``_check_size_change``
        与 ``_reconcile_layers`` 先行提交中间态，拖动窗口每个 WM_SIZE 步骤
        都会把空视觉树提呈给合成器 → 整窗闪白后内容才回来。
        """
        import ctypes
        from ctypes import byref, c_void_p, wintypes

        from tiny_gui.core import Color
        from tiny_gui.platform.windows import dcomp_renderer as dcm
        from tiny_gui.ui import Container

        device_ptr = (
            ctypes.cast(dcomp_renderer._device_bundle.dcomp_device, c_void_p).value
            if dcomp_renderer._device_bundle.dcomp_device
            else None
        )
        commits = []
        original_call = dcm._call_com

        def spy(com_obj, slot, argtypes, *args):
            if slot == dcm._DC2_COMMIT:
                ptr = ctypes.cast(com_obj, c_void_p).value if com_obj else None
                if ptr == device_ptr:
                    commits.append(1)
            return original_call(com_obj, slot, argtypes, *args)

        monkeypatch.setattr(dcm, "_call_com", spy)

        win, pw = self._build(dcomp_renderer)
        try:
            win.on_paint_requested(win.hwnd)
            commits.clear()

            # 尺寸变化：丢弃全部组表面并按新尺寸重建（整个帧只允许帧末一次提交）
            pw.set_size(480, 360)
            win.on_paint_requested(win.hwnd)

            comp = dcomp_renderer._compositions[win.hwnd]
            client = wintypes.RECT()
            dcm.user32.GetClientRect(win.hwnd, byref(client))
            assert comp.surface_size == (client.right - client.left, client.bottom - client.top)
            assert len(commits) == 1, "resize 帧出现中间态提交（空树 → 闪白）"
            assert all(layer.content_set for layer in comp.layers.values())
            assert all(not layer.pending for layer in comp.layers.values())

            # 浮层开关（视觉树结构增删）同样合并为帧末单次提交
            overlay = Container(width=100, height=60, color=Color(255, 0, 0))
            win.add_child(overlay)
            win.show_overlay(overlay, layer="modal")
            win._needs_layout = True
            commits.clear()
            win.on_paint_requested(win.hwnd)
            assert len(commits) == 1, "浮层结构变化帧出现中间态提交"
        finally:
            if not win._closed:
                win.close()

    def test_layered_frames_attribution_and_cleanup(self, dcomp_renderer):
        from tiny_gui.core import Color
        from tiny_gui.platform.rendering import BASE_LAYER
        from tiny_gui.ui import Container

        win, _pw = self._build(dcomp_renderer)
        try:
            # 首帧：仅 base 视觉组
            win.on_paint_requested(win.hwnd)
            comp = dcomp_renderer._compositions[win.hwnd]
            assert comp.layer_order == [BASE_LAYER]

            # 新增浮层：声明新组（token = OverlayLayer），由渲染器建组并首绘
            overlay = Container(width=100, height=60, color=Color(255, 0, 0))
            win.add_child(overlay)
            win.show_overlay(overlay, layer="modal")
            layer_token = win.overlay_host.layer_for(overlay)
            assert layer_token is not None
            win._needs_layout = True
            win.on_paint_requested(win.hwnd)
            comp = dcomp_renderer._compositions[win.hwnd]
            assert comp.layer_order == [BASE_LAYER, layer_token]

            # 浮层内组件请求重绘 → 渲染器只把浮层组标脏（附脏区提示）；base 组保持干净
            overlay.request_repaint()
            overlay_layer = comp.layers[layer_token]
            base_layer = comp.layers[BASE_LAYER]
            assert overlay_layer.dirty is True
            assert overlay_layer.dirty_full is False
            assert overlay_layer.dirty_rect is not None
            assert base_layer.pending is False

            # 监听表面更新调用：仅浮层组被绘制，且走局部更新（updateRect 非空）
            begin_calls = []
            original_begin = dcomp_renderer._begin_surface_draw

            def _spy(surface, update_rect, rt, offset):
                begin_calls.append(update_rect)
                return original_begin(surface, update_rect, rt, offset)

            dcomp_renderer._begin_surface_draw = _spy
            try:
                win.on_paint_requested(win.hwnd)
            finally:
                dcomp_renderer._begin_surface_draw = original_begin

            assert len(begin_calls) == 1 and begin_calls[0] is not None  # 脏区局部更新
            assert overlay_layer.pending is False and overlay_layer.dirty is False
            assert overlay_layer.pending_rect is None

            # 浮层移除：声明列表收敛，渲染器销毁对应组
            win.overlay_host.release(overlay)
            win.on_paint_requested(win.hwnd)
            assert dcomp_renderer._compositions[win.hwnd].layer_order == [BASE_LAYER]
        finally:
            if not win._closed:
                win.close()
