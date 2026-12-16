"""WindowSpec 创建期规格值类型与 headless 创建期应用测试。"""

from dataclasses import FrozenInstanceError

import pytest

from tiny_gui.platform import WindowSpec
from tiny_gui.platform.headless import HeadlessWindow


def test_window_spec_defaults_and_immutability():
    spec = WindowSpec(title="T", width=320, height=240)
    assert spec.title == "T"
    assert (spec.width, spec.height) == (320, 240)
    assert spec.x is None and spec.y is None
    assert spec.icon_path is None
    assert spec.title_bar is True
    assert spec.frame is True
    assert spec.corner_radius == 0.0
    assert spec.scale_factor == 1.0
    with pytest.raises(FrozenInstanceError):
        spec.title = "X"  # type: ignore[misc]


def test_window_spec_is_exported_from_platform():
    from tiny_gui import platform

    assert "WindowSpec" in platform.__all__
    assert platform.WindowSpec is WindowSpec


def test_headless_window_applies_spec_at_creation():
    spec = WindowSpec(
        title="Spec",
        width=300,
        height=200,
        x=40,
        y=50,
        icon_path="app.ico",
        title_bar=False,
        frame=False,
        corner_radius=12,
    )
    window = HeadlessWindow(spec=spec)

    assert window.get_title() == "Spec"
    assert window.get_size() == (300, 200)
    assert window.get_position() == (40, 50)
    assert window.is_title_bar_visible() is False
    assert window.is_frame_visible() is False
    assert window.get_corner_radius() == 12.0
    assert window.is_visible() is False
    # 创建期状态直接落字段，不经过创建后的 setter（不产生重排/重绘调用）
    methods = {call["method"] for call in window.calls}
    assert methods.isdisjoint(
        {"set_position", "set_title_bar_visible", "set_frame_visible", "set_corner_radius"}
    )


def test_headless_window_spec_without_position_uses_default():
    spec = WindowSpec(title="DefaultPos", width=120, height=90)
    window = HeadlessWindow(spec=spec)
    assert window.get_position() == (100, 100)
    assert window.is_title_bar_visible() is True
    assert window.is_frame_visible() is True


def test_headless_window_spec_applies_scale_factor():
    spec = WindowSpec(title="Scaled", width=300, height=200, scale_factor=1.5)
    window = HeadlessWindow(spec=spec)
    assert window.get_scale_factor() == 1.5
    # 物理客户区 = 逻辑 300×200 × 自定义缩放 1.5（默认 DPI 1.0）
    assert window.get_size() == (450, 300)
