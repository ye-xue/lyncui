"""浮层组件基类（浮层包内定义，A8）

统一 Modal/Dialog/Drawer/Message/Notification/Fullscreen 等浮层组件的共性：

1. **惰性采用**：通过 ``default_layer`` / ``layer=`` 声明放置层，首次 ``show()``
   时才 adopt 到最近 ``OverlayHost``（O1.3）；mount 不建层、不注册。
2. **show/hide 语义**：基于基类 ``visible`` 属性，只提供 ``show()`` / ``hide()``
   标准方法、声明式 ``open`` 开关与 ``_on_show``/``_on_hide`` 扩展钩子；
   ``show()`` 即置顶（条目移到全局栈顶）；出层（release）由
   ``OverlayHandle.close()`` / 宿主负责，组件层不提供 ``close()``。
3. **visible 代理**：直接复用 ``Component.visible``（``_visible`` + ``request_layout``）。
   子类如需代理到内部子组件状态（如 Dialog → Modal），重写 ``visible`` getter/setter。

设计动机：
- 消除各浮层组件中重复的 on_mount/on_unmount 注册逻辑
- 统一 visible 代理模式，避免 §13 文档中 ``hasattr``/``_root_window`` 防御式检查
  （``request_layout``/``request_repaint`` 已有 ``_is_mounted`` 守卫）
- 为 Message/Notification 等服务视图提供惰性 adopt 与显隐语义

子类配置：
- ``default_layer`` / ``layer=``: 放置的命名层；None 表示内联渲染（如 Drawer）

子类扩展：
- ``_on_show()``: 显示时调用（如触发 on_open 回调）
- ``_on_hide()``: 隐藏时调用（如触发 on_close 回调）

子类可重写：
- ``visible`` getter/setter：代理到内部子组件状态（如内部动画面板）
- ``show()`` / ``hide()``：自定义显示/隐藏逻辑
- ``_set_overlay_visible()``：浮层宿主驱动显隐时的唯一入口，默认转调
  ``show()`` / ``hide()``

条目型视图（Message / Notification）的 ``show()`` / ``hide()`` 仍是视图
显隐语义；消息条目由 ``append_item`` / ``add_item`` 管理（不做重定义）。

依赖约束（A8）：本模块只允许依赖 ``core.*`` / ``ui.core`` / ``ui.attributes`` /
``ui.overlay.placement``，**不得导入 ``ui.feedback``**。
"""

from typing import TYPE_CHECKING, Optional, Tuple

from ...core.animation import (
    AnimationController,
    Curve,
    CurvedAnimation,
    Curves,
    Tween,
)
from ...theme import theme_manager
from ..core import Component
from ..motion import motion_duration, should_animate
from .placement import OverlayPlacement

if TYPE_CHECKING:
    from ..window import Window

# 命令式浮层服务（window.dialog / window.modal 等）关闭后的延迟销毁间隔（毫秒）：
# = 退出动画时长（``slow`` 档）+ 帧缓冲，避免卸载截断退出动画。
# 帧缓冲固定 50ms；动画时长在**启动期**经 ``command_destroy_delay_ms()`` 按当前
# 动效档位动态换算（主题时长 token / reduced·off 档位即时生效），不在导入期冻结。
# ``COMMAND_DESTROY_DELAY_MS`` 仅表示默认主题 + full 档位下的基线值（0.3s + 50ms），
# 供文档与既有调用方引用；实际调度以 ``command_destroy_delay_ms()`` 为准。
COMMAND_DESTROY_BUFFER_MS = 50
COMMAND_DESTROY_DELAY_MS = 350


def command_destroy_delay_ms() -> int:
    """命令式浮层延迟销毁间隔（毫秒）：slow 档退场动画时长 + 帧缓冲。

    ``reduced`` / ``off`` 档位退场同步落终值，只保留帧缓冲；在
    ``schedule_overlay_destroy`` 启动定时器时动态解析（F-INFRA-07）。
    """
    return int(motion_duration("slow") * 1000) + COMMAND_DESTROY_BUFFER_MS


def destroy_component_from_window(component: Component) -> None:
    """从所属窗口卸载并销毁命令式浮层组件（幂等）。

    浮层条目（含已 release 但仍保留层内实例的组件）走宿主 ``dispose``：
    摘层并卸载；普通内容控制器（如命令式 Dialog）走 ``remove_child``。

    安全性：仅在组件处于"用户主动隐藏"状态（``_visible=False``，不含
    淡出动画期间的 visible 代理 True）时执行；延迟销毁期间被重新 show()
    的组件（``_visible=True``）会被跳过。
    """
    if getattr(component, "_visible", False):
        return
    win = component.get_root_window()
    if win is None:
        parent = component.parent
        win = parent if getattr(parent, "_is_window", False) else None
    if win is None:
        return
    host = getattr(win, "overlay_host", None)
    adopted = host is not None and host.is_overlay_component(component)
    if host is not None and adopted:
        host.dispose(component)
    else:
        win.remove_child(component)


def schedule_overlay_destroy(window: "Window", component: Component) -> None:
    """延迟销毁命令式浮层组件：等淡出动画结束后从窗口卸载。

    回调经 ``timer_manager`` → ``event_loop.post_event`` 投递主线程执行
    （线程安全，见 OverlayHost 线程模型）。无 timer_manager 的环境
    立即同步销毁。
    """
    timer_manager = getattr(window, "timer_manager", None)
    if timer_manager is not None:
        timer_manager.set_timer(
            lambda: destroy_component_from_window(component), command_destroy_delay_ms()
        )
    else:
        destroy_component_from_window(component)


class OverlayComponent(Component):
    """浮层组件基类（显隐语义 + 默认层，不含排序/布局/命中）

    参考 Flutter Overlay + OverlayEntry 模式，统一浮层组件的生命周期管理。
    放置层由 ``default_layer`` / 显式 ``layer=`` 声明，首次 ``show()`` 惰性 adopt；
    不重写 ``visible`` property，直接复用 ``Component.visible``。
    """

    def _on_layer_changed(self) -> None:
        """放置层变化：已采用的浮层换层 / 显式内联时释放层条目。"""
        if not getattr(self, "_is_mounted", False):
            return
        from .host import OverlayHost

        host = OverlayHost.of(self)
        if host is None:
            return
        layer = self.effective_layer
        if layer is None:
            # 已采用的条目切回内联：出层并挂回声明父，否则组件留在层内被隐藏，
            # 既不可见也不参与布局，之后 show() 只切 visible 变成不可渲染幽灵（P2）。
            # 声明父必须在 dispose 前取出：出层会清空 logical_parent。
            declarer = getattr(self, "_logical_parent", None)
            host.dispose(self, terminal=False)
            if declarer is not None and self.parent is not declarer:
                declarer.add_child(self)
        elif host.is_overlay_component(self) or self.visible:
            host.adopt(self, layer=layer, show=self.visible)

    # 锚定放置描述（None = 非锚定，保持 (0, 0) loose 语义）。子类可在构造器中
    # 赋值（如 ``self.overlay_placement = OverlayPlacement(anchor=...)``）。
    overlay_placement: Optional[OverlayPlacement] = None
    # 点击面板外是否关闭（由宿主在 MOUSE_DOWN 目标解析前处理）
    overlay_dismiss_on_outside_click: bool = False
    # 外点关闭后是否消费事件（False = 同一击继续传给下层，Flutter consumeOutsideTap=false）
    overlay_consume_outside_press: bool = False

    def on_mount(self):
        super().on_mount()
        # 惰性采用（O1.3）：不可见（声明但未 show）的浮层不建层；
        # 默认可见的容器型浮层（Message / Notification 等）在挂载时即采用，
        # 保持 0.7 的"随树可见"语义（服务化在 O3.2 接管）。
        if self.effective_layer is not None and self.visible:
            self._ensure_adopted()

    def on_unmount(self):
        super().on_unmount()

    def _ensure_adopted(self):
        """确保已采用到最近的 ``OverlayHost``（惰性 adopt 的唯一入口）。

        - ``effective_layer is None``：本类组件不参与浮层层（内联渲染）；
        - 未找到宿主时抛明确错误，提示把 ``OverlayHost`` 放进窗口；
        - 幂等：已采用时只返回宿主，不重复建层。
        """
        layer = self.effective_layer
        if layer is None:
            return None
        from .host import OverlayHost

        host = OverlayHost.of(self)
        if host is None:
            # 宿主父链优先于全局当前窗口：采用过程中组件已挂在某个宿主的层内，
            # 多窗口场景下必须归到实际所在窗口（否则会产生幽灵条目）。
            host = self._host_from_parent_chain()
        if host is None:
            # 组件尚未挂载（命令式 Dialog(...).show() 的兼容路径）时，
            # 树中没有归属可解析；回退到 active window（最近焦点窗口）。
            # 多窗口下这是显式的应用级目标，不是「最后创建窗口」全局。
            root = self.get_root_window()
            if root is None:
                from ...core.app_context import get_active_window

                root = get_active_window()
            host = getattr(root, "overlay_host", None)
        if host is None:
            # 未挂载的组件（单元测试 / 预挂载 show）没有宿主可归：只切可见性。
            # 已挂载却找不到宿主属于配置错误（窗口没有 OverlayHost）。
            if getattr(self, "_is_mounted", False):
                raise RuntimeError(
                    "浮层需要窗口的浮层容器：普通 Window 已自带，"
                    "自定义根组件时需自行放入 OverlayHost"
                )
            return None
        if host.layer_for(self) is None or not host.contains(self):
            # show=False：可见性由调用方（show()）驱动，避免 _apply_visibility 重入
            host.adopt(
                self,
                layer=layer,
                placement=self.overlay_placement,
                dismiss_on_outside_click=self.overlay_dismiss_on_outside_click,
                consume_outside_press=self.overlay_consume_outside_press,
                show=False,
            )
        return host

    def _host_from_parent_chain(self):
        """沿宿主父链找最近的 ``OverlayHost``（组件已挂入层内时使用）。"""
        from .host import OverlayHost

        node = getattr(self, "parent", None)
        while node is not None:
            if isinstance(node, OverlayHost):
                return node
            node = getattr(node, "parent", None)
        return None

    def show(self):
        """显示浮层（惰性采用：首次 show 时才建层；显示即置顶）。

        幂等：已显示时调用无效果。
        触发 ``_on_show`` 钩子（子类可重写以触发 on_open 等回调）。
        """
        if self.visible:
            return
        host = self._ensure_adopted()
        if host is not None:
            host.move_to_front(self)
        self.visible = True
        self._on_show()
        self._refresh_window_interaction()

    def hide(self):
        """隐藏浮层。

        幂等：已隐藏时调用无效果。
        触发 ``_on_hide`` 钩子（子类可重写以触发 on_close 等回调）。
        """
        if not self.visible:
            return
        self.visible = False
        self._on_hide()
        self._refresh_window_interaction()

    def _refresh_window_interaction(self):
        """可见性变化后校正焦点/鼠标捕获/悬停（barrier 生效或解除）。"""
        window = self.get_root_window()
        refresh = getattr(window, "refresh_overlay_interaction", None)
        if refresh is not None:
            refresh()

    def _set_overlay_visible(self, visible: bool) -> None:
        """浮层宿主驱动的可见性切换（唯一入口）。

        默认复用 ``show()`` / ``hide()`` 语义（含 ``_on_show`` / ``_on_hide``
        钩子与子类动画）。
        """
        if visible:
            self.show()
        else:
            self.hide()

    @property
    def open(self) -> bool:
        """声明式开关（``open=signal``）：True 显示、False 隐藏。"""
        return self.visible

    @open.setter
    def open(self, value: bool):
        if not getattr(self, "_is_mounted", False):
            # init 期（kwargs 绑定首次求值）：只记录可见性；挂载时惰性 adopt
            self._visible = bool(value)
            return
        if bool(value):
            self.show()
        else:
            self.hide()

    def _on_show(self):
        """子类扩展钩子：显示时调用（默认空实现）。"""
        pass

    def _on_animation_settled(self, is_open: bool):
        """显隐动画结束后调用（无动画环境立即调用）。"""
        pass

    def _on_hide(self):
        """子类扩展钩子：隐藏时调用（默认空实现）。"""
        pass

    def _on_overlay_outside_press(self, x: float, y: float):
        """面板外 MOUSE_DOWN 钩子（宿主在目标解析前调用）。

        默认隐藏自身；需要关闭内部状态（如 Select 下拉）的子类可重写。
        仅当条目声明 ``dismiss_on_outside_click`` 时会被调用。
        """
        self.hide()


class _AnimatedOverlayBase(OverlayComponent):
    """带显示/隐藏过渡动画的浮层基类（Modal / ModalMask / Drawer 共享）。

    消除 Modal/Drawer 中逐字重复的"显示/隐藏驱动动画"样板：

    - ``visible`` 代理动画状态：退出动画期间仍视为可见（保证退出帧渲染与事件拦截），
      且 ``show()`` 在淡出期间可立即反向
    - ``show()`` / ``hide()`` 切换 ``_visible`` 的同时驱动 ``_anim_ctrl`` 前进/后退
    - 入场 / 退场曲线对齐 antd（enter ``easeOutCirc`` / leave ``easeInOutCirc``）
    - 时长读主题 ``duration_*`` token（``_anim_duration_token``；``_anim_duration``
      显式秒数为旧子类兼容），在**动画启动期**动态解析（主题切换即时生效）
    - 动效关闭（``reduced`` / ``off``）或无 ``animation_manager``：直接跳变终值并
      触发 ``_on_animation_settled`` 完成回调（终值落位，审计 §9.4）
    - ``_anim_zoom_from < 1`` 时提供入场缩放（Modal zoom：render 读 ``_anim_scale``）
    - ``on_unmount`` 自动停止动画并注销

    子类约定：
    - 类属性 ``_anim_duration_token`` / ``_anim_duration`` 配置时长
    - 类属性 ``_anim_zoom_from`` 配置入场起始缩放（1.0 = 不缩放）
    - ``render()`` 读取 ``self._anim_tween.value`` 作为进度（0→1）
    """

    #: 显式时长覆盖（秒）；None 时读 ``_anim_duration_token``（旧子类兼容入口）
    _anim_duration: Optional[float] = None
    #: 主题时长 token（fast / base / slow / slower）
    _anim_duration_token: str = "slow"
    #: 入场起始缩放（antd zoom：0.2；1.0 = 不缩放）
    _anim_zoom_from: float = 1.0
    #: 入场 / 退场曲线（antd motionEaseOutCirc / motionEaseInOutCirc）
    _anim_enter_curve: Curve = Curves.ease_out_circ
    _anim_leave_curve: Curve = Curves.ease_in_out_circ

    def __init__(self, **kwargs):
        # kwargs 循环可能先触发 open setter → _start_anim → 读取 _anim_ctrl，
        # 动画设施必须先于 super().__init__ 创建（P3 AttributeError）。
        self._anim_ctrl = AnimationController(duration=self._theme_anim_duration())
        self._anim_curved = CurvedAnimation(self._anim_ctrl, self._anim_enter_curve)
        self._anim_tween = Tween(0.0, 1.0).animate(self._anim_curved)
        # 初始置为已完成（进度 1），避免首帧误触发动画；同步 tween 缓存，
        # 保证构造后未播放时 `_anim_scale` 等派生值为终态。
        self._anim_ctrl._elapsed = self._anim_ctrl._duration
        self._anim_curved._on_parent_changed()
        self._anim_ctrl.add_listener(self._on_anim_changed)

        super().__init__(**kwargs)

    # ==================== 动画参数 ====================

    #: 主题时长 token 缺失 / 非法时的兜底最邻近档（按优先序）
    _ANIM_FALLBACK_TOKENS: Tuple[str, ...] = ("base", "slow", "fast", "slower")

    def _theme_anim_duration(self) -> float:
        """主题时长 token 原始值（不含动效策略；用于占位与终值落位）。

        未知 / 非数值 token 时按最近档（``base`` → ``slow`` → ``fast`` →
        ``slower``）的主题原始值兜底；不再使用字面量 0.2s（F-INFRA-08）。
        走原始 token（而非 ``motion_duration`` 策略出口）以保持 reduced / off
        档位下 controller 占位时长非零——终值落位依赖 ``elapsed == duration``。
        """
        theme = theme_manager.current_theme
        tokens: Tuple[str, ...] = (self._anim_duration_token, *self._ANIM_FALLBACK_TOKENS)
        for token in tokens:
            duration = getattr(theme, f"duration_{token}", None)
            if isinstance(duration, (int, float)) and not isinstance(duration, bool):
                return max(0.0, float(duration))
        return 0.0

    def _resolve_anim_duration(self) -> float:
        """本次动画时长（秒）：显式值优先，否则读 token 并经动效策略解析。"""
        if self._anim_duration is not None:
            return max(0.0, float(self._anim_duration))
        return motion_duration(self._anim_duration_token)

    @property
    def _anim_scale(self) -> float:
        """当前入场缩放比例（1.0 = 无缩放；Modal zoom 在 render 读取）。"""
        if self._anim_zoom_from >= 1.0:
            return 1.0
        progress = float(self._anim_tween.value)
        return self._anim_zoom_from + (1.0 - self._anim_zoom_from) * progress

    @property
    def visible(self) -> bool:
        """动画退出期间仍视为可见（保证退出帧渲染与事件拦截）。"""
        if self._visible:
            return True
        return self._anim_ctrl.is_animation_active()

    @visible.setter
    def visible(self, value: bool):
        if self._visible == value:
            return
        self._visible = value
        self.request_layout()

    @property
    def open(self) -> bool:
        """声明式开关（``open=signal``）：True 显示、False 隐藏。"""
        return self.visible

    @open.setter
    def open(self, value: bool):
        if not getattr(self, "_is_mounted", False):
            # 初始化阶段只记录目标可见性；同步动画进度，避免首帧停在 0。
            self._visible = bool(value)
            if self._visible:
                self._start_anim(forward=True)
            return
        if bool(value):
            self.show()
        else:
            self.hide()

    def show(self):
        """显示浮层（显示动画；无动画环境时直接显示；显示即置顶）。"""
        if self._visible:
            return
        host = self._ensure_adopted()
        if host is not None:
            host.move_to_front(self)
        self._visible = True
        self.request_layout()
        self._on_show()
        self._start_anim(forward=True)
        self._refresh_window_interaction()

    def hide(self):
        """隐藏浮层（隐藏动画；无动画环境时直接隐藏）。"""
        if not self._visible:
            return
        self._visible = False
        self.request_layout()
        self._on_hide()
        self._start_anim(forward=False)
        self._refresh_window_interaction()

    def _start_anim(self, forward: bool):
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        duration = self._resolve_anim_duration()
        if am is None or duration <= 0.0 or not should_animate():
            # 无动画环境 / 动效关闭（reduced / off）/ 零时长：直接跳变终值，
            # 并让 listener 走收尾语义（终值落位 + 完成回调，审计 §9.4）。
            self._jump_anim(forward)
            return
        self._anim_ctrl.duration = duration
        # 入场 / 退场曲线不同（antd：enter easeOutCirc / leave easeInOutCirc）
        self._anim_curved._curve = self._anim_enter_curve if forward else self._anim_leave_curve
        if forward:
            self._anim_ctrl.reset()
            self._anim_ctrl.forward()
        else:
            self._anim_ctrl.reverse()
        am.register(self._anim_ctrl)

    def _jump_anim(self, forward: bool):
        """直接跳变到目标进度（不推进帧），并触发收尾回调整。"""
        duration = self._theme_anim_duration()
        self._anim_ctrl.duration = duration
        self._anim_ctrl._active = False
        self._anim_ctrl._completed = True
        self._anim_ctrl._elapsed = duration if forward else 0.0
        self._anim_curved._curve = self._anim_enter_curve if forward else self._anim_leave_curve
        # 通知监听器同步 tween 缓存（否则 open=True 构造后首帧仍是进度 0），
        # _on_anim_changed 在非活跃态下执行 _refresh_window_interaction +
        # _on_animation_settled，保证终值落位语义与自然完成一致。
        self._anim_ctrl._notify_listeners()

    def _on_anim_changed(self):
        # 逐帧声明失效（AGENTS §8.8）：帧循环只驱动 WM_PAINT，分层渲染下
        # 干净视觉组由 should_paint_layer 跳过——不逐帧标脏则淡入/淡出冻结，
        # 表面停留在动画起点的内容（dialog/drawer 显示不全或不可见）。
        # 绘制周期内调用被 _painting 守卫挂起（仅上报渲染器脏标记），
        # 单层后端零额外开销。
        self.request_repaint()
        if not self._anim_ctrl.is_animation_active():
            # 退出动画收尾：此时 visible 代理已转为 False，校正被遮挡的交互态
            self._refresh_window_interaction()
            self._on_animation_settled(self._visible)

    def on_unmount(self):
        self._anim_ctrl.stop()
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        if am is not None:
            am.unregister(self._anim_ctrl)
        super().on_unmount()
