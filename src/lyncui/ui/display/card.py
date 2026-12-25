"""
Card 卡片组件
将信息聚合在卡片容器中展示（组合式架构）
"""

from typing import Callable, List, Optional, Tuple, Union

from ...core import Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import Theme, theme_manager
from .._focus_ring import FocusableMixin, dispatch_click
from .._metrics import card_metrics, card_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import CardVariant
from ..layouts import Column, Container, Positioned, Stack
from ..motion import MotionValue, lerp_color
from .divider import Divider
from .text import Text


class _CardLoadingOverlay(Component):
    """Card loading 内容区占位层（F-DA-20）。

    不透明主题表面 + 全尺寸 Skeleton：加载中盖住真实内容（内容保持布局以维持
    卡片尺寸），同时在命中的最上层拦截点击 / hover；Skeleton 只占位不参与命中。
    """

    def __init__(self, skeleton: Component, **kwargs):
        super().__init__(**kwargs)
        self._skeleton = skeleton
        self.add_child(skeleton)

    def get_preferred_size(self) -> Tuple[float, float]:
        """占位层首选尺寸 = Skeleton 规划尺寸（无内容 body 的纯 loading 卡片用）。"""
        width, height = self._skeleton.get_preferred_size()
        return (float(width), float(height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        max_w = constraints.max_width
        max_h = constraints.max_height
        if max_w == float("inf") or max_h == float("inf"):
            # 无界维度（如 Column 自由布局阶段）回退骨架首选尺寸，避免占位层塌成 0
            pref_w, pref_h = self._skeleton.get_preferred_size()
            if max_w == float("inf"):
                max_w = float(pref_w)
            if max_h == float("inf"):
                max_h = float(pref_h)
        self.width, self.height = constraints.constrain(max_w, max_h)
        sk_w, sk_h = self._skeleton.layout(BoxConstraints.tight(self.width, self.height))
        self._skeleton.set_bounds_internal(0, 0, sk_w, sk_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=card_tokens()["bg"],
            border_color=None,
        )
        self._skeleton.paint(context)


class Card(FocusableMixin, Component):
    """
    卡片组件

    组合式架构：
    Card
    └── _root (Container, 白色背景 + 圆角 + 边框)
        └── Column
            ├── Container (title: 标题 + 副标题)
            ├── Divider (title 存在时)
            └── Container (child 内容)

    特性：
    - 支持标题和副标题
    - 支持卡片头部和内容区域
    - 支持 outlined（边框）/ borderless 外观
    - hoverable 悬停阴影
    - loading 态用 Skeleton 占位（保持卡片尺寸，内容不可见 / 不接收交互）
    - 支持自定义内边距
    - 支持圆角
    - disabled 视觉（表面 fill_quaternary + 边框 border_disabled，不灰化内容语义色）

    用法：
        Card(
            title="卡片标题",
            child=Text(text="卡片内容")
        )

        Card(
            title="用户信息",
            subtitle="基本信息",
            children=[Text(text="姓名：张三"), Text(text="年龄：25")]
        )
    """

    # ── 声明式属性（reactive_attr）──
    hoverable = reactive_attr(default=False, invalidates="repaint")
    _variant: CardVariant
    _loading: bool
    _clip_content: bool
    _loading_view: Optional[Component]  # loading 占位 Skeleton（loading_size 度量为 avatar 尺寸）
    _loading_overlay: Optional[Component]  # 内容区 Stack 内的 Positioned 覆盖层（隐藏时=非 loading）
    _body: Optional[Component]
    _hovered: bool
    _cover: Optional[Component]
    _extra: Optional[Component]
    _actions: List[Component]
    _title: str
    _subtitle: str
    _padding: Optional[int]
    _title_padding: Optional[int]
    _child: Optional[Component]
    # hoverable 阴影 / 边框 0.2s 颜色过渡进度（绘制期，仅 request_repaint）
    _hover_motion: MotionValue

    @property
    def child(self) -> Optional[Component]:
        """卡片内容子组件（运行期可替换 / 置 None，重建内部子树）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        self._child = value
        self._rebuild()

    @property
    def clip_content(self) -> bool:
        """是否裁剪内容区超出本区域的子组件绘制（默认 False，不裁剪）。

        与布局容器的 ``clip_content`` 同一策略（方案 B）：默认让点击光晕 / 焦点环 /
        角标等外溢绘制完整显示；需要把内容严格限制在卡片内容区内时显式传 True
        （内部用 ``Stack(clip_content=True)`` 实现）。只裁内容区，不裁卡片自身
        阴影 / 边框 / 圆角表面。
        """
        return self._clip_content

    @clip_content.setter
    def clip_content(self, value: bool):
        value = bool(value)
        if self._clip_content == value:
            return
        self._clip_content = value
        # 内容区 Stack 在 _build 中创建：重建内部子树让裁剪立即生效
        self._rebuild()

    @property
    def loading(self) -> bool:
        """loading 态：内容区替换为 Skeleton 占位（保持尺寸，内容不可见 / 不接收交互）。"""
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        value = bool(value)
        if self._loading == value:
            return
        self._loading = value
        if self._loading_overlay is not None:
            # 有内容 body：只切换占位覆盖层，真实内容保持布局（尺寸不变）
            self._loading_overlay.visible = value
        elif self._body is None:
            # 无内容 body：加载态需插入 / 移除占位容器，走整体重建
            self._rebuild()
        self.request_layout()
        self.request_repaint()

    def _make_loading_skeleton(self) -> Component:
        """创建 loading 占位 Skeleton（avatar 尺寸消费 ``Card.loading_size`` 度量）。"""
        # display → feedback 延迟导入：避免 display/__init__ 期间的包循环
        from ..feedback.skeleton import Skeleton

        return Skeleton(
            avatar={"size": float(card_metrics()["loading_size"])},
            title=True,
            paragraph={"rows": 2},
        )

    @property
    def extra(self) -> Optional[Component]:
        """标题栏右侧额外内容。"""
        return self._extra

    @extra.setter
    def extra(self, value: Optional[Component]):
        if self._extra is value:
            return
        self._extra = value
        self._rebuild()

    @property
    def cover(self) -> Optional[Component]:
        """卡片封面（显示在标题上方）。"""
        return self._cover

    @cover.setter
    def cover(self, value: Optional[Component]):
        if self._cover is value:
            return
        self._cover = value
        self._rebuild()

    @property
    def actions(self) -> List[Component]:
        return list(self._actions)

    @actions.setter
    def actions(self, value: Optional[List[Component]]):
        new_actions = list(value or [])
        if new_actions == self._actions:
            return
        self._actions = new_actions
        self._rebuild()

    @property
    def variant(self) -> CardVariant:
        """卡片外观：outlined（默认，画边框）/ borderless（不画边框）。"""
        return self._variant

    @variant.setter
    def variant(self, value: Union[CardVariant, str]):
        converted = self.convert_enum(value, CardVariant)
        if self._variant == converted:
            return
        self._variant = converted
        self._rebuild()

    # title/subtitle/padding/header_padding/border_radius 保留手写 property：setter 触发 _rebuild()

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
    def subtitle(self) -> str:
        return self._subtitle

    @subtitle.setter
    def subtitle(self, value: str):
        if self._subtitle == value:
            return
        self._subtitle = value
        self._rebuild()

    @property
    def padding(self) -> Optional[int]:
        """内容区域内边距（None 使用 card_metrics 默认值）。"""
        return self._padding

    @padding.setter
    def padding(self, value: Optional[int]):
        if self._padding == value:
            return
        self._padding = value
        self._rebuild()

    @property
    def header_padding(self) -> Optional[int]:
        """标题区域内边距（None 使用 card_metrics 默认值）。"""
        return self._title_padding

    @header_padding.setter
    def header_padding(self, value: Optional[int]):
        if self._title_padding == value:
            return
        self._title_padding = value
        self._rebuild()

    @property
    def effective_padding(self) -> int:
        """最终生效的内容内边距（具体值优先于 metrics 默认）。"""
        if self._padding is not None:
            return int(self._padding)
        return int(card_metrics()["padding"])

    @property
    def effective_header_padding(self) -> int:
        """最终生效的标题内边距（具体值优先于 metrics 默认）。"""
        if self._title_padding is not None:
            return int(self._title_padding)
        return int(card_metrics()["header_padding"])

    _border_radius: Optional[int]

    @property
    def border_radius(self) -> Optional[int]:
        return self._border_radius

    @border_radius.setter
    def border_radius(self, value: Optional[int]):
        if self._border_radius == value:
            return
        self._border_radius = value
        self._rebuild()

    @property
    def effective_border_radius(self) -> int:
        """最终生效的圆角（用户值优先于 Card 组件 token）。"""
        if self._border_radius is not None:
            return self._border_radius
        return int(card_tokens()["border_radius"])

    # ── on_click 覆盖：可点击 Card 才进入 Tab 顺序（纯展示 Card 不抢焦点）──
    _on_click_handler: Optional[Callable]

    @property
    def on_click(self) -> Optional[Callable]:
        return self._on_click_handler

    @on_click.setter
    def on_click(self, value: Optional[Callable]):
        changed = self._on_click_handler != value
        self._on_click_handler = value
        if changed and getattr(self, "_is_mounted", False):
            self._sync_focus_registration()

    @property
    def _clickable(self) -> bool:
        return self._on_click_handler is not None and not self.disabled

    def _sync_focus_registration(self) -> None:
        if self._clickable:
            self._register_focus()
        else:
            self._unregister_focus()

    def _register_focus(self) -> None:
        # 只让可点击 Card 进入 FocusManager（展示型 Card 不参与 Tab 遍历）
        if self._clickable:
            super()._register_focus()

    def _handle_card_key_down(self, event) -> None:
        """键盘可达：可点击 Card 上 Enter / Space 等同鼠标点击（§3.8）。"""
        if event.target is not self or not self._clickable:
            return
        key = getattr(event, "key", None)
        if key is not None and key.key_name in ("Enter", "Space"):
            dispatch_click(self)
            event.stop_propagation()

    def _handle_card_mouse_down(self, event) -> None:
        if self._clickable and event.target is self:
            self.request_focus()

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        child: Optional[Component] = None,
        variant: Union[CardVariant, str] = CardVariant.OUTLINED,
        padding: Optional[int] = None,
        header_padding: Optional[int] = None,
        border_radius: Optional[int] = None,
        cover: Optional[Component] = None,
        extra: Optional[Component] = None,
        actions: Optional[List[Component]] = None,
        children: Optional[List[Component]] = None,
        hoverable: bool = False,
        loading: bool = False,
        clip_content: bool = False,
        **kwargs,
    ):
        """
        Args:
            title: 卡片标题
            subtitle: 卡片副标题
            child: 卡片内容子组件
            variant: 卡片外观（outlined 默认画边框 / borderless 不画边框）
            padding: 内容区域内边距
            header_padding: 标题区域内边距
            border_radius: 边框圆角半径（None 时使用 Card 组件 token ``border_radius``）
            cover: 封面组件（标题上方，撑满卡片宽度）
            extra: 标题栏右侧额外内容
            actions: 底部操作区组件列表
            children: 内容子组件列表（与 child 二选一；children 纵向排列）
            hoverable: 悬停时高亮边框
            loading: loading 态（内容区用 Skeleton 占位，内容不可见 / 不接收交互）
            clip_content: 是否把内容区子组件裁剪到内容区矩形（默认 False 不裁剪；
                显式 True 时内容区使用 ``Stack(clip_content=True)``）
        """
        # 基类 __init__ 会赋值 on_click（便捷回调），其 setter 读取私有字段；
        # 私有字段必须先于 super() 初始化（AGENTS §11 唯一例外）。
        self._on_click_handler = None
        # clip_content 在 _build 前读取（手写 property 的存储字段先于 setter 初始化）
        self._clip_content = bool(clip_content)
        super().__init__(**kwargs)
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_card_key_down)
        self.on(EventType.MOUSE_DOWN, self._handle_card_mouse_down)

        # hoverable 阴影 / 边框颜色过渡（antd Card `box-shadow / border-color .2s`）：
        # 进度只改绘制期属性，逐帧 request_repaint，绝不触发布局。
        # 降级（未挂载 / 无 animation_manager / 动效关闭）由 MotionValue 直接落终值。
        self._hover_motion = MotionValue(self, initial=0.0, duration="base", curve="default")

        # 例外：title/subtitle/padding/header_padding/border_radius 的 setter
        # 均触发 _rebuild() → _build()，而 _build 依赖所有字段已初始化。
        # init 阶段直接赋私有字段，末尾统一调用一次 _build()，避免重复重建及字段未初始化报错。
        self._root: Optional[Container] = None
        self._title = title
        self._subtitle = subtitle
        self._variant = self.convert_enum(variant, CardVariant)
        self._padding = padding
        self._title_padding = header_padding
        self._border_radius = border_radius
        self._child = child
        self._cover = cover
        self._extra = extra
        self._actions = list(actions or [])
        self._content_children = list(children or [])
        self._loading = False
        self._loading_view = None
        self._loading_overlay = None
        self._body = None
        self._hovered = False
        # 当前子树烘焙时的主题实例（切主题后需重建，见 on_mount/_on_theme_changed）
        self._built_theme: Optional[Theme] = None

        self._build()
        self.hoverable = hoverable
        self.on(EventType.MOUSE_ENTER, self._handle_hover_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_hover_leave)
        if loading:
            self.loading = True

    def on_mount(self):
        """挂载时注册主题监听，并补建主题快照（构造后/卸载期间切主题也能生效）。"""
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        if self._built_theme is not theme_manager.current_theme:
            self._build()
            self.request_layout()

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        # 停表并注销 controller（保留 MotionValue 实例以便再次挂载复用，与 Tag 一致）
        self._hover_motion.snap_to(self._hover_motion.target)
        super().on_unmount()

    def _build(self):
        column_children: List[Component] = []
        tokens = card_tokens()

        if self._cover is not None:
            column_children.append(self._cover)

        if self._title or self._subtitle or self._extra is not None:
            header_texts: List[Component] = []
            if self._title:
                header_text = Text(text=self._title, font_size=int(tokens["header_font_size"]), strong=True)
                header_texts.append(header_text)
            if self._subtitle:
                sub_text = Text(text=self._subtitle, font_size=int(tokens["subtitle_font_size"]))
                header_texts.append(sub_text)

            header_body: Component = Column(children=header_texts, spacing=card_metrics()["header_gap"], padding=0)
            if self._extra is not None:
                from ..layouts import Expanded, Row

                header_body = Row(
                    children=[Expanded(child=header_body), self._extra],
                    spacing=card_metrics()["content_gap"],
                    main_axis_size="max",
                    cross_axis_align="center",
                )
            # antd：头部 `padding: 0 24px` —— 只有**水平**内边距，垂直由内容居中撑开；
            # 早期实现把 header_padding(24) 当四边用，头部比 antd 高约 16px。
            metrics = card_metrics()
            header_h_pad = self.effective_header_padding
            header_v_pad = int(metrics["header_vertical_pad"])
            header_container = Container(
                child=header_body,
                padding=(header_h_pad, header_v_pad, header_h_pad, header_v_pad),
                color=tokens["header_bg"],
            )
            column_children.append(header_container)
            # antd Card 头部分隔线与内容贴合，无上下间距
            column_children.append(Divider(margin_vertical=0))

        body: Optional[Component] = self._child
        if body is None and self._content_children:
            body = Column(
                children=list(self._content_children), spacing=card_metrics()["content_gap"], padding=0
            )
        self._body = body
        if body is not None:
            column_children.append(self._build_body_container(body))
        elif self._loading:
            # 无内容 body 的纯 loading 卡片：占位层直接作为内容区
            column_children.append(self._build_body_container(None))
        else:
            self._loading_view = None
            self._loading_overlay = None

        if self._actions:
            from ..layouts import Row

            # antd Card 操作区分隔线与内容贴合，无上下间距
            column_children.append(Divider(margin_vertical=0))
            column_children.append(
                Container(
                    child=Row(
                        children=list(self._actions),
                        spacing=card_metrics()["actions_gap"],
                        main_axis_align="center",
                        main_axis_size="max",
                    ),
                    padding=card_metrics()["actions_padding"],
                    color=tokens["actions_bg"],
                )
            )

        old_root = self._root
        outlined = self._variant is CardVariant.OUTLINED
        border_width = int(tokens["border_width"]) if outlined else 0
        new_root = Container(
            child=Column(
                children=column_children,
                spacing=0,
                padding=0,
                cross_axis_align="stretch",
            ),
            color=tokens["disabled_bg"] if self.disabled else tokens["bg"],
            border_radius=self.effective_border_radius,
            border_color=(tokens["disabled_border"] if self.disabled else tokens["border"])
            if outlined
            else None,
            border_width=border_width,
        )
        if old_root is not None and old_root in self._children:
            # 运行期重建：卸载旧 root（含 on_unmount 与绑定清理），新 root
            # 随父组件立即挂载；复用子组件在新树中重新挂载并重建绑定
            self.replace_child(old_root, new_root)
        else:
            self.add_child(new_root)
        self._root = new_root
        self._built_theme = theme_manager.current_theme

    def _build_body_container(self, body: Optional[Component]) -> Container:
        """构建内容区容器：真实内容 + loading 占位覆盖层（Stack，内容保持布局）。"""
        skeleton = self._make_loading_skeleton()
        self._loading_view = skeleton
        overlay = _CardLoadingOverlay(skeleton)
        if body is None:
            self._loading_overlay = None
            return Container(child=overlay, padding=self.effective_padding)
        # Positioned 不参与 Stack 尺寸计算 → 卡片尺寸仍由真实内容决定（保持尺寸）；
        # 覆盖层盖住内容并在命中序最上层拦截点击 / hover。
        positioned = Positioned(child=overlay, top=0, left=0, right=0, bottom=0)
        positioned.visible = self._loading
        self._loading_overlay = positioned
        return Container(
            child=Stack(children=[body, positioned], clip_content=self.clip_content),
            padding=self.effective_padding,
        )

    def _rebuild(self):
        self._build()
        if self.is_mounted:
            self.request_layout()

    def _handle_hover_enter(self, event):
        if self.disabled:
            # disabled：不显示手型、不进入 hover 视觉（交互全部闸门）
            self.set_cursor(CursorType.NO)
            return
        interactive = self.hoverable or self.on_click is not None
        if interactive and not self._loading:
            self.set_cursor(CursorType.HAND)
            if self.hoverable and not self._hovered:
                self._hovered = True
                self.request_repaint()
        else:
            self.set_cursor(CursorType.ARROW)

    def _handle_hover_leave(self, event):
        self.set_cursor(CursorType.ARROW)
        if self._hovered:
            self._hovered = False
            self.request_repaint()

    def _get_header_height(self) -> float:
        if not self._title and not self._subtitle:
            return 0
        tokens = card_tokens()
        metrics = card_metrics()
        # antd `headerHeight = fontSizeLG × lineHeightLG + padding × 2`
        # （es/card/style/index.js prepareComponentToken）。注意公式里的 `padding` 是
        # seed `padding`(16)，不是横向的 `headerPadding`(24)——头部垂直内边距由
        # `header_vertical_pad` 单独承载，早期误用 header_padding 让头部高 8px。
        theme = theme_manager.current_theme
        ratio = float(theme.line_height_lg) / float(theme.font_size_lg)
        h = float(tokens["header_font_size"]) * ratio + float(metrics["header_vertical_pad"]) * 2
        if self._subtitle:
            h += float(tokens["subtitle_font_size"]) + float(metrics["header_gap"])
        return h
    def get_preferred_size(self) -> Tuple[float, float]:
        """回退首选尺寸（内容驱动测量用）：走 ``card_metrics()``，不再写死 300×200。"""
        metrics = card_metrics()
        return (float(metrics["preferred_width"]), float(metrics["preferred_height"]))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._root:
            self.width = 0
            self.height = 0
            return (0, 0)

        w, h = self._root.layout(constraints)
        self._root.set_bounds_internal(0, 0, w, h)
        self.width = w
        self.height = h
        return (w, h)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：布局矩形 ∪（不裁剪时）可见子树外溢绘制 ∪ hover 阴影（AGENTS §18）。

        ``clip_content=False``（默认）时内容区子组件（Button 光晕 / 焦点环、Badge 角标）
        可画到内容区之外，边界必须并入内部根容器的绘制边界；裁剪时只保留卡片自身
        布局矩形与 hover 阴影。视觉外扩不扩大命中（红线 3）。
        """
        bounds: Tuple[float, float, float, float] = (0.0, 0.0, float(self.width), float(self.height))
        root = self._root
        if root is not None and root.visible:
            rb = root.paint_bounds()
            rx = root.offset_x + rb[0]
            ry = root.offset_y + rb[1]
            x1 = max(bounds[0] + bounds[2], rx + rb[2])
            y1 = max(bounds[1] + bounds[3], ry + rb[3])
            x0 = min(bounds[0], rx)
            y0 = min(bounds[1], ry)
            bounds = (x0, y0, x1 - x0, y1 - y0)
        if not self.hoverable:
            return bounds
        # 延迟导入：display 包先于 feedback 包导入，模块级反向依赖会形成循环
        from ..feedback._shadow import shadow_group_bounds

        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height, group="light")
        x0 = min(bounds[0], sx)
        y0 = min(bounds[1], sy)
        x1 = max(bounds[0] + bounds[2], sx + sw)
        y1 = max(bounds[1] + bounds[3], sy + sh)
        return (x0, y0, x1 - x0, y1 - y0)

    def _sync_hover_motion(self) -> None:
        """把 hoverable / loading / disabled / hovered 状态同步为过渡目标（render 首行调用）。"""
        target = (
            1.0 if (self.hoverable and self._hovered and not self._loading and not self.disabled) else 0.0
        )
        self._hover_motion.set_target(target)

    def _sync_disabled_style(self) -> None:
        """disabled 视觉（F-DA-29）：表面 ``fill_quaternary`` + 边框 ``border_disabled``。

        只改表面 / 边框，不灰化卡片内语义色（AGENTS §6 / §10）；运行期切 disabled
        也即时生效（root 是在构造 / 主题切换时烘焙的表面，这里按当前状态同步）。
        """
        if self._root is None:
            return
        tokens = card_tokens()
        disabled = self.disabled
        desired_bg = tokens["disabled_bg"] if disabled else tokens["bg"]
        if self._root.bg_color != desired_bg:
            self._root.bg_color = desired_bg
        if self._variant is CardVariant.OUTLINED:
            desired_border = tokens["disabled_border"] if disabled else tokens["border"]
            if self._root.border_color != desired_border:
                self._root.border_color = desired_border

    def render(self, context: IGraphicsContext):
        if not self._root:
            return

        self._sync_disabled_style()
        self._sync_hover_motion()
        # antd Card hoverable：box-shadow / border-color 0.2s 过渡（绘制期插值）
        hover_progress = max(0.0, min(1.0, self._hover_motion.value))
        if hover_progress > 0.0:
            # hover 阴影 = light 档成组（boxShadowTertiary 语义，真实模糊 + 下移偏移）；
            # 过渡期按进度缩放阴影 alpha，避免阴影突现。
            # 延迟导入：display 包先于 feedback 包导入，模块级反向依赖会形成循环。
            from ..feedback._shadow import paint_shadow_group

            paint_shadow_group(
                context,
                Rect(0, 0, self.width, self.height),
                float(self.effective_border_radius),
                group="light",
                opacity=hover_progress,
            )

        self._root.paint(context)

        if hover_progress > 0.0 and self._variant is CardVariant.OUTLINED:
            tokens = card_tokens()
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=None,
                border_color=lerp_color(
                    tokens["border"],
                    tokens["border_hover"],
                    hover_progress,
                ),
                border_width=theme_manager.current_theme.line_width,
                radius=self.effective_border_radius,
            )

        # loading 占位由内容区 Stack 的覆盖层负责（保持尺寸 + 拦截命中），
        # 这里不再绘制半透明遮罩 / 旋转指示器（F-DA-20）。

        # focus-visible：可点击 Card 的统一焦点环（绘制期，不触发布局）
        if self._clickable:
            self.paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.height),
                radius=float(self.effective_border_radius),
                border_width=theme_manager.current_theme.line_width,
            )

    def _on_theme_changed(self, theme_name: str):
        """主题切换：重建内部子树（复用用户 child，不丢用户组件状态）。"""
        self._rebuild()

    def find_component_at(self, x, y):
        if not self._root:
            return None
        if self.disabled:
            # disabled：内容不可交互（命中停在卡片自身，用于 not-allowed 光标与视觉）
            return self if self.contains_point(x, y) else None
        # loading：命中由内容区最上层的占位覆盖层拦截（内容不可点击 / hover）
        return self._root.find_component_at(x, y)

    @property
    def is_mounted(self) -> bool:
        """只读转发基类挂载标志（不可写：挂载状态只应由生命周期系统管理）"""
        return getattr(self, "_is_mounted", False)
