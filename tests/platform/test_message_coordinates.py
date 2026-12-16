"""P0-3: Windows 消息坐标解码测试

覆盖：
- 0xFFFF / 负 lparam 的有符号扩展（GET_X/Y_LPARAM 语义）
- 拖拽出窗口的负客户区坐标
- 多屏负屏幕坐标（左侧/上方监视器）
- WM_CONTEXTMENU 键盘唤出的 (-1, -1) 判定
- 物理像素 → 逻辑像素换算（负值不 wrap 成 6 万+）
"""

import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


class TestSignedWordDecoding:
    def test_low_word_negative_one(self):
        from tiny_gui.platform.windows.coordinates import signed_low_word

        assert signed_low_word(0xFFFF) == -1
        assert signed_low_word(0xFFFFFFFF) == -1

    def test_high_word_negative_one(self):
        from tiny_gui.platform.windows.coordinates import signed_high_word

        assert signed_high_word(0xFFFF0000) == -1
        assert signed_high_word(0xFFFFFFFF) == -1

    def test_positive_values_unchanged(self):
        from tiny_gui.platform.windows.coordinates import signed_high_word, signed_low_word

        assert signed_low_word(300) == 300
        assert signed_high_word(300 << 16) == 300

    def test_sign_boundary(self):
        from tiny_gui.platform.windows.coordinates import signed_low_word

        assert signed_low_word(32767) == 32767
        assert signed_low_word(0x8000) == -32768

    def test_unsigned_helpers(self):
        from tiny_gui.platform.windows.coordinates import unsigned_high_word, unsigned_low_word

        assert unsigned_low_word(0xFFFFFFFF) == 0xFFFF
        assert unsigned_high_word(0xFFFFFFFF) == 0xFFFF


class TestDecodePoint:
    def test_context_menu_keyboard_sentinel(self):
        from tiny_gui.platform.windows.coordinates import decode_point, is_negative_one_point

        point = decode_point(0xFFFFFFFF)
        assert point == (-1, -1)
        assert is_negative_one_point(point) is True
        assert is_negative_one_point((0xFFFF, 0xFFFF)) is False

    def test_drag_outside_window_negative_client_coords(self):
        """拖拽出窗口左上角：客户区坐标 (-5, -12) 不能变成 65531"""
        from tiny_gui.platform.windows.coordinates import decode_point

        lparam = ((-12 & 0xFFFF) << 16) | (-5 & 0xFFFF)
        assert decode_point(lparam) == (-5, -12)

    def test_multimonitor_negative_screen_coords(self):
        """多屏左侧显示器：屏幕坐标可为负（如 x=-1920）"""
        from tiny_gui.platform.windows.coordinates import decode_point

        lparam = ((-1920 & 0xFFFF) << 16) | 300
        assert decode_point(lparam) == (300, -1920)

    def test_negative_lparam_as_python_int(self):
        """ctypes 以有符号 int 传入 lparam 时行为一致"""
        from tiny_gui.platform.windows.coordinates import decode_point

        assert decode_point(-1) == (-1, -1)


class TestDecodeSize:
    def test_decode_size(self):
        from tiny_gui.platform.windows.coordinates import decode_size

        assert decode_size((400 << 16) | 800) == (800, 400)

    def test_large_size_unsigned(self):
        from tiny_gui.platform.windows.coordinates import decode_size

        assert decode_size((60000 << 16) | 50000) == (50000, 60000)


class TestWheelDelta:
    def test_positive_delta(self):
        from tiny_gui.platform.windows.coordinates import wheel_delta

        assert wheel_delta(120 << 16) == 120

    def test_negative_delta(self):
        from tiny_gui.platform.windows.coordinates import wheel_delta

        assert wheel_delta((-120 & 0xFFFF) << 16) == -120

    def test_negative_wparam_python_int(self):
        from tiny_gui.platform.windows.coordinates import wheel_delta

        assert wheel_delta(-120 << 16) == -120


class TestPhysicalToLogical:
    def test_negative_physical_not_wrapped(self):
        from tiny_gui.platform.windows.coordinates import physical_to_logical

        assert physical_to_logical(-5, -12, 1.0) == (-5, -12)

    def test_scale_conversion(self):
        from tiny_gui.platform.windows.coordinates import physical_to_logical

        assert physical_to_logical(300, 150, 1.5) == (200, 100)

    def test_zero_scale_falls_back_to_identity(self):
        from tiny_gui.platform.windows.coordinates import physical_to_logical

        assert physical_to_logical(10, 20, 0) == (10, 20)


class TestWindowCoordinateHelpers:
    """WindowsWindow 实例级坐标换算（不创建真实窗口）"""

    def _make_window(self, monkeypatch, dpi_scale=1.0, scale_factor=1.0):
        from tiny_gui.platform.windows import window as win_mod

        win = object.__new__(win_mod.WindowsWindow)
        win._hwnd = 123
        win._scale_factor = scale_factor
        monkeypatch.setattr(win, "get_dpi_scale", lambda: dpi_scale)
        return win, win_mod

    def test_client_point_negative_and_scaled(self, monkeypatch):
        win, _ = self._make_window(monkeypatch, dpi_scale=1.0, scale_factor=2.0)
        lparam = ((-12 & 0xFFFF) << 16) | (-5 & 0xFFFF)
        assert win._client_point_from_lparam(lparam) == (-2, -6)  # round(-5/2), round(-12/2)

    def test_screen_point_sign_extended_before_conversion(self, monkeypatch):
        win, win_mod = self._make_window(monkeypatch, dpi_scale=1.0, scale_factor=1.5)
        captured = {}

        def fake_screen_to_client(hwnd, pt_ref):
            pt = pt_ref._obj
            captured["input"] = (pt.x, pt.y)
            pt.x = pt.x + 300
            pt.y = pt.y + 600
            return 1

        monkeypatch.setattr(win_mod.user32, "ScreenToClient", fake_screen_to_client)

        # 多屏负坐标：屏幕 (-300, -1920)
        lparam = ((-1920 & 0xFFFF) << 16) | (-300 & 0xFFFF)
        x, y = win._screen_point_from_lparam(lparam)

        assert captured["input"] == (-300, -1920)
        assert x == round(0 / 1.5)  # -300 + 300
        assert y == round(-1320 / 1.5)  # -1920 + 600

    def test_context_menu_sentinel_detected_via_decode(self):
        from tiny_gui.platform.windows.coordinates import decode_point, is_negative_one_point

        assert is_negative_one_point(decode_point(0xFFFFFFFF)) is True

    @staticmethod
    def _dispatch_fake(monkeypatch, msg, event):
        from tiny_gui.platform.windows import window as win_mod

        win = object.__new__(win_mod.WindowsWindow)
        win._hwnd = 123
        dispatched = []

        class _Root:
            def dispatch_event(self, evt):
                dispatched.append(evt)

        win._root_component = _Root()
        monkeypatch.setattr(win, "_handle_special_message", lambda *args: None)
        monkeypatch.setattr(win, "_convert_message_to_event", lambda *args: event)
        assert win._dispatch_message(msg, 0, 0) == 0
        return dispatched

    def test_mouse_rbutton_up_synthesizes_context_menu(self, monkeypatch):
        """WM_RBUTTONUP 被消费后不再走 DefWindowProc，需补发 CONTEXT_MENU。"""
        from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent

        mouse_event = MouseInputEvent(EventType.MOUSE_UP, MouseEvent(x=30, y=40, button="right"))
        dispatched = self._dispatch_fake(monkeypatch, 0x0205, mouse_event)

        assert [e.type for e in dispatched] == [EventType.MOUSE_UP, EventType.CONTEXT_MENU]
        context = dispatched[1]
        assert (context.mouse.x, context.mouse.y) == (30, 40)
        assert context.mouse.button == "right"

    def test_other_mouse_up_does_not_synthesize_context_menu(self, monkeypatch):
        from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent

        mouse_event = MouseInputEvent(EventType.MOUSE_UP, MouseEvent(x=30, y=40, button="left"))
        dispatched = self._dispatch_fake(monkeypatch, 0x0202, mouse_event)

        assert [e.type for e in dispatched] == [EventType.MOUSE_UP]


class TestWindowGeometryScale:
    """WindowsWindow 几何换算：逻辑像素 ↔ 物理像素统一用总缩放（系统 DPI × 自定义缩放）

    回归：set_size/set_bounds/get_client_rect 曾只除/乘系统 DPI，忽略自定义
    scale_factor —— 缩放≠1 时 resize 后的逻辑尺寸会被 _on_paint 缩水。
    """

    def _make_window(self, monkeypatch, dpi_scale=1.0, scale_factor=1.0):
        from tiny_gui.platform.windows import window as win_mod

        win = object.__new__(win_mod.WindowsWindow)
        win._hwnd = 123
        win._scale_factor = scale_factor
        monkeypatch.setattr(win, "get_dpi_scale", lambda: dpi_scale)
        return win, win_mod

    def test_set_size_uses_total_scale(self, monkeypatch):
        win, win_mod = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        captured = {}

        def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
            captured["size"] = (w, h)
            return 1

        monkeypatch.setattr(win_mod.user32, "SetWindowPos", fake_set_window_pos)
        win.set_size(200, 100)
        assert captured["size"] == (600, 300)  # 200×(2.0×1.5), 100×(2.0×1.5)

    def test_set_position_uses_total_scale(self, monkeypatch):
        win, win_mod = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        captured = {}

        def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
            captured["position"] = (x, y)
            return 1

        monkeypatch.setattr(win_mod.user32, "SetWindowPos", fake_set_window_pos)
        win.set_position(10, 20)
        assert captured["position"] == (30, 60)  # 10×(2.0×1.5), 20×(2.0×1.5)

    def test_get_position_divides_by_total_scale(self, monkeypatch):
        win, win_mod = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)

        def fake_get_window_rect(hwnd, ref):
            ref._obj.left = 300
            ref._obj.top = 150
            ref._obj.right = 900
            ref._obj.bottom = 450
            return 1

        monkeypatch.setattr(win_mod.user32, "GetWindowRect", fake_get_window_rect)
        assert win.get_position() == (100, 50)  # 300/(2.0×1.5), 150/(2.0×1.5)

    def test_set_bounds_uses_total_scale(self, monkeypatch):
        win, win_mod = self._make_window(monkeypatch, dpi_scale=1.0, scale_factor=2.0)
        captured = {}

        def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
            captured["bounds"] = (x, y, w, h)
            return 1

        monkeypatch.setattr(win_mod.user32, "SetWindowPos", fake_set_window_pos)
        win.set_bounds(10, 20, 300, 150)
        assert captured["bounds"] == (20, 40, 600, 300)  # 位置与尺寸同用总缩放

    def test_get_client_rect_divides_by_total_scale(self, monkeypatch):
        from tiny_gui.core import Rect

        win, win_mod = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)

        def fake_get_client_rect(hwnd, ref):
            ref._obj.left = 0
            ref._obj.top = 0
            ref._obj.right = 600
            ref._obj.bottom = 300
            return 1

        monkeypatch.setattr(win_mod.user32, "GetClientRect", fake_get_client_rect)
        assert win.get_client_rect() == Rect(0, 0, 200, 100)

    def test_resize_round_trip_consistency(self, monkeypatch):
        """set_size(w) 后按总缩放反算逻辑宽度应仍为 w（回归：曾被缩水）"""
        win, win_mod = self._make_window(monkeypatch, dpi_scale=1.25, scale_factor=1.5)
        captured = {}

        def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
            captured["physical"] = (w, h)
            return 1

        monkeypatch.setattr(win_mod.user32, "SetWindowPos", fake_set_window_pos)
        # 取总缩放（1.875）下物理像素为整数的组合：750/1.875=400、600/1.875=320
        win.set_size(400, 320)

        pw, ph = captured["physical"]
        total = win.get_total_scale()
        assert int(pw / total) == 400
        assert int(ph / total) == 320


class TestWindowClientSizeSemantics:
    """窗口尺寸按客户区语义换算：物理外框 = 客户区物理 + 非客户区装饰。"""

    def _make_window(self, monkeypatch, *, dpi_scale=1.0, scale_factor=1.0, frameless=False):
        from tiny_gui.platform.windows import window as win_mod

        win = object.__new__(win_mod.WindowsWindow)
        win._hwnd = 123
        win._scale_factor = scale_factor
        win._frameless = frameless
        win._frame_visible = True
        win._current_dpi = int(96 * dpi_scale)
        win._fullscreen_state = None
        monkeypatch.setattr(win, "get_dpi_scale", lambda: dpi_scale)
        monkeypatch.setattr(
            win_mod,
            "_GetWindowLong",
            lambda hwnd, index: 0x00CF0000 if index == win_mod.GWL_STYLE else 0,
        )
        captured = {}

        def fake_adjust_for_dpi(rect_ref, style, has_menu, ex_style, dpi):
            rect = rect_ref._obj
            rect.left = 0
            rect.top = 0
            rect.right += 10
            rect.bottom += 40
            return 1

        def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
            captured["rect"] = (x, y, w, h)
            return 1

        def fake_get_client_rect(hwnd, ref):
            rect = ref._obj
            rect.left = 0
            rect.top = 0
            rect.right = 600
            rect.bottom = 300
            return 1

        monkeypatch.setattr(
            win_mod,
            "user32",
            SimpleNamespace(
                AdjustWindowRectExForDpi=fake_adjust_for_dpi,
                SetWindowPos=fake_set_window_pos,
                GetClientRect=fake_get_client_rect,
            ),
        )
        return win, captured

    def test_set_size_expands_client_size_to_outer_window(self, monkeypatch):
        win, captured = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        win.set_size(200, 100)
        # 客户区 200×3=600、100×3=300，外框各加 10 / 40
        assert captured["rect"] == (0, 0, 610, 340)

    def test_set_size_frameless_uses_client_size_directly(self, monkeypatch):
        win, captured = self._make_window(
            monkeypatch, dpi_scale=2.0, scale_factor=1.5, frameless=True
        )
        win.set_size(200, 100)
        assert captured["rect"] == (0, 0, 600, 300)

    def test_set_bounds_scales_position_and_expands_client_size(self, monkeypatch):
        win, captured = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        win.set_bounds(10, 20, 300, 150)
        # 位置 10×3 / 20×3；客户区 300×3+10、150×3+40
        assert captured["rect"] == (30, 60, 910, 490)

    def test_get_size_returns_physical_client_size(self, monkeypatch):
        win, _captured = self._make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        assert win.get_size() == (600, 300)
