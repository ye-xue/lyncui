"""Skeleton 骨架屏：首屏加载占位，避免布局跳变。

对齐 AntD ``Skeleton``（avatar / title / paragraph / round / active / loading + child）。
占位块在 ``render`` 中以当前主题填充色绘制；``active`` 扫光动画（1.4s 循环高亮带
平移）由 ``AnimationController`` 驱动并逐帧 ``request_repaint``，不可见时暂停
（AGENTS §8.4 / §8.5）。
"""

from typing import Any, Dict, List, Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import skeleton_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from .skeleton_parts import (
    _SkeletonScan,
    normalize_avatar,
    normalize_paragraph,
    normalize_title,
    resolve_block_width,
)

_FALLBACK_WIDTH = 300.0


class Skeleton(_SkeletonScan, Component):
    """骨架屏。

    用法::

        Skeleton()                                   # 标题 + 3 行段落
        Skeleton(avatar=True)                       # 头像 + 文字
        Skeleton(active=True, loading=loaded, child=content)
        Skeleton(title=False, paragraph={"rows": 2, "last_row_width": 0.4})
    """

    round = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        active: bool = False,
        loading: bool = True,
        avatar: Union[bool, Dict[str, Any], Any] = False,
        title: Union[bool, Dict[str, Any], Any] = True,
        paragraph: Union[bool, Dict[str, Any], Any] = True,
        round: bool = False,
        child: Optional[Component] = None,
        **kwargs,
    ):
        """
        Args:
            active: 是否启用扫光动画（1.4 秒循环高亮带平移，antd Skeleton active）
            loading: True 渲染骨架；False 渲染 ``child``（无 child 时不占位）
            avatar: 头像占位（bool / dict / SkeletonAvatarConfig）
            title: 标题占位（bool / dict / SkeletonTitleConfig）
            paragraph: 段落占位（bool / dict / SkeletonParagraphConfig）
            round: 占位块是否使用全圆角
            child: ``loading=False`` 时展示的内容
        """
        super().__init__(**kwargs)

        self._init_scan_state()
        self._blocks: List[Tuple[float, float, float, float, str, bool]] = []
        self._child: Optional[Component] = None
        # loading setter 的相等守卫读取 _loading；title 等 setter 读取配置字段
        self._loading = True
        self._active = False
        self._title_cfg = None
        self._paragraph_cfg = None
        self._avatar_cfg = None

        self.title = title
        self.paragraph = paragraph
        self.avatar = avatar
        self.round = round
        self.loading = loading
        self.child = child
        self.active = active

    # ==================== 属性 ====================

    @property
    def child(self) -> Optional[Component]:
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        if self._child is not None:
            self.remove_child(self._child)
        self._child = value
        if value is not None:
            self.add_child(value)
            value.visible = not self._loading
        self.request_layout()

    @property
    def loading(self) -> bool:
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        value = bool(value)
        if self._loading == value:
            return
        self._loading = value
        if self._child is not None:
            self._child.visible = not value
        self.request_layout()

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

    @property
    def title(self):
        return self._title_cfg

    @title.setter
    def title(self, value):
        cfg = normalize_title(value)
        if self._title_cfg == cfg:
            return
        self._title_cfg = cfg
        self.request_layout()

    @property
    def paragraph(self):
        return self._paragraph_cfg

    @paragraph.setter
    def paragraph(self, value):
        cfg = normalize_paragraph(value)
        if self._paragraph_cfg == cfg:
            return
        self._paragraph_cfg = cfg
        self.request_layout()

    @property
    def avatar(self):
        return self._avatar_cfg

    @avatar.setter
    def avatar(self, value):
        cfg = normalize_avatar(value)
        if self._avatar_cfg == cfg:
            return
        self._avatar_cfg = cfg
        self.request_layout()

    # ==================== 扫光动画 ====================

    def on_mount(self):
        if self._active:
            self._scan_attach()

    def on_unmount(self):
        self._scan_detach()
        super().on_unmount()

    # ==================== 布局 ====================

    def _content_plan(self, available_width: float) -> Tuple[float, float, List[Tuple]]:
        """计算骨架尺寸与占位块列表（相对自身 0,0）。"""
        t = theme_manager.current_theme
        metrics = skeleton_metrics()
        title = self._title_cfg
        paragraph = self._paragraph_cfg
        avatar = self._avatar_cfg

        finite = available_width != float("inf") and available_width > 0
        avail = float(available_width) if finite else _FALLBACK_WIDTH

        avatar_size = 0.0
        if avatar is not None:
            # 未显式指定 size 时读 skeleton metrics（P3 死 key 接通，默认 48 = 原字面量）
            avatar_size = (
                float(metrics["avatar_size"])
                if avatar.size is None
                else float(avatar.size)
            )
        gap = float(t.spacing_md) if avatar is not None else 0.0
        content_avail = max(0.0, avail - avatar_size - gap) if avatar is not None else avail

        blocks: List[Tuple] = []
        content_x = avatar_size + gap
        content_h = 0.0

        if title is not None:
            title_h = float(title.height if title.height is not None else metrics["title_height"])
            title_w = resolve_block_width(float(title.width), content_avail)
            blocks.append((content_x, 0.0, title_w, title_h, "bg", False))
            content_h = title_h

        if paragraph is not None and paragraph.rows > 0:
            row_h = float(
                paragraph.row_height if paragraph.row_height is not None else metrics["row_height"]
            )
            row_gap = float(paragraph.row_gap if paragraph.row_gap is not None else metrics["row_gap"])
            if title is not None:
                # antd：无头像 title→paragraph = controlHeightSM(24)；
                # 有头像 = paragraphMarginTop(marginLG + marginXXS = 28)。
                default_title_gap = (
                    float(metrics["avatar_title_gap"])
                    if avatar is not None
                    else float(metrics["title_gap"])
                )
                content_h += (
                    float(paragraph.title_gap)
                    if paragraph.title_gap is not None
                    else default_title_gap
                )
            for row in range(paragraph.rows):
                if row == paragraph.rows - 1:
                    row_w = resolve_block_width(float(paragraph.last_row_width), content_avail)
                else:
                    row_w = content_avail
                blocks.append((content_x, content_h, row_w, row_h, "row_bg", False))
                content_h += row_h
                if row < paragraph.rows - 1:
                    content_h += row_gap

        height = max(avatar_size, content_h)
        if avatar is not None:
            blocks.insert(
                0, (0.0, 0.0, avatar_size, avatar_size, "bg", avatar.shape == "circle")
            )

        has_text = title is not None or (paragraph is not None and paragraph.rows > 0)
        width = avatar_size + gap + (content_avail if has_text else 0.0)
        if not finite:
            width = min(width, _FALLBACK_WIDTH) if avatar is None else width
        return width, height, blocks

    def get_preferred_size(self) -> Tuple[float, float]:
        if not self._loading and self._child is not None:
            return self._child.get_preferred_size()
        width, height, _ = self._content_plan(float("inf"))
        return width, height

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._loading:
            self._blocks = []
            if self._child is not None:
                child_w, child_h = self._child.layout(constraints)
                self._child.set_bounds_internal(0, 0, child_w, child_h)
                self.width, self.height = constraints.constrain(child_w, child_h)
            else:
                self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        width, height, blocks = self._content_plan(constraints.max_width)
        self.width, self.height = constraints.constrain(width, height)
        self._blocks = blocks
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：布局被紧约束压缩时，骨架块仍按原始规划坐标绘制。

        高亮动画 / 脏区归因都依赖该边界，否则越界块被视口剔除或漏重绘。
        """
        if not self._loading or not self._blocks:
            return super().paint_bounds()
        max_x = max(x + w for x, _y, w, _h, *_rest in self._blocks)
        max_y = max(y + h for _x, y, _w, h, *_rest in self._blocks)
        return (0.0, 0.0, max(self.width, max_x), max(self.height, max_y))

    def render(self, context: IGraphicsContext):
        if not self._loading:
            if self._child is not None:
                self._child.paint(context)
            return

        base_radius = float(skeleton_metrics()["block_radius"])
        for x, y, w, h, token, circle in self._blocks:
            if circle:
                radius = h / 2
            elif self.round:
                radius = h / 2
            else:
                radius = min(base_radius, h / 2)
            # 基色占位块 + active 时的渐变扫光带（绘制期，不触发布局）
            self._draw_block(context, x, y, w, h, radius=radius, token=token)

    # ==================== 命中测试 ====================

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        if self._loading or self._child is None:
            return None
        child_x = x - self._child.offset_x
        child_y = y - self._child.offset_y
        return self._child.find_component_at(child_x, child_y)


__all__ = ["Skeleton"]
