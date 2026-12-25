"""
AnimatedProps — 属性驱动隐式动画组件

包裹任意组件（效果组件或其他组件），在属性目标值变化时自动执行动画，
逐帧把插值结果写入子组件对应属性。子组件的 property setter 自行决定
失效方式（request_repaint / request_layout），本组件不做任何假设
（符合组件自治原则）。

用法：
    anim = AnimatedProps(
        opacity=0.2, rotation=360,              # 目标属性 kwargs（初始快照，不触发动画）
        duration=1.2, curve=Curves.ease_in_out,
        child=Opacity(opacity=1.0, child=box),
    )
    anim.update(opacity=0.8, rotation=0)        # 从当前插值动画到新目标

触发时机：
    - 默认：构造 kwargs 为初始快照；update() 手动触发动画
    - animate_on_mount=True：挂载时从子组件初值动画到目标（播放一次）
    - repeat 非 None：挂载即启动循环（隐含 animate_on_mount）——
      repeat=0 无限循环 / repeat=N 重复 N 次；auto_reverse=True 往返（呼吸）

支持的目标值类型：
    - 数值（int/float）→ Tween
    - Color / 十六进制颜色字符串 / rgb 元组 → ColorTween
    - 数值 tuple/list → 逐分量 Tween（如 alignment、padding）

说明：
    - update() 对目标变化的属性，从当前插值重建 Tween 并启动动画
    - 动画期间 AnimationManager 帧循环驱动持续重绘，无需手动 request_repaint
    - 默认时长 / 曲线走 ``ui/motion.py`` 的 motion token（``motion_duration()`` /
      ``motion_curve()``），在**动画启动期**解析：主题切换即时生效，``reduced`` /
      ``off`` 档位直接落终值且不注册帧循环（审计 §4.14 / F-PRIM-14）
"""

from typing import Any, Dict, Optional, Tuple, Union

from ...core import Color, Curve
from ...core.animation import (
    Animation,
    AnimationController,
    ColorTween,
    CurvedAnimation,
    Curves,
    Tween,
)
from ...platform.rendering import IGraphicsContext
from .._single_child import SingleChildPropertyMixin
from ..core import BoxConstraints, Component
from ..layouts.align import Alignment
from ..motion import (
    animation_manager_of,
    motion_curve,
    motion_duration,
    resolve_curve,
    root_window_of,
    should_animate,
)


class _TupleTween(Tween):
    """数值元组逐分量插值（alignment / padding 等场景）。"""

    def lerp(self, t: float) -> Tuple[float, ...]:
        t = max(0, min(1, t))
        return tuple(b + (e - b) * t for b, e in zip(self.begin, self.end))


class _AlignmentTween(Tween):
    """Alignment (x, y) 逐分量插值，返回 Alignment 实例（AnimatedAlign 迁移场景）。"""

    def lerp(self, t: float) -> Alignment:
        t = max(0, min(1, t))
        x = self.begin.x + (self.end.x - self.begin.x) * t
        y = self.begin.y + (self.end.y - self.begin.y) * t
        return Alignment(x, y)


class AnimatedProps(SingleChildPropertyMixin, Component):
    """
    属性驱动隐式动画组件

    包裹任意组件，在属性目标值变化时自动执行动画过渡。
    子组件对动画零感知——它只看到每帧被更新的属性值。

    用法：
        AnimatedProps(opacity=0.5, duration=0.3, child=box)
        anim.update(opacity=0.9)   # 动画过渡到新目标

        # 挂载时播放一次（fade-in）
        AnimatedProps(opacity=0.0, duration=0.5, animate_on_mount=True, child=box)

        # 无限呼吸（往返循环）
        AnimatedProps(opacity=0.2, duration=1.2, repeat=0, auto_reverse=True,
                      child=Opacity(opacity=1.0, child=box))
    """

    def __init__(
        self,
        child: Optional[Component] = None,
        duration: Union[str, float, int, None] = "slow",
        curve: Union[Curve, str, None] = None,
        animate_on_mount: bool = False,
        repeat: Optional[int] = None,
        auto_reverse: bool = False,
        keep_repeat_on_update: bool = True,
        **kwargs,
    ):
        """
        Args:
            child: 被动画的子组件（动画目标属性写入到它身上）
            duration: 时长 token（``"fast"`` / ``"base"`` / ``"slow"`` /
                ``"slower"``）或显式秒数；默认 ``"slow"``（= 主题
                ``duration_slow`` 0.3s，保留历史默认视觉）。**启动期**经
                ``motion_duration()`` 解析，不在构造器快照主题值。
            curve: 缓动曲线（``Curve`` 实例 / CSS 声明 / 曲线名）；None 取主题
                ``easing_default``（启动期经 ``motion_curve()`` 解析）。
            animate_on_mount: 挂载时从子组件初值动画到目标值（播放一次）。
                为 False 时构造 kwargs 直接快照到子组件。
            repeat: 动画到达目标后的循环次数 —— None 不循环 / 0 无限循环 /
                N 重复 N 次。非 None 时隐含挂载启动（无需再设 animate_on_mount）。
            auto_reverse: 循环时是否往返播放（True 呼吸效果 / False 从头重播）。
                仅配合 repeat 使用。
            keep_repeat_on_update: update() 重启动画时是否保留循环配置
                （默认 True 持续循环；设为 False 则本次更新后不再循环）。
            **kwargs: 目标属性 —— 键为 child 上的属性名，值为动画目标
                （数值 / Color / 颜色字符串 / rgb 元组 / 数值元组）。
                id / key / on_* 视为基类参数，其余全部视为动画目标属性。
        """
        # 分离基类参数与动画目标属性（基类 __init__ 对未知 kwargs 抛错）
        base_kwargs = {k: v for k, v in kwargs.items() if k in ("id", "key") or k.startswith("on_")}
        targets = {k: v for k, v in kwargs.items() if k not in base_kwargs}

        # ── 阶段 1：基类初始化
        super().__init__(**base_kwargs)

        # ── 阶段 2：内部状态与动画目标（update/setter 依赖）
        self._child = child
        self._targets: Dict[str, Any] = {}
        self._anim_map: Dict[str, Animation] = {}
        self._registered = False
        # repeat 非 None 隐含挂载启动（循环需要 begin = 子组件初值）
        self._animate_on_mount = animate_on_mount or repeat is not None
        self._repeat = repeat
        self._repeat_active = repeat is not None
        self._auto_reverse = auto_reverse
        self._keep_repeat_on_update = keep_repeat_on_update
        # 挂载动画的 begin 值（构造时子组件初值）
        self._mount_begins: Dict[str, Any] = {}

        if child is not None:
            for name, value in targets.items():
                self._validate_target(name, value)
                self._make_tween(name, value, value)  # 构造时即校验目标类型
                if self._animate_on_mount:
                    # 挂载动画：子组件保持初值（begin），mount 时动画到目标
                    self._mount_begins[name] = getattr(child, name)
                else:
                    setattr(child, name, value)
                self._targets[name] = value
        elif targets:
            raise ValueError("AnimatedProps 的动画目标属性需要非 None 的 child")

        # ── 阶段 3：动画控制器
        # 时长 / 曲线只存规格，真实值在每次动画启动期由 motion token 解析
        # （构造器不读主题：主题切换即时生效，动效关闭直接走落终值路径）。
        # 占位 controller 时长为 0（core 语义 value 恒 1.0 = 已完成态），
        # 避免首帧误触发动画；占位曲线只在下一次启动前被替换。
        self._duration_spec: Union[str, float, int, None] = duration
        self._curve_spec: Union[Curve, str, None] = curve
        self._controller = AnimationController(duration=0.0)
        self._curved = CurvedAnimation(self._controller, Curves.linear)
        # listener 挂在 controller 上（每帧无条件通知），而非各 Animation
        # （Animation 仅值变化时通知，完成帧可能因缓存值相同而静默）
        self._controller.add_listener(self._on_animation_changed)

        if self._child:
            self._child.parent = self
            self._children.append(self._child)

    # ==================== 属性 ====================

    @property
    def duration(self) -> float:
        """当前动效时长（秒）：token 每次读取当前主题；动效关闭返回 0.0。"""
        return motion_duration(self._duration_spec)

    @duration.setter
    def duration(self, value: Union[str, float, int, None]):
        """设置时长 token / 显式秒数（启动期解析，不做构造期快照）。"""
        self._duration_spec = value
        self._controller.duration = motion_duration(value)

    @property
    def _duration(self) -> float:
        """只读别名：当前动效时长（秒），与 ``duration`` 同源（兼容旧私有访问）。"""
        return self.duration

    @property
    def _curve(self) -> Curve:
        """当前曲线：显式曲线 / 名称解析，None 取主题 ``easing_default``。"""
        return motion_curve("default") if self._curve_spec is None else resolve_curve(self._curve_spec)

    @property
    def targets(self) -> Dict[str, Any]:
        """当前目标值（只读视图，修改请调用 update()）。"""
        return dict(self._targets)

    @property
    def is_animating(self) -> bool:
        """是否有进行中的动画（含循环播放）。"""
        return self._controller.is_animation_active()

    # ==================== 动画目标管理 ====================

    def update(self, **targets):
        """
        从当前插值动画到新目标值。

        对每个目标变化的属性：
        1. 正在动画中 → 以当前插值为 begin 重建 Tween
        2. 静态值 → 以子组件当前属性值为 begin 重建 Tween
        然后 reset + forward 启动动画（多属性共享同一 controller）。

        Args:
            **targets: 属性名 → 新目标值

        Raises:
            ValueError: 目标属性不存在、类型不支持、或子组件为空
        """
        if self._child is None:
            raise ValueError("AnimatedProps 没有子组件，无法更新动画目标")

        changed = False
        for name, end in targets.items():
            self._validate_target(name, end)
            if name in self._targets and end == self._targets[name]:
                continue  # 目标未变化，跳过
            if name in self._anim_map:
                current = self._anim_map[name].value
                self._anim_map[name].dispose()
            else:
                current = getattr(self._child, name)
            tween = self._make_tween(name, current, end)
            anim = tween.animate(self._curved)
            self._anim_map[name] = anim
            self._targets[name] = end
            changed = True

        if changed:
            if not self._keep_repeat_on_update:
                # 清除循环配置：本次动画播完后不再循环
                # （AnimationController 无公开"取消循环"API，直接操作内部标志）
                self._repeat_active = False
                self._controller._repeat_enabled = False
                self._controller._auto_reverse = False
                self._controller._max_repeats = 0
            self._start_animation()

    def stop(self):
        """停止动画推进（循环停止），子组件保留当前插值。

        AnimationManager 会随 is_animation_active() 变为 False 自动清理帧循环。
        """
        self._controller.stop()

    def _start_animation(self):
        """启动 / 重启动画：时长与曲线在**启动期**经 motion token 解析。"""
        if not should_animate():
            # 动效关闭（reduced / off）：直接把终值写入子组件，不注册帧循环
            # （审计 §9.4.5：AnimatedProps 先 forward 再注册，不能只依赖
            # register 门禁）。
            self._snap_to_targets()
            return
        duration = motion_duration(self._duration_spec)
        if duration <= 0.0:
            # 零时长（含 reduced / off 经 motion_duration 归零）：同样直接落终值。
            self._snap_to_targets()
            return
        if animation_manager_of(self) is None and root_window_of(self) is not None:
            # 已挂载但窗口没有 AnimationManager（headless 降级）：同样直接落终值，
            # 避免 controller 停在中途永不推进。
            self._snap_to_targets()
            return
        # 主题切换即时生效：启动期解析曲线（None = 主题 easing_default）。
        self._curved._curve = self._curve
        self._controller.duration = duration
        if self._repeat_active and self._repeat is not None:
            self._controller.repeat(times=self._repeat, auto_reverse=self._auto_reverse)
        self._controller.reset()
        self._controller.forward()
        self._ensure_animation_registered()

    def _snap_to_targets(self) -> None:
        """动效关闭 / 无动画环境：直接落终值并注销 controller（零动画帧）。

        逐属性写目标值而不是走 ``complete_immediately()``：占位 controller 时长为
        0 时 ``value`` 恒为 1.0，CurvedAnimation 的父值缓存不会变化，``Animation``
        缓存不会刷新；直接写目标值同时清空动画映射，保证后续 ``update()`` 从子组件
        实际值（终值）重新起算。
        """
        for animation in self._anim_map.values():
            animation.dispose()
        self._anim_map.clear()
        self._controller.stop()
        self._unregister_animation()
        if self._child is None:
            return
        for name, value in self._targets.items():
            setattr(self._child, name, value)

    def _validate_target(self, name: str, value: Any):
        if self._child is None or not hasattr(self._child, name):
            raise ValueError(
                f"AnimatedProps 目标属性 '{name}' 在子组件上不存在: {type(self._child).__name__}"
            )
        if isinstance(value, bool):
            raise ValueError(f"AnimatedProps 不支持 bool 类型的动画目标: {name}")

    def _make_tween(self, name: str, begin: Any, end: Any) -> Tween:
        """根据目标值类型创建对应 Tween。"""
        if isinstance(end, bool):
            raise ValueError(f"AnimatedProps 不支持 bool 类型的动画目标: {name}")
        if isinstance(end, Alignment):
            return _AlignmentTween(begin, end)
        if isinstance(end, (tuple, list)):
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in end):
                raise ValueError(f"AnimatedProps 的元组目标仅支持数值分量: {name}")
            return _TupleTween(tuple(begin), tuple(end))
        if isinstance(end, (Color, str)):
            try:
                return ColorTween(begin, end)
            except ValueError:
                raise ValueError(
                    f"AnimatedProps 不支持非颜色字符串的目标（无法插值）: {name}={end!r}"
                )
        if isinstance(end, (int, float)):
            return Tween(begin, end)
        raise ValueError(
            f"AnimatedProps 不支持的目标类型 {type(end).__name__}（仅支持数值/Color/颜色字符串/数值元组）: {name}"
        )

    # ==================== 帧回调 ====================

    def _on_animation_changed(self):
        """每帧把各属性插值写入子组件，失效由子组件 setter 自行处理。

        挂在 controller 上，controller 每次推进（forward 首帧 + 每帧 + 完成帧）
        都会无条件通知，确保完成帧的终值也能写入子组件。
        """
        if self._child is None:
            return
        for name, anim in self._anim_map.items():
            setattr(self._child, name, anim.value)

    # ==================== 生命周期 ====================

    def mount(self):
        super().mount()
        # 复用同一实例再挂载（父容器换 root / 主题重建）：接回帧回调，
        # 否则 unmount 摘掉的 listener 让后续 update() 只推进 controller 不写值。
        self._controller.add_listener(self._on_animation_changed)
        self._ensure_animation_registered()
        if self._animate_on_mount and self._mount_begins and not self._anim_map:
            # 挂载动画：从构造时记录的初值动画到目标值（多属性共享 controller）
            for name, begin in self._mount_begins.items():
                end = self._targets[name]
                if begin == end:
                    continue  # 初值即目标，无需动画
                tween = self._make_tween(name, begin, end)
                anim = tween.animate(self._curved)
                self._anim_map[name] = anim
            if self._anim_map:
                self._start_animation()

    def unmount(self):
        self._controller.remove_listener(self._on_animation_changed)
        self._unregister_animation()
        super().unmount()

    def _ensure_animation_registered(self):
        if not should_animate():
            return
        window = self.get_root_window()
        manager = getattr(window, "animation_manager", None) if window is not None else None
        if manager is not None:
            manager.register(self._controller)
            self._registered = True

    def _unregister_animation(self):
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.unregister(self._controller)
        self._registered = False

    # ==================== 布局与渲染 ====================

    def get_preferred_size(self):
        if self._child:
            return self._child.get_preferred_size()
        return (0, 0)

    def layout(self, constraints: BoxConstraints):
        # 透明代理：父约束原样下传（Align 等填充型子组件需要完整可用空间），
        # 自身尺寸取子组件返回值，否则对齐动画没有可移动余量。
        if self._child is None:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)
        child_w, child_h = self._child.layout(constraints)
        self.width, self.height = constraints.constrain(child_w, child_h)
        self._child.set_bounds_internal(0, 0, child_w, child_h)
        return (self.width, self.height)

    def render(self, ctx: IGraphicsContext):
        if self._child:
            self._child.paint(ctx)
