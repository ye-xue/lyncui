"""浮层生命周期所有权（owner）测试

浮层被宿主（OverlayHost）移入独立 ``OverlayLayer`` 后，渲染父组件不再是
声明者。本模块验证「渲染父组件与生命周期所有者分离」后的行为：

- 自注册浮层（Modal / Notification 等 ``OverlayComponent``）以声明父组件
  为 owner：路由切换 / 页面卸载时级联销毁，不残留可见层；
- shell/窗口级浮层不随页面切换销毁；
- 出栈但仍保留层的隐藏浮层同样随 owner 销毁；
- 命令式 ``show_overlay(owner=...)`` 与默认窗口归属；
- 生命周期级联幂等，且不影响 Overlay / Select 既有清理路径。
"""

import pytest

from lyncui.core import Router
from lyncui.ui import Column, Container, Overlay, OverlayComponent, RouterView, Select, Text, Window

# O0.2 行为基线：owner 级联语义（迁移到新 API 时改写，不绕过）
pytestmark = pytest.mark.characterization


class _Panel(OverlayComponent):
    """自注册浮层：modal 语义层，挂载时注册到窗口浮层栈。"""

    default_layer = "modal"


class _PageWithPanel(Column):
    def __init__(self, **kwargs):
        self.panel = _Panel()
        super().__init__(children=[Text(text="page"), self.panel], **kwargs)


class _PageWithTwoPanels(Column):
    def __init__(self, **kwargs):
        self.panel_a = _Panel()
        self.panel_b = _Panel()
        super().__init__(
            children=[Text(text="page"), self.panel_a, self.panel_b],
            **kwargs,
        )


class _PlainPage(Column):
    def __init__(self, **kwargs):
        super().__init__(children=[Text(text="plain")], **kwargs)


class _PageWithOverlay(Column):
    def __init__(self, **kwargs):
        self.overlay = Overlay(child=Container(width=20, height=20), layer="tooltip")
        super().__init__(children=[Text(text="overlay-page"), self.overlay], **kwargs)


class _PageWithSelect(Column):
    def __init__(self, **kwargs):
        self.select = Select(options=[{"label": 'A', "value": 'A'}, {"label": 'B', "value": 'B'}])
        super().__init__(children=[Text(text="select-page"), self.select], **kwargs)


def _routed_window(page_cls, *, shell=None):
    """构造 /a ↔ /b 路由窗口，返回 (router, router_view, win)。"""
    router = Router(
        routes=[
            {"path": "/a", "component": page_cls},
            {"path": "/b", "component": _PlainPage},
        ],
        initial="/a",
    )
    router_view = RouterView()
    child = shell(router_view) if shell is not None else router_view
    win = Window(title="overlay-owner", width=400, height=300, child=child, router=router)
    return router, router_view, win


def _assert_overlay_gone(win, component):
    manager = win.overlay_host
    assert win.overlay_host.contains(component) is False
    assert win.overlay_host.is_overlay_component(component) is False
    assert manager.layer_for(component) is None
    assert component._is_mounted is False
    assert component.parent is None
    assert component.logical_parent is None


# ==================== 页面声明：路由切换级联销毁 ====================


class TestPageOwnedOverlay:
    def test_route_change_disposes_page_owned_overlay(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithPanel)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        panel = page.panel
        panel.show()
        assert win.overlay_host.contains(panel)
        assert win.overlay_host.layer_for(panel) is not None
        assert panel.logical_parent is page

        router.push("/b")

        assert isinstance(router_view.current_component, _PlainPage)
        _assert_overlay_gone(win, panel)

    def test_popped_retained_layer_is_disposed_with_owner(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithPanel)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        panel = page.panel
        panel.show()
        win.overlay_host.release(panel)  # 出栈：隐藏但保留层与实例

        assert win.overlay_host.contains(panel) is False
        assert win.overlay_host.layer_for(panel) is not None
        assert win.overlay_host.is_overlay_component(panel) is True

        router.push("/b")

        _assert_overlay_gone(win, panel)
        assert win.overlay_host.is_overlay_component(panel) is False

    def test_all_overlays_of_owner_are_disposed(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithTwoPanels)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        page.panel_a.show()
        page.panel_b.show()
        assert win.overlay_host._entry_count == 2

        router.push("/b")

        _assert_overlay_gone(win, page.panel_a)
        _assert_overlay_gone(win, page.panel_b)
        assert win.overlay_host._entry_count == 0

    def test_owner_cleanup_is_idempotent(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithPanel)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        page.panel.show()
        router.push("/b")

        assert win.overlay_host.dispose_owned_by(page) == 0
        assert win.overlay_host.dispose_owned_by(page) == 0

    def test_owner_unmount_without_window_is_safe(self, headless_runner):
        _router, router_view, win = _routed_window(_PageWithPanel)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        panel = page.panel
        panel.show()

        # 再次卸载已卸载的 owner：不应抛异常或误删其他浮层
        page.unmount()
        assert win.overlay_host.contains(panel) is False


# ==================== shell / 窗口级浮层不随页面切换销毁 ====================


class TestShellOwnedOverlay:
    def test_shell_overlay_survives_route_change(self, headless_runner):
        shell_panel = _Panel()
        holder = {}

        def shell(router_view):
            column = Column(children=[Text(text="shell"), shell_panel, router_view])
            holder["column"] = column
            return column

        router, _router_view, win = _routed_window(_PageWithPanel, shell=shell)
        runner = headless_runner(win)
        runner.pump_frame()

        shell_panel.show()
        assert shell_panel.logical_parent is holder["column"]

        router.push("/b")

        # 页面浮层销毁，shell 浮层保留
        assert win.overlay_host.contains(shell_panel)
        assert win.overlay_host.layer_for(shell_panel) is not None
        assert shell_panel._is_mounted

    def test_default_imperative_overlay_is_window_owned(self, headless_runner):
        router, _router_view, win = _routed_window(_PlainPage)
        runner = headless_runner(win)
        runner.pump_frame()

        overlay = Container(width=10, height=10)
        win.show_overlay(overlay, layer="tooltip")
        assert overlay.logical_parent is win

        router.push("/b")

        assert win.overlay_host.contains(overlay)
        assert win.overlay_host.layer_for(overlay) is not None


# ==================== 命令式浮层的显式 owner ====================


class TestImperativeOwner:
    def test_explicit_owner_disposed_on_route_change(self, headless_runner):
        router, router_view, win = _routed_window(_PlainPage)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        overlay = Container(width=10, height=10)
        win.show_overlay(overlay, layer="tooltip", owner=page)
        assert overlay.logical_parent is page

        router.push("/b")

        _assert_overlay_gone(win, overlay)

    def test_self_registering_overlay_keeps_explicit_owner(self, headless_runner):
        router, router_view, win = _routed_window(_PlainPage)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        panel = _Panel()
        # 组件未挂树时直接 show_overlay：attach 期间 on_mount 的自注册重入
        # 不得把显式 owner 覆盖为 None
        win.show_overlay(panel, layer="modal", owner=page)
        assert panel.logical_parent is page

        router.push("/b")

        _assert_overlay_gone(win, panel)

    def test_repeated_show_keeps_existing_owner(self, headless_runner):
        router, router_view, win = _routed_window(_PlainPage)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        overlay = Container(width=10, height=10)
        win.show_overlay(overlay, layer="tooltip", owner=page)
        win.overlay_host.release(overlay)
        win.show_overlay(overlay, layer="tooltip")

        assert overlay.logical_parent is page

        router.push("/b")

        _assert_overlay_gone(win, overlay)


# ==================== 既有 owner 组件回归（Overlay / Select） ====================


class TestExistingOwnersStillCleanup:
    def test_overlay_child_disposed_on_route_change(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithOverlay)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        child = page.overlay.child
        assert win.overlay_host.contains(child)
        assert child.logical_parent is page.overlay

        router.push("/b")

        _assert_overlay_gone(win, child)
        assert page.overlay._adopted is False

    def test_select_dropdown_disposed_on_route_change(self, headless_runner):
        router, router_view, win = _routed_window(_PageWithSelect)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        select = page.select
        select._open_dropdown()

        dropdown = select._overlay
        assert dropdown is not None
        assert win.overlay_host.contains(dropdown)
        assert dropdown.logical_parent is select

        router.push("/b")

        _assert_overlay_gone(win, dropdown)
        assert select._overlay is None
