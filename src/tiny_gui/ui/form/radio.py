"""
Radio 单选按钮组件
支持单选组，同一组内只能选中一个
"""

from typing import Callable, List, Optional, Tuple, Union, cast

from ...core import Color, Curves, Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FocusableMixin
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import radio_metrics, resolve_component_tokens
from .._semantic_colors import make_variants
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import (
    ComponentSize,
    CrossAxisAlignment,
    MainAxisAlignment,
    MainAxisSize,
    RadioButtonStyle,
    RadioOptionType,
)
from ..layouts import Column
from ..motion import MotionValue, dispose_motion_values, lerp_color, revive_motion_values

# antd v6 Radio 规格：dot ``scale(0→1)`` 0.3s ease-in-out-circ；
# 圆环边框 0.2s（motionDurationMid）。时长读主题 token（slow / base）。


class RadioGroup(Column):
    """
    单选按钮组容器 - 管理一组 Radio 的互斥选中状态

    用法：
        group = RadioGroup(value="a", children=[
            Radio(text="选项A", value="a"),
            Radio(text="选项B", value="b"),
            Radio(text="选项C", value="c"),
        ])

        # 获取当前选中值
        group.value  # "a"

        # 设置选中值
        group.value = "b"

    支持向子 Radio 级联默认样式：
        RadioGroup(size="small", dot_size=16, font_size=14, color=Color(22, 119, 255), children=[...])
    """

    # ── 声明式属性（reactive_attr）──
    dot_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    color: Optional[Color] = color_attr(default=None)

    # value 保留手写 property：setter 含子项同步 + on_change 回调
    # 例外：super().__init__() 内 _FlexContainer 会调用重写的 self.add_child()，
    # 其读取 _group_value 同步子项选中态，必须前置初始化
    _group_value: Optional[str]
    # size 保留手写 property：Optional 枚举（None = 子项各自使用 DEFAULT 档），
    # descriptor 的 enum 转换不支持 None
    _group_size: Optional[ComponentSize]

    def __init__(
        self,
        value=None,
        on_change: Optional[Callable] = None,
        size: Optional[Union[ComponentSize, str]] = None,
        dot_size: Optional[int] = None,
        font_size: Optional[int] = None,
        color: Optional[ColorLike] = None,
        spacing: Optional[int] = None,
        children: Optional[List[Component]] = None,
        options: Optional[List[Union[str, dict]]] = None,
        option_type: Union[RadioOptionType, str] = RadioOptionType.DEFAULT,
        button_style: Union[RadioButtonStyle, str] = RadioButtonStyle.OUTLINE,
        main_axis_align: Union[MainAxisAlignment, str] = MainAxisAlignment.START,
        cross_axis_align: Optional[Union[CrossAxisAlignment, str]] = None,
        main_axis_size: Optional[Union[MainAxisSize, str]] = None,
        padding: int = 0,
        key=None,
    ):
        # 例外：super().__init__() 内 _FlexContainer 会调用重写的 self.add_child()，
        # 其读取 _group_value 同步子项选中态，必须前置初始化
        self._group_value = value
        self._group_option_type = self.convert_enum(option_type, RadioOptionType)
        self._group_button_style = self.convert_enum(button_style, RadioButtonStyle)
        all_children: List[Component] = self._options_to_children(options) + list(children or [])

        super().__init__(
            children=all_children,
            spacing=spacing if spacing is not None else theme_manager.current_theme.spacing_xs,
            main_axis_align=main_axis_align,
            cross_axis_align=cross_axis_align,
            main_axis_size=main_axis_size,
            padding=padding,
            key=key,
        )
        # 未显式传 spacing 时（默认 None）跟随主题 spacing_xs；显式值不随主题改写
        self._spacing_explicit = spacing is not None

        # 纯内部状态（无 property）
        self._on_change = on_change
        # size 保留手写 property：setter 有相等性守卫（守卫会先读字段），
        # super 后、首次 setter 赋值前初始化
        self._group_size = None
        self.size = self.convert_enum(size, ComponentSize) if size is not None else None
        self.dot_size = dot_size
        self.font_size = font_size
        self.color = color  # type: ignore[assignment]
    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        """主题切换：未显式指定 spacing 时重读主题间距。"""
        if not self._spacing_explicit:
            self.spacing = theme_manager.current_theme.spacing_xs
            self.request_layout()

    @staticmethod
    def _options_to_children(options: Optional[List[Union[str, dict]]]) -> List[Component]:
        children: List[Component] = []
        for option in options or []:
            if isinstance(option, str):
                children.append(Radio(text=option, value=option))
            elif isinstance(option, dict):
                unknown = set(option) - {"label", "value", "disabled", "button"}
                if unknown:
                    raise ValueError(f"RadioGroup options 字典不支持键: {sorted(unknown)}")
                if "label" not in option:
                    raise ValueError("RadioGroup options 字典必须包含 'label'")
                radio_cls = RadioButton if option.get("button") else Radio
                children.append(
                    radio_cls(
                        text=str(option["label"]),
                        value=option.get("value", option["label"]),
                        disabled=bool(option.get("disabled", False)),
                    )
                )
            else:
                raise TypeError(
                    f"RadioGroup options 只接受 str 或 {{label, value, disabled}} 字典，收到 {type(option).__name__}"
                )
        return children

    @property
    def option_type(self) -> RadioOptionType:
        """组级外观（default 圆点 / button 按钮式）。"""
        return self._group_option_type

    @option_type.setter
    def option_type(self, value: Union[RadioOptionType, str]):
        converted = self.convert_enum(value, RadioOptionType)
        if self._group_option_type == converted:
            return
        self._group_option_type = converted
        self.request_layout()
        self.request_repaint()

    @property
    def button_style(self) -> RadioButtonStyle:
        """按钮式的选中样式（outline / solid）。"""
        return self._group_button_style

    @button_style.setter
    def button_style(self, value: Union[RadioButtonStyle, str]):
        converted = self.convert_enum(value, RadioButtonStyle)
        if self._group_button_style == converted:
            return
        self._group_button_style = converted
        self.request_repaint()

    @property
    def size(self) -> Optional[ComponentSize]:
        """组级 size 档位（None 表示子 Radio 各自使用 DEFAULT 档）。"""
        return self._group_size

    @size.setter
    def size(self, val: Optional[Union[ComponentSize, str]]):
        converted = self.convert_enum(val, ComponentSize) if val is not None else None
        if self._group_size == converted:
            return
        self._group_size = converted
        # 子 Radio 的首选尺寸随档位变化，整组重新布局
        self.request_layout()

    @property
    def value(self):
        return self._group_value

    @value.setter
    def value(self, val):
        """程序化设置选中值：同步子项，不触发用户变化回调。"""
        if self._group_value != val:
            self._group_value = val
            self._sync_children()

    @property
    def on_change(self) -> Optional[Callable]:
        """选中值变化回调（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable]):
        self._on_change = value

    def _sync_children(self):
        for child in self._children:
            if isinstance(child, Radio):
                child.checked = child.value == self._group_value

    def _on_radio_select(self, radio_value):
        """由子 Radio 用户点击时调用（此处通知一次组级回调）。"""
        if self._group_value == radio_value:
            return
        self._group_value = radio_value
        self._sync_children()
        if self._on_change is not None:
            self._on_change(radio_value)

    def _move_selection(self, focused: "Radio", step: int) -> None:
        """方向键在组内移动选中项：跳过禁用项，焦点与选中同步移动（antd 语义）。

        键事件只派发到焦点组件（FocusManager 直投，不冒泡），因此方向键处理
        入口在 :class:`Radio`，组级选择语义仍由 RadioGroup 统一维护。
        """
        radios = [child for child in self._children if isinstance(child, Radio)]
        if not radios:
            return
        try:
            index = radios.index(focused)
        except ValueError:
            index = 0
        count = len(radios)
        for offset in range(1, count + 1):
            target = radios[(index + step * offset) % count]
            if not target.enabled:
                continue
            target.request_focus()
            target._select()
            return

    def add_child(self, child):
        super().add_child(child)
        if isinstance(child, Radio):
            if self._group_value is not None:
                child.checked = child.value == self._group_value

    def insert_child(self, index: int, child):
        super().insert_child(index, child)
        if isinstance(child, Radio):
            if self._group_value is not None:
                child.checked = child.value == self._group_value


class Radio(FocusableMixin, Component):
    """
    单选按钮组件

    特性：
    - 圆形指示器，选中时内部填充
    - 通过 RadioGroup 管理互斥选中（Radio 作为 RadioGroup 的直接子组件）
    - 支持禁用状态
    - 支持自定义颜色
    - 支持自定义指示器大小（dot_size）和字体大小（font_size）
    - 当作为 RadioGroup 子组件时，dot_size/font_size/color 默认继承自 RadioGroup

    用法：
        # 使用 RadioGroup（推荐）
        RadioGroup(value="a", children=[
            Radio(text="选项A", value="a"),
            Radio(text="选项B", value="b"),
        ])

        # 独立使用（无组）
        Radio(text="独立选项", on_change=lambda v: print(v))
    """


    # ── 声明式属性（reactive_attr）──
    value = reactive_attr(default="", invalidates="repaint")
    text = reactive_attr(default="", invalidates="layout")
    dot_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    color: Optional[Color] = color_attr(default=None)

    # checked 保留手写 property：setter 驱动圆点缩放 / 边框色过渡
    _checked: bool
    _hovered: bool
    _pressed: bool
    # 绘制期状态过渡进度（只重绘，不重排）
    _dot_progress: MotionValue
    _border_progress: MotionValue
    _motion_values: List[MotionValue]

    @property
    def checked(self) -> bool:
        """是否选中（改变时驱动圆点缩放与边框色过渡）。"""
        return self._checked

    @checked.setter
    def checked(self, value: bool):
        value = bool(value)
        if self._checked == value:
            return
        self._checked = value
        self._sync_motion_targets()
        self.request_repaint()

    def _sync_motion_targets(self) -> None:
        """同步绘制期进度目标：dot 0→1（0.3s ease-in-out-circ）+ 边框 0.2s。

        按钮式外观不使用圆点 / 圆环（render 早退），直接落位、不注册动画帧。
        """
        if self._effective_button():
            self._dot_progress.snap_to(1.0 if self._checked else 0.0)
            self._border_progress.snap_to(1.0 if self._checked else 0.0)
            return
        if self._checked:
            self._dot_progress.set_target(1.0)
        else:
            # 取消选中：圆点立即收起（antd 无退场动画，避免停在中间态）
            self._dot_progress.snap_to(0.0)
        self._border_progress.set_target(1.0 if self._checked else 0.0)

    # size 保留手写 property：Optional 枚举（None = 从 RadioGroup 继承），
    # descriptor 的 enum 转换不支持 None
    _size: Optional[ComponentSize]

    @property
    def on_change(self) -> Optional[Callable[[bool], None]]:
        """选中状态变化回调（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[bool], None]]):
        self._on_change = value

    def __init__(
        self,
        text: str = "",
        value: Optional[str] = None,
        checked: bool = False,
        on_change: Optional[Callable[[bool], None]] = None,
        disabled: bool = False,
        color: Optional[ColorLike] = None,
        size: Optional[Union[ComponentSize, str]] = None,
        dot_size: Optional[int] = None,
        font_size: Optional[int] = None,
        button_style: Optional[Union[RadioButtonStyle, str]] = None,
        **kwargs,
    ):
        """
        Args:
            text: 标签文本
            value: 选项值（仅 None 时回退到 text；""/0/False 等假值按原值保留）
            checked: 是否选中
            on_change: 选中状态变化回调（用户操作传入 True）
            disabled: 是否禁用
            color: 主色（None 时从 RadioGroup 或默认值继承）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large；None 时从 RadioGroup 继承或 DEFAULT 档）
            dot_size: 圆形指示器尺寸（None 时按 size 档位取主题值；组级 dot_size 优先于档位）
            font_size: 标签字体大小（None 时按 size 档位取主题值；组级 font_size 优先于档位）
            button_style: 按钮式外观（None 时继承 RadioGroup.button_style，默认 outline）
        """
        super().__init__(disabled=disabled, **kwargs)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin，on_mount 注册）
        self._init_focusable()

        # 纯内部状态（无 property）
        self._hovered = False
        self._pressed = False
        self._on_change = on_change
        self._button = False
        self._button_style = (
            self.convert_enum(button_style, RadioButtonStyle) if button_style is not None else None
        )
        # size 保留手写 property：setter 有相等性守卫（守卫会先读字段），
        # super 后、首次 setter 赋值前初始化（None = 从组继承）
        self._size = None

        # property/descriptor 参数走 setter
        self.color = color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize) if size is not None else None
        self.dot_size = dot_size
        self.font_size = font_size
        self.value = value if value is not None else text
        # checked 手写 property：首次赋值前初始化依赖字段与过渡进度。
        # 初始选中态由 setter 落位（未挂载 → MotionValue 直接跳终值）。
        # dot 0.3s ease-in-out-circ（slow）/ 边框 0.2s（base）
        self._checked = False
        self._dot_progress = MotionValue(
            self,
            initial=0.0,
            duration="slow",
            curve=Curves.ease_in_out_circ,
        )
        self._border_progress = MotionValue(self, initial=0.0, duration="base")
        self._motion_values = [self._dot_progress, self._border_progress]
        self.checked = checked
        self.text = text

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        # 键盘激活：Space 选中；RadioGroup 内方向键移动选中项（antd 语义）
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    def _effective_button(self) -> bool:
        """按钮式外观：RadioButton 自身或 RadioGroup.option_type="button"。"""
        if self._button:
            return True
        return isinstance(self.parent, RadioGroup) and (
            self.parent.option_type is RadioOptionType.BUTTON
        )

    def effective_button_style(self) -> RadioButtonStyle:
        """按钮选中样式：自身 > RadioGroup > outline。"""
        if self._button_style is not None:
            return self._button_style
        if isinstance(self.parent, RadioGroup):
            return self.parent.button_style
        return RadioButtonStyle.OUTLINE

    def _resolve_size(self) -> ComponentSize:
        """解析生效的 size 档位：自身 size > RadioGroup 组级 size > DEFAULT。"""
        if self._size is not None:
            return self._size
        if isinstance(self.parent, RadioGroup) and self.parent._group_size is not None:
            return self.parent._group_size
        return ComponentSize.MEDIUM

    @property
    def size(self) -> Optional[ComponentSize]:
        """自身 size 档位（None 表示从 RadioGroup 继承）。"""
        return self._size

    @size.setter
    def size(self, value: Optional[Union[ComponentSize, str]]):
        converted = self.convert_enum(value, ComponentSize) if value is not None else None
        if self._size == converted:
            return
        self._size = converted
        self.request_layout()

    @property
    def effective_dot_size(self) -> int:
        """最终生效的圆点尺寸（用户值 > 组值 > size 档位主题值）。"""
        if self.dot_size is not None:
            return int(self.dot_size)
        if isinstance(self.parent, RadioGroup) and self.parent.dot_size is not None:
            return int(self.parent.dot_size)
        return radio_metrics(self._resolve_size())["dot_size"]

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值 > 组值 > size 档位主题值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        if isinstance(self.parent, RadioGroup) and self.parent.font_size is not None:
            return int(self.parent.font_size)
        return radio_metrics(self._resolve_size())["font_size"]

    @property
    def effective_color(self) -> Color:
        """最终生效的主色（用户值 > 组值 > 组件 token ``checked_bg``）。"""
        if self.color is not None:
            return self.color
        if isinstance(self.parent, RadioGroup) and self.parent.color is not None:
            return self.parent.color
        return cast(Color, resolve_component_tokens("Radio", self._resolve_size())["checked_bg"])

    @property
    def effective_hover_color(self) -> Color:
        """选中态悬停色：自定义主色按 AntD 色板派生，否则组件 token ``checked_bg_hover``。"""
        theme = theme_manager.current_theme
        if self.color is not None or (
            isinstance(self.parent, RadioGroup) and self.parent.color is not None
        ):
            return make_variants(self.effective_color, theme=theme).hover
        return cast(Color, resolve_component_tokens("Radio", self._resolve_size())["checked_bg_hover"])

    def _handle_mouse_enter(self, event):
        if self.enabled:
            self._hovered = True
            self.set_cursor(CursorType.HAND)
            self.request_repaint()
        else:
            self.set_cursor(CursorType.NO)

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._pressed = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_down(self, event):
        if self.enabled:
            self.request_focus()
            self._pressed = True
            self.request_repaint()

    def _handle_mouse_up(self, event):
        if self.enabled and self._pressed:
            self._pressed = False
            self._select()
            self.request_repaint()

    def _select(self) -> None:
        """选中自身并通知 RadioGroup / on_change（鼠标点击与键盘共用）。"""
        if not self.checked:
            self.checked = True
            parent = self.parent
            if isinstance(parent, RadioGroup):
                parent._on_radio_select(self.value)
            if self._on_change is not None:
                self._on_change(True)

    def _handle_key_down(self, event):
        """键盘激活：Space 选中；RadioGroup 内方向键移动选中项（antd 语义）。"""
        if not self.enabled or event.target is not self:
            return
        key = getattr(event, "key", None)
        name = key.key_name if key is not None else ""
        if name == "Space":
            self._select()
            event.stop_propagation()
            return
        if name in ("ArrowLeft", "ArrowUp", "ArrowRight", "ArrowDown"):
            parent = self.parent
            if isinstance(parent, RadioGroup):
                step = 1 if name in ("ArrowRight", "ArrowDown") else -1
                parent._move_selection(self, step)
                event.stop_propagation()

    def _label_width(self, fs: int) -> float:
        if not self.text:
            return 0.0
        chinese_chars = sum(1 for c in self.text if "\u4e00" <= c <= "\u9fff")
        other_chars = len(self.text) - chinese_chars
        return chinese_chars * fs + other_chars * (fs * 0.6)

    def get_preferred_size(self) -> Tuple[float, float]:
        fs = self.effective_font_size
        if self._effective_button():
            pad_x = int(radio_metrics(self._resolve_size())["button_padding_x"])
            return (self._label_width(fs) + pad_x * 2, float(max(fs + 12, 28)))
        dot = self.effective_dot_size
        label_gap = radio_metrics(self._resolve_size())["label_gap"]
        h: float = max(dot, fs + 4)
        w: float = dot
        if self.text:
            w += label_gap + self._label_width(fs) + label_gap
        return (float(w), float(h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        theme = theme_manager.current_theme
        tokens = resolve_component_tokens("Radio", self._resolve_size())
        fs = self.effective_font_size
        if self._effective_button():
            has_custom = self.color is not None or (
                isinstance(self.parent, RadioGroup) and self.parent.color is not None
            )
            color = (
                self.effective_color if has_custom else tokens["button_checked_bg"]
            )
            variants = make_variants(self.effective_color, theme=theme) if has_custom else None
            active_color = (
                variants.active if variants is not None else tokens["button_checked_bg_active"]
            )
            solid = self.effective_button_style() is RadioButtonStyle.SOLID
            if not self.enabled:
                # 禁用态仍须可辨选中状态：选中项用更深一档填充，避免与未选中完全相同
                bg = (
                    tokens["button_disabled_checked_bg"]
                    if self.checked
                    else tokens["button_disabled_bg"]
                )
                border = tokens["button_disabled_border"]
                text_color = tokens["button_disabled_text"]
            elif self.checked:
                if solid:
                    if self._pressed:
                        bg = active_color
                    elif self._hovered and not has_custom:
                        bg = tokens["button_solid_hover_bg"]
                    else:
                        bg = color
                    border = bg
                    text_color = tokens["button_checked_text"]
                else:
                    bg = tokens["button_bg_active"] if self._pressed else tokens["button_bg"]
                    border = color
                    text_color = color
            elif self._hovered or self._pressed:
                bg = tokens["button_bg_hover"]
                border = color
                text_color = color
            else:
                bg = tokens["button_bg"]
                border = tokens["button_border"]
                text_color = tokens["button_text"]
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=bg,
                border_color=border,
                border_width=float(tokens["border_width"]),
                radius=float(tokens["border_radius"]),
            )
            font = Font(size=fs, weight=theme_manager.current_theme.font_weight_normal)
            _, text_h = context.measure_text(self.text, font)
            context.draw_text(
                self.text,
                Rect(
                    (self.width - self._label_width(fs)) / 2,
                    (self.height - text_h) / 2,
                    self._label_width(fs),
                    text_h,
                ),
                font,
                text_color,
            )
            # focus-visible：统一焦点环（按钮式外观同样绘制；未聚焦零绘制）
            self.paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.height),
                radius=float(tokens["border_radius"]),
                border_width=float(tokens["border_width"]),
            )
            return

        dot = self.effective_dot_size
        color = self.effective_color

        dot_y = (self.height - dot) / 2
        # 局部坐标：圆心为 (dot/2, dot_y + dot/2)
        cx = dot / 2
        cy = dot_y + dot / 2

        # ✅ theme_manager.current_theme.X 已是 Color 实例；effective_color 已归一化为 Color
        if not self.enabled:
            border_color = tokens["disabled_border"]
            fill_color = tokens["disabled_bg"]
            inner_color = tokens["disabled_dot"]
        else:
            group_has_custom = isinstance(self.parent, RadioGroup) and self.parent.color is not None
            has_custom = self.color is not None or group_has_custom
            # antd：选中态是「主色实心圆 + 白色小圆点」；外框颜色 / 底色一律 0.2s 过渡
            on_color = (
                self.effective_hover_color if self._hovered else self.effective_color
            )
            on_fill = (
                tokens["checked_bg_hover"]
                if self._hovered and not has_custom
                else on_color
            )
            # 未选中态悬停边框：未指定 color 时用组件 token border_hover
            hover_border = (
                tokens["border_hover"]
                if not has_custom
                else color
            )
            off_border = hover_border if self._hovered else tokens["border"]
            fill_progress = self._border_progress.value
            border_color = lerp_color(off_border, on_color, fill_progress)
            # 底色：未选中 bg_container → 选中主色（绘制期插值，不触发重排）
            fill_color = lerp_color(tokens["bg"], on_fill, fill_progress)
            # 自绘圆点：antd 选中圆点恒为白色（自定义 color 亦同）
            inner_color = tokens["dot_hover"] if self._hovered else tokens["dot"]

        # 局部坐标：外框原点为 (0, dot_y)
        outer_rect = Rect(0, dot_y, dot, dot)
        context.draw_rectangle(
            outer_rect,
            fill_color=fill_color,
            border_color=border_color,
            border_width=float(tokens["border_width"]),
            radius=dot / 2,
        )

        # dot：scale(0→1) 0.3s ease-in-out-circ；直径 = dot − (4 + line_width)×2（antd dotSize）
        dot_scale = self._dot_progress.value
        if dot_scale > 0.0:
            inner_diameter = max(2.0, dot - (4.0 + float(tokens["border_width"])) * 2)
            inner_size = inner_diameter * dot_scale
            inner_rect = Rect(cx - inner_size / 2, cy - inner_size / 2, inner_size, inner_size)
            context.draw_rectangle(
                inner_rect,
                fill_color=inner_color,
                border_color=None,
                radius=inner_size / 2,
            )

        if self.text:
            # 局部坐标：label 起始 x = dot + label_gap
            label_gap = radio_metrics(self._resolve_size())["label_gap"]
            label_x = dot + label_gap
            font = Font(size=fs, weight=theme_manager.current_theme.font_weight_normal)

            text_width: float
            text_height: float
            if hasattr(context, "measure_text"):
                text_width, text_height = context.measure_text(self.text, font)
            else:
                text_width = self.width - dot - label_gap
                text_height = float(fs)

            label_y = (self.height - text_height) / 2

            if not self.enabled:
                text_color = tokens["label_disabled"]
            else:
                # antd 语义：label 文字使用 colorText
                text_color = tokens["label"]

            label_rect = Rect(label_x, label_y, text_width, text_height)
            context.draw_text(self.text, label_rect, font, text_color)

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=float(tokens["border_radius"]),
            border_width=float(tokens["border_width"]),
        )

    def on_mount(self):
        """挂载时接回圆点 / 边框过渡动画（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        """卸载时停止圆点 / 边框过渡动画。"""
        dispose_motion_values(self)
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        """命中：热区外扩到最小 24×24（视觉 / 布局不变，AGENTS §18）。"""
        if not self.visible:
            return None
        if contains_hit(expand_hit_rect(0.0, 0.0, self.width, self.height), x, y):
            return self
        return None

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.enabled:
            return False
        abs_x, abs_y = self.get_absolute_position()
        return contains_hit(
            expand_hit_rect(0.0, 0.0, self.width, self.height),
            window_mouse_x - abs_x,
            window_mouse_y - abs_y,
        )


class RadioButton(Radio):
    """按钮式单选（对齐 Ant Design ``Radio.Button``）。"""

    def __init__(self, text: str = "", value: Optional[str] = None, **kwargs):
        super().__init__(text=text, value=value, **kwargs)
        self._button = True
