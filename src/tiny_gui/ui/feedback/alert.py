"""
Alert 警告横幅组件
用于页面中展示重要的提示信息（组合式架构）
"""

from typing import Callable, List, Optional, Tuple, Union, cast

from ...core import Color
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._component_tokens import alert_colors
from .._metrics import alert_metrics
from ..core import BoxConstraints, Component
from ..display import Text
from ..display.close_button import CloseButton
from ..display.icons import CheckCircle, CloseCircle, ExclamationCircle, InfoCircle
from ..enums import AlertType
from ..layouts import Column, Container, Expanded, Row, SizedBox
from ..overlay._motion import OverlayMotion, OverlayPose

# Alert 只支持 success / warning / error / info 四种语义；
# PRIMARY 与 DEFAULT 一样回退 info（保持历史行为）。
_TYPE_ICON = {
    AlertType.SUCCESS: CheckCircle,
    AlertType.WARNING: ExclamationCircle,
    AlertType.ERROR: CloseCircle,
    AlertType.INFO: InfoCircle,
}


def _local_point_in(ancestor: Component, descendant: Component, x: float, y: float) -> Optional[Tuple[float, float]]:
    """把 ``ancestor`` 局部坐标换算为 ``descendant`` 局部坐标（祖先/后代无关系时 None）。"""
    node: Optional[Component] = descendant
    while node is not None and node is not ancestor:
        x -= node.offset_x
        y -= node.offset_y
        node = node.parent
    return (x, y) if node is ancestor else None


class Alert(Component):
    """
    警告横幅组件

    组合式架构：
    Alert
    └── _root (Container: 类型对应背景色 + 边框 + 圆角)
        └── Row(padding)
            ├── Icon (类型对应图标 + 颜色)
            ├── SizedBox
            ├── Expanded(Column
            │       ├── Text(title, bold)
            │       └── Text(description)
            │   )
            └── Close 按钮 (closable 时)

    特性：
    - 支持四种类型（success/warning/error/default）
    - 支持标题和描述
    - 支持关闭按钮
    - 支持居中显示

    用法：
        Alert(title="成功", description="操作已完成", type=AlertType.SUCCESS)
        Alert(title="警告", description="请注意风险", type=AlertType.WARNING, closable=True)

    """

    # ── 声明式属性（reactive_attr）──
    # center / color / banner / action 保留手写 property：setter 触发 _rebuild()
    # （布局与配色烘焙进子树），reactive_attr 只能标脏不会重建。
    _center: bool
    _color: Optional[Color]
    _banner: bool
    _action: Optional[Component]
    _type: AlertType
    _title: str
    _description: str
    _closable: bool
    _show_icon: bool

    @property
    def center(self) -> bool:
        """内容是否居中（对齐 AntD ``centered``）。"""
        return self._center

    @center.setter
    def center(self, value: bool):
        value = bool(value)
        if self._center == value:
            return
        self._center = value
        self._rebuild()

    @property
    def color(self) -> Optional[Color]:
        """自定义图标 / 标题颜色（None 使用 type 默认色）。"""
        return self._color

    @color.setter
    def color(self, value: Optional[ColorLike]):
        new_color = coerce_color(value)
        if self._color == new_color:
            return
        self._color = new_color
        self._rebuild()

    @property
    def banner(self) -> bool:
        """横幅模式（无圆角 / 边框，铺满宽度）。"""
        return self._banner

    @banner.setter
    def banner(self, value: bool):
        value = bool(value)
        if self._banner == value:
            return
        self._banner = value
        self._rebuild()

    @property
    def action(self) -> Optional[Component]:
        """右侧操作组件（运行期可替换 / 置 None）。"""
        return self._action

    @action.setter
    def action(self, value: Optional[Component]):
        if self._action is value:
            return
        self._action = value
        self._rebuild()

    def _get_type_colors(self) -> dict:
        """按类型解析配色（主题切换安全；颜色映射见 _component_tokens.alert_colors）。"""
        colors = alert_colors(theme_manager.current_theme, self._type)
        return {
            "bg": colors.bg,
            "border": colors.border,
            "title": colors.title,
            "icon": _TYPE_ICON.get(self._type, InfoCircle),
        }

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str):
        if self._title == value:
            return
        self._title = value
        self._rebuild()

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str):
        if self._description == value:
            return
        self._description = value
        self._rebuild()

    @property
    def type(self) -> AlertType:
        return self._type

    @type.setter
    def type(self, value):
        converted = self.convert_enum(value, AlertType)
        if self._type == converted:
            return
        self._type = converted
        self._rebuild()

    @property
    def alert_type(self) -> AlertType:
        return self._type

    @alert_type.setter
    def alert_type(self, value):
        self.type = value

    @property
    def closable(self) -> bool:
        return self._closable

    @closable.setter
    def closable(self, value: bool):
        if self._closable == value:
            return
        self._closable = value
        self._rebuild()

    @property
    def show_icon(self) -> bool:
        return self._show_icon

    @show_icon.setter
    def show_icon(self, value: bool):
        if self._show_icon == value:
            return
        self._show_icon = value
        self._rebuild()

    @property
    def on_close(self) -> Optional[Callable]:
        """关闭回调（接收 Event；``event.prevent_default()`` 可阻止关闭）。"""
        return self._on_close

    @on_close.setter
    def on_close(self, value: Optional[Callable]):
        self._on_close = value

    def __init__(
        self,
        title: str = "",
        description: str = "",
        type: Union[AlertType, str] = AlertType.INFO,
        closable: bool = False,
        show_icon: bool = False,
        center: bool = False,
        banner: bool = False,
        action: Optional[Component] = None,
        on_close: Optional[Callable] = None,
        color: Optional[ColorLike] = None,
        **kwargs,
    ):
        """
        Args:
            title: 标题文字
            description: 描述信息
            type: 类型，可选值 DEFAULT/SUCCESS/WARNING/ERROR/INFO
            closable: 是否显示关闭按钮
            show_icon: 是否显示图标（默认 False）
            center: 是否居中显示
            banner: 横幅模式（无圆角/边框，铺满宽度）
            action: 右侧操作组件
            on_close: 关闭回调，None 表示无回调
            color: 自定义图标/标题颜色（Color 对象），None 使用 type 默认颜色
        """
        super().__init__(**kwargs)

        # 例外：type/closable/show_icon 的 setter 均触发 _rebuild()（依赖多字段已初始化）。
        # init 阶段直接赋私有字段，末尾统一调用一次 _rebuild()。
        self._root: Optional[Container] = None
        # 关闭件（closable=True 时存在；运行期重建 / false 时为 None）
        self._close_button: Optional[CloseButton] = None
        self._type = self.convert_enum(type, AlertType)
        self._on_close = on_close
        self._title = title
        self._description = description
        self._closable = closable
        self._show_icon = show_icon
        self._banner = bool(banner)
        self._action = action
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 相等守卫会读取）
        self._center = False
        self._color = None
        # 动效（批次 3，绘制期）：关闭离场 fade；settled 后再 visible=False
        # （可配合的外部离场容器在本仓尚不存在 → 只做绘制期收场，隐藏时一次性布局）。
        self._close_motion = OverlayMotion(
            self,
            hidden=OverlayPose(opacity=0.0, clip=0.0),
            duration="slow",
            on_settled=self._on_close_settled,
            initial_open=True,
        )

        # property 参数走 setter（descriptor 无重建副作用，可安全在 _rebuild 前赋值）
        self.color = color  # type: ignore[assignment]
        self.center = center

        self._rebuild()

    def _get_colors(self) -> dict:
        colors = alert_colors(theme_manager.current_theme, self._type, custom_color=self.color)
        return {
            "bg": colors.bg,
            "border": colors.border,
            "title": colors.title,
            "icon": _TYPE_ICON.get(self._type, InfoCircle),
        }

    @property
    def effective_color(self) -> Color:
        if self.color is not None:
            return self.color
        colors = self._get_type_colors()
        return cast(Color, colors["title"])

    def _handle_close(self, event=None):
        if self._on_close is not None:
            self._on_close(event)
        if event is not None and event.is_handled:
            return
        self._start_close_fade()

    # ==================== 动效：关闭离场（绘制期） ====================

    def _start_close_fade(self) -> None:
        """启动关闭淡出；动效关闭 / 无窗口时经 settled 同步落终值。"""
        if not self._visible and not self._close_motion.is_animating:
            return
        self._close_motion.set_open(False)

    def _on_close_settled(self, is_open: bool) -> None:
        """离场收尾（``on_settled``）：淡出完成后再隐藏（一次性布局）。"""
        if not is_open:
            self.visible = False

    def _rebuild(self):
        colors = self._get_colors()
        theme = theme_manager.current_theme
        metrics = alert_metrics()
        with_description = bool(self._description)

        row_children: List[Component] = []

        if self._show_icon:
            icon_fn = colors["icon"]
            icon_size = (
                metrics["icon_size_with_desc"] if with_description else metrics["icon_size"]
            )
            icon = icon_fn(size=float(icon_size), color=colors["title"])
            row_children.append(icon)
            # antd：图标间距 = marginXS(8)；有描述时 = marginSM(12)
            row_children.append(
                SizedBox(width=theme.spacing_sm if with_description else theme.spacing_xs)
            )

        column_children: List[Component] = []
        title_font_size = (
            metrics["title_font_size_with_desc"] if with_description else metrics["title_font_size"]
        )
        if self._title:
            title_text = Text(text=self._title, font_size=title_font_size, strong=True)
            column_children.append(title_text)
        if self._description:
            # antd：描述字号 = fontSize(14)，与标题同级，靠字重与色阶分层
            msg_text = Text(text=self._description, font_size=theme.font_size_base)
            column_children.append(msg_text)

        content_column = Column(
            children=column_children,
            spacing=theme.spacing_xxs,
            padding=0,
            cross_axis_align="center" if self._center else "start",
        )
        if self._center:
            # 居中模式不占满剩余宽度：图标 + 文本作为一个整体居中
            row_children.append(content_column)
        else:
            row_children.append(Expanded(child=content_column))

        if self._action is not None:
            row_children.append(SizedBox(width=theme.spacing_xs))
            row_children.append(self._action)

        if self._closable:
            # antd：关闭件 fontSize = fontSizeIcon(12)、colorIcon(text_tertiary)，
            # hover → colorIconHover(colorText)；命中外扩 ≥24（视觉尺寸不变）
            close_btn = CloseButton(
                size=theme.font_size_sm,
                color=theme.text_tertiary,
                hover_color=theme.text,
                owner=self,
                on_click=self._handle_close,
            )
            self._close_button = close_btn
            row_children.append(SizedBox(width=theme.spacing_xs))
            row_children.append(close_btn)
        else:
            self._close_button = None

        content_row = Row(
            children=row_children,
            spacing=0,
            padding=0,
            main_axis_align="center" if self._center else "start",
        )

        old_root = self._root
        padding_v = (
            metrics["padding_v_with_desc"] if with_description else metrics["padding_v"]
        )
        padding_h = (
            metrics["padding_h_with_desc"] if with_description else metrics["padding_h"]
        )
        new_root = Container(
            child=content_row,
            padding=(padding_h, padding_v, padding_h, padding_v),
            color=colors["bg"],
            border_color=colors["border"],
            border_width=0 if self._banner else 1,
            border_radius=0 if self._banner else int(metrics["border_radius"]),
        )
        if old_root is not None and old_root in self._children:
            # 运行期重建：旧 root 走卸载（on_unmount / 绑定清理），新 root 立即挂载
            self.replace_child(old_root, new_root)
        else:
            self.add_child(new_root)
        self._root = new_root

        if self.is_mounted:
            self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        theme = theme_manager.current_theme
        padding = alert_metrics()
        with_description = bool(self._description)
        pad_v = (
            padding["padding_v_with_desc"] if with_description else padding["padding_v"]
        )
        title_font_size = (
            padding["title_font_size_with_desc"]
            if with_description
            else padding["title_font_size"]
        )
        h = pad_v
        if self._title:
            h += title_font_size + theme.spacing_xxs
        if self._description:
            # antd：描述与标题同为 fontSize，仅字重 / 色阶分层
            h += theme.font_size_base + theme.spacing_xxs
        h += pad_v
        return (400, float(max(h, 36)))

    def on_mount(self):
        """挂载时注册主题监听：主题切换时重建（_rebuild 烘焙主题色/尺寸进子树）。"""
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        # 复用同一实例再挂载（_rebuild 换 root 时子组件被 unmount → mount）：接回离场动效
        self._close_motion.revive()

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        self._close_motion.dispose()
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        self._rebuild()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._root:
            pref_w, pref_h = self.get_preferred_size()
            self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
            self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
            return (self.width, self.height)

        w, h = self._root.layout(constraints)
        self._root.set_bounds_internal(0, 0, w, h)
        self.width = w
        self.height = h
        return (w, h)

    def render(self, context):
        if not self._root:
            return
        # 关闭离场 fade（绘制期）：用户重新显示时把离场进度复位到完全可见
        motion = self._close_motion
        if self._visible and not motion.is_animating and motion.progress < 1.0:
            motion.snap(True)
        opacity = max(0.0, min(1.0, motion.pose.opacity))
        clip = max(0.0, min(1.0, motion.pose.clip))
        if opacity < 1.0:
            context.save()
            context.set_opacity(opacity)
        if clip < 1.0:
            context.save_clip()
            context.clip_rect(0.0, 0.0, self.width, self.height * clip)
        self._root.paint(context)
        if clip < 1.0:
            context.restore_clip()
        if opacity < 1.0:
            context.restore()

    def find_component_at(self, x, y):
        if not self.visible or not self._root or not self.contains_point(x, y):
            return None
        # 关闭件命中矩形外扩到 ≥24×24：外扩区域可能超出 Row / Container 的布局矩形，
        # 因此在 Alert 层级先做换算与守卫（AGENTS §18：视觉 / 命中分离，布局不变）。
        close_btn = self._close_button
        if close_btn is not None and close_btn.visible and not self.disabled:
            point = _local_point_in(self, close_btn, x, y)
            if point is not None and close_btn.find_component_at(point[0], point[1]) is not None:
                return close_btn
        return self._root.find_component_at(x, y)

    @property
    def is_mounted(self) -> bool:
        """只读转发基类挂载标志（不可写：公开 setter 会被响应式包装机制
        意外当作可绑定属性，且挂载状态只应由生命周期系统管理）"""
        return getattr(self, "_is_mounted", False)
