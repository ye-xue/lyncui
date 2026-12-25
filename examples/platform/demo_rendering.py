"""
完整渲染功能演示
展示 lyncui 渲染系统支持的所有绘图功能
"""

import platform as _platform
import struct

from lyncui import Component, Window
from lyncui.core import Color, Font, Rect
from lyncui.ui import ListView


class CompleteRenderingDemo(Component):
    """完整渲染功能演示组件"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.width = 1200
        self.height = 2970

    def layout(self, constraints):
        return (self.width, self.height)

    def render(self, context):
        """渲染所有功能演示"""
        # 局部坐标模型（§18）：paint() 已统一 translate(offset_x, offset_y)，
        # 渲染直接以组件局部坐标 (0,0) 为原点，不得再次平移（否则滚动会双重位移）

        # ==================== 标题 ====================
        context.draw_text(
            text="Complete Rendering Features Demo",
            rect=Rect(x=50, y=20, width=1100, height=50),
            font=Font(family="Microsoft YaHei", size=24, weight=700),
            color=Color.from_rgb(30, 30, 30),
        )

        context.draw_text(
            text="lyncui Rendering System - All Features Showcase",
            rect=Rect(x=50, y=60, width=1100, height=30),
            font=Font(size=14),
            color=Color.from_rgb(100, 100, 100),
        )

        # ==================== 第1部分：基础形状 ====================
        section_y = 120
        self._draw_section_title(context, "1. Basic Shapes (基础形状)", section_y)
        section_y += 40

        # 矩形
        context.draw_rectangle(
            rect=Rect(x=80, y=section_y, width=100, height=80),
            fill_color=Color.from_rgb(100, 150, 255),
            border_color=Color.from_rgb(50, 100, 200),
            border_width=2.0,
            radius=0.0,
        )
        context.draw_text(
            text="Rectangle",
            rect=Rect(x=80, y=section_y + 90, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 圆角矩形
        context.draw_rectangle(
            rect=Rect(x=220, y=section_y, width=100, height=80),
            fill_color=Color.from_rgb(100, 255, 150),
            border_color=Color.from_rgb(50, 200, 100),
            border_width=2.0,
            radius=15.0,
        )
        context.draw_text(
            text="Rounded Rect",
            rect=Rect(x=220, y=section_y + 90, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 椭圆
        context.draw_ellipse(
            rect=Rect(x=360, y=section_y, width=100, height=80),
            fill_color=Color.from_rgb(255, 200, 100),
            border_color=Color.from_rgb(200, 150, 50),
        )
        context.draw_text(
            text="Ellipse",
            rect=Rect(x=360, y=section_y + 90, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 圆形
        context.draw_ellipse(
            rect=Rect(x=500, y=section_y, width=80, height=80),
            fill_color=Color.from_rgb(255, 100, 100),
            border_color=Color.from_rgb(200, 50, 50),
        )
        context.draw_text(
            text="Circle",
            rect=Rect(x=500, y=section_y + 90, width=80, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 直线
        context.draw_line(
            x1=620, y1=section_y + 10, x2=720, y2=section_y + 70, color=Color.from_rgb(150, 100, 255), width=3.0
        )
        context.draw_text(
            text="Line",
            rect=Rect(x=620, y=section_y + 90, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 弧线
        context.draw_arc(
            rect=Rect(x=760, y=section_y, width=80, height=80),
            start_angle=0,
            sweep_angle=180,
            color=Color.from_rgb(255, 150, 200),
            width=3.0,
        )
        context.draw_text(
            text="Arc",
            rect=Rect(x=760, y=section_y + 90, width=80, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 多边形（三角形）
        triangle_points = [(920, section_y), (970, section_y + 80), (870, section_y + 80)]
        context.draw_polygon(
            points=triangle_points,
            fill_color=Color.from_rgb(100, 255, 255),
            border_color=Color.from_rgb(50, 200, 200),
            border_width=2.0,
        )
        context.draw_text(
            text="Polygon",
            rect=Rect(x=890, y=section_y + 90, width=80, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 贝塞尔曲线
        context.draw_bezier(
            start=(1020, section_y + 40),
            control1=(1050, section_y),
            control2=(1100, section_y + 80),
            end=(1130, section_y + 40),
            color=Color.from_rgb(255, 100, 150),
            width=3.0,
        )
        context.draw_text(
            text="Bezier",
            rect=Rect(x=1040, y=section_y + 90, width=80, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # ==================== 第2部分：文本渲染 ====================
        section_y = 260
        self._draw_section_title(context, "2. Text Rendering (文本渲染)", section_y)
        section_y += 40

        # 不同字体大小
        context.draw_text(
            text="Large Text (24px)",
            rect=Rect(x=80, y=section_y, width=400, height=30),
            font=Font(size=24, weight=700),
            color=Color.from_rgb(30, 30, 30),
        )

        context.draw_text(
            text="Medium Text (16px)",
            rect=Rect(x=80, y=section_y + 35, width=400, height=25),
            font=Font(size=16),
            color=Color.from_rgb(60, 60, 60),
        )

        context.draw_text(
            text="Small Text (12px)",
            rect=Rect(x=80, y=section_y + 65, width=400, height=20),
            font=Font(size=12),
            color=Color.from_rgb(100, 100, 100),
        )

        # 不同字体样式
        context.draw_text(
            text="Bold Text",
            rect=Rect(x=550, y=section_y, width=200, height=25),
            font=Font(size=16, weight=700),
            color=Color.from_rgb(30, 30, 30),
        )

        context.draw_text(
            text="Italic Text",
            rect=Rect(x=550, y=section_y + 30, width=200, height=25),
            font=Font(size=16, italic=True),
            color=Color.from_rgb(30, 30, 30),
        )

        # Emoji 支持
        context.draw_text(
            text="Emoji Support: 💡 🎨 ✨ 🚀",
            rect=Rect(x=80, y=section_y + 100, width=500, height=25),
            font=Font(size=16),
            color=Color.from_rgb(30, 30, 30),
        )

        # 彩色文本
        context.draw_text(
            text="Colored Text",
            rect=Rect(x=80, y=section_y + 135, width=200, height=25),
            font=Font(size=16, weight=700),
            color=Color.from_rgb(0, 120, 215),
        )

        # ==================== 第3部分：渐变填充 ====================
        section_y = 450
        self._draw_section_title(context, "3. Gradients (渐变填充)", section_y)
        section_y += 40

        # 水平线性渐变
        context.draw_gradient_rect(
            rect=Rect(x=80, y=section_y, width=150, height=100),
            start_color=Color.from_rgb(255, 100, 100),
            end_color=Color.from_rgb(100, 100, 255),
            horizontal=True,
            radius=8.0,
        )
        context.draw_text(
            text="Horizontal\nGradient",
            rect=Rect(x=80, y=section_y + 25, width=150, height=50),
            font=Font(size=11, weight=700),
            color=Color.from_rgb(255, 255, 255),
        )

        # 垂直线性渐变
        context.draw_gradient_rect(
            rect=Rect(x=270, y=section_y, width=150, height=100),
            start_color=Color.from_rgb(100, 255, 100),
            end_color=Color.from_rgb(255, 100, 255),
            horizontal=False,
            radius=8.0,
        )
        context.draw_text(
            text="Vertical\nGradient",
            rect=Rect(x=270, y=section_y + 25, width=150, height=50),
            font=Font(size=11, weight=700),
            color=Color.from_rgb(255, 255, 255),
        )

        # 径向渐变
        context.draw_radial_gradient(
            rect=Rect(x=460, y=section_y, width=150, height=100),
            center_color=Color.from_rgb(255, 255, 100),
            outer_color=Color.from_rgb(255, 100, 100),
            center_x_ratio=0.5,
            center_y_ratio=0.5,
        )
        context.draw_text(
            text="Radial\nGradient",
            rect=Rect(x=460, y=section_y + 25, width=150, height=50),
            font=Font(size=11, weight=700),
            color=Color.from_rgb(255, 255, 255),
        )

        # 偏心径向渐变
        context.draw_radial_gradient(
            rect=Rect(x=650, y=section_y, width=150, height=100),
            center_color=Color.from_rgb(100, 255, 255),
            outer_color=Color.from_rgb(0, 100, 200),
            center_x_ratio=0.3,
            center_y_ratio=0.3,
        )
        context.draw_text(
            text="Offset Radial",
            rect=Rect(x=650, y=section_y + 25, width=150, height=50),
            font=Font(size=11, weight=700),
            color=Color.from_rgb(255, 255, 255),
        )

        # ==================== 第4部分：高级效果 ====================
        section_y = 620
        self._draw_section_title(context, "4. Advanced Effects (高级效果)", section_y)
        section_y += 40

        # 阴影效果
        context.draw_shadow(
            rect=Rect(x=80, y=section_y, width=120, height=80),
            shadow_color=Color(r=0, g=0, b=0, a=80),
            offset_x=4.0,
            offset_y=4.0,
            blur_radius=8.0,
        )
        context.draw_rectangle(
            rect=Rect(x=80, y=section_y, width=120, height=80),
            fill_color=Color.from_rgb(255, 255, 255),
            border_color=Color.from_rgb(220, 220, 220),
            radius=6.0,
        )
        context.draw_text(
            text="Shadow",
            rect=Rect(x=80, y=section_y + 25, width=120, height=30),
            font=Font(size=12, weight=700),
            color=Color.from_rgb(60, 60, 60),
        )

        # 模糊效果
        context.draw_blurred_rect(
            rect=Rect(x=240, y=section_y, width=120, height=80),
            blur_radius=8.0,
            color=Color(r=100, g=150, b=255, a=150),
        )
        context.draw_text(
            text="Blur Effect",
            rect=Rect(x=240, y=section_y + 90, width=120, height=20),
            font=Font(size=11),
            color=Color.from_rgb(80, 80, 80),
        )

        # 发光效果
        context.draw_glow_effect(
            center_x=460, center_y=section_y + 40, radius=50, glow_color=Color(r=0, g=120, b=215, a=150), intensity=0.8
        )
        context.draw_ellipse(
            rect=Rect(x=440, y=section_y + 20, width=40, height=40), fill_color=Color.from_rgb(0, 120, 215)
        )
        context.draw_text(
            text="Glow Effect",
            rect=Rect(x=420, y=section_y + 90, width=80, height=20),
            font=Font(size=11),
            color=Color.from_rgb(80, 80, 80),
        )

        # 透明度叠加
        context.draw_rectangle(
            rect=Rect(x=580, y=section_y, width=40, height=40), fill_color=Color(r=255, g=0, b=0, a=128)
        )
        context.draw_rectangle(
            rect=Rect(x=600, y=section_y, width=40, height=40), fill_color=Color(r=0, g=0, b=255, a=128)
        )
        context.draw_text(
            text="Alpha Blend",
            rect=Rect(x=580, y=section_y + 50, width=80, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 全局透明度
        context.draw_rectangle(
            rect=Rect(x=690, y=section_y, width=80, height=80),
            fill_color=Color.from_rgb(100, 200, 100),
            border_color=Color.from_rgb(50, 150, 50),
            radius=4.0,
        )
        context.save()
        context.set_opacity(0.4)
        context.draw_rectangle(
            rect=Rect(x=710, y=section_y + 20, width=80, height=80),
            fill_color=Color.from_rgb(200, 100, 50),
            border_color=Color.from_rgb(150, 70, 30),
            radius=4.0,
        )
        context.restore()
        context.draw_text(
            text="Global\nOpacity",
            rect=Rect(x=690, y=section_y + 90, width=100, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # ==================== 第5部分：路径功能 ====================
        section_y = 780
        self._draw_section_title(context, "5. Path & Vector Graphics (路径与矢量图形)", section_y)
        section_y += 40

        # 自定义路径 - 星形
        path = context.create_path()
        import math

        star_center_x, star_center_y = 140, section_y + 50
        outer_r, inner_r = 40, 20
        star_points = []
        for i in range(10):
            angle = math.pi / 2 + i * math.pi / 5
            r = outer_r if i % 2 == 0 else inner_r
            x = star_center_x + r * math.cos(angle)
            y = star_center_y - r * math.sin(angle)
            star_points.append((x, y))
        path.add_polygon(star_points)
        path.close()
        context.draw_path(
            path=path,
            fill_color=Color.from_rgb(255, 215, 0),
            border_color=Color.from_rgb(200, 150, 0),
            border_width=2.0,
        )
        path.dispose()
        context.draw_text(
            text="Custom Path\n(Star)",
            rect=Rect(x=100, y=section_y + 110, width=80, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 贝塞尔曲线路径
        path = context.create_path()
        path.move_to(280, section_y + 20)
        path.bezier_to(310, section_y, 340, section_y + 80, 370, section_y + 60)
        context.draw_path(path=path, border_color=Color.from_rgb(0, 120, 215), border_width=3.0)
        path.dispose()
        context.draw_text(
            text="Bezier Path",
            rect=Rect(x=280, y=section_y + 110, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 组合路径
        path = context.create_path()
        path.add_rect(Rect(x=440, y=section_y + 20, width=60, height=60))
        path.add_ellipse(Rect(x=510, y=section_y + 20, width=60, height=60))
        context.draw_path(
            path=path,
            fill_color=Color(r=100, g=200, b=255, a=150),
            border_color=Color.from_rgb(0, 100, 200),
            border_width=2.0,
        )
        path.dispose()
        context.draw_text(
            text="Combined Path",
            rect=Rect(x=440, y=section_y + 110, width=130, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 路径裁剪
        context.save_clip()
        clip_path = context.create_path()
        clip_path.add_ellipse(Rect(x=640, y=section_y + 10, width=100, height=100))
        clip_path.close()
        context.clip_path(clip_path)

        # 在裁剪区域内绘制网格
        for i in range(8):
            for j in range(8):
                x = 630 + i * 15
                y = section_y + j * 15
                context.draw_rectangle(
                    rect=Rect(x=x, y=y, width=13, height=13), fill_color=Color.from_rgb(200 + i * 5, 200 + j * 5, 220)
                )
        context.restore_clip()
        clip_path.dispose()

        context.draw_ellipse(
            rect=Rect(x=640, y=section_y + 10, width=100, height=100),
            fill_color=None,
            border_color=Color.from_rgb(0, 120, 215),
        )
        context.draw_text(
            text="Path Clipping",
            rect=Rect(x=640, y=section_y + 120, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 矩形裁剪 (clip_rect)
        row2_y = section_y + 150
        context.save_clip()
        context.clip_rect(80, row2_y, 100, 80)
        for i in range(5):
            for j in range(5):
                cx = 70 + i * 24
                cy = row2_y - 10 + j * 24
                context.draw_rectangle(
                    rect=Rect(x=cx, y=cy, width=20, height=20),
                    fill_color=Color.from_rgb(200, 150 + i * 20, 200 + j * 10),
                )
        context.restore_clip()
        context.draw_rectangle(
            rect=Rect(x=80, y=row2_y, width=100, height=80),
            fill_color=None,
            border_color=Color.from_rgb(150, 0, 150),
            border_width=2.0,
        )
        context.draw_text(
            text="clip_rect",
            rect=Rect(x=80, y=row2_y + 90, width=100, height=20),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 路径直线段 (Path.line_to)
        line_path = context.create_path()
        line_path.move_to(240, row2_y + 70)
        line_path.line_to(250, row2_y + 10)
        line_path.line_to(285, row2_y + 40)
        line_path.line_to(320, row2_y + 5)
        line_path.line_to(330, row2_y + 70)
        context.draw_path(
            path=line_path,
            fill_color=Color(r=100, g=200, b=255, a=120),
            border_color=Color.from_rgb(0, 100, 200),
            border_width=2.0,
            linecap="round",
            linejoin="round",
        )
        line_path.dispose()
        context.draw_text(
            text="Path.line_to\n(Polyline)",
            rect=Rect(x=240, y=row2_y + 90, width=100, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 路径弧线段 (Path.arc_to)
        arc_path = context.create_path()
        arc_path.move_to(410, row2_y + 40)
        arc_path.arc_to(Rect(x=410, y=row2_y, width=60, height=80), 0, 120)
        arc_path.arc_to(Rect(x=470, y=row2_y, width=60, height=80), 180, -140)
        arc_path.arc_to(Rect(x=410, y=row2_y, width=120, height=80), 0, -120)
        context.draw_path(
            path=arc_path,
            fill_color=Color(r=255, g=200, b=100, a=100),
            border_color=Color.from_rgb(200, 120, 0),
            border_width=2.0,
        )
        arc_path.dispose()
        context.draw_text(
            text="Path.arc_to\n(Arc Segments)",
            rect=Rect(x=410, y=row2_y + 90, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 组合：line_to + arc_to
        combo_path = context.create_path()
        combo_path.move_to(680, row2_y + 10)
        combo_path.line_to(720, row2_y + 60)
        combo_path.arc_to(Rect(x=700, y=row2_y + 40, width=80, height=40), 0, -180)
        combo_path.line_to(640, row2_y + 10)
        context.draw_path(
            path=combo_path,
            fill_color=Color(r=150, g=255, b=150, a=140),
            border_color=Color.from_rgb(0, 150, 0),
            border_width=2.0,
        )
        combo_path.dispose()
        context.draw_text(
            text="line+arc\nCombo",
            rect=Rect(x=650, y=row2_y + 90, width=100, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # ==================== 第6部分：坐标变换 ====================
        section_y = 1240
        self._draw_section_title(context, "6. Transformations (坐标变换)", section_y)
        section_y += 40

        # 统一参考矩形参数
        ref_w, ref_h = 80, 80
        ref_radius = 4.0

        # 旋转
        ref_x, ref_y = 100, section_y + 10
        # 参考矩形（虚线边框）
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        context.rotate(45, center_x=ref_x + ref_w / 2, center_y=ref_y + ref_h / 2)
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=Color(r=255, g=150, b=100, a=160),
            border_color=Color.from_rgb(200, 100, 50),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Rotation\n(45°)",
            rect=Rect(x=ref_x, y=section_y + 110, width=60, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 平移
        ref_x, ref_y = 280, section_y + 10
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        context.translate(30, 15)
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=Color(r=100, g=255, b=150, a=160),
            border_color=Color.from_rgb(50, 200, 100),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Translation\n(+30,+15)",
            rect=Rect(x=ref_x, y=section_y + 110, width=80, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 缩放（以参考矩形中心为缩放原点，矩形自然放大1.5倍）
        ref_x, ref_y = 460, section_y + 10
        scale_factor = 1.5
        context.save()
        context.translate(ref_x + ref_w / 2, ref_y + ref_h / 2)
        context.scale(scale_factor, scale_factor)
        context.draw_rectangle(
            rect=Rect(x=-ref_w / 2, y=-ref_h / 2, width=ref_w, height=ref_h),
            fill_color=Color(r=150, g=150, b=255, a=160),
            border_color=Color.from_rgb(100, 100, 200),
            radius=ref_radius,
        )
        context.restore()
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.draw_text(
            text="Scale\n(1.5x)",
            rect=Rect(x=ref_x, y=section_y + 110, width=60, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 组合变换
        ref_x, ref_y = 680, section_y + 10
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        context.translate(ref_x + ref_w / 2, ref_y + ref_h / 2)
        context.rotate(30)
        context.scale(1.2, 0.8)
        context.draw_rectangle(
            rect=Rect(x=-ref_w / 2, y=-ref_h / 2, width=ref_w, height=ref_h),
            fill_color=Color(r=255, g=100, b=200, a=160),
            border_color=Color.from_rgb(200, 50, 150),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Combined\nTransform",
            rect=Rect(x=ref_x, y=section_y + 110, width=80, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # ==================== 第7部分：图像绘制 ====================
        section_y = 1420
        self._draw_section_title(context, "7. Image Drawing (图像绘制)", section_y)
        section_y += 40

        # 从内存字节流绘制图像 (draw_image from bytes)
        image_bytes = _generate_checkerboard_bmp(
            120, 90, 12, Color.from_rgb(50, 130, 220), Color.from_rgb(255, 255, 255)
        )
        context.draw_image(image_data=image_bytes, rect=Rect(x=80, y=section_y, width=120, height=90))
        context.draw_text(
            text="draw_image\n(from bytes)",
            rect=Rect(x=80, y=section_y + 100, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 带透明度的图像绘制 (draw_image with opacity)
        context.draw_image(image_data=image_bytes, rect=Rect(x=240, y=section_y, width=120, height=90), opacity=0.4)
        context.draw_rectangle(
            rect=Rect(x=240, y=section_y, width=120, height=90),
            fill_color=None,
            border_color=Color.from_rgb(50, 130, 220),
            border_width=1.0,
            radius=4.0,
        )
        context.draw_text(
            text="draw_image\n(opacity=0.4)",
            rect=Rect(x=240, y=section_y + 100, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 第二张图像：渐变色条
        gradient_bytes = _generate_gradient_bmp(120, 90, Color.from_rgb(255, 120, 50), Color.from_rgb(50, 50, 200))
        context.draw_image(image_data=gradient_bytes, rect=Rect(x=400, y=section_y, width=120, height=90))
        context.draw_text(
            text="draw_image\n(gradient BMP)",
            rect=Rect(x=400, y=section_y + 100, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 从文件路径加载（如果存在的话）
        test_paths = [
            "test_image.png",
            "test_image.jpg",
        ]
        drawn_from_file = False
        for tp in test_paths:
            import os

            if os.path.exists(tp):
                try:
                    context.draw_image(image_data=tp, rect=Rect(x=560, y=section_y, width=120, height=90))
                    context.draw_text(
                        text=f"draw_image\n(from file:\n{tp})",
                        rect=Rect(x=560, y=section_y + 100, width=130, height=40),
                        font=Font(size=9),
                        color=Color.from_rgb(80, 80, 80),
                    )
                    drawn_from_file = True
                    break
                except Exception:
                    pass
        if not drawn_from_file:
            context.draw_rectangle(
                rect=Rect(x=560, y=section_y, width=120, height=90),
                fill_color=Color.from_rgb(240, 240, 240),
                border_color=Color.from_rgb(180, 180, 180),
                border_width=1.0,
                radius=4.0,
            )
            context.draw_text(
                text="draw_image\n(from file)\n(no file found)",
                rect=Rect(x=565, y=section_y + 10, width=110, height=40),
                font=Font(size=9),
                color=Color.from_rgb(120, 120, 120),
            )

        # ==================== 第8部分：性能优化特性 ====================
        section_y = 1600
        self._draw_section_title(context, "8. Performance Features (性能优化特性)", section_y)
        section_y += 40

        features = [
            ("✓ Double Buffering", "双缓冲 - 防止闪烁"),
            ("✓ Object Caching", "对象缓存 - 画笔/画刷/字体复用"),
            ("✓ Partial Redraw", "局部重绘 - invalidate(rect)"),
            ("✓ DPI Scaling", "DPI 缩放 - 逻辑像素到物理像素"),
            ("✓ Anti-aliasing", "抗锯齿 - 平滑边缘"),
            ("✓ Resource Management", "资源管理 - 自动清理渲染对象"),
        ]

        for i, (title, desc) in enumerate(features):
            y_pos = section_y + i * 35
            context.draw_text(
                text=title,
                rect=Rect(x=80, y=y_pos, width=250, height=25),
                font=Font(size=13, weight=700),
                color=Color.from_rgb(0, 120, 0),
            )
            context.draw_text(
                text=desc,
                rect=Rect(x=350, y=y_pos, width=400, height=25),
                font=Font(size=12),
                color=Color.from_rgb(80, 80, 80),
            )

        # ==================== 第9部分：文本测量 ====================
        section_y = 1850
        self._draw_section_title(context, "9. Text Measurement (文本测量)", section_y)
        section_y += 40

        sample_text = "Hello lyncui!"
        sample_font = Font(family="Microsoft YaHei", size=18, weight=700)

        tw, th = context.measure_text(sample_text, sample_font)
        tw_int, th_int = int(tw), int(th)

        context.draw_rectangle(
            rect=Rect(x=80, y=section_y, width=tw_int + 20, height=th_int + 10),
            fill_color=Color(r=100, g=200, b=255, a=40),
            border_color=Color.from_rgb(0, 120, 215),
            border_width=1.0,
            radius=4.0,
        )
        context.draw_text(
            text=sample_text,
            rect=Rect(x=90, y=section_y + 5, width=tw_int + 10, height=th_int),
            font=sample_font,
            color=Color.from_rgb(0, 80, 160),
        )
        context.draw_text(
            text=f'measure_text: "{sample_text}" → {tw:.0f}x{th:.0f} px',
            rect=Rect(x=80, y=section_y + th_int + 20, width=500, height=20),
            font=Font(size=11),
            color=Color.from_rgb(60, 60, 60),
        )

        cumulative_text = "ABC中文测试"
        cum_font = Font(family="Microsoft YaHei", size=16, weight=700)
        cum_widths = context.measure_text_cumulative(cumulative_text, cum_font)

        cum_x = 80
        cum_y = section_y + 80
        colors_cycle = [
            Color.from_rgb(200, 50, 50),
            Color.from_rgb(50, 150, 50),
            Color.from_rgb(50, 50, 200),
            Color.from_rgb(200, 150, 0),
            Color.from_rgb(150, 0, 150),
            Color.from_rgb(0, 150, 150),
            Color.from_rgb(200, 100, 50),
            Color.from_rgb(100, 100, 100),
        ]
        for i, ch in enumerate(cumulative_text):
            cw = int(cum_widths[i + 1] - cum_widths[i])
            ch_x = int(cum_x + cum_widths[i])
            context.draw_rectangle(
                rect=Rect(x=ch_x, y=cum_y, width=int(cw), height=28),
                fill_color=Color.from_rgba(
                    colors_cycle[i % len(colors_cycle)].r,
                    colors_cycle[i % len(colors_cycle)].g,
                    colors_cycle[i % len(colors_cycle)].b,
                    60,
                ),
                border_color=Color.from_rgba(
                    colors_cycle[i % len(colors_cycle)].r,
                    colors_cycle[i % len(colors_cycle)].g,
                    colors_cycle[i % len(colors_cycle)].b,
                    180,
                ),
                border_width=1.0,
            )
            context.draw_text(
                text=ch,
                rect=Rect(x=ch_x, y=cum_y + 2, width=int(cw), height=24),
                font=cum_font,
                color=colors_cycle[i % len(colors_cycle)],
            )
        context.draw_text(
            text="measure_text_cumulative: each char width → colored background",
            rect=Rect(x=80, y=cum_y + 35, width=600, height=20),
            font=Font(size=11),
            color=Color.from_rgb(60, 60, 60),
        )

        cum_parts = ", ".join(
            [f"'{cumulative_text[i]}'={cum_widths[i + 1] - cum_widths[i]:.0f}" for i in range(len(cumulative_text))]
        )
        context.draw_text(
            text=f"Widths: {cum_parts}",
            rect=Rect(x=80, y=cum_y + 60, width=1000, height=20),
            font=Font(size=10),
            color=Color.from_rgb(100, 100, 100),
        )

        # ==================== 第10部分：描边样式与路径特性 ====================
        section_y = 2080
        self._draw_section_title(context, "10. Stroke Styles & Path Features (描边样式与路径特性)", section_y)
        section_y += 40

        # 虚线矩形 (draw_rectangle with dash=True)
        context.draw_rectangle(
            rect=Rect(x=80, y=section_y, width=100, height=80),
            fill_color=Color.from_rgb(240, 240, 255),
            border_color=Color.from_rgb(50, 100, 200),
            border_width=2.0,
            radius=6.0,
            dash=True,
        )
        context.draw_text(
            text="Dashed Rect\n(dash=True)",
            rect=Rect(x=80, y=section_y + 90, width=100, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 实线矩形对比 (dash=False)
        context.draw_rectangle(
            rect=Rect(x=200, y=section_y, width=100, height=80),
            fill_color=Color.from_rgb(240, 255, 240),
            border_color=Color.from_rgb(50, 200, 100),
            border_width=2.0,
            radius=6.0,
            dash=False,
        )
        context.draw_text(
            text="Solid Rect\n(dash=False)",
            rect=Rect(x=200, y=section_y + 90, width=100, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 线帽样式 (linecap: flat / square / round)
        cap_styles = [("flat", "Flat"), ("square", "Square"), ("round", "Round")]
        for i, (cap, label) in enumerate(cap_styles):
            x_pos = 360 + i * 130
            cap_path = context.create_path()
            cap_path.move_to(x_pos, section_y + 30)
            cap_path.line_to(x_pos + 100, section_y + 30)
            context.draw_path(
                path=cap_path,
                border_color=Color.from_rgb(200, 50, 50),
                border_width=14.0,
                linecap=cap,
            )
            cap_path.dispose()
            # 参考线（细线标注两端位置）
            context.draw_line(
                x1=x_pos, y1=section_y + 10, x2=x_pos, y2=section_y + 55,
                color=Color.from_rgb(180, 180, 180), width=1.0,
            )
            context.draw_line(
                x1=x_pos + 100, y1=section_y + 10, x2=x_pos + 100, y2=section_y + 55,
                color=Color.from_rgb(180, 180, 180), width=1.0,
            )
            context.draw_text(
                text=f"linecap\n{label}",
                rect=Rect(x=x_pos - 10, y=section_y + 60, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

        # 线连接样式 (linejoin: miter / bevel / round)
        row2_y = section_y + 150
        join_styles = [("miter", "Miter"), ("bevel", "Bevel"), ("round", "Round")]
        for i, (join, label) in enumerate(join_styles):
            x_pos = 80 + i * 140
            join_path = context.create_path()
            join_path.move_to(x_pos, row2_y + 60)
            join_path.line_to(x_pos + 60, row2_y + 10)
            join_path.line_to(x_pos + 120, row2_y + 60)
            context.draw_path(
                path=join_path,
                border_color=Color.from_rgb(50, 150, 50),
                border_width=10.0,
                linejoin=join,
            )
            join_path.dispose()
            context.draw_text(
                text=f"linejoin\n{label}",
                rect=Rect(x=x_pos, y=row2_y + 80, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

        # 圆角矩形路径 (Path.add_rect with radius)
        rr_path = context.create_path()
        rr_path.add_rect(Rect(x=560, y=row2_y, width=120, height=80), radius=20.0)
        context.draw_path(
            path=rr_path,
            fill_color=Color.from_rgb(255, 220, 150),
            border_color=Color.from_rgb(200, 150, 50),
            border_width=2.0,
        )
        rr_path.dispose()
        context.draw_text(
            text="add_rect\n(radius=20)",
            rect=Rect(x=560, y=row2_y + 90, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 对比：直角矩形路径 (radius=0)
        sr_path = context.create_path()
        sr_path.add_rect(Rect(x=720, y=row2_y, width=120, height=80), radius=0.0)
        context.draw_path(
            path=sr_path,
            fill_color=Color.from_rgb(220, 255, 220),
            border_color=Color.from_rgb(100, 200, 100),
            border_width=2.0,
        )
        sr_path.dispose()
        context.draw_text(
            text="add_rect\n(radius=0)",
            rect=Rect(x=720, y=row2_y + 90, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # 不同 radius 值对比
        for i, r in enumerate([5.0, 10.0, 30.0]):
            x_pos = 900 + i * 100
            p = context.create_path()
            p.add_rect(Rect(x=x_pos, y=row2_y, width=80, height=80), radius=r)
            context.draw_path(
                path=p,
                fill_color=Color.from_rgb(200, 220, 255),
                border_color=Color.from_rgb(80, 120, 200),
                border_width=1.5,
            )
            p.dispose()
            context.draw_text(
                text=f"r={int(r)}",
                rect=Rect(x=x_pos, y=row2_y + 90, width=80, height=20),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

        # ==================== 第11部分：矩阵变换 ====================
        section_y = 2400
        self._draw_section_title(context, "11. Matrix Transform (矩阵变换 set_transform)", section_y)
        section_y += 40

        # set_transform: 倾斜/剪切变换 (shear)
        ref_x, ref_y = 100, section_y + 10
        ref_w, ref_h = 80, 80
        ref_radius = 4.0
        # 参考矩形（虚线）
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        # shear matrix: x' = x + 0.4*y, y' = y
        # | a  c  e |   | 1    0.4  0 |
        # | b  d  f | = | 0    1    0 |
        context.set_transform(1.0, 0.0, 0.4, 1.0, 0.0, 0.0)
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=Color(r=255, g=180, b=100, a=160),
            border_color=Color.from_rgb(200, 130, 50),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Shear\n(set_transform)",
            rect=Rect(x=ref_x - 10, y=section_y + 110, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # set_transform: 旋转30度 (通过矩阵)
        import math as _math
        ref_x, ref_y = 300, section_y + 10
        angle_rad = _math.radians(30)
        cos_a, sin_a = _math.cos(angle_rad), _math.sin(angle_rad)
        cx, cy = ref_x + ref_w / 2, ref_y + ref_h / 2
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        # 旋转矩阵 + 平移到中心：先平移使中心到原点，旋转，再平移回去
        # | cos  -sin  cx - cos*cx + sin*cy |
        # | sin   cos  cy - sin*cx - cos*cy |
        e = cx - cos_a * cx + sin_a * cy
        f = cy - sin_a * cx - cos_a * cy
        context.set_transform(cos_a, sin_a, -sin_a, cos_a, e, f)
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=Color(r=100, g=200, b=255, a=160),
            border_color=Color.from_rgb(50, 150, 220),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Rotate 30°\n(via matrix)",
            rect=Rect(x=ref_x - 10, y=section_y + 110, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # set_transform: 缩放+平移
        ref_x, ref_y = 500, section_y + 10
        scale_x, scale_y = 1.3, 0.7
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        context.set_transform(scale_x, 0.0, 0.0, scale_y, ref_x * (1 - scale_x), ref_y * (1 - scale_y))
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=Color(r=200, g=150, b=255, a=160),
            border_color=Color.from_rgb(150, 100, 220),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text=f"Scale\n({scale_x}x,{scale_y}y)",
            rect=Rect(x=ref_x - 10, y=section_y + 110, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # set_transform: 镜像翻转 (水平翻转)
        ref_x, ref_y = 700, section_y + 10
        context.draw_text(
            text="A",
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            font=Font(size=48, weight=700),
            color=Color.from_rgb(200, 60, 60),
        )
        context.save()
        # 水平镜像: x' = -x + 2*ref_x + ref_w
        mirror_x = ref_x + ref_w
        context.set_transform(-1.0, 0.0, 0.0, 1.0, mirror_x + ref_w, 0.0)
        context.draw_text(
            text="A",
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            font=Font(size=48, weight=700),
            color=Color.from_rgb(50, 150, 50),
        )
        context.restore()
        context.draw_text(
            text="Mirror\n(horizontal)",
            rect=Rect(x=ref_x - 10, y=section_y + 110, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # set_transform: 组合变换 (旋转+缩放+平移)
        ref_x, ref_y = 900, section_y + 10
        context.draw_rectangle(
            rect=Rect(x=ref_x, y=ref_y, width=ref_w, height=ref_h),
            fill_color=None,
            border_color=Color.from_rgb(200, 60, 60),
            border_width=1.5,
            radius=ref_radius,
            dash=True,
        )
        context.save()
        # 先平移到中心
        context.translate(ref_x + ref_w / 2, ref_y + ref_h / 2)
        # 用矩阵做旋转20度+缩放1.2
        angle2 = _math.radians(20)
        cos2, sin2 = _math.cos(angle2), _math.sin(angle2)
        context.set_transform(cos2 * 1.2, sin2 * 1.2, -sin2 * 1.2, cos2 * 1.2, 0.0, 0.0)
        context.draw_rectangle(
            rect=Rect(x=-ref_w / 2, y=-ref_h / 2, width=ref_w, height=ref_h),
            fill_color=Color(r=255, g=100, b=200, a=160),
            border_color=Color.from_rgb(200, 50, 150),
            radius=ref_radius,
        )
        context.restore()
        context.draw_text(
            text="Combined\n(rotate+scale)",
            rect=Rect(x=ref_x - 10, y=section_y + 110, width=120, height=30),
            font=Font(size=10),
            color=Color.from_rgb(80, 80, 80),
        )

        # ==================== 第12部分：位图缓存 ====================
        section_y = 2620
        self._draw_section_title(context, "12. Bitmap Cache (位图缓存 create/draw/invalidate)", section_y)
        section_y += 40

        # create_bitmap_cache: 将复杂绘制离屏渲染到缓存位图
        cache_id = ("demo", "star_badge", 120, 80)

        def _draw_badge(ctx):
            """在离屏上下文中绘制一个徽章图形"""
            import math as _m
            # 背景
            ctx.draw_gradient_rect(
                rect=Rect(x=0, y=0, width=120, height=80),
                start_color=Color.from_rgb(70, 130, 220),
                end_color=Color.from_rgb(30, 80, 180),
                horizontal=False,
                radius=10.0,
            )
            # 星形
            p = ctx.create_path()
            cx, cy = 60, 40
            outer_r, inner_r = 25, 12
            pts = []
            for i in range(10):
                ang = _m.pi / 2 + i * _m.pi / 5
                r = outer_r if i % 2 == 0 else inner_r
                pts.append((cx + r * _m.cos(ang), cy - r * _m.sin(ang)))
            p.add_polygon(pts)
            p.close()
            ctx.draw_path(
                path=p,
                fill_color=Color.from_rgb(255, 215, 0),
                border_color=Color.from_rgb(200, 150, 0),
                border_width=1.5,
            )
            p.dispose()
            # 文字
            ctx.draw_text(
                text="CACHED",
                rect=Rect(x=10, y=55, width=100, height=20),
                font=Font(size=11, weight=700),
                color=Color.from_rgb(255, 255, 255),
            )

        cache_created = False
        try:
            cache_created = context.create_bitmap_cache(cache_id, 120, 80, _draw_badge)
            print(f"[demo_rendering] create_bitmap_cache -> {cache_created}")
        except Exception as e:
            print(f"[demo_rendering] create_bitmap_cache exception: {e}")

        if cache_created:
            # draw_bitmap_cache: 直接绘制缓存位图（多次复用，不同透明度）
            drawn1 = context.draw_bitmap_cache(cache_id, rect=Rect(x=80, y=section_y, width=120, height=80), opacity=1.0)
            context.draw_text(
                text=f"draw_bitmap_cache\n(opacity=1.0) [{'OK' if drawn1 else 'FAIL'}]",
                rect=Rect(x=80, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

            context.draw_bitmap_cache(cache_id, rect=Rect(x=240, y=section_y, width=120, height=80), opacity=0.5)
            context.draw_text(
                text="draw_bitmap_cache\n(opacity=0.5)",
                rect=Rect(x=240, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

            # 缩放绘制缓存
            context.draw_bitmap_cache(cache_id, rect=Rect(x=400, y=section_y, width=180, height=120), opacity=0.8)
            context.draw_text(
                text="draw_bitmap_cache\n(scaled 1.5x)",
                rect=Rect(x=400, y=section_y + 130, width=180, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

            # 直接绘制对比（无缓存，每次重建路径）
            self._draw_badge_wrapper(context, 620, section_y)
            context.draw_text(
                text="Direct render\n(no cache, rebuilt)",
                rect=Rect(x=620, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

            # invalidate_bitmap_cache: 清除指定缓存
            context.draw_bitmap_cache(cache_id, rect=Rect(x=800, y=section_y, width=120, height=80), opacity=1.0)
            context.draw_text(
                text="Before invalidate\n(same cache_id)",
                rect=Rect(x=800, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(80, 80, 80),
            )

            context.invalidate_bitmap_cache(cache_id)
            # 清除后再次尝试绘制，应返回 False（回退说明）
            drawn_after = context.draw_bitmap_cache(cache_id, rect=Rect(x=960, y=section_y, width=120, height=80), opacity=1.0)
            if not drawn_after:
                context.draw_rectangle(
                    rect=Rect(x=960, y=section_y, width=120, height=80),
                    fill_color=Color.from_rgb(245, 245, 245),
                    border_color=Color.from_rgb(200, 200, 200),
                    border_width=1.0,
                    radius=6.0,
                )
                context.draw_text(
                    text="After invalidate\n(cache cleared)\ndraw -> False",
                    rect=Rect(x=965, y=section_y + 15, width=110, height=50),
                    font=Font(size=10),
                    color=Color.from_rgb(150, 150, 150),
                )
        else:
            # 回退：缓存不可用时直接绘制，并标注说明
            self._draw_badge_wrapper(context, 80, section_y)
            context.draw_text(
                text="Direct render\n(cache unavailable)",
                rect=Rect(x=80, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(200, 100, 100),
            )

            self._draw_badge_wrapper(context, 240, section_y)
            context.draw_text(
                text="Direct render\n(no cache)",
                rect=Rect(x=240, y=section_y + 90, width=120, height=30),
                font=Font(size=10),
                color=Color.from_rgb(200, 100, 100),
            )

            self._draw_badge_wrapper(context, 400, section_y)
            context.draw_text(
                text="Direct render\n(scaled, no cache)",
                rect=Rect(x=400, y=section_y + 90, width=180, height=30),
                font=Font(size=10),
                color=Color.from_rgb(200, 100, 100),
            )

            context.draw_text(
                text="create_bitmap_cache returned False — showing direct render fallback",
                rect=Rect(x=620, y=section_y + 20, width=500, height=30),
                font=Font(size=12, weight=700),
                color=Color.from_rgb(200, 100, 100),
            )
            context.draw_text(
                text="(bitmap cache may be unsupported on this render target configuration)",
                rect=Rect(x=620, y=section_y + 45, width=500, height=20),
                font=Font(size=11),
                color=Color.from_rgb(150, 150, 150),
            )

        # clear() 说明
        row2_y = section_y + 150
        context.draw_rectangle(
            rect=Rect(x=50, y=row2_y, width=1100, height=50),
            fill_color=Color(r=255, g=200, b=0, a=15),
            border_color=Color.from_rgb(255, 200, 0),
            border_width=1.0,
            radius=4.0,
        )
        context.draw_text(
            text="Note: clear(color) clears the entire render target — used at frame start",
            rect=Rect(x=70, y=row2_y + 5, width=900, height=20),
            font=Font(size=12, weight=700),
            color=Color.from_rgb(180, 130, 0),
        )
        context.draw_text(
            text="to set background color; not called within components to avoid wiping other content.",
            rect=Rect(x=70, y=row2_y + 25, width=900, height=20),
            font=Font(size=12),
            color=Color.from_rgb(180, 130, 0),
        )

        # ==================== 总结 ====================
        section_y = 2870
        context.draw_rectangle(
            rect=Rect(x=50, y=section_y, width=1100, height=60),
            fill_color=Color(r=0, g=120, b=215, a=20),
            border_color=Color.from_rgb(0, 120, 215),
            border_width=2.0,
            radius=8.0,
        )

        renderer = self.renderer
        if renderer is None:
            renderer_name = "Unknown"
        else:
            renderer_name = type(renderer).__name__
            if renderer_name.endswith("Renderer"):
                renderer_name = renderer_name[: -len("Renderer")]
        os_name = _platform.system()
        summary_text = f"Total Features: 50+ | Coverage: 100% | Platform: {os_name} {renderer_name}"

        context.draw_text(
            text=summary_text,
            rect=Rect(x=80, y=section_y + 15, width=1000, height=25),
            font=Font(size=14, weight=700),
            color=Color.from_rgb(0, 120, 215),
        )

    def _draw_section_title(self, context, title, y):
        """绘制章节标题"""
        context.draw_rectangle(
            rect=Rect(x=50, y=y - 5, width=1100, height=35), fill_color=Color(r=0, g=120, b=215, a=15), radius=4.0
        )
        context.draw_text(
            text=title,
            rect=Rect(x=70, y=y, width=1000, height=25),
            font=Font(size=16, weight=700),
            color=Color.from_rgb(0, 100, 180),
        )

    @staticmethod
    def _draw_badge_wrapper(context, x, y):
        """在指定位置直接绘制徽章（无缓存对比用）"""
        import math as _m

        context.save()
        context.translate(x, y)
        context.draw_gradient_rect(
            rect=Rect(x=0, y=0, width=120, height=80),
            start_color=Color.from_rgb(70, 130, 220),
            end_color=Color.from_rgb(30, 80, 180),
            horizontal=False,
            radius=10.0,
        )
        p = context.create_path()
        cx, cy = 60, 40
        outer_r, inner_r = 25, 12
        pts = []
        for i in range(10):
            ang = _m.pi / 2 + i * _m.pi / 5
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((cx + r * _m.cos(ang), cy - r * _m.sin(ang)))
        p.add_polygon(pts)
        p.close()
        context.draw_path(
            path=p,
            fill_color=Color.from_rgb(255, 215, 0),
            border_color=Color.from_rgb(200, 150, 0),
            border_width=1.5,
        )
        p.dispose()
        context.draw_text(
            text="CACHED",
            rect=Rect(x=10, y=55, width=100, height=20),
            font=Font(size=11, weight=700),
            color=Color.from_rgb(255, 255, 255),
        )
        context.restore()


def _generate_checkerboard_bmp(width, height, cell_size, color1, color2):
    """生成棋盘格 BMP 图像字节

    Args:
        width: 图像宽度
        height: 图像高度
        cell_size: 格子大小
        color1, color2: 两种颜色 (Color 对象)
    """
    row_padded = (width * 3 + 3) // 4 * 4
    pixel_data = bytearray()

    for y in range(height):
        row = bytearray()
        for x in range(width):
            cx = x // cell_size
            cy = y // cell_size
            c = color1 if (cx + cy) % 2 == 0 else color2
            row.extend([c.b, c.g, c.r])
        row.extend(b"\x00" * (row_padded - width * 3))
        pixel_data = row + pixel_data

    file_size = 14 + 40 + len(pixel_data)
    header = struct.pack("<HIHHI", 0x4D42, file_size, 0, 0, 14 + 40)
    info = struct.pack("<IIIHHIIIIII", 40, width, height, 1, 24, 0, len(pixel_data), 2835, 2835, 0, 0)

    return bytes(header + info + pixel_data)


def _generate_gradient_bmp(width, height, color_left, color_right):
    """生成水平渐变 BMP 图像字节"""
    row_padded = (width * 3 + 3) // 4 * 4
    pixel_data = bytearray()

    for y in range(height):
        row = bytearray()
        for x in range(width):
            t = x / max(width - 1, 1)
            r = int(color_left.r + (color_right.r - color_left.r) * t)
            g = int(color_left.g + (color_right.g - color_left.g) * t)
            b = int(color_left.b + (color_right.b - color_left.b) * t)
            row.extend([b, g, r])
        row.extend(b"\x00" * (row_padded - width * 3))
        pixel_data = row + pixel_data

    file_size = 14 + 40 + len(pixel_data)
    header = struct.pack("<HIHHI", 0x4D42, file_size, 0, 0, 14 + 40)
    info = struct.pack("<IIIHHIIIIII", 40, width, height, 1, 24, 0, len(pixel_data), 2835, 2835, 0, 0)

    return bytes(header + info + pixel_data)


def main():
    """运行完整演示"""
    print("=" * 80)
    print("Complete Rendering Features Demo")
    print("=" * 80)
    print("\nShowcasing all rendering features:")
    print("  1. Basic Shapes (rectangle, ellipse, line, arc, polygon, bezier)")
    print("  2. Text Rendering (fonts, sizes, styles, emoji)")
    print("  3. Gradients (linear, radial, offset)")
    print("  4. Advanced Effects (shadow, blur, glow, alpha blend, set_opacity)")
    print("  5. Path & Vector Graphics (custom paths, clipping, clip_rect, line_to, arc_to)")
    print("  6. Transformations (rotate, translate, scale)")
    print("  7. Image Drawing (from bytes, opacity, from file, gradient BMP)")
    print("  8. Performance Features (buffering, caching, DPI)")
    print("  9. Text Measurement (measure_text, measure_text_cumulative)")
    print(" 10. Stroke Styles & Path Features (dash, linecap, linejoin, add_rect radius)")
    print(" 11. Matrix Transform (set_transform: shear, rotate, scale, mirror)")
    print(" 12. Bitmap Cache (create_bitmap_cache, draw_bitmap_cache, invalidate, clear)")
    print("=" * 80)

    demo = CompleteRenderingDemo()

    window = Window(
        title="Complete Rendering Demo - All Features",
        width=1200,
        height=900,
        child=ListView(child=demo, scrollbar_mode="thumb_only", scroll_direction="vertical"),
    )

    window.run()


if __name__ == "__main__":
    main()
