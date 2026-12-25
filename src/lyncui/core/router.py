"""
路由系统 - 页面导航管理

提供类似Web应用的路由功能，支持：
- 页面注册和导航
- 路由参数传递
- 路由守卫
- 历史记录管理
"""

from typing import Any, Callable, Dict, List, Optional

from .logger import logger


class RouteConfig:
    """路由配置"""

    def __init__(
        self,
        path: str,
        component: Any,
        name: str = "",
        meta: Optional[Dict[str, Any]] = None,
        before_enter: Optional[Callable] = None,
        before_leave: Optional[Callable] = None,
        children: Optional[List["RouteConfig"]] = None,
        transition: Any = None,
    ):
        self.path = path  # 路由路径，如 '/home', '/user/:id'
        self.component = component  # 组件类或组件实例
        self.name = name  # 路由名称（可选）
        self.meta = meta if meta is not None else {}  # 元数据
        self.before_enter = before_enter  # 进入前守卫
        self.before_leave = before_leave  # 离开前守卫
        self.children = children if children is not None else []  # 子路由
        # 进入本路由时的页面切换过渡名（仅由 UI 层 RouterView 解释；None = 继承视图设置）
        self.transition = transition


class RouteRecord:
    """路由记录（匹配后的路由）"""

    def __init__(
        self,
        path: str,
        params: Optional[Dict[str, str]] = None,
        query: Optional[Dict[str, str]] = None,
        config: Optional[RouteConfig] = None,
        children: Optional[List["RouteRecord"]] = None,
    ):
        self.path = path  # 实际完整路径
        self.params = params if params is not None else {}  # 路由参数
        self.query = query if query is not None else {}  # 查询参数
        self.config = config  # 路由配置
        self.children = children if children is not None else []  # 子路由匹配记录


class Router:
    """
    路由器 - 管理页面导航

    声明式用法：
        router = Router(
            routes=[
                {'path': '/', 'component': HomePage, 'name': 'home'},
                {'path': '/about', 'component': AboutPage},
                {'path': '/user/:id', 'component': UserPage, 'children': [
                    {'path': 'profile', 'component': UserProfilePage},
                ]},
            ],
            initial='/',
            fallback=NotFoundPage,
        )

    命令式用法：
        router = Router()
        router.add_route('/home', HomePage)
        router.add_route('/user/:id', UserProfilePage)
        router.push('/home')
    """

    def __init__(self, routes: Optional[List[Any]] = None, initial: Optional[str] = None, fallback: Any = None):
        """
        Args:
            routes: 路由配置列表，每项可以是：
                - RouteConfig 对象
                - (path, component) 元组
                - {'path': '...', 'component': ..., ...} 字典
            initial: 初始路由路径，首次布局时自动导航到此路径
            fallback: 404 回退组件类，当路由未匹配时使用
        """
        self._routes: Dict[str, RouteConfig] = {}  # 路径 -> 配置
        self._named_routes: Dict[str, RouteConfig] = {}  # 名称 -> 配置
        self._current_route: Optional[RouteRecord] = None
        self._matched_routes: List[RouteRecord] = []  # 嵌套匹配链（从根到叶）
        self._history: List[List[RouteRecord]] = []  # 历史记录（每项是完整匹配链）
        self._on_navigate_callbacks: List[Callable] = []  # 导航回调列表
        #: 最近一次成功导航的动作：``"push"`` / ``"replace"`` / ``"back"`` / ``"initial"`` / ``""``。
        #: 供 UI 层区分前进 / 后退方向（例如路由过渡的滑入滑出方向）。
        self.last_action: str = ""
        self._fallback_component: Optional[Any] = fallback  # 404 回退组件
        self._initial: Optional[str] = initial  # 初始路由
        self._initial_navigated: bool = False  # 是否已执行初始导航

        # 声明式路由注册
        if routes:
            for route in routes:
                self._add_route_from_config(route)

    def add_route(
        self,
        path: str,
        component: Any,
        name: str = "",
        meta: Optional[Dict[str, Any]] = None,
        before_enter: Optional[Callable] = None,
        before_leave: Optional[Callable] = None,
        children: Optional[List[Any]] = None,
        transition: Any = None,
    ):
        """
        添加路由

        Args:
            path: 路由路径，支持参数如 '/user/:id'
            component: 组件类或组件工厂函数
            name: 路由名称（可选，用于命名路由）
            meta: 元数据
            before_enter: 进入前守卫函数
            before_leave: 离开前守卫函数
            children: 子路由列表，每项可以是：
                - RouteConfig 对象
                - (path, component) 元组
                - {'path': '...', 'component': ..., ...} 字典
            transition: 进入本路由时的页面切换过渡名（如 ``"fade"`` /
                ``"slide_left"``；``None`` = 沿用 ``RouterView.transition``）。
                仅作为配置数据保存，由 UI 层 ``RouterView`` 解释。
        """
        normalized_children = [self._normalize_child(c) for c in (children or [])]

        config = RouteConfig(
            path=path,
            component=component,
            name=name,
            meta=meta or {},
            before_enter=before_enter,
            before_leave=before_leave,
            children=normalized_children,
            transition=transition,
        )

        self._routes[path] = config

        if name:
            self._named_routes[name] = config

    def _add_route_from_config(self, route: Any):
        """从声明式配置添加路由（支持 RouteConfig / 元组 / 字典）"""
        config = self._normalize_child(route)
        self._routes[config.path] = config
        if config.name:
            self._named_routes[config.name] = config

    def navigate_initial(self) -> bool:
        """
        执行初始导航（仅执行一次）

        由 RouterView 在首次布局时调用，或由用户手动调用。
        如果设置了 initial 且尚未导航，则自动 push 到初始路由。

        Returns:
            是否执行了初始导航
        """
        if self._initial and not self._initial_navigated:
            self._initial_navigated = True
            return self._navigate(
                self._initial, None, add_to_history=True, action="Navigated to", kind="initial"
            )
        return False

    @staticmethod
    def _normalize_child(child: Any) -> "RouteConfig":
        """将子路由条目统一转换为 RouteConfig"""
        if isinstance(child, RouteConfig):
            return child
        if isinstance(child, tuple) and len(child) >= 2:
            return RouteConfig(path=child[0], component=child[1])
        if isinstance(child, dict):
            return RouteConfig(
                path=child.get("path", ""),
                component=child.get("component"),
                name=child.get("name", ""),
                meta=child.get("meta", {}),
                before_enter=child.get("before_enter"),
                before_leave=child.get("before_leave"),
                children=[Router._normalize_child(c) for c in child.get("children", [])],
                transition=child.get("transition"),
            )
        raise TypeError(f"Invalid child route format: {type(child)}")

    def _resolve_matched_routes(
        self, path: str, query: Optional[Dict[str, str]] = None
    ) -> Optional[List[RouteRecord]]:
        """解析路径为匹配链，未匹配时使用 fallback。

        Returns:
            匹配链列表，或 None（无匹配且无 fallback）。
        """
        if "?" in path:
            path_part, query_string = path.split("?", 1)
            parsed_query = self._parse_query_string(query_string)
            if query:
                parsed_query.update(query)
        else:
            path_part = path
            parsed_query = query or {}

        matched_routes = self._match_routes(path_part, parsed_query)
        if not matched_routes:
            if self._fallback_component:
                return [
                    RouteRecord(
                        path=path_part,
                        params={},
                        query=parsed_query,
                        config=RouteConfig(path=path_part, component=self._fallback_component),
                    )
                ]
            return None
        return matched_routes

    def _execute_navigation(
        self, matched_routes: List[RouteRecord], add_to_history: bool, kind: str = ""
    ) -> bool:
        """执行导航的公共流程：守卫检查 + 状态更新 + 回调触发。

        Args:
            matched_routes: 目标匹配链
            add_to_history: 是否将当前匹配链保存到历史（push=True, replace/back=False）
            kind: 本次导航的动作类型（写入 ``last_action``；初始导航为 ``"initial"``）

        Returns:
            True 如果导航成功，False 如果被守卫拒绝。
            失败时不修改任何状态（_matched_routes / _history 保持原样）。
        """
        # 执行离开前守卫（最外层当前路由）
        if self._current_route and self._current_route.config:
            before_leave = self._current_route.config.before_leave
            if before_leave:
                if not before_leave(self._current_route, matched_routes[0]):
                    return False

        # 执行进入前守卫（匹配链中每个路由）
        for record in matched_routes:
            if record.config and record.config.before_enter:
                if not record.config.before_enter(record, self._current_route):
                    return False

        # 守卫通过后才更新状态：保存当前匹配链到历史
        if add_to_history and self._matched_routes:
            self._history.append(self._matched_routes)

        # 更新当前匹配链
        self._matched_routes = matched_routes
        self._current_route = matched_routes[-1]  # 最深层
        self.last_action = kind

        # 触发导航回调
        for callback in self._on_navigate_callbacks:
            callback(self._current_route)

        return True

    def _navigate(
        self,
        path: str,
        query: Optional[Dict[str, str]],
        *,
        add_to_history: bool,
        action: str,
        kind: str = "",
    ) -> bool:
        """push / replace 共用的导航流程（匹配 + 守卫 + 回调 + 日志）。"""
        matched_routes = self._resolve_matched_routes(path, query)
        if matched_routes is None:
            logger.warning("[Router] Warning: No match for path '%s'", path.split("?")[0])
            return False
        if not self._execute_navigation(matched_routes, add_to_history=add_to_history, kind=kind):
            return False
        logger.debug("[Router] %s: %s", action, path)
        return True

    def push(self, path: str, query: Optional[Dict[str, str]] = None) -> bool:
        """
        导航到指定路径

        Args:
            path: 目标路径，如 '/home' 或 '/user/123'
            query: 查询参数字典
        """
        return self._navigate(path, query, add_to_history=True, action="Navigated to", kind="push")

    def back(self) -> bool:
        """返回上一页"""
        if not self._history:
            logger.debug("[Router] No history to go back")
            return False

        previous_matched = self._history.pop()
        # back 不保存当前到历史；守卫失败时把弹出的历史放回去，避免历史丢失
        if not self._execute_navigation(previous_matched, add_to_history=False, kind="back"):
            self._history.append(previous_matched)
            return False
        logger.debug("[Router] Go back")
        return True

    def replace(self, path: str, query: Optional[Dict[str, str]] = None) -> bool:
        """
        替换当前路由（不添加到历史）

        Args:
            path: 目标路径
            query: 查询参数
        """
        return self._navigate(path, query, add_to_history=False, action="Replaced to", kind="replace")

    def get_current_route(self) -> Optional[RouteRecord]:
        """获取当前路由（最深层匹配）"""
        return self._current_route

    def get_matched_routes(self) -> List[RouteRecord]:
        """获取当前完整的嵌套匹配链（从根到叶）"""
        return self._matched_routes.copy()

    def get_current_component(self) -> Optional[Any]:
        """获取当前路由的组件"""
        if self._current_route and self._current_route.config:
            return self._current_route.config.component
        return None

    def on_navigate(self, callback: Callable[[RouteRecord], None]):
        """
        注册导航回调（支持多个回调）

        Args:
            callback: 导航时调用的回调函数，接收RouteRecord参数
        """
        self._on_navigate_callbacks.append(callback)

    def off_navigate(self, callback: Callable[[RouteRecord], None]):
        """
        移除导航回调

        Args:
            callback: 要移除的回调函数
        """
        if callback in self._on_navigate_callbacks:
            self._on_navigate_callbacks.remove(callback)

    def clear_history(self):
        """清空历史记录"""
        self._history.clear()

    def push_by_name(self, name: str, params: Optional[Dict[str, str]] = None, query: Optional[Dict[str, str]] = None) -> bool:
        """
        通过路由名称导航

        Args:
            name: 路由名称
            params: 路由参数字典
            query: 查询参数字典
        """
        if name not in self._named_routes:
            logger.warning("[Router] Warning: No route named '%s'", name)
            return False

        config = self._named_routes[name]
        path = config.path

        # 替换参数化路由中的参数
        if params:
            for param_name, param_value in params.items():
                placeholder = f":{param_name}"
                if placeholder in path:
                    path = path.replace(placeholder, str(param_value))

        # 构建完整路径
        if query:
            query_string = "&".join([f"{k}={v}" for k, v in query.items()])
            path = f"{path}?{query_string}"

        return self.push(path)

    def can_go_back(self) -> bool:
        """检查是否可以返回"""
        return len(self._history) > 0

    def set_fallback(self, fallback_component: Any):
        """
        设置默认回退组件（404页面）

        Args:
            fallback_component: 当路由未匹配时显示的组件
        """
        self._fallback_component = fallback_component

    def bind_active_key(self, component: Any, attr: str = "active_key"):
        """
        绑定组件属性，使其自动跟随当前路由路径

        路由变化时自动将 component.attr 设置为当前路由路径。
        可用于 Menu、Tabs 等需要与路由同步激活状态的组件。

        用法：
            # Menu 同步（key 应与路由路径一致）
            router.bind_active_key(menu)

            # Tabs 同步
            router.bind_active_key(tabs)

            # 自定义属性名
            router.bind_active_key(breadcrumb, attr='current_path')

        Args:
            component: 目标组件
            attr: 要同步的属性名，默认 'active_key'（Menu 传 'selected_keys'）
        """

        def _sync_active(route_record: RouteRecord):
            if route_record and hasattr(component, attr):
                value = [route_record.path] if attr.endswith("_keys") else route_record.path
                try:
                    setattr(component, attr, value)
                except ValueError:
                    # 路由不在该组件的 key 集合中（如动态子路由）：跳过同步
                    pass

        self.on_navigate(_sync_active)

        # 如果当前已有路由，立即同步
        if self._current_route and hasattr(component, attr):
            value = [self._current_route.path] if attr.endswith("_keys") else self._current_route.path
            setattr(component, attr, value)

    def _match_routes(self, path: str, query: Dict[str, str]) -> List[RouteRecord]:
        """
        匹配路由（支持嵌套），返回从根到叶的匹配链

        Args:
            path: 完整路径，如 '/user/123/profile'
            query: 查询参数

        Returns:
            匹配链列表，如 [UserRecord, ProfileRecord]
        """
        segments = [s for s in path.strip("/").split("/") if s]
        return self._match_segments(segments, list(self._routes.values()), query, path)

    def _match_segments(
        self,
        segments: List[str],
        routes: List[RouteConfig],
        query: Dict[str, str],
        full_path: str,
    ) -> List[RouteRecord]:
        """
        递归匹配路径段

        Args:
            segments: 剩余待匹配的路径段
            routes: 当前层级的路由配置列表
            query: 查询参数
            full_path: 完整原始路径（用于记录）

        Returns:
            从当前层级到最深层的匹配链
        """
        for config in routes:
            # 将路由路径分割为段
            route_segments = [s for s in config.path.strip("/").split("/") if s]

            # 尝试从 segments 开头匹配 route_segments
            result = self._match_segment_list(segments, route_segments)
            if result is None:
                continue

            matched_count, params = result
            remaining = segments[matched_count:]

            record = RouteRecord(
                path=full_path,
                params=params,
                query=query,
                config=config,
            )

            # 如果还有剩余路径段且路由有子路由，继续递归
            if remaining:
                if config.children:
                    child_chain = self._match_segments(
                        remaining,
                        config.children,
                        query,
                        full_path,
                    )
                    if child_chain:
                        record.children = child_chain
                        return [record] + child_chain
                # 剩余路径段无法匹配（无子路由或子路由未匹配），跳过此路由
                continue

            record.children = []
            return [record]

        return []

    def _match_segment_list(
        self,
        path_segments: List[str],
        route_segments: List[str],
    ) -> Optional[tuple]:
        """
        尝试用 route_segments 匹配 path_segments 的开头部分

        Args:
            path_segments: 实际路径段
            route_segments: 路由模式段

        Returns:
            (匹配的段数, 参数字典) 或 None
        """
        if len(route_segments) > len(path_segments):
            return None

        params = {}
        for i, route_seg in enumerate(route_segments):
            path_seg = path_segments[i]
            if route_seg.startswith(":"):
                param_name = route_seg[1:]
                params[param_name] = path_seg
            elif route_seg != path_seg:
                return None

        return (len(route_segments), params)

    def _parse_query_string(self, query_string: str) -> Dict[str, str]:
        """
        解析查询字符串

        Args:
            query_string: 查询字符串，如 'key1=value1&key2=value2'

        Returns:
            查询参数字典
        """
        params: Dict[str, str] = {}
        if not query_string:
            return params

        pairs = query_string.split("&")
        for pair in pairs:
            if "=" in pair:
                key, value = pair.split("=", 1)
                params[key] = value
            else:
                params[pair] = ""

        return params

    def __repr__(self):
        current_path = self._current_route.path if self._current_route else None
        return f"Router(routes={len(self._routes)}, current={current_path})"
