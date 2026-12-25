"""Loading 类组件共享基类。

Spinner / SimpleLoading / DotLoading 遵循相同的包装器协议：

- 可选 ``child``：包裹时尺寸跟随 child，加载指示器叠加在遮罩之上
- ``spinning`` 遮罩激活时拦截命中测试（阻止事件穿透到被遮罩的 child），光标为等待样式
- 动画经 ``AnimationManager`` 注册/注销（实现 ``Animatable`` 接口）
- 无 child 时按指示器占位尺寸在约束内取尺寸（``_indicator_extent()``）

提取此基类以消除三个组件中逐字重复的包装器协议样板
（spinning / overlay_opacity 属性、动画注册、命中拦截、光标与布局）。

子类实现：
- ``on_animation_frame(frame)``：每帧动画推进（旋转 / 呼吸）
- ``render(context)``：绘制指示器
- 可覆盖 ``_indicator_extent()``：无 child 时的指示器占位宽高
"""

from typing import Optional, Tuple, cast

from ...core import Color
from ...core.animation import Animatable
from ...core.events import EventType
from ...platform.window import CursorType
from .._color import ColorLike
from .._metrics import resolve_component_tokens
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..motion import should_animate_status


class _LoadingBase(Component, Animatable):
    """Loading 类组件共享基类（包装器协议 + 动画注册 + 布局）。

    要求子类提供具体的 ``on_animation_frame`` / ``render`` 实现。

    ``token_component`` 指定读取哪一组 ComponentToken：Spin / SimpleLoading /
    DotLoading 各自有 ``size`` / ``color`` / ``mask`` schema，默认尺寸与颜色
    由 ``resolve_component_tokens()`` 派生（主题切换自动跟随）。
    """

    #: 子类覆盖为自身的公开组件名（决定 ComponentToken schema）。
    token_component: str = "Spin"

    # ── 声明式属性（reactive_attr，子类共享）──
    color: Optional[Color] = color_attr(default=None)
    size: Optional[int] = reactive_attr(default=None, invalidates="layout")

    # spinning/overlay_opacity 保留手写 property：setter 含动画副作用 / 值钳制

    def __init__(
        self,
        color: Optional[ColorLike] = None,
        size: Optional[int] = None,
        child: Optional[Component] = None,
        spinning: bool = False,
        overlay_opacity: Optional[float] = None,
        key=None,
    ):
        """
        Args:
            color: 指示器颜色，None 使用主题色
            size: 指示器尺寸，None 使用主题 height_small（渲染时经 effective_size 解析）
            child: 子组件
            spinning: 是否处于加载状态
            overlay_opacity: 加载遮罩不透明度（0–1）；None（默认）表示使用主题
                ``bg_mask`` 自带 alpha，不覆盖主题令牌（审计 F-LO-02 / F-GT-11）
        """
        super().__init__(key=key)

        self.color = color  # type: ignore[assignment]  # setter 自动处理 None → 主题 primary
        self.size = size

        self._child = child
        if child:
            child.parent = self

        self.overlay_opacity = overlay_opacity

        self._spinning = False
        self._animation_active = False

        self.on([EventType.MOUSE_ENTER, EventType.MOUSE_LEAVE], lambda e: self._handle_cursor(e))

        self.spinning = spinning

    # ==================== 属性 ====================

    @property
    def effective_color(self) -> Color:
        """最终生效的颜色（None 时读组件 token，默认 ``primary``，主题切换安全）。"""
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens(self.token_component)["color"])

    @property
    def effective_size(self) -> int:
        """最终生效的加载图标尺寸（用户值优先于组件 token ``size``）。"""
        if self.size is not None:
            return int(self.size)
        return int(resolve_component_tokens(self.token_component)["size"])

    @property
    def child(self) -> Optional[Component]:
        return self._child

    @property
    def virtual_children(self):
        if self._child:
            return [self._child]
        return []

    @property
    def visible(self) -> bool:
        """独立使用时可见性跟随 spinning（spinning=False 即不占位、不绘制）。"""
        if self._child is None:
            return bool(self._visible and getattr(self, "_spinning", False))
        return self._visible

    @visible.setter
    def visible(self, value: bool):
        value = bool(value)
        if getattr(self, "_visible", None) == value:
            return
        self._visible = value
        # 隐藏/显示独立指示器必须重排：不可见时不再占用父容器空间
        self.request_layout()

    @property
    def spinning(self) -> bool:
        return self._spinning

    @spinning.setter
    def spinning(self, value: bool):
        if self._spinning != value:
            self._spinning = value
            if value:
                # 已挂载的独立指示器重新显示时不会再次触发 on_mount。
                self._start_animation()
            else:
                self._stop_animation()
            if self._child is None:
                # 独立指示器的显隐由 spinning 决定，切换到不可见时需要父容器重排
                self.request_layout()
                return
            self.request_repaint()

    @property
    def overlay_opacity(self) -> Optional[float]:
        """遮罩不透明度覆盖值；None 表示使用主题 ``bg_mask`` 自带 alpha。"""
        return self._overlay_opacity

    @overlay_opacity.setter
    def overlay_opacity(self, value: Optional[float]):
        if value is None:
            self._overlay_opacity = None
        else:
            self._overlay_opacity = max(0.0, min(1.0, float(value)))
        self.request_repaint()

    def _mask_color(self) -> Color:
        """加载遮罩颜色：默认读组件 token ``mask``（``bg_mask``），显式覆盖时按其 alpha 缩放。"""
        mask = cast(Color, resolve_component_tokens(self.token_component)["mask"])
        if self._overlay_opacity is None:
            return mask
        return mask.with_alpha(max(0, min(255, int(255 * self._overlay_opacity))))

    # ==================== 动画注册（Animatable 接口） ====================

    def on_mount(self):
        """挂载时按需启动动画：包裹 child 时跟随 spinning，独立使用时始终动画。"""
        should_animate = self._spinning
        if should_animate:
            self._start_animation()

    def on_unmount(self):
        """卸载时自动停止动画并注销（避免帧循环继续推进已卸载组件）。"""
        self._stop_animation()
        super().on_unmount()

    def _start_animation(self):
        if self._animation_active:
            return
        if not should_animate_status():
            # 动效完全关闭（off 档位）：loading 显示**静态指示器**，不注册帧循环
            # （零渲染帧 / 省电）；恢复 full 不自动补播。
            # reduced 档位仍保留旋转（should_animate_status）：不确定态指示器是
            # 状态反馈，非装饰动效（对齐 antd v6 Spin / Flutter preserve）。
            return
        window = self.get_root_window()
        animation_manager = getattr(window, "animation_manager", None)
        if window is not None and animation_manager is not None:
            self._animation_active = True
            animation_manager.register(self)

    def _stop_animation(self):
        if not self._animation_active:
            return
        self._animation_active = False
        window = self.get_root_window()
        animation_manager = getattr(window, "animation_manager", None)
        if window is not None and animation_manager is not None:
            animation_manager.unregister(self)

    def is_animation_active(self) -> bool:
        # 不得混入 visible：AnimationManager 会剪除 is_animation_active() 为假的项，
        # 隐藏一帧即被注销，再显示后不再重新注册（is_animation_paused 白名单失效）。
        return self._animation_active

    def stop(self) -> None:
        """``AnimationManager.finish_all()`` 兜底（运行时切到 ``off`` 档位）。

        立即注销帧循环并落回静态指示器。与 ``_stop_animation`` 的区别：本方法是
        对外契约（``finish_all`` 对非 controller 的 Animatable 调 ``stop()``），
        并且强制重绘一次，清掉停留在中间角度的弧线。

        档位降级时的必要性（AGENTS §8）：档位由 ``full`` 变为 ``off`` 后，
        :meth:`_start_animation` 只会拒绝**新**注册；已注册的循环若无 ``stop()``
        会继续推进，形成"新旧状态并存"——这正是 demo_loading 第 5 节
        "其它指示器在转、点击后启动的那个不转"的另一半成因。
        """
        self._stop_animation()
        self.request_repaint()

    def is_animation_paused(self) -> bool:
        """有效可见性为 False 时暂停（隐藏浮层 / 隐藏容器内的 loading）。

        暂停而非注销：隐藏期间若其他动画驱动帧，本指示器不会被剪枝；再次显示时
        ``AnimationManager`` 从当前进度续播，无需重新注册（``LoadingService.show()``
        不经过 ``_start_animation`` 路径）。

        有效可见性按父链逐帧计算（动画对象数量少，成本可忽略）：自身与全部祖先
        均可见才算可见，因此隐藏 Modal / loading 服务视图内的 Spin 会自动暂停。
        """
        return not self._is_effectively_visible()

    def _is_effectively_visible(self) -> bool:
        """有效可见性：自身及全部祖先（含所属浮层条目）均为可见。"""
        node: Optional[Component] = self
        while node is not None:
            if not getattr(node, "visible", True):
                return False
            node = node.parent
        return True

    # ==================== 命中测试与光标 ====================

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None

        if self._spinning and self._child:
            return self  # spinning 遮罩拦截：阻止事件穿透到被遮罩的 child

        if self._child:
            child_x = x - self._child.offset_x
            child_y = y - self._child.offset_y
            result = self._child.find_component_at(child_x, child_y)
            if result:
                return result

        return self

    def _handle_cursor(self, event):
        if event.type == EventType.MOUSE_LEAVE:
            self.set_cursor(CursorType.ARROW)
        elif self._spinning or (not self._child and self._animation_active):
            self.set_cursor(CursorType.WAIT)

    # ==================== 布局 ====================

    def _indicator_extent(self) -> Tuple[float, float]:
        """无 child 时指示器占位的首选宽高（子类可覆盖，如 DotLoading 高度=圆点直径）。"""
        return (float(self.effective_size), float(self.effective_size))

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._child:
            child_w, child_h = self._child.get_preferred_size()
            return (float(child_w), float(child_h))
        return self._indicator_extent()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._child:
            size = self._child.layout(constraints)
            self._child.set_bounds_internal(0, 0, size[0], size[1])
            self.width = size[0]
            self.height = size[1]
            self.set_bounds_internal(self.offset_x, self.offset_y, self.width, self.height)
            return size

        pref_w, pref_h = self._indicator_extent()
        final_width = max(constraints.min_width, min(pref_w, constraints.max_width))
        final_height = max(constraints.min_height, min(pref_h, constraints.max_height))
        self.set_bounds_internal(self.offset_x, self.offset_y, final_width, final_height)
        return (final_width, final_height)
