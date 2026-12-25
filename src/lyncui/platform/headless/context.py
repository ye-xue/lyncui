"""HeadlessGraphicsContext + HeadlessPath

完整实现 ``IGraphicsContext`` 抽象接口的纯 Python 桩，用于在无需平台图形后端
（Direct2D / Cairo / 等）的环境下驱动 UI 渲染并断言绘制输出。

设计要点：
- **可记录**：所有绘制/状态/裁剪调用以 ``{"method": name, **kwargs}`` 形式追加到
  ``self.calls``，测试可通过 ``texts()`` / ``rects()`` / ``method_count()`` 等查询辅助
  断言渲染结果。
- **确定性文本测量**：不依赖系统字体，使用与已有 ``tests/ui/display/_spy_context.py``
  一致的公式（CJK 字符 2 倍宽，ASCII 1 倍宽），保证测试跨平台可重现。
- **不绘制**：所有 draw_* 仅记录，不产生任何像素输出。变换/裁剪方法记录但保持简单
  （不真正改变后续绘制坐标），这对断言渲染调用次数/参数已足够。
- **离屏缓存**：``create_bitmap_cache`` / ``draw_bitmap_cache`` 返回 ``False``，组件自动
  回退到直接渲染——与基类默认行为一致。
"""

from typing import Any, Dict, List, Optional, Tuple

from ..rendering import IGraphicsContext, ImageDrawResult, Path


def clamp_rect_radius(width: float, height: float, radius: float) -> float:
    """把圆角矩形半径钳制到短边的一半（``min(width, height) / 2``）。

    半径超过短边一半时圆角会在短边方向翻转 / 自交（小尺寸组件配大圆角）。
    合法半径（``0 < radius <= limit``）与直角（``radius <= 0``）原样返回，
    视觉零变化；退化的零 / 负尺寸矩形钳到 0。

    与 ``platform/windows/d2d_path.py`` 的同名实现保持同一口径
    （两后端各自维护，接口层不引入几何默认值）。
    """
    if radius <= 0:
        return radius
    limit = min(width, height) / 2.0
    if limit <= 0:
        return 0.0
    return min(radius, limit)


class HeadlessPath(Path):
    """``Path`` 的桩实现：记录所有路径操作，便于断言路径构建。

    不实际构建任何几何数据——大多数测试只需验证路径被创建和被 ``draw_path`` 引用。
    """

    def __init__(self):
        self.ops: List[Dict[str, Any]] = []
        self._closed = False

    def move_to(self, x: float, y: float):
        self.ops.append({"op": "move_to", "x": x, "y": y})

    def line_to(self, x: float, y: float):
        self.ops.append({"op": "line_to", "x": x, "y": y})

    def arc_to(self, rect, start_angle: float, sweep_angle: float):
        self.ops.append({"op": "arc_to", "rect": rect, "start_angle": start_angle, "sweep_angle": sweep_angle})

    def bezier_to(
        self, control1_x: float, control1_y: float, control2_x: float, control2_y: float, end_x: float, end_y: float
    ):
        self.ops.append(
            {
                "op": "bezier_to",
                "c1": (control1_x, control1_y),
                "c2": (control2_x, control2_y),
                "end": (end_x, end_y),
            }
        )

    def add_rect(self, rect, radius: float = 0.0):
        # 与 D2D 后端同口径：超界圆角钳到短边一半后再记录
        radius = clamp_rect_radius(rect.width, rect.height, radius)
        self.ops.append({"op": "add_rect", "rect": rect, "radius": radius})

    def add_ellipse(self, rect):
        self.ops.append({"op": "add_ellipse", "rect": rect})

    def add_polygon(self, points: list):
        self.ops.append({"op": "add_polygon", "points": list(points)})

    def close(self):
        self._closed = True
        self.ops.append({"op": "close"})

    def dispose(self):
        self.ops.clear()


class HeadlessGraphicsContext(IGraphicsContext):
    """``IGraphicsContext`` 的纯 Python 桩实现。

    所有绘制/状态操作记录到 ``self.calls``，文本测量采用确定性公式。
    适用于：
    - 端到端 UI 渲染测试（断言组件渲染输出）
    - 布局测试（测量文本不依赖系统字体）
    - 跨平台 CI（无 Direct2D / 无显示器）

    用法::

        ctx = HeadlessGraphicsContext()
        ctx.draw_rectangle(Rect(0, 0, 100, 50), fill_color=Color.from_hex("#ff0000"))
        assert ctx.method_count("draw_rectangle") == 1
        assert ctx.rects()[0].width == 100
    """

    def __init__(self, dpi_scale: float = 1.0):
        # 所有绘制/状态调用的记录列表
        self.calls: List[Dict[str, Any]] = []
        # 状态栈（save/restore）—— 记录栈深度，便于断言成对调用
        self._state_stack: List[Dict[str, Any]] = []
        # 裁剪栈（save_clip/restore_clip）
        self._clip_stack: List[Tuple[float, float, float, float]] = []
        # 当前透明度（set_opacity 写入，影响记录但不影响实际绘制）
        self._opacity: float = 1.0
        self._disposed = False
        # 逻辑像素 → 物理像素的缩放比（由 HeadlessRenderer 传播；记录调用保持逻辑坐标）
        self._dpi_scale: float = float(dpi_scale)

    # ==================== 内部记录辅助 ====================

    def _record(self, method: str, **kwargs):
        """记录一次调用到 ``self.calls``。"""
        self.calls.append({"method": method, **kwargs})

    # ==================== IGraphicsContext 抽象方法实现 ====================

    def clear(self, color):
        self._record("clear", color=color)

    def draw_rectangle(
        self,
        rect,
        fill_color=None,
        border_color=None,
        border_width: float = 1.0,
        radius: float = 0.0,
        dash: bool = False,
    ):
        self._record(
            "draw_rectangle",
            rect=rect,
            fill=fill_color,
            border=border_color,
            border_width=border_width,
            radius=radius,
            dash=dash,
        )

    def draw_text(self, text: str, rect, font, color):
        self._record("draw_text", text=str(text), rect=rect, font=font, color=color)

    def measure_text(self, text: str, font) -> Tuple[float, float]:
        """确定性文本测量（不依赖系统字体）。

        公式与 ``tests/ui/display/_spy_context.py`` 保持一致：
        - CJK 字符（ord > 127）2 倍宽，ASCII 1 倍宽
        - 字符宽度 = (font.size // 2)
        - 文本高度 = font.size

        返回浮点数，与 ``IGraphicsContext.measure_text`` 的类型约定一致。
        """
        size = font.size if hasattr(font, "size") else 14
        if not text:
            return (0.0, float(size))
        unit = max(size // 2, 1)
        w = sum(2 if ord(ch) > 127 else 1 for ch in str(text))
        return (float(w * unit), float(size))

    def measure_text_cumulative(self, text: str, font) -> list:
        size = font.size if hasattr(font, "size") else 14
        if not text:
            return [0.0]
        unit = max(size // 2, 1)
        result = [0.0]
        for ch in str(text):
            w = 2 if ord(ch) > 127 else 1
            result.append(result[-1] + float(w * unit))
        return result

    def draw_ellipse(self, rect, fill_color, border_color=None):
        self._record("draw_ellipse", rect=rect, fill=fill_color, border=border_color)

    def draw_arc(self, rect, start_angle: float, sweep_angle: float, color, width: float = 1.0):
        self._record(
            "draw_arc",
            rect=rect,
            start_angle=start_angle,
            sweep_angle=sweep_angle,
            color=color,
            width=width,
        )

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color, width: float = 1.0):
        self._record("draw_line", x1=x1, y1=y1, x2=x2, y2=y2, color=color, width=width)

    def save(self):
        self._state_stack.append({"opacity": self._opacity})
        self._record("save")

    def restore(self):
        if self._state_stack:
            state = self._state_stack.pop()
            self._opacity = state["opacity"]
        self._record("restore")

    def save_clip(self):
        self._record("save_clip")

    def clip_rect(self, x: float, y: float, width: float, height: float):
        self._clip_stack.append((x, y, width, height))
        self._record("clip_rect", x=x, y=y, w=width, h=height)

    def restore_clip(self):
        if self._clip_stack:
            self._clip_stack.pop()
        self._record("restore_clip")

    def draw_polygon(self, points, fill_color=None, border_color=None, border_width: float = 1.0):
        self._record(
            "draw_polygon",
            points=list(points),
            fill=fill_color,
            border=border_color,
            border_width=border_width,
        )

    def draw_bezier(
        self,
        start: Tuple[float, float],
        control1: Tuple[float, float],
        control2: Tuple[float, float],
        end: Tuple[float, float],
        color,
        width: float = 1.0,
    ):
        self._record(
            "draw_bezier",
            start=start,
            control1=control1,
            control2=control2,
            end=end,
            color=color,
            width=width,
        )

    def draw_image(self, image_data, rect, opacity: float = 1.0) -> ImageDrawResult:
        self._record("draw_image", image=image_data, rect=rect, opacity=opacity)
        return ImageDrawResult(True)

    def draw_gradient_rect(
        self,
        rect,
        start_color=None,
        end_color=None,
        horizontal: bool = True,
        radius: float = 0.0,
        colors=None,
        angle: Optional[float] = None,
    ):
        self._record(
            "draw_gradient_rect",
            rect=rect,
            start_color=start_color,
            end_color=end_color,
            horizontal=horizontal,
            radius=radius,
            colors=colors,
            angle=angle,
        )

    def draw_radial_gradient(
        self,
        rect,
        center_color,
        outer_color,
        center_x_ratio: float = 0.5,
        center_y_ratio: float = 0.5,
    ):
        self._record(
            "draw_radial_gradient",
            rect=rect,
            center_color=center_color,
            outer_color=outer_color,
            center_x_ratio=center_x_ratio,
            center_y_ratio=center_y_ratio,
        )

    def set_opacity(self, opacity: float):
        self._opacity = opacity
        self._record("set_opacity", opacity=opacity)

    def rotate(self, angle: float, center_x: float = 0.0, center_y: float = 0.0):
        self._record("rotate", angle=angle, center_x=center_x, center_y=center_y)

    def translate(self, dx: float, dy: float):
        self._record("translate", dx=dx, dy=dy)

    def scale(self, sx: float, sy: float):
        self._record("scale", sx=sx, sy=sy)

    def set_transform(self, a: float, b: float, c: float, d: float, e: float, f: float):
        self._record("set_transform", a=a, b=b, c=c, d=d, e=e, f=f)

    def draw_blurred_rect(self, rect, blur_radius: float, color):
        self._record("draw_blurred_rect", rect=rect, blur_radius=blur_radius, color=color)

    def draw_glow_effect(
        self, center_x: float, center_y: float, radius: float, glow_color, intensity: float = 1.0
    ):
        self._record(
            "draw_glow_effect",
            center_x=center_x,
            center_y=center_y,
            radius=radius,
            glow_color=glow_color,
            intensity=intensity,
        )

    def draw_shadow(
        self, rect, shadow_color, offset_x: float = 2.0, offset_y: float = 2.0, blur_radius: float = 4.0
    ):
        self._record(
            "draw_shadow",
            rect=rect,
            shadow_color=shadow_color,
            offset_x=offset_x,
            offset_y=offset_y,
            blur_radius=blur_radius,
        )

    def create_path(self) -> HeadlessPath:
        path = HeadlessPath()
        # 不直接记录 create_path，但保留路径对象引用以便 draw_path 关联
        self._record("create_path", path=path)
        return path

    def draw_path(
        self,
        path,
        fill_color=None,
        border_color=None,
        border_width: float = 1.0,
        linecap="round",
        linejoin="round",
    ):
        if not isinstance(path, HeadlessPath):
            raise TypeError(f"draw_path expects a Path created by this backend's create_path(), got {type(path).__name__}")
        self._record(
            "draw_path",
            path=path,
            fill=fill_color,
            border=border_color,
            border_width=border_width,
            linecap=linecap,
            linejoin=linejoin,
        )

    def clip_path(self, path):
        if not isinstance(path, HeadlessPath):
            raise TypeError(f"clip_path expects a Path created by this backend's create_path(), got {type(path).__name__}")
        self._record("clip_path", path=path)

    def dispose(self):
        # 清空栈，但保留 calls 记录（便于测试在 end_paint 后断言）
        self._state_stack.clear()
        self._clip_stack.clear()
        self._disposed = True

    # ==================== 查询辅助（供测试断言使用） ====================

    def reset(self):
        """清空所有记录。

        通常在 ``pump_frame`` 之前调用，使新帧的断言从干净状态开始。
        """
        self.calls.clear()
        self._state_stack.clear()
        self._clip_stack.clear()
        self._opacity = 1.0
        self._disposed = False

    def method_count(self, method: str) -> int:
        """指定方法的调用次数。"""
        return sum(1 for c in self.calls if c["method"] == method)

    def find_calls(self, method: str) -> List[Dict[str, Any]]:
        """返回指定方法的所有调用记录。"""
        return [c for c in self.calls if c["method"] == method]

    def find(self, predicate) -> Optional[Dict[str, Any]]:
        """返回首个满足谓词的调用记录，无则返回 None。"""
        for c in self.calls:
            try:
                if predicate(c):
                    return c
            except Exception:
                continue
        return None

    def texts(self) -> List[str]:
        """所有 ``draw_text`` 调用的文本列表（按调用顺序）。"""
        return [c["text"] for c in self.calls if c["method"] == "draw_text"]

    def rects(self) -> List:
        """所有 ``draw_rectangle`` 调用的 rect 列表（按调用顺序）。"""
        return [c["rect"] for c in self.calls if c["method"] == "draw_rectangle"]

    def lines(self) -> List[Tuple[float, float, float, float]]:
        """所有 ``draw_line`` 调用的坐标元组列表。"""
        return [(c["x1"], c["y1"], c["x2"], c["y2"]) for c in self.calls if c["method"] == "draw_line"]

    @property
    def opacity(self) -> float:
        """当前透明度（由 set_opacity 设置）。"""
        return self._opacity

    @property
    def clip_stack_depth(self) -> int:
        """当前裁剪栈深度。"""
        return len(self._clip_stack)

    @property
    def state_stack_depth(self) -> int:
        """当前状态栈深度。"""
        return len(self._state_stack)

    @property
    def disposed(self) -> bool:
        """是否已调用 dispose()。"""
        return self._disposed

    @property
    def dpi_scale(self) -> float:
        """当前 DPI 缩放比（逻辑像素 → 物理像素）。"""
        return self._dpi_scale

    def set_dpi_scale(self, scale: float):
        """更新 DPI 缩放比（记录坐标仍为逻辑像素，供测试观察缩放链路）。"""
        self._dpi_scale = float(scale)

    def to_physical(self, value: float) -> float:
        """逻辑像素 → 物理像素（测试辅助；不改变记录值）。"""
        return value * self._dpi_scale
