"""Skeleton 子组件与配置对象。

对齐 AntD ``Skeleton.Button / Avatar / Input / Image / Node``；配置对象
（``SkeletonTitleConfig`` / ``SkeletonParagraphConfig`` / ``SkeletonAvatarConfig``）
既接受 dataclass 实例也接受 dict（键校验，未知键抛 ``ValueError``）。

颜色 / 尺寸全部在 layout / render 时从主题与 ``skeleton_metrics`` 动态读取；
``active`` 扫光动画（1.4s 循环高亮带平移）由 ``AnimationController`` 驱动，逐帧
``request_repaint``，不可见时暂停（AGENTS §8.4 / §8.5）。
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Mapping, Optional, Tuple, Union, cast

from ...core import Color, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves
from ...platform.rendering import IGraphicsContext
from .._metrics import avatar_metrics, control_metrics, resolve_component_tokens, skeleton_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import AvatarShape, ButtonShape, ComponentSize
from ..motion import should_animate_status

_RATIO_MAX = 1.0
_IMAGE_SIDE = 96.0
_NODE_DEFAULT_SIDE = 100.0


# ==================== 配置对象 ====================


@dataclass(frozen=True)
class SkeletonTitleConfig:
    """标题占位配置（``width`` <= 1 视为比例，> 1 视为像素）。"""

    width: float = 0.38
    height: Optional[float] = None


@dataclass(frozen=True)
class SkeletonParagraphConfig:
    """段落占位配置（``last_row_width`` 语义同标题 ``width``）。

    ``title_gap`` 是**标题 → 段落首行**的间距（antd ``marginBlockStart: controlHeightSM``，
    与段落内部行距 ``row_gap``（``controlHeightXS``）不同 token）；``None`` 时读
    ``skeleton_metrics()["title_gap"]``。
    """

    rows: int = 3
    row_height: Optional[float] = None
    row_gap: Optional[float] = None
    last_row_width: float = 0.61
    title_gap: Optional[float] = None


@dataclass(frozen=True)
class SkeletonAvatarConfig:
    """头像占位配置（``size=None`` 时回退 ``skeleton_metrics()["avatar_size"]``）。"""

    size: Optional[float] = None
    shape: str = "circle"


def _require_number(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Skeleton {name} 必须是数值，收到 {type(value).__name__}: {value!r}")
    number = float(value)
    if number < 0:
        raise ValueError(f"Skeleton {name} 必须 >= 0，收到 {number!r}")
    return number


def _require_rows(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Skeleton paragraph.rows 必须是 >= 0 的整数，收到 {value!r}")
    return int(value)


def normalize_title(value: Any) -> Optional[SkeletonTitleConfig]:
    """``bool | dict | SkeletonTitleConfig | None`` → 配置对象（False/None → None）。"""
    if value is None or value is False:
        return None
    if value is True:
        return SkeletonTitleConfig()
    if isinstance(value, SkeletonTitleConfig):
        cfg = value
    elif isinstance(value, Mapping):
        unknown = set(value) - {"width", "height"}
        if unknown:
            raise ValueError(f"Unknown Skeleton title key(s): {sorted(unknown)}")
        cfg = SkeletonTitleConfig(**value)
    else:
        raise ValueError(
            "Skeleton.title 只接受 bool / dict / SkeletonTitleConfig，"
            f"收到 {type(value).__name__}"
        )
    _require_number("title.width", cfg.width)
    if cfg.height is not None:
        _require_number("title.height", cfg.height)
    return cfg


def normalize_paragraph(value: Any) -> Optional[SkeletonParagraphConfig]:
    """``bool | dict | SkeletonParagraphConfig | None`` → 配置对象（False/None → None）。"""
    if value is None or value is False:
        return None
    if value is True:
        return SkeletonParagraphConfig()
    if isinstance(value, SkeletonParagraphConfig):
        cfg = value
    elif isinstance(value, Mapping):
        unknown = set(value) - {"rows", "row_height", "row_gap", "last_row_width", "title_gap"}
        if unknown:
            raise ValueError(f"Unknown Skeleton paragraph key(s): {sorted(unknown)}")
        cfg = SkeletonParagraphConfig(**value)
    else:
        raise ValueError(
            "Skeleton.paragraph 只接受 bool / dict / SkeletonParagraphConfig，"
            f"收到 {type(value).__name__}"
        )
    _require_rows(cfg.rows)
    if cfg.row_height is not None:
        _require_number("paragraph.row_height", cfg.row_height)
    if cfg.row_gap is not None:
        _require_number("paragraph.row_gap", cfg.row_gap)
    if cfg.title_gap is not None:
        _require_number("paragraph.title_gap", cfg.title_gap)
    _require_number("paragraph.last_row_width", cfg.last_row_width)
    return cfg


def normalize_avatar(value: Any) -> Optional[SkeletonAvatarConfig]:
    """``bool | dict | SkeletonAvatarConfig | None`` → 配置对象（False/None → None）。"""
    if value is None or value is False:
        return None
    if value is True:
        return SkeletonAvatarConfig()
    if isinstance(value, SkeletonAvatarConfig):
        cfg = value
    elif isinstance(value, Mapping):
        unknown = set(value) - {"size", "shape"}
        if unknown:
            raise ValueError(f"Unknown Skeleton avatar key(s): {sorted(unknown)}")
        cfg = SkeletonAvatarConfig(**value)
    else:
        raise ValueError(
            "Skeleton.avatar 只接受 bool / dict / SkeletonAvatarConfig，"
            f"收到 {type(value).__name__}"
        )
    if cfg.size is not None:
        _require_number("avatar.size", cfg.size)
    if cfg.shape not in ("circle", "square"):
        raise ValueError(f"Skeleton avatar.shape 只接受 circle / square，收到 {cfg.shape!r}")
    return cfg


def resolve_block_width(spec: float, available: float) -> float:
    """把 0-1 比例或像素值解析为实际宽度（受可用宽度夹取）。"""
    if spec <= _RATIO_MAX:
        return max(0.0, available * spec)
    return max(0.0, min(spec, available)) if available > 0 else max(0.0, spec)


# ==================== 扫光动画共享实现 ====================
#
# antd v6 Skeleton active 是「1.4s 渐变扫光」（背景渐变按 progress 平移），
# 不是透明度脉冲。绘制期实现：每个占位块先画基色，再叠加一条按进度平移的
# 渐变高亮带（clip 到占位块圆角），逐帧 request_repaint、绝不 request_layout。
#
# 循环动画暂停协议（AGENTS §8.5 白名单）：不可见（自身或祖先隐藏，如隐藏浮层内）
# 时经 ``_SkeletonScanController.is_animation_paused()`` 暂停——保留注册不推进，
# 再次可见时从当前进度续播，隐藏期间不驱动帧循环。

#: 扫光循环周期（秒）：antd Skeleton ``ant-skeleton-loading 1.4s``。
#: 装饰循环是固定节奏（主题没有 1.4s 对应的 duration token），不随过渡 token 变化。
_SCAN_DURATION = 1.4
#: 高亮带宽度 = 占位块宽度 × 该比例（带比块窄，平移时形成流动高光）
_SCAN_BAND_RATIO = 0.6
#: 高亮色 = 基色向 gradientToColor(fill 15%) 加深的比例（antd 扫光向深色带过渡）
_SCAN_HIGHLIGHT_WEIGHT = 1.0


def _is_effectively_visible(owner: Any) -> bool:
    """有效可见性：自身及全部祖先（含所属浮层条目）均为可见（暂停协议共用）。"""
    node: Any = owner
    while node is not None:
        if not getattr(node, "visible", True):
            return False
        node = getattr(node, "parent", None)
    return True


class _SkeletonScanController(AnimationController):
    """扫光循环控制器：宿主组件有效不可见时暂停（隐藏时不驱动帧）。"""

    def __init__(self, owner: Any, duration: float = _SCAN_DURATION):
        super().__init__(duration)
        self._owner = owner

    def is_animation_paused(self) -> bool:
        """循环动画白名单：隐藏期间保留注册、不推进，可见后从当前进度续播。"""
        return not _is_effectively_visible(self._owner)


class _SkeletonScan:
    """Skeleton ``active`` 扫光动画共享 mixin（Skeleton 与各占位子组件共用）。

    生命周期：``on_mount`` / ``active=True`` 时 attach；``active=False`` /
    ``on_unmount`` 时 detach；卸载后保留 controller 供复挂载复用（listener 不注销）。
    """

    if TYPE_CHECKING:  # 由 Component 提供（mixin 与 Component 组合使用）

        def get_root_window(self) -> Any: ...

        def request_repaint(self) -> None: ...

    def _init_scan_state(self) -> None:
        self._scan_ctrl: Optional[_SkeletonScanController] = None
        self._scan_curve: Optional[CurvedAnimation] = None
        self._scan_attached = False

    def _scan_attach(self) -> None:
        if self._scan_attached:
            return
        if not should_animate_status():
            # 动效完全关闭（off 档位）：装饰循环直接不播放（静态占位）。
            # reduced 档位仍保留扫光：Skeleton 表示"内容正在加载"，属状态反馈
            # （对齐 antd v6 Skeleton 未接入 genNoMotionStyle）。
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        if am is None:
            return
        if self._scan_ctrl is None:
            ctrl = _SkeletonScanController(self, _SCAN_DURATION)
            # 扫光带匀速平移（antd keyframes 的分段 ease 在循环相位上等价于匀速推进）
            self._scan_curve = CurvedAnimation(ctrl, Curves.ease)
            ctrl.add_listener(self._on_scan_frame)
            ctrl.repeat(times=0, auto_reverse=False)
            self._scan_ctrl = ctrl
        self._scan_ctrl.reset()
        self._scan_ctrl.forward()
        am.register(self._scan_ctrl)
        self._scan_attached = True

    def _scan_detach(self) -> None:
        if not self._scan_attached:
            return
        self._scan_attached = False
        ctrl = self._scan_ctrl
        if ctrl is None:
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        ctrl.stop()
        if am is not None:
            am.unregister(ctrl)

    def _on_scan_frame(self) -> None:
        """逐帧声明失效：分层渲染下脏标记只能由组件主动上报（AGENTS §8.5）。"""
        self.request_repaint()

    def _scan_progress(self) -> float:
        """当前扫光进度（0..1 循环相位）；未播放时为 0（静态占位）。"""
        if not self._scan_attached or self._scan_curve is None:
            return 0.0
        return max(0.0, min(1.0, float(self._scan_curve.value)))

    # ── 绘制（基色 + 扫光带）──

    def _block_color(self, token: str = "bg") -> Color:
        """占位块基色（render 时动态读组件 token，主题切换安全）。"""
        return cast(Color, resolve_component_tokens("Skeleton")[token])

    def _draw_block(
        self,
        context: IGraphicsContext,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        radius: Optional[float] = None,
        token: str = "bg",
    ) -> None:
        """绘制占位块：基色圆角矩形 + （active 时）clip 到圆角的渐变扫光带。"""
        if w <= 0 or h <= 0:
            return
        if radius is None:
            radius = min(skeleton_metrics()["block_radius"], h / 2)
        base = self._block_color(token)
        context.draw_rectangle(Rect(x, y, w, h), fill_color=base, radius=radius)
        self._draw_scan_band(context, x, y, w, h, radius, base)

    def _draw_scan_band(
        self,
        context: IGraphicsContext,
        x: float,
        y: float,
        w: float,
        h: float,
        radius: float,
        base: Color,
    ) -> None:
        """按扫光进度平移高亮带（绘制期；clip 到占位块圆角）。"""
        if not self._scan_attached:
            return
        band_w = max(1.0, w * _SCAN_BAND_RATIO)
        # 相位 0：带完全在块左侧外部；相位 1：带完全移出右侧 → 无缝循环
        left = x - band_w + self._scan_progress() * (w + band_w)
        if left >= x + w or left + band_w <= x:
            return
        highlight = base.mix(resolve_component_tokens("Skeleton")["highlight"], _SCAN_HIGHLIGHT_WEIGHT)
        transparent = highlight.with_alpha(0)
        path = context.create_path()
        try:
            path.add_rect(Rect(x, y, w, h), radius=radius)
            context.save_clip()
            try:
                context.clip_path(path)
                context.draw_gradient_rect(
                    Rect(left, y, band_w, h),
                    colors=[transparent, highlight, transparent],
                    horizontal=True,
                )
            finally:
                context.restore_clip()
        finally:
            path.dispose()


# ==================== 子组件基类 ====================


class _SkeletonPart(_SkeletonScan, Component):
    """骨架占位子组件基类：纯展示（不参与命中），支持 ``active`` 扫光。"""

    def __init__(self, active: bool = False, **kwargs):
        super().__init__(**kwargs)
        self._init_scan_state()
        self._active = False
        self.active = active

    @property
    def active(self) -> bool:
        return self._active

    @active.setter
    def active(self, value: bool):
        value = bool(value)
        if self._active == value:
            return
        self._active = value
        if value:
            self._scan_attach()
        else:
            self._scan_detach()
        self.request_repaint()

    def on_mount(self):
        if self._active:
            self._scan_attach()

    def on_unmount(self):
        self._scan_detach()
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        return None


class SkeletonButton(_SkeletonPart):
    """按钮占位：高度跟随 ``size`` 档位，``block=True`` 撑满可用宽度。"""

    block = reactive_attr(default=False, invalidates="layout")
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    shape = reactive_attr(default=ButtonShape.DEFAULT, invalidates="repaint", enum=ButtonShape)

    def __init__(
        self,
        active: bool = False,
        block: bool = False,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        shape: Union[ButtonShape, str] = ButtonShape.DEFAULT,
        **kwargs,
    ):
        super().__init__(active=active, **kwargs)
        self.block = block
        self.size = self.convert_enum(size, ComponentSize)
        self.shape = self.convert_enum(shape, ButtonShape)

    def _measure(self, available_width: float) -> Tuple[float, float]:
        height = float(control_metrics(self.size, component="Skeleton")["height"])
        if self.shape == ButtonShape.CIRCLE:
            return height, height
        if self.block and available_width > 0:
            return available_width, height
        return height * 2, height

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._measure(_NODE_DEFAULT_SIDE * 2)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        w, h = self._measure(constraints.max_width)
        self.width, self.height = constraints.constrain(w, h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self.shape == ButtonShape.CIRCLE:
            radius = self.height / 2
        elif self.shape == ButtonShape.ROUND:
            radius = self.height / 2
        else:
            radius = None
        self._draw_block(context, 0, 0, self.width, self.height, radius=radius)


class SkeletonAvatar(_SkeletonPart):
    """头像占位：``size`` 接受三档枚举 / 数值。"""

    shape = reactive_attr(default=AvatarShape.CIRCLE, invalidates="repaint", enum=AvatarShape)

    def __init__(
        self,
        active: bool = False,
        size: Union[ComponentSize, str, int, float] = ComponentSize.MEDIUM,
        shape: Union[AvatarShape, str] = AvatarShape.CIRCLE,
        **kwargs,
    ):
        super().__init__(active=active, **kwargs)
        # size setter 的相等守卫读取 _size_value，super 后、setter 前初始化
        self._size_value: Union[ComponentSize, float] = ComponentSize.MEDIUM
        if isinstance(size, (int, float)) and not isinstance(size, bool):
            self.size = float(size)
        else:
            self.size = self.convert_enum(size, ComponentSize)
        self.shape = self.convert_enum(shape, AvatarShape)

    @property
    def size(self) -> Union[ComponentSize, float]:
        return self._size_value

    @size.setter
    def size(self, value: Union[ComponentSize, str, int, float]):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if value <= 0:
                raise ValueError(f"SkeletonAvatar.size 必须 > 0，收到 {value!r}")
            converted: Union[ComponentSize, float] = float(value)
        else:
            converted = self.convert_enum(value, ComponentSize)
        if self._size_value == converted:
            return
        self._size_value = converted
        self.request_layout()

    def effective_size(self) -> float:
        if isinstance(self._size_value, ComponentSize):
            return float(avatar_metrics(self._size_value)["size"])
        return float(self._size_value)

    def get_preferred_size(self) -> Tuple[float, float]:
        side = self.effective_size()
        return side, side

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        side = self.effective_size()
        self.width, self.height = constraints.constrain(side, side)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self.shape == AvatarShape.CIRCLE:
            radius = self.height / 2
        else:
            radius = None
        self._draw_block(context, 0, 0, self.width, self.height, radius=radius)


class SkeletonInput(_SkeletonPart):
    """输入框占位。"""

    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)

    def __init__(
        self,
        active: bool = False,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        **kwargs,
    ):
        super().__init__(active=active, **kwargs)
        self.size = self.convert_enum(size, ComponentSize)

    def get_preferred_size(self) -> Tuple[float, float]:
        height = float(control_metrics(self.size, component="Skeleton")["height"])
        return height * 4, height

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        height = float(control_metrics(self.size, component="Skeleton")["height"])
        width = height * 4
        if constraints.max_width < width:
            width = constraints.max_width
        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        self._draw_block(context, 0, 0, self.width, self.height)


class SkeletonImage(_SkeletonPart):
    """图片占位：96x96 圆角块。"""

    def get_preferred_size(self) -> Tuple[float, float]:
        return _IMAGE_SIDE, _IMAGE_SIDE

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(_IMAGE_SIDE, _IMAGE_SIDE)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        self._draw_block(context, 0, 0, self.width, self.height)


class SkeletonNode(_SkeletonPart):
    """自定义节点占位：在占位块上叠加 ``child``（如图标）。

    ``width`` / ``height`` 是构造参数；属性访问用 ``node_width`` / ``node_height``
    （基类 ``width`` / ``height`` 是布局结果，不得同名覆盖）。
    """

    node_width = reactive_attr(default=_NODE_DEFAULT_SIDE, invalidates="layout")
    node_height = reactive_attr(default=_NODE_DEFAULT_SIDE, invalidates="layout")

    def __init__(
        self,
        child: Optional[Component] = None,
        active: bool = False,
        width: Optional[float] = None,
        height: Optional[float] = None,
        **kwargs,
    ):
        super().__init__(active=active, **kwargs)
        self._child = child
        self.node_width = float(width) if width is not None else _NODE_DEFAULT_SIDE
        self.node_height = float(height) if height is not None else _NODE_DEFAULT_SIDE
        if self.node_width <= 0 or self.node_height <= 0:
            raise ValueError("SkeletonNode.width / height 必须 > 0")
        if child is not None:
            self.add_child(child)

    @property
    def child(self) -> Optional[Component]:
        return self._child

    def get_preferred_size(self) -> Tuple[float, float]:
        return self.node_width, self.node_height

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(self.node_width, self.node_height)
        if self._child is not None:
            inner = BoxConstraints(0, self.width, 0, self.height)
            child_w, child_h = self._child.layout(inner)
            self._child.set_bounds_internal(
                (self.width - child_w) / 2, (self.height - child_h) / 2, child_w, child_h
            )
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        self._draw_block(context, 0, 0, self.width, self.height, token="control_bg")
        if self._child is not None:
            self._child.paint(context)


__all__ = [
    "SkeletonTitleConfig",
    "SkeletonParagraphConfig",
    "SkeletonAvatarConfig",
    "SkeletonButton",
    "SkeletonAvatar",
    "SkeletonInput",
    "SkeletonImage",
    "SkeletonNode",
    "normalize_title",
    "normalize_paragraph",
    "normalize_avatar",
    "resolve_block_width",
]
