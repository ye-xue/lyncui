"""
渲染系统抽象接口
定义平台无关的渲染API，各平台实现具体细节

具体实现见 d2d_renderer.py（Windows Direct2D 后端）。

架构说明：
    纯值类型（Rect、Color、Font、DEFAULT_FALLBACK_FAMILIES）定义在
    core/graphics.py。本模块仅在类型注解中引用这些类型（通过
    TYPE_CHECKING 守卫），**不对外导出**。所有代码必须从
    `lyncui.core` 或 `lyncui.core.graphics` 导入值类型。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Optional, Tuple, final

# 仅用于类型注解，运行时本模块不持有这些名字，外部无法
# 通过 `from .rendering import Rect` 导入——必须从 core 导入。
if TYPE_CHECKING:
    from ..core.graphics import DEFAULT_FALLBACK_FAMILIES, Color, Font, Rect

class _BaseLayerToken:
    """``BASE_LAYER`` 单例类型（repr 可读，便于调试/日志）"""

    __slots__ = ()

    def __repr__(self) -> str:
        return "BASE_LAYER"


#: 分层合成的基层视觉组 token（所有内容的基础层）。
#: 对渲染器而言所有 token 均为不透明句柄：base 使用本单例，
#: 浮层使用浮层注册组件对象本身（由 UI 层 Window 提供）。
BASE_LAYER = _BaseLayerToken()


@dataclass(frozen=True)
class ImageDrawResult:
    """``draw_image`` 的结果（渲染器错误通道）。

    ``ok=False`` 时 ``reason`` 为机器可读的失败阶段（``decode_failed`` /
    ``bitmap_failed`` / ``no_render_target`` / ``exception`` 等），组件可据此
    回退占位。既有忽略返回值的调用方无需改动。
    """

    ok: bool
    reason: str = ""


class IGraphicsContext(ABC):
    """图形上下文抽象接口

    架构说明（Flutter风格）：
    - 所有坐标和尺寸参数都是逻辑像素
    - 实现层负责将逻辑像素转换为物理像素
    - 测量方法返回的也是逻辑像素
    """

    @abstractmethod
    def clear(self, color: Color):
        """清空画布

        Args:
            color: 背景颜色
        """
        pass

    @abstractmethod
    def draw_rectangle(
        self,
        rect: Rect,
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
        radius: float = 0.0,
        dash: bool = False,
    ):
        """绘制矩形

        Args:
            rect: 矩形区域（浮点数，逻辑像素）
            fill_color: 填充颜色（可选）
            border_color: 边框颜色（可选）
            border_width: 边框宽度（浮点数，逻辑像素，默认1.0）
            radius: 圆角半径（浮点数，逻辑像素，默认0.0表示直角）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def draw_text(self, text: str, rect: Rect, font: Font, color: Color):
        """绘制文本

        Args:
            text: 文本内容
            rect: 文本区域（浮点数，逻辑像素）- 组件负责计算精确位置
            font: 字体样式
            color: 文本颜色

        Note:
            - 组件负责计算文本的精确位置（包括水平和垂直对齐）
            - 渲染器只负责将文本绘制到指定的rect位置
            - 实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
        """测量文本尺寸

        Args:
            text: 文本内容
            font: 字体样式

        Returns:
            (width, height) 文本宽度和高度（逻辑像素，浮点数）
        """
        pass

    @abstractmethod
    def measure_text_cumulative(self, text: str, font: Font) -> list:
        """测量文本每个位置的累积宽度

        Args:
            text: 文本内容
            font: 字体样式

        Returns:
            列表，每个元素是该位置之前所有字符的总宽度（逻辑像素）
            例如：text="abc" 返回 [0, width_of_a, width_of_ab, width_of_abc]
        """
        pass

    @abstractmethod
    def draw_ellipse(self, rect: Rect, fill_color: Color, border_color: Optional[Color] = None):
        """绘制椭圆

        Args:
            rect: 椭圆的外接矩形（浮点数，逻辑像素）
            fill_color: 填充颜色
            border_color: 边框颜色（可选，默认为填充色）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def draw_arc(self, rect: Rect, start_angle: float, sweep_angle: float, color: Color, width: float = 1.0):
        """绘制弧线

        Args:
            rect: 弧线所在椭圆的外接矩形（浮点数，逻辑像素）
            start_angle: 起始角度（度）
            sweep_angle: 扫过角度（度）
            color: 弧线颜色
            width: 线宽（浮点数，逻辑像素，默认1.0）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: Color, width: float = 1.0):
        """绘制直线

        Args:
            x1, y1: 起点坐标（浮点数，逻辑像素）
            x2, y2: 终点坐标（浮点数，逻辑像素）
            color: 线条颜色
            width: 线宽（浮点数，逻辑像素，默认1.0）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def save(self):
        """保存当前绘图状态

        包括：画笔、画刷、字体、变换等
        应与 restore() 成对使用
        """
        pass

    @abstractmethod
    def restore(self):
        """恢复之前保存的绘图状态

        应与 save() 成对使用
        """
        pass

    @abstractmethod
    def save_clip(self):
        """保存当前裁剪区域"""
        pass

    @abstractmethod
    def clip_rect(self, x: float, y: float, width: float, height: float):
        """设置裁剪矩形区域

        Args:
            x, y: 左上角坐标（逻辑像素，浮点数）
            width, height: 宽高（逻辑像素，浮点数）
        """
        pass

    @abstractmethod
    def restore_clip(self):
        """恢复之前保存的裁剪区域"""
        pass

    @abstractmethod
    def draw_polygon(
        self,
        points: list,
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
    ):
        """绘制多边形

        Args:
            points: 顶点列表，每个元素为 (x, y) 元组（浮点数，逻辑像素）
            fill_color: 填充颜色（可选）
            border_color: 边框颜色（可选）
            border_width: 边框宽度（浮点数，逻辑像素，默认1.0）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def draw_bezier(
        self,
        start: Tuple[float, float],
        control1: Tuple[float, float],
        control2: Tuple[float, float],
        end: Tuple[float, float],
        color: Color,
        width: float = 1.0,
    ):
        """绘制三次贝塞尔曲线

        Args:
            start: 起点坐标 (x, y)（浮点数，逻辑像素）
            control1: 第一个控制点 (x, y)（浮点数，逻辑像素）
            control2: 第二个控制点 (x, y)（浮点数，逻辑像素）
            end: 终点坐标 (x, y)（浮点数，逻辑像素）
            color: 曲线颜色
            width: 线宽（浮点数，逻辑像素，默认1.0）

        Note:
            实现层负责将浮点数转换为平台所需的整数类型
        """
        pass

    @abstractmethod
    def draw_image(self, image_data, rect: Rect, opacity: float = 1.0) -> ImageDrawResult:
        """绘制图像

        Args:
            image_data: 图像数据（平台特定格式，如文件路径、字节流等）
            rect: 绘制区域（浮点数，逻辑像素）
            opacity: 透明度（0.0-1.0，默认1.0完全不透明）

        Returns:
            ``ImageDrawResult``；``ok=False`` 表示解码 / 位图创建 / 绘制目标
            不可用，调用方可回退占位。既有忽略返回值的调用方仍可正常工作。

        Note:
            实现层负责处理图像缩放和透明度
        """
        pass

    @abstractmethod
    def draw_gradient_rect(
        self,
        rect: Rect,
        start_color: Optional[Color] = None,
        end_color: Optional[Color] = None,
        horizontal: bool = True,
        radius: float = 0.0,
        colors: Optional[list] = None,
        angle: Optional[float] = None,
    ):
        """绘制渐变矩形

        Args:
            rect: 矩形区域（浮点数，逻辑像素）
            start_color: 起始颜色
            end_color: 结束颜色
            horizontal: True=水平渐变，False=竖直渐变（默认True）
            radius: 圆角半径（浮点数，逻辑像素，默认0.0表示直角）
            colors: 多色渐变 stop 列表（Color 对象），提供时覆盖 start_color/end_color，
                各 stop 在渐变轴上等距分布
            angle: 渐变方向角度（度数，0=水平向右，90=垂直向下），优先于 horizontal

        Note:
            实现层负责创建渐变画刷
        """
        pass

    @abstractmethod
    def draw_radial_gradient(
        self,
        rect: Rect,
        center_color: Color,
        outer_color: Color,
        center_x_ratio: float = 0.5,
        center_y_ratio: float = 0.5,
    ):
        """绘制径向渐变（椭圆渐变）

        Args:
            rect: 矩形区域（浮点数，逻辑像素）
            center_color: 中心颜色
            outer_color: 外围颜色
            center_x_ratio: 中心点X比例 (0.0-1.0, 默认0.5居中)
            center_y_ratio: 中心点Y比例 (0.0-1.0, 默认0.5居中)

        Note:
            实现层负责创建路径渐变画刷
        """
        pass

    @abstractmethod
    def set_opacity(self, opacity: float):
        """设置全局透明度

        Args:
            opacity: 透明度（0.0-1.0），1.0为完全不透明

        Note:
            影响后续所有绘制操作，应与 save/restore 配合使用
        """
        pass

    @abstractmethod
    def rotate(self, angle: float, center_x: float = 0.0, center_y: float = 0.0):
        """旋转坐标系

        Args:
            angle: 旋转角度（度，顺时针为正）
            center_x: 旋转中心X坐标（浮点数，逻辑像素，默认为原点）
            center_y: 旋转中心Y坐标（浮点数，逻辑像素，默认为原点）

        Note:
            应与 save/restore 配合使用，避免影响其他绘制
        """
        pass

    @abstractmethod
    def translate(self, dx: float, dy: float):
        """平移坐标系

        Args:
            dx: X方向偏移量（浮点数，逻辑像素）
            dy: Y方向偏移量（浮点数，逻辑像素）

        Note:
            应与 save/restore 配合使用
        """
        pass

    @abstractmethod
    def scale(self, sx: float, sy: float):
        """缩放坐标系

        Args:
            sx: X方向缩放比例（1.0为原始大小）
            sy: Y方向缩放比例（1.0为原始大小）

        Note:
            应与 save/restore 配合使用
        """
        pass

    @abstractmethod
    def set_transform(self, a: float, b: float, c: float, d: float, e: float, f: float):
        """直接设置 2D 仿射变换矩阵

        矩阵格式（SVG/D2D 3x2 仿射矩阵）：
            | a  c  e |
            | b  d  f |
            | 0  0  1 |

        点变换：x' = a*x + c*y + e, y' = b*x + d*y + f

        Args:
            a: 水平缩放/旋转
            b: 垂直倾斜/旋转
            c: 水平倾斜/旋转
            d: 垂直缩放/旋转
            e: 水平平移
            f: 垂直平移

        Note:
            应与 save/restore 配合使用
        """
        pass

    @abstractmethod
    def draw_blurred_rect(self, rect: Rect, blur_radius: float, color: Color):
        """绘制模糊矩形（高斯模糊效果）

        Args:
            rect: 矩形区域（浮点数，逻辑像素）
            blur_radius: 模糊半径（逻辑像素，值越大越模糊）
            color: 模糊颜色

        Note:
            - 用于实现阴影、毛玻璃等效果
            - 模糊半径建议范围：2.0-20.0
            - 较大的模糊半径可能影响性能
        """
        pass

    @abstractmethod
    def draw_glow_effect(
        self, center_x: float, center_y: float, radius: float, glow_color: Color, intensity: float = 1.0
    ):
        """绘制发光效果

        Args:
            center_x: 发光中心X坐标（浮点数，逻辑像素）
            center_y: 发光中心Y坐标（浮点数，逻辑像素）
            radius: 发光半径（浮点数，逻辑像素）
            glow_color: 发光颜色
            intensity: 发光强度（0.0-1.0，默认1.0）

        Note:
            - 用于实现按钮悬停光晕、焦点指示器等
            - 内部使用径向渐变实现
            - 应与 save/restore 配合使用
        """
        pass

    @abstractmethod
    def draw_shadow(
        self, rect: Rect, shadow_color: Color, offset_x: float = 2.0, offset_y: float = 2.0, blur_radius: float = 4.0
    ):
        """绘制阴影效果

        Args:
            rect: 目标矩形区域（浮点数，逻辑像素）
            shadow_color: 阴影颜色（建议使用半透明黑色）
            offset_x: 阴影X偏移量（浮点数，逻辑像素，默认2.0）
            offset_y: 阴影Y偏移量（浮点数，逻辑像素，默认2.0）
            blur_radius: 阴影模糊半径（浮点数，逻辑像素，默认4.0）

        Note:
            - 应在绘制实际内容之前调用
            - 阴影会自动应用模糊效果
            - 推荐使用 Color(r=0, g=0, b=0, a=60) 作为阴影颜色
        """
        pass

    @abstractmethod
    def create_path(self) -> "Path":
        """创建路径对象

        Returns:
            Path 对象，可用于构建复杂形状

        Note:
            - 路径可以包含直线、曲线、弧线等
            - 路径可以用于绘制、填充、裁剪
            - 使用后需要调用 path.dispose() 释放资源
        """
        pass

    @abstractmethod
    def draw_path(
        self,
        path: "Path",
        fill_color: Optional[Color] = None,
        border_color: Optional[Color] = None,
        border_width: float = 1.0,
        linecap: Literal["round", "flat", "square"] = "round",
        linejoin: Literal["round", "miter", "bevel"] = "round",
    ):
        """绘制路径

        Args:
            path: Path 对象
            fill_color: 填充颜色（可选）
            border_color: 边框颜色（可选）
            border_width: 边框宽度（浮点数，逻辑像素，默认1.0）
            linecap: 线帽样式 "round" / "flat" / "square"（默认 "round"）
            linejoin: 线连接样式 "round" / "miter" / "bevel"（默认 "round"）
        """
        pass

    @abstractmethod
    def clip_path(self, path: "Path"):
        """使用路径进行裁剪

        Args:
            path: Path 对象，定义裁剪区域

        Note:
            - 应与 save_clip() / restore_clip() 配合使用
            - 支持任意形状的裁剪
        """
        pass

    @property
    def cache_scale(self) -> float:
        """设备相关位图缓存的缩放标识（逻辑像素 → 缓存像素）

        位图缓存按设备像素栅格化，不同 DPI / 自定义缩放下同一份缓存不通用。
        跨设备复用的缓存键（如 ``create_bitmap_cache`` 的 ``cache_id``）必须
        包含该值，否则窗口在异 DPI 显示器间移动后会命中错误尺寸的位图。

        Returns:
            float: 缩放因子（默认 1.0；Windows 后端返回当前设备总缩放）
        """
        return 1.0

    def create_bitmap_cache(self, cache_id, width: float, height: float, draw_fn) -> bool:
        """创建位图缓存

        将绘制操作离屏渲染到位图中，后续通过 draw_bitmap_cache 直接绘制位图，
        避免重复的路径构建和光栅化开销。

        Args:
            cache_id: 缓存唯一标识（如 ('bmp', hash, size, color)）
            width: 缓存位图宽度（逻辑像素）
            height: 缓存位图高度（逻辑像素）
            draw_fn: 绘制回调函数，签名为 draw_fn(ctx: IGraphicsContext)，
                     在离屏上下文中执行实际绘制操作

        Returns:
            bool: 缓存是否创建成功

        Note:
            - 默认实现不缓存，直接返回 False，组件应回退到直接渲染
            - 平台实现可重写此方法以支持离屏渲染
            - 缓存应持久化，直到显式清除或渲染目标失效
        """
        return False

    def draw_bitmap_cache(self, cache_id, rect: "Rect", opacity: float = 1.0) -> bool:
        """绘制缓存的位图

        Args:
            cache_id: 缓存唯一标识（与 create_bitmap_cache 一致）
            rect: 目标绘制区域（逻辑像素）
            opacity: 透明度（0.0~1.0），与 `set_opacity` 的全局透明度相乘

        Returns:
            bool: 是否成功绘制缓存位图，False 表示缓存不存在

        Note:
            - 默认实现返回 False，组件应回退到直接渲染
            - **必须遵守当前绘制变换**（translate / scale / rotate）与全局透明度：
              组件可能在缩放/平移的容器内调用（如通知卡片的展开动画），
              忽略变换会导致位图错位。Windows D2D 后端由渲染目标变换天然满足。
        """
        return False

    def invalidate_bitmap_cache(self, cache_id=None):
        pass

    @abstractmethod
    def dispose(self):
        """释放图形上下文自有的资源

        释放该上下文独占持有的画刷、画笔、字体格式等缓存资源。
        由渲染器管理的共享缓存（跨帧复用）不受此方法影响，
        由渲染器在 cleanup/shutdown 时统一释放。

        Note:
            - 临时上下文（如测量上下文）使用后必须调用此方法
            - begin_paint 返回的上下文由 end_paint 内部管理，无需手动调用
            - 调用后不应再使用该上下文进行任何绘制操作
        """
        pass


class Path(ABC):
    """路径对象抽象接口

    用于构建复杂的矢量图形路径，支持：
    - 直线、曲线、弧线
    - 矩形、椭圆、多边形
    - 贝塞尔曲线

    平台后端必须提供完整实现（如 D2DPath / HeadlessPath）；
    本接口不可直接实例化。
    """

    def __init__(self):
        """初始化路径"""
        pass

    @abstractmethod
    def move_to(self, x: float, y: float):
        """移动当前点到指定位置（不绘制）

        Args:
            x, y: 目标坐标（逻辑像素）
        """
        pass

    @abstractmethod
    def line_to(self, x: float, y: float):
        """从当前点绘制直线到指定位置

        Args:
            x, y: 终点坐标（逻辑像素）
        """
        pass

    @abstractmethod
    def arc_to(self, rect: Rect, start_angle: float, sweep_angle: float):
        """绘制弧线

        Args:
            rect: 弧线所在椭圆的外接矩形
            start_angle: 起始角度（度）
            sweep_angle: 扫过角度（度）
        """
        pass

    @abstractmethod
    def bezier_to(
        self, control1_x: float, control1_y: float, control2_x: float, control2_y: float, end_x: float, end_y: float
    ):
        """绘制三次贝塞尔曲线

        Args:
            control1_x, control1_y: 第一个控制点
            control2_x, control2_y: 第二个控制点
            end_x, end_y: 终点坐标
        """
        pass

    @abstractmethod
    def add_rect(self, rect: Rect, radius: float = 0.0):
        """添加矩形到路径

        Args:
            rect: 矩形区域
            radius: 圆角半径（默认0.0表示直角）；后端在半径超过短边一半时
                自行钳制到 ``min(width, height) / 2``，避免弧段翻转/自交
        """
        pass

    @abstractmethod
    def add_ellipse(self, rect: Rect):
        """添加椭圆到路径

        Args:
            rect: 椭圆的外接矩形
        """
        pass

    @abstractmethod
    def add_polygon(self, points: list):
        """添加多边形到路径

        Args:
            points: 顶点列表，每个元素为 (x, y) 元组
        """
        pass

    @abstractmethod
    def close(self):
        """闭合路径（连接当前点到起点）"""
        pass

    @abstractmethod
    def dispose(self):
        """释放路径资源"""
        pass


class IRenderer(ABC):
    """渲染器抽象接口

    负责管理图形上下文和绘制流程。
    支持双缓冲、DPI缩放等高级特性。
    """

    @abstractmethod
    def begin_paint(self, window_handle) -> IGraphicsContext:
        """开始绘制

        Args:
            window_handle: 窗口句柄（平台特定类型）

        Returns:
            图形上下文对象

        Note:
            Windows实现使用双缓冲，返回内存DC的上下文
        """
        pass

    @abstractmethod
    def end_paint(self, window_handle, context: IGraphicsContext):
        """结束绘制

        Args:
            window_handle: 窗口句柄
            context: 之前begin_paint返回的图形上下文

        Note:
            Windows实现会将内存DC内容复制到屏幕DC
        """
        pass

    # ==================== 分层合成（可选能力，默认单层回退） ====================
    # 分层机制（视觉组的表面生命周期、脏状态记录、脏区合并、部分更新、
    # 重绘调度、合成提呈）由渲染器（平台层）统一管理；UI 层只负责两件事：
    # 1. 帧首经 begin_layered_frame 声明本帧视觉组列表（自底向上，token 不透明）；
    # 2. 内容/布局变化时经 mark_layer_dirty / mark_all_layers_dirty 上报脏 token
    #    与可选脏区提示（组件→视觉组的归因与脏区提示计算属于 UI 语义，
    #    在窗口层完成；合并/裁剪/部分更新/退化判定全部在渲染器内部）。
    # 默认实现（supports_layers=False）保持单层渲染语义；Window 仅在
    # supports_layers=True 时走分层绘制路径（headless 桩与 D2D DC 渲染器零改动）。

    @property
    def supports_layers(self) -> bool:
        """是否支持分层合成渲染

        默认 False = 单层渲染目标（全部内容绘制到一个表面，整窗重绘）。
        支持分层的渲染器应重写为 True，并按本组方法协议工作。
        """
        return False

    def mark_layer_dirty(self, window_handle, layer_token, rect=None):
        """标记某视觉组内容变脏（下次帧仅重绘该组）

        对尚未建立的组调用是安全的 no-op（新建组天然需要首绘）。

        Args:
            window_handle: 窗口句柄
            layer_token: 视觉组 token
            rect: 脏区提示（逻辑像素，窗口客户区坐标；``Rect`` 或 None）。
                None 表示整组失效（须全量重绘）；提供时仅表示"该矩形区域内
                的内容可能变化"——渲染器统一负责脏区合并、部分更新
                （表面 updateRect）与退化整组的判定，调用方无需关心细节。

        渲染器负责把脏标记与脏区累加到下一帧的绘制调度中。
        """
        pass

    def mark_all_layers_dirty(self, window_handle):
        """标记全部视觉组变脏（布局变化/主题切换等全局失效场景）"""
        pass

    def begin_layered_frame(self, window_handle, layer_tokens: list):
        """开始分层帧：声明本帧视觉组列表（自底向上）

        渲染器内部 diff 视觉组集合（新建/销毁/重排表面与视觉节点）、检查
        窗口尺寸变化，并快照脏状态——新建组与脏组的 ``should_paint_layer``
        返回 True。重复传入相同列表应为幂等操作（内部早退）。

        Args:
            layer_tokens: 有序 token 列表（自底向上），``BASE_LAYER`` 恒为第一个
        """
        pass

    def should_paint_layer(self, window_handle, layer_token) -> bool:
        """该视觉组本帧是否需要重绘（渲染器依据内部脏状态/新建状态决定）"""
        return True

    def begin_paint_layer(self, window_handle, layer_token) -> IGraphicsContext:
        """开始绘制指定视觉组，返回该组的图形上下文

        默认实现委托 ``begin_paint``（单层回退，所有组共享同一上下文）。
        分层渲染器应返回绑定到该组表面的上下文。

        Args:
            window_handle: 窗口句柄
            layer_token: 视觉组 token（``BASE_LAYER`` 或浮层组件对象）

        Returns:
            该视觉组的图形上下文对象
        """
        return self.begin_paint(window_handle)

    def end_paint_layer(self, window_handle, layer_token, context: IGraphicsContext):
        """结束指定视觉组的绘制

        默认实现委托 ``end_paint``（单层回退）。分层渲染器应结束该组表面的
        绘制并清除其待重绘状态；帧级提呈由 ``end_layered_frame`` 统一完成。
        """
        self.end_paint(window_handle, context)

    def end_layered_frame(self, window_handle):
        """结束分层帧：提呈本帧全部变更（分层渲染器在此提交合成）

        默认 no-op：单层渲染器已在 ``end_paint`` 中完成呈现。
        分层渲染器应在此统一 Commit（如 DirectComposition 的 Commit）。
        """
        pass

    @abstractmethod
    def invalidate(self, window_handle, rect: Optional[Rect] = None):
        """使区域无效，触发**异步**重绘

        实现方不得同步绘制（如调用 UpdateWindow），帧调度统一由
        SetTimer→WM_TIMER→WM_PAINT 链路负责。

        Args:
            window_handle: 窗口句柄
            rect: 需要重绘的区域（可选，None表示整个客户区）
        """
        pass

    @abstractmethod
    def get_client_rect(self, window_handle) -> Rect:
        """获取客户区矩形

        Args:
            window_handle: 窗口句柄

        Returns:
            客户区矩形（物理像素；UI 层按 DPI 换算为逻辑尺寸）
        """
        pass

    @abstractmethod
    def cleanup(self, window_handle):
        """清理指定窗口的渲染资源

        释放与该窗口绑定的渲染目标、画刷缓存、绘制状态等资源。
        应在窗口销毁或渲染目标需要重建时调用。

        Args:
            window_handle: 窗口句柄

        Note:
            - 此方法为窗口级别的资源清理
            - 与 shutdown() 的区别：shutdown 清理全局资源，cleanup 仅清理指定窗口
        """
        pass

    @abstractmethod
    def shutdown(self):
        """关闭渲染器，释放全局资源

        Note:
            - 渲染器需要释放平台相关资源
            - 应在应用退出时调用
        """
        pass

    @abstractmethod
    def get_performance_stats(self) -> dict:
        """获取渲染性能统计信息

        Returns:
            包含性能指标的字典，例如：
            {
                'fps': float,          # 当前帧率
                'frame_time_ms': float, # 上一帧耗时（毫秒）
                'draw_calls': int      # 绘制调用次数
            }
        """
        pass

    @abstractmethod
    def set_window_scale_factor(self, window_handle, scale: float):
        """
        设置指定窗口的自定义缩放因子

        Args:
            window_handle: 窗口句柄
            scale: 缩放比例，1.0 为原始大小，>1.0 放大，<1.0 缩小

        Note:
            - 此方法由 Window 调用，用于通知渲染层缩放比例变化
            - 渲染层应使用此缩放比例进行 逻辑像素→物理像素 的转换
        """
        pass

    @abstractmethod
    def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
        """
        测量文本尺寸（精确测量）

        Args:
            text: 文本内容
            font: 字体样式

        Returns:
            (width, height) 文本宽度和高度（逻辑像素）

        Note:
            - 这是一个独立于绘制上下文的测量方法
            - 可以在布局阶段安全调用，不会干扰正常的绘制流程
            - 实现层可以使用离屏 Graphics、缓存或其他优化策略
            - 组件不需要关心具体实现细节
        """
        pass

    @abstractmethod
    def measure_image(self, image_data) -> Tuple[float, float]:
        """测量图像自然尺寸（布局阶段安全调用）

        Args:
            image_data: 图像数据（文件路径字符串或字节流）

        Returns:
            (width, height) 图像自然尺寸（逻辑像素，浮点数）；
            无法解码或不支持的数据返回 (0.0, 0.0)

        Note:
            - 由 Image 等组件在 layout 阶段调用以获取固有尺寸
            - 实现层应仅读取图像头/尺寸信息，避免完整解码
            - 实现层应对相同输入做缓存（同一图像每帧调用开销为 O(1)）
        """
        pass

    @abstractmethod
    def create_measure_context(self, window_handle) -> IGraphicsContext:
        """创建用于布局阶段文本测量的图形上下文

        返回一个可在绘制流程之外使用的上下文，供组件在 layout 阶段
        进行精确文本测量。实现层应复用窗口渲染目标或提供离屏上下文。

        Args:
            window_handle: 窗口句柄

        Returns:
            图形上下文对象，可用于 measure_text / measure_text_cumulative

        Note:
            - 使用完毕后必须调用 release_measure_context 释放
            - 此上下文不应用于绘制操作，仅用于测量
            - 实现层可复用窗口 RT，避免重复创建开销
        """
        pass

    @abstractmethod
    def release_measure_context(self, window_handle, context: IGraphicsContext):
        """释放测量上下文

        释放由 create_measure_context 创建的上下文资源。

        Args:
            window_handle: 窗口句柄
            context: create_measure_context 返回的上下文对象

        Note:
            - 与 create_measure_context 必须成对调用
            - 调用后不应再使用该上下文
        """
        pass
