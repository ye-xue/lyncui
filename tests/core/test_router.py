"""
路由系统完整功能测试

覆盖范围：
1. Router 核心功能（注册、导航、参数、查询参数、命名路由、元数据）
2. 嵌套路由（配置、匹配、多层嵌套、参数化子路由）
3. 路由守卫（before_enter / before_leave，push / back / replace）
4. 导航历史（push / back / replace / clear_history / can_go_back）
5. RouterView 组件（深度计算、路由器继承、组件创建、参数合并、同步机制）
6. 边界情况（根路径、尾斜杠、无匹配、无效格式、查询字符串解析）
"""

import pytest

from tiny_gui.core import RouteConfig, Router, RouteRecord
from tiny_gui.ui import RouterView, Window
from tiny_gui.ui.core import BoxConstraints, Component


def _make_rv(router=None, **kwargs):
    """创建 RouterView，通过 Window 注入 router"""
    rv = RouterView(**kwargs)
    if router is not None:
        Window(child=rv, router=router)
    return rv


class BlankPage:
    pass


class BlankComponent(Component):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def layout(self, constraints):
        w, h = constraints.constrain(100, 100)
        self.width, self.height = w, h
        return (w, h)

    def render(self, context):
        pass

    def get_preferred_size(self):
        return (100, 100)


class PageWithId:
    def __init__(self, id=None, **kwargs):
        self.received_id = id


class PageWithMultiParams:
    def __init__(self, id=None, name=None, **kwargs):
        self.received_id = id
        self.received_name = name


class PageWithQuery:
    def __init__(self, q=None, page=None, **kwargs):
        self.received_q = q
        self.received_page = page


def factory_page(**kwargs):
    return PageWithId(**kwargs)


# ==================== 1. Router 核心功能 ====================


class TestRouterBasic:
    def test_add_route_and_push(self):
        router = Router()
        router.add_route("/", BlankPage)
        router.add_route("/about", BlankPage)

        assert router.push("/") is True
        assert router.get_current_route().path == "/"

    def test_push_to_non_root(self):
        router = Router()
        router.add_route("/about", BlankPage)

        assert router.push("/about") is True
        assert router.get_current_route().path == "/about"

    def test_push_unmatched_returns_false(self):
        router = Router()
        router.add_route("/", BlankPage)

        assert router.push("/nonexistent") is False

    def test_push_unmatched_does_not_change_route(self):
        router = Router()
        router.add_route("/", BlankPage)
        router.push("/")

        router.push("/nonexistent")
        assert router.get_current_route().path == "/"

    def test_multiple_routes(self):
        router = Router()
        router.add_route("/", BlankPage)
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage)

        for path in ["/", "/a", "/b", "/c"]:
            assert router.push(path) is True
            assert router.get_current_route().path == path

    def test_get_current_route_initially_none(self):
        router = Router()
        assert router.get_current_route() is None

    def test_get_current_component(self):
        router = Router()
        router.add_route("/", BlankPage)
        router.push("/")

        assert router.get_current_component() is BlankPage

    def test_get_current_component_no_route(self):
        router = Router()
        assert router.get_current_component() is None

    def test_router_repr(self):
        router = Router()
        router.add_route("/", BlankPage)
        router.push("/")

        r = repr(router)
        assert "Router" in r
        assert "routes=1" in r
        assert "/" in r


class TestRouterParams:
    def test_single_param(self):
        router = Router()
        router.add_route("/user/:id", BlankPage)

        assert router.push("/user/123") is True
        assert router.get_current_route().params == {"id": "123"}

    def test_param_changes_on_navigation(self):
        router = Router()
        router.add_route("/user/:id", BlankPage)

        router.push("/user/1")
        assert router.get_current_route().params["id"] == "1"

        router.push("/user/2")
        assert router.get_current_route().params["id"] == "2"

    def test_multiple_params(self):
        router = Router()
        router.add_route("/org/:orgId/project/:projId", BlankPage)

        assert router.push("/org/10/project/20") is True
        params = router.get_current_route().params
        assert params["orgId"] == "10"
        assert params["projId"] == "20"

    def test_param_is_string(self):
        router = Router()
        router.add_route("/item/:id", BlankPage)
        router.push("/item/42")

        assert isinstance(router.get_current_route().params["id"], str)

    def test_param_with_special_chars(self):
        router = Router()
        router.add_route("/file/:name", BlankPage)
        router.push("/file/my-doc")

        assert router.get_current_route().params["name"] == "my-doc"


class TestRouterQuery:
    def test_query_in_url(self):
        router = Router()
        router.add_route("/search", BlankPage)

        router.push("/search?q=python&page=2")
        route = router.get_current_route()
        assert route.query["q"] == "python"
        assert route.query["page"] == "2"

    def test_query_via_dict(self):
        router = Router()
        router.add_route("/search", BlankPage)

        router.push("/search", query={"q": "hello"})
        assert router.get_current_route().query["q"] == "hello"

    def test_query_url_and_dict_combined(self):
        router = Router()
        router.add_route("/search", BlankPage)

        router.push("/search?q=url_val", query={"extra": "dict_val"})
        route = router.get_current_route()
        assert route.query["q"] == "url_val"
        assert route.query["extra"] == "dict_val"

    def test_query_without_value(self):
        router = Router()
        router.add_route("/search", BlankPage)

        router.push("/search?flag")
        assert router.get_current_route().query["flag"] == ""

    def test_query_with_empty_string(self):
        router = Router()
        router.add_route("/search", BlankPage)

        router.push("/search?q=")
        assert router.get_current_route().query["q"] == ""

    def test_no_query(self):
        router = Router()
        router.add_route("/home", BlankPage)

        router.push("/home")
        assert router.get_current_route().query == {}


class TestRouterNamedRoutes:
    def test_push_by_name(self):
        router = Router()
        router.add_route("/user/:id", BlankPage, name="user")

        assert router.push_by_name("user", params={"id": "42"}) is True
        assert router.get_current_route().params["id"] == "42"

    def test_push_by_name_with_query(self):
        router = Router()
        router.add_route("/search", BlankPage, name="search")

        router.push_by_name("search", query={"q": "test"})
        assert router.get_current_route().query["q"] == "test"

    def test_push_by_name_nonexistent(self):
        router = Router()
        assert router.push_by_name("nonexistent") is False

    def test_push_by_name_replaces_placeholder(self):
        router = Router()
        router.add_route("/user/:id/profile", BlankPage, name="user_profile")

        router.push_by_name("user_profile", params={"id": "99"})
        assert router.get_current_route().path == "/user/99/profile"
        assert router.get_current_route().params["id"] == "99"


class TestRouterMeta:
    def test_meta_stored_in_config(self):
        router = Router()
        router.add_route("/admin", BlankPage, meta={"requiresAuth": True})

        config = router._routes["/admin"]
        assert config.meta == {"requiresAuth": True}

    def test_meta_default_empty(self):
        router = Router()
        router.add_route("/home", BlankPage)

        config = router._routes["/home"]
        assert config.meta == {}

    def test_meta_accessible_via_matched_record(self):
        router = Router()
        router.add_route("/admin", BlankPage, meta={"role": "admin"})
        router.push("/admin")

        route = router.get_current_route()
        assert route.config.meta["role"] == "admin"


class TestRouterNavigateCallback:
    def test_on_navigate_called_on_push(self):
        router = Router()
        router.add_route("/home", BlankPage)

        callback_records = []
        router.on_navigate(lambda r: callback_records.append(r))

        router.push("/home")
        assert len(callback_records) == 1
        assert callback_records[0].path == "/home"

    def test_on_navigate_called_on_back(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        callback_records = []
        router.on_navigate(lambda r: callback_records.append(r))

        router.push("/a")
        router.push("/b")
        router.back()

        assert len(callback_records) == 3
        assert callback_records[2].path == "/a"

    def test_on_navigate_called_on_replace(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        callback_records = []
        router.on_navigate(lambda r: callback_records.append(r))

        router.push("/a")
        router.replace("/b")

        assert len(callback_records) == 2
        assert callback_records[1].path == "/b"

    def test_on_navigate_not_called_on_guard_reject(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage, before_enter=lambda r, f: False)

        callback_records = []
        router.on_navigate(lambda r: callback_records.append(r))

        router.push("/a")
        router.push("/b")

        assert len(callback_records) == 1


# ==================== 2. 嵌套路由 ====================


class TestNestedRouteConfig:
    def test_children_as_tuples(self):
        router = Router()
        router.add_route(
            "/parent",
            BlankPage,
            children=[
                ("child1", BlankPage),
                ("child2", BlankPage),
            ],
        )

        config = router._routes["/parent"]
        assert len(config.children) == 2
        assert config.children[0].path == "child1"
        assert config.children[1].path == "child2"

    def test_children_as_route_config(self):
        router = Router()
        router.add_route(
            "/parent",
            BlankPage,
            children=[
                RouteConfig(path="sub", component=BlankPage, name="sub_route"),
            ],
        )

        config = router._routes["/parent"]
        assert len(config.children) == 1
        assert config.children[0].name == "sub_route"

    def test_children_as_dict(self):
        router = Router()
        router.add_route(
            "/parent",
            BlankPage,
            children=[
                {"path": "sub", "component": BlankPage},
            ],
        )

        config = router._routes["/parent"]
        assert len(config.children) == 1
        assert config.children[0].path == "sub"

    def test_children_dict_with_nested_children(self):
        router = Router()
        router.add_route(
            "/parent",
            BlankPage,
            children=[
                {
                    "path": "sub",
                    "component": BlankPage,
                    "children": [
                        {"path": "deep", "component": BlankPage},
                    ],
                },
            ],
        )

        config = router._routes["/parent"]
        assert len(config.children[0].children) == 1
        assert config.children[0].children[0].path == "deep"

    def test_children_default_empty(self):
        router = Router()
        router.add_route("/parent", BlankPage)

        assert router._routes["/parent"].children == []

    def test_invalid_child_format_raises(self):
        router = Router()
        with pytest.raises(TypeError):
            router.add_route("/parent", BlankPage, children=[123])


class TestNestedRouteMatching:
    def test_match_parent_only(self):
        router = Router()
        router.add_route(
            "/section/:id",
            BlankPage,
            children=[
                ("a", BlankPage),
            ],
        )

        matched = router._match_routes("/section/42", {})
        assert len(matched) == 1
        assert matched[0].params == {"id": "42"}

    def test_match_parent_and_child(self):
        router = Router()
        router.add_route(
            "/section/:id",
            BlankPage,
            children=[
                ("a", BlankPage),
                ("b", BlankPage),
            ],
        )

        matched = router._match_routes("/section/42/a", {})
        assert len(matched) == 2
        assert matched[0].params == {"id": "42"}
        assert matched[1].config.path == "a"

    def test_child_params_empty_when_static(self):
        router = Router()
        router.add_route(
            "/user/:id",
            BlankPage,
            children=[
                ("profile", BlankPage),
            ],
        )

        matched = router._match_routes("/user/1/profile", {})
        assert matched[1].params == {}

    def test_parametric_child(self):
        router = Router()
        router.add_route(
            "/user/:id",
            BlankPage,
            children=[
                (":tab", BlankPage),
            ],
        )

        matched = router._match_routes("/user/1/settings", {})
        assert matched[0].params == {"id": "1"}
        assert matched[1].params == {"tab": "settings"}

    def test_no_match_when_child_unmatched_and_remaining_segments(self):
        router = Router()
        router.add_route(
            "/user/:id",
            BlankPage,
            children=[
                ("profile", BlankPage),
            ],
        )

        matched = router._match_routes("/user/1/nonexistent", {})
        assert matched == []

    def test_no_match_when_no_children_and_remaining_segments(self):
        router = Router()
        router.add_route("/user/:id", BlankPage)

        matched = router._match_routes("/user/1/extra", {})
        assert matched == []

    def test_three_level_nesting(self):
        class L1:
            pass

        class L2:
            pass

        class L3:
            pass

        router = Router()
        router.add_route(
            "/a",
            L1,
            children=[
                RouteConfig(
                    path="b",
                    component=L2,
                    children=[
                        RouteConfig(path="c", component=L3),
                    ],
                ),
            ],
        )

        matched = router._match_routes("/a/b/c", {})
        assert len(matched) == 3
        assert matched[0].config.component == L1
        assert matched[1].config.component == L2
        assert matched[2].config.component == L3

    def test_three_level_partial_match(self):
        class L1:
            pass

        class L2:
            pass

        class L3:
            pass

        router = Router()
        router.add_route(
            "/a",
            L1,
            children=[
                RouteConfig(
                    path="b",
                    component=L2,
                    children=[
                        RouteConfig(path="c", component=L3),
                    ],
                ),
            ],
        )

        matched = router._match_routes("/a/b", {})
        assert len(matched) == 2
        assert matched[0].config.component == L1
        assert matched[1].config.component == L2

    def test_multiple_children_selects_correct(self):
        class Parent:
            pass

        class ChildA:
            pass

        class ChildB:
            pass

        class ChildC:
            pass

        router = Router()
        router.add_route(
            "/p",
            Parent,
            children=[
                ("a", ChildA),
                ("b", ChildB),
                ("c", ChildC),
            ],
        )

        matched = router._match_routes("/p/b", {})
        assert len(matched) == 2
        assert matched[1].config.component == ChildB

    def test_nested_route_record_children_field(self):
        router = Router()
        router.add_route(
            "/user/:id",
            BlankPage,
            children=[
                ("profile", BlankPage),
            ],
        )

        matched = router._match_routes("/user/1/profile", {})
        assert len(matched[0].children) == 1
        assert matched[0].children[0] is matched[1]


class TestNestedRoutePush:
    def test_push_to_nested_route(self):
        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("child", Child),
            ],
        )

        assert router.push("/p/5/child") is True
        assert router.get_current_route().config.component == Child

    def test_push_to_parent_only(self):
        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("child", Child),
            ],
        )

        assert router.push("/p/5") is True
        assert router.get_current_route().config.component == Parent

    def test_get_matched_routes_full_chain(self):
        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("child", Child),
            ],
        )

        router.push("/p/7/child")
        matched = router.get_matched_routes()
        assert len(matched) == 2
        assert matched[0].config.component == Parent
        assert matched[0].params == {"id": "7"}
        assert matched[1].config.component == Child

    def test_switch_between_children(self):
        class Parent:
            pass

        class Profile:
            pass

        class Settings:
            pass

        router = Router()
        router.add_route(
            "/user/:id",
            Parent,
            children=[
                ("profile", Profile),
                ("settings", Settings),
            ],
        )

        router.push("/user/1/profile")
        assert router.get_current_route().config.component == Profile

        router.push("/user/1/settings")
        assert router.get_current_route().config.component == Settings

    def test_push_nested_with_query(self):
        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("child", Child),
            ],
        )

        router.push("/p/5/child?tab=info")
        route = router.get_current_route()
        assert route.query["tab"] == "info"
        assert route.params == {}

        matched = router.get_matched_routes()
        assert matched[0].params == {"id": "5"}


# ==================== 3. 路由守卫 ====================


class TestRouteGuards:
    def test_before_enter_allow(self):
        router = Router()
        router.add_route("/page", BlankPage, before_enter=lambda r, f: True)

        assert router.push("/page") is True

    def test_before_enter_deny(self):
        router = Router()
        router.add_route("/page", BlankPage, before_enter=lambda r, f: False)

        assert router.push("/page") is False

    def test_before_leave_allow(self):
        router = Router()
        router.add_route("/a", BlankPage, before_leave=lambda r, f: True)
        router.add_route("/b", BlankPage)

        router.push("/a")
        assert router.push("/b") is True

    def test_before_leave_deny(self):
        router = Router()
        router.add_route("/a", BlankPage, before_leave=lambda r, f: False)
        router.add_route("/b", BlankPage)

        router.push("/a")
        assert router.push("/b") is False
        assert router.get_current_route().path == "/a"

    def test_before_enter_receives_correct_args(self):
        received = {}

        def guard(to_route, from_route):
            received["to"] = to_route
            received["from"] = from_route
            return True

        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage, before_enter=guard)

        router.push("/a")
        router.push("/b")
        assert received["to"].path == "/b"
        assert received["from"].path == "/a"

    def test_before_leave_receives_correct_args(self):
        received = {}

        def guard(from_route, to_route):
            received["from"] = from_route
            received["to"] = to_route
            return True

        router = Router()
        router.add_route("/a", BlankPage, before_leave=guard)
        router.add_route("/b", BlankPage)

        router.push("/a")
        router.push("/b")
        assert received["from"].path == "/a"
        assert received["to"].path == "/b"

    def test_before_enter_on_nested_chain(self):
        enter_log = []

        def make_guard(label):
            def guard(to_route, from_route):
                enter_log.append(label)
                return True

            return guard

        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p",
            Parent,
            before_enter=make_guard("parent"),
            children=[
                RouteConfig(path="c", component=Child, before_enter=make_guard("child")),
            ],
        )

        router.push("/p/c")
        assert enter_log == ["parent", "child"]

    def test_nested_chain_stops_on_first_guard_reject(self):
        enter_log = []

        def make_guard(label, allow=True):
            def guard(to_route, from_route):
                enter_log.append(label)
                return allow

            return guard

        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p",
            Parent,
            before_enter=make_guard("parent", False),
            children=[
                RouteConfig(path="c", component=Child, before_enter=make_guard("child")),
            ],
        )

        result = router.push("/p/c")
        assert result is False
        assert enter_log == ["parent"]

    def test_guard_on_back(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage, before_enter=lambda r, f: False)

        router.push("/a")
        router.push("/b")
        result = router.back()
        assert result is True
        assert router.get_current_route().path == "/a"

    def test_guard_on_back_prevents_return(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage, before_leave=lambda r, f: False)

        router.push("/a")
        router.push("/b")
        result = router.back()
        assert result is False
        assert router.get_current_route().path == "/b"

    def test_guard_on_replace(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage, before_enter=lambda r, f: False)

        router.push("/a")
        result = router.replace("/b")
        assert result is False
        assert router.get_current_route().path == "/a"

    def test_before_leave_on_back(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage, before_leave=lambda r, f: False)

        router.push("/a")
        router.push("/b")
        result = router.back()
        assert result is False
        assert router.get_current_route().path == "/b"

    def test_no_guard_allows_navigation(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        assert router.push("/b") is True


# ==================== 4. 导航历史 ====================


class TestNavigationHistory:
    def test_push_creates_history(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        router.push("/b")
        assert len(router._history) == 1

    def test_back_navigates_to_previous(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        router.push("/b")
        router.back()
        assert router.get_current_route().path == "/a"

    def test_back_returns_false_when_no_history(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.push("/a")

        assert router.back() is False

    def test_can_go_back(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        assert router.can_go_back() is False

        router.push("/b")
        assert router.can_go_back() is True

    def test_multiple_back(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage)

        router.push("/a")
        router.push("/b")
        router.push("/c")

        router.back()
        assert router.get_current_route().path == "/b"

        router.back()
        assert router.get_current_route().path == "/a"

        assert router.can_go_back() is False

    def test_replace_does_not_add_history(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage)

        router.push("/a")
        router.push("/b")
        history_len = len(router._history)

        router.replace("/c")
        assert len(router._history) == history_len

    def test_replace_updates_current_route(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        router.replace("/b")
        assert router.get_current_route().path == "/b"

    def test_back_after_replace_skips_replaced(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage)

        router.push("/a")
        router.push("/b")
        router.replace("/c")
        router.back()
        assert router.get_current_route().path == "/a"

    def test_clear_history(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        router.push("/a")
        router.push("/b")
        router.clear_history()
        assert router.can_go_back() is False

    def test_nested_route_history(self):
        class Parent:
            pass

        class ChildA:
            pass

        class ChildB:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("a", ChildA),
                ("b", ChildB),
            ],
        )

        router.push("/p/1/a")
        router.push("/p/1/b")
        router.back()

        matched = router.get_matched_routes()
        assert matched[1].config.component == ChildA

    def test_push_after_back_overwrites_forward(self):
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)
        router.add_route("/c", BlankPage)

        router.push("/a")
        router.push("/b")
        router.back()
        router.push("/c")

        assert router.get_current_route().path == "/c"
        router.back()
        assert router.get_current_route().path == "/a"


# ==================== 5. RouterView 组件 ====================


class TestRouterViewDepth:
    def test_depth_0_no_parent(self):
        rv = RouterView()
        assert rv._get_depth() == 0

    def test_depth_1_under_routerview(self):
        rv0 = RouterView()
        rv1 = RouterView()
        rv1.parent = rv0
        assert rv1._get_depth() == 1

    def test_depth_2_nested(self):
        rv0 = RouterView()
        rv1 = RouterView()
        rv2 = RouterView()
        rv1.parent = rv0
        rv2.parent = rv1
        assert rv2._get_depth() == 2

    def test_depth_skips_non_routerview_parent(self):
        rv0 = RouterView()
        other = BlankComponent()
        rv1 = RouterView()
        other.parent = rv0
        rv1.parent = other
        assert rv1._get_depth() == 1


class TestRouterViewInheritRouter:
    def test_explicit_router(self):
        router = Router()
        rv = _make_rv(router)
        assert rv.get_router() is router

    def test_inherit_from_parent_routerview(self):
        router = Router()
        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0
        assert rv1.get_router() is router

    def test_inherit_through_non_routerview(self):
        router = Router()
        rv0 = _make_rv(router)
        other = BlankComponent()
        other.parent = rv0
        rv1 = RouterView()
        rv1.parent = other
        assert rv1.get_router() is router

    def test_no_router_returns_none(self):
        rv = RouterView()
        assert rv.get_router() is None

    def test_deep_inheritance(self):
        router = Router()
        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv2 = RouterView()
        rv1.parent = rv0
        rv2.parent = rv1
        assert rv2.get_router() is router


class TestRouterViewMatchedRecord:
    def test_depth_0_gets_first_match(self):
        router = Router()
        router.add_route("/home", BlankPage)
        router.push("/home")

        rv = _make_rv(router)
        record = rv._get_matched_record()
        assert record is not None
        assert record.config.component == BlankPage

    def test_depth_1_gets_second_match(self):
        class Parent:
            pass

        class Child:
            pass

        router = Router()
        router.add_route(
            "/p/:id",
            Parent,
            children=[
                ("c", Child),
            ],
        )
        router.push("/p/5/c")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0

        assert rv0._get_matched_record().config.component == Parent
        assert rv1._get_matched_record().config.component == Child

    def test_depth_out_of_range_returns_none(self):
        router = Router()
        router.add_route("/home", BlankPage)
        router.push("/home")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0

        assert rv1._get_matched_record() is None

    def test_no_router_returns_none(self):
        rv = RouterView()
        assert rv._get_matched_record() is None


class TestRouterViewCreateComponent:
    def test_create_class_component_with_params(self):
        router = Router()
        rv = _make_rv(router)
        router.add_route("/user/:id", PageWithId)
        router.push("/user/42")

        record = rv._get_matched_record()
        merged_params, merged_query = rv._get_merged_params()
        comp = rv._create_component(PageWithId, record, merged_params, merged_query)
        assert comp.received_id == "42"

    def test_create_class_component_with_query(self):
        router = Router()
        rv = _make_rv(router)
        router.add_route("/search", PageWithQuery)
        router.push("/search?q=hello&page=3")

        record = rv._get_matched_record()
        merged_params, merged_query = rv._get_merged_params()
        comp = rv._create_component(PageWithQuery, record, merged_params, merged_query)
        assert comp.received_q == "hello"
        assert comp.received_page == "3"

    def test_create_class_component_no_params(self):
        router = Router()
        rv = _make_rv(router)
        router.add_route("/home", BlankPage)
        router.push("/home")

        record = rv._get_matched_record()
        merged_params, merged_query = rv._get_merged_params()
        comp = rv._create_component(BlankPage, record, merged_params, merged_query)
        assert comp is not None

    def test_create_factory_function(self):
        router = Router()
        rv = _make_rv(router)
        router.add_route("/user/:id", factory_page)
        router.push("/user/99")

        record = rv._get_matched_record()
        merged_params, merged_query = rv._get_merged_params()
        comp = rv._create_component(factory_page, record, merged_params, merged_query)
        assert comp.received_id == "99"

    def test_create_already_instantiated_component(self):
        instance = BlankPage()
        router = Router()
        rv = _make_rv(router)
        router.add_route("/home", instance)
        router.push("/home")

        record = rv._get_matched_record()
        comp = rv._create_component(instance, record)
        assert comp is instance

    def test_create_class_fallback_no_args(self):
        class StrictPage:
            def __init__(self):
                self.created = True

        router = Router()
        rv = _make_rv(router)
        router.add_route("/strict", StrictPage)
        router.push("/strict")

        record = rv._get_matched_record()
        merged_params, merged_query = rv._get_merged_params()
        comp = rv._create_component(StrictPage, record, merged_params, merged_query)
        assert comp is not None
        assert comp.created is True


class TestRouterViewMergedParams:
    def test_parent_params_merged_for_child(self):
        class Parent:
            pass

        class Child(PageWithId):
            pass

        router = Router()
        router.add_route(
            "/user/:id",
            Parent,
            children=[
                ("profile", Child),
            ],
        )
        router.push("/user/5/profile")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0

        merged_params, _ = rv1._get_merged_params()
        assert merged_params == {"id": "5"}

        record = rv1._get_matched_record()
        comp = rv1._create_component(Child, record, merged_params, {})
        assert comp.received_id == "5"

    def test_child_own_params_take_priority(self):
        class Parent:
            pass

        class Child:
            def __init__(self, id=None, tab=None, **kwargs):
                self.received_id = id
                self.received_tab = tab

        router = Router()
        router.add_route(
            "/user/:id",
            Parent,
            children=[
                (":tab", Child),
            ],
        )
        router.push("/user/5/settings")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0

        merged_params, _ = rv1._get_merged_params()
        assert merged_params == {"id": "5", "tab": "settings"}

        record = rv1._get_matched_record()
        comp = rv1._create_component(Child, record, merged_params, {})
        assert comp.received_id == "5"
        assert comp.received_tab == "settings"

    def test_merged_query_from_parent(self):
        class Parent:
            pass

        class Child:
            def __init__(self, q=None, **kwargs):
                self.received_q = q

        router = Router()
        router.add_route(
            "/search",
            Parent,
            children=[
                ("results", Child),
            ],
        )
        router.push("/search/results?q=test")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv1.parent = rv0

        _, merged_query = rv1._get_merged_params()
        assert merged_query == {"q": "test"}

        record = rv1._get_matched_record()
        comp = rv1._create_component(Child, record, {}, merged_query)
        assert comp.received_q == "test"

    def test_three_level_merged_params(self):
        class L1:
            pass

        class L2:
            pass

        class L3:
            def __init__(self, org=None, project=None, **kwargs):
                self.received_org = org
                self.received_project = project

        router = Router()
        router.add_route(
            "/org/:org",
            L1,
            children=[
                RouteConfig(
                    path="project/:project",
                    component=L2,
                    children=[
                        RouteConfig(path="dashboard", component=L3),
                    ],
                ),
            ],
        )
        router.push("/org/acme/project/secret/dashboard")

        rv0 = _make_rv(router)
        rv1 = RouterView()
        rv2 = RouterView()
        rv1.parent = rv0
        rv2.parent = rv1

        merged_params, _ = rv2._get_merged_params()
        assert merged_params == {"org": "acme", "project": "secret"}

        record = rv2._get_matched_record()
        comp = rv2._create_component(L3, record, merged_params, {})
        assert comp.received_org == "acme"
        assert comp.received_project == "secret"

    def test_no_matched_routes_empty_merge(self):
        rv = RouterView()
        merged_params, merged_query = rv._get_merged_params()
        assert merged_params == {}
        assert merged_query == {}


class TestRouterViewSyncRecord:
    def test_sync_record_creates_component(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv._sync_record()
        assert rv.current_component is not None

    def test_sync_record_clears_when_no_match(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv._sync_record()
        assert rv.current_component is not None

        router._matched_routes = []
        rv._sync_record()
        assert rv.current_component is None

    def test_sync_record_skips_if_same_record(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv._sync_record()
        first_component = rv.current_component

        rv._sync_record()
        assert rv.current_component is first_component

    def test_update_route_calls_sync(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv.update_route(router.get_current_route())
        assert rv.current_component is not None

    def test_layout_calls_sync(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv.layout(BoxConstraints.expand())
        assert rv.current_component is not None


class TestRouterViewVirtualChildren:
    def test_virtual_children_empty_when_no_component(self):
        rv = RouterView()
        assert rv.virtual_children == []

    def test_virtual_children_contains_component(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv._sync_record()
        assert rv.virtual_children == [rv.current_component]
        assert rv.all_children == [rv.current_component]


class TestRouterViewPreferredLayout:
    def test_get_preferred_size_with_component(self):
        router = Router()
        router.add_route("/home", BlankComponent)
        router.push("/home")

        rv = _make_rv(router)
        rv._sync_record()
        size = rv.get_preferred_size()
        assert size == (100, 100)

    def test_get_preferred_size_without_component(self):
        rv = RouterView()
        size = rv.get_preferred_size()
        assert size == (0, 0)

    def test_layout_without_component(self):
        rv = RouterView()
        w, h = rv.layout(BoxConstraints.tight(400, 300))
        assert (w, h) == (400, 300)


# ==================== 6. 边界情况 ====================


class TestEdgeCases:
    def test_root_path_matching(self):
        router = Router()
        router.add_route("/", BlankPage)
        matched = router._match_routes("/", {})
        assert len(matched) == 1

    def test_path_with_trailing_slash(self):
        router = Router()
        router.add_route("/about", BlankPage)
        matched = router._match_routes("/about/", {})
        assert len(matched) == 1
        assert matched[0].config.path == "/about"

    def test_empty_path_segments_ignored(self):
        router = Router()
        router.add_route("/about", BlankPage)
        matched = router._match_routes("//about//", {})
        assert len(matched) == 1

    def test_query_string_parsing(self):
        router = Router()
        result = router._parse_query_string("a=1&b=2&c=3")
        assert result == {"a": "1", "b": "2", "c": "3"}

    def test_query_string_empty(self):
        router = Router()
        result = router._parse_query_string("")
        assert result == {}

    def test_query_string_value_with_equals(self):
        router = Router()
        result = router._parse_query_string("expr=1+1=2")
        assert result == {"expr": "1+1=2"}

    def test_route_config_dataclass(self):
        config = RouteConfig(path="/test", component=BlankPage, name="test")
        assert config.path == "/test"
        assert config.component == BlankPage
        assert config.name == "test"
        assert config.meta == {}
        assert config.children == []

    def test_route_record_dataclass(self):
        record = RouteRecord(path="/test", params={"id": "1"}, query={"q": "x"})
        assert record.path == "/test"
        assert record.params == {"id": "1"}
        assert record.query == {"q": "x"}
        assert record.config is None
        assert record.children == []

    def test_set_fallback(self):
        router = Router()
        router.set_fallback(BlankPage)
        assert router._fallback_component is BlankPage

    def test_push_same_route_twice(self):
        router = Router()
        router.add_route("/home", BlankPage)

        router.push("/home")
        router.push("/home")
        assert router.get_current_route().path == "/home"

    def test_match_segment_list_route_longer_than_path(self):
        router = Router()
        result = router._match_segment_list(["a"], ["a", "b"])
        assert result is None

    def test_match_segment_list_static_mismatch(self):
        router = Router()
        result = router._match_segment_list(["a", "x"], ["a", "b"])
        assert result is None

    def test_match_segment_list_param_match(self):
        router = Router()
        result = router._match_segment_list(["a", "42"], ["a", ":id"])
        assert result is not None
        assert result == (2, {"id": "42"})

    def test_match_segment_list_exact_match(self):
        router = Router()
        result = router._match_segment_list(["a", "b"], ["a", "b"])
        assert result == (2, {})

    def test_match_segment_list_partial_match(self):
        router = Router()
        result = router._match_segment_list(["a", "b", "c"], ["a", "b"])
        assert result == (2, {})

    def test_push_with_query_in_path_and_dict(self):
        router = Router()
        router.add_route("/search", BlankPage)
        router.push("/search?q=url", query={"page": "2"})
        route = router.get_current_route()
        assert route.query["q"] == "url"
        assert route.query["page"] == "2"

    def test_normalize_child_route_config(self):
        config = RouteConfig(path="sub", component=BlankPage)
        result = Router._normalize_child(config)
        assert result is config

    def test_normalize_child_tuple(self):
        result = Router._normalize_child(("sub", BlankPage))
        assert result.path == "sub"
        assert result.component == BlankPage

    def test_normalize_child_dict(self):
        result = Router._normalize_child({"path": "sub", "component": BlankPage})
        assert result.path == "sub"
        assert result.component == BlankPage

    def test_normalize_child_invalid_raises(self):
        with pytest.raises(TypeError):
            Router._normalize_child(42)

    def test_routerview_initial_state(self):
        rv = RouterView()
        assert rv.current_component is None
        assert rv.current_route is None
        assert rv._router is None

    def test_routerview_with_key(self):
        rv = RouterView(key="main")
        assert rv._key is not None
        assert rv._key.value == "main"

    def test_push_by_name_with_params_and_query(self):
        router = Router()
        router.add_route("/user/:id/posts", BlankPage, name="user_posts")

        router.push_by_name("user_posts", params={"id": "7"}, query={"sort": "new"})
        route = router.get_current_route()
        assert route.params["id"] == "7"
        assert route.query["sort"] == "new"

    def test_get_matched_routes_returns_copy(self):
        router = Router()
        router.add_route("/home", BlankPage)
        router.push("/home")

        m1 = router.get_matched_routes()
        m2 = router.get_matched_routes()
        assert m1 is not m2
        assert m1 == m2


# ==================== 8. on_navigate 多回调与 off_navigate ====================


class TestNavigateCallbacks:
    """测试导航回调列表机制"""

    def test_on_navigate_multiple_callbacks(self):
        """多个回调都应被触发"""
        router = Router()
        router.add_route("/home", BlankPage)

        cb1_records = []
        cb2_records = []
        router.on_navigate(lambda r: cb1_records.append(r))
        router.on_navigate(lambda r: cb2_records.append(r))

        router.push("/home")
        assert len(cb1_records) == 1
        assert len(cb2_records) == 1
        assert cb1_records[0].path == "/home"
        assert cb2_records[0].path == "/home"

    def test_on_navigate_multiple_pushes(self):
        """多次导航，所有回调都应收到"""
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        records = []
        router.on_navigate(lambda r: records.append(r.path))

        router.push("/a")
        router.push("/b")
        assert records == ["/a", "/b"]

    def test_off_navigate_removes_callback(self):
        """移除回调后不再触发"""
        router = Router()
        router.add_route("/home", BlankPage)
        router.add_route("/about", BlankPage)

        records = []

        def cb(r):
            return records.append(r.path)

        router.on_navigate(cb)

        router.push("/home")
        assert records == ["/home"]

        router.off_navigate(cb)
        router.push("/about")
        assert records == ["/home"]  # cb 不再触发

    def test_off_navigate_nonexistent_callback(self):
        """移除未注册的回调不应报错"""
        router = Router()
        router.add_route("/home", BlankPage)

        def cb(r):
            return None

        router.off_navigate(cb)  # 不应抛异常

    def test_off_navigate_one_of_multiple(self):
        """移除其中一个回调，另一个仍触发"""
        router = Router()
        router.add_route("/home", BlankPage)

        r1, r2 = [], []

        def cb1(r):
            return r1.append(r.path)

        def cb2(r):
            return r2.append(r.path)

        router.on_navigate(cb1)
        router.on_navigate(cb2)

        router.push("/home")
        assert r1 == ["/home"]
        assert r2 == ["/home"]

        router.off_navigate(cb1)
        router.push("/home")
        assert r1 == ["/home"]  # 不再触发
        assert r2 == ["/home", "/home"]  # 仍然触发

    def test_on_navigate_callbacks_on_back(self):
        """back 时所有回调都应触发"""
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        r1, r2 = [], []
        router.on_navigate(lambda r: r1.append(r.path))
        router.on_navigate(lambda r: r2.append(r.path))

        router.push("/a")
        router.push("/b")
        router.back()
        assert r1 == ["/a", "/b", "/a"]
        assert r2 == ["/a", "/b", "/a"]

    def test_on_navigate_callbacks_on_replace(self):
        """replace 时所有回调都应触发"""
        router = Router()
        router.add_route("/a", BlankPage)
        router.add_route("/b", BlankPage)

        r1, r2 = [], []
        router.on_navigate(lambda r: r1.append(r.path))
        router.on_navigate(lambda r: r2.append(r.path))

        router.push("/a")
        router.replace("/b")
        assert r1 == ["/a", "/b"]
        assert r2 == ["/a", "/b"]


# ==================== 9. set_fallback 实际生效 ====================


class TestFallbackComponent:
    """测试 fallback 组件在导航中的实际生效"""

    def test_push_no_match_uses_fallback(self):
        """push 匹配失败时使用 fallback"""
        router = Router()
        router.add_route("/home", BlankPage)
        router.set_fallback(BlankPage)

        result = router.push("/nonexistent")
        assert result is True
        assert router.get_current_route() is not None
        assert router.get_current_route().path == "/nonexistent"
        assert router.get_current_route().config.component is BlankPage

    def test_push_no_match_without_fallback(self):
        """push 匹配失败且无 fallback 时返回 False"""
        router = Router()
        router.add_route("/home", BlankPage)

        result = router.push("/nonexistent")
        assert result is False

    def test_replace_no_match_uses_fallback(self):
        """replace 匹配失败时使用 fallback"""
        router = Router()
        router.add_route("/home", BlankPage)
        router.set_fallback(BlankPage)
        router.push("/home")

        result = router.replace("/nonexistent")
        assert result is True
        assert router.get_current_route().path == "/nonexistent"

    def test_replace_no_match_without_fallback(self):
        """replace 匹配失败且无 fallback 时返回 False"""
        router = Router()
        router.add_route("/home", BlankPage)
        router.push("/home")

        result = router.replace("/nonexistent")
        assert result is False

    def test_fallback_preserves_query(self):
        """fallback 保留查询参数"""
        router = Router()
        router.set_fallback(BlankPage)

        router.push("/missing?page=3")
        route = router.get_current_route()
        assert route.query.get("page") == "3"

    def test_fallback_triggers_on_navigate(self):
        """fallback 导航也触发 on_navigate 回调"""
        router = Router()
        router.set_fallback(BlankPage)

        records = []
        router.on_navigate(lambda r: records.append(r.path))

        router.push("/missing")
        assert records == ["/missing"]

    def test_fallback_with_guard_still_works(self):
        """fallback 仍受守卫约束"""
        router = Router()
        router.add_route("/home", BlankPage, before_enter=lambda r, f: False)
        router.set_fallback(BlankPage)

        # /home 匹配但被守卫拒绝，不会走到 fallback
        result = router.push("/home")
        assert result is False

    def test_fallback_route_record_has_empty_params(self):
        """fallback 路由记录参数为空"""
        router = Router()
        router.set_fallback(BlankPage)

        router.push("/missing")
        route = router.get_current_route()
        assert route.params == {}
