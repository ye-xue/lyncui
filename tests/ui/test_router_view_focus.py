"""RouterView 路由切换焦点协议（审计 F-INFRA-11）。

覆盖：
- 切换前焦点在旧页面内：主动清空（不依赖卸载副作用）后，把焦点移到新页面
  第一个可聚焦组件（树序 = Tab 序）；
- 新页面无可聚焦组件：保持清空（焦点不悬空到已卸载组件）；
- 切换前焦点不在 RouterView 页面内（无焦点 / 焦点在页面外）：既有行为不变。
"""

from lyncui import Router
from lyncui.ui import Button, Column, RouterView, Text, Window


class _HomePage(Column):
    def __init__(self, **kwargs):
        self.first = Button(text="home-first")
        self.second = Button(text="home-second")
        super().__init__(children=[self.first, self.second], **kwargs)


class _AboutPage(Column):
    def __init__(self, **kwargs):
        self.first = Button(text="about-first")
        self.second = Button(text="about-second")
        super().__init__(children=[Text(text="about"), self.first, self.second], **kwargs)


class _PlainPage(Column):
    """无任何可聚焦组件的页面（只有文本）。"""

    def __init__(self, **kwargs):
        super().__init__(children=[Text(text="plain")], **kwargs)


def _make_window(headless_runner):
    router = Router(
        routes=[
            {"path": "/", "component": _HomePage},
            {"path": "/about", "component": _AboutPage},
            {"path": "/plain", "component": _PlainPage},
        ],
        initial="/",
    )
    router_view = RouterView()
    outside = Button(text="outside")
    root = Column(children=[router_view, outside])
    window = Window(title="router-focus", width=400, height=300, child=root, router=router)
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner, router_view, outside, router


def test_focus_moves_to_first_focusable_in_new_page(headless_runner):
    window, runner, router_view, _outside, router = _make_window(headless_runner)
    home = router_view.current_component
    assert isinstance(home, _HomePage)

    window.focus_manager.request_focus(home.second)
    assert window.focus_manager.get_focused() is home.second

    router.push("/about")
    runner.pump_frame()

    about = router_view.current_component
    assert isinstance(about, _AboutPage)
    assert home.first not in window.focus_manager._focusable_components
    assert home.second not in window.focus_manager._focusable_components
    # 新页面第一个可聚焦组件（树序），不是第二个
    assert window.focus_manager.get_focused() is about.first


def test_focus_inside_old_page_never_dangles_on_unmounted_component(headless_runner):
    window, runner, router_view, _outside, router = _make_window(headless_runner)
    home = router_view.current_component
    window.focus_manager.request_focus(home.first)

    router.push("/plain")
    runner.pump_frame()

    # 新页面无可聚焦件 → 保持清空，焦点不悬空到已卸载组件
    assert window.focus_manager.get_focused() is None
    assert home.first._is_mounted is False


def test_focus_outside_router_view_is_preserved(headless_runner):
    window, runner, router_view, outside, router = _make_window(headless_runner)
    window.focus_manager.request_focus(outside)

    router.push("/about")
    runner.pump_frame()

    # 切换前焦点不在旧页面内：不改变既有无焦点场景行为
    assert window.focus_manager.get_focused() is outside
    about = router_view.current_component
    assert isinstance(about, _AboutPage)
    assert window.focus_manager.get_focused() is not about.first


def test_no_focus_before_switch_stays_unfocused(headless_runner):
    window, runner, router_view, _outside, router = _make_window(headless_runner)
    assert window.focus_manager.get_focused() is None

    router.push("/about")
    runner.pump_frame()

    assert window.focus_manager.get_focused() is None


def test_nested_route_switch_restores_focus_in_nested_view(headless_runner):
    """嵌套路由切换：父页面内焦点被替换时，新页面首个可聚焦件接管焦点。"""

    class _ShellPage(Column):
        def __init__(self, **kwargs):
            self.child_view = RouterView()
            self.toolbar = Button(text="shell-toolbar")
            super().__init__(children=[self.toolbar, self.child_view], **kwargs)

    # 直接构造嵌套 RouterView 需要父子路由层级，这里用顶层 RouterView 的嵌套同步路径：
    # 父页面重建时旧页面内焦点（含其嵌套子树）应被主动清空并恢复到新页面首个可聚焦件。
    router = Router(
        routes=[
            {"path": "/shell", "component": _ShellPage},
            {"path": "/about", "component": _AboutPage},
        ],
        initial="/shell",
    )
    router_view = RouterView()
    window = Window(title="router-focus-nested", width=400, height=300, child=router_view, router=router)
    runner = headless_runner(window)
    runner.pump_frame()

    shell = router_view.current_component
    assert isinstance(shell, _ShellPage)
    window.focus_manager.request_focus(shell.toolbar)
    assert window.focus_manager.get_focused() is shell.toolbar

    router.push("/about")
    runner.pump_frame()

    about = router_view.current_component
    assert isinstance(about, _AboutPage)
    assert window.focus_manager.get_focused() is about.first
