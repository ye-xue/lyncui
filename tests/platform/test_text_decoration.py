"""Font 装饰线（underline / strikeout）契约测试

D2D ``draw_text`` 必须把 ``Font.underline`` / ``Font.strikeout`` 落到
``IDWriteTextLayout.SetUnderline`` / ``SetStrikethrough``（vtable 36/37）；
layout 缓存 key 必须包含这两个字段，避免不同装饰线共享同一 layout。

本测试通过 monkeypatch 拦截全部 COM 调用，不需要真实渲染目标。
"""

import sys
from ctypes import c_void_p

import pytest

from lyncui.core import Color, Font, Rect

if sys.platform == "win32":
    from lyncui.platform.windows import d2d_renderer as d2d
else:
    d2d = None

pytestmark = pytest.mark.skipif(d2d is None, reason="仅 Windows 平台可用")


class _FakeMetrics:
    widthIncludingTrailingWhitespace = 10.0
    height = 14.0


@pytest.fixture
def ctx(monkeypatch):
    """构造一个脱离真实 RT 的 D2D 上下文，拦截所有 COM 绘制调用。"""
    context = d2d.D2DGraphicsContext(render_target=None)
    context.render_target = c_void_p(1)

    monkeypatch.setattr(context, "_get_solid_brush", lambda color: c_void_p(2))
    monkeypatch.setattr(context, "_get_text_format", lambda font, family=None: c_void_p(3))

    def fake_create_layout(factory, text, length, fmt, max_w, max_h, out):
        out.value = 256
        return 0

    monkeypatch.setattr(d2d, "dw_factory_create_text_layout", fake_create_layout)
    monkeypatch.setattr(d2d, "dw_text_layout_get_metrics", lambda layout: _FakeMetrics())
    monkeypatch.setattr(d2d, "d2d_rt_draw_text_layout", lambda *a, **k: None)
    monkeypatch.setattr(d2d, "_split_text_by_font", lambda text, font: [(font.family, text)])
    return context


def _record_setters(monkeypatch):
    calls = []
    monkeypatch.setattr(
        d2d,
        "dw_text_layout_set_underline",
        lambda layout, enabled, start, length: calls.append(("underline", enabled, start, length)),
    )
    monkeypatch.setattr(
        d2d,
        "dw_text_layout_set_strikethrough",
        lambda layout, enabled, start, length: calls.append(("strikeout", enabled, start, length)),
    )
    return calls


def test_vtable_decoration_indices():
    """SetUnderline / SetStrikethrough 的 vtable 序号必须与 Windows SDK 一致。"""
    assert d2d.VTable.IDWriteTextLayout.SetUnderline == 36
    assert d2d.VTable.IDWriteTextLayout.SetStrikethrough == 37


def test_underline_applied_to_full_range(ctx, monkeypatch):
    calls = _record_setters(monkeypatch)
    ctx.draw_text("hi", Rect(0, 0, 100, 20), Font(underline=True), Color(0, 0, 0))
    assert calls == [("underline", True, 0, 2)]


def test_strikeout_applied_to_full_range(ctx, monkeypatch):
    calls = _record_setters(monkeypatch)
    ctx.draw_text("abc", Rect(0, 0, 100, 20), Font(strikeout=True), Color(0, 0, 0))
    assert calls == [("strikeout", True, 0, 3)]


def test_no_decoration_no_setter_calls(ctx, monkeypatch):
    calls = _record_setters(monkeypatch)
    ctx.draw_text("hi", Rect(0, 0, 100, 20), Font(), Color(0, 0, 0))
    assert calls == []


def test_layout_cache_distinguishes_decoration(ctx, monkeypatch):
    """相同文本 + 有无装饰线必须使用不同 layout（缓存 key 含 underline/strikeout）。"""
    created = []

    def fake_create_layout(factory, text, length, fmt, max_w, max_h, out):
        created.append(text)
        out.value = 256
        return 0

    monkeypatch.setattr(d2d, "dw_factory_create_text_layout", fake_create_layout)
    _record_setters(monkeypatch)

    rect = Rect(0, 0, 100, 20)
    ctx.draw_text("hi", rect, Font(), Color(0, 0, 0))
    ctx.draw_text("hi", rect, Font(underline=True), Color(0, 0, 0))
    ctx.draw_text("hi", rect, Font(), Color(0, 0, 0))

    assert len(created) == 2
