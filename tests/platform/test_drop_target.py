"""禁用文件拖放的 OLE IDropTarget 拒绝目标测试（不需要窗口）。"""

import ctypes
import sys
from ctypes import byref, pointer, wintypes

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-specific platform tests")


def _module():
    from tiny_gui.platform.windows import drop_target

    return drop_target


def test_guid_matches_exact_iid_only():
    dt = _module()
    assert dt._guid_matches(dt.IID_IDropTarget, dt.IID_IDropTarget)
    assert dt._guid_matches(dt.IID_IUnknown, dt.IID_IUnknown)
    assert not dt._guid_matches(dt.IID_IUnknown, dt.IID_IDropTarget)


def test_query_interface_accepts_drop_target_and_rejects_unknown():
    dt = _module()
    target = dt.DropRejectTarget(0)

    out = ctypes.c_void_p()
    unknown = dt.GUID(0x11111111, 0x2222, 0x3333, (1, 2, 3, 4, 5, 6, 7, 8))

    assert target._query_interface(None, pointer(dt.IID_IDropTarget), pointer(out)) == dt.S_OK
    assert out.value == ctypes.addressof(target._interface)

    out = ctypes.c_void_p()
    assert target._query_interface(None, pointer(unknown), pointer(out)) == dt.E_NOINTERFACE
    assert not out.value


def test_vtable_rejects_enter_over_and_drop():
    dt = _module()
    target = dt.DropRejectTarget(0)
    vtbl = target._interface.lpVtbl.contents
    this = ctypes.addressof(target._interface)
    point = ctypes.c_uint64((20 << 32) | 10)  # POINTL(x=10, y=20)，按值传递

    effect = wintypes.DWORD(1)  # DROPEFFECT_COPY
    assert vtbl.DragEnter(this, None, 0, point, byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_NONE

    effect.value = 1
    assert vtbl.DragOver(this, 0, point, byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_NONE

    effect.value = 1
    assert vtbl.Drop(this, None, 0, point, byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_NONE

    assert vtbl.DragLeave(this) == dt.S_OK


def _pointl(x: int, y: int):
    return ctypes.c_uint64(((y & 0xFFFFFFFF) << 32) | (x & 0xFFFFFFFF))


def _accept_target(dt, calls):
    target = dt.FileDropTarget(
        0,
        on_enter=lambda files, x, y: calls.append(("enter", files, x, y)),
        on_over=lambda files, x, y: calls.append(("over", files, x, y)),
        on_leave=lambda files, x, y: calls.append(("leave", files, x, y)),
        on_drop=lambda files, x, y: calls.append(("drop", files, x, y)),
    )
    target._extract_files = lambda data_object: [r"C:\a.txt"]
    return target


def test_accept_target_emits_enter_over_and_copy_effect():
    dt = _module()
    calls = []
    target = _accept_target(dt, calls)
    vtbl = target._interface.lpVtbl.contents
    this = ctypes.addressof(target._interface)
    effect = wintypes.DWORD(0)

    assert vtbl.DragEnter(this, None, 0, _pointl(10, 20), byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_COPY
    assert calls == [("enter", [r"C:\a.txt"], 10, 20)]

    effect.value = 0
    assert vtbl.DragOver(this, 0, _pointl(30, 40), byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_COPY
    assert calls[-1] == ("over", [r"C:\a.txt"], 30, 40)


def test_accept_target_leave_uses_last_point_and_clears_files():
    dt = _module()
    calls = []
    target = _accept_target(dt, calls)
    vtbl = target._interface.lpVtbl.contents
    this = ctypes.addressof(target._interface)
    effect = wintypes.DWORD(0)

    vtbl.DragEnter(this, None, 0, _pointl(10, 20), byref(effect))
    vtbl.DragOver(this, 0, _pointl(30, 40), byref(effect))
    calls.clear()

    assert vtbl.DragLeave(this) == dt.S_OK
    assert calls == [("leave", [r"C:\a.txt"], 30, 40)]

    # 离开后没有缓存的文件数据：DragOver 不再接受，也不发回调
    effect.value = 0
    calls.clear()
    assert vtbl.DragOver(this, 0, _pointl(30, 40), byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_NONE
    assert calls == []


def test_accept_target_drop_uses_cached_files_and_clears_state():
    dt = _module()
    calls = []
    target = _accept_target(dt, calls)
    vtbl = target._interface.lpVtbl.contents
    this = ctypes.addressof(target._interface)
    effect = wintypes.DWORD(0)

    vtbl.DragEnter(this, None, 0, _pointl(10, 20), byref(effect))
    calls.clear()
    effect.value = 0

    assert vtbl.Drop(this, None, 0, _pointl(50, 60), byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_COPY
    assert calls == [("drop", [r"C:\a.txt"], 50, 60)]

    # Drop 后缓存已清空；没有新 DragEnter 时再次 Drop 不产出事件
    calls.clear()
    target._extract_files = lambda data_object: []
    effect.value = 0
    assert vtbl.Drop(this, None, 0, _pointl(50, 60), byref(effect)) == dt.S_OK
    assert effect.value == dt.DROPEFFECT_NONE
    assert calls == []


def test_accept_target_rejects_when_no_files():
    dt = _module()
    calls = []
    target = dt.FileDropTarget(
        0,
        on_enter=lambda files, x, y: calls.append(("enter", files, x, y)),
        on_over=lambda files, x, y: calls.append(("over", files, x, y)),
    )
    target._extract_files = lambda data_object: []
    vtbl = target._interface.lpVtbl.contents
    this = ctypes.addressof(target._interface)
    effect = wintypes.DWORD(1)

    assert vtbl.DragEnter(this, None, 0, _pointl(10, 20), byref(effect)) == dt.S_OK

    assert effect.value == dt.DROPEFFECT_NONE
    assert calls == []


def test_decode_pointl_negative_coordinates():
    dt = _module()
    point = _pointl(-10, -20)
    assert dt._decode_pointl(point) == (-10, -20)


def test_extract_files_handles_missing_data_object():
    dt = _module()
    target = dt.FileDropTarget(0)
    assert target._extract_files(None) == []


def test_extract_files_reads_cf_hdrop_from_data_object(monkeypatch):
    from types import SimpleNamespace

    dt = _module()
    received = {}
    released = []

    def fake_get_data(this, fmt_ptr, medium_ptr):
        fmt = fmt_ptr.contents
        received["cfFormat"] = fmt.cfFormat
        received["tymed"] = fmt.tymed
        medium = medium_ptr.contents
        medium.tymed = dt.TYMED_HGLOBAL
        medium.hGlobal = 1234
        return dt.S_OK

    class _FakeDataObject(ctypes.Structure):
        _fields_ = [("lpVtbl", ctypes.POINTER(dt._IDataObjectVtbl))]

    vtbl = dt._IDataObjectVtbl()
    vtbl.GetData = dt._GetData(fake_get_data)
    obj = _FakeDataObject()
    obj.lpVtbl = ctypes.cast(ctypes.pointer(vtbl), ctypes.POINTER(dt._IDataObjectVtbl))
    monkeypatch.setattr(dt, "_files_from_hdrop", lambda hdrop: [r"C:\x.txt"])
    monkeypatch.setattr(
        dt,
        "ole32",
        SimpleNamespace(ReleaseStgMedium=lambda medium_ptr: released.append("released") or 0),
    )

    files = dt.FileDropTarget._extract_files(ctypes.addressof(obj))

    assert files == [r"C:\x.txt"]
    assert received == {"cfFormat": dt.CF_HDROP, "tymed": dt.TYMED_HGLOBAL}
    assert released == ["released"]


def test_files_from_hdrop_reads_wide_paths():
    dt = _module()
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p

    class DROPFILES(ctypes.Structure):
        _fields_ = [
            ("pFiles", wintypes.DWORD),
            ("pt", wintypes.POINT),
            ("fNC", wintypes.BOOL),
            ("fWide", wintypes.BOOL),
        ]

    header = DROPFILES()
    header.pFiles = ctypes.sizeof(DROPFILES)
    header.fWide = 1
    raw = bytes(header) + "C:\\a.txt\x00C:\\b.txt\x00\x00".encode("utf-16-le")
    handle = kernel32.GlobalAlloc(0x0042, len(raw))  # GMEM_MOVEABLE | GMEM_ZEROINIT
    assert handle
    ptr = kernel32.GlobalLock(handle)
    assert ptr
    try:
        ctypes.memmove(ptr, raw, len(raw))
    finally:
        kernel32.GlobalUnlock(handle)
    try:
        assert dt._files_from_hdrop(handle) == [r"C:\a.txt", r"C:\b.txt"]
    finally:
        kernel32.GlobalFree(handle)
