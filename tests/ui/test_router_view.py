"""测试 RouterView 组件"""

from tiny_gui import Router
from tiny_gui.ui import BoxConstraints, Column, Component, Padding, RouterView, Text, Window

# ==================== 测试用辅助组件 ====================


def _make_rv(router=None, **kwargs):
    """创建 RouterView，通过 Window 注入 router"""
    rv = RouterView(**kwargs)
    if router is not None:
        Window(child=rv, router=router)
    return rv


class HomePage(Column):
    def __init__(self, **kwargs):
        children = [Text(text="Home")]
        super().__init__(children=children, **kwargs)


class AboutPage(Column):
    def __init__(self, **kwargs):
        children = [Text(text="About")]
        super().__init__(children=children, **kwargs)


class UserPage(Column):
    def __init__(self, id=None, **kwargs):
        self.user_id = id
        children = [Text(text=f"User {id}" if id else "User")]
        super().__init__(children=children, **kwargs)


# ==================== 构造 ====================


def test_router_view_default():
    rv = RouterView()
    assert rv._router is None
    assert rv.current_component is None
    assert rv.current_route is None


def test_router_view_with_router():
    router = Router()
    rv = _make_rv(router)
    assert rv.get_router() is router


# ==================== get_router ====================


def test_get_router_direct():
    router = Router()
    rv = _make_rv(router)
    assert rv.get_router() is router


def test_get_router_none():
    rv = RouterView()
    assert rv.get_router() is None


def test_get_router_inherits_from_parent():
    router = Router()
    parent_rv = _make_rv(router)
    child_rv = RouterView()

    # Simulate parent-child relationship
    child_rv.parent = parent_rv
    assert child_rv.get_router() is router


# ==================== _get_depth ====================


def test_depth_zero():
    rv = RouterView()
    assert rv._get_depth() == 0


def test_depth_one():
    parent = RouterView()
    child = RouterView()
    child.parent = parent
    assert child._get_depth() == 1


def test_depth_nested():
    rv1 = RouterView()
    rv2 = RouterView()
    rv3 = RouterView()
    rv3.parent = rv2
    rv2.parent = rv1
    assert rv3._get_depth() == 2


# ==================== _get_matched_record ====================


def test_matched_record_no_router():
    rv = RouterView()
    assert rv._get_matched_record() is None


def test_matched_record_with_navigation():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    rv = _make_rv(router)
    record = rv._get_matched_record()
    assert record is not None
    assert record.path == "/"


def test_matched_record_nonexistent_path():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    # RouterView at depth 1 won't find a match if no sub-routes
    rv = _make_rv(router)
    # Depth 0 should match '/'
    record = rv._get_matched_record()
    assert record is not None
    assert record.path == "/"


# ==================== virtual_children ====================


def test_virtual_children_empty():
    rv = RouterView()
    assert rv.virtual_children == []


def test_virtual_children_with_component():
    router = Router()
    router.add_route("/", HomePage)
    rv = _make_rv(router)
    router.push("/")
    rv._sync_record()

    # 兼容读取仍返回当前页；生命周期出口 all_children 只含真实子组件一次，
    # 不能把虚拟列表再叠加一遍（否则挂载/卸载重复）。
    assert rv.virtual_children == [rv.current_component]
    assert rv.all_children == [rv.current_component]


# ==================== _sync_record ====================


def test_sync_record_no_router():
    rv = RouterView()
    rv._sync_record()  # should not raise
    assert rv.current_component is None


def test_sync_record_creates_component():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    rv = _make_rv(router)
    rv._sync_record()
    assert rv.current_component is not None
    assert isinstance(rv.current_component, HomePage)


def test_sync_record_clears_component():
    router = Router()
    router.add_route("/", HomePage)
    router.add_route("/about", AboutPage)
    router.push("/")

    rv = _make_rv(router)
    rv._sync_record()
    assert rv.current_component is not None

    # Navigate to about
    router.push("/about")
    rv._sync_record()
    assert rv.current_component is not None
    assert isinstance(rv.current_component, AboutPage)


def test_sync_record_no_match():
    router = Router()
    router.add_route("/", HomePage)
    rv = _make_rv(router)

    # No navigation yet, no match
    rv._sync_record()
    assert rv.current_component is None


# ==================== layout ====================


def test_layout_no_component():
    rv = RouterView()
    w, h = rv.layout(BoxConstraints.loose(800, 600))
    assert w == 0
    assert h == 0


def test_layout_with_component():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    rv = _make_rv(router)
    rv._sync_record()
    w, h = rv.layout(BoxConstraints.loose(800, 600))
    assert w > 0
    assert h > 0


# ==================== get_preferred_size ====================


def test_get_preferred_size_no_component():
    rv = RouterView()
    w, h = rv.get_preferred_size()
    assert w == 0
    assert h == 0


def test_get_preferred_size_with_component():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    rv = _make_rv(router)
    rv._sync_record()
    w, h = rv.get_preferred_size()
    assert w > 0
    assert h > 0


# ==================== update_route lifecycle ====================


def test_update_route_triggers_layout():
    router = Router()
    router.add_route("/", HomePage)
    router.push("/")

    rv = _make_rv(router)
    # After navigation callback, update_route syncs and requests layout
    rv.update_route()
    assert rv.current_component is not None
    assert isinstance(rv.current_component, HomePage)


# ==================== context from parent ====================


def test_nested_router_view_inherits_router():
    router = Router()
    router.add_route("/", HomePage)

    parent_rv = _make_rv(router)
    child_rv = RouterView()
    child_rv.parent = parent_rv

    assert child_rv.get_router() is router


# ==================== get_router 从 Window 获取 ====================


def test_get_router_from_window():
    """RouterView 通过 Window 获取 router"""
    router = Router()
    router.add_route("/", HomePage)
    rv = RouterView()
    Window(child=rv, router=router)

    assert rv._router is None  # 没有直接设置
    assert rv.get_router() is router  # 通过 Window 获取


def test_get_router_from_window_deep_hierarchy():
    """深层嵌套组件也能通过 Window 获取 router"""
    router = Router()
    router.add_route("/", HomePage)

    rv = RouterView()
    col = Column(children=[rv])
    Window(child=col, router=router)

    assert rv.get_router() is router


def test_get_router_window_takes_priority_over_none():
    """Window 有 router 时，即使中间有 _router=None 的 RouterView 也能获取"""
    router = Router()
    router.add_route("/", HomePage)

    rv = RouterView()
    Window(child=rv, router=router)

    # rv._router is None, 但 get_router 沿父链找到 Window._router
    assert rv.get_router() is router


# ==================== _is_same_route 跳过重建 ====================


def test_is_same_route_identical():
    """相同路径、参数、查询、组件类 → 判定为相同路由"""
    from tiny_gui.core import RouteConfig, RouteRecord

    config = RouteConfig(path="/home", component=HomePage)
    r1 = RouteRecord(path="/home", params={}, query={}, config=config)
    r2 = RouteRecord(path="/home", params={}, query={}, config=config)
    assert RouterView._is_same_route(r1, r2) is True


def test_is_same_route_different_path():
    """不同路径 → 不相同"""
    from tiny_gui.core import RouteConfig, RouteRecord

    config = RouteConfig(path="/home", component=HomePage)
    r1 = RouteRecord(path="/home", params={}, query={}, config=config)
    r2 = RouteRecord(path="/about", params={}, query={}, config=config)
    assert RouterView._is_same_route(r1, r2) is False


def test_is_same_route_different_params():
    """不同参数 → 不相同"""
    from tiny_gui.core import RouteConfig, RouteRecord

    config = RouteConfig(path="/user/:id", component=HomePage)
    r1 = RouteRecord(path="/user/1", params={"id": "1"}, query={}, config=config)
    r2 = RouteRecord(path="/user/2", params={"id": "2"}, query={}, config=config)
    assert RouterView._is_same_route(r1, r2) is False


def test_is_same_route_different_query():
    """不同查询参数 → 不相同"""
    from tiny_gui.core import RouteConfig, RouteRecord

    config = RouteConfig(path="/search", component=HomePage)
    r1 = RouteRecord(path="/search", params={}, query={"q": "a"}, config=config)
    r2 = RouteRecord(path="/search", params={}, query={"q": "b"}, config=config)
    assert RouterView._is_same_route(r1, r2) is False


def test_is_same_route_different_component():
    """不同组件类 → 不相同"""
    from tiny_gui.core import RouteConfig, RouteRecord

    c1 = RouteConfig(path="/page", component=HomePage)
    c2 = RouteConfig(path="/page", component=AboutPage)
    r1 = RouteRecord(path="/page", params={}, query={}, config=c1)
    r2 = RouteRecord(path="/page", params={}, query={}, config=c2)
    assert RouterView._is_same_route(r1, r2) is False


def test_sync_record_skips_rebuild_on_same_route():
    """同路由不重建组件"""
    router = Router()
    router.add_route("/home", HomePage)

    rv = _make_rv(router)
    router.push("/home")
    rv.update_route()

    assert rv.current_component is not None
    first_component = rv.current_component

    # 再次 push 相同路径
    router.push("/home")
    rv.update_route()

    # 组件实例应保持不变
    assert rv.current_component is first_component


def test_sync_record_rebuilds_on_different_route():
    """不同路由会重建组件"""
    router = Router()
    router.add_route("/home", HomePage)
    router.add_route("/about", AboutPage)

    rv = _make_rv(router)
    router.push("/home")
    rv.update_route()

    first_component = rv.current_component

    router.push("/about")
    rv.update_route()

    assert rv.current_component is not first_component
    assert isinstance(rv.current_component, AboutPage)


# ==================== default_route 自动导航 ====================


def test_default_route_auto_navigates():
    """default_route 在首次 layout 时自动导航"""
    router = Router()
    router.add_route("/home", HomePage)

    rv = RouterView(default_route="/home")
    Window(child=rv, router=router)

    # 注册回调让 RouterView 跟随导航
    router.on_navigate(lambda r: rv.update_route(r))

    # 首次 layout 触发自动导航
    rv.layout(BoxConstraints(0, 800, 0, 600))

    assert rv.current_route is not None
    assert rv.current_route.path == "/home"
    assert rv.current_component is not None
    assert isinstance(rv.current_component, HomePage)


def test_default_route_only_triggers_once():
    """default_route 只触发一次"""
    router = Router()
    router.add_route("/home", HomePage)
    router.add_route("/about", AboutPage)

    rv = RouterView(default_route="/home")
    Window(child=rv, router=router)
    router.on_navigate(lambda r: rv.update_route(r))

    # 首次 layout → 自动导航到 /home
    rv.layout(BoxConstraints(0, 800, 0, 600))
    assert rv.current_route.path == "/home"

    # 手动导航到 /about
    router.push("/about")
    rv.update_route()
    assert rv.current_route.path == "/about"

    # 再次 layout 不应重新导航到 /home
    rv.layout(BoxConstraints(0, 800, 0, 600))
    assert rv.current_route.path == "/about"


def test_default_route_none_no_auto_navigate():
    """无 default_route 时不自动导航"""
    router = Router()
    router.add_route("/home", HomePage)

    rv = RouterView()  # 无 default_route
    Window(child=rv, router=router)

    rv.layout(BoxConstraints(0, 800, 0, 600))

    assert rv.current_route is None
    assert rv.current_component is None


# ==================== _create_component 注入 router ====================


class PageWithRouter(Component):
    """接收 router 参数的组件"""

    def __init__(self, router=None, **kwargs):
        self.received_router = router
        super().__init__(**kwargs)

    def layout(self, constraints):
        self.width, self.height = constraints.constrain(100, 100)
        return (self.width, self.height)

    def render(self, context):
        pass

    def get_preferred_size(self):
        return (100, 100)


def test_create_component_injects_router():
    """组件签名含 router 参数时自动注入"""
    router = Router()
    router.add_route("/page", PageWithRouter)

    rv = _make_rv(router)
    router.push("/page")
    rv.update_route()

    assert rv.current_component is not None
    assert isinstance(rv.current_component, PageWithRouter)
    assert rv.current_component.received_router is router


def test_create_component_without_router_param():
    """组件签名不含 router 参数时正常创建"""
    router = Router()
    router.add_route("/home", HomePage)

    rv = _make_rv(router)
    router.push("/home")
    rv.update_route()

    assert rv.current_component is not None
    assert isinstance(rv.current_component, HomePage)


def test_create_component_function_factory_with_router():
    """函数工厂签名含 router 参数时自动注入"""
    created_with = {}

    def page_factory(router=None):
        created_with["router"] = router
        return HomePage()

    router = Router()
    router.add_route("/page", page_factory)

    rv = _make_rv(router)
    router.push("/page")
    rv.update_route()

    assert created_with.get("router") is router


# ==================== 路由切换后子组件绝对位置同步 ====================


class _FixedBox(Component):
    """固定尺寸组件，避免依赖字体测量"""

    def __init__(self, w=100, h=50):
        super().__init__()
        self._w = w
        self._h = h

    def get_preferred_size(self):
        return (self._w, self._h)

    def layout(self, constraints):
        self.width = self._w
        self.height = self._h
        return (self.width, self.height)


class _PageA(Column):
    def __init__(self):
        super().__init__(children=[_FixedBox()], cross_axis_align="start", main_axis_align="start")


class _PageB(Column):
    def __init__(self):
        super().__init__(children=[_FixedBox()], cross_axis_align="start", main_axis_align="start")


class TestRouteSwitchPositionSync:
    """路由切换后子组件绝对位置同步测试

    回归 demo_complete.py 中切换路由时组件布局错乱的问题。
    根因：新页面组件创建时 x/y=0，其子组件在 layout 期间基于 page 的初始 x/y 定位，
    随后 page.set_bounds_internal 更新 page.x/y，但子组件位置 stale。
    首帧后根节点 _position_dirty=False，update_absolute_position() 提前返回无法到达深层子组件。
    """

    def _make_tree(self):
        router = Router()
        router.add_route("/a", _PageA)
        router.add_route("/b", _PageB)
        rv = RouterView()
        # Padding 将 RouterView 偏移到 (50, 50)，使新页面子组件的 stale 位置与正确位置产生差异
        root = Padding(padding=50, child=rv)
        Window(child=root, router=router)
        router.on_navigate(lambda r: rv.update_route(r))
        return root, rv, router

    def test_first_frame_positions_correct(self):
        """首帧布局后，页面子组件绝对位置正确"""
        root, rv, router = self._make_tree()
        router.push("/a")
        root.layout(BoxConstraints(0, 400, 0, 300))
        root.update_absolute_position(force=True)

        page = rv.current_component
        box = page._children[0]
        # root(0,0) → Padding offset(50,50) → page(50,50) → box(50,50)
        assert box.x == 50
        assert box.y == 50

    def test_route_switch_stale_without_force(self):
        """路由切换后不带 force 时深层子组件位置 stale（BUG 复现）"""
        root, rv, router = self._make_tree()
        constraints = BoxConstraints(0, 400, 0, 300)

        # 首帧
        router.push("/a")
        root.layout(constraints)
        root.update_absolute_position(force=True)
        assert rv.current_component._children[0].x == 50

        # 切换路由
        router.push("/b")
        root.layout(constraints)
        # 新页面 _PageB 刚创建，box 在 layout 中基于 page 初始 x=0 定位 → box.x=0 (stale)
        new_box = rv.current_component._children[0]
        assert new_box.x == 0  # stale: 基于 page 初始 x=0

        # 不带 force：根节点 clean → 提前返回 → box.x 不更新
        root.update_absolute_position()
        assert new_box.x == 0  # 仍 stale

    def test_route_switch_fixed_with_force(self):
        """路由切换后带 force=True 时深层子组件位置正确同步（修复验证）"""
        root, rv, router = self._make_tree()
        constraints = BoxConstraints(0, 400, 0, 300)

        # 首帧
        router.push("/a")
        root.layout(constraints)
        root.update_absolute_position(force=True)

        # 切换路由
        router.push("/b")
        root.layout(constraints)
        new_box = rv.current_component._children[0]
        assert new_box.x == 0  # layout 后仍 stale

        # 带 force=True：强制遍历整棵树 → box.x 正确同步
        root.update_absolute_position(force=True)
        assert new_box.x == 50  # 正确：page.x(50) + box.offset(0) = 50
        assert new_box.y == 50
