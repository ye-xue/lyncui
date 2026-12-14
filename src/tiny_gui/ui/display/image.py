"""
Image 图片组件
支持从文件路径或字节流加载图片，支持多种填充模式
"""

from typing import Callable, List, Optional, Tuple, Union, cast

from ...core import Color, Rect
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from .._color import ColorLike
from .._metrics import resolve_component_tokens
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ImageFit
from ..layouts import Column, Row, Wrap


class Image(Component):
    """
    图片组件

    特性：
    - 支持从文件路径加载
    - 支持从字节流加载
    - 支持多种填充模式（fill/contain/cover/none）
    - 支持设置透明度
    - 支持占位颜色
    - 支持圆角

    用法：
        # 从文件加载
        img = Image(src="C:/images/photo.png")

        # 从字节流加载
        with open("photo.png", "rb") as f:
            img = Image(src=f.read())

        # 设置填充模式和圆角
        img = Image(src="photo.png", fit=ImageFit.COVER, radius=8)
    """

    # ── 声明式属性（reactive_attr）──
    fit = reactive_attr(default=ImageFit.CONTAIN, invalidates="repaint", enum=ImageFit)
    radius: float = reactive_attr(default=0, invalidates="repaint")
    placeholder_color: Optional[Color] = color_attr(default=None)

    # src/opacity 保留手写 property：src 含自然尺寸缓存清理，opacity 含 0~1 钳制
    _src: Optional[Union[str, bytes]]
    _opacity: float
    _fallback_src: Optional[Union[str, bytes]]
    _fallback_component: Optional[Component]
    _on_error: Optional[Callable]
    _load_failed: bool
    _error_reported: bool
    _preview: bool
    _preview_hovered: bool
    _natural_width: float
    _natural_height: float
    _natural_src: Optional[Union[str, bytes]]

    @property
    def preview(self) -> bool:
        """点击是否打开图片预览（全屏遮罩 + 关闭按钮）。"""
        return self._preview

    @preview.setter
    def preview(self, value: bool):
        value = bool(value)
        if self._preview == value:
            return
        self._preview = value
        self.request_repaint()

    @property
    def fallback(self) -> Optional[Union[str, bytes, Component]]:
        """加载失败回退（图片路径/字节流或 Component）。"""
        if self._fallback_component is not None:
            return self._fallback_component
        return self._fallback_src

    @fallback.setter
    def fallback(self, value: Optional[Union[str, bytes, Component]]):
        if value is not None and not isinstance(value, (str, bytes, Component)):
            raise TypeError(f"Image.fallback 必须是路径/字节流/Component，收到 {type(value).__name__}")
        old_component = self._fallback_component
        if old_component is not None:
            self.remove_child(old_component)
        if isinstance(value, Component):
            self._fallback_component = value
            self._fallback_src = None
            self.add_child(value)
        else:
            self._fallback_component = None
            self._fallback_src = value
        self._natural_src = None
        self.request_layout()

    @property
    def on_error(self) -> Optional[Callable]:
        return self._on_error

    @on_error.setter
    def on_error(self, value: Optional[Callable]):
        self._on_error = value

    @property
    def src(self):
        return self._src

    @src.setter
    def src(self, value):
        if getattr(self, "_src", None) == value:
            return
        self._src = value
        self._natural_width = 0.0
        self._natural_height = 0.0
        self._natural_src = None
        self._load_failed = False
        self._error_reported = False
        self.request_layout()

    @property
    def opacity(self) -> float:
        return self._opacity

    @opacity.setter
    def opacity(self, value: float):
        converted = max(0.0, min(1.0, float(value)))
        if getattr(self, "_opacity", None) == converted:
            return
        self._opacity = converted
        self.request_repaint()

    @property
    def effective_placeholder_color(self) -> Color:
        """最终生效的占位颜色（未指定时使用组件 token ``placeholder_bg``）。"""
        if self.placeholder_color is not None:
            return self.placeholder_color
        return cast(Color, resolve_component_tokens("Image")["placeholder_bg"])

    def __init__(
        self,
        src: Optional[Union[str, bytes]] = None,
        width: Optional[float] = None,
        height: Optional[float] = None,
        fit: Union[ImageFit, str] = ImageFit.CONTAIN,
        opacity: float = 1.0,
        radius: float = 0,
        placeholder_color: Optional[ColorLike] = None,
        preview: bool = False,
        fallback: Optional[Union[str, bytes, Component]] = None,
        on_error: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            src: 图片路径或字节流（None 显示占位色块）
            width: 固定宽度（None 根据图片比例自适应）
            height: 固定高度（None 根据图片比例自适应）
            fit: 填充模式，可选值为 ImageFit 枚举或字符串（fill/contain/cover/none）
            opacity: 透明度（0.0 ~ 1.0）
            radius: 圆角半径
            placeholder_color: 无图片时的占位颜色（None 时使用主题 bg_layout）
            preview: 点击是否打开图片预览
            fallback: 加载失败回退（图片路径/字节流或 Component）
            on_error: 加载失败回调（接收 src）
        """
        super().__init__(**kwargs)

        self._fallback_src = None
        self._fallback_component = None
        self._on_error = None
        self._load_failed = False
        self._error_reported = False
        self._preview = False
        self._preview_hovered = False
        self._natural_width = 0.0
        self._natural_height = 0.0
        self._natural_src = None
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 相等守卫会读取）
        self._src = None
        self._opacity = 1.0

        self.src = src
        self._on_error = on_error
        self.preview = preview
        if fallback is not None:
            self.fallback = fallback
        self.on(EventType.MOUSE_CLICK, self._handle_preview_click)
        self.on(EventType.MOUSE_ENTER, self._handle_preview_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_preview_leave)
        self.fit = self.convert_enum(fit, ImageFit)
        self.opacity = opacity
        self.radius = radius
        self.placeholder_color = placeholder_color  # type: ignore[assignment]
        if width is not None:
            self.preferred_width = width
        if height is not None:
            self.preferred_height = height

    def _ensure_natural_size(self):
        """从渲染器测量并缓存图像自然尺寸（src 变化时失效）。

        无窗口/渲染器不可用时保持 0，走显式尺寸/占位路径。
        """
        if self._src is None or self._natural_src == self._src:
            return
        renderer = self.renderer
        if renderer is None:
            return
        self._natural_src = self._src
        try:
            measured = renderer.measure_image(self._src)
        except Exception:
            measured = None
        if measured and measured[0] > 0 and measured[1] > 0:
            self._natural_width, self._natural_height = measured
            self._load_failed = False
            return
        # 加载失败：回退占位/fallback，并回调一次 on_error
        self._load_failed = True
        if not self._error_reported:
            self._error_reported = True
            if self._on_error is not None:
                try:
                    self._on_error(self._src)
                except Exception:
                    logger.exception("[Image] on_error 回调异常")
        if self._fallback_src is not None:
            try:
                fb = renderer.measure_image(self._fallback_src)
                if fb and fb[0] > 0 and fb[1] > 0:
                    self._natural_width, self._natural_height = fb
            except Exception:
                pass

    def get_preferred_size(self) -> Tuple[float, float]:
        self._ensure_natural_size()
        pref_w = self.preferred_width
        pref_h = self.preferred_height
        if pref_w is not None and pref_h is not None:
            return (pref_w, pref_h)
        if self._natural_width > 0 and self._natural_height > 0:
            ratio = self._natural_width / self._natural_height
            if pref_w is not None:
                return (pref_w, pref_w / ratio)
            if pref_h is not None:
                return (pref_h * ratio, pref_h)
            return (self._natural_width, self._natural_height)
        if pref_w is not None:
            return (pref_w, 100.0)
        if pref_h is not None:
            return (100.0, pref_h)
        return (100.0, 100.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        if self._load_failed and self._fallback_component is not None:
            self._fallback_component.layout(BoxConstraints.tight(self.width, self.height))
            self._fallback_component.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    def _active_src(self) -> Optional[Union[str, bytes]]:
        if self._src and not self._load_failed:
            return self._src
        if self._load_failed and self._fallback_src is not None:
            return self._fallback_src
        return None

    def render(self, context: IGraphicsContext):
        active = self._active_src()
        if active is None:
            if self._load_failed and self._fallback_component is not None:
                self._fallback_component.paint(context)
            else:
                self._render_placeholder(context)
            return
        if self.radius > 0:
            self._render_with_radius(context, active)
        else:
            self._render_image(context, active)

    def _render_placeholder(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Image")
        rect = Rect(0, 0, self.width, self.height)
        context.draw_rectangle(
            rect,
            fill_color=self.effective_placeholder_color,
            border_color=tokens["border"],
            border_width=int(tokens["border_width"]),
            radius=self.radius,
        )

    def _image_draw_rect(self) -> Rect:
        """按 fit 计算图像绘制矩形（相对组件局部坐标）。"""
        self._ensure_natural_size()
        w, h = self.width, self.height
        nw, nh = self._natural_width, self._natural_height
        if nw <= 0 or nh <= 0 or self.fit is ImageFit.FILL:
            return Rect(0, 0, w, h)
        if self.fit is ImageFit.NONE:
            return Rect((w - nw) / 2, (h - nh) / 2, nw, nh)
        if self.fit is ImageFit.CONTAIN:
            scale = min(w / nw, h / nh)
        else:  # COVER
            scale = max(w / nw, h / nh)
        dw, dh = nw * scale, nh * scale
        return Rect((w - dw) / 2, (h - dh) / 2, dw, dh)

    def _render_image(self, context: IGraphicsContext, src: Union[str, bytes]):
        rect = self._image_draw_rect()
        needs_clip = rect.x < 0 or rect.y < 0 or rect.x + rect.width > self.width or rect.y + rect.height > self.height
        if needs_clip:
            context.save_clip()
            context.clip_rect(0, 0, self.width, self.height)
        context.draw_image(src, rect, opacity=self.opacity)
        if needs_clip:
            context.restore_clip()

    def _handle_preview_click(self, event):
        # 只响应缩略图自身的点击：预览浮层以本组件为 logical_parent，浮层内的
        # 点击会沿声明链冒泡回来。不判 target 会把「点预览大图 / 关闭 / 上一张」
        # 当成再次点击缩略图，每点一次再叠一层遮罩（越点越黑）。
        if getattr(event, "target", None) is not self:
            return
        if not self._preview or not self.visible or self.disabled:
            return
        sources = [self._src] if self._src and not self._load_failed else ([self._fallback_src] if self._fallback_src else [])
        if not sources:
            return
        _show_image_preview(self.get_root_window(), sources, 0, owner=self)

    def _handle_preview_enter(self, event):
        if self._preview and self._active_src() is not None:
            self.set_cursor(CursorType.HAND)

    def _handle_preview_leave(self, event):
        if self._preview:
            self.set_cursor(CursorType.ARROW)

    def _render_with_radius(self, context: IGraphicsContext, src: Union[str, bytes]):
        context.save_clip()
        path = context.create_path()
        r = self.radius
        x, y, w, h = 0, 0, self.width, self.height

        path.move_to(x + r, y)
        path.line_to(x + w - r, y)
        path.arc_to(Rect(x + w - 2 * r, y, 2 * r, 2 * r), -90, 90)
        path.line_to(x + w, y + h - r)
        path.arc_to(Rect(x + w - 2 * r, y + h - 2 * r, 2 * r, 2 * r), 0, 90)
        path.line_to(x + r, y + h)
        path.arc_to(Rect(x, y + h - 2 * r, 2 * r, 2 * r), 90, 90)
        path.line_to(x, y + r)
        path.arc_to(Rect(x, y, 2 * r, 2 * r), 180, 90)
        path.close()

        context.clip_path(path)
        context.draw_image(src, self._image_draw_rect(), opacity=self.opacity)
        context.restore_clip()


class PreviewGroup(Component):
    """多图预览组：缩略图列表 + 全屏预览（上一张 / 下一张）。

    用法::

        PreviewGroup(sources=["a.png", "b.png"], width=120, height=90)
    """

    def __init__(
        self,
        sources: Optional[List[Union[str, bytes]]] = None,
        width: Optional[float] = None,
        height: Optional[float] = None,
        spacing: Optional[int] = None,
        key=None,
    ):
        super().__init__(key=key)
        tokens = resolve_component_tokens("PreviewGroup")
        self._sources = list(sources or [])
        self._thumb_width = float(tokens["thumb_width"]) if width is None else float(width)
        self._thumb_height = float(tokens["thumb_height"]) if height is None else float(height)
        self._spacing = int(tokens["spacing"]) if spacing is None else int(spacing)
        self._root: Optional[Component] = None
        self._rebuild()

    @property
    def sources(self) -> List[Union[str, bytes]]:
        return list(self._sources)

    @sources.setter
    def sources(self, value: Optional[List[Union[str, bytes]]]):
        converted = list(value or [])
        if converted == self._sources:
            return
        self._sources = converted
        self._rebuild()

    def _rebuild(self):
        old = self._root
        tokens = resolve_component_tokens("PreviewGroup")
        thumbs: List[Component] = []
        for index, src in enumerate(self._sources):
            thumb = Image(
                src=src,
                width=self._thumb_width,
                height=self._thumb_height,
                fit="cover",
                radius=int(tokens["border_radius"]),
            )
            thumb.on(EventType.MOUSE_CLICK, self._thumb_handler(index))
            thumbs.append(thumb)
        self._root = Wrap(children=thumbs, spacing=self._spacing, run_spacing=self._spacing)
        if old is not None and old in self._children:
            self.replace_child(old, self._root)
        else:
            self.add_child(self._root)
        self.request_layout()

    def _thumb_handler(self, index: int):
        def handler(event):
            self._open(index)

        return handler

    def _open(self, index: int):
        _show_image_preview(self.get_root_window(), self._sources, index, owner=self)

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._root.get_preferred_size() if self._root is not None else (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._root is None:
            return (0.0, 0.0)
        width, height = self._root.layout(constraints)
        self._root.set_bounds_internal(0, 0, width, height)
        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self._root is not None:
            self._root.paint(context)


def _is_in_subtree(component: Optional[Component], root: Component) -> bool:
    """组件是否在 ``root`` 的宿主父链子树内（含 root 自身）。"""
    node = component
    while node is not None:
        if node is root:
            return True
        node = getattr(node, "parent", None)
    return False


def _restore_preview_focus(window, target: Optional[Component]) -> None:
    """关闭预览后归还焦点（对齐 Modal afterClose：目标不可用则清空）。"""
    manager = getattr(window, "focus_manager", None)
    if manager is None:
        return
    if (
        target is not None
        and getattr(target, "_is_mounted", False)
        and getattr(target, "enabled", True)
        and getattr(target, "visible", True)
    ):
        manager.request_focus(target)
        if manager.get_focused() is target:
            return
    manager.clear_focus()


def _show_image_preview(
    window, sources: List[Union[str, bytes]], start_index: int = 0, owner=None
) -> None:
    """打开全屏图片预览（ModalMask + 上一张/下一张 + 关闭）。

    走 ``window.show_overlay`` 而非直接取 ``window.modal_mask`` 服务：
    预览浮层绑定 ``owner``，图片组件卸载时级联销毁，不再残留。

    焦点协议（对齐 Modal）：预览采用到 ``modal`` 层（barrier + focus_trap），
    打开时焦点进入浮层内首个可聚焦控制件；控制件均为 ``Button``（Enter / Space
    等价点击）。预览同时记录打开前焦点，关闭（关闭按钮 / ESC）时归还，避免
    焦点停留在被遮挡内容或空态上。
    """
    if window is None or not sources:
        return
    from ..feedback.modal import ModalMask
    from .button import Button
    from .text import Text

    manager = getattr(window, "focus_manager", None)
    # 打开前焦点：关闭时归还（宿主焦点陷阱在遮罩显示时可能已清掉焦点，
    # 预览自行记录一份，保证「打开 → 关闭」后键盘焦点回到原处）
    focus_before = manager.get_focused() if manager is not None else None

    max_width = max(200.0, float(window.width) * 0.75)
    max_height = max(150.0, float(window.height) * 0.75)
    state = {"index": max(0, min(start_index, len(sources) - 1))}

    image = Image(src=sources[state["index"]], width=max_width, height=max_height, fit="contain")
    tokens = resolve_component_tokens("PreviewGroup")
    counter = Text(
        text=f"{state['index'] + 1} / {len(sources)}",
        color=tokens["preview_text"],
    )

    def apply(index: int):
        state["index"] = max(0, min(index, len(sources) - 1))
        image.src = sources[state["index"]]
        counter.text = f"{state['index'] + 1} / {len(sources)}"
        prev_btn.disabled = state["index"] == 0
        next_btn.disabled = state["index"] == len(sources) - 1

    handle_holder: dict = {}

    def close_preview(_event=None):
        """关闭预览：句柄 release + 归还打开前焦点（对齐 Modal afterClose 协议）。"""
        handle = handle_holder.get("handle")
        if handle is not None:
            handle.close()
        _restore_preview_focus(window, focus_before)

    prev_btn = Button(text="‹", variant="text", on_click=lambda e: apply(state["index"] - 1))
    next_btn = Button(text="›", variant="text", on_click=lambda e: apply(state["index"] + 1))
    close_btn = Button(text="✕", variant="text", on_click=close_preview)
    viewer = Column(
        children=[
            Row(
                children=[prev_btn, image, next_btn],
                spacing=int(tokens["preview_gap"]),
                main_axis_align="center",
                cross_axis_align="center",
            ),
            Row(
                children=[counter, close_btn],
                spacing=int(tokens["preview_row_gap"]),
                main_axis_align="center",
            ),
        ],
        spacing=int(tokens["preview_gap"]),
        cross_axis_align="center",
    )
    if len(sources) == 1:
        prev_btn.visible = False
        next_btn.visible = False
    else:
        prev_btn.disabled = state["index"] == 0
        next_btn.disabled = state["index"] == len(sources) - 1

    mask = ModalMask(
        child=viewer,
        mask_closable=True,
        # antd 预览遮罩用 colorBgMask（= theme.bg_mask，自带 0.45 alpha），不硬编码
        on_mask_click=close_preview,
    )

    # antd 的 preview body 是 pointer-events:none，只有图片与操作件接收点击，
    # 其余落回 mask（默认 closable）。这里的 Column / Row 透明区域同样是视觉上的
    # 遮罩：按下面板空白必须关闭预览，而不是把 CLICK 冒泡给缩略图再开一层。
    preview_controls = (counter, prev_btn, next_btn, close_btn)

    def _hits_preview_image(event) -> bool:
        """事件是否落在图片实际绘制区（排除 contain 产生的黑边）。"""
        if getattr(event, "target", None) is not image:
            return False
        abs_x, abs_y = image.get_absolute_position()
        draw_rect = image._image_draw_rect()
        x = float(event.raw_x) - float(abs_x)
        y = float(event.raw_y) - float(abs_y)
        return (
            draw_rect.x <= x <= draw_rect.x + draw_rect.width
            and draw_rect.y <= y <= draw_rect.y + draw_rect.height
        )

    def _on_preview_press(event):
        target = getattr(event, "target", None)
        if _hits_preview_image(event):
            return
        if target is not None and any(_is_in_subtree(target, control) for control in preview_controls):
            return
        close_preview()
        event.stop_propagation()

    viewer.on(EventType.MOUSE_DOWN, _on_preview_press)

    def _on_preview_key(event):
        """预览键盘补充：ESC 关闭、←/→ 切换（多图）；Enter/Space 由 Button 处理。"""
        key = getattr(getattr(event, "key", None), "key_name", "").lower()
        if key == "escape":
            close_preview()
            event.stop_propagation()
        elif key == "arrowleft" and len(sources) > 1:
            apply(state["index"] - 1)
            event.stop_propagation()
        elif key == "arrowright" and len(sources) > 1:
            apply(state["index"] + 1)
            event.stop_propagation()

    mask.on(EventType.KEY_DOWN, _on_preview_key)
    # 遮罩点击关闭走 ModalMask 自己的 MOUSE_DOWN 回调（→ 句柄 release），而不是
    # 宿主的 dismiss_on_outside_click：后者调用组件级 hide()，不经过宿主焦点陷阱的
    # 归还路径，会把焦点丢在关闭后的空态。
    handle = window.show_overlay(
        mask,
        layer="modal",
        barrier=True,
        owner=owner,
    )
    handle_holder["handle"] = handle

    # 焦点进入兜底：宿主 focus_trap 已把焦点移入浮层内；子树挂载延迟（pending enter）
    # 时这里主动落到首个控制件，避免键盘焦点停留在被遮挡的内容上。
    if manager is not None:
        focused = manager.get_focused()
        if focused is None or not _is_in_subtree(focused, mask):
            first_control = prev_btn if len(sources) > 1 else close_btn
            manager.request_focus(first_control)
