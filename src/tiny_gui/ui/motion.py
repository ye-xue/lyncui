"""动效策略与 motion token 消费入口（AGENTS §8 / GUIDE_animation §7）。

本模块是**所有动画启动点**的统一判定与令牌入口，解决审计发现的三类问题
（docs/AUDIT_animation_2026-11-29.md §3.1 / §3.3 / §7.2）：

1. **动效档位**：``MotionTier``（``full`` / ``reduced`` / ``off``）——
   ``reduced`` 关闭过渡 / 入场 / 离场与装饰循环（状态变化直接跳终值）；
   ``off`` 额外禁止注册任何动画项（零动画帧）。来源优先级：

   ============ =====================================================
   优先级       来源
   ============ =====================================================
   1            程序化 ``set_motion_tier()``
   2            环境变量 / 程序化 hint ``TINY_GUI_MOTION``
   3            主题 ``SeedTokens(motion=...)`` / ``Theme.motion``
   4            系统「减少动态效果」（Windows ``SPI_GETCLIENTAREAANIMATION``）
   5            ``full``（默认）
   ============ =====================================================

2. **motion token 消费层**：``motion_duration()`` / ``motion_curve()`` 在**启动期**
   动态读取 ``theme.duration_*`` / ``theme.easing_*``（不在构造器快照，主题切换即时
   生效），动效关闭时返回 0 秒 / 中性曲线，调用方自然跳变终值。

3. **状态过渡基元**：``MotionValue`` 提供 0↔1 可中断进度（hover / focus / checked
   / selected 等），每帧只 ``request_repaint()``（绘制期属性优先，禁止动画帧
   ``request_layout()``；AGENTS §8.7）。``lerp_color()`` 提供廉价颜色插值。

动画内核（``AnimationManager``）通过 ``core.animation.set_motion_gate()`` 安装
兜底门禁：``off`` 档位下即使有组件漏判策略，也不会注册动画帧。
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, Optional, Union

from ..core import Color, Curve
from ..core.animation import (
    AnimationController,
    CurvedAnimation,
    Curves,
    curve_from_css,
    set_motion_gate,
)
from ..platform import hints, try_get_system
from ..theme import theme_manager

if TYPE_CHECKING:
    from .core import Component


class MotionTier(str, Enum):
    """全局动效档位（字符串枚举，接受 ``"full"`` / ``"reduced"`` / ``"off"``）。"""

    #: 全部动画（默认）
    FULL = "full"
    #: 关闭过渡 / 入场 / 离场与装饰循环；状态变化直接跳终值
    REDUCED = "reduced"
    #: 同 reduced，且不注册任何 Animatable / controller（零动画帧）
    OFF = "off"

    @classmethod
    def coerce(cls, value: Union["MotionTier", str]) -> "MotionTier":
        """字符串 / 枚举归一化（大小写与 ``-`` / ``_`` 不敏感）。"""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower().replace("-", "_")
            for member in cls:
                if member.value == normalized:
                    return member
        allowed = ", ".join(repr(member.value) for member in cls)
        raise ValueError(f"Unknown motion tier: {value!r} (expected one of: {allowed})")


#: 程序化档位覆盖（优先级最高；None = 未覆盖）
_tier_override: Optional[MotionTier] = None

#: 系统「减少动态效果」缓存（None = 尚未查询）
_system_reduced_motion: Optional[bool] = None

#: 环境变量档位解析缓存（原始字符串 → MotionTier；非法值抛一次即不再重复解析）
_hint_tiers: Dict[str, MotionTier] = {}

_VALID_DURATION_TOKENS = ("fast", "base", "slow", "slower")
_VALID_EASING_TOKENS = ("default", "enter", "leave")


# ==================== 档位来源 ====================


def _current_theme():
    """当前主题（未注册主题时返回 None，供纯逻辑测试与早期导入路径使用）。"""
    try:
        return theme_manager.current_theme
    except AssertionError:
        return None


def _read_system_reduced_motion() -> bool:
    """读取系统「减少动态效果」偏好（惰性解析已初始化的 system）。

    **确定性契约**：同一棵树上的动画启动点必须看到同一个档位。惰性读取会在
    platform system 初始化前后给出不同答案（初始化前 False → ``full``，之后
    True → ``reduced``），导致"先挂载的 loading 在转、后启动的不转"（历史 bug：
    demo_loading 第 5 节）。因此 ``App.run()`` / ``Window.open()`` 必须在
    **挂载组件树之前**调用 :func:`refresh_system_motion_preference` 固化缓存。

    缓存为空时仍惰性读取（单元测试 / 无 App 直接 mount 的路径），但启动期读取
    应视为默认路径。
    """
    global _system_reduced_motion
    if _system_reduced_motion is not None:
        return _system_reduced_motion
    system = try_get_system()
    if system is None:
        # 平台 system 尚未初始化：不为了一个偏好查询拉起后端（窗口 / 托盘 / COM）。
        # 调用方（App.run / Window.open）应已提前 refresh 固化。
        return False
    try:
        value = bool(system.theme.is_reduced_motion())
    except Exception:
        value = False
    _system_reduced_motion = value
    return value


def refresh_system_motion_preference() -> bool:
    """主动查询并缓存系统「减少动态效果」偏好（建议应用 / 窗口启动期调用一次）。

    与惰性读取的区别：本函数会**解析平台后端**（``platform.get_system()``），
    因此在无窗口 / 纯单测环境不应主动调用。返回当前缓存值。
    """
    global _system_reduced_motion
    from ..platform import get_system

    try:
        value = bool(get_system().theme.is_reduced_motion())
    except Exception:
        value = False
    _system_reduced_motion = value
    return value


def _finish_active_animations() -> None:
    """立即收尾当前 App / 活动窗口的全部活跃动画（运行时切到 reduced/off）。

    经 ``AnimationManager.finish_all()`` 让 controller 落到终值并触发完成回调，
    保证依赖 ``on_end`` 清理的退场动画（浮层淡出 / Message 移除）不会停在中间态。
    """
    from ..core.app_context import get_active_window, get_current_app

    windows: list = []
    app = get_current_app()
    if app is not None:
        try:
            windows.extend(app.windows)
        except Exception:
            pass
    active = get_active_window()
    if active is not None and active not in windows:
        windows.append(active)
    for window in windows:
        manager = getattr(window, "animation_manager", None)
        finish_all = getattr(manager, "finish_all", None)
        if callable(finish_all):
            try:
                finish_all()
            except Exception:
                pass


def set_motion_tier(tier: Optional[Union[MotionTier, str]]) -> None:
    """程序化设置动效档位（优先级最高）；``None`` 清除覆盖、回到自动判定。

    切换到 ``reduced`` / ``off`` 时立即收尾所有活跃动画（终值落位 + 完成回调，
    见 ``AnimationManager.finish_all()``）；``off → full`` **不**自动补播
    （与审计 §9.4 约定一致，避免切档瞬间集中爆帧）。
    """
    global _tier_override
    _tier_override = None if tier is None else MotionTier.coerce(tier)
    if _tier_override is not None and _tier_override is not MotionTier.FULL:
        _finish_active_animations()


def motion_tier() -> MotionTier:
    """解析当前动效档位（优先级：程序化 > 环境变量 > 主题 > 系统 > full）。"""
    if _tier_override is not None:
        return _tier_override

    raw = hints.get_normalized_hint(hints.MOTION)
    if raw:
        cached = _hint_tiers.get(raw)
        if cached is None:
            cached = MotionTier.coerce(raw)
            _hint_tiers[raw] = cached
        return cached

    theme = _current_theme()
    theme_motion = getattr(theme, "motion", None) if theme is not None else None
    if theme_motion is not None:
        return MotionTier.FULL if theme_motion else MotionTier.REDUCED

    if _read_system_reduced_motion():
        return MotionTier.REDUCED
    return MotionTier.FULL


def should_animate() -> bool:
    """当前是否应播放**装饰性**动效（过渡 / 入场 / 离场 / 装饰循环）。

    所有*装饰*动效启动点统一先判本函数：False 时直接跳变终值并触发完成回调
    （终值落位），不得注册 controller。

    **不确定态加载指示器不属于装饰动效**，应改用 :func:`should_animate_status`
    ——理由见该函数文档（antd v6 / Flutter 基线）。
    """
    return motion_tier() is MotionTier.FULL


def should_animate_status() -> bool:
    """当前是否应播放**状态反馈类**循环动效（不确定态加载指示器）。

    与 :func:`should_animate` 的区别只在 ``reduced`` 档位：本函数在 ``reduced``
    下仍返回 True，仅在 ``off`` 下返回 False。

    为什么 ``reduced`` 不冻结加载指示器（主流基线）：

    - **antd v6**（本仓对齐基准）的 ``genNoMotionStyle`` 只接入 Button / Switch /
      Checkbox，**Spin / Skeleton / Progress 未接入**，`prefers-reduced-motion`
      下仍保留 `antRotate` 循环（components/spin/style/index.ts）；
    - **Flutter** 的 ``AnimationBehavior.preserve`` 是**重复动画的默认值**，文档
      明确理由是"避免它们在屏幕上快速闪烁"；
    - **WCAG / MDN** ``prefers-reduced-motion`` 的意图是消除 **non-essential**
      motion；不确定态指示器是"正在加载还是已卡死"的唯一反馈，属必要信息。

    停转会让用户无法区分"加载中"与"无响应"，代价高于旋转动效本身。
    """
    return motion_tier() is not MotionTier.OFF


def should_register_animations() -> bool:
    """是否允许向 ``AnimationManager`` 注册动画项（``off`` 档位返回 False）。

    作为核心层 ``register()`` 的兜底门禁安装；组件仍应先用 ``should_animate()``
    判定并落终值，本函数只拦截漏网注册。
    """
    return motion_tier() is not MotionTier.OFF


def reset_motion_state() -> None:
    """清除程序化档位与系统偏好缓存（测试隔离用；不修改 hints / 主题）。"""
    global _tier_override, _system_reduced_motion
    _tier_override = None
    _system_reduced_motion = None
    _hint_tiers.clear()


# ==================== motion token 消费 ====================


def _resolve_duration(duration: Union[str, float, int, None]) -> float:
    """把时长参数归一化为秒（token 名读取当前主题；显式数值原样使用）。

    Raises:
        ValueError: 未知时长 token（防止拼写错误静默变成 0 秒）。
    """
    if duration is None:
        duration = "base"
    if isinstance(duration, (int, float)) and not isinstance(duration, bool):
        return max(0.0, float(duration))
    if isinstance(duration, str):
        token = duration.strip().lower()
        if token not in _VALID_DURATION_TOKENS:
            allowed = ", ".join(repr(name) for name in _VALID_DURATION_TOKENS)
            raise ValueError(f"Unknown motion duration token: {duration!r} (expected one of: {allowed})")
        theme = _current_theme()
        if theme is not None:
            return float(getattr(theme, f"duration_{token}"))
        return 0.2
    raise ValueError(f"Unsupported motion duration: {duration!r}")


def motion_duration(duration: Union[str, float, int, None] = "base") -> float:
    """当前动效时长（秒）；动效关闭时返回 0.0（调用方据此直接跳变终值）。

    Args:
        duration: token 名（``"fast"`` / ``"base"`` / ``"slow"`` / ``"slower"``）
            或显式秒数；``None`` 等价 ``"base"``。

    在**动画启动期**调用（不要在 ``__init__`` 里快照），主题切换后新动画自动
    使用新时长；``reduced`` / ``off`` 档位返回 0.0。
    """
    if not should_animate():
        return 0.0
    return _resolve_duration(duration)


def resolve_curve(curve: Union[Curve, str, None]) -> Curve:
    """把曲线参数归一化为 ``Curve`` 实例。

    接受 ``Curve`` 实例、CSS 声明（``"cubic-bezier(...)"`` / ``"ease-in-out"``）
    或主题 token 名（``"default"`` / ``"enter"`` / ``"leave"``）；``None`` 取
    主题 ``easing_default``。
    """
    if isinstance(curve, Curve):
        return curve
    if curve is None:
        return motion_curve("default")
    if isinstance(curve, str):
        token = curve.strip().lower()
        if token in _VALID_EASING_TOKENS:
            return motion_curve(token)
        # Ant Design 曲线名直取（如 "ease_out_circ" / "ease-in-back"）
        named = getattr(Curves, token.replace("-", "_"), None)
        if isinstance(named, Curve):
            return named
        return curve_from_css(curve)
    raise ValueError(f"Unsupported motion curve: {curve!r}")


def motion_curve(name: str = "default") -> Curve:
    """当前主题的缓动曲线（``easing_*`` token → ``Curve``，带缓存）。

    Args:
        name: ``"default"`` / ``"enter"`` / ``"leave"``（对应
            ``theme.easing_default`` / ``easing_enter`` / ``easing_leave``）。
    """
    token = (name or "default").strip().lower()
    if token not in _VALID_EASING_TOKENS:
        allowed = ", ".join(repr(item) for item in _VALID_EASING_TOKENS)
        raise ValueError(f"Unknown easing token: {name!r} (expected one of: {allowed})")
    theme = _current_theme()
    if theme is None:
        return Curves.ease_in_out
    return curve_from_css(getattr(theme, f"easing_{token}"))


def lerp_color(begin: Color, end: Color, t: float) -> Color:
    """按进度 t 在两色之间插值（``t`` 钳制到 [0, 1]，含 alpha）。

    委托 :meth:`Color.lerp` —— **预乘 alpha** 插值，与 CSS / 浏览器合成器同一
    口径（why 见该方法文档）。在「不透明 → 半透明」的过渡中，逐分量插值会产生
    比两端都深的中间色：浅色主题下 Select 行在鼠标跨过两个选项边界时，淡出的
    旧行与淡入的新行会同时经过该深谷，看起来像闪了一下深色。

    两端都不透明时（绝大多数状态色过渡）与原逐分量插值**逐位相同**。
    """
    return Color.lerp(begin, end, t)


def motion_direction(mode: str, action: str = "") -> str:
    """方向性过渡的规范化名称：``back`` 时反向，其余保持原方向。

    Args:
        mode: 已归一化的过渡名（``"fade"`` / ``"slide_left"`` / ``"slide_right"`` /
            ``"slide_up"`` / ``"slide_down"``；其它值原样返回）。
        action: ``Router.last_action``（``"push"`` / ``"replace"`` / ``"back"`` / ``"initial"``）。

    ``back`` 是唯一反向的动作；前进、替换、初始导航都按声明的方向播放。
    """
    if action == "back":
        return {
            "slide_left": "slide_right",
            "slide_right": "slide_left",
            "slide_up": "slide_down",
            "slide_down": "slide_up",
        }.get(mode, mode)
    return mode


# ==================== 状态过渡基元 ====================


def root_window_of(owner: Any):
    """返回 ``owner`` 所属根窗口（未挂载 / 无窗口 / 不可解析时 None）。"""
    getter = getattr(owner, "get_root_window", None)
    if not callable(getter):
        return None
    try:
        return getter()
    except Exception:
        return None


def animation_manager_of(owner: Any):
    """返回 ``owner`` 所属窗口的 ``AnimationManager``（无窗口时为 None）。"""
    window = root_window_of(owner)
    return getattr(window, "animation_manager", None) if window is not None else None


class MotionValue:
    """可中断的 0↔1 状态过渡进度（hover / focus / checked / selected 等）。

    与 ``AnimatedProps``（写子组件属性）不同，本类驱动**组件内部状态**：
    逐帧更新插值后的进度，组件在 ``render()`` 中读取 ``value`` 决定颜色 / 尺寸 /
    位移，并对变化区域调用 ``request_repaint()``（绘制期属性优先）。

    语义：

    - ``set_target(x)`` 从**当前值**插值到新目标（中断续播，不跳回起点）；
    - 动效关闭（``should_animate()`` 为 False）、时长为 0、组件未挂载或窗口
      无 ``animation_manager`` 时**直接跳变终值**（无动画降级路径）；
    - 时长 / 曲线在**启动期**解析（token 动态读取，主题切换即时生效）；
    - 每帧仅 ``request_repaint()``，绝不 ``request_layout()``。

    生命周期（绑定可重建，AGENTS §3）：组件 ``on_unmount`` 必须调用 ``dispose()``
    （停止动画并注销 controller，**保留** listener 与 ``CurvedAnimation``）；
    组件再次 ``on_mount`` 时必须调用 ``revive()`` 重新接回 controller。也可用
    ``dispose_motion_values(owner)`` / ``revive_motion_values(owner)`` 批量处理。

    **为什么必须 revive**：``CurvedAnimation`` 在父 controller 上注册了
    ``_on_parent_changed`` listener，``dispose()`` 若把它摘掉，controller 仍会逐帧
    推进（``is_animation_active()`` 为真、帧循环空转），但 ``_on_frame`` 永远不再
    被调用 → 进度冻结在旧值。Card / Alert 等组件在主题切换时 ``replace_child``
    重建子树，复用同一批子组件实例（unmount → mount），此时未 revive 的
    ``Switch`` / ``Checkbox`` 等开关"点了没反应、日志却正常"（历史 bug：
    demo_complete 切暗色主题后所有 Switch 只变色不滑动）。
    """

    __slots__ = (
        "_owner",
        "_value",
        "_target",
        "_from",
        "_ctrl",
        "_curved",
        "_curve_spec",
        "_duration_spec",
    )

    def __init__(
        self,
        owner: "Component",
        *,
        initial: float = 0.0,
        duration: Union[str, float, int, None] = "base",
        curve: Union[Curve, str, None] = None,
    ):
        self._owner = owner
        self._value = float(initial)
        self._target = float(initial)
        self._from = float(initial)
        self._ctrl = AnimationController(0.0)
        self._curved: Optional[CurvedAnimation] = None
        self._curve_spec = curve
        self._duration_spec = duration
        self._ctrl.add_listener(self._on_frame)

    # ── 状态读取 ──

    @property
    def value(self) -> float:
        """当前插值进度（render 读取）。"""
        return self._value

    @property
    def target(self) -> float:
        """目标进度（0 / 1 或任意中间值）。"""
        return self._target

    @property
    def is_animating(self) -> bool:
        """是否正在推进过渡。"""
        return self._ctrl.is_animation_active()

    # ── 驱动 ──

    def set_target(self, target: float) -> None:
        """把进度动画到新目标（可中断：从当前值续播）。"""
        target = float(target)
        if target == self._target:
            return
        self._target = target
        self._start()

    def snap_to(self, target: float) -> None:
        """直接跳变到目标值（不播动画；用于初始化 / 动效关闭）。"""
        target = float(target)
        self._target = target
        self._from = target
        self._value = target
        self._finish_controller()

    def _start(self) -> None:
        duration = motion_duration(self._duration_spec)
        manager = animation_manager_of(self._owner)
        if duration <= 0.0 or manager is None:
            # 降级路径：无动画环境 / 动效关闭 → 直接落终值
            self._from = self._target
            self._value = self._target
            self._finish_controller()
            return
        curve = resolve_curve(self._curve_spec)
        self._from = self._value
        self._ctrl.duration = duration
        if self._curved is None:
            self._curved = CurvedAnimation(self._ctrl, curve)
        else:
            self._curved._curve = curve
        # 自愈（幂等）：listener 曾因 dispose 被摘除时在此重新接回，避免
        # "controller 在推进、进度却冻结"的僵尸过渡（见类文档 revive 段）。
        self._ctrl.add_listener(self._on_frame)
        self._ctrl.reset()
        self._ctrl.forward()
        manager.register(self._ctrl)

    def _on_frame(self) -> None:
        curve = self._curved
        progress = curve.value if curve is not None else self._ctrl.value
        self._value = self._from + (self._target - self._from) * progress
        if not self._ctrl.is_animation_active():
            self._value = self._target
        self._invalidate()

    def _invalidate(self) -> None:
        request = getattr(self._owner, "request_repaint", None)
        if callable(request):
            request()

    def _finish_controller(self) -> None:
        self._ctrl.stop()
        manager = self._manager()
        if manager is not None:
            manager.unregister(self._ctrl)
        self._invalidate()

    def _manager(self):
        return animation_manager_of(self._owner)

    def dispose(self) -> None:
        """停止过渡并注销 controller（``on_unmount`` 调用；幂等）。

        **保留** ``_on_frame`` listener 与 ``CurvedAnimation``：组件 unmount 后可能
        被复用（Card / Alert 主题重建走 ``replace_child``，复用同一子组件实例），
        再次 mount 时由 :meth:`revive` 重新接回。此处只做「停表 + 注销」，
        不产生不可逆状态——``CurvedAnimation`` 一旦 ``dispose()`` 就摘掉了它
        在 controller 上的 listener，controller 仍逐帧推进但进度永不更新。
        """
        self._ctrl.stop()
        manager = self._manager()
        if manager is not None:
            manager.unregister(self._ctrl)

    def revive(self) -> None:
        """重新挂载后接回过渡基元（组件 ``on_mount`` 调用；幂等）。

        与 :meth:`dispose` 对称：确认 ``_on_frame`` 与 ``CurvedAnimation`` 的
        listener 都还在 controller 上；**若上次过渡被 unmount 打断**（目标 ≠
        当前值），从当前进度续播到目标——否则「点了开关 → 立刻切主题重建子树」
        会让过渡永久停在起点（controller 已 stop，且 target 未变、不会再有
        ``set_target`` 触发新动画）。

        ``value == target``（静止态）时只做接回，不启动动画，保证首次挂载 /
        重建后不会凭空播放入场。
        """
        self._ctrl.add_listener(self._on_frame)
        curved = self._curved
        if curved is not None:
            curved._parent = self._ctrl
            self._ctrl.add_listener(curved._on_parent_changed)
        self._from = self._value
        if self._value != self._target:
            # 被 unmount 打断的过渡：从当前进度续播到原目标
            self._start()
            return
        self._finish_controller()


def dispose_motion_values(owner: Any) -> None:
    """收尾 ``owner`` 上登记的全部 ``MotionValue``（``on_unmount`` 批量清理）。"""
    for motion in list(getattr(owner, "_motion_values", ()) or ()):
        try:
            motion.dispose()
        except Exception:
            pass


def revive_motion_values(owner: Any) -> None:
    """重新挂载后接回 ``owner`` 上登记的全部 ``MotionValue``（``on_mount`` 调用）。

    与 :func:`dispose_motion_values` 成对使用：组件 ``on_unmount`` 走 dispose、
    ``on_mount`` 走 revive，才能在被复用（Card / Alert 主题重建）后继续动画。
    """
    for motion in list(getattr(owner, "_motion_values", ()) or ()):
        try:
            motion.revive()
        except Exception:
            pass


__all__ = [
    "MotionTier",
    "MotionValue",
    "motion_tier",
    "set_motion_tier",
    "refresh_system_motion_preference",
    "reset_motion_state",
    "should_animate",
    "should_animate_status",
    "should_register_animations",
    "motion_duration",
    "motion_curve",
    "resolve_curve",
    "motion_direction",
    "lerp_color",
    "root_window_of",
    "animation_manager_of",
    "dispose_motion_values",
    "revive_motion_values",
]


# 安装核心层兜底门禁：``off`` 档位下 AnimationManager 拒绝注册动画项。
set_motion_gate(should_register_animations)
