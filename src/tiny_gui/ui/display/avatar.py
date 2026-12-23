"""
Avatar 头像组件
用图标、图片或文字展示用户信息
"""

import os
from typing import Any, Mapping, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext, ImageDrawResult
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._metrics import avatar_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import AvatarShape, ComponentSize

# 自定义像素尺寸的字号缩放基准：按 MEDIUM 档头像尺寸与主题基准字号等比缩放（有上下限）
# 非文件路径字符串（data URI / 网络 URL）按"可交给渲染器加载"处理，避免误判
_NON_FILE_PREFIXES = ("data:", "http://", "https://")
# 字节流图片的魔数前缀（无法解码时回退占位图形，F-DA-25）
_IMAGE_MAGIC_PREFIXES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF8", b"BM", b"RIFF")
# 额外格式魔数：TIFF、ICO / CUR、PSD（其它可解码格式若扩展名未知则交给渲染器判断）
_IMAGE_MAGIC_EXTRA = (b"II*\x00", b"MM\x00*", b"\x00\x00\x01\x00", b"\x00\x00\x02\x00", b"8BPS")
# 带已知图片扩展名时校验文件头（明显坏文件在绘制前就落占位；绘制期解码失败
# 由 draw_image 的 ImageDrawResult 回传并回写缓存，见 ``_src_usable``）；
# 扩展名不在表内的格式只要文件存在即尝试绘制，避免误杀渲染器支持的其它格式。
_HEADER_CHECKED_SUFFIXES = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".jpe",
        ".gif",
        ".bmp",
        ".webp",
        ".tif",
        ".tiff",
        ".ico",
        ".cur",
        ".svg",
        ".avif",
        ".heic",
        ".heif",
    }
)
# 读取文件头的字节数（AVIF / HEIF 的 ftyp 在 offset 4，SVG 需要跳过 BOM）
_IMAGE_HEADER_BYTES = 16


def _looks_like_image_header(header: bytes, suffix: str) -> bool:
    """文件头是否像可解码图片（只做廉价判定，不代替真正的解码）。"""
    if not header:
        return False
    if header.startswith(_IMAGE_MAGIC_PREFIXES):
        return True
    if header.startswith(_IMAGE_MAGIC_EXTRA):
        return True
    # MP4 系容器（AVIF / HEIF）：offset 4 起为 ``ftyp``
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return True
    # 文本型矢量图（SVG）：跳过 UTF-8 BOM 与空白后以 ``<`` 开头
    text = header.lstrip(b"\xef\xbb\xbf").lstrip()
    if suffix == ".svg" and text.startswith(b"<"):
        return True
    return False


class Avatar(Component):
    """
    头像组件

    特性：
    - 支持文字头像（自动取首字）
    - 支持图片头像（路径 / 字节流 / data URI / URL）
    - 图片不可用（路径不存在、文件头不是图片）时回退主题色底 + 文字或人形占位
    - 支持圆形/方形
    - 支持自定义颜色
    - 支持通过 size 参数控制尺寸

    用法：
        Avatar(text="张三")
        Avatar(text="张三", size=48)            # 数值像素尺寸（具体值优先）
        Avatar(text="张三", size="large")       # size 档位（主题三档 token 驱动）
        Avatar(src="avatar.png")
    """

    # ── 声明式属性（reactive_attr）──
    text = reactive_attr(default="", invalidates="repaint")
    src: Optional[Union[str, bytes]] = reactive_attr(default=None, invalidates="repaint")
    # color / text_color 保留手写 property：docstring 承诺接受 Color / "#RRGGBB" / RGB(A) 元组
    _color_value: Optional[Color]
    _text_color_value: Optional[Color]
    shape = reactive_attr(default=AvatarShape.CIRCLE, invalidates="repaint", enum=AvatarShape)
    font_size: Optional[int] = reactive_attr(default=None, invalidates="repaint")
    # src 可用性缓存（路径存在性 / 字节魔数只检查一次，避免每帧 IO）
    _src_check_key: Optional[Union[str, bytes]]
    _src_check_ok: bool

    @staticmethod
    def _normalize_color(value) -> Optional[Color]:
        # P0：统一颜色输入（Color / hex / rgb / RGB(A) 元组）
        return coerce_color(value)

    @property
    def color(self) -> Optional[Color]:
        return self._color_value

    @color.setter
    def color(self, value):
        converted = self._normalize_color(value)
        if getattr(self, "_color_value", None) == converted:
            return
        self._color_value = converted
        self.request_repaint()

    @property
    def text_color(self) -> Optional[Color]:
        return self._text_color_value

    @text_color.setter
    def text_color(self, value):
        converted = self._normalize_color(value)
        if getattr(self, "_text_color_value", None) == converted:
            return
        self._text_color_value = converted
        self.request_repaint()

    # size 保留手写 property：接受「数值像素 / 枚举档位 / 字符串」三态特殊转换
    _size: Optional[Union[int, ComponentSize]]

    @property
    def effective_avatar_size(self) -> int:
        """最终生效的头像尺寸（数值优先；枚举/字符串按 size 档位取主题值）。"""
        if isinstance(self._size, (int, float)):
            return int(self._size)
        return avatar_metrics(self._resolve_size_tier())["size"]

    def _resolve_size_tier(self) -> ComponentSize:
        """组件尺寸档位（数值尺寸按 MEDIUM 档取 token 默认值）。"""
        return self._size if isinstance(self._size, ComponentSize) else ComponentSize.MEDIUM

    def __init__(
        self,
        text: str = "",
        src: Optional[Union[str, bytes]] = None,
        color: Optional[ColorLike] = None,
        text_color: Optional[ColorLike] = None,
        shape: Union[AvatarShape, str] = AvatarShape.CIRCLE,
        size: Optional[Union[int, ComponentSize, str]] = None,
        font_size: Optional[int] = None,
        **kwargs,
    ):
        """
        Args:
            text: 显示的文字（仅取第一个字符作为头像内容）
            src: 图片路径或字节流（None 表示使用文字模式）
            color: 背景颜色（None 时使用主题主色），接受 Color / str / tuple
            text_color: 文字颜色（None 时使用白色），接受 Color / str / tuple
            shape: 形状（circle/square）
            size: 头像尺寸——数值为像素尺寸（具体值优先）；ComponentSize 或字符串 small/medium/large（24/32/40）
            font_size: 字体大小（None 时使用默认 FONT_SIZE_BASE）
        """
        super().__init__(**kwargs)

        # size setter 有相等性守卫（守卫会先读字段），需前置初始化
        self._size = None
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 相等守卫会读取）
        self._color_value = None
        self._text_color_value = None
        # src 可用性缓存（None = 尚未检查）
        self._src_check_key = None
        self._src_check_ok = False

        self.text = text
        self.src = src
        self.color = color  # type: ignore[assignment]
        self.text_color = text_color  # type: ignore[assignment]
        self.shape = self.convert_enum(shape, AvatarShape)
        self.size = self.convert_enum(size, ComponentSize) if isinstance(size, str) else size
        self.font_size = font_size

    @property
    def effective_color(self) -> Color:
        """最终生效的背景色（用户值优先于组件 token ``bg``）。"""
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens("Avatar", self._resolve_size_tier())["bg"])

    @property
    def effective_text_color(self) -> Color:
        """最终生效的文字色（用户值优先于组件 token ``text``）。"""
        if self.text_color is not None:
            return self.text_color
        return cast(Color, resolve_component_tokens("Avatar", self._resolve_size_tier())["text"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值 > 自定义像素尺寸按比例缩放 > size 档位默认）。

        antd：``textFontSize = textFontSizeSM = textFontSizeLG = fontSize(14)``，
        三档统一 14（不随头像尺寸变化）。F-DA-25 的按比例缩放只用于显式
        ``size=<像素>`` 场景（头像远比档位大 / 小时文字才需要跟着放大缩小），
        并夹在主题 ``font_size_xs`` ~ ``font_size_xxl`` 之间。
        """
        if self.font_size is not None:
            return self.font_size
        theme = theme_manager.current_theme
        size = self.effective_avatar_size
        if isinstance(self._size, (int, float)):
            medium_size = max(1, avatar_metrics(ComponentSize.MEDIUM)["size"])
            scaled = int(round(size * theme.font_size_base / medium_size))
            return max(theme.font_size_xs, min(theme.font_size_xxl, scaled))
        return int(avatar_metrics(self._resolve_size_tier())["font_size"])

    def _src_usable(self) -> bool:
        """src 是否可用于绘制（无 src / 路径不存在 / 字节内容不是已知图片 → False）。

        这里在渲染前做一次廉价校验并把结果按 src 值缓存；绘制期解码失败会由
        ``draw_image`` 的 ``ImageDrawResult`` 回传，并回写为 False（落占位）：
        - 字节流：检查魔数前缀；
        - 文件路径：已知图片扩展名时同时检查文件头（错路径 / 空文件 / 文本改后缀
          都会落到占位图形）；未知扩展名只要求文件存在，交给渲染器判断；
        - data URI / http(s) URL：交给渲染器加载，不做本地校验。

        超出以上判定的损坏文件在首次绘制失败后落占位，不再逐帧重试。
        """
        src = self.src
        if src is None:
            return False
        if self._src_check_key is src or self._src_check_key == src:
            return self._src_check_ok
        usable = True
        if isinstance(src, bytes):
            usable = any(src.startswith(prefix) for prefix in _IMAGE_MAGIC_PREFIXES)
        elif not src.startswith(_NON_FILE_PREFIXES):
            suffix = os.path.splitext(src)[1].lower()
            try:
                if suffix in _HEADER_CHECKED_SUFFIXES:
                    with open(src, "rb") as handle:
                        header = handle.read(_IMAGE_HEADER_BYTES)
                    usable = _looks_like_image_header(header, suffix)
                else:
                    usable = os.path.isfile(src)
            except OSError:
                usable = False
        self._src_check_key = src
        self._src_check_ok = usable
        return usable

    @property
    def size(self) -> Optional[Union[int, ComponentSize]]:
        """头像尺寸：int 像素值，或 ComponentSize 档位（None = DEFAULT 档）。"""
        return self._size

    @size.setter
    def size(self, value: Optional[Union[int, ComponentSize, str]]):
        if value is None:
            new_size: Optional[Union[int, ComponentSize]] = None
        elif isinstance(value, (int, float)):
            new_size = int(value)
        else:
            new_size = self.convert_enum(value, ComponentSize)
        if self._size == new_size:
            return
        self._size = new_size
        self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        s = self.effective_avatar_size
        return (s, s)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        s = self.effective_avatar_size
        self.width = max(constraints.min_width, min(s, constraints.max_width))
        self.height = max(constraints.min_height, min(s, constraints.max_height))
        return (self.width, self.height)

    def _draw_avatar_image(self, context: IGraphicsContext, size: float) -> Optional[ImageDrawResult]:
        """绘制 src 图像并返回渲染器结果（圆形先按头像圆裁剪）。"""
        img_rect = Rect(0, 0, size, size)
        if self.shape is AvatarShape.CIRCLE:
            context.save_clip()
            try:
                path = context.create_path()
                # 局部坐标：圆心即 (size/2, size/2)
                cx = size / 2
                cy = size / 2
                r = size / 2
                path.move_to(cx + r, cy)
                path.arc_to(Rect(cx - r, cy - r, 2 * r, 2 * r), 0, 360)
                path.close()
                context.clip_path(path)
                return context.draw_image(self.src, img_rect)
            finally:
                context.restore_clip()
        return context.draw_image(self.src, img_rect)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Avatar", self._resolve_size_tier())
        s = min(self.width, self.height)
        radius = (
            s / 2
            if self.shape is AvatarShape.CIRCLE
            else float(tokens["border_radius"])
        )

        if self._src_usable():
            result = self._draw_avatar_image(context, s)
            if result is None or result.ok:
                return
            # 解码失败：回写缓存并落占位，本帧直接回退，避免下一帧再试
            self._src_check_key = self.src
            self._src_check_ok = False
            logger.debug("[Avatar] 图片解码失败（%s），回退占位图形", result.reason)

        # 无 src / 图片加载失败：主题色底 + 占位图形（首字母或人形），不留空白（F-DA-25）
        avatar_rect = Rect(0, 0, s, s)
        context.draw_rectangle(
            avatar_rect,
            fill_color=self.effective_color,
            border_color=None,
            radius=radius,
        )

        if self.text:
            display_char = self.text[0]
            font_size = self.effective_font_size
            font = Font(size=font_size, weight=int(tokens["text_weight"]))
            text_color = self.effective_text_color

            tw, th = (
                context.measure_text(display_char, font)
                if hasattr(context, "measure_text")
                else (font_size * 0.6, font_size)
            )
            # 局部坐标：文字居中于 (s/2, s/2)
            text_rect = Rect((s - tw) / 2, (s - th) / 2, tw, th)
            context.draw_text(display_char, text_rect, font, text_color)
        else:
            self._render_placeholder_graphic(context, s, tokens)

    def _render_placeholder_graphic(
        self, context: IGraphicsContext, s: float, tokens: Optional[Mapping[str, Any]] = None
    ) -> None:
        """绘制人形占位图形（纯矢量、颜色取主题文字色，跨平台一致）。"""
        tint = self.effective_text_color
        token_map = tokens or resolve_component_tokens("Avatar", self._resolve_size_tier())
        token_icon = int(token_map["icon_font_size"])
        head_size = float(token_icon) if token_icon > 0 else s * 0.30
        context.draw_ellipse(
            Rect((s - head_size) / 2, s * 0.16, head_size, head_size),
            fill_color=tint,
        )
        shoulder_w = s * 0.56
        shoulder_h = s * 0.30
        context.draw_rectangle(
            Rect((s - shoulder_w) / 2, s * 0.56, shoulder_w, shoulder_h),
            fill_color=tint,
            border_color=None,
            radius=shoulder_w / 2,
        )
