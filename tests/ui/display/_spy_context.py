"""可记录绘制调用的 IGraphicsContext 实现，用于渲染断言

用于 Table 渲染输出正确性测试（TODO #29）。
记录所有 draw_* / clip_* 调用，便于测试断言渲染次数、文本内容、矩形位置等。
"""

from typing import Any, Dict, List, Optional, Tuple

from tiny_gui.platform.rendering import ImageDrawResult


class SpyContext:
    """记录所有绘制调用，供测试断言。

    实现了 Table.render 所需的 IGraphicsContext 子集方法。
    不继承 IGraphicsContext 是为了保持测试轻量（避免实现全部抽象方法）。
    """

    def __init__(self, image_result: Optional[ImageDrawResult] = None):
        self.calls: List[Dict[str, Any]] = []
        self.image_result: ImageDrawResult = image_result if image_result is not None else ImageDrawResult(True)

    def _record(self, method: str, **kwargs):
        self.calls.append({"method": method, **kwargs})

    # ===== 绘制方法 =====
    def clear(self, color):
        self._record("clear", color=color)

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self._record(
            "draw_rectangle",
            rect=rect,
            fill=fill_color,
            border=border_color,
            border_width=border_width,
            radius=radius,
            dash=dash,
        )

    def draw_text(self, text, rect, font, color):
        self._record("draw_text", text=str(text), rect=rect, font=font, color=color)

    def draw_line(self, x1, y1, x2, y2, color, width=1.0):
        self._record("draw_line", x1=x1, y1=y1, x2=x2, y2=y2, color=color, width=width)

    def draw_ellipse(self, rect, fill_color, border_color=None):
        self._record("draw_ellipse", rect=rect, fill=fill_color, border=border_color)

    def draw_arc(self, rect, start_angle, sweep_angle, color, width=1.0):
        self._record("draw_arc", rect=rect, start_angle=start_angle, sweep_angle=sweep_angle, color=color, width=width)

    def draw_polygon(self, points, fill_color=None, border_color=None, border_width=1.0):
        self._record("draw_polygon", points=points, fill=fill_color, border=border_color, border_width=border_width)

    def draw_image(self, image_data, rect, opacity: float = 1.0) -> ImageDrawResult:
        self._record("draw_image", image=image_data, rect=rect, opacity=opacity)
        return self.image_result

    # ===== 测量方法（返回固定值，避免依赖平台字体） =====
    def measure_text(self, text: str, font) -> Tuple[float, float]:
        # 简单估算：CJK 字符 2 倍宽，ASCII 字符 1 倍宽
        if not text:
            return (0.0, float(font.size if hasattr(font, "size") else 14))
        w = 0
        for ch in str(text):
            w += 2 if ord(ch) > 127 else 1
        h = font.size if hasattr(font, "size") else 14
        return (float(w * (h // 2)), float(h))

    def measure_text_cumulative(self, text: str, font) -> list:
        if not text:
            return [0.0]
        result = [0.0]
        for ch in str(text):
            w = 2 if ord(ch) > 127 else 1
            result.append(result[-1] + float(w * (font.size // 2 if hasattr(font, "size") else 7)))
        return result

    # ===== 状态保存/恢复 =====
    def save(self):
        self._record("save")

    def restore(self):
        self._record("restore")

    # ===== 坐标变换（局部坐标模型：记录但不实际变换，测试只关心传给 draw_* 的矩形） =====
    def translate(self, dx, dy):
        self._record("translate", dx=dx, dy=dy)

    def rotate(self, angle, cx=0, cy=0):
        self._record("rotate", angle=angle, cx=cx, cy=cy)

    def scale(self, sx, sy):
        self._record("scale", sx=sx, sy=sy)

    def set_opacity(self, opacity):
        self._record("set_opacity", opacity=opacity)

    def save_clip(self):
        self._record("save_clip")

    def clip_rect(self, x, y, width, height):
        self._record("clip_rect", x=x, y=y, w=width, h=height)

    def restore_clip(self):
        self._record("restore_clip")

    # ===== 查询辅助 =====
    def texts(self) -> List[str]:
        """所有 draw_text 调用的文本列表"""
        return [c["text"] for c in self.calls if c["method"] == "draw_text"]

    def method_count(self, method: str) -> int:
        """指定方法的调用次数"""
        return sum(1 for c in self.calls if c["method"] == method)

    def reset(self):
        self.calls.clear()
