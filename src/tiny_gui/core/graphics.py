"""
图形基础类型 - 平台无关的纯值类型

定义框架统一的图形资源类型：Rect、Color、Font。
这些类型只描述"是什么"，不涉及"怎么画"，因此位于核心层，
供 theme、platform、ui 等所有上层模块共享使用。

依赖方向：
    core/graphics.py  ← 最底层，无外部依赖
        ↑
    theme/  platform/  ui/  ← 上层模块从此处导入值类型

历史：本模块从 platform/rendering.py 拆分而来，以消除核心层
（如 core/animation.py 的 ColorTween）对 platform 层的反向依赖。
platform/rendering.py 通过 TYPE_CHECKING 守卫引用这些类型（仅用于类型注解），
运行时不再暴露值类型，杜绝从 platform 层导入值类型。
"""

import math
from functools import lru_cache
from typing import Any, List, Optional, Tuple, Union, final

# ==================== Color 字符串解析缓存 ====================
# 缓存颜色字符串 → Color 的映射，避免每帧重复解析相同的主题色。
# Color 是不可变值对象（lighten/darken/with_alpha 都返回新实例），缓存共享安全。
# 使用 lru_cache(maxsize=512) 自动 LRU 淘汰，防止用户按数据动态生成颜色字符串
# （如 f"#{r:02x}{g:02x}{b:02x}"）导致缓存单调增长。与 text_utils 的缓存策略一致。


@final
class Rect:
    """矩形区域（支持浮点数，不可变）

    注意：组件计算时可能产生浮点数坐标，
    具体实现层负责转换为平台所需的整数类型。
    """

    __final__ = True

    __slots__ = ("x", "y", "width", "height", "_right", "_bottom")

    x: float
    y: float
    width: float
    height: float
    _right: float
    _bottom: float

    def __init__(self, x: float, y: float, width: float, height: float):
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "_right", x + width)
        object.__setattr__(self, "_bottom", y + height)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __eq__(self, other):
        if not isinstance(other, Rect):
            return NotImplemented
        return self.x == other.x and self.y == other.y and self.width == other.width and self.height == other.height

    @property
    def left(self) -> float:
        return self.x

    @property
    def top(self) -> float:
        return self.y

    @property
    def right(self) -> float:
        return self._right

    @property
    def bottom(self) -> float:
        return self._bottom


@final
class Color:
    """颜色

    框架颜色 API 的唯一权威定义。承担所有颜色解析与转换职责：
    主题 token（theme_manager.current_theme.X）已是 Color 实例，无需转换。

    支持的构造方式：
      - 数值：Color(r, g, b) / Color(r, g, b, a) / Color(r=..., g=..., b=..., a=...)
      - 文本（单参数，等价于 Color.from_hex）：
          '#RGB'           （缩写，如 '#fff' → '#ffffff'）
          '#RRGGBB'        （标准十六进制，如 '#409EFF'）
          '#RRGGBBAA'      （含 alpha，如 '#409EFF80'）
          'rgb(r,g,b)'     （CSS rgb 函数）
          'rgba(r,g,b,a)'  （CSS rgba 函数，a 为 0-255 或 0.0-1.0）
      - 元组/列表（单参数）：Color((r, g, b)) / Color((r, g, b, a))
      - Color 实例（单参数）：Color(other) 复制各通道
    """

    __final__ = True

    __slots__ = ("r", "g", "b", "a", "_rgb")

    r: Union[int, float]
    g: Union[int, float]
    b: Union[int, float]
    a: Union[int, float]
    _rgb: Tuple[int, int, int]

    def __init__(
        self,
        r: Union[int, float, str, Tuple[Any, ...], List[Any], "Color", None] = None,
        g: Optional[Union[int, float]] = None,
        b: Optional[Union[int, float]] = None,
        a: Union[int, float] = 255,
    ):
        if g is None and b is None:
            # 单参数形式：文本 / 元组 / Color 实例
            parsed = _coerce_color(r)
            red, green, blue, alpha = parsed.r, parsed.g, parsed.b, parsed.a
        elif isinstance(r, (int, float)) and g is not None and b is not None:
            red, green, blue, alpha = r, g, b, a  # 0-255 / alpha 0-255
        else:
            raise ValueError(f"Unsupported color arguments: {r!r}, {g!r}, {b!r}")
        object.__setattr__(self, "r", red)
        object.__setattr__(self, "g", green)
        object.__setattr__(self, "b", blue)
        object.__setattr__(self, "a", alpha)
        object.__setattr__(self, "_rgb", (int(red), int(green), int(blue)))

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __eq__(self, other):
        if not isinstance(other, Color):
            return NotImplemented
        return self.r == other.r and self.g == other.g and self.b == other.b and self.a == other.a

    def __hash__(self):
        return hash((self.r, self.g, self.b, self.a))

    def __repr__(self):
        return f"Color(r={self.r}, g={self.g}, b={self.b}, a={self.a})"

    @classmethod
    def from_rgb(cls, r: int, g: int, b: int) -> "Color":
        return cls(r, g, b, 255)

    @classmethod
    def from_rgba(cls, r: int, g: int, b: int, a: int = 255) -> "Color":
        return cls(r, g, b, a)

    @classmethod
    def from_hex(cls, hex: Union[str, "Color", Tuple[Any, ...], List[Any]]) -> "Color":
        """从字符串解析颜色。

        支持 '#RGB'/'#RRGGBB'/'#RRGGBBAA' 十六进制，以及 'rgb()'/'rgba()' CSS 函数。
        也接受 Color（原样返回）和 3/4 元组。等价于单参数构造 Color(hex)。

        字符串输入的结果会被缓存：相同 hex 字符串返回同一个 Color 实例，
        避免每帧重复解析相同的主题色。Color 是不可变值对象，缓存共享安全。
        """
        if isinstance(hex, Color):
            return hex
        if isinstance(hex, (str, tuple, list)):
            return _coerce_color(hex)
        # 拒绝 int/float 等非字符串输入，避免把任意数字静默转成颜色（掩盖调用方错误）。
        raise ValueError(f"Unsupported color format: {hex!r}")

    @classmethod
    def from_tuple(cls, rgb: Tuple[int, int, int]) -> "Color":
        return cls(rgb[0], rgb[1], rgb[2], 255)

    def to_rgb(self) -> Tuple[int, int, int]:
        """返回 RGB 元组（不含 alpha）。构造期已缓存。"""
        return self._rgb

    def to_hex(self) -> str:
        """返回 '#RRGGBB' 十六进制字符串（忽略 alpha）。"""
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

    def with_alpha(self, a: Union[int, float]) -> "Color":
        """返回一个修改了 alpha 的新 Color（不可变风格）。

        Args:
            a: 透明度。int (0-255) 或 float (0.0-1.0)。
        """
        if isinstance(a, float):
            a = int(round(a * 255))
        return Color(self.r, self.g, self.b, a)

    def mix(self, other: "Color", weight: float = 0.5) -> "Color":
        """两色混合。

        Args:
            other: 目标颜色。
            weight: other 的比例 (0.0-1.0)。0.0 = 全 self，1.0 = 全 other。

        Returns:
            混合后的新 Color。
        """
        r = int(round(self.r * (1 - weight) + other.r * weight))
        g = int(round(self.g * (1 - weight) + other.g * weight))
        b = int(round(self.b * (1 - weight) + other.b * weight))
        a = int(round(self.a * (1 - weight) + other.a * weight))
        return Color(
            max(0, min(255, r)),
            max(0, min(255, g)),
            max(0, min(255, b)),
            max(0, min(255, a)),
        )

    @classmethod
    def lerp(cls, begin: "Color", end: "Color", t: float) -> "Color":
        """两色按进度 ``t`` 插值（样式过渡 / 补间的唯一权威算法）。

        **在预乘 alpha 空间插值**，与 CSS Color 4、Blink 与 egui 的口径一致：
        颜色分量按 ``分量 × alpha`` 加权，插值后再除以插值后的 alpha 还原。
        这是 antd（以及一切依靠 CSS transition 的 Web UI）在浏览器里的真实
        观感，因为浏览器合成器就是这么算的。

        **为什么不能逐分量插值**：当一端不透明、另一端半透明时，直通插值会
        产生比两端都暗的中间色。浅色主题下 Select 选项行就是从
        ``(255,255,255,a=255)`` 过渡到 hover 底 ``(0,0,0,a=10)``（4% 黑）：
        直通插值在 t=0.5 得到 ``(127,127,127,a=132)``，合成到白面板是
        ``189``，而两端分别是 ``255`` 与 ``245``——鼠标跨过两行边界时旧行
        淡出、新行淡入，两行同时经过这个深谷，肉眼就是"闪了一下深色"。

        预乘插值有一个重要的恒等式：其结果合成到**任意**统一背景后，恰好等于
        「把两端各自合成到该背景，再线性插值」。也就是说它不可能产生任何
        过渡色（数学上保证单调），这正是它不会闪的直接原因。

        两端都不透明时（绝大多数状态色过渡）本实现与逐分量插值**逐位相同**。

        Args:
            begin: 起始色。
            end: 目标色。
            t: 进度，会被钳制到 ``[0, 1]``；``0`` 精确返回 ``begin``，
                ``1`` 精确返回 ``end``。

        Returns:
            插值后的新 ``Color``（不可变，不修改入参）。
        """
        ratio = max(0.0, min(1.0, float(t)))
        # 端点直接返回：单侧 alpha=0 时端点处插值后的 alpha 也是 0，
        # 预乘还原的 premultiplied / alpha 会触发 ZeroDivisionError
        if ratio <= 0.0:
            return begin
        if ratio >= 1.0:
            return end
        begin_alpha = float(begin.a)
        end_alpha = float(end.a)
        alpha = begin_alpha + (end_alpha - begin_alpha) * ratio
        if begin_alpha <= 0.0 and end_alpha <= 0.0:
            return cls(0, 0, 0, 0)

        def channel(start: float, stop: float) -> int:
            premultiplied = start * begin_alpha + (stop * end_alpha - start * begin_alpha) * ratio
            return int(max(0.0, min(255.0, premultiplied / alpha)))

        return cls(
            channel(begin.r, end.r),
            channel(begin.g, end.g),
            channel(begin.b, end.b),
            int(alpha),
        )

    def to_hsv(self) -> "Tuple[float, float, float]":
        """转换为 HSV 色彩空间。

        Returns:
            (hue, saturation, value) — hue: 0-360, saturation: 0-1, value: 0-1
        """
        r, g, b = self.r / 255.0, self.g / 255.0, self.b / 255.0
        max_c = max(r, g, b)
        min_c = min(r, g, b)
        diff = max_c - min_c

        # Hue
        if diff == 0:
            h = 0.0
        elif max_c == r:
            h = (60 * ((g - b) / diff) + 360) % 360
        elif max_c == g:
            h = (60 * ((b - r) / diff) + 120) % 360
        else:
            h = (60 * ((r - g) / diff) + 240) % 360

        # Saturation
        s = 0.0 if max_c == 0 else diff / max_c

        # Value
        v = max_c

        return (h, s, v)

    @classmethod
    def from_hsv(cls, h: float, s: float, v: float, a: Union[int, float] = 255) -> "Color":
        """从 HSV 色彩空间创建颜色。

        Args:
            h: 色相 (0-360)
            s: 饱和度 (0-1)
            v: 明度 (0-1)
            a: 透明度 (0-255)

        Returns:
            Color 实例
        """
        h = h % 360
        s = max(0.0, min(1.0, s))
        v = max(0.0, min(1.0, v))

        c = v * s
        x = c * (1 - abs((h / 60) % 2 - 1))
        m = v - c

        if h < 60:
            r1, g1, b1 = c, x, 0.0
        elif h < 120:
            r1, g1, b1 = x, c, 0.0
        elif h < 180:
            r1, g1, b1 = 0.0, c, x
        elif h < 240:
            r1, g1, b1 = 0.0, x, c
        elif h < 300:
            r1, g1, b1 = x, 0.0, c
        else:
            r1, g1, b1 = c, 0.0, x

        return cls(
            max(0, min(255, int(math.floor((r1 + m) * 255 + 0.5)))),
            max(0, min(255, int(math.floor((g1 + m) * 255 + 0.5)))),
            max(0, min(255, int(math.floor((b1 + m) * 255 + 0.5)))),
            a,
        )

    def lighten(self, factor: float) -> "Color":
        """返回变亮版本（factor > 1）。各通道乘以 factor，clamp 到 255。"""
        return Color(
            min(int(self.r * factor), 255),
            min(int(self.g * factor), 255),
            min(int(self.b * factor), 255),
            self.a,
        )

    def darken(self, factor: float) -> "Color":
        """返回变暗版本（0 < factor < 1）。各通道乘以 factor。"""
        return Color(
            int(self.r * factor),
            int(self.g * factor),
            int(self.b * factor),
            self.a,
        )


def _coerce_color(value: Union[int, float, str, "Color", Tuple[Any, ...], List[Any], None]) -> "Color":
    """将单参数颜色输入归一化为 Color 实例。

    支持 Color 实例（原样返回）、3/4 元组或列表、颜色文本
    （'#RGB'/'#RRGGBB'/'#RRGGBBAA'/'rgb()'/'rgba()'，解析结果走 LRU 缓存）。
    其他输入（含单个 int/float）抛 ValueError，避免把任意数字静默转成颜色。
    """
    if isinstance(value, Color):
        return value
    if isinstance(value, (tuple, list)):
        if len(value) == 3:
            return Color(int(value[0]), int(value[1]), int(value[2]), 255)
        if len(value) == 4:
            return Color(int(value[0]), int(value[1]), int(value[2]), int(value[3]))
        raise ValueError(f"Unsupported color tuple length: {value}")
    if isinstance(value, str):
        return _parse_color_string(value)
    raise ValueError(f"Unsupported color format: {value!r}")


@lru_cache(maxsize=512)
def _parse_color_string(raw: str) -> "Color":
    """解析颜色字符串为 Color（LRU 缓存，最多 512 项）。

    支持 '#RGB'/'#RRGGBB'/'#RRGGBBAA' 十六进制，以及 'rgb()'/'rgba()' CSS 函数。
    由 Color 单参数构造 / Color.from_hex 在剔除 Color/元组/非字符串输入后调用，
    因此这里只处理字符串。
    """
    s = raw.strip()
    low = s.lower()

    def _parse_alpha(p: str) -> int:
        """解析 rgba 的 alpha 通道：int 直接返回；float（0.0-1.0）按比例转 0-255。"""
        f = float(p)
        if f <= 1.0 and "." in p:
            return int(round(f * 255))
        return int(f)

    if low.startswith("rgb(") and s.endswith(")"):
        inner = s[4:-1]
        parts = [p.strip() for p in inner.split(",")]
        if len(parts) == 3:
            return Color(int(parts[0]), int(parts[1]), int(parts[2]), 255)
        if len(parts) == 4:
            return Color(int(parts[0]), int(parts[1]), int(parts[2]), _parse_alpha(parts[3]))
        raise ValueError(f"Invalid rgb() color: {raw}")
    if low.startswith("rgba(") and s.endswith(")"):
        inner = s[5:-1]
        parts = [p.strip() for p in inner.split(",")]
        if len(parts) != 4:
            raise ValueError(f"Invalid rgba() color: {raw}")
        return Color(int(parts[0]), int(parts[1]), int(parts[2]), _parse_alpha(parts[3]))

    # 十六进制：可选 '#' 前缀，支持 3/6/8 位
    h = s.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 6:
        return Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)
    if len(h) == 8:
        return Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
    raise ValueError(f"Unsupported color format: {raw}")


def clear_color_cache() -> None:
    """清空 Color.from_hex 的字符串解析缓存。

    主要供测试使用：测试中可能修改了主题颜色值（如注册新主题），
    调用此函数可确保后续 from_hex 调用重新解析。
    """
    _parse_color_string.cache_clear()


# 默认字体回退链：中文字体 → Emoji 字体 → 符号字体 → 通用字体
DEFAULT_FALLBACK_FAMILIES = (
    "Microsoft YaHei",
    "Segoe UI Emoji",
    "Segoe UI Symbol",
    "Arial",
)


# 新建 Font 的默认字体族：由主题层在激活主题时通过
# ``set_default_font_family`` 写入（core 不反向依赖 theme）。
_default_font_family: str = "Microsoft YaHei"


def set_default_font_family(family: str) -> None:
    """设置新建 Font 的默认字体族（空值回退 Microsoft YaHei）。

    主题层在激活主题时调用；组件按 render/layout 动态构造 Font，主题切换后
    自动使用新族。显式传入 ``family`` 的 Font 不受影响。
    """
    global _default_font_family
    _default_font_family = (family or "").strip() or "Microsoft YaHei"


@final
class Font:
    """字体"""

    __final__ = True

    __slots__ = (
        "family",
        "size",
        "weight",
        "italic",
        "underline",
        "strikeout",
        "tabular",
        "fallback_families",
    )

    family: str
    size: int
    weight: int
    italic: bool
    underline: bool
    strikeout: bool
    #: 等宽数字（tabular-nums）：数字纵向对比时位宽不跳动
    tabular: bool
    fallback_families: tuple

    def __init__(
        self,
        family: Optional[str] = None,
        size: int = 14,
        weight: int = 400,
        italic: bool = False,
        underline: bool = False,
        strikeout: bool = False,
        tabular: bool = False,
        fallback_families: tuple = (),
    ):
        # None/空串 = 使用活动主题的默认字体族（由 theme 层在激活主题时写入）
        object.__setattr__(self, "family", family if family else _default_font_family)
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "weight", weight)  # 400=normal, 700=bold
        object.__setattr__(self, "italic", italic)
        object.__setattr__(self, "underline", underline)
        object.__setattr__(self, "strikeout", strikeout)
        object.__setattr__(self, "tabular", bool(tabular))
        object.__setattr__(self, "fallback_families", fallback_families)  # 字体回退链，为空时使用默认回退链

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")

    def __eq__(self, other):
        if not isinstance(other, Font):
            return NotImplemented
        return (
            self.family == other.family
            and self.size == other.size
            and self.weight == other.weight
            and self.italic == other.italic
            and self.underline == other.underline
            and self.strikeout == other.strikeout
            and self.tabular == other.tabular
            and self.fallback_families == other.fallback_families
        )

    def __hash__(self):
        return hash(
            (
                self.family,
                self.size,
                self.weight,
                self.italic,
                self.underline,
                self.strikeout,
                self.tabular,
                self.fallback_families,
            )
        )


__all__ = ["Rect", "Color", "Font", "DEFAULT_FALLBACK_FAMILIES"]
