"""
Checkbox 复选框组件
支持选中/未选中/半选状态，支持自定义标签
支持 CheckboxGroup 组管理（值列表、样式级联、全选联动）
"""

from typing import Callable, List, Optional, Tuple, Union, cast

from ...core import Color, Curve, Curves, Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import checkbox_metrics, resolve_component_tokens
from .._semantic_colors import make_variants
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import (
    ComponentSize,
    CrossAxisAlignment,
    MainAxisAlignment,
    MainAxisSize,
)
from ..layouts import Column
from ..motion import MotionValue, dispose_motion_values, lerp_color, revive_motion_values

# antd v6 Checkbox 规格：
# - 勾选 mark ``scale(0→1)``：``transition: all motionDurationMid(0.2s) motionEaseOutBack
#   motionDurationFast(0.1s)``，即 0.1s delay + 0.2s ease-out-back（总 0.3s）；
# - 框底色 / 边框过渡：0.3s（motionDurationSlow）。
# 本仓动画曲线不接受 delay，用「前段恒定 0」的复合曲线等效 CSS transition-delay。
_CHECK_MARK_DURATION = 0.3  # 0.1s delay + 0.2s 过渡（antd 总时长）
_CHECK_HOLD_RATIO = 1.0 / 3.0  # 0.1s delay / 0.3s 总时长


class _DelayedCurve(Curve):
    """起始 hold 再按给定曲线播放（等效 CSS ``transition: <curve> <delay>``）。

    进度前 ``hold_ratio`` 段恒为 0，剩余段把局部进度交给内部曲线。仅用于
    antd 规格明确带 delay 的过渡（Checkbox 勾选 mark）。
    """

    def __init__(self, curve: Curve, hold_ratio: float):
        self._curve = curve
        self._hold = max(0.0, min(0.99, float(hold_ratio)))

    def transform(self, t: float) -> float:
        t = max(0.0, min(1.0, float(t)))
        if t <= self._hold:
            return 0.0
        return self._curve.transform((t - self._hold) / (1.0 - self._hold))


class CheckboxGroup(Column):
    """
    复选框组容器 - 管理一组 Checkbox 的选中值列表

    用法：
        group = CheckboxGroup(value=["a"], children=[
            Checkbox(text="选项A", value="a"),
            Checkbox(text="选项B", value="b"),
        ])

        # 获取当前选中值列表（按子项顺序）
        group.value  # ["a"]

        # 设置选中值列表
        group.value = ["b"]

    支持向子 Checkbox 级联默认样式：
        CheckboxGroup(size="small", box_size=16, font_size=14, color=Color(22, 119, 255), children=[...])

    支持全选/半选联动：
        CheckboxGroup(show_select_all=True, children=[...])
        # 自动在首位插入托管"全选"复选框，组自动同步选中/半选/未选三态
        # 也可手动控制：group.check_all = True / group.indeterminate
    """

    # ── 声明式属性（reactive_attr）──
    box_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    color: Optional[Color] = color_attr(default=None)

    # value 保留手写 property：setter 含子项同步 + on_change 回调
    _group_value: List[str]
    # size 保留手写 property：Optional 枚举（None = 子项各自使用 DEFAULT 档），
    # descriptor 的 enum 转换不支持 None
    _group_size: Optional[ComponentSize]
    # 例外：super().__init__() 内 _FlexContainer 会调用重写的 self.add_child()，
    # 其读取 _select_all 过滤托管全选复选框，必须前置初始化
    _select_all: Optional["Checkbox"]

    def __init__(
        self,
        value: Optional[List[str]] = None,
        on_change: Optional[Callable[[List[str]], None]] = None,
        size: Optional[Union[ComponentSize, str]] = None,
        box_size: Optional[int] = None,
        font_size: Optional[int] = None,
        color: Optional[ColorLike] = None,
        show_select_all: bool = False,
        select_all_label: str = "全选",
        options: Optional[List[Union[str, dict]]] = None,
        spacing: Optional[int] = None,
        children: Optional[List[Component]] = None,
        main_axis_align: Union[MainAxisAlignment, str] = MainAxisAlignment.START,
        cross_axis_align: Optional[Union[CrossAxisAlignment, str]] = None,
        main_axis_size: Optional[Union[MainAxisSize, str]] = None,
        padding: int = 0,
        key=None,
    ):
        """
        Args:
            value: 选中的值列表（None 视为空列表）
            on_change: 选中值变化回调，参数为当前选中值列表
            size: 组级尺寸档位（None 表示子 Checkbox 各自使用 DEFAULT 档）
            box_size: 组级复选框方框尺寸（None 表示按 size 档位取主题值）
            font_size: 组级标签字体大小（None 表示按 size 档位取主题值）
            color: 组级主色（None 表示使用主题 primary）
            show_select_all: 是否在首位插入托管的"全选"复选框
            select_all_label: 全选复选框标签
        """
        # 例外：super().__init__() 内 _FlexContainer 会调用重写的 self.add_child()，
        # 其读取 _group_value / _select_all（过滤托管全选复选框并同步选中态），必须前置初始化
        self._group_value = list(value) if value is not None else []
        self._select_all = None

        all_children: List[Component] = self._options_to_checkboxes(options)
        if children:
            all_children.extend(children)
        if value is None:
            # options / children 的 checked=True 作为组的初始值
            derived = [child.value for child in all_children if isinstance(child, Checkbox) and child.checked]
            if derived:
                self._group_value = derived
        if show_select_all:
            self._select_all = Checkbox(text=select_all_label, on_change=self._on_select_all_change)
            all_children.insert(0, self._select_all)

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
        self.box_size = box_size
        self.font_size = font_size
        self.color = color  # type: ignore[assignment]
        self._sync_children()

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

    @property
    def value(self) -> List[str]:
        """当前选中值列表（按子项顺序）。"""
        return list(self._group_value)

    @value.setter
    def value(self, val: Optional[List[str]]):
        """程序化设置选中值：同步子项，不触发用户变化回调。"""
        new_value = list(val) if val is not None else []
        if self._group_value == new_value:
            return
        self._group_value = new_value
        self._sync_children()

    @property
    def on_change(self) -> Optional[Callable[[List[str]], None]]:
        """选中值变化回调（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[List[str]], None]]):
        self._on_change = value

    def _emit_change(self):
        if self._on_change is not None:
            self._on_change(list(self._group_value))

    @staticmethod
    def _options_to_checkboxes(options: Optional[List[Union[str, dict]]]) -> List[Component]:
        children: List[Component] = []
        for option in options or []:
            if isinstance(option, str):
                children.append(Checkbox(text=option, value=option))
            elif isinstance(option, dict):
                unknown = set(option) - {"label", "value", "disabled", "checked"}
                if unknown:
                    raise ValueError(f"CheckboxGroup options 字典不支持键: {sorted(unknown)}")
                if "label" not in option:
                    raise ValueError("CheckboxGroup options 字典必须包含 'label'")
                children.append(
                    Checkbox(
                        text=str(option["label"]),
                        value=option.get("value", option["label"]),
                        checked=bool(option.get("checked", False)),
                        disabled=bool(option.get("disabled", False)),
                    )
                )
            else:
                raise TypeError(
                    f"CheckboxGroup options 只接受 str 或 {{label, value, checked, disabled}} 字典，"
                    f"收到 {type(option).__name__}"
                )
        return children

    @property
    def size(self) -> Optional[ComponentSize]:
        """组级 size 档位（None 表示子 Checkbox 各自使用 DEFAULT 档）。"""
        return self._group_size

    @size.setter
    def size(self, val: Optional[Union[ComponentSize, str]]):
        converted = self.convert_enum(val, ComponentSize) if val is not None else None
        if self._group_size == converted:
            return
        self._group_size = converted
        # 子 Checkbox 的首选尺寸随档位变化，整组重新布局
        self.request_layout()

    @property
    def select_all_checkbox(self) -> Optional["Checkbox"]:
        """托管的全选复选框实例（show_select_all=False 时为 None）。"""
        return self._select_all

    @property
    def check_all(self) -> bool:
        """是否全部选中（基于当前子 Checkbox 的选中状态）。"""
        total = len(self._value_children())
        return total > 0 and self._checked_count() == total

    @check_all.setter
    def check_all(self, val: bool):
        if val:
            self.value = [c.value for c in self._value_children()]
        else:
            self.value = []

    @property
    def indeterminate(self) -> bool:
        """是否部分选中（有选中项但未全选）。"""
        count = self._checked_count()
        return 0 < count < len(self._value_children())

    def _value_children(self) -> List["Checkbox"]:
        """参与组值管理的直接子 Checkbox（排除托管的全选复选框）。"""
        return [
            c for c in self._children
            if isinstance(c, Checkbox) and c is not self._select_all
        ]

    def _checked_count(self) -> int:
        return sum(1 for c in self._value_children() if c.checked)

    def _sync_children(self):
        """将组值同步到子 Checkbox，并更新全选三态。"""
        selected = set(self._group_value)
        for child in self._value_children():
            child.checked = child.value in selected
        self._sync_select_all_state()

    def _sync_select_all_state(self):
        """按当前选中数量更新托管全选复选框的三态（两个独立布尔值）。"""
        if self._select_all is None:
            return
        count = self._checked_count()
        total = len(self._value_children())
        self._select_all.checked = total > 0 and count == total
        self._select_all.indeterminate = 0 < count < total

    def _on_checkbox_toggle(self, child: "Checkbox"):
        """由子 Checkbox 用户点击切换时调用（仅此处触发用户变化回调）。"""
        if child is self._select_all:
            return
        new_value = [c.value for c in self._value_children() if c.checked]
        if new_value == self._group_value:
            return
        self._group_value = new_value
        self._sync_select_all_state()
        self._emit_change()

    def _on_select_all_change(self, checked: bool):
        """托管全选复选框用户点击：批量同步子项并按新组值通知一次。"""
        new_value = [c.value for c in self._value_children()] if checked else []
        if new_value == self._group_value:
            return
        self._group_value = new_value
        self._sync_children()
        self._emit_change()

    def add_child(self, child: Component):
        super().add_child(child)
        if isinstance(child, Checkbox) and child is not self._select_all:
            child.checked = child.value in set(self._group_value)
            self._sync_select_all_state()

    def insert_child(self, index: int, child: Component):
        super().insert_child(index, child)
        if isinstance(child, Checkbox) and child is not self._select_all:
            child.checked = child.value in set(self._group_value)
            self._sync_select_all_state()

    def remove_child(self, child: Component):
        super().remove_child(child)
        self._sync_select_all_state()


class Checkbox(FocusableMixin, Component):
    """
    复选框组件

    特性：
    - 支持三种状态：未选中/选中/半选
    - 支持自定义标签文本
    - 支持禁用状态
    - 点击切换选中状态
    - 支持自定义颜色
    - 作为 CheckboxGroup 直接子组件时，value 参与组值管理，样式可继承组级配置
    - 可聚焦（FocusManager 注册）并绘制统一焦点环；键盘 Space 切换（antd 语义）

    用法：
        checkbox = Checkbox(text="同意协议", on_change=lambda v: print(v))
        checkbox = Checkbox(checked=True, text="默认选中")
        checkbox = Checkbox(indeterminate=True, text="半选状态")

        # 配合 CheckboxGroup（推荐）
        CheckboxGroup(value=["a"], children=[
            Checkbox(text="选项A", value="a"),
            Checkbox(text="选项B", value="b"),
        ])
    """

    # ── 声明式属性（reactive_attr）──
    text = reactive_attr(default="", invalidates="layout")
    value = reactive_attr(default="", invalidates="repaint")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    color: Optional[Color] = color_attr(default=None)
    box_size: Optional[int] = reactive_attr(default=None, invalidates="layout")

    # checked / indeterminate 保留手写 property：setter 驱动勾选 mark / 框底色过渡
    _checked: bool
    _indeterminate: bool
    _hovered: bool
    _pressed: bool
    # 绘制期状态过渡进度（只重绘，不重排）
    _mark: MotionValue
    _bg: MotionValue
    _motion_values: List[MotionValue]

    @property
    def checked(self) -> bool:
        """是否选中（改变时驱动勾选 mark 缩放与框底色过渡）。"""
        return self._checked

    @checked.setter
    def checked(self, value: bool):
        value = bool(value)
        if self._checked == value:
            return
        self._checked = value
        self._sync_motion_targets()
        self.request_repaint()

    @property
    def indeterminate(self) -> bool:
        """是否半选（与 checked 相互独立；同样驱动 mark / 框底色过渡）。"""
        return self._indeterminate

    @indeterminate.setter
    def indeterminate(self, value: bool):
        value = bool(value)
        if self._indeterminate == value:
            return
        self._indeterminate = value
        self._sync_motion_targets()
        self.request_repaint()

    def _sync_motion_targets(self) -> None:
        """按 (checked / indeterminate) 同步绘制期进度目标。

        - mark：选中 / 半选时 0.1s delay + 0.2s ease-out-back 弹入（_DelayedCurve）；
          取消时立即收起（antd 无退场动画，避免停在中间态）；
        - 框底色：仅 ``checked`` 过渡（0.3s）。antd 半选 **不改框底色 / 边框**，
          只叠加一个居中的主色实心方块（见 :meth:`_draw_indeterminate`）。
        """
        if self._checked:
            self._mark.set_target(1.0)
        elif self._indeterminate:
            self._mark.set_target(1.0)
        else:
            self._mark.snap_to(0.0)
        self._bg.set_target(1.0 if self._checked else 0.0)

    # size 保留手写 property：Optional 枚举（None = 从 CheckboxGroup 继承）
    _size: Optional[ComponentSize]

    @property
    def on_change(self) -> Optional[Callable[[bool], None]]:
        """选中状态变化回调（用户操作触发；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[bool], None]]):
        self._on_change = value

    def __init__(
        self,
        text: str = "",
        value: Optional[str] = None,
        checked: bool = False,
        indeterminate: bool = False,
        on_change: Optional[Callable[[bool], None]] = None,
        disabled: bool = False,
        color: Optional[ColorLike] = None,
        size: Optional[Union[ComponentSize, str]] = None,
        box_size: Optional[int] = None,
        font_size: Optional[int] = None,
        **kwargs,
    ):
        """
        Args:
            text: 标签文本
            value: 选项值（None 时使用 text；作为 CheckboxGroup 子项时用于标识选中项）
            checked: 是否选中
            indeterminate: 是否半选状态（与 checked 相互独立）
            on_change: 选中状态变化回调，参数为当前是否选中（仅用户操作触发）
            disabled: 是否禁用
            color: 主色（None 时从 CheckboxGroup 或主题 primary 继承）
            size: 组件尺寸（ComponentSize 或字符串 small/medium/large；None 时从 CheckboxGroup 继承或 medium 档）
            box_size: 复选框方框尺寸（None 时按 size 档位取主题值；组级 box_size 优先于档位）
            font_size: 标签字体大小（None 时按 size 档位取主题值；组级 font_size 优先于档位）
        """
        super().__init__(**kwargs)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin，on_mount 注册）
        self._init_focusable()

        # 纯内部状态（无 property）
        self._hovered = False
        self._pressed = False
        self._on_change = on_change
        # size 保留手写 property：setter 有相等性守卫（守卫会先读字段），
        # super 后、首次 setter 赋值前初始化（None = 从 CheckboxGroup 继承）
        self._size = None

        # checked / indeterminate 手写 property：首次赋值前初始化依赖字段与进度。
        # 初始选中态由 super 之后的 setter 落位（未挂载 → MotionValue 直接跳终值）。
        # mark = 0.1s delay + 0.1s ease-in-back（总时长 base 0.2s）；框底色 0.3s。
        self._checked = False
        self._indeterminate = False
        self._mark = MotionValue(
            self,
            initial=0.0,
            duration=_CHECK_MARK_DURATION,
            curve=_DelayedCurve(Curves.ease_out_back, _CHECK_HOLD_RATIO),
        )
        self._bg = MotionValue(self, initial=0.0, duration="slow")
        self._motion_values = [self._mark, self._bg]

        # property/descriptor 参数走 setter（两个布尔值独立保留）
        self.checked = checked
        self.indeterminate = indeterminate
        self.value = value if value is not None else text
        self.text = text
        self.disabled = disabled
        self.color = color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize) if size is not None else None
        self.box_size = box_size
        self.font_size = font_size

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        # 键盘激活：Space 切换（antd Checkbox 语义）
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    @property
    def size(self) -> Optional[ComponentSize]:
        """自身 size 档位（None 表示从 CheckboxGroup 继承）。"""
        return self._size

    @size.setter
    def size(self, value: Optional[Union[ComponentSize, str]]):
        converted = self.convert_enum(value, ComponentSize) if value is not None else None
        if self._size == converted:
            return
        self._size = converted
        self.request_layout()

    def _resolve_size(self) -> ComponentSize:
        """解析生效的 size 档位：自身 size > CheckboxGroup 组级 size > DEFAULT。"""
        if self._size is not None:
            return self._size
        if isinstance(self.parent, CheckboxGroup) and self.parent._group_size is not None:
            return self.parent._group_size
        return ComponentSize.MEDIUM

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值 > 组值 > size 档位主题值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        if isinstance(self.parent, CheckboxGroup) and self.parent.font_size is not None:
            return int(self.parent.font_size)
        return checkbox_metrics(self._resolve_size())["font_size"]

    @property
    def effective_color(self) -> Color:
        """最终生效的主色（用户值 > 组值 > 组件 token ``checked_bg``）。"""
        if self.color is not None:
            return self.color
        if isinstance(self.parent, CheckboxGroup) and self.parent.color is not None:
            return self.parent.color
        return cast(Color, resolve_component_tokens("Checkbox", self._resolve_size())["checked_bg"])

    @property
    def effective_hover_color(self) -> Color:
        """选中态悬停色：自定义主色按 AntD 色板派生，否则组件 token ``checked_bg_hover``。"""
        theme = theme_manager.current_theme
        if self.color is not None or (
            isinstance(self.parent, CheckboxGroup) and self.parent.color is not None
        ):
            return make_variants(self.effective_color, theme=theme).hover
        return cast(Color, resolve_component_tokens("Checkbox", self._resolve_size())["checked_bg_hover"])

    @property
    def effective_box_size(self) -> int:
        """最终生效的方框尺寸（用户值 > 组值 > size 档位主题值）。"""
        if self.box_size is not None:
            return int(self.box_size)
        if isinstance(self.parent, CheckboxGroup) and self.parent.box_size is not None:
            return int(self.parent.box_size)
        return checkbox_metrics(self._resolve_size())["box_size"]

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
            self._toggle()
            self.request_repaint()

    def _handle_key_down(self, event):
        """键盘激活：Space 切换（禁用时不响应；事件不外溢）。"""
        if not self.enabled or event.target is not self:
            return
        key = getattr(event, "key", None)
        if key is not None and key.key_name == "Space":
            self._toggle()
            event.stop_propagation()

    def _toggle(self):
        if self.indeterminate:
            # 半选态点击：提交为选中，并清理独立半选标记
            self.checked = True
            self.indeterminate = False
        else:
            self.checked = not self.checked

        parent = self.parent
        if isinstance(parent, CheckboxGroup):
            parent._on_checkbox_toggle(self)

        if self._on_change is not None:
            self._on_change(self.checked)

    def get_preferred_size(self) -> Tuple[float, float]:
        box = self.effective_box_size
        label_gap = checkbox_metrics(self._resolve_size())["label_gap"]
        h: float = max(box, self.effective_font_size + 4)

        w: float = box
        if self.text:
            char_count = len(self.text)
            chinese_chars = sum(1 for c in self.text if "\u4e00" <= c <= "\u9fff")
            other_chars = char_count - chinese_chars
            label_width = (
                chinese_chars * self.effective_font_size + other_chars * (self.effective_font_size * 0.6) + label_gap
            )
            w += label_gap + label_width

        return (float(w), float(h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Checkbox", self._resolve_size())
        box = self.effective_box_size
        box_y = (self.height - box) / 2
        # 局部坐标：方框原点为 (0, box_y)
        box_rect = Rect(0, box_y, box, box)

        # antd 语义：复选框圆角走组件 token（默认 borderRadiusSM）
        border_radius = float(tokens["border_radius"])
        border_width = float(tokens["border_width"])

        # ✅ theme_manager.current_theme.X 已是 Color 实例；self.effective_color 已归一化为 Color
        white = tokens["check_mark"]
        theme_color = self.effective_color
        if not self.enabled:
            bg_color = tokens["disabled_bg"]
            border_color = tokens["disabled_border"]
            check_color = tokens["disabled_mark"]
        else:
            # 绘制期插值：未选中目标态 ↔ 选中目标态按框底色进度过渡（0.3s）；
            # mark 颜色为 white（未选中时不绘制 mark）。
            color = self.effective_hover_color if self._hovered else theme_color
            # 未选中态悬停边框：未指定 color（含组级 color）时用组件 token border_hover
            group_has_color = isinstance(self.parent, CheckboxGroup) and self.parent.color is not None
            hover_border = (
                tokens["border_hover"] if self.color is None and not group_has_color else theme_color
            )
            off_border = hover_border if self._hovered else tokens["border"]
            progress = self._bg.value
            bg_color = lerp_color(tokens["bg"], color, progress)
            border_color = lerp_color(off_border, color, progress)
            check_color = white

        context.draw_rectangle(
            box_rect,
            fill_color=bg_color,
            border_color=border_color,
            border_width=border_width,
            radius=border_radius,
        )

        mark_scale = self._mark.value
        if self.indeterminate:
            # antd 半选标记恒为组件主色实心方块，与自定义实例勾选色无关
            indeterminate_color = tokens["checked_bg"] if self.enabled else tokens["disabled_mark"]
            self._draw_indeterminate(context, box_rect, indeterminate_color, mark_scale)
        elif self.checked:
            self._draw_checkmark(context, box_rect, check_color, mark_scale)

        if self.text:
            font = Font(size=self.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
            _, text_height = context.measure_text(self.text, font)

            # 局部坐标：label 起始 x = box + label_gap，y 居中
            label_gap = checkbox_metrics(self._resolve_size())["label_gap"]
            label_x = box + label_gap
            label_y = (self.height - text_height) / 2

            if not self.enabled:
                text_color = tokens["label_disabled"]
            else:
                # antd 语义：label 文字使用 colorText
                text_color = tokens["label"]

            label_rect = Rect(label_x, label_y, self.width - box - label_gap, text_height)
            context.draw_text(self.text, label_rect, font, text_color)

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=border_radius,
            border_width=border_width,
        )

    def _draw_checkmark(self, context: IGraphicsContext, box_rect: Rect, color: Color, scale: float = 1.0):
        """绘制勾选标记（scale 为 0→1 的弹入进度，绕方框中心缩放，绘制期变换）"""
        if scale <= 0.0:
            return
        cx = box_rect.x + box_rect.width / 2
        cy = box_rect.y + box_rect.height / 2
        s = box_rect.width * 0.25

        # 局部坐标以中心为原点，scale 只改绘制几何（不重排 / 不改命中）
        context.save()
        context.translate(cx, cy)
        context.scale(scale, scale)

        x1 = -s
        y1 = 0.0
        x2 = -s * 0.3
        y2 = s * 0.8
        x3 = s
        y3 = -s * 0.7

        context.draw_line(x1, y1, x2, y2, color, 2)
        context.draw_line(x2, y2, x3, y3, color, 2)
        context.restore()

    def _draw_indeterminate(self, context: IGraphicsContext, box_rect: Rect, color: Color, scale: float = 1.0):
        """绘制半选标记（antd：居中的主色实心小方块，边长 = 方框一半，scale 0→1 弹入）"""
        if scale <= 0.0:
            return
        cx = box_rect.x + box_rect.width / 2
        cy = box_rect.y + box_rect.height / 2
        side = max(2.0, box_rect.width / 2)

        context.save()
        context.translate(cx, cy)
        context.scale(scale, scale)
        context.draw_rectangle(
            Rect(-side / 2, -side / 2, side, side),
            fill_color=color,
            border_color=None,
            border_width=0,
            radius=0,
        )
        context.restore()

    def on_mount(self):
        """挂载时接回勾选过渡动画（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        """卸载时停止勾选过渡动画。"""
        dispose_motion_values(self)
        super().on_unmount()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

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
