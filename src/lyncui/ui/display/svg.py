"""
Svg SVG 组件
支持完整 SVG 渲染，可独立使用或作为 Icon 的子组件
"""

import math
import re
from typing import Any, Dict, List, Optional, Tuple, cast

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike
from .._metrics import resolve_component_tokens
from ..attributes import color_attr
from ..core import BoxConstraints, Component


class Svg(Component):
    """
    SVG 渲染组件

    特性：
    - 支持标准 SVG 内容，自动解析 viewBox、path 数据及 stroke 属性
    - 支持丰富的 SVG 命令：M/m, L/l, H/h, V/v, C/c, S/s, Q/q, T/t, A/a, Z/z
    - 支持每个路径独立的 fill/stroke/stroke-width 样式（从 <g> 或 <path> 继承）
    - SVG 路径在构造阶段预解析为命令缓存，渲染时直接回放，避免重复解析
    - 支持自定义颜色（作为默认填充/描边色）
    - 支持位图缓存，避免重复解析和绘制
    - 支持长方形 viewBox，首选尺寸为 viewBox 的宽高

    用法：
        # 独立使用（首选尺寸 = viewBox 尺寸，默认颜色使用主题 text）
        Svg(svg='<svg viewBox="64 64 896 896"><path d="M946.5..."/></svg>')

        # 使用 SizedBox 限制大小
        SizedBox(width=24, height=24, child=Svg(svg='...'))

        # 作为 Icon 子组件（默认颜色使用主题 text）
        Icon(size=24, children=[
            Svg(svg='<svg viewBox="64 64 896 896"><path d="M946.5..."/></svg>')
        ])
    """

    _EPSILON = 1e-10
    DEFAULT_VIEW_BOX = 24.0

    # ── 声明式属性（reactive_attr）──
    color: Optional[Color] = color_attr(default=None)

    _preparsed_cache: Optional[List[List[Tuple[Any, ...]]]]

    def __init__(self, svg: str = "", color: Optional[ColorLike] = None, **kwargs):
        """
        Args:
            svg: SVG 内容字符串
            color: SVG 填充/描边颜色（当路径未指定样式时使用；None 时使用主题 text）
        """
        super().__init__(**kwargs)

        self.svg = svg
        self.color = color  # type: ignore[assignment]
    @property
    def svg(self) -> str:
        return self._svg if hasattr(self, "_svg") else ""

    @svg.setter
    def svg(self, value):
        self._svg = value
        if value:
            parsed = Svg._parse_svg(value)
            self._path_data = parsed["path_data"]  # List[dict] with per-path styles
            self._view_box_width = parsed["view_box_width"]
            self._view_box_height = parsed["view_box_height"]
            self._view_box_x = parsed["view_box_x"]
            self._view_box_y = parsed["view_box_y"]
            # 全局默认值（向后兼容）
            self._stroke_width = parsed["stroke_width"]
            self._stroke_linecap = parsed["stroke_linecap"] or "round"
            self._stroke_linejoin = parsed["stroke_linejoin"] or "round"
        else:
            self._path_data = []
            self._view_box_width = Svg.DEFAULT_VIEW_BOX
            self._view_box_height = Svg.DEFAULT_VIEW_BOX
            self._view_box_x = 0.0
            self._view_box_y = 0.0
            self._stroke_width = None
            self._stroke_linecap = "round"
            self._stroke_linejoin = "round"
        # 清除预解析缓存
        self._preparsed_cache = None
        # viewBox / width / height 参与 get_preferred_size：必须重排而非仅重绘
        self.request_layout()
        self.request_repaint()

    @property
    def effective_color(self) -> Color:
        """最终生效的颜色（未指定时读组件 token ``color``，默认 ``text``）。"""
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens("Svg")["color"])

    @property
    def paths(self) -> List[str]:
        """返回所有路径的 d 属性"""
        return [str(p["d"]) for p in self._path_data]

    @property
    def view_box_width(self) -> float:
        return float(self._view_box_width)

    @property
    def view_box_height(self) -> float:
        return float(self._view_box_height)

    @property
    def view_box_x(self) -> float:
        return float(self._view_box_x)

    @property
    def view_box_y(self) -> float:
        return float(self._view_box_y)

    def get_preferred_size(self) -> Tuple[float, float]:
        return (self._view_box_width, self._view_box_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 在约束范围内选择最大尺寸，然后按 viewBox 宽高比缩放（meet 模式）
        vb_w = self._view_box_width
        vb_h = self._view_box_height
        if vb_w <= 0 or vb_h <= 0:
            self.width = constraints.min_width
            self.height = constraints.min_height
            return (self.width, self.height)

        # 按 viewBox 宽高比在约束范围内选择最大尺寸（preserveAspectRatio="xMidYMid meet"）
        scale = min(constraints.max_width / vb_w, constraints.max_height / vb_h)
        w = vb_w * scale
        h = vb_h * scale

        # 确保不违反约束
        w = max(constraints.min_width, min(w, constraints.max_width))
        h = max(constraints.min_height, min(h, constraints.max_height))

        self.width = w
        self.height = h
        return (w, h)

    def render(self, context: IGraphicsContext):
        if not self._path_data:
            return
        self._render_paths(context)

    def _cache_id(self) -> tuple:
        return ("svg_bmp", self._svg, self.width, self.height, self.effective_color)

    def _resolve_color(self, color_str, default_color: Color) -> Optional[Color]:
        """解析颜色字符串为 Color 对象，None 表示使用默认色，'none' 表示不绘制

        color_str 可为 str / Color / tuple，Color.from_hex 已对 Color 做了 passthrough 优化。
        """
        if color_str is None:
            return default_color
        if isinstance(color_str, str) and color_str.lower() == "none":
            return None
        try:
            return Color.from_hex(color_str)
        except Exception:
            return default_color

    def _render_paths(self, context: IGraphicsContext):
        cache_id = self._cache_id()
        # 局部坐标：位图缓存目标矩形原点为 (0,0)
        rect = Rect(0, 0, self.width, self.height)

        if context.draw_bitmap_cache(cache_id, rect):
            return

        parsed_paths = self._preparse_paths()
        widget = self

        # 默认颜色（effective_color 已是 Color 实例，主题切换自动跟随）
        default_color = self.effective_color

        def _draw_to_cache(ctx: IGraphicsContext):
            widget._draw_all_paths(ctx, parsed_paths, default_color, offset_x=0, offset_y=0)

        if context.create_bitmap_cache(cache_id, self.width, self.height, _draw_to_cache):
            context.draw_bitmap_cache(cache_id, rect)
        else:
            # 局部坐标：offset 已由 render() 的 translate 应用，此处传 0
            self._draw_all_paths(context, parsed_paths, default_color, offset_x=0, offset_y=0)

    def _draw_all_paths(
        self,
        context: IGraphicsContext,
        parsed_paths: List[List[Tuple]],
        default_color: Color,
        offset_x: float = 0,
        offset_y: float = 0,
    ):
        """绘制所有路径的通用逻辑

        Args:
            context: 图形上下文
            parsed_paths: 预解析的路径命令列表
            default_color: 默认填充颜色
            offset_x/y: 偏移量（直接渲染时使用组件坐标，缓存渲染时为 0）
        """
        scale_x = self.width / self._view_box_width
        scale_y = self.height / self._view_box_height

        for i, commands in enumerate(parsed_paths):
            if not commands:
                continue
            path_info = self._path_data[i] if i < len(self._path_data) else {}
            path_obj = context.create_path()
            Svg._replay_commands(path_obj, commands)

            fill_color = self._resolve_color(path_info.get("fill"), default_color)
            stroke_color = self._resolve_color(path_info.get("stroke"), None)  # type: ignore[arg-type]
            transforms = path_info.get("transforms", [])
            # stroke-width 使用 SVG 原始值，不需要手动缩放
            # 因为 D2D 的 world transform（viewBox 缩放 + SVG 变换）会自动缩放 stroke width
            sw = path_info.get("stroke_width")
            if sw is not None:
                stroke = sw
            elif self._stroke_width is not None:
                stroke = self._stroke_width
            elif stroke_color is not None:
                stroke = 1.0  # SVG 规范默认 stroke-width=1
            else:
                stroke = 0
            linecap = path_info.get("stroke_linecap") or self._stroke_linecap
            linejoin = path_info.get("stroke_linejoin") or self._stroke_linejoin

            context.save()
            if offset_x != 0 or offset_y != 0:
                context.translate(offset_x, offset_y)
            if scale_x != 1.0 or scale_y != 1.0:
                context.scale(scale_x, scale_y)
            if self._view_box_x != 0 or self._view_box_y != 0:
                context.translate(-self._view_box_x, -self._view_box_y)
            for tf_str in transforms:
                Svg._apply_transform(context, tf_str)
            # 标准绘制：填充 + 描边
            context.draw_path(
                path_obj,
                fill_color=fill_color,
                border_color=stroke_color,
                border_width=stroke,
                linecap=cast("str", linecap),  # type: ignore[arg-type]
                linejoin=cast("str", linejoin),  # type: ignore[arg-type]
            )
            context.restore()
            path_obj.dispose()

    # ==================== SVG 解析 ====================

    @staticmethod
    def _parse_style_attr(style_str: str) -> Dict[str, Any]:
        """解析 SVG style 属性字符串为字典"""
        result: Dict[str, Any] = {}
        if not style_str:
            return result
        for part in style_str.split(";"):
            part = part.strip()
            if ":" in part:
                key, val = part.split(":", 1)
                key = key.strip().lower()
                val = val.strip()
                if key == "fill":
                    result["fill"] = val
                elif key == "stroke":
                    result["stroke"] = val
                elif key == "stroke-width":
                    try:
                        result["stroke_width"] = float(val)
                    except ValueError:
                        pass
                elif key == "stroke-linecap":
                    result["stroke_linecap"] = val
                elif key == "stroke-linejoin":
                    result["stroke_linejoin"] = val
                elif key == "fill-rule":
                    result["fill_rule"] = val
                elif key == "opacity":
                    try:
                        result["opacity"] = float(val)
                    except ValueError:
                        pass
                elif key == "fill-opacity":
                    try:
                        result["fill_opacity"] = float(val)
                    except ValueError:
                        pass
                elif key == "stroke-opacity":
                    try:
                        result["stroke_opacity"] = float(val)
                    except ValueError:
                        pass
        return result

    @staticmethod
    def _get_attr(attrs_str: str, name: str) -> Optional[str]:
        """从属性字符串中获取指定属性的值（要求属性名前是行首或空白，避免 id 命中 d）"""
        match = re.search(rf'(?:^|\s){name}\s*=\s*"([^"]+)"', attrs_str)
        if not match:
            match = re.search(rf"(?:^|\s){name}\s*=\s*'([^']+)'", attrs_str)
        return match.group(1) if match else None

    @staticmethod
    def _shape_to_path_d(tag_name: str, attrs_str: str) -> Optional[str]:
        """将 SVG 基本形状转换为 path d 属性字符串

        支持：circle, rect, ellipse, line, polyline, polygon
        """
        tag_name = tag_name.lower()

        if tag_name == "circle":
            cx = float(Svg._get_attr(attrs_str, "cx") or "0")
            cy = float(Svg._get_attr(attrs_str, "cy") or "0")
            r = float(Svg._get_attr(attrs_str, "r") or "0")
            if r <= 0:
                return None
            # 用两个弧线画圆
            return f"M{cx - r},{cy} a{r},{r} 0 1,0 {2 * r},0 a{r},{r} 0 1,0 {-2 * r},0 Z"

        elif tag_name == "rect":
            x = float(Svg._get_attr(attrs_str, "x") or "0")
            y = float(Svg._get_attr(attrs_str, "y") or "0")
            w = float(Svg._get_attr(attrs_str, "width") or "0")
            h = float(Svg._get_attr(attrs_str, "height") or "0")
            rx_str = Svg._get_attr(attrs_str, "rx")
            ry_str = Svg._get_attr(attrs_str, "ry")
            if w <= 0 or h <= 0:
                return None
            rx = float(rx_str) if rx_str else 0
            ry = float(ry_str) if ry_str else 0
            # 如果只指定了 rx 或 ry，另一个取相同值
            if rx > 0 and ry == 0:
                ry = rx
            elif ry > 0 and rx == 0:
                rx = ry
            # 限制圆角不超过宽高一半
            rx = min(rx, w / 2)
            ry = min(ry, h / 2)
            if rx > 0 and ry > 0:
                # 圆角矩形
                return (
                    f"M{x + rx},{y} "
                    f"L{x + w - rx},{y} "
                    f"a{rx},{ry} 0 0,1 {rx},{ry} "
                    f"L{x + w},{y + h - ry} "
                    f"a{rx},{ry} 0 0,1 {-rx},{ry} "
                    f"L{x + rx},{y + h} "
                    f"a{rx},{ry} 0 0,1 {-rx},{-ry} "
                    f"L{x},{y + ry} "
                    f"a{rx},{ry} 0 0,1 {rx},{-ry} Z"
                )
            else:
                return f"M{x},{y} L{x + w},{y} L{x + w},{y + h} L{x},{y + h} Z"

        elif tag_name == "ellipse":
            cx = float(Svg._get_attr(attrs_str, "cx") or "0")
            cy = float(Svg._get_attr(attrs_str, "cy") or "0")
            rx = float(Svg._get_attr(attrs_str, "rx") or "0")
            ry = float(Svg._get_attr(attrs_str, "ry") or "0")
            if rx <= 0 or ry <= 0:
                return None
            return f"M{cx - rx},{cy} a{rx},{ry} 0 1,0 {2 * rx},0 a{rx},{ry} 0 1,0 {-2 * rx},0 Z"

        elif tag_name == "line":
            x1 = float(Svg._get_attr(attrs_str, "x1") or "0")
            y1 = float(Svg._get_attr(attrs_str, "y1") or "0")
            x2 = float(Svg._get_attr(attrs_str, "x2") or "0")
            y2 = float(Svg._get_attr(attrs_str, "y2") or "0")
            return f"M{x1},{y1} L{x2},{y2}"

        elif tag_name == "polyline":
            points_str = Svg._get_attr(attrs_str, "points")
            if not points_str:
                return None
            points = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", points_str)
            if len(points) < 4:
                return None
            parts = [f"M{points[0]},{points[1]}"]
            for j in range(2, len(points) - 1, 2):
                parts.append(f"L{points[j]},{points[j + 1]}")
            return " ".join(parts)

        elif tag_name == "polygon":
            points_str = Svg._get_attr(attrs_str, "points")
            if not points_str:
                return None
            points = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", points_str)
            if len(points) < 4:
                return None
            parts = [f"M{points[0]},{points[1]}"]
            for j in range(2, len(points) - 1, 2):
                parts.append(f"L{points[j]},{points[j + 1]}")
            parts.append("Z")
            return " ".join(parts)

        return None

    @staticmethod
    def _apply_transform(ctx: IGraphicsContext, transform_str: str):
        """解析并应用 SVG transform 属性到渲染上下文

        支持多重变换（空格分隔），按 SVG 规范从左到右依次应用。
        matrix() 使用底层 set_transform 直接设置矩阵，避免近似分解。
        """
        transform_str = transform_str.strip()

        # 按变换函数拆分，支持多重变换如 "translate(10) scale(2) rotate(45)"
        # 匹配所有变换函数调用
        transforms = re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(\s*([^)]+)\)", transform_str)

        for func_name, args_str in transforms:
            vals = [float(v.strip()) for v in args_str.split(",")]

            if func_name == "matrix" and len(vals) == 6:
                a, b, c, d, e, f = vals
                ctx.set_transform(a, b, c, d, e, f)

            elif func_name == "translate":
                tx = vals[0] if len(vals) > 0 else 0.0
                ty = vals[1] if len(vals) > 1 else 0.0
                ctx.translate(tx, ty)

            elif func_name == "scale":
                sx = vals[0] if len(vals) > 0 else 1.0
                sy = vals[1] if len(vals) > 1 else sx
                ctx.scale(sx, sy)

            elif func_name == "rotate":
                angle = vals[0] if len(vals) > 0 else 0.0
                cx = vals[1] if len(vals) > 1 else 0.0
                cy = vals[2] if len(vals) > 2 else 0.0
                if cx != 0 or cy != 0:
                    ctx.translate(cx, cy)
                    ctx.rotate(angle)
                    ctx.translate(-cx, -cy)
                else:
                    ctx.rotate(angle)

            elif func_name == "skewX":
                angle = vals[0] if len(vals) > 0 else 0.0
                # skewX(angle): 等效于 matrix(1, 0, tan(angle), 1, 0, 0)
                t = math.tan(math.radians(angle))
                ctx.set_transform(1, 0, t, 1, 0, 0)

            elif func_name == "skewY":
                angle = vals[0] if len(vals) > 0 else 0.0
                # skewY(angle): 等效于 matrix(1, tan(angle), 0, 1, 0, 0)
                t = math.tan(math.radians(angle))
                ctx.set_transform(1, t, 0, 1, 0, 0)

    @staticmethod
    def _parse_svg(svg_content: str) -> dict:
        path_data: List[dict] = []
        view_box_width = Svg.DEFAULT_VIEW_BOX
        view_box_height = Svg.DEFAULT_VIEW_BOX
        view_box_x = 0.0
        view_box_y = 0.0
        stroke_width = None
        stroke_linecap = None
        stroke_linejoin = None

        # 解析根元素属性（viewBox / 全局 stroke 属性；不回退到 <path>）
        svg_tag_match = re.search(r"<svg\s([^>]*)>", svg_content, re.IGNORECASE)
        root_attrs = svg_tag_match.group(1) if svg_tag_match else ""

        vb_value = Svg._get_attr(root_attrs, "viewBox")
        if vb_value:
            parts = vb_value.strip().split()
            if len(parts) == 4:
                view_box_x = float(parts[0])
                view_box_y = float(parts[1])
                view_box_width = float(parts[2])
                view_box_height = float(parts[3])

        sw_value = Svg._get_attr(root_attrs, "stroke-width")
        if sw_value:
            stroke_width = float(sw_value)

        stroke_linecap = Svg._get_attr(root_attrs, "stroke-linecap")
        stroke_linejoin = Svg._get_attr(root_attrs, "stroke-linejoin")

        # 解析每个 <path> 的样式，包括继承父级 <g> 的样式
        # 策略：按顺序扫描，维护当前样式栈和变换栈
        parent_styles: List[Dict[str, Any]] = []  # 样式栈
        parent_transforms: List[Optional[str]] = []  # 变换栈

        # 扫描所有开始标签和结束标签
        tag_pattern = re.compile(
            r"<(g|path|circle|rect|ellipse|line|polyline|polygon)\s([^>]*?)(/?)>|</(g|path|circle|rect|ellipse|line|polyline|polygon)\s*>",
            re.IGNORECASE,
        )

        for match in tag_pattern.finditer(svg_content):
            tag_name = match.group(1)
            attrs_str = match.group(2)
            self_closing = match.group(3)
            close_tag = match.group(4)

            if close_tag and close_tag.lower() == "g":
                # </g> - 弹出样式栈和变换栈
                if parent_styles:
                    parent_styles.pop()
                if parent_transforms:
                    parent_transforms.pop()
                continue

            if tag_name is None:
                continue

            tag_name = tag_name.lower()

            # 解析当前标签的样式（style 属性 + 直接属性；直接属性优先）
            style_value = Svg._get_attr(attrs_str, "style")
            current_style = Svg._parse_style_attr(style_value) if style_value else {}

            for attr_name in ("fill", "stroke", "stroke-linecap", "stroke-linejoin", "fill-rule"):
                value = Svg._get_attr(attrs_str, attr_name)
                if value is not None:
                    current_style[attr_name.replace("-", "_")] = value

            for attr_name in ("stroke-width", "opacity", "fill-opacity", "stroke-opacity"):
                value = Svg._get_attr(attrs_str, attr_name)
                if value is not None:
                    try:
                        current_style[attr_name.replace("-", "_")] = float(value)
                    except ValueError:
                        pass

            transform_str = Svg._get_attr(attrs_str, "transform")

            if tag_name == "g":
                # <g> - 压入样式栈和变换栈
                parent_styles.append(current_style)
                parent_transforms.append(transform_str)
                # 自闭合 <g ... /> 不需要弹出，因为不会有 </g>
                if self_closing:
                    parent_styles.pop()
                    parent_transforms.pop()
                continue

            if tag_name == "path":
                d_value = Svg._get_attr(attrs_str, "d")
            elif tag_name in ("circle", "rect", "ellipse", "line", "polyline", "polygon"):
                # 将基本形状转换为 path d 属性
                d_value = Svg._shape_to_path_d(tag_name, attrs_str)
            else:
                d_value = None
            if not d_value:
                continue

            # 合并样式（父级样式 → 当前标签样式）与活跃变换（从外到内）
            merged: Dict[str, Any] = {}
            for ps in parent_styles:
                merged.update(ps)
            merged.update(current_style)

            path_info: Dict[str, Any] = {"d": d_value, **merged}
            active_transforms = [t for t in parent_transforms if t is not None]
            if transform_str:
                active_transforms.append(transform_str)
            if active_transforms:
                path_info["transforms"] = active_transforms

            path_data.append(path_info)

        # 如果没有通过标签扫描找到路径，回退到简单正则
        if not path_data:
            for d_match in re.finditer(r'<path\s[^>]*?d\s*=\s*"([^"]+)"', svg_content):
                path_data.append({"d": d_match.group(1)})
            if not path_data:
                for d_match in re.finditer(r"<path\s[^>]*?d\s*=\s*'([^']+)'", svg_content):
                    path_data.append({"d": d_match.group(1)})

        return {
            "path_data": path_data,
            "view_box_width": view_box_width,
            "view_box_height": view_box_height,
            "view_box_x": view_box_x,
            "view_box_y": view_box_y,
            "stroke_width": stroke_width,
            "stroke_linecap": stroke_linecap,
            "stroke_linejoin": stroke_linejoin,
        }

    # ==================== 路径预解析 ====================

    def _preparse_paths(self) -> List[List[Tuple[Any, ...]]]:
        if self._preparsed_cache is not None:
            return self._preparsed_cache

        parsed: List[List[Tuple[Any, ...]]] = []
        for path_info in self._path_data:
            path_data = path_info.get("d", "")
            if not path_data.strip():
                parsed.append([])
                continue
            parsed.append(self._preparse_commands(path_data))

        self._preparsed_cache = parsed
        return parsed

    def _preparse_commands(self, data: str) -> List[Tuple]:
        tokens = self._tokenize(data)
        commands: List[Tuple] = []

        cur_x = cur_y = 0.0
        start_x = start_y = 0.0
        last_ctrl_x = last_ctrl_y = 0.0
        # 追踪上一个原始命令类型，用于 S/T 的控制点反射判断
        # Q/T 是二次贝塞尔族，C/S 是三次贝塞尔族，互不干扰
        last_cmd_type = ""  # 'C' for cubic, 'Q' for quadratic, '' for others
        cmd = ""

        i = 0
        while i < len(tokens):
            token = tokens[i]

            if token.isalpha():
                cmd = token
                i += 1
            elif not cmd:
                i += 1
                continue

            if cmd == "M" or cmd == "m":
                x = float(tokens[i])
                y = float(tokens[i + 1])
                i += 2
                if cmd == "m":
                    x += cur_x
                    y += cur_y
                cur_x, cur_y = x, y
                start_x, start_y = x, y
                commands.append(("M", x, y))
                # SVG 规范：m 命令的后续坐标对是隐式的 l（相对直线），
                # M 命令的后续坐标对是隐式的 L（绝对直线）
                cmd = "l" if cmd == "m" else "L"
                last_ctrl_x, last_ctrl_y = x, y
                last_cmd_type = ""

            elif cmd == "L" or cmd == "l":
                x = float(tokens[i])
                y = float(tokens[i + 1])
                i += 2
                if cmd == "l":
                    x += cur_x
                    y += cur_y
                cur_x, cur_y = x, y
                commands.append(("L", x, y))
                last_ctrl_x, last_ctrl_y = x, y
                last_cmd_type = ""

            elif cmd == "H" or cmd == "h":
                x = float(tokens[i])
                i += 1
                if cmd == "h":
                    x += cur_x
                cur_x = x
                commands.append(("L", cur_x, cur_y))
                last_ctrl_x, last_ctrl_y = cur_x, cur_y
                last_cmd_type = ""

            elif cmd == "V" or cmd == "v":
                y = float(tokens[i])
                i += 1
                if cmd == "v":
                    y += cur_y
                cur_y = y
                commands.append(("L", cur_x, cur_y))
                last_ctrl_x, last_ctrl_y = cur_x, cur_y
                last_cmd_type = ""

            elif cmd == "C" or cmd == "c":
                cx1 = float(tokens[i])
                cy1 = float(tokens[i + 1])
                cx2 = float(tokens[i + 2])
                cy2 = float(tokens[i + 3])
                x = float(tokens[i + 4])
                y = float(tokens[i + 5])
                i += 6
                if cmd == "c":
                    cx1 += cur_x
                    cy1 += cur_y
                    cx2 += cur_x
                    cy2 += cur_y
                    x += cur_x
                    y += cur_y
                commands.append(("C", cx1, cy1, cx2, cy2, x, y))
                last_ctrl_x, last_ctrl_y = cx2, cy2
                cur_x, cur_y = x, y
                last_cmd_type = "C"

            elif cmd == "S" or cmd == "s":
                cx2 = float(tokens[i])
                cy2 = float(tokens[i + 1])
                x = float(tokens[i + 2])
                y = float(tokens[i + 3])
                i += 4
                if cmd == "s":
                    cx2 += cur_x
                    cy2 += cur_y
                    x += cur_x
                    y += cur_y
                # S 只反射前一个 C/S 的控制点，不反射 Q/T 的
                if last_cmd_type == "C":
                    cx1 = 2 * cur_x - last_ctrl_x
                    cy1 = 2 * cur_y - last_ctrl_y
                else:
                    cx1, cy1 = cur_x, cur_y
                commands.append(("C", cx1, cy1, cx2, cy2, x, y))
                last_ctrl_x, last_ctrl_y = cx2, cy2
                cur_x, cur_y = x, y
                last_cmd_type = "C"

            elif cmd == "Q" or cmd == "q":
                qcx = float(tokens[i])
                qcy = float(tokens[i + 1])
                x = float(tokens[i + 2])
                y = float(tokens[i + 3])
                i += 4
                if cmd == "q":
                    qcx += cur_x
                    qcy += cur_y
                    x += cur_x
                    y += cur_y
                # 二次贝塞尔转三次贝塞尔：cp1 = start + 2/3*(ctrl-start), cp2 = end + 2/3*(ctrl-end)
                cx1 = cur_x + 2.0 / 3.0 * (qcx - cur_x)
                cy1 = cur_y + 2.0 / 3.0 * (qcy - cur_y)
                cx2 = x + 2.0 / 3.0 * (qcx - x)
                cy2 = y + 2.0 / 3.0 * (qcy - y)
                commands.append(("C", cx1, cy1, cx2, cy2, x, y))
                last_ctrl_x, last_ctrl_y = qcx, qcy
                cur_x, cur_y = x, y
                last_cmd_type = "Q"

            elif cmd == "T" or cmd == "t":
                x = float(tokens[i])
                y = float(tokens[i + 1])
                i += 2
                if cmd == "t":
                    x += cur_x
                    y += cur_y
                # T 只反射前一个 Q/T 的控制点，不反射 C/S 的
                if last_cmd_type == "Q":
                    qcx = 2 * cur_x - last_ctrl_x
                    qcy = 2 * cur_y - last_ctrl_y
                else:
                    qcx, qcy = cur_x, cur_y
                # 二次贝塞尔转三次贝塞尔
                cx1 = cur_x + 2.0 / 3.0 * (qcx - cur_x)
                cy1 = cur_y + 2.0 / 3.0 * (qcy - cur_y)
                cx2 = x + 2.0 / 3.0 * (qcx - x)
                cy2 = y + 2.0 / 3.0 * (qcy - y)
                commands.append(("C", cx1, cy1, cx2, cy2, x, y))
                last_ctrl_x, last_ctrl_y = qcx, qcy
                cur_x, cur_y = x, y
                last_cmd_type = "Q"

            elif cmd == "A" or cmd == "a":
                rx = float(tokens[i])
                ry = float(tokens[i + 1])
                x_axis_rotation = float(tokens[i + 2])
                # 处理 SVG 紧凑路径中粘连的弧线标志位
                # 弧线标志位各为单字符 0/1，紧凑路径中可能粘连为 "00"、"0018.7" 等形式
                flag_token = tokens[i + 3]
                if len(flag_token) > 1:
                    large_arc_flag = int(flag_token[0])
                    sweep_flag = int(flag_token[1])
                    remaining = flag_token[2:]
                    tokens[i + 3] = flag_token[0]
                    tokens.insert(i + 4, flag_token[1])
                    if remaining:
                        tokens.insert(i + 5, remaining)
                else:
                    large_arc_flag = int(flag_token)
                    sweep_flag = int(tokens[i + 4])
                x = float(tokens[i + 5])
                y = float(tokens[i + 6])
                i += 7
                if cmd == "a":
                    x += cur_x
                    y += cur_y
                Svg._arc_to(commands, cur_x, cur_y, rx, ry, x_axis_rotation, large_arc_flag, sweep_flag, x, y)
                cur_x, cur_y = x, y
                last_ctrl_x, last_ctrl_y = x, y
                last_cmd_type = ""

            elif cmd == "Z" or cmd == "z":
                commands.append(("Z",))
                cur_x, cur_y = start_x, start_y
                # SVG 规范容错：Z 后的数字对被当作隐式 L（绝对坐标 lineto）
                cmd = "L"
                last_cmd_type = ""
                last_ctrl_x, last_ctrl_y = cur_x, cur_y

            else:
                i += 1

        return commands

    # ==================== 分词器 ====================

    @staticmethod
    def _tokenize(data: str) -> List[str]:
        """将 SVG path d 属性字符串分词为命令和数值 token 列表

        处理规则：
        - 命令字母（M/L/C/A/Z 等）为独立 token
        - 数值支持：整数、小数、科学计数法、前导正负号
        - 连续数值之间无需分隔符（如 "1.5.5" → "1.5" ".5"）
        - 逗号和空白为分隔符
        """
        if not data or not data.strip():
            return []

        tokens = []
        i = 0
        n = len(data)

        while i < n:
            c = data[i]

            # 跳过空白和逗号
            if c in " ,\t\n\r":
                i += 1
                continue

            # 命令字母
            if c.isalpha():
                tokens.append(c)
                i += 1
                continue

            # 数值（可能以 . + - 或数字开头）
            start = i
            if c in "+-":
                i += 1
            # 整数部分
            while i < n and data[i].isdigit():
                i += 1
            # 小数部分
            if i < n and data[i] == ".":
                i += 1
                while i < n and data[i].isdigit():
                    i += 1
            # 科学计数法
            if i < n and data[i] in "eE":
                i += 1
                if i < n and data[i] in "+-":
                    i += 1
                while i < n and data[i].isdigit():
                    i += 1

            if i > start:
                tokens.append(data[start:i])
            else:
                i += 1

        return tokens

    # ==================== 路径回放 ====================

    @staticmethod
    def _replay_commands(path_obj, commands: List[Tuple]):
        """将预解析的命令列表回放到 IPathBuilder"""
        for cmd in commands:
            if cmd[0] == "M":
                path_obj.move_to(cmd[1], cmd[2])
            elif cmd[0] == "L":
                path_obj.line_to(cmd[1], cmd[2])
            elif cmd[0] == "C":
                path_obj.bezier_to(cmd[1], cmd[2], cmd[3], cmd[4], cmd[5], cmd[6])
            elif cmd[0] == "Z":
                path_obj.close()

    # ==================== 圆弧分解 ====================

    @staticmethod
    def _arc_to(
        commands: list,
        cur_x: float,
        cur_y: float,
        rx: float,
        ry: float,
        x_axis_rotation: float,
        large_arc_flag: int,
        sweep_flag: int,
        x: float,
        y: float,
    ):
        """将 SVG 弧线命令分解为三次贝塞尔曲线段

        基于 SVG 规范的端点参数化到中心参数化转换，
        再将圆弧近似为贝塞尔曲线段。
        """
        # 退化情况：零半径或重合端点
        if abs(rx) < Svg._EPSILON or abs(ry) < Svg._EPSILON:
            commands.append(("L", x, y))
            return

        if abs(cur_x - x) < Svg._EPSILON and abs(cur_y - y) < Svg._EPSILON:
            return

        # 确保半径为正
        rx = abs(rx)
        ry = abs(ry)

        # 步骤 1: 计算旋转后的端点
        cos_phi = math.cos(math.radians(x_axis_rotation))
        sin_phi = math.sin(math.radians(x_axis_rotation))

        dx = (cur_x - x) / 2
        dy = (cur_y - y) / 2

        x1p = cos_phi * dx + sin_phi * dy
        y1p = -sin_phi * dx + cos_phi * dy

        # 步骤 2: 计算 (cx', cy')
        x1p_sq = x1p * x1p
        y1p_sq = y1p * y1p
        rx_sq = rx * rx
        ry_sq = ry * ry

        # 修正半径
        lam = x1p_sq / rx_sq + y1p_sq / ry_sq
        if lam > 1:
            lam_sqrt = math.sqrt(lam)
            rx *= lam_sqrt
            ry *= lam_sqrt
            rx_sq = rx * rx
            ry_sq = ry * ry

        den = rx_sq * y1p_sq + ry_sq * x1p_sq
        if den < Svg._EPSILON:
            commands.append(("L", x, y))
            return

        num = rx_sq * ry_sq - rx_sq * y1p_sq - ry_sq * x1p_sq
        # W3C 规范 eq. 5.2: (cx', cy') = ±sqrt(num/den) * (rx*y1'/ry, -ry*x1'/rx)
        sq = math.sqrt(max(0, num / den))
        if large_arc_flag == sweep_flag:
            sq = -sq

        cxp = sq * rx * y1p / ry
        cyp = -sq * ry * x1p / rx

        # 步骤 3: 计算 (cx, cy)
        cx = cos_phi * cxp - sin_phi * cyp + (cur_x + x) / 2
        cy = sin_phi * cxp + cos_phi * cyp + (cur_y + y) / 2

        # 步骤 4: 计算 theta1 和 dtheta
        def angle(ux, uy, vx, vy):
            len_prod = math.sqrt(ux * ux + uy * uy) * math.sqrt(vx * vx + vy * vy)
            if len_prod < Svg._EPSILON:
                return 0
            cos_val = max(-1, min(1, (ux * vx + uy * vy) / len_prod))
            angle = math.acos(cos_val)
            if ux * vy - uy * vx < 0:
                angle = -angle
            return angle

        theta1 = angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
        dtheta = angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)

        if not sweep_flag and dtheta > 0:
            dtheta -= 2 * math.pi
        elif sweep_flag and dtheta < 0:
            dtheta += 2 * math.pi

        # 分解为贝塞尔曲线段
        n_segs = max(1, int(math.ceil(abs(dtheta) / (math.pi / 2))))
        d_theta_per_seg = dtheta / n_segs

        for seg_i in range(n_segs):
            t1 = theta1 + seg_i * d_theta_per_seg
            t2 = t1 + d_theta_per_seg

            # 贝塞尔控制点
            alpha = math.sin(d_theta_per_seg) * (math.sqrt(4 + 3 * math.tan(d_theta_per_seg / 2) ** 2) - 1) / 3

            cos_t1 = math.cos(t1)
            sin_t1 = math.sin(t1)
            cos_t2 = math.cos(t2)
            sin_t2 = math.sin(t2)

            ep1x = rx * cos_t1
            ep1y = ry * sin_t1
            ep2x = rx * cos_t2
            ep2y = ry * sin_t2

            cp1x = ep1x - alpha * rx * sin_t1
            cp1y = ep1y + alpha * ry * cos_t1
            cp2x = ep2x + alpha * rx * sin_t2
            cp2y = ep2y - alpha * ry * cos_t2

            # 旋转并平移
            bx1 = cos_phi * cp1x - sin_phi * cp1y + cx
            by1 = sin_phi * cp1x + cos_phi * cp1y + cy
            bx2 = cos_phi * cp2x - sin_phi * cp2y + cx
            by2 = sin_phi * cp2x + cos_phi * cp2y + cy
            ex = cos_phi * ep2x - sin_phi * ep2y + cx
            ey = sin_phi * ep2x + cos_phi * ep2y + cy

            commands.append(("C", bx1, by1, bx2, by2, ex, ey))
