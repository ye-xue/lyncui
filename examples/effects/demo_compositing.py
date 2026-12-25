"""
Opacity / Transform / ClipRect 静态效果包装器演示

这三个组件在 GraphicsContext 层对子组件应用视觉效果，
子组件完全无需修改自身代码。无动画依赖，可独立使用。

演示内容：
  1. Opacity 透明度 - 不同透明度梯度 + 动态调整
  2. Transform 变换 - 平移 / 旋转 / 缩放
  3. ClipRect 裁剪 - 将超出边界的内容裁剪到容器内
"""

from lyncui.core import Color, create_memo, create_signal
from lyncui.ui import Button, Column, Container, ListView, Row, SizedBox, Text, Window
from lyncui.ui.effects import ClipRect, Opacity, Transform


def _hex_color(hex_str: str) -> Color:
    hex_str = hex_str.lstrip("#")
    return Color.from_rgb(int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def _color_box(color: str, text: str, width: int = 110, height: int = 44) -> Container:
    """带颜色背景和居中文字标签的色块，用作效果组件的子组件。"""
    return Container(
        width=width,
        height=height,
        color=_hex_color(color),
        alignment="center",
        child=Text(text=text, font_size=12, strong=True, color=Color.from_rgb(255, 255, 255)),
    )


def create_demo_window():
    # ── Opacity 动态调整状态 ──
    opacity_level, set_opacity_level = create_signal(0.5)
    opacity_label = create_memo(lambda: f"当前透明度: {opacity_level():.2f}")
    opacity_box = Opacity(opacity=0.5, child=_color_box("#409eff", "Opacity"))

    def adjust_opacity(delta):
        new_v = max(0.0, min(1.0, opacity_level() + delta))
        set_opacity_level(new_v)
        opacity_box.opacity = new_v  # 直接改 property，setter 内部 request_repaint

    # ── Transform 旋转状态 ──
    rotation, set_rotation = create_signal(0)
    rotation_label = create_memo(lambda: f"旋转角度: {rotation():.0f}°")
    transform_box = Transform(rotation=0, child=_color_box("#67c23a", "Transform"))

    def spin(delta):
        new_r = (rotation() + delta) % 360
        set_rotation(new_r)
        transform_box.rotation = new_r
        # Transform.rotation 是普通实例属性（非 property），赋值不触发重绘，需手动请求
        transform_box.request_repaint()

    content = Column(
        children=[
            Text(text="静态效果包装器演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="Opacity / Transform / ClipRect 在渲染层应用效果，子组件无需改动", color="info", font_size=14),
            SizedBox(height=30),
            # ═══ 节 1: Opacity ═══
            Text(text="1  Opacity 透明度", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="对子组件应用统一透明度（0.0 完全透明 ~ 1.0 完全不透明）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Opacity(opacity=0.25, child=_color_box("#409eff", "0.25")),
                    SizedBox(width=10),
                    Opacity(opacity=0.5, child=_color_box("#409eff", "0.50")),
                    SizedBox(width=10),
                    Opacity(opacity=0.75, child=_color_box("#409eff", "0.75")),
                    SizedBox(width=10),
                    Opacity(opacity=1.0, child=_color_box("#409eff", "1.00")),
                ]
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="降低透明度", on_click=lambda e: adjust_opacity(-0.1)),
                    SizedBox(width=10),
                    Button(text="提高透明度", on_click=lambda e: adjust_opacity(0.1)),
                    SizedBox(width=10),
                    Text(text=opacity_label, color="primary", font_size=14),
                ]
            ),
            SizedBox(height=10),
            opacity_box,
            SizedBox(height=30),
            # ═══ 节 2: Transform ═══
            Text(text="2  Transform 变换", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="平移 / 旋转 / 缩放，变换原点为组件中心", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Transform(dx=15, dy=8, child=_color_box("#67c23a", "Translate")),
                    SizedBox(width=20),
                    transform_box,
                    SizedBox(width=20),
                    Transform(scale_x=1.3, scale_y=1.3, child=_color_box("#67c23a", "Scale")),
                ]
            ),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="旋转 -15°", on_click=lambda e: spin(-15)),
                    SizedBox(width=10),
                    Button(text="旋转 +15°", on_click=lambda e: spin(15)),
                    SizedBox(width=10),
                    Text(text=rotation_label, color="primary", font_size=14),
                ]
            ),
            SizedBox(height=30),
            # ═══ 节 3: ClipRect ═══
            Text(text="3  ClipRect 裁剪", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="将超出自身边界的内容裁剪掉（下方固定高度容器内有 6 行内容，超出部分被裁剪）", color="info", font_size=12),
            SizedBox(height=15),
            SizedBox(
                width=320,
                height=70,
                child=ClipRect(
                    child=Column(
                        children=[
                            Text(text="第 1 行 - 在裁剪区内", type="success", font_size=14),
                            SizedBox(height=4),
                            Text(text="第 2 行 - 在裁剪区内", type="success", font_size=14),
                            SizedBox(height=4),
                            Text(text="第 3 行 - 在裁剪区内", type="success", font_size=14),
                            SizedBox(height=4),
                            Text(text="第 4 行 - 可能被裁剪", type="warning", font_size=14),
                            SizedBox(height=4),
                            Text(text="第 5 行 - 可能被裁剪", type="warning", font_size=14),
                            SizedBox(height=4),
                            Text(text="第 6 行 - 通常被裁剪", color="danger", font_size=14),
                        ],
                    ),
                ),
            ),
        ],
        spacing=10,
    )

    window = Window(
        title="静态效果包装器演示",
        width=800,
        height=780,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    create_demo_window().run()
