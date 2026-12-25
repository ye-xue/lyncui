"""
路由视图组件 - 用于在窗口中显示当前路由的页面

支持嵌套路由：每个 RouterView 根据在嵌套链中的深度渲染对应层级的匹配路由。
组件无需在构造函数中接收 router 参数，可通过 self.get_router() 按需获取。

``transition=`` 可选页面切换过渡（默认 ``"none"`` 立即替换，零额外开销）：

- ``"fade"``：旧页淡出、新页淡入（叠加绘制，新页在上，同一时长）；
- ``"slide_left"``：前进时旧页向左退场、新页从右侧进入；``router.back()`` 反向；
- ``"slide_right"`` / ``"slide_up"`` / ``"slide_down"``：同方向镜像 / 纵向。

过渡由 ``Presence``（主题时长 / 曲线、收尾回调、动效降级）驱动，默认时长读
``duration_base``。两端共用启动时主题的 ``easing_default``：同一条曲线、同向
进度，旧页已滑出的宽度始终等于新页尚未进入的宽度，避免分别缓动造成叠页 / 空洞。
动画帧只修改绘制期 opacity / 位移并 ``request_repaint()``，绝不
``request_layout()``；滑动裁剪在本视图矩形内，不依赖子页面的 clip；完全在视图
之外的页面不进入绘制。
旧页在退场期间仍挂载、仍绘制，但对鼠标 / 悬停 / 焦点 / 键盘交互不可见
（inert）；页面名下的浮层在退场开始时即撤下，旧页本身在退场收尾后才卸载。
新导航会先立即收尾仍在退场的旧页，再从当前页重新开始过渡。
进入路由的 ``RouteConfig.transition`` /
``add_route(..., transition=...)`` 可覆盖视图级设置；首屏与 ``"initial"``
导航不播。动效档位 ``reduced`` / ``off`` 或时长为 0 时同步落位、不注册帧。
仅子路由切换时父页面实例保持不变，由内层 ``RouterView`` 独立完成过渡。
"""

from typing import Any, Dict, Optional, Tuple, cast

from ..core import Router, RouteRecord
from ..core.logger import logger
from ._presence import Presence
from .core import BoxConstraints, Component
from .enums import RouteTransition
from .motion import animation_manager_of, motion_curve, motion_direction, motion_duration, should_animate
from .overlay._motion import VISIBLE_POSE, OverlayPose

__all__ = ["RouterView"]


class _PageTransitionState:
    """一次页面切换的过渡状态：旧页退场与新页入场共享同一方向 / 姿态。"""

    __slots__ = (
        "old_component",
        "new_component",
        "mode",
        "old_presence",
        "new_presence",
        "started",
        "clip_bounds",
    )

    def __init__(
        self,
        old_component: Optional[Component],
        new_component: Optional[Component],
        mode: RouteTransition,
        old_presence: Optional[Presence],
        new_presence: Optional[Presence],
    ):
        self.old_component = old_component
        self.new_component = new_component
        self.mode = mode
        self.old_presence = old_presence
        self.new_presence = new_presence
        # False = 已创建等待首次 layout 取得两端尺寸；True = Presence 已启动
        self.started = old_presence is not None and new_presence is not None
        # 过渡开始时的裁剪框（RouterView 已分配矩形，局部坐标）。
        # 页面内部重排可能回写 RouterView 的字段；动画期间位移 / 裁剪不能漂移。
        self.clip_bounds: Optional[Tuple[float, float]] = None


_SLIDE_VECTORS: Dict[RouteTransition, Tuple[float, float]] = {
    RouteTransition.SLIDE_LEFT: (-1.0, 0.0),
    RouteTransition.SLIDE_RIGHT: (1.0, 0.0),
    RouteTransition.SLIDE_UP: (0.0, -1.0),
    RouteTransition.SLIDE_DOWN: (0.0, 1.0),
}


def _transition_poses(
    mode: RouteTransition, old_extent: Tuple[float, float], new_extent: Tuple[float, float]
) -> Tuple[OverlayPose, OverlayPose]:
    """(旧页隐藏端姿态, 新页隐藏端姿态)。

    ``fade``：两端共享 ``opacity=0`` 的隐藏端；旧页由 Presence 从全不透明淡出，
    新页从全透明淡入，二者同时起止、叠加绘制（新页在上），旧页并不是静止垫底；
    ``slide_*``：旧页从可见态平移到退出方向，新页从对侧反方向平移到静止，
    两端保持不透明（横向用视图宽、纵向用视图高作为位移距离）；尺寸为 0 时
    退化为纯淡入淡出，避免零位移下页面叠在一起。
    """
    if mode is RouteTransition.FADE:
        gone = OverlayPose(opacity=0.0)
        return gone, gone
    vx, vy = _SLIDE_VECTORS[mode]
    old_w, old_h = old_extent
    new_w, new_h = new_extent
    old_dx = vx * old_w
    old_dy = vy * old_h
    new_dx = -vx * new_w
    new_dy = -vy * new_h
    if (old_dx == 0.0 and old_dy == 0.0) or (new_dx == 0.0 and new_dy == 0.0):
        hidden = OverlayPose(opacity=0.0)
        return hidden, hidden
    old_hidden = OverlayPose(dx=old_dx, dy=old_dy)
    new_hidden = OverlayPose(dx=new_dx, dy=new_dy)
    return old_hidden, new_hidden


class RouterView(Component):
    """
    路由视图组件

    根据当前路由动态渲染对应的页面组件。支持嵌套路由。
    需要配合 Router 使用。Router 通过 Window(router=...) 注册，
    RouterView 自动沿父链获取，无需手动传入。

    声明式用法（自动绑定，无需手动 on_navigate）：
        router = Router(
            routes=[
                {'path': '/', 'component': HomePage},
                {'path': '/about', 'component': AboutPage},
            ],
            initial='/',
        )

        window = Window(
            title="路由示例",
            child=RouterView(),
            router=router,
        )
        window.run()

    命令式用法（手动绑定，向后兼容）：
        router = Router()
        router.add_route('/home', HomePage)

        router_view = RouterView()
        def on_navigate(route_record):
            router_view.update_route(route_record)
        router.on_navigate(on_navigate)

        window = Window(child=router_view, router=router)
        window.run()

    嵌套路由：
        class UserPage(Column):
            def __init__(self, **kwargs):
                self.child_view = RouterView()
                super().__init__(children=[
                    Text(text="用户页"),
                    self.child_view,  # 深度为 1，渲染子路由
                ])
    """

    #: 过渡时长 token（主题 ``duration_base``；reduced/off 由 Presence 同步降级）
    TRANSITION_DURATION = "base"

    _transition: RouteTransition

    @property
    def transition(self) -> RouteTransition:
        """页面切换过渡（``RouteTransition``；默认 ``NONE`` 立即替换）。"""
        return self._transition

    @transition.setter
    def transition(self, value: Any) -> None:
        converted = RouteTransition.NONE if value is None else self.convert_enum(value, RouteTransition)
        if self._transition == converted:
            return
        self._transition = converted
        # 只影响后续切换与新帧的绘制姿态；进行中的切换按原方向播完。
        self.request_repaint()

    def __init__(
        self,
        default_route: Optional[str] = None,
        key=None,
        transition: Any = RouteTransition.NONE,
    ):
        """
        创建路由视图

        Args:
            default_route: 默认路由路径，创建后自动导航到此路径
            key: 组件标识键
            transition: 页面切换过渡。``"none"``（默认）/ ``"fade"`` /
                ``"slide_left"`` / ``"slide_right"`` / ``"slide_up"`` /
                ``"slide_down"``，也接受 ``RouteTransition`` 成员；大小写与
                ``-`` / ``_`` 不敏感。``router.back()`` 时方向性过渡自动反向。
        """
        super().__init__(key=key)
        # setter 依赖字段：super 之后、首次赋值之前初始化
        self._transition = RouteTransition.NONE
        self._router: Optional[Router] = None  # 不再通过构造参数设置，沿父链自动获取
        self._default_route = default_route
        self.current_component: Optional[Component] = None
        self.current_route: Optional[RouteRecord] = None
        self._auto_bound = False  # 是否已自动绑定 router 回调
        # 进行中的页面切换（_PageTransitionState）；静止时为 None
        self._transition_state: Optional["_PageTransitionState"] = None
        self.transition = transition

    def on_mount(self):
        """挂载后尽早绑定 router 导航回调（layout 中保留一次幂等兜底）。"""
        super().on_mount()
        self._auto_bind_router()

    def on_unmount(self):
        """卸载时注销 router 回调并清理未完成的页面过渡。

        基类在调用 on_unmount 前已递归卸载所有页面；这里只丢弃过渡状态、
        停掉动画 controller，并把仍在退场的旧页从子组件列表摘除（幂等）。
        """
        state = self._transition_state
        if state is not None:
            self._transition_state = None
            for presence in (state.old_presence, state.new_presence):
                if presence is not None:
                    presence.dispose()
            old = state.old_component
            if old is not None and old is not self.current_component:
                old._inert = False
                self._remove_page(old)
            self._allows_subtree_culling = True
        if self._auto_bound:
            router = self.get_router()
            if router is not None:
                router.off_navigate(self._on_router_navigate)
            self._auto_bound = False
        super().on_unmount()

    # ---- router 获取 ----

    def get_router(self) -> Optional[Router]:
        """
        获取路由器：沿父链查找 RouterView 或 Window

        查找顺序：
        1. 自身 _router（构造时传入）
        2. 父链中的 RouterView（嵌套路由继承）
        3. 父链中的 Window（从窗口获取，类似 Vue 的 provide/inject）

        Returns:
            Router 实例，如果找不到则返回 None
        """
        if self._router is not None:
            return self._router
        node = self.parent
        while node:
            if isinstance(node, RouterView):
                return node.get_router()
            node_router = getattr(node, "_router", None)
            if node_router is not None:
                return cast(Router, node_router)
            node = node.parent
        return None

    # ---- 深度计算 ----

    def _get_depth(self) -> int:
        """
        计算当前 RouterView 在嵌套链中的深度

        顶层 RouterView 深度为 0，其子组件中的 RouterView 深度为 1，以此类推。

        Returns:
            深度值
        """
        depth = 0
        node = self.parent
        while node:
            if isinstance(node, RouterView):
                depth += 1
            node = node.parent
        return depth

    # ---- 路由记录选择 ----

    def _get_matched_record(self) -> Optional[RouteRecord]:
        """
        获取当前深度对应的匹配路由记录

        Returns:
            匹配的记录，如果当前深度没有匹配项则返回 None
        """
        router = self.get_router()
        if not router:
            return None
        matched = router.get_matched_routes()
        depth = self._get_depth()
        if depth < len(matched):
            return matched[depth]
        return None

    # ---- 子组件 ----

    @property
    def virtual_children(self) -> list:
        """兼容只读查询：返回当前路由页（没有当前页时为空）。

        当前页已同时是真实子组件；生命周期和布局走 ``all_children``，不会
        因本属性再挂载或卸载一次。
        """
        if self.current_component and isinstance(self.current_component, Component):
            return [self.current_component]
        return []

    @property
    def all_children(self) -> list:
        """真实子组件（旧页退场时仍在列表内；不再重复叠加虚拟列表）。

        页面（含退场中的旧页）都通过 ``add_child`` 进入真实子组件列表。
        此出口不再叠加 ``virtual_children``，因此挂载 / 卸载 / 焦点遍历都只
        走一遍；``virtual_children`` 仍为兼容读取方保留。
        """
        return self._children.copy()

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """只命中当前页，并把点逆变换到新页的绘制坐标（旧页 inert 不参与）。

        滑动中的新页只在视图矩形裁剪范围内可见、可点击；命中坐标跟随绘制期
        平移反向还原，避免视觉位置与热区错位（AGENTS §18）。
        """
        if not self.visible or self._inert or not self.contains_point(x, y):
            return None
        state = self._transition_state
        if state is not None and state.started and state.new_presence is not None and state.new_presence.pose.opacity <= 0.0:
            return None
        pose_x, pose_y = self._visual_paint_offset()
        local_x = x - pose_x
        local_y = y - pose_y
        current = self.current_component
        if current is None or not isinstance(current, Component) or current._inert:
            return None
        result = current.find_component_at(local_x - current.offset_x, local_y - current.offset_y)
        if result is not None:
            return result
        if 0.0 <= local_x <= current.width and 0.0 <= local_y <= current.height:
            return self
        return None

    def _visual_paint_offset(self) -> Tuple[float, float]:
        """当前新页的绘制期平移（供命中与事件局部坐标还原）。"""
        state = self._transition_state
        if state is not None and state.started and state.new_presence is not None:
            pose = state.new_presence.pose
            return (pose.dx, pose.dy)
        return (0.0, 0.0)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """过渡时返回两端姿态的保守并集（覆盖绘制期平移；裁外部分不参与绘制）。"""
        state = self._transition_state
        if state is not None and state.started and state.old_presence is not None and state.new_presence is not None:
            clip_w, clip_h = state.clip_bounds if state.clip_bounds is not None else (self.width, self.height)
            boxes = []
            for page, pose in (
                (state.old_component, state.old_presence.pose),
                (state.new_component, state.new_presence.pose),
            ):
                if page is None or pose.opacity <= 0.0:
                    continue
                # 与渲染同源：两端按视图矩形定位并在该矩形裁剪，与子页自报尺寸无关。
                # 只保留裁剪框以内的覆盖，避免滑动首尾让脏区扩成视图宽的倍数。
                left = max(0.0, pose.dx)
                top = max(0.0, pose.dy)
                right = min(clip_w, pose.dx + clip_w)
                bottom = min(clip_h, pose.dy + clip_h)
                if right > left and bottom > top:
                    boxes.append((left, top, right - left, bottom - top))
            if boxes:
                min_x = min(box[0] for box in boxes)
                min_y = min(box[1] for box in boxes)
                max_x = max(box[0] + box[2] for box in boxes)
                max_y = max(box[1] + box[3] for box in boxes)
                return (min_x, min_y, max_x - min_x, max_y - min_y)
        return (0.0, 0.0, self.width, self.height)

    # ---- 导航更新 ----

    def update_route(self, route_record: Optional[RouteRecord] = None):
        """
        接收导航通知，根据深度选择对应的匹配记录来更新内部组件

        Args:
            route_record: 导航回调传入的记录（保留参数兼容性；实际使用 _get_matched_record）
        """
        self._sync_record()
        self.request_layout()

    # ---- 焦点处理（F-INFRA-11） ----
    #
    # 路由切换会卸载旧页面：历史实现只在卸载链路里被动清空焦点（``_detach_from_window``），
    # 键盘用户随之失去焦点。这里在替换前后主动处理：
    # - 切换前焦点在旧页面内 → 先清空（不依赖卸载副作用）；
    # - 新页面挂载后 → 把焦点移到新页面第一个可聚焦组件（树序 = Tab 序）；
    # - 新页面无可聚焦件 / 切换前焦点不在旧页面内 → 保持既有行为不变。

    def _focus_manager(self):
        """当前窗口的 ``FocusManager``（未挂载 / 无窗口时 None）。"""
        window = self.get_root_window()
        return getattr(window, "focus_manager", None) if window is not None else None

    @staticmethod
    def _is_in_subtree(component, root) -> bool:
        """``component`` 是否位于 ``root`` 子树内（沿逻辑父链，含浮层声明归属）。"""
        if component is None or root is None:
            return False
        node = component
        while node is not None:
            if node is root:
                return True
            node = getattr(node, "logical_parent", None)
        return False

    def _focus_is_inside(self, root) -> bool:
        """当前焦点是否位于 ``root`` 子树内。"""
        manager = self._focus_manager()
        if manager is None or root is None:
            return False
        return self._is_in_subtree(manager.get_focused(), root)

    def _release_focus_from(self, root) -> bool:
        """焦点在 ``root`` 子树内时主动清空；返回是否发生了清空。"""
        if not self._focus_is_inside(root):
            return False
        manager = self._focus_manager()
        if manager is not None:
            manager.clear_focus()
        return True

    def _focus_first_in(self, root) -> bool:
        """把焦点移到 ``root`` 子树内第一个可聚焦组件（无候选时保持清空）。"""
        manager = self._focus_manager()
        if manager is None or root is None:
            return False
        for component in manager.focus_order():
            if not self._is_in_subtree(component, root):
                continue
            manager.request_focus(component)
            if manager.get_focused() is component:
                return True
        return False

    def _sync_record(self) -> bool:
        """
        同步当前深度对应的匹配记录。如果已变化，重建内部组件。

        供顶层 RouterView 的 update_route 和嵌套 RouterView 的 layout 使用。
        嵌套 RouterView 不直接接收 update_route 调用，而是通过 layout 惰性同步。
        """
        record = self._get_matched_record()

        if record is None:
            if self.current_component is not None:
                self._clear_component_internal()
                return True
            return False

        # 基于内容比较：路径、参数、查询、组件类都相同时跳过重建
        if self.current_route is not None and self._is_same_route(self.current_route, record):
            return False

        # 嵌套路由只切换子级：父记录的路由组件类 / 父级参数 / 查询未变时复用父页面
        # 实例，让变更只发生在实际承载子页的内层 RouterView（独立过渡，不重播父页）。
        if self.current_route is not None and self._same_parent_shell(self.current_route, record):
            self.current_route = record
            return False

        self.current_route = record
        self._rebuild_component_internal(record)
        return True

    @staticmethod
    def _same_parent_shell(old_record: RouteRecord, new_record: RouteRecord) -> bool:
        """两个匹配记录是否表示同一个父级路由外壳（仅完整路径 / 子链不同）。"""
        if old_record.path == new_record.path:
            return False
        if old_record.params != new_record.params or old_record.query != new_record.query:
            return False
        old_config = old_record.config
        new_config = new_record.config
        if old_config is None or new_config is None:
            return False
        return old_config is new_config

    @staticmethod
    def _is_same_route(old_record: RouteRecord, new_record: RouteRecord) -> bool:
        """比较两个路由记录是否相同（路径、参数、查询、组件类）"""
        if old_record.path != new_record.path:
            return False
        if old_record.params != new_record.params:
            return False
        if old_record.query != new_record.query:
            return False
        old_comp = old_record.config.component if old_record.config else None
        new_comp = new_record.config.component if new_record.config else None
        if old_comp is not new_comp:
            return False
        return True

    def _clear_component_internal(self):
        """清除当前组件（内部方法，不触发 request_layout）"""
        self._settle_transition()
        old = self.current_component
        # 焦点主动处理（F-INFRA-11）：焦点在旧页面内时先清空，不依赖卸载副作用。
        self._release_focus_from(old)
        self.current_component = None
        self.current_route = None
        if old is not None and isinstance(old, Component):
            if old in self._children:
                # remove_child 负责 unmount + 清 parent；绕过树直接 unmount
                # 会留下 parent 悬挂的孤儿组件。
                self.remove_child(old)
            elif getattr(old, "_is_mounted", False):
                old.unmount()

    def _remove_page(self, page: Component) -> None:
        """从真实子组件列表摘除页面（可能已由上层卸载，保持幂等）。"""
        if page in self._children:
            self.remove_child(page)
        elif getattr(page, "_is_mounted", False):
            page.unmount()

    def _settle_transition(self) -> None:
        """立即结束进行中的过渡：停控制器、丢弃回调、回到静止的新页并移除旧页。"""
        state = self._transition_state
        if state is None:
            return
        self._transition_state = None
        for presence in (state.old_presence, state.new_presence):
            if presence is not None:
                presence.dispose()
        old = state.old_component
        if old is not None and old is not self.current_component:
            old._inert = False
            self._remove_page(old)
        # 旧页 on_unmount 可能触发另一次导航：此时新过渡已经接管脏归因开关。
        if self._transition_state is None:
            self._allows_subtree_culling = True
        self.request_repaint()

    def _on_route_leave_done(self, state: "_PageTransitionState") -> None:
        """Presence 退场收尾：只清理本次过渡的旧页，陈旧回调直接忽略。"""
        if self._transition_state is not state:
            return
        self._transition_state = None
        for presence in (state.old_presence, state.new_presence):
            if presence is not None:
                presence.dispose()
        old = state.old_component
        if old is not None and old is not self.current_component:
            old._inert = False
            self._remove_page(old)
        if self._transition_state is None:
            self._allows_subtree_culling = True
        self.request_repaint()

    def _resolve_transition(self, record: RouteRecord) -> RouteTransition:
        """进入路由的过渡：路由级配置优先，非法配置降级到视图级并记录告警。"""
        config = record.config
        raw = config.transition if config is not None else None
        if raw is None:
            return self._transition
        try:
            return self.convert_enum(raw, RouteTransition)
        except ValueError:
            logger.warning(
                "[RouterView] Route %s has invalid transition %r; fallback to %r",
                record.path,
                raw,
                self._transition.value,
            )
            return self._transition

    def _can_animate_page(self, old: Optional[Component], new: Optional[Component], mode: RouteTransition) -> bool:
        """过渡启动前置条件：内容替换 + 完整动效环境（降级一律同步替换）。"""
        if mode is RouteTransition.NONE:
            return False
        if not isinstance(old, Component) or not isinstance(new, Component) or old is new:
            return False
        if not self._is_mounted or not old._is_mounted or not should_animate():
            return False
        if animation_manager_of(self) is None:
            return False
        return motion_duration(self.TRANSITION_DURATION) > 0.0

    def _dispose_leaving_overlays(self, old: Component) -> None:
        """页面退场开始即撤下其名下浮层，避免旧页仍挂载时浮层越过新页拦截输入。"""
        window = self.get_root_window()
        if window is None:
            return
        from .overlay.host import OverlayHost
        from .overlay.overlay import Overlay

        hosts = []
        nearest = OverlayHost.of(old)
        if nearest is not None:
            hosts.append(nearest)
        root_host = getattr(window, "overlay_host", None)
        if root_host is not None and root_host not in hosts:
            hosts.append(root_host)
        # 声明式 ``Overlay`` 以包装器为 owner（logical_parent 挂在页面上）；
        # 页面仍在退场时先把它们的子浮层从宿主摘除，但不卸载包装器本身，
        # 使其随页面一起在退场收尾时正常 unmount，且不进入终态（可重新挂载）。
        self._detach_declared_overlays(old)
        for host in hosts:
            host.dispose_owned_by(old)
        for descendant in self._subtree(old):
            if descendant is old or isinstance(descendant, Overlay):
                continue
            descendant_host = OverlayHost.of(descendant)
            if descendant_host is not None and descendant_host not in hosts:
                hosts.append(descendant_host)
            for candidate in list(hosts):
                candidate.dispose_owned_by(descendant)

    @staticmethod
    def _subtree(root: Component):
        """root 及其后代（含 virtual_children，防嵌套视图 / 浮层包装器漏项）。"""
        yield root
        for child in list(root.all_children):
            yield from RouterView._subtree(child)

    def _detach_declared_overlays(self, root: Component) -> None:
        """深度优先摘除 ``root`` 子树中已采用的声明式 ``Overlay`` 子浮层。"""
        from .overlay.overlay import Overlay

        overlay_type = Overlay
        for node in self._subtree(root):
            if not isinstance(node, overlay_type) or not node._adopted:
                continue
            overlay_child = node._overlay_child
            host = node._host()
            if overlay_child is not None and host is not None and host.is_overlay_component(overlay_child):
                # 仅摘出并隐藏，保留层内实例供退场页 unmount 时统一清理；
                # 不提前置为终态，页面重建 / 复挂载时仍可正常使用声明式浮层。
                host.release(overlay_child)
            node._adopted = False

    def _refresh_window_interaction(self) -> None:
        """让窗口校正焦点 / 鼠标捕获 / 按键按下目标 / 悬停路径（旧页刚变为 inert）。"""
        window = self.get_root_window()
        refresh = getattr(window, "refresh_interaction", None) if window is not None else None
        if callable(refresh):
            refresh()

    def _suspend_tree_transitions(self, root: Component) -> None:
        """父页面整体离开时立即结束其后代视图的过渡，避免旧子树退场期间继续动画。"""
        for node in self._subtree(root):
            if node is not self and isinstance(node, RouterView):
                node._settle_transition()
                node._allows_subtree_culling = True

    def _rebuild_component_internal(self, record: RouteRecord) -> bool:
        """按匹配记录替换页面（内部方法，不触发 request_layout）。

        ``NONE`` / 动效降级：保持历史行为，旧页立即卸载后再挂载新页。
        可播放的过渡：旧页保持挂载并置为 inert，新页作为最后一个真实子组件挂载；
        两端 ``Presence`` 延迟到下一次 layout 得到尺寸后启动（只此一次布局）。
        """
        self._settle_transition()
        old_component = self.current_component
        # 切换前先记录焦点是否落在被替换的旧页面内，并主动清空（F-INFRA-11）。
        focus_was_inside = self._release_focus_from(old_component)
        mode = self._resolve_transition(record)

        component_class = record.config.component if record.config else None
        if component_class:
            merged_params, merged_query = self._get_merged_params()
            # builder 语义：在组件 context 作用域内构建，路由页内的
            # use_context 才能读到上层 Provider（P1 / §23）。
            self.current_component = self._run_builder(
                lambda: self._create_component(
                    component_class, record, merged_params, merged_query
                )
            )
        else:
            self.current_component = None

        new_component = self.current_component
        animated = self._can_animate_page(old_component, new_component, mode)
        if animated:
            assert isinstance(old_component, Component) and isinstance(new_component, Component)
            router = self.get_router()
            action = router.last_action if router is not None else ""
            mode = RouteTransition(motion_direction(mode.value, action))
            state = _PageTransitionState(old_component, new_component, mode, None, None)
            # 先建立过渡态，再改变交互与挂载：旧页的 LEAVE 回调里可以安全导航。
            self._transition_state = state
            self._allows_subtree_culling = False
            self._suspend_tree_transitions(old_component)
            old_component._inert = True
            if new_component not in self._children:
                self.add_child(new_component)
            self._dispose_leaving_overlays(old_component)
            self._refresh_window_interaction()
        else:
            # 立即替换：旧组件走组件树卸载（unmount + 解除 parent），再连接新组件。
            if (
                old_component is not None
                and isinstance(old_component, Component)
                and old_component is not new_component
            ):
                self._remove_page(old_component)
            # add_child 负责挂载并在生效 context 作用域内执行 mount。
            if isinstance(new_component, Component) and new_component not in self._children:
                self.add_child(new_component)

        # 焦点恢复（F-INFRA-11）：切换前焦点在旧页面内 → 新页面挂载后移到第一个
        # 可聚焦组件；新页面无可聚焦件则保持清空。无焦点 / 焦点在页面外不改变行为。
        if focus_was_inside and self.current_component is new_component:
            self._focus_first_in(new_component)
        return True

    def _begin_transition(self, state: "_PageTransitionState") -> None:
        """layout 取得两端尺寸后启动 Presences（启动后逐帧只请求重绘）。"""
        if state is not self._transition_state or state.started:
            return
        old = state.old_component
        new = state.new_component
        if old is None or new is None:
            self._settle_transition()
            return
        # 两端统一用 RouterView 本帧分配到的布局矩形。子页的自定义 layout 可能
        # 只上报 preferred 尺寸，不应反过来决定剪切口的宽度 / 位移距离。
        extent = state.clip_bounds if state.clip_bounds is not None else (self.width, self.height)
        old_hidden, new_hidden = _transition_poses(state.mode, extent, extent)
        # 对齐 Flutter 的 DualTransitionBuilder：两个子页只是同一条主进度的不同表现，
        # 不各自套一套 enter / leave 缓动。两端同帧启动、同时长，同一条进度曲线使
        # 滑动接缝严格相邻（等宽时无重叠 / 缝隙），也让淡出与淡入互补。
        # 曲线只在启动期解析；过渡中切换主题不会把两端换到不同的曲线上。
        curve = motion_curve("default")
        old_presence = Presence(
            self,
            hidden=old_hidden,
            duration=self.TRANSITION_DURATION,
            leave_curve=curve,
            initial_present=True,
        )
        new_presence = Presence(
            self,
            hidden=new_hidden,
            duration=self.TRANSITION_DURATION,
            enter_curve=curve,
            initial_present=False,
        )
        state.old_presence = old_presence
        state.new_presence = new_presence
        state.started = True
        new_presence.show()
        # 时长 0 / 动效关闭等同步降级会在此回调里完成收尾（state 已安装，安全）。
        old_presence.hide(lambda: self._on_route_leave_done(state))

    def _get_merged_params(self):
        """
        合并匹配链中所有路由记录的参数

        子路由组件需要访问父路由的参数（如 /user/:id 中的 id），
        类似 Vue Router 的 $route.params 行为。

        Returns:
            (merged_params, merged_query) 元组
        """
        merged_params: Dict[str, Any] = {}
        merged_query: Dict[str, Any] = {}
        router = self.get_router()
        if router:
            for matched_record in router.get_matched_routes():
                merged_params.update(matched_record.params)
                merged_query.update(matched_record.query)
        return merged_params, merged_query

    def _create_component(
        self, component_class, record: RouteRecord, merged_params: Optional[dict] = None, merged_query: Optional[dict] = None
    ):
        """创建组件实例"""
        router = self.get_router()

        # 函数 / 工厂
        if callable(component_class) and not isinstance(component_class, type):
            try:
                import inspect

                sig = inspect.signature(component_class)
                params_dict: Dict[str, Any] = {**record.params, **record.query}
                if merged_params:
                    for k, v in merged_params.items():
                        if k in sig.parameters and k not in params_dict:
                            params_dict[k] = v
                if merged_query:
                    for k, v in merged_query.items():
                        if k in sig.parameters and k not in params_dict:
                            params_dict[k] = v
                # 注入 router 参数
                if router and "router" in sig.parameters and "router" not in params_dict:
                    params_dict["router"] = router
                return component_class(**params_dict)
            except TypeError:
                try:
                    return component_class()
                except TypeError:
                    return None

        # 类
        if isinstance(component_class, type):
            import inspect

            try:
                sig = inspect.signature(component_class.__init__)  # type: ignore[misc]
                params_dict = {}

                for param_name, param_value in record.params.items():
                    if param_name in sig.parameters:
                        params_dict[param_name] = param_value

                for param_name, param_value in record.query.items():
                    if param_name in sig.parameters:
                        params_dict[param_name] = param_value

                if merged_params:
                    for param_name, param_value in merged_params.items():
                        if param_name in sig.parameters and param_name not in params_dict:
                            params_dict[param_name] = param_value

                if merged_query:
                    for param_name, param_value in merged_query.items():
                        if param_name in sig.parameters and param_name not in params_dict:
                            params_dict[param_name] = param_value

                # 注入 router 参数
                if router and "router" in sig.parameters and "router" not in params_dict:
                    params_dict["router"] = router

                return component_class(**params_dict)
            except Exception:
                logger.warning("[RouterView] 使用参数创建组件 %s 失败，尝试无参构造", component_class, exc_info=True)
                try:
                    return component_class()
                except Exception:
                    logger.error("[RouterView] 无参创建组件 %s 失败", component_class, exc_info=True)
                    return None

        # 已是实例
        return component_class

    # ---- 事件注册 ----

    def _auto_bind_router(self):
        """
        自动绑定 router 的 on_navigate 回调（每个视图只绑定一次）

        绑定后，router 导航时会自动调用 update_route，
        无需用户手动注册 router.on_navigate(callback)。
        嵌套视图也直接订阅，只切换自己的子页时无需等外层重新布局。
        """
        if self._auto_bound:
            return
        router = self.get_router()
        if not router:
            return
        router.on_navigate(self._on_router_navigate)
        self._auto_bound = True

    def _on_router_navigate(self, route_record: RouteRecord):
        """router on_navigate 回调：只有本层承接的记录发生变化才请求一次布局。"""
        # router 正在派发回调快照时，另一视图的回收可能已卸载本视图。
        if not self._is_mounted:
            return
        # 外层整页正在退场时，其旧子树（含本视图）不再响应导航；新外壳中的
        # 嵌套视图是全新实例，由自己的回调同步即可。
        ancestor = self.parent
        while ancestor is not None:
            if getattr(ancestor, "_inert", False):
                return
            ancestor = getattr(ancestor, "parent", None)
        if self._sync_record():
            self.request_layout()

    # ---- 布局 ----

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """布局当前路由组件"""
        # 自动绑定 router 回调（首次 layout 时执行）
        self._auto_bind_router()

        # 初始导航：优先使用 Router.initial，其次使用 default_route
        if self.current_route is None:
            router = self.get_router()
            if router:
                initial_path = None
                if router._initial and not router._initial_navigated:
                    initial_path = router._initial
                    router._initial_navigated = True
                elif self._default_route:
                    initial_path = self._default_route
                    self._default_route = None

                if initial_path:
                    # 直接执行导航，push 会触发 on_navigate 回调，
                    # 回调中 _sync_record 会设置 current_route，
                    # 然后本函数继续执行正常的布局逻辑
                    router.push(initial_path)

        self._sync_record()

        state = self._transition_state
        if state is not None and not state.started and state.new_component is self.current_component:
            # 两端都在过渡中：先量好新页尺寸再启动动画，旧页保留上一帧布局结果，
            # 本帧不重复测量／不重排旧页。
            if state.new_component is not None:
                new_w, new_h = state.new_component.layout(constraints)
                state.new_component.set_bounds_internal(0, 0, new_w, new_h)
                self.width, self.height = constraints.constrain(new_w, new_h)
                state.clip_bounds = (self.width, self.height)
            self._begin_transition(state)
            return (self.width, self.height)

        # 过渡中新旧页都使用视图的布局矩形；静止后只保留唯一当前页。

        child: Optional[Component] = None
        if isinstance(self.current_component, Component):
            child = self.current_component

        if child is not None:
            child_w, child_h = child.layout(constraints)
            child.set_bounds_internal(0, 0, child_w, child_h)
            self.width, self.height = constraints.constrain(child_w, child_h)
        else:
            self.width, self.height = constraints.constrain(0, 0)

        return (self.width, self.height)

    # ---- 渲染 ----

    def render(self, context):
        """渲染当前路由；过渡期间在视图矩形内叠加旧页与当前页的绘制期姿态。"""
        state = self._transition_state
        if state is not None and state.started and state.old_presence is not None:
            old = state.old_component
            new = state.new_component
            old_pose = state.old_presence.pose
            new_pose = state.new_presence.pose if state.new_presence is not None else VISIBLE_POSE
            if old is None or new is None:
                self._settle_transition()
            else:
                clip = state.clip_bounds if state.clip_bounds is not None else (self.width, self.height)
                context.save_clip()
                context.clip_rect(0.0, 0.0, clip[0], clip[1])
                try:
                    self._paint_page(context, old, old_pose)
                    self._paint_page(context, new, new_pose)
                finally:
                    context.restore_clip()
                return
        if isinstance(self.current_component, Component):
            self.current_component.paint(context)

    def _paint_page(self, context, page: Component, pose: OverlayPose) -> None:
        """在 RouterView 局部坐标中绘制单页（绘制期 opacity / 平移，不改布局）。"""
        if pose.opacity <= 0.0:
            return
        # 页面与视图矩形的交集为空：只跳过绘制，不卸载页面、不缩小 paint_bounds，
        # 也不改变命中 / 生命周期。滑动起点的新页、终点已移出视口的旧页均属此类。
        # 两页均按过渡开始时的 RouterView 矩形定位 / 裁剪，不读取子页或视图当前
        # width/height，避免把已进入的窄页误剔除，或把画外的新页仍送去绘制。
        state = self._transition_state
        clip_w, clip_h = state.clip_bounds if state is not None and state.clip_bounds is not None else (self.width, self.height)
        if (
            pose.dx >= clip_w
            or pose.dy >= clip_h
            or pose.dx + clip_w <= 0.0
            or pose.dy + clip_h <= 0.0
        ):
            return
        owned_state = False
        if pose.opacity < 1.0:
            context.save()
            owned_state = True
            context.set_opacity(pose.opacity)
        if pose.dx != 0.0 or pose.dy != 0.0:
            if not owned_state:
                context.save()
                owned_state = True
            context.translate(pose.dx, pose.dy)
        try:
            page.paint(context)
        finally:
            if owned_state:
                context.restore()

    # ---- 尺寸 ----

    def get_preferred_size(self):
        """获取首选大小（无路由组件时返回 (0, 0) 表示自适应，由父约束决定）"""
        if self.current_component and isinstance(self.current_component, Component):
            return self.current_component.get_preferred_size()
        return (0, 0)
