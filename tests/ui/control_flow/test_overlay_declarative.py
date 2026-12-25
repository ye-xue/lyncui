"""Overlay 声明式浮层包装器测试（A1：原 Portal 测试迁移）

覆盖：采用/释放、child 切换重建、layer 切换、销毁权归组件树、
Window 卸载统一清理、context 作用域保留。
"""

import pytest

from lyncui.core import create_context, use_context
from lyncui.ui import BoxConstraints, Container, Overlay, Provider, Text, Window

CTX = create_context("default")


class _ContextProbe(Container):
    def __init__(self, **kwargs):
        super().__init__(width=20, height=20, **kwargs)
        self.ctx_value = None

    def on_mount(self):
        super().on_mount()
        self.ctx_value = use_context(CTX)


def _make_window():
    # Window 构造后作为独立单窗口根组件（无需启动平台窗口）
    return Window(title="overlay-declarative", width=400, height=300)


def test_overlay_mount_adopts_child():
    """mount 采用：child 进入命名层并以浮层身份挂载"""
    window = _make_window()
    child = Text(text="overlay-content")
    overlay = Overlay(child=child, layer="modal")
    window.add_child(overlay)
    overlay.mount()

    assert window.overlay_host.contains(child)
    entry = window.overlay_host._get_entry(child)
    assert entry is not None and entry.layer_name == "modal"
    assert child._is_mounted is True, "采用即挂载（Overlay 契约）"


def test_overlay_unmount_pops_and_destroys_child():
    """unmount 出栈并销毁 child（销毁权随组件树）"""
    window = _make_window()
    child = Text(text="overlay")
    overlay = Overlay(child=child, layer="modal")
    window.add_child(overlay)
    overlay.mount()
    assert window.overlay_host.contains(child)

    overlay.unmount()
    assert not window.overlay_host.contains(child)
    assert child._is_mounted is False, "unmount 应销毁 child"


def test_overlay_remount_pushes_again():
    """重新挂载：child 再次入栈"""
    window = _make_window()
    child = Text(text="overlay")
    overlay = Overlay(child=child, layer="modal")
    window.add_child(overlay)
    overlay.mount()
    overlay.unmount()

    overlay.mount()
    assert window.overlay_host.contains(child)
    assert child._is_mounted is True


def test_overlay_child_swap_rebuilds():
    """child 切换：旧 child 出栈销毁，新 child 入栈"""
    window = _make_window()
    old = Text(text="old")
    overlay = Overlay(child=old, layer="modal")
    window.add_child(overlay)
    overlay.mount()

    new = Text(text="new")
    overlay.child = new

    assert not window.overlay_host.contains(old)
    assert old._is_mounted is False
    assert window.overlay_host.contains(new)
    assert new._is_mounted is True


def test_overlay_layer_switch_reuses_child():
    """layer 切换：出栈后重新入栈，child 不销毁"""
    window = _make_window()
    child = Text(text="overlay")
    overlay = Overlay(child=child, layer="dropdown")
    window.add_child(overlay)
    overlay.mount()

    overlay.layer = "tooltip"
    assert window.overlay_host.contains(child)
    entry = window.overlay_host._get_entry(child)
    assert entry is not None and entry.layer_name == "tooltip"
    assert child._is_mounted is True, "layer 切换不应销毁 child"


def test_overlay_child_must_be_component():
    """child 非 Component：mount 时抛 TypeError"""
    window = _make_window()
    overlay = Overlay(child="not a component", layer="modal")
    window.add_child(overlay)
    with pytest.raises(TypeError, match="child"):
        overlay.mount()


def test_overlay_does_not_participate_in_layout():
    """Overlay 自身不参与布局/绘制（尺寸 0×0）"""
    window = _make_window()
    overlay = Overlay(child=Text(text="overlay"), layer="modal")
    window.add_child(overlay)
    overlay.mount()

    w, h = overlay.layout(BoxConstraints(0, 400, 0, 300))
    assert (w, h) == (0, 0)


def test_window_unmount_clears_overlay():
    """Window 卸载统一清理栈内组件（Overlay child 不残留）"""
    window = _make_window()
    child = Text(text="overlay")
    overlay = Overlay(child=child, layer="modal")
    window.add_child(overlay)
    window.mount()  # 挂载整棵树：Overlay 入栈
    assert window.overlay_host.contains(child)

    window.unmount()
    assert not window.overlay_host.contains(child)
    assert child._is_mounted is False


def test_overlay_child_reads_provider_in_caller_scope():
    """浮层子树继承声明处 Provider（logical_parent 作用域）"""
    window = _make_window()
    probe = _ContextProbe()
    overlay = Overlay(child=probe, layer="tooltip")
    provider = Provider(context=CTX, value="from-page", child=lambda: overlay)
    window.add_child(provider)
    provider.mount()

    assert window.overlay_host.contains(probe)
    assert probe.ctx_value == "from-page"
    assert probe.logical_parent is overlay
