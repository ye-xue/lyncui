"""Direct2D Path 实现（T4.3 拆分）

``D2DPath`` 使用 ID2D1PathGeometry 记录路径并转换为 D2D 几何对象；
COM 绑定来自 ``d2d_com``。
"""

import math

from ...core import Rect
from ..rendering import Path
from . import d2d_com as _com
from .d2d_com import (
    D2D1_ARC_SEGMENT,
    D2D1_ARC_SIZE_LARGE,
    D2D1_ARC_SIZE_SMALL,
    D2D1_BEZIER_SEGMENT,
    D2D1_FIGURE_BEGIN_FILLED,
    D2D1_FIGURE_END_CLOSED,
    D2D1_FIGURE_END_OPEN,
    D2D1_FILL_MODE_WINDING,
    D2D1_POINT_2F,
    D2D1_SIZE_F,
    D2D1_SWEEP_DIRECTION_CLOCKWISE,
    D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE,
    com_release,
    d2d_factory_create_path_geometry,
    d2d_path_open,
    d2d_sink_add_arc,
    d2d_sink_add_bezier,
    d2d_sink_add_line,
    d2d_sink_begin_figure,
    d2d_sink_close,
    d2d_sink_end_figure,
    d2d_sink_set_fill_mode,
)


def clamp_rect_radius(width: float, height: float, radius: float) -> float:
    """把圆角矩形半径钳制到短边的一半（``min(width, height) / 2``）。

    半径超过短边一半时弧段会在短边方向翻转 / 自交，Direct2D 几何出现异常
    （小尺寸组件配大圆角）。合法半径（``0 < radius <= limit``）与直角
    （``radius <= 0``）原样返回，视觉零变化；退化的零 / 负尺寸矩形钳到 0。

    与 ``platform/headless/context.py`` 的同名实现保持同一口径
    （两后端各自维护，接口层不引入几何默认值）。
    """
    if radius <= 0:
        return radius
    limit = min(width, height) / 2.0
    if limit <= 0:
        return 0.0
    return min(radius, limit)


class D2DPath(Path):
    """Direct2D 路径实现，使用 ID2D1PathGeometry"""

    def __init__(self, custom_scale=1.0):
        self._custom_scale = custom_scale
        self._scale = custom_scale
        self._geometry = None
        self._sink = None
        self._figure_open = False
        self._current_x = 0.0
        self._current_y = 0.0
        self._disposed = False
        self._last_figure_closed = False  # 跟踪最后一个 figure 是否以 close() 结束

        hr, geo = d2d_factory_create_path_geometry(_com._d2d_factory)
        if hr != 0:
            raise RuntimeError(f"CreatePathGeometry failed: 0x{hr & 0xFFFFFFFF:08X}")
        self._geometry = geo

        hr, sink = d2d_path_open(geo)
        if hr != 0:
            raise RuntimeError(f"PathGeometry::Open failed: 0x{hr & 0xFFFFFFFF:08X}")
        self._sink = sink

        d2d_sink_set_fill_mode(self._sink, D2D1_FILL_MODE_WINDING)

    def _s(self, value):
        return value * self._scale

    def move_to(self, x: float, y: float):
        if self._figure_open:
            d2d_sink_end_figure(
                self._sink, D2D1_FIGURE_END_CLOSED if self._last_figure_closed else D2D1_FIGURE_END_OPEN
            )
        self._current_x = x
        self._current_y = y
        d2d_sink_begin_figure(self._sink, D2D1_POINT_2F(x * self._scale, y * self._scale), D2D1_FIGURE_BEGIN_FILLED)
        self._figure_open = True
        self._last_figure_closed = False

    def line_to(self, x: float, y: float):
        if not self._figure_open:
            self.move_to(x, y)
            return
        self._current_x = x
        self._current_y = y
        d2d_sink_add_line(self._sink, D2D1_POINT_2F(x * self._scale, y * self._scale))

    def arc_to(self, rect: Rect, start_angle: float, sweep_angle: float):
        cx = rect.x + rect.width / 2
        cy = rect.y + rect.height / 2
        rx = rect.width / 2
        ry = rect.height / 2

        start_rad = math.radians(start_angle)
        start_x = cx + rx * math.cos(start_rad)
        start_y = cy + ry * math.sin(start_rad)

        if not self._figure_open:
            self.move_to(start_x, start_y)
        else:
            self.line_to(start_x, start_y)

        end_rad = math.radians(start_angle + sweep_angle)
        end_x = cx + rx * math.cos(end_rad)
        end_y = cy + ry * math.sin(end_rad)

        sweep_dir = D2D1_SWEEP_DIRECTION_CLOCKWISE if sweep_angle > 0 else D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE
        arc_sz = D2D1_ARC_SIZE_LARGE if abs(sweep_angle) > 180 else D2D1_ARC_SIZE_SMALL

        s = self._scale
        d2d_sink_add_arc(
            self._sink,
            D2D1_ARC_SEGMENT(D2D1_POINT_2F(end_x * s, end_y * s), D2D1_SIZE_F(rx * s, ry * s), 0.0, sweep_dir, arc_sz),
        )
        self._current_x = end_x
        self._current_y = end_y

    def bezier_to(
        self, control1_x: float, control1_y: float, control2_x: float, control2_y: float, end_x: float, end_y: float
    ):
        if not self._figure_open:
            self.move_to(control1_x, control1_y)
        s = self._scale
        d2d_sink_add_bezier(
            self._sink,
            D2D1_BEZIER_SEGMENT(
                D2D1_POINT_2F(control1_x * s, control1_y * s),
                D2D1_POINT_2F(control2_x * s, control2_y * s),
                D2D1_POINT_2F(end_x * s, end_y * s),
            ),
        )
        self._current_x = end_x
        self._current_y = end_y

    def add_rect(self, rect: Rect, radius: float = 0.0):
        # 超界圆角先钳到短边一半，避免几何翻转 / 自交（合法值不变）
        radius = clamp_rect_radius(rect.width, rect.height, radius)
        if radius > 0:
            self.move_to(rect.x + radius, rect.y)
            self.line_to(rect.x + rect.width - radius, rect.y)
            s = self._scale
            d2d_sink_add_arc(
                self._sink,
                D2D1_ARC_SEGMENT(
                    D2D1_POINT_2F((rect.x + rect.width) * s, (rect.y + radius) * s),
                    D2D1_SIZE_F(radius * s, radius * s),
                    90.0,
                    D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    D2D1_ARC_SIZE_SMALL,
                ),
            )
            self.line_to(rect.x + rect.width, rect.y + rect.height - radius)
            d2d_sink_add_arc(
                self._sink,
                D2D1_ARC_SEGMENT(
                    D2D1_POINT_2F((rect.x + rect.width - radius) * s, (rect.y + rect.height) * s),
                    D2D1_SIZE_F(radius * s, radius * s),
                    90.0,
                    D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    D2D1_ARC_SIZE_SMALL,
                ),
            )
            self.line_to(rect.x + radius, rect.y + rect.height)
            d2d_sink_add_arc(
                self._sink,
                D2D1_ARC_SEGMENT(
                    D2D1_POINT_2F(rect.x * s, (rect.y + rect.height - radius) * s),
                    D2D1_SIZE_F(radius * s, radius * s),
                    90.0,
                    D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    D2D1_ARC_SIZE_SMALL,
                ),
            )
            self.line_to(rect.x, rect.y + radius)
            d2d_sink_add_arc(
                self._sink,
                D2D1_ARC_SEGMENT(
                    D2D1_POINT_2F((rect.x + radius) * s, rect.y * s),
                    D2D1_SIZE_F(radius * s, radius * s),
                    90.0,
                    D2D1_SWEEP_DIRECTION_CLOCKWISE,
                    D2D1_ARC_SIZE_SMALL,
                ),
            )
        else:
            self.move_to(rect.x, rect.y)
            self.line_to(rect.x + rect.width, rect.y)
            self.line_to(rect.x + rect.width, rect.y + rect.height)
            self.line_to(rect.x, rect.y + rect.height)

    def add_ellipse(self, rect: Rect):
        cx = rect.x + rect.width / 2
        cy = rect.y + rect.height / 2
        rx = rect.width / 2
        ry = rect.height / 2
        self.move_to(cx + rx, cy)
        d2d_sink_add_arc(
            self._sink,
            D2D1_ARC_SEGMENT(
                D2D1_POINT_2F(self._s(cx - rx), self._s(cy)),
                D2D1_SIZE_F(self._s(rx), self._s(ry)),
                180.0,
                D2D1_SWEEP_DIRECTION_CLOCKWISE,
                D2D1_ARC_SIZE_SMALL,
            ),
        )
        d2d_sink_add_arc(
            self._sink,
            D2D1_ARC_SEGMENT(
                D2D1_POINT_2F(self._s(cx + rx), self._s(cy)),
                D2D1_SIZE_F(self._s(rx), self._s(ry)),
                180.0,
                D2D1_SWEEP_DIRECTION_CLOCKWISE,
                D2D1_ARC_SIZE_SMALL,
            ),
        )

    def add_polygon(self, points: list):
        if not points:
            return
        self.move_to(points[0][0], points[0][1])
        for px, py in points[1:]:
            self.line_to(px, py)

    def close(self):
        if self._figure_open:
            d2d_sink_end_figure(self._sink, D2D1_FIGURE_END_CLOSED)
            self._figure_open = False
            self._last_figure_closed = True

    def _finalize(self):
        if self._figure_open:
            d2d_sink_end_figure(
                self._sink, D2D1_FIGURE_END_CLOSED if self._last_figure_closed else D2D1_FIGURE_END_OPEN
            )
            self._figure_open = False
        if self._sink:
            d2d_sink_close(self._sink)
            com_release(self._sink)
            self._sink = None

    def dispose(self):
        if self._disposed:
            return
        if self._sink:
            try:
                self._finalize()
            except Exception:
                pass
        if self._geometry:
            com_release(self._geometry)
            self._geometry = None
        self._disposed = True


# ==================== Direct2D GraphicsContext 实现 ====================


