"""
Tag 标签组件
用于标记和分类，支持关闭、自定义颜色
"""

from typing import Callable, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import Theme, theme_manager
from .._color import coerce_color, is_color_literal
from .._component_tokens import tag_close_hover_bg, tag_colors
from .._focus_ring import FocusableMixin, focus_ring_bounds, register_focusable, unregister_focusable
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import tag_metrics
from .._semantic_colors import make_variants
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ButtonColor, ComponentSize, TagVariant
from ..motion import MotionValue, lerp_color, revive_motion_values
from ..overlay._motion import OverlayMotion, OverlayPose
from .close_button import CloseButton


class Tag(FocusableMixin, Component):
    """
    标签组件

    特性：
    - 支持多种类型（default/primary/success/warning/error/info），
      DEFAULT 跟随主色调：未指定类型的 tag 即主色浅色样式
    - 三种视觉效果（对齐 EP effect；颜色由 ``tag_colors`` 统一解析）：
      默认 = light（X_bg / X_border / X）；light=True = plain（白底 / 浅边框 / X）；
      dark=True = dark（实底 X / 白色文字）
    - 支持关闭按钮（悬停/按下显示类型色圆底 + 白色图标；视觉 10×10，命中外扩 ≥24）
    - 支持自定义颜色
    - 可交互标签（closable / checkable）可聚焦、绘制统一焦点环，Enter / Space 触发关闭 / 选中切换
    - 关闭时绘制期 fade + 纵向 clip 离场，退场完成后才隐藏（动效关闭时同步隐藏）

    用法：
        Tag(text="标签")
        Tag(text="成功", type=ComponentType.SUCCESS)
        Tag(text="可关闭", closable=True, on_close=lambda: print("closed"))
    """

    # ── 声明式属性（reactive_attr）：相等守卫/枚举转换/失效通知由 descriptor 承担 ──
    text = reactive_attr(default="", invalidates="layout")
    variant = reactive_attr(default=TagVariant.FILLED, invalidates="repaint", enum=TagVariant)
    color_token = reactive_attr(default=None, invalidates="repaint")
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    padding_x: Optional[int] = reactive_attr(default=None, invalidates="layout")
    close_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    checked = reactive_attr(default=False, invalidates="repaint")

    # closable 保留手写 property：setter 含关闭按钮条件构造的特殊逻辑
    _closable: bool
    _close_button: Optional[CloseButton]
    _custom_color: Optional[Color]

    # checkable 保留手写 property：setter 需同步 FocusManager 注册（closable/checkable 才可聚焦）
    _checkable: bool

    @property
    def checkable(self) -> bool:
        return self._checkable

    @checkable.setter
    def checkable(self, value: bool):
        value = bool(value)
        if self._checkable == value:
            return
        self._checkable = value
        self._sync_focusable_registration()
        self.request_repaint()

    @property
    def color(self) -> Optional[object]:
        return self._custom_color if self._custom_color is not None else self.color_token

    @color.setter
    def color(self, value):
        if isinstance(value, str) and is_color_literal(value):
            value = Color.from_hex(value)
        elif isinstance(value, (tuple, list)):
            value = coerce_color(value)
        custom = value if isinstance(value, Color) else None
        token = None if custom is not None else (None if value is None else self.convert_enum(value, ButtonColor))
        if self._custom_color == custom and self.color_token == token:
            return
        self._custom_color = custom
        self.color_token = token
        self.request_repaint()

    @property
    def on_close(self) -> Optional[Callable]:
        """关闭回调（接收 Event；``event.prevent_default()`` 可阻止关闭）。"""
        return self._on_close

    @on_close.setter
    def on_close(self, value: Optional[Callable]):
        self._on_close = value

    @property
    def on_change(self) -> Optional[Callable[[bool], None]]:
        """可选中标签的选中态变化回调（接收 bool；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[bool], None]]):
        self._on_change = value

    def _get_colors(self) -> dict:
        """解析 color × variant 配色（主题切换安全：render 时实时解析）。"""
        colors = tag_colors(
            theme_manager.current_theme,
            self.color_token,
            self.variant.value,
            custom_color=self._custom_color,
        )
        return {"bg": colors.bg, "border": colors.border, "text": colors.text}

    @property
    def closable(self) -> bool:
        return self._closable

    @closable.setter
    def closable(self, value: bool):
        if self._closable == value:
            return
        self._closable = value
        if value:
            if not self._close_button:
                # 行内关闭件：宿主 Tag 自管焦点 / 键盘 / 配色渐变；CloseButton 只负责
                # 关闭图标视觉与鼠标热区（focusable=False 不新增 Tab 停靠点）。
                self._close_button = CloseButton(
                    size=float(self.effective_close_size),
                    box_size=float(self.effective_close_size),
                    owner=self,
                    focusable=False,
                    on_click=lambda event: self._handle_close(event),
                )
                self.add_child(self._close_button)
        else:
            if self._close_button:
                self.remove_child(self._close_button)
                self._close_button = None
        self._sync_focusable_registration()
        self.request_layout()

    # ==================== 焦点 / 键盘（closable / checkable 才可聚焦） ====================

    def _is_focusable_tag(self) -> bool:
        """只有可交互标签（closable / checkable）参与焦点遍历，普通展示标签不可聚焦。"""
        return self.closable or self.checkable

    def _register_focus(self) -> None:
        """挂载时注册 FocusManager：非交互标签不注册。"""
        if not self._is_focusable_tag():
            return
        super()._register_focus()

    def _sync_focusable_registration(self) -> None:
        """运行期切换 closable / checkable 后同步 FocusManager 注册（未挂载时为 no-op）。"""
        if not getattr(self, "_is_mounted", False):
            return
        if self._is_focusable_tag():
            register_focusable(self)
        else:
            unregister_focusable(self)

    def _handle_key_down(self, event) -> None:
        """键盘激活：Enter / Space 与点击等价（closable 优先关闭，否则切换选中）。"""
        if self.disabled or not self._is_focusable_tag() or not hasattr(event, "key"):
            return
        key_name = event.key.key_name.lower()
        if key_name not in ("enter", "space"):
            return
        if self.closable:
            self._handle_close(event)
        else:
            self._toggle_checked()
        event.stop_propagation()

    def __init__(
        self,
        text: str = "",
        color: Optional[Union[Color, ButtonColor, str]] = None,
        variant: Union[TagVariant, str] = TagVariant.FILLED,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        closable: bool = False,
        on_close: Optional[Callable] = None,
        font_size: Optional[int] = None,
        padding_x: Optional[int] = None,
        height: Optional[int] = None,
        close_size: Optional[int] = None,
        checkable: bool = False,
        checked: bool = False,
        on_change: Optional[Callable[[bool], None]] = None,
        **kwargs,
    ):
        """
        Args:
            text: 标签文本
            color: 语义颜色（default/primary/danger/success/warning/info）或具体 Color/十六进制；
                None 为中性标签
            variant: 外观（filled/outlined/solid，默认 filled）
            size: 组件尺寸（small/medium/large），决定高度/字号/水平内边距的默认值
            closable: 是否可关闭
            on_close: 关闭回调函数（接收 Event；prevent_default 可阻止关闭）
            font_size: 字体大小（None 使用 size 档位默认值）
            padding_x: 文字左右内边距（None 使用 size 档位默认值）
            height: 标签高度（None 使用 size 档位默认值，遵循 §17 effective_height）
            close_size: 关闭按钮大小
        """
        super().__init__(**kwargs)

        # closable setter 访问 _closable / _close_button，setter 调用前初始化（±setter 有守卫/图标逻辑）
        self._closable = False
        self._close_button: Optional[CloseButton] = None
        # checkable setter 访问 _checkable，setter 调用前初始化
        self._checkable = False

        # 纯内部状态（无 property）
        self._on_close = on_close
        self._custom_color = None
        self._close_rect: Tuple[float, float, float, float] = (0, 0, 0, 0)
        self._close_pressed = False
        self._close_hovered = False
        self._hovered = False
        self._on_change = on_change
        # 动效（批次 1，绘制期）：整 tag hover / checked 颜色过渡 + 关闭图标 color 0.2s。
        # 进度只改绘制期属性，逐帧 request_repaint，绝不触发布局。
        self._checked_motion = MotionValue(self, duration="base", curve="default")
        self._hover_motion = MotionValue(self, duration="base", curve="default")
        self._close_motion = MotionValue(self, duration="base", curve="default")
        # 批量生命周期钩子（revive_motion_values）需要登记表
        self._motion_values = [self._checked_motion, self._hover_motion, self._close_motion]
        # 动效（批次 3，绘制期）：关闭离场 fade + 纵向 clip；settled 后再 visible=False。
        # 没有可配合的离场容器：只做绘制期收场，最后一次性隐藏（不逐帧布局）。
        self._exit_motion = OverlayMotion(
            self,
            hidden=OverlayPose(opacity=0.0, clip=0.0),
            duration="base",
            on_settled=self._on_exit_settled,
            initial_open=True,
        )

        # property 参数走 descriptor setter（close_size 先于 closable：closable setter 依赖它）
        self.close_size = close_size
        self.text = text
        self.variant = self.convert_enum(variant, TagVariant)
        self.size = self.convert_enum(size, ComponentSize)
        self.closable = closable
        self.font_size = font_size
        self.padding_x = padding_x
        # 使用基类 preferred_height 统一尺寸管理（替代与 Component.height 实例属性冲突的 _height）
        self.preferred_height = height
        self.color = color
        self.checkable = checkable
        self.checked = checked
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_CLICK, self._handle_check_click)
        # 焦点：closable / checkable 标签注册 FocusManager（FocusableMixin，on_mount 按需注册）；
        # Enter / Space 等价于关闭 / 切换选中
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        # 首帧无动画：动效进度直接对齐构造后的状态
        self._checked_motion.snap_to(1.0 if (self.checkable and self.checked) else 0.0)

    @property
    def effective_close_size(self) -> int:
        """最终生效的关闭按钮大小（用户值优先于 size 档位默认值）。"""
        if self.close_size is not None:
            return int(self.close_size)
        return tag_metrics(self.size)["close_size"]

    @property
    def effective_color(self) -> Color:
        colors = self._get_colors()
        return cast(Color, colors["text"])

    @property
    def effective_height(self) -> int:
        """最终生效的标签高度（用户值优先于 size 档位默认值）。"""
        if self.preferred_height is not None:
            return int(self.preferred_height)
        return tag_metrics(self.size)["height"]

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        return tag_metrics(self.size)["font_size"]

    @property
    def effective_padding_x(self) -> int:
        """最终生效的水平内边距（用户值优先于 size 档位默认值）。"""
        if self.padding_x is not None:
            return int(self.padding_x)
        return tag_metrics(self.size)["padding_x"]

    def _handle_close(self, event=None):
        if self._on_close is not None:
            self._on_close(event)
        if event is not None and event.is_handled:
            return
        self._start_exit()

    # ==================== 动效：关闭离场（绘制期） ====================

    def _start_exit(self) -> None:
        """启动关闭离场（fade + clip）；动效关闭 / 无窗口时同步落终值。"""
        if not self._visible and not self._exit_motion.is_animating:
            return
        self._exit_motion.set_open(False)

    def _on_exit_settled(self, is_open: bool) -> None:
        """离场收尾（``on_settled``）：退场完成后再真正隐藏（一次性布局）。"""
        if not is_open:
            self.visible = False

    def _sync_exit_pose(self) -> OverlayPose:
        """render 首行同步：用户重新显示时把离场进度复位到完全可见。"""
        motion = self._exit_motion
        if self._visible and not motion.is_animating and motion.progress < 1.0:
            motion.snap(True)
        return motion.pose

    def _get_local_pos(self, event) -> Tuple[float, float]:
        if hasattr(event, "mouse") and event.mouse:
            return (event.local_x, event.local_y)
        return (-1, -1)

    def _close_hit_rect(self) -> Tuple[float, float, float, float]:
        """命中矩形：视觉 10×10 以中心外扩到 ≥24×24（§18 视觉 / 命中分离，不挤压布局）。"""
        return expand_hit_rect(*self._close_rect)

    def _is_in_close_area(self, local_x: float, local_y: float) -> bool:
        return contains_hit(self._close_hit_rect(), local_x, local_y)

    def find_component_at(self, x: float, y: float):
        """checkable 标签整件命中外扩到 ≥24 高（视觉高度 22 不变）。

        视觉与命中分离：布局仍按内容高度，命中区以整件矩形为中心外扩；
        关闭件仍由子组件自身命中优先。
        """
        if not self.visible:
            return None
        close_button = self._close_button
        if self.closable and close_button is not None:
            hit = close_button.find_component_at(
                x - close_button.offset_x, y - close_button.offset_y
            )
            if hit is not None:
                return hit
        if self.checkable and contains_hit(
            expand_hit_rect(0.0, 0.0, float(self.width), float(self.height)), x, y
        ):
            return self
        return super().find_component_at(x, y)

    def _handle_mouse_down(self, event):
        if self.disabled or not self.closable:
            return
        local_x, local_y = self._get_local_pos(event)
        if self._is_in_close_area(local_x, local_y):
            self._close_pressed = True
            self.request_repaint()

    def _handle_mouse_up(self, event):
        if self.disabled or not self.closable or not self._close_pressed:
            return
        self._close_pressed = False
        # 关闭点击由 CloseButton 子组件的 on_click 执行；这里只回落按压视觉态
        close_button = self._close_button
        if close_button is not None and getattr(event, "target", None) is not close_button:
            close_button._reset_interaction_state()
        self.request_repaint()

    def _handle_mouse_enter(self, event):
        if self.disabled:
            # disabled：不显示手型光标、不进入 hover 视觉（F-DA-29）
            self._hovered = False
            self.set_cursor(CursorType.NO)
            return
        if self._is_focusable_tag():
            # 可交互标签（关闭 / 选中）显示手型光标
            self._hovered = True
            self.set_cursor(CursorType.HAND)
        else:
            self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        # 离开时清理悬停/按压态：目标态由 render 同步到动效进度（平滑回落，不跳变）
        self._hovered = False
        self._close_hovered = False
        self._close_pressed = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_move(self, event):
        if self.disabled:
            if self._close_hovered:
                self._close_hovered = False
                self.request_repaint()
            return
        if not self.closable:
            return
        local_x, local_y = self._get_local_pos(event)
        was_hovered = self._close_hovered
        self._close_hovered = self._is_in_close_area(local_x, local_y)
        if was_hovered != self._close_hovered:
            self.request_repaint()

    def get_preferred_size(self) -> Tuple[float, float]:
        font_size = self.effective_font_size
        padding_x = self.effective_padding_x
        text_width = estimate_text_width(self.text, font_size)
        # 有绘制上下文时用实测宽度（render 用 measure_text，估算宽字会压住关闭图标）
        with self.measure_context() as context:
            if context is not None and self.text:
                measured, _ = context.measure_text(self.text, Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal))
                text_width = float(measured)
        w = text_width + padding_x * 2
        if self.closable:
            w += self.effective_close_size + theme_manager.current_theme.spacing_xxs
        return (w, self.effective_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))

        if self.closable:
            close_s = self.effective_close_size
            close_x = self.width - self.effective_padding_x - close_s
            close_y = (self.height - close_s) // 2
            self._close_rect = (close_x, close_y, close_s, close_s)
            close_button = self._close_button
            if close_button is not None:
                # 关闭件在构造期以当时 metrics 尺寸创建（B3-11）：layout 时重读，
                # 否则 components 覆盖 / 跨主题后内部图标仍按旧尺寸缩放。
                close_button.size = float(close_s)
                close_button.box_size = float(close_s)
                btn_w, btn_h = close_button.layout(BoxConstraints.tight(close_s, close_s))
                close_button.set_bounds_internal(close_x, close_y, btn_w, btn_h)

        return (self.width, self.height)

    def _toggle_checked(self) -> None:
        """切换选中态并回调 on_change（鼠标点击与键盘 Enter / Space 共用）。"""
        self.checked = not self.checked
        if self._on_change is not None:
            self._on_change(self.checked)

    def _handle_check_click(self, event):
        if self.disabled or not self.checkable:
            return
        if getattr(event, "target", self) is not self:
            return  # 关闭件点击不得触发选中态切换
        # 关闭区点击已由关闭流程消费：不得再触发选中态切换
        if self.closable:
            local_x, local_y = self._get_local_pos(event)
            if self._is_in_close_area(local_x, local_y):
                return
        self._toggle_checked()

    def _get_close_hover_bg(self) -> Color:
        """关闭钮悬停圆底（light/plain 为类型色，dark 为深一档变体）。"""
        return tag_close_hover_bg(
            theme_manager.current_theme,
            self.color_token,
            self.variant.value,
            custom_color=self._custom_color,
        )

    # ==================== 动效：hover / checked 颜色过渡（绘制期） ====================

    def _sync_motion_targets(self) -> None:
        """把当前状态同步为动效目标（render 首行调用；只改绘制期进度）。"""
        disabled = self.disabled
        self._checked_motion.set_target(
            1.0 if (not disabled and self.checkable and self.checked) else 0.0
        )
        self._hover_motion.set_target(
            1.0 if (not disabled and self.checkable and self._hovered) else 0.0
        )
        self._close_motion.set_target(
            1.0
            if (not disabled and self.closable and (self._close_hovered or self._close_pressed))
            else 0.0
        )

    def _checked_hover_bg(self, theme: Theme) -> Color:
        """选中态 hover 底色（antd checkable-checked:hover = colorPrimaryHover）。"""
        if self._custom_color is not None or self.color_token is not None:
            solid = tag_colors(
                theme, self.color_token, "solid", custom_color=self._custom_color
            )
            return make_variants(solid.bg, theme=theme).hover
        return theme.primary_hover

    def on_mount(self):
        """挂载时接回动效基元（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)
        self._exit_motion.revive()

    def on_unmount(self):
        # 卸载时立即落位并注销 controller（保留 MotionValue / OverlayMotion 以便复挂载复用）
        self._checked_motion.snap_to(self._checked_motion.target)
        self._hover_motion.snap_to(self._hover_motion.target)
        self._close_motion.snap_to(self._close_motion.target)
        self._exit_motion.dispose()
        super().on_unmount()

    def render(self, context: IGraphicsContext):
        self._sync_motion_targets()
        exit_pose = self._sync_exit_pose()
        opacity = max(0.0, min(1.0, exit_pose.opacity))
        clip = max(0.0, min(1.0, exit_pose.clip))
        if opacity < 1.0:
            context.save()
            context.set_opacity(opacity)
        if clip < 1.0:
            context.save_clip()
            context.clip_rect(0.0, 0.0, self.width, self.height * clip)
        theme = theme_manager.current_theme
        # antd Tag `transition: all .2s`：未选中 ↔ 选中、checkable hover 均走颜色过渡
        base = tag_colors(
            theme, self.color_token, self.variant.value, custom_color=self._custom_color
        )
        bg_color = base.bg
        border_color = base.border
        text_color = base.text
        transparent = theme.black.with_alpha(0)
        if self.checkable:
            # antd `.ant-tag-checkable`：未选中态完全透明（无底色 / 无边框），
            # 选中时由下面的 checked 进度渐变到 colorPrimary 实底。
            bg_color = transparent
            border_color = transparent
            if self.color_token is None and self._custom_color is None:
                text_color = theme.text
        disabled = self.disabled
        if disabled:
            # disabled 视觉（F-DA-29）：中性表面 / 边框；语义色只保留文字色，不整体灰化。
            # antd colorBgContainerDisabled = colorFillTertiary(4%)，不是 quaternary。
            if self.checkable and not self.checked:
                bg_color = transparent
                border_color = transparent
            else:
                bg_color = theme.fill_tertiary
                border_color = (
                    theme.border_disabled
                    if self.variant is TagVariant.OUTLINED and not self.checkable
                    else transparent
                )
            if self._custom_color is None and self.color_token is None:
                text_color = theme.text_disabled
        else:
            checked_progress = self._checked_motion.value if self.checkable else 0.0
            if checked_progress > 0.0:
                solid = tag_colors(
                    theme, self.color_token, "solid", custom_color=self._custom_color
                )
                bg_color = lerp_color(bg_color, solid.bg, checked_progress)
                border_color = lerp_color(border_color, solid.border, checked_progress)
                text_color = lerp_color(text_color, solid.text, checked_progress)
            hover_progress = self._hover_motion.value
            if self.checkable and hover_progress > 0.0:
                if self.checked:
                    bg_color = lerp_color(bg_color, self._checked_hover_bg(theme), hover_progress)
                else:
                    bg_color = lerp_color(bg_color, theme.fill_secondary, hover_progress)
                    text_color = lerp_color(text_color, theme.primary, hover_progress)

        font_size = self.effective_font_size
        padding_x = self.effective_padding_x

        tag_rect = Rect(0, 0, self.width, self.height)
        context.draw_rectangle(
            tag_rect,
            fill_color=bg_color,
            border_color=border_color,
            border_width=theme_manager.current_theme.line_width,
            radius=theme.border_radius_sm,
        )

        font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)
        text_str = str(self.text)
        text_width, text_height = (
            context.measure_text(text_str, font)
            if hasattr(context, "measure_text")
            else (font_size * len(text_str), font_size)
        )

        close_space = self.effective_close_size + theme.spacing_xxs if self.closable else 0
        available_width = self.width - padding_x * 2 - close_space
        text_x = padding_x + (available_width - text_width) // 2
        text_y = (self.height - text_height) // 2
        text_rect = Rect(text_x, text_y, text_width, text_height)
        context.draw_text(text_str, text_rect, font, text_color)

        if self.closable:
            close_button = self._close_button
            if close_button is not None:
                # antd：关闭图标无彩色圆底；colorIcon(text_tertiary) → hover colorTextHeading(text)
                close_progress = 0.0 if disabled else max(0.0, min(1.0, self._close_motion.value))
                if disabled:
                    icon_color = theme.text_disabled
                else:
                    icon_color = lerp_color(theme.text_tertiary, theme.text, close_progress)
                # 宿主自管配色渐变（动效进度由 Tag 的 MotionValue 驱动）
                close_button.color = icon_color
                close_button.hover_color = icon_color
                close_button.active_color = icon_color
                close_button.paint(context)

        # 关闭离场收尾：恢复 clip / opacity 绘制状态
        if clip < 1.0:
            context.restore_clip()
        if opacity < 1.0:
            context.restore()

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            tag_rect,
            radius=theme.border_radius_sm,
            border_width=theme_manager.current_theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)


class CheckableTag(Tag):
    """可选中标签（对齐 Ant Design ``Tag.CheckableTag``）。"""

    def __init__(self, text: str = "", checked: bool = False, on_change=None, **kwargs):
        super().__init__(text=text, checked=checked, checkable=True, on_change=on_change, **kwargs)
