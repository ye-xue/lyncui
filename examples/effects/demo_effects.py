"""
ClipPath / Shadow / Border / Background 绘制型效果器完整演示

这四个效果器基于渲染层原生能力，在不改变子组件树结构的前提下叠加装饰效果：
- Background: 在子组件后方绘制背景（填充 + 圆角 + 可选描边）
- Border:     在子组件内容之上绘制描边（颜色 / 宽度 / 圆角）
- Shadow:     在子组件后方绘制矩形阴影（偏移 + 模糊半径）
- ClipPath:   将子组件裁剪到任意路径形状（builder 在渲染时构建路径）

演示内容：
  1. Background 背景填充
  2. Border 描边
  3. Shadow 阴影（可开关）
  4. ClipPath 任意形状裁剪（圆角矩形 / 椭圆切换）
  5. 组合：Background + Border + Shadow 构建卡片
"""

from lyncui.core import Color, Rect, create_memo, create_signal
from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.control_flow import Show
from lyncui.ui.effects import Background, Border, ClipPath, Shadow


def create_demo_window():
    # 交互状态
    shadow_on, set_shadow_on = create_signal(True)
    clip_circle, set_clip_circle = create_signal(False)

    btn_shadow = create_memo(lambda: "关闭阴影" if shadow_on() else "开启阴影")
    btn_clip = create_memo(lambda: "切换为椭圆" if not clip_circle() else "切换为圆角矩形")

    def toggle_shadow(event):
        set_shadow_on(not shadow_on())

    def toggle_clip(event):
        set_clip_circle(not clip_circle())

    def round_rect_clip(ctx, path):
        path.add_rect(Rect(0, 0, 200, 120), radius=16)

    def ellipse_clip(ctx, path):
        path.add_ellipse(Rect(0, 0, 200, 120))

    def current_clip(ctx, path):
        # builder 在每次渲染时调用，能读到最新的 signal 值
        if clip_circle():
            ellipse_clip(ctx, path)
        else:
            round_rect_clip(ctx, path)

    shadow = Shadow(
        color=Color(0, 0, 0, 80),
        offset_x=3,
        offset_y=3,
        blur_radius=8,
        child=Background(
            color=Color(255, 255, 255, 255),
            radius=8,
            border_color=Color(220, 220, 220, 255),
            border_width=1,
            child=Text(text="带阴影的卡片", font_size=16),
        ),
    )

    content = Column(
        children=[
            Text(text="绘制型效果器完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="Background / Border / Shadow / ClipPath", color="info", font_size=14),
            SizedBox(height=30),
            # 1. Background
            Text(text="1  Background 背景填充", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="在子组件后方绘制背景，支持圆角与可选描边", color="info", font_size=12),
            SizedBox(height=15),
            Background(
                color=Color(230, 243, 255, 255),
                radius=8,
                child=Text(text="浅蓝色背景 + 圆角", font_size=16),
            ),
            SizedBox(height=30),
            # 2. Border
            Text(text="2  Border 描边", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="在子组件内容之上绘制描边，适合给任意内容加边框", color="info", font_size=12),
            SizedBox(height=15),
            Border(
                color=Color(64, 158, 255, 255),
                border_width=2,
                radius=8,
                child=Text(text="蓝色描边 + 圆角", font_size=16),
            ),
            SizedBox(height=30),
            # 3. Shadow
            Text(text="3  Shadow 阴影", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="在子组件后方绘制阴影，支持偏移与模糊半径", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text=btn_shadow, on_click=toggle_shadow),
                    SizedBox(width=10),
                    Text(text="按钮控制阴影开关（Show 切换）", color="info", font_size=12),
                ]
            ),
            SizedBox(height=15),
            Show(
                when=shadow_on,
                builder=lambda: Shadow(
                    color=Color(0, 0, 0, 80),
                    offset_x=3,
                    offset_y=3,
                    blur_radius=6,
                    child=Text(text="带偏移阴影的内容", font_size=16),
                ),
            ),
            Show(
                when=create_memo(lambda: not shadow_on()),
                builder=lambda: Text(text="阴影已关闭（原内容仍显示）", font_size=16),
            ),
            SizedBox(height=30),
            # 4. ClipPath
            Text(text="4  ClipPath 任意形状裁剪", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="将子组件裁剪到任意路径形状，builder 在渲染时构建路径", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text=btn_clip, on_click=toggle_clip),
                ]
            ),
            SizedBox(height=15),
            ClipPath(
                builder=current_clip,
                child=Background(
                    color=Color(103, 194, 58, 255),
                    child=Text(text="被裁剪的内容", font_size=16),
                ),
            ),
            SizedBox(height=30),
            # 5. 组合
            Text(text="5  组合：Background + Border + Shadow 卡片", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="效果器可以任意嵌套组合", color="info", font_size=12),
            SizedBox(height=15),
            shadow,
        ],
        spacing=10,
    )

    window = Window(
        title="绘制型效果器演示",
        width=800,
        height=1100,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("ClipPath / Shadow / Border / Background 绘制型效果器演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. Background 背景填充")
    print("  2. Border 描边")
    print("  3. Shadow 阴影（按钮开关）")
    print("  4. ClipPath 任意形状裁剪（圆角矩形 / 椭圆切换）")
    print("  5. 组合：Background + Border + Shadow 构建卡片")
    print()
    print("提示：Shadow 的阴影可超出组件边界（无裁剪）")
    print("      ClipPath 的命中边界为组件自身矩形（渲染层暂无精确路径命中）")
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
