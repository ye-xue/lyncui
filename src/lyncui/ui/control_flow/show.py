"""
Show 条件渲染组件
类似 Vue 的 v-if
"""

import inspect
from typing import Any, Callable, Optional

from ...core.logger import logger
from .._presence import Presence
from ..core import Component
from ..overlay._motion import OverlayPose
from ._base import _SingleChildControlFlow


class Show(_SingleChildControlFlow):
    """
    条件渲染组件 - 类似 Vue 的 v-if

    根据条件动态显示/隐藏子组件。条件为真时显示 builder 构造的内容，
    条件为假时显示 fallback（若提供），否则整体隐藏。
    条件变化时会自动创建/销毁子组件；``keep_alive=True`` 时改为只隐藏
    （保留实例与状态，布局收缩为 0），条件恢复真时复用同一实例。

    采用 builder 模式：传入构造函数（而非预构造实例），
    条件为 true 时调用 builder 构造新实例，避免 deepcopy 与响应式重绑。
    这与 For 的 builder=lambda 风格一致，是 Python 中"默认插槽"的等价表达。

    builder / fallback 只返回**单个 Component**——Show 是控制流组件，
    不承担布局职责，layout 直接把父约束透传给子组件。若需条件性显示多个
    子组件，请用 Column/Row 包裹后返回。

    支持两种用法：
    1. 普通布尔值：Show(when=True, builder=lambda: Text(...))
    2. 响应式信号：Show(when=count_signal, builder=lambda: Text(...))  # Signal getter

    when 是 property，传入 Signal getter 时基类自动绑定响应式。

    使用示例：
        # 普通值
        Show(when=True, builder=lambda: Text(text="始终显示"))

        # 响应式值 + fallback
        show_details, set_show = create_signal(False)
        Show(
            when=show_details,  # 直接传入 Signal getter
            builder=lambda: Text(text="详细信息"),
            fallback=lambda: Text(text="暂无详情"),
        )

        # keyed：builder 接收 when 的当前值（Solid keyed Show 语义），
        # when 值变化（即使仍为真）也会重建
        user, set_user = create_signal({"name": "Alice"})
        Show(
            when=user,
            keyed=True,
            builder=lambda u: Text(text=f"你好，{u['name']}"),
        )

        # 多个子组件：用 Column 包裹
        Show(
            when=show_details,
            builder=lambda: Column(
                children=[
                    Text(text="第一条"),
                    Text(text="第二条"),
                ],
                spacing=5,
            ),
        )

        # keep_alive：条件为假只隐藏，保留子组件状态
        Show(
            when=visible,
            keep_alive=True,
            builder=lambda: CounterPanel(),
        )

        # transition：条件为假先播离场过渡（淡出），收尾后再卸载子组件；
        # 条件恢复为真时淡入（退场途中恢复则从当前进度中断续播）
        Show(
            when=visible,
            transition=True,
            builder=lambda: CounterPanel(),
        )

    与 ``keep_alive`` / ``fallback`` 互斥（三者语义冲突，构造期与运行期赋值都会
    抛 ``ValueError``）。
    """

    # 类级类型声明（property 定义先于 __init__ 赋值，mypy 需显式注解）
    _when: Any
    _when_initialized: bool
    _keyed: bool
    _keep_alive: bool
    _transition: bool
    _presence: Presence
    _active_branch: Optional[str]
    _builder_arity_cache: Optional[bool]
    _builder: Optional[Callable]
    _fallback: Optional[Callable]

    #: transition 离场 / 入场时长 token（antd motionDurationMid = 0.2s）
    TRANSITION_DURATION = "base"

    @property
    def when(self):
        return self._when

    @when.setter
    def when(self, value):
        # 原始 setter 只接收纯值（响应式 getter 由包装 setter → bind 解包后到达）。
        # 此处出现 callable 只能是误传（如把 setter 当 getter 传入）：truthy 恒真、
        # 永不更新，明确告警。
        if callable(value):
            logger.warning(
                "Show: when 传入了普通 callable（%s），将恒为真值且不随信号更新。"
                "响应式条件请传 create_signal/create_memo 的 getter"
                "（注意不要误传 setter）",
                getattr(value, "__name__", None) or repr(value),
            )
        if self._when_initialized and self._when == value:
            return
        self._when = value
        self._when_initialized = True
        if self._is_mounted:
            self._sync_visibility()

    @property
    def builder(self):
        return self._builder

    @builder.setter
    def builder(self, value):
        if value is self._builder:
            return
        self._builder = value
        self._builder_arity_cache = None
        if self._is_mounted and (
            bool(self._when) or (self._keep_alive and self._active_branch == "main")
        ):
            self._sync_visibility(force_rebuild=True)

    @property
    def fallback(self):
        return self._fallback

    @fallback.setter
    def fallback(self, value):
        if value is not None and not callable(value):
            raise TypeError(
                "Show 的 fallback 必须是返回 Component 的 builder 函数（thunk），"
                f"收到 {type(value).__name__}"
            )
        if value is not None and self._keep_alive:
            raise ValueError(
                "Show(keep_alive=True) 不能与 fallback 同时使用："
                "保活语义只在无条件占位时成立"
            )
        if value is not None and self._transition:
            raise ValueError(
                "Show(transition=True) 不能与 fallback 同时使用："
                "过渡语义只覆盖主分支的离场/入场"
            )
        if value is self._fallback:
            return
        self._fallback = value
        if self._is_mounted and not bool(self._when):
            self._sync_visibility(force_rebuild=True)

    @property
    def keep_alive(self) -> bool:
        """条件为假时保留主分支（只隐藏、不销毁）；与 ``fallback`` 互斥。"""
        return self._keep_alive

    @keep_alive.setter
    def keep_alive(self, value: bool):
        value = bool(value)
        if value and self._fallback is not None:
            raise ValueError(
                "Show(keep_alive=True) 不能与 fallback 同时使用："
                "保活语义只在无条件占位时成立"
            )
        if value and self._transition:
            raise ValueError(
                "Show(keep_alive=True) 不能与 transition 同时使用："
                "保活隐藏不卸载，无需离场过渡"
            )
        if self._keep_alive == value:
            return
        self._keep_alive = value
        if self._is_mounted:
            self._sync_visibility()

    @property
    def transition(self) -> bool:
        """条件变假时是否播放离场过渡（淡出），收尾后再卸载子组件。

        - 默认 False：保持既有「立即卸载」语义（零动效开销）；
        - True：子组件在离场动画期间继续挂载 / 参与布局 / 绘制（不可交互），
          退场收尾回调里才真正卸载；条件恢复为真时从当前进度淡入；
        - 时长 / 曲线只读 token（``TRANSITION_DURATION`` + 主题 easing），动效
          关闭或无动画环境时同步落终值并立即卸载（``Presence`` 降级路径）；
        - 与 ``keep_alive`` / ``fallback`` 互斥（三者语义冲突）。
        """
        return self._transition

    @transition.setter
    def transition(self, value: bool):
        value = bool(value)
        if value and (self._fallback is not None or self._keep_alive):
            raise ValueError(
                "Show(transition=True) 不能与 fallback / keep_alive 同时使用："
                "过渡语义只覆盖主分支的离场/入场"
            )
        if self._transition == value:
            return
        self._transition = value
        if not self._is_mounted:
            return
        if value:
            # 运行期开启：已显示内容直接落显示态，后续翻转才走过渡
            self._presence.snap_present(bool(self._when) and self._active_branch == "main")
            return
        # 运行期关闭：进行中的离场立即收尾（直接卸载），避免停在退场姿态
        if self._presence.is_leaving:
            self._presence.snap_present(False)
            if not bool(self._when):
                self._destroy_child()
                self._active_branch = None
                self.visible = False

    @property
    def keyed(self):
        return self._keyed

    @keyed.setter
    def keyed(self, value):
        value = bool(value)
        if self._keyed == value:
            return
        self._keyed = value
        if self._is_mounted and bool(self._when):
            # 切换 keyed 语义会改变 builder 的调用方式，重建当前分支
            self._sync_visibility(force_rebuild=True)

    def __init__(
        self,
        when: bool = True,
        builder: Optional[Callable[..., Component]] = None,
        fallback: Optional[Callable[[], Component]] = None,
        keyed: bool = False,
        keep_alive: bool = False,
        transition: bool = False,
        key=None,
    ):
        """
        Args:
            when: 显示条件（布尔值或 Signal/Memo getter）
            builder: 子组件构造函数。keyed=False 时无参调用；keyed=True 时
                     接收 when 的当前值。条件为真时调用以生成**单个**子组件。
                     builder 闭包内捕获的 Signal getter 每次调用都会重新求值，
                     因此响应式天然生效，无需 deepcopy 与重绑。
                     若需多个子组件，请在 builder 内用 Column/Row 包裹。
            fallback: 条件为假时构造占位子组件的无参函数（默认 None = 整体隐藏）。
            keyed: True 时 builder 接收 when 的当前值，且 when 值变化（即使
                   仍为真值）也会重建子组件（Solid keyed Show 语义）。
            keep_alive: True 时条件为假不销毁主分支，只隐藏（``visible=False``）
                   并把布局收缩为 0；条件恢复真时复用同一实例。与 fallback 互斥。
            transition: True 时条件变假先播离场过渡（淡出），收尾后再卸载子组件；
                   条件恢复为真时淡入。默认 False 保持既有立即卸载语义。
                   与 fallback / keep_alive 互斥。
            key: 组件标识键
        """
        super().__init__(key=key)

        # when setter 依赖 _when / _when_initialized（哨兵区分"尚未赋值"与"上次值恰为
        # True/1"），setter 调用前初始化
        self._when = True
        self._when_initialized = False

        # fallback setter 与 keep_alive setter 互相校验，先置默认值再走 setter
        self._keep_alive = False
        # transition setter 与 fallback / keep_alive 互相校验，同样先置默认值
        self._transition = False

        # 离场 / 入场过渡基元（复用 OverlayMotion：可中断 + 收尾回调 + 降级同步落位）。
        # transition=False 时完全不参与绘制 / 布局，既有立即卸载语义零开销。
        self._presence = Presence(
            self,
            hidden=OverlayPose(opacity=0.0),
            duration=self.TRANSITION_DURATION,
            initial_present=False,
        )

        # 纯内部状态（无 property）
        self._keyed = bool(keyed)
        # 子组件统一存放在基类 _children（builder 返回单个 Component）
        # 当前显示的分支："main" / "fallback" / None（无内容）
        self._active_branch = None

        # property 参数走 setter，触发响应式绑定
        self._builder_arity_cache = None
        self._builder = None
        self._fallback = None
        self.builder = builder
        self.fallback = fallback
        self.when = when
        self.keep_alive = keep_alive
        self.transition = transition

    def _builder_accepts_value(self) -> bool:
        """检测主 builder 是否声明了参数（结果缓存，builder 变化时失效）

        keyed=True 时若 builder 声明了参数则传入 when 的当前值；
        无参 builder 按非 keyed 调用（但 when 值变化仍触发重建），
        与 SolidJS keyed Show 的 `child.length > 0` 判断一致。
        """
        cached = self._builder_arity_cache
        if cached is None:
            if self._builder is None:
                cached = False
            else:
                try:
                    cached = len(inspect.signature(self._builder).parameters) >= 1
                except (TypeError, ValueError):
                    cached = False
            self._builder_arity_cache = cached
        return cached

    def _sync_visibility(self, force_rebuild: bool = False):
        """按当前 when 值同步子组件：真 → builder，假 → fallback（无则隐藏）

        ``transition=True`` 时「假且无 fallback」走离场过渡：子组件在退场动画期间
        继续挂载 / 布局 / 绘制（不可交互），收尾后才真正卸载（``_finalize_leave``）。
        """
        should_show = bool(self._when)
        if not should_show and self._keep_alive:
            self._sync_keep_alive_hidden(force_rebuild)
            return

        branch = "main" if should_show else "fallback"
        target_builder = self._builder if should_show else self._fallback

        if target_builder is None:
            # 无 fallback：假值 = 整体隐藏。transition 开启时保留挂载播放离场。
            if self._transition:
                self._begin_leave()
            else:
                self._discard_leave()
                if self._children:
                    self._destroy_child()
                self._active_branch = None
                self.visible = False
            return

        need_rebuild = (
            force_rebuild
            or not self._children
            or self._active_branch != branch
            # keyed：when 值变化（setter 已过滤等值）重建主分支
            or (self._keyed and branch == "main")
        )
        if need_rebuild:
            self._destroy_child()
            self._create_child(target_builder)
            self._active_branch = branch
        else:
            # 显示恢复（含退场途中重新显示）：复用保留的子树，重新置为可见
            for child in self._children:
                child.visible = True

        self.visible = True
        if self._transition:
            # 淡入；退场途中调用会中断退场并从当前进度续播（Presence 可中断）
            self._presence.show()

    def _begin_leave(self) -> None:
        """播放离场过渡：保留子组件挂载，收尾回调里才卸载。"""
        if not self._children:
            self._discard_leave()
            self._active_branch = None
            self.visible = False
            return
        if self._presence.is_leaving:
            return
        self.visible = True
        # hide 在无窗口 / 动效关闭时同步落终值并立即回调 → _finalize_leave 内卸载，
        # 与既有「立即卸载」语义一致（降级路径）。
        self._presence.hide(on_done=self._finalize_leave)

    def _finalize_leave(self) -> None:
        """离场收尾：真正卸载子组件并落不可见（恢复显示时由 Presence 丢弃回调）。"""
        if bool(self._when):
            # 防御：退场途中已重新显示（Presence 已丢弃回调，正常不会走到这里）
            return
        self._destroy_child()
        self._active_branch = None
        self.visible = False

    def _discard_leave(self) -> None:
        """丢弃进行中的离场（不触发移除回调），落隐藏态。"""
        if self._presence.is_leaving or self._presence.is_animating:
            self._presence.snap_present(False)

    def _sync_keep_alive_hidden(self, force_rebuild: bool):
        """keep_alive 的隐藏分支：保留主分支实例，仅隐藏并收缩布局。"""
        self._discard_leave()
        if force_rebuild and self._children:
            # builder/fallback 变化：旧实例已过期，丢弃后按需重建
            self._destroy_child()
            self._active_branch = None
        if not self._children and self._builder is not None:
            # 首次挂载即为假：也构建一次并隐藏（状态从初始值开始保留）
            self._create_child(self._builder)
            self._active_branch = "main"
        for child in self._children:
            child.visible = False
        self.visible = False

    def _create_child(self, builder):
        if builder is None:
            return

        use_value = self._keyed and builder is self._builder and self._builder_accepts_value()
        if use_value:
            child, owner = self._build_single_child(builder, self._when)
        else:
            child, owner = self._build_single_child(builder)
        assert child is not None
        self._child_owner = owner
        self.add_child(child)

        self.request_layout()

    def mount(self):
        # 复用同一实例再挂载（父容器换 root / 主题重建）：解除 unmount 的过渡冻结
        self._presence.revive()
        super().mount()
        # mount 时首次构建（此时 _is_mounted 已为 True）
        self._sync_visibility()

    def unmount(self):
        # 卸载丢弃未完成的离场回调（owner 正在销毁，子组件由下方统一卸载）
        self._presence.dispose()
        self._destroy_child()
        self._active_branch = None
        super().unmount()

    # ==================== 绘制 / 命中（离场过渡） ====================

    def render(self, context):
        """绘制子组件；离场 / 入场过渡期间按 pose.opacity 做绘制期淡入淡出。

        只改绘制期属性（``set_opacity``），动画帧不触发布局（AGENTS §8.7）。
        ``transition=False``（默认）时零开销直通。
        """
        if not self._transition:
            super().render(context)
            return
        opacity = self._presence.pose.opacity
        if opacity >= 1.0:
            super().render(context)
            return
        context.save()
        try:
            context.set_opacity(max(0.0, opacity))
            super().render(context)
        finally:
            context.restore()

    def find_component_at(self, x: float, y: float):
        """离场期间不参与命中（视觉仍在，但点 / 悬停应落到下层）。"""
        if self._presence.is_leaving:
            return None
        return super().find_component_at(x, y)

