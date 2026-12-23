"""
Button 组件 - 基于设计令牌系统
"""

from typing import Callable, Optional, Tuple, Union

from ...core import Color, Font, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves
from ...core.events import EventType
from ...core.logger import logger
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import coerce_color, is_color_literal
from .._component_tokens import button_colors
from .._focus_ring import FocusableMixin, dispatch_click, focus_ring_bounds
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import button_metrics, button_tokens, control_metrics
from .._semantic_colors import resolve_color
from .._wave import WAVE_SPREAD, WaveController
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ButtonColor, ButtonShape, ButtonType, ButtonVariant, ComponentSize
from ..motion import MotionValue, animation_manager_of, lerp_color, motion_curve, motion_duration

_COLOR_TUPLE = Tuple[Optional[Color], Optional[Color], Optional[Color]]


def _lerp_optional_color(begin: Optional[Color], end: Optional[Color], t: float) -> Optional[Color]:
    """可选颜色插值：``None`` 视作全透明（如文字按钮悬停底的淡入/淡出）。"""
    if begin is None and end is None:
        return None
    if begin is None:
        assert end is not None
        return end.with_alpha(int(end.a * max(0.0, min(1.0, t))))
    if end is None:
        return begin.with_alpha(int(begin.a * (1.0 - max(0.0, min(1.0, t)))))
    return lerp_color(begin, end, t)


class _ButtonColorsTransition:
    """按钮状态三色绘制期过渡（antd Button：bg/border/color 过渡 0.2s ease-in-out）。

    可中断：目标状态变化时从当前插值色续播到新目标。动画帧只
    ``request_repaint()``，绝不触发布局（AGENTS §8.7）。
    """

    __slots__ = ("_owner", "_begin", "_target", "_current", "_ctrl", "_curved", "_theme_name")

    def __init__(self, owner: "Button") -> None:
        self._owner = owner
        self._begin: _COLOR_TUPLE = (None, None, None)
        self._target: Optional[_COLOR_TUPLE] = None
        self._current: _COLOR_TUPLE = (None, None, None)
        self._ctrl = AnimationController(0.0)
        self._curved = CurvedAnimation(self._ctrl, Curves.ease_in_out)
        self._ctrl.add_listener(self._on_frame)
        self._theme_name: Optional[str] = None

    def sync(self, target: _COLOR_TUPLE) -> Tuple[Optional[Color], Optional[Color], Color]:
        """对齐目标状态并返回当前显示色；首次同步（挂载/首帧）直接落位。"""
        theme_name = theme_manager.current_theme.name
        if self._target is None:
            self._target = target
            self._current = target
        elif target != self._target:
            if self._theme_name is not None and self._theme_name != theme_name:
                # 主题切换：颜色瞬时切换（不做跨主题过渡，避免首帧仍画旧主题色）
                self._snap(target)
            else:
                self._start(target)
        self._theme_name = theme_name
        bg, border, text = self._current
        if text is None:  # 状态矩阵始终提供文字色；防御性回退
            text = theme_manager.current_theme.text
        return (bg, border, text)

    def _start(self, target: _COLOR_TUPLE) -> None:
        # 时长/曲线在启动期读取 token（主题切换即时生效；动效关闭时长为 0 直接落位）
        duration = motion_duration("base")
        manager = animation_manager_of(self._owner)
        if manager is None or duration <= 0.0:
            self._snap(target)
            return
        self._begin = self._current
        self._target = target
        self._curved._curve = motion_curve("default")
        self._ctrl.duration = duration
        self._ctrl.reset()
        self._ctrl.forward()
        manager.register(self._ctrl)

    def _snap(self, target: _COLOR_TUPLE) -> None:
        self._target = target
        self._current = target
        self.stop()
        self._invalidate()

    def _on_frame(self) -> None:
        target = self._target
        if target is None:
            return
        if self._ctrl.is_animation_active():
            progress = self._curved.value
            begin = self._begin
            self._current = (
                _lerp_optional_color(begin[0], target[0], progress),
                _lerp_optional_color(begin[1], target[1], progress),
                _lerp_optional_color(begin[2], target[2], progress),
            )
        else:
            self._current = target
        self._invalidate()

    def _invalidate(self) -> None:
        self._owner.request_repaint()

    def stop(self) -> None:
        """停止并注销 controller（卸载 / 动效关闭路径；保留 listener 以便复挂载复用）。"""
        self._ctrl.stop()
        manager = animation_manager_of(self._owner)
        if manager is not None:
            manager.unregister(self._ctrl)


class Button(FocusableMixin, Component):
    """按钮组件 - Element Plus 风格状态色（类型 × 常规/悬停/点击/禁用）

    动效：hover / pressed 状态色过渡、loading 图标入场、点击光晕
    （antd Wave；仅 solid / filled 类按钮，``wave=False`` 或动效关闭时不播放）。
    焦点：可聚焦（FocusManager 注册），focus-visible 统一焦点环；
    键盘 Enter / Space 与鼠标点击等价（合成 MOUSE_CLICK 走原有点击回调链）。

    icon-only（对齐 antd）：无文字且仅有 ``icon`` / ``loading`` 时，按钮自动成为
    ``effective_height × effective_height`` 的方形图标按钮，忽略水平内边距与
    文字按钮的紧凑高度；``text`` 非空时仍走普通按钮 / 文字按钮尺寸。
    """

    # ── 声明式属性（reactive_attr）──
    type = reactive_attr(default=ButtonType.DEFAULT, invalidates="repaint", enum=ButtonType)
    block = reactive_attr(default=False, invalidates="layout")
    # 点击光晕开关（antd ConfigProvider.wave 的组件级等价物；纯行为开关，无视觉失效语义）
    wave = reactive_attr(default=True, invalidates=None)
    _icon: Optional[Component]
    _href: Optional[str]


    @property
    def icon(self) -> Optional[Component]:
        """左侧图标插槽（Component；loading 时被旋转指示器替代）。"""
        return self._icon

    @icon.setter
    def icon(self, value: Optional[Component]):
        if value is not None and not isinstance(value, Component):
            raise TypeError(f"Button.icon 必须是 Component 或 None，收到 {type(value).__name__}")
        if self._icon is value:
            return
        old = self._icon
        if old is not None:
            from .icon import Icon

            if isinstance(old, Icon):
                old.set_inherited_size(None)
            self.remove_child(old)
        self._icon = value
        if value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def href(self) -> Optional[str]:
        """链接地址：点击时用系统默认浏览器打开（同时保持普通 on_click 回调可用）。"""
        return self._href

    @href.setter
    def href(self, value: Optional[str]):
        value = str(value) if value is not None else None
        if self._href == value:
            return
        self._href = value
        self.request_repaint()
    # variant 保留手写 property：None 表示由 type 派生，descriptor 的 enum 转换不支持 None
    _variant: Optional[ButtonVariant]

    @property
    def variant(self) -> Optional[ButtonVariant]:
        return self._variant

    @variant.setter
    def variant(self, value: Optional[Union[ButtonVariant, str]]):
        converted = self.convert_enum(value, ButtonVariant) if value is not None else None
        if self._variant == converted:
            return
        self._variant = converted
        self.request_repaint()
    shape = reactive_attr(default=ButtonShape.DEFAULT, invalidates="repaint", enum=ButtonShape)
    color_token = reactive_attr(default=None, invalidates="repaint")
    padding_x: Optional[int] = reactive_attr(default=None, invalidates="layout")
    border_radius: Optional[int] = reactive_attr(default=None, invalidates="repaint")

    # color 接受语义颜色 / 十六进制字符串 / Color；Color 走自定义色板派生
    _custom_color: Optional[Color]
    _danger: bool

    @property
    def color(self) -> Optional[object]:
        return self._custom_color if self._custom_color is not None else self.color_token

    @color.setter
    def color(self, value):
        if isinstance(value, str) and is_color_literal(value):
            value = Color.from_hex(value)
        elif isinstance(value, (tuple, list)):
            value = coerce_color(value)
        if value is not None and self._danger:
            raise ValueError("Button color 与 danger=True 不能同时设置")
        custom = value if isinstance(value, Color) else None
        token: Optional[ButtonColor] = (
            None if custom is not None else (None if value is None else self.convert_enum(value, ButtonColor))
        )
        if self._custom_color == custom and self.color_token == token:
            return
        self._custom_color = custom
        self.color_token = token
        self.request_repaint()

    # text/size/font_size 保留手写 property：setter 含文本测量缓存清理逻辑
    _text: str
    _size: ComponentSize
    _font_size: Optional[int]
    _text_size: Optional[Tuple[int, int]]
    _loading: bool
    _loading_icon: Optional[Component]


    @property
    def loading(self) -> bool:
        """加载态：显示旋转指示器、禁用点击，按钮宽度在加载期间保持稳定。"""
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        value = bool(value)
        if self._loading == value:
            return
        self._loading = value
        icon = self._ensure_loading_icon() if value else self._loading_icon
        if icon is not None:
            icon.spinning = value  # type: ignore[attr-defined]
        if value:
            # 0.3s：占位宽度增长（内容让位）+ 图标 opacity 淡入（绘制期，不触发布局）
            self._loading_motion.set_target(1.0)
        else:
            # 关闭即落位：布局已切回无 loading 槽位，离场位移不做（避免图标残留在新布局外）
            self._loading_motion.snap_to(0.0)
        self.request_layout()

    def _ensure_loading_icon(self) -> Component:
        if self._loading_icon is None:
            from ..feedback.loading import Spin

            # 图标尺寸在创建时读 token；存活期几何由 layout 的 tight 约束逐轮重读
            # （主题 / compact / 组件覆盖切换后不冻结，AGENTS §6）。
            icon = Spin(size=int(button_metrics(self._size)["loading_icon_size"]))
            self._loading_icon = icon
            self.add_child(icon)
        return self._loading_icon

    def _effective_loading_size(self) -> int:
        """onlyIconSize 与 loading 槽同源；loading-only 用显式图标尺寸 > token > Spin 默认。"""
        if self._is_icon_only():
            only_icon = self._effective_only_icon_size()
            if only_icon is not None:
                return only_icon
        return int(button_metrics(self._size)["loading_icon_size"])

    def _is_interaction_blocked(self) -> bool:
        return self._disabled or self._loading

    def _hit_rect(self) -> Tuple[float, float, float, float]:
        """命中矩形（局部坐标）：视觉矩形以中心外扩到至少 24×24（GUIDE_design §3.3）。

        视觉与布局不变，仅命中外扩；solid 高度 ≥24 时 ``expand_hit_rect`` 恒等。
        """
        return expand_hit_rect(0.0, 0.0, float(self.width), float(self.height))

    def find_component_at(self, x: float, y: float):
        """按钮整体命中（loading 指示器不拦截点击）。"""
        if not self.visible or self.width <= 0 or self.height <= 0:
            return None
        if not contains_hit(self._hit_rect(), x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        """窗口绝对坐标命中：换算到局部后按扩大的命中矩形判定。"""
        if self.width <= 0 or self.height <= 0:
            return False
        abs_x, abs_y = self.get_absolute_position()
        return contains_hit(self._hit_rect(), window_mouse_x - abs_x, window_mouse_y - abs_y)

    @property
    def effective_padding_x(self) -> int:
        """最终生效的水平内边距（用户值优先于 size 档位默认值）。"""
        if self.padding_x is not None:
            return int(self.padding_x)
        return control_metrics(self.size, component="Button")["padding_x"]

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, value: str):
        if self._text == value:
            return
        self._text = value
        self._text_size = None
        self.request_layout()  # 文本变化需要重新布局（已包含重绘）

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._text_size = None
        self.request_layout()

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size

    @font_size.setter
    def font_size(self, value: Optional[int]):
        if self._font_size == value:
            return
        self._font_size = value
        self._text_size = None
        self.request_layout()

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self._font_size is not None:
            return int(self._font_size)
        return control_metrics(self._size, component="Button")["font_size"]

    @property
    def effective_height(self) -> int:
        """最终生效的按钮高度（用户值优先于 size 档位默认值，遵循 §17）。"""
        if self.preferred_height is not None:
            return int(self.preferred_height)
        return control_metrics(self._size, component="Button")["height"]

    @property
    def effective_variant(self) -> ButtonVariant:
        """最终外观变体：显式 variant > type 派生 > href 链接 > outlined。"""
        if self.variant is not None:
            return self.variant
        derived = {
            ButtonType.DEFAULT: None,
            ButtonType.PRIMARY: ButtonVariant.SOLID,
            ButtonType.TEXT: ButtonVariant.TEXT,
            ButtonType.DASHED: ButtonVariant.DASHED,
            ButtonType.LINK: ButtonVariant.LINK,
        }[self.type]
        if derived is not None:
            return derived
        if self._href is not None:
            return ButtonVariant.LINK
        return ButtonVariant.OUTLINED

    @property
    def effective_color_token(self) -> ButtonColor:
        """最终语义颜色：danger > 显式 color > type / 链接派生。"""
        if self._custom_color is not None:
            return ButtonColor.PRIMARY
        if self.color_token is not None:
            return self.color_token
        if self._danger:
            return ButtonColor.DANGER
        if self.type is ButtonType.PRIMARY or self.type is ButtonType.LINK:
            return ButtonColor.PRIMARY
        if self.effective_variant is ButtonVariant.LINK:
            return ButtonColor.PRIMARY
        return ButtonColor.DEFAULT

    @property
    def effective_color(self) -> Color:
        """最终生效的基色（用户 Color 优先，其次语义色，动态解析当前主题）。"""
        if self._custom_color is not None:
            return self._custom_color
        if self.effective_color_token is ButtonColor.DEFAULT:
            return theme_manager.current_theme.text
        return resolve_color(None, self.effective_color_token)

    @property
    def effective_border_radius(self) -> int:
        """最终生效的边框圆角（circle / round 优先于 border_radius，遵循 §17）。"""
        if self.shape in (ButtonShape.ROUND, ButtonShape.CIRCLE):
            return self.effective_height // 2
        if self.border_radius is not None:
            return self.border_radius
        return int(button_tokens(self._size)["border_radius"])
    @property
    def danger(self) -> bool:
        """危险按钮（红色语义；与显式 color 互斥）。"""
        return self._danger

    @danger.setter
    def danger(self, value: bool):
        value = bool(value)
        if self._danger == value:
            return
        if value and self.color is not None:
            raise ValueError("Button danger 与显式 color 不能同时设置")
        self._danger = value
        self.request_repaint()

    def __init__(
        self,
        text: str = "Button",
        type: Union[ButtonType, str] = ButtonType.DEFAULT,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        disabled: bool = False,
        variant: Optional[Union[ButtonVariant, str]] = None,
        danger: bool = False,
        shape: Union[ButtonShape, str] = ButtonShape.DEFAULT,
        padding_x: Optional[int] = None,
        font_size: Optional[int] = None,
        height: Optional[int] = None,
        border_radius: Optional[int] = None,
        color: Optional[Union[Color, ButtonColor, str]] = None,
        loading: bool = False,
        icon: Optional[Component] = None,
        block: bool = False,
        href: Optional[str] = None,
        wave: bool = True,
        on_click: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            text: 按钮文本
            type: 语义简写（ButtonType.DEFAULT / PRIMARY / TEXT），派生 color + variant
            size: 组件尺寸（small/medium/large），决定高度/字号/水平内边距的默认值
            disabled: 是否禁用
            variant: 外观变体（outlined/solid/filled/text/dashed/link；None 时由 type 派生）
            danger: 危险按钮（红色；与显式 color 不能同时设置）
            shape: 形状（default/round/circle）
            padding_x: 文字左右内边距（None 使用 size 档位默认值）
            font_size: 字体大小（None 使用 size 档位默认值）
            height: 按钮高度（None 使用 size 档位默认值，遵循 §17 effective_height）
            border_radius: 边框圆角半径（None 时使用主题 border_radius；shape=round 时被覆盖为 effective_height//2）
            color: 语义颜色（default/primary/danger/success/warning/info）或具体 Color/十六进制
            loading: 加载态（旋转指示器 + 禁用点击；加载期间宽度稳定）
            icon: 左侧图标组件（loading 时被旋转指示器替代）
            block: 是否撑满父容器宽度
            href: 链接地址（点击用默认浏览器打开；外观为链接按钮）
            wave: 是否播放点击光晕（antd Wave；仅 solid / filled 类按钮生效，默认 True）
            on_click: 点击回调函数（接收 Event）
        """
        super().__init__(on_click=on_click, **kwargs)

        # 纯内部状态（无 property）
        self._pressed = False
        self._hovered = False
        self._danger = False
        self._text_size = None  # 布局阶段缓存的文本尺寸（render 只读）
        self._custom_color = None
        self._variant = None
        self._loading = False
        self._loading_icon = None
        self._icon = None
        self._href = None
        # 动效（批次 1，绘制期）：状态色过渡 + loading 图标入场（0↔1 进度）
        self._color_transition = _ButtonColorsTransition(self)
        self._loading_motion = MotionValue(self, duration="slow", curve="default")
        # 动效（批次 3，绘制期）：点击光晕（antd Wave；一次性装饰动画，无完成回调语义）
        self._wave_controller = WaveController(self)
        # text/size/font_size setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._text = ""
        self._size = ComponentSize.MEDIUM
        self._font_size = None

        # property 参数走 setter/descriptor（init 阶段 request_repaint/request_layout 有 _is_mounted 守卫，是 no-op）
        self.text = text
        self.type = self.convert_enum(type, ButtonType)
        self.size = self.convert_enum(size, ComponentSize)
        self.disabled = disabled
        self.variant = self.convert_enum(variant, ButtonVariant) if variant is not None else None
        self.shape = self.convert_enum(shape, ButtonShape)
        self.color = color
        self.danger = danger
        # 使用基类 preferred_height 统一尺寸管理（替代与 Component.height 实例属性冲突的 _height）
        self.preferred_height = height
        self.padding_x = padding_x
        self.font_size = font_size
        self.border_radius = border_radius
        self.loading = loading
        self.icon = icon
        self.block = block
        self.href = href
        self.wave = wave

        # 注册鼠标移入事件
        self.on(EventType.MOUSE_ENTER, lambda e: self._handle_mouse_enter(e))
        # 注册鼠标移出事件
        self.on(EventType.MOUSE_LEAVE, lambda e: self._handle_mouse_leave(e))

        # 注册按压视觉反馈（对齐 EP：所有按钮按压均有 :active 反馈，与是否绑定 on_click 无关）
        self.on(EventType.MOUSE_DOWN, lambda e: self._handle_mouse_down(e))
        self.on(EventType.MOUSE_UP, lambda e: self._handle_mouse_up(e))
        # antd 在 click（捕获阶段）播放 wave：合成点击才触发，拖出再松手不播放
        self.on(EventType.MOUSE_CLICK, self._handle_click)
        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin）；Enter / Space 等价点击
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    def _handle_key_down(self, event):
        """键盘激活：Enter / Space 与鼠标点击等价（antd Button 语义）。"""
        if self._is_interaction_blocked() or not hasattr(event, "key"):
            return
        key_name = event.key.key_name.lower()
        if key_name in ("enter", "space"):
            dispatch_click(self)
            event.stop_propagation()

    def _handle_click(self, event):
        """MOUSE_CLICK 入口：播放点击光晕 + 处理 href（antd Wave 的 click 监听等价物）。"""
        self._trigger_wave(event)
        self._handle_href_click(event)

    def _handle_href_click(self, event):
        if self._href is None or self._is_interaction_blocked():
            return
        from ...platform import get_system

        get_system().open_url(self._href)

    def _handle_mouse_enter(self, event):
        """处理鼠标移入事件"""
        if self._loading:
            self.set_cursor(CursorType.WAIT)
        elif self.enabled:
            # ✅ 启用状态：显示手型光标
            self._hovered = True
            self.set_cursor(CursorType.HAND)
            self.request_repaint()
        else:
            # ✅ 禁用状态：显示禁止光标
            self.set_cursor(CursorType.NO)

    def _handle_mouse_leave(self, event):
        """处理鼠标移出事件"""
        self._hovered = False
        self._pressed = False
        self.set_cursor(CursorType.ARROW)  # 恢复默认箭头光标
        self.request_repaint()

    def _handle_mouse_down(self, event):
        """处理鼠标按下事件"""
        if hasattr(event, "mouse") and event.mouse:
            if self.hit_test(event.mouse.x, event.mouse.y) and self.enabled and not self._loading:
                self._pressed = True
                self.request_repaint()

    def _supports_wave(self) -> bool:
        """是否属于会播放波纹的实底按钮（antd ``isUnBorderedButtonVariant`` 取反）。"""
        return self.effective_variant in (ButtonVariant.SOLID, ButtonVariant.FILLED)

    def _wave_color(self) -> Color:
        """光晕颜色：对齐 antd ``getTargetWaveColor``。

        antd 依次读取 ``border-top-color`` → ``border-color`` → ``background-color``，
        取第一个「不是纯白、也不是全透明」的值；都不满足时回退主题 ``primary``。
        这里用同一顺序消费**当前状态色**：边框优先于背景，文字色作为最后兜底
        （antd 的 ``currentcolor`` 即控件文字色）。
        """
        bg, border, text = self._get_state_colors()
        theme = theme_manager.current_theme
        candidates: Tuple[Optional[Color], ...] = (border, bg, text)
        for candidate in candidates:
            if candidate is not None and self._is_valid_wave_color(candidate):
                return candidate
        primary: Color = theme.primary
        return primary

    @staticmethod
    def _is_valid_wave_color(color: Optional[Color]) -> bool:
        """antd ``isValidWaveColor`` 的等价判定：非纯白 / 非全透明才可视。"""
        if color is None or color.a <= 0:
            return False
        return not (color.r >= 255 and color.g >= 255 and color.b >= 255)

    def _trigger_wave(self, event=None) -> bool:
        """触发点击光晕（绘制期；仅 solid / filled 且动效开启时生效）。

        antd 在 ``click``（捕获阶段）播放 wave，因此「按下 → 拖出按钮 → 松开」
        不会出现光晕；这里同样只在合成点击时触发，不再于 mousedown 播放。
        ``disabled`` / ``loading`` 只禁交互，不播放（antd Wave 的 ``disabled`` 参数）。
        """
        if not self.wave or self._is_interaction_blocked() or not self._supports_wave():
            return False
        return self._wave_controller.trigger(
            color=self._wave_color(),
            width=float(self.width),
            height=float(self.height),
        )

    def _handle_mouse_up(self, event):
        """处理鼠标释放事件"""
        if hasattr(event, "mouse") and event.mouse:
            # ✅ 使用 hit_test 进行命中测试（使用窗口坐标）
            if self.hit_test(event.mouse.x, event.mouse.y) and self.enabled and not self._loading and self._pressed:
                # ✅ 点击按钮时清除焦点
                window = self.get_root_window()
                if window is not None:
                    window.focus_manager.clear_focus()

                self._pressed = False
                self.request_repaint()
            elif self._pressed:
                # 鼠标在按钮外释放，也清除 pressed
                self._pressed = False
                self.request_repaint()

    def on_unmount(self):
        # 卸载时停止过渡并注销 controller（保留 listener，复挂载可继续使用）
        self._color_transition.stop()
        self._loading_motion.snap_to(self._loading_motion.target)
        self._wave_controller.dispose()
        super().on_unmount()

    def get_preferred_size(self) -> Tuple[int, int]:
        text_width = self._measure_text_width()
        return self._preferred_from_text_width(text_width)

    def _preferred_from_text_width(self, text_width: int) -> Tuple[int, int]:
        """由文本宽度推导按钮首选尺寸（get_preferred_size 与 layout 共用）"""
        self._sync_icon_size()
        if self._is_icon_only():
            # antd `.ant-btn-icon-only`：无 children 且有 icon / loading 时
            # 宽高都取 controlHeight（用户 height 覆盖时取 effective_height），
            # padding-inline = 0；与 text / link 变体的紧凑文字尺寸互不影响。
            side = self.effective_height
            return (side, side)

        font_size = self.effective_font_size
        padding_x = self.effective_padding_x

        extra = 0
        if self._loading:
            # icon/loading 间距在每次测量 / 布局时读 token（不在构造期快照）
            extra = self._loading_lead_width(text_width)
        elif self._icon is not None:
            extra = self._icon_lead_width(text_width)
        if self.shape is ButtonShape.CIRCLE:
            size = self.effective_height
            return (size, size)
        if self.effective_variant in (ButtonVariant.TEXT, ButtonVariant.LINK):
            padding_y = control_metrics(self._size, component="Button")["padding_y"]
            return (text_width + extra, font_size + padding_y)

        button_width = text_width + padding_x * 2 + extra

        # 最小宽度随 size 档位缩放（DEFAULT 档 = height_default * 1.5，与历史行为一致）
        min_width = int(self.effective_height * 1.5) + extra
        button_width = max(button_width, min_width)

        return (button_width, self.effective_height)

    def _is_icon_only(self) -> bool:
        """是否处于 antd ``icon-only`` 模式（无 children 且有 icon / loading）。"""
        return not str(self.text) and (self._icon is not None or self._loading)

    def _effective_only_icon_size(self) -> Optional[int]:
        """``onlyIconSize`` 的有效值；None 表示未设置、沿用图标自身默认。

        ``0`` 明确表示零视觉迁移：沿用 ``Icon`` 自身默认（默认主题 16，compact 14），
        不把它重解释为按钮字号 ``effective_font_size``（14）。
        """
        only_icon = int(button_tokens(self._size)["only_icon_size"])
        return only_icon if only_icon > 0 else None

    def _sync_icon_size(self) -> None:
        """把 onlyIconSize 只在无文字按钮上派发给 Icon；显式 Icon.size 不被改写。"""
        from .icon import Icon

        icon = self._icon
        if not isinstance(icon, Icon):
            return
        icon.set_inherited_size(
            self._effective_only_icon_size() if self._is_icon_only() else None
        )

    def _icon_size(self) -> Tuple[int, int]:
        """测量、布局、绘制共用的实际图标尺寸（显式 Icon.size > onlyIconSize > 默认）。"""
        self._sync_icon_size()
        icon = self._icon
        if icon is None:
            return (0, 0)
        side = getattr(icon, "size", None)
        if isinstance(side, (int, float)) and side >= 0:
            return (int(side), int(side))
        return (0, 0)

    def _icon_lead_width(self, text_width: int) -> int:
        """图标内容槽宽度：图标宽 + 图标与文字间距。

        文字为空（text_width <= 0）时不保留间距，否则悬停底右侧会多出空白。
        """
        icon_w = self._icon_size()[0]
        if icon_w <= 0:
            return 0
        if text_width > 0:
            return icon_w + int(button_metrics(self._size)["icon_gap"])
        return icon_w

    def _loading_lead_width(self, text_width: int) -> int:
        """loading 指示器槽宽度：指示器宽 + 与文字间距（文字为空时不保留间距）。"""
        metrics = button_metrics(self._size)
        width = self._effective_loading_size()
        if text_width > 0:
            width += int(metrics["loading_gap"])
        return width

    def _measure_text_size(self) -> Tuple[int, int]:
        """测量文本 (宽, 高)：有渲染上下文时精确测量，否则估算（不抛异常）"""
        text_str = str(self.text)
        font_size = self.effective_font_size
        if not text_str:
            return (0, font_size)

        with self.measure_context() as mctx:
            if mctx:
                try:
                    font = Font(size=font_size, weight=int(button_tokens(self._size)["font_weight"]))
                    measured_width, measured_height = mctx.measure_text(text_str, font)
                    return (int(measured_width), int(measured_height))
                except Exception:
                    logger.warning("Button 文本测量失败，回退到估算", exc_info=True)

        return (int(estimate_text_width(text_str, font_size)), font_size)

    def _measure_text_width(self) -> int:
        """使用平台渲染器直接测量文本宽度，失败时回退到估算"""
        return self._measure_text_size()[0]

    def layout(self, constraints) -> Tuple[int, int]:
        """
        重写布局方法，确保按钮宽度由内容决定，不受父容器过度拉伸

        Args:
            constraints: 父级传递的约束

        Returns:
            (width, height) - 按钮的实际尺寸
        """
        # 布局阶段测量文本并缓存（render 只读缓存，不再逐帧平台测量）
        self._text_size = self._measure_text_size()

        # 获取首选大小（基于内容和最小宽度）
        pref_width, pref_height = self._preferred_from_text_width(self._text_size[0])

        # ✅ 关键修复：按钮宽度取首选宽度和约束最小宽度的最大值
        # 但不超过约束最大宽度
        if self.shape is ButtonShape.CIRCLE:
            # 圆形按钮仍需尊重父最小宽度（出口统一 constrain 语义）
            final_width = max(constraints.min_width, min(pref_width, constraints.max_width))
        elif self.block and constraints.max_width != float("inf"):
            final_width = constraints.max_width
        else:
            final_width = max(constraints.min_width, min(pref_width, constraints.max_width))
        final_height = max(constraints.min_height, min(pref_height, constraints.max_height))

        self.width = int(final_width)
        self.height = int(final_height)

        if self._loading:
            icon = self._ensure_loading_icon()
            # loading 图标尺寸 / 间距逐轮读 token（存活实例随主题 / 覆盖刷新）
            icon_size = self._effective_loading_size()
            composite = self._loading_lead_width(self._text_size[0]) + self._text_size[0]
            icon_x = max(0.0, (self.width - composite) / 2)
            icon_y = (self.height - icon_size) / 2
            icon.layout(BoxConstraints.tight(icon_size, icon_size))
            icon.set_bounds_internal(icon_x, icon_y, icon_size, icon_size)
        elif self._icon is not None:
            icon_w, icon_h = self._icon_size()
            composite = self._icon_lead_width(self._text_size[0]) + self._text_size[0]
            icon_x = max(0.0, (self.width - composite) / 2)
            icon_y = (self.height - icon_h) / 2
            self._icon.layout(BoxConstraints.tight(float(icon_w), float(icon_h)))
            self._icon.set_bounds_internal(icon_x, icon_y, icon_w, icon_h)

        return (self.width, self.height)

    def _get_state_colors(self):
        """按状态解析当前颜色 (bg, border, text)，bg/border 可为 None。

        状态优先级：disabled > pressed(active) > hovered > normal。
        颜色矩阵由 ``button_colors`` 统一解析（EP 状态规格，T11 再对齐 AntD）。
        """
        if not self.enabled:
            state = "disabled"
        elif self._pressed:
            state = "active"
        elif self._hovered:
            state = "hover"
        else:
            state = "normal"

        colors = button_colors(
            theme_manager.current_theme,
            self.effective_color_token,
            self.effective_variant.value,
            custom_color=self._custom_color,
            state=state,
        )
        return (colors.bg, colors.border, colors.text)

    def render(self, context: IGraphicsContext):
        """渲染按钮 - 全部使用逻辑像素，渲染层自动转换"""
        # 状态色过渡（绘制期）：目标态由当前交互状态解析，render 只读插值结果
        bg_color, border_color, text_color = self._color_transition.sync(self._get_state_colors())

        theme = theme_manager.current_theme
        # antd `&-loading { opacity: opacityLoading }`：整件（底 / 边框 / 文字 / 图标）
        # 统一降到 65%，不是只淡出 loading 图标。
        loading_opacity = float(theme.opacity_loading) if self._loading else 1.0
        if loading_opacity < 1.0:
            context.save()
            context.set_opacity(loading_opacity)

        # 创建矩形（局部坐标：原点即组件左上角）
        rect = Rect(0, 0, self.width, self.height)

        # 绘制按钮背景（仅当有背景色时；过渡中 alpha=0 的颜色可视作无背景）
        if bg_color is not None and bg_color.a > 0:
            if self.effective_variant in (ButtonVariant.TEXT, ButtonVariant.LINK):
                # 纯文本按钮：悬停/按下显示灰色圆角底，无边框
                context.draw_rectangle(
                    rect,
                    fill_color=bg_color,
                    border_color=None,
                    border_width=0,
                    radius=self.effective_border_radius,
                )
            else:
                # 普通按钮：绘制边框
                context.draw_rectangle(
                    rect,
                    fill_color=bg_color,
                    border_color=border_color,
                    border_width=theme_manager.current_theme.line_width,
                    radius=self.effective_border_radius,  # ✅ §17: 使用 effective 统一出口
                    dash=self.effective_variant is ButtonVariant.DASHED,
                )

        # 点击光晕（antd Wave）：solid / filled 按钮，边框外扩的一圈半透明环 + 渐隐。
        # antd 覆盖层背景为 transparent（矩形内部不着色），故画在文本之前也不遮挡内容。
        if self._wave_controller.is_animating and self._supports_wave():
            self._wave_controller.paint(
                context, self.width, self.height, self.effective_border_radius
            )

        # 绘制文本（尺寸来自布局缓存；未经过布局时用估算，render 不做平台测量）
        text_str = str(self.text)
        font_size = self.effective_font_size
        font = Font(size=font_size, weight=int(button_tokens(self._size)["font_weight"]))

        if self._text_size is not None:
            text_width, text_height = self._text_size
        else:
            text_width, text_height = int(estimate_text_width(text_str, font_size)), font_size

        # loading 图标入场过渡（antd .3s）：占位宽度按进度增长（文字让位），图标 opacity 淡入
        loading_progress = 0.0
        # ✅ 绘制文本（居中；loading 指示器 / icon 与文本组成整体居中）
        if self._loading:
            loading_progress = max(0.0, min(1.0, self._loading_motion.value))
            lead_w = self._loading_lead_width(text_width) * loading_progress
        elif self._icon is not None:
            self._sync_icon_size()
            lead_w = self._icon_lead_width(text_width)
        else:
            lead_w = 0
        content_width = text_width + lead_w
        text_x = (self.width - content_width) // 2 + lead_w
        text_y = (self.height - text_height) // 2
        text_rect = Rect(text_x, text_y, text_width, text_height)

        if self._loading and self._loading_icon is not None:
            if loading_progress > 0.0:
                self._loading_icon.color = text_color  # type: ignore[attr-defined]
                context.save()
                context.set_opacity(loading_progress)
                self._loading_icon.paint(context)
                context.restore()
        elif self._icon is not None:
            self._icon.paint(context)

        context.draw_text(text_str, text_rect, font, text_color)

        if self._href is not None and self._hovered and self.enabled:
            context.draw_line(
                text_x,
                text_y + text_height + 1,
                text_x + text_width,
                text_y + text_height + 1,
                text_color,
                1,
            )

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦时零绘制）
        # 焦点环不受 loading 不透明度影响（antd ``opacity`` 只作用于按钮自身盒模型，
        # focus outline 画在盒外），因此先恢复 opacity 再绘制。
        if loading_opacity < 1.0:
            context.restore()
        self.paint_focus_ring(
            context,
            rect,
            radius=self.effective_border_radius,
            border_width=theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环与点击光晕均在布局矩形外绘制，取二者并集（AGENTS §18）。"""
        left, top, width, height = focus_ring_bounds(self.width, self.height)
        grow = WAVE_SPREAD if self._wave_controller.is_animating else 0.0
        if grow <= 0.0:
            return (left, top, width, height)
        right, bottom = left + width, top + height
        left, top = min(left, -grow), min(top, -grow)
        right, bottom = max(right, self.width + grow), max(bottom, self.height + grow)
        return (left, top, right - left, bottom - top)
