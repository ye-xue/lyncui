"""
声明式动画演示

Part 1 — AnimatedProps 属性驱动隐式动画
  包裹效果/容器组件，属性目标变化时自动执行动画：
  - opacity：透明度动画
  - dx/dy：位移动画
  - scale_x/scale_y：缩放动画
  - preferred_width/preferred_height/bg_color：尺寸/颜色动画
  - Align.alignment：对齐位置动画
  - Padding.padding：内边距动画
  - Transform.rotation：旋转动画

Part 2 — 过渡动画（AnimatedProps 组合，替代已废弃的 *Transition 组件）
  - 淡入淡出：AnimatedProps(opacity) + Opacity
  - 缩放出现/消失：AnimatedProps(scale_x/scale_y) + Transform
  - 滑动出现/消失：AnimatedProps(dx/dy) + Transform

Part 3 — 合成层动画
  统一使用 AnimatedProps 包裹效果组件：
  - Opacity：透明度呼吸 0.2 ↔ 1.0
  - Transform：旋转 0° → 360°
  - ClipRect：水平揭示（reveal）

所有演示内容均由 Container / Column 组合构建，不自定义组件手写 render。
"""

from typing import Callable, Tuple

from lyncui import Button, Column, Container, ListView, Padding, Row, SizedBox, Text, Window
from lyncui.core import Color
from lyncui.ui.display.animated_props import AnimatedProps
from lyncui.ui.effects import ClipRect, Opacity, Transform
from lyncui.ui.layouts.align import Align, Alignment


def _color_box(color: str, text: str, width: int = 100, height: int = 40, font_size: int = 10) -> Container:
    return Container(
        width=width,
        height=height,
        color=Color.from_hex(color),
        alignment="center",
        child=Text(text, font_size=font_size, strong=True, color=Color(255, 255, 255)),
    )


# ═══════════════════════════════════════════════════════════
#  Part 1: AnimatedProps 属性驱动隐式动画
# ═══════════════════════════════════════════════════════════


def _implicit_demo() -> Tuple[Container, Callable[[], None]]:
    """Part 1 演示区：七种可动画属性，返回 (容器, 切换函数)。"""
    anim_opacity = AnimatedProps(
        opacity=1.0,
        duration=0.5,
        child=Opacity(child=_color_box("#409eff", "Opacity")),
    )
    anim_position = AnimatedProps(
        dx=0,
        dy=0,
        duration=0.5,
        child=Transform(child=_color_box("#67c23a", "Position")),
    )
    anim_scale = AnimatedProps(
        scale_x=1.0,
        scale_y=1.0,
        duration=0.5,
        child=Transform(child=_color_box("#e6a23c", "Scale")),
    )
    anim_container = AnimatedProps(
        preferred_width=100,
        preferred_height=40,
        bg_color=Color(64, 158, 255),
        duration=0.5,
        child=Container(
            width=100,
            height=40,
            color=Color(64, 158, 255),
            alignment="center",
            child=Text("Container", font_size=10, strong=True),
        ),
    )
    anim_align = AnimatedProps(
        alignment=Alignment(-1.0, -1.0),
        duration=0.5,
        child=Align(
            alignment=Alignment(-1.0, -1.0),
            child=Container(width=60, height=30, color=Color(64, 158, 255)),
        ),
    )
    anim_padding = AnimatedProps(
        padding=(5, 5, 5, 5),
        duration=0.5,
        child=Padding(
            padding=(5, 5, 5, 5),
            child=Container(width=120, height=30, color=Color(103, 194, 58)),
        ),
    )
    anim_rotation = AnimatedProps(
        rotation=0,
        duration=0.5,
        child=Transform(
            rotation=0,
            child=Container(width=40, height=40, color=Color(230, 162, 60)),
        ),
    )

    def toggle() -> None:
        opacity_target = anim_opacity.targets["opacity"]
        anim_opacity.update(opacity=0.3 if opacity_target > 0.5 else 1.0)

        dx_target = anim_position.targets["dx"]
        anim_position.update(dx=80 if dx_target < 40 else 0)

        scale_target = anim_scale.targets["scale_x"]
        anim_scale.update(
            scale_x=1.5 if scale_target < 1.2 else 1.0,
            scale_y=1.5 if scale_target < 1.2 else 1.0,
        )

        width_target = anim_container.targets["preferred_width"]
        if width_target < 120:
            anim_container.update(
                preferred_width=200,
                preferred_height=60,
                bg_color=Color(230, 162, 60),
            )
        else:
            anim_container.update(
                preferred_width=100,
                preferred_height=40,
                bg_color=Color(64, 158, 255),
            )

        align_target = anim_align.targets["alignment"]
        anim_align.update(
            alignment=Alignment(1.0, 1.0) if align_target == Alignment(-1.0, -1.0) else Alignment(-1.0, -1.0)
        )

        padding_target = anim_padding.targets["padding"]
        anim_padding.update(padding=(30, 20, 30, 20) if padding_target == (5, 5, 5, 5) else (5, 5, 5, 5))

        rotation_target = anim_rotation.targets["rotation"]
        anim_rotation.update(rotation=90 if rotation_target == 0 else 0)

    container = Container(
        width=450,
        padding=(20, 10, 20, 10),
        child=Column(
            children=[
                anim_opacity,
                anim_position,
                anim_scale,
                anim_container,
                anim_align,
                anim_padding,
                anim_rotation,
            ],
            spacing=6,
            cross_axis_align="start",
        ),
    )
    return container, toggle


# ═══════════════════════════════════════════════════════════
#  Part 2: 过渡动画 — AnimatedProps 组合
# ═══════════════════════════════════════════════════════════


def _transition_demo() -> Tuple[Container, Callable[[], None]]:
    """Part 2 演示区：挂载时播放入场过渡，按钮切换显隐，返回 (容器, 切换函数)。"""
    shown = {"value": True}

    fade = AnimatedProps(
        opacity=1.0,
        duration=0.5,
        animate_on_mount=True,
        child=Opacity(opacity=0.0, child=_color_box("#409eff", "Fade", width=120, height=50, font_size=12)),
    )
    scale = AnimatedProps(
        scale_x=1.0,
        scale_y=1.0,
        duration=0.5,
        animate_on_mount=True,
        child=Transform(
            scale_x=0.0,
            scale_y=0.0,
            child=_color_box("#67c23a", "Scale", width=120, height=50, font_size=12),
        ),
    )
    slide_left = AnimatedProps(
        dx=0.0,
        duration=0.5,
        animate_on_mount=True,
        child=Transform(dx=-120.0, child=_color_box("#e6a23c", "Slide Left", width=120, height=50, font_size=12)),
    )
    slide_right = AnimatedProps(
        dx=0.0,
        duration=0.5,
        animate_on_mount=True,
        child=Transform(dx=120.0, child=_color_box("#f56c6c", "Slide Right", width=120, height=50, font_size=12)),
    )
    slide_top = AnimatedProps(
        dy=0.0,
        duration=0.5,
        animate_on_mount=True,
        child=Transform(dy=-50.0, child=_color_box("#909399", "Slide Top", width=120, height=50, font_size=12)),
    )

    def toggle() -> None:
        shown["value"] = not shown["value"]
        visible = 1.0 if shown["value"] else 0.0
        fade.update(opacity=visible)
        scale.update(scale_x=visible, scale_y=visible)
        slide_left.update(dx=0.0 if shown["value"] else -120.0)
        slide_right.update(dx=0.0 if shown["value"] else 120.0)
        slide_top.update(dy=0.0 if shown["value"] else -50.0)

    container = Container(
        width=450,
        padding=(20, 10, 20, 10),
        child=Column(
            children=[fade, scale, slide_left, slide_right, slide_top],
            spacing=5,
            cross_axis_align="start",
        ),
    )
    return container, toggle


# ═══════════════════════════════════════════════════════════
#  Part 3: 合成层动画 — AnimatedProps 包裹效果组件
# ═══════════════════════════════════════════════════════════


def _compositing_demo() -> Tuple[Container, Callable[[], None], Callable[[], None]]:
    """Part 3 演示区：呼吸 / 旋转 / 揭示，返回 (容器, 切换函数, 停止呼吸函数)。"""
    animating = {"value": False}

    # Opacity 无限呼吸：repeat=0 + auto_reverse（挂载即自动播放）
    opacity_anim = AnimatedProps(
        opacity=0.2,
        duration=1.2,
        repeat=0,
        auto_reverse=True,
        child=Opacity(opacity=1.0, child=_color_box("#409eff", "Opacity", width=130, height=45)),
    )
    transform_anim = AnimatedProps(
        rotation=0,
        duration=2.0,
        child=Transform(rotation=0, child=_color_box("#67c23a", "Transform", width=130, height=45)),
    )
    clip_anim = AnimatedProps(
        reveal=1.0,
        duration=1.0,
        child=ClipRect(reveal=1.0, child=_color_box("#e6a23c", "ClipRect", width=130, height=45)),
    )

    def toggle() -> None:
        if animating["value"]:
            transform_anim.update(rotation=0)
            clip_anim.update(reveal=1.0)
        else:
            transform_anim.update(rotation=360)
            clip_anim.update(reveal=0.0)
        animating["value"] = not animating["value"]

    def stop_breath() -> None:
        opacity_anim.stop()

    container = Container(
        width=450,
        padding=(20, 10, 20, 10),
        child=Column(
            children=[opacity_anim, transform_anim, clip_anim],
            spacing=5,
            cross_axis_align="start",
        ),
    )
    return container, toggle, stop_breath


# ═══════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════


def create_demo_window():
    implicit_demo, toggle_implicit = _implicit_demo()
    transition_demo, toggle_transition = _transition_demo()
    compositing_demo, toggle_compositing, stop_breath = _compositing_demo()

    btn_implicit = Button(
        color="info",
        variant="solid",
        text="切换属性",
        height=24,
        font_size=12,
        padding_x=8,
        on_click=lambda e: toggle_implicit(),
    )
    btn_transition = Button(
        color="danger",
        variant="solid",
        text="显示 / 隐藏",
        height=24,
        font_size=12,
        padding_x=8,
        on_click=lambda e: toggle_transition(),
    )
    btn_compositing = Button(
        text="旋转 / 揭示",
        type="primary",
        height=24,
        font_size=12,
        padding_x=8,
        on_click=lambda e: toggle_compositing(),
    )
    btn_stop = Button(
        color="danger",
        variant="solid",
        text="停止呼吸",
        height=24,
        font_size=12,
        padding_x=8,
        on_click=lambda e: stop_breath(),
    )

    content = Column(
        children=[
            Text(text="Part 1: AnimatedProps 隐式动画", font_size=14, strong=True),
            SizedBox(height=5),
            btn_implicit,
            implicit_demo,
            SizedBox(height=20),
            Text(text="Part 2: Transition 过渡动画", font_size=14, strong=True),
            SizedBox(height=5),
            btn_transition,
            transition_demo,
            SizedBox(height=20),
            Text(text="Part 3: 合成层动画", font_size=14, strong=True),
            SizedBox(height=5),
            Row(children=[btn_compositing, btn_stop], spacing=8),
            compositing_demo,
        ],
        spacing=10,
    )

    window = Window(
        title="Declarative Animation Demo",
        width=500,
        height=700,
    )
    window.add_child(ListView(padding=15, child=content))
    return window


def main():
    print("=" * 60)
    print("声明式动画演示")
    print("=" * 60)
    print()
    print("Part 1: AnimatedProps — 属性目标变化时自动动画")
    print("  透明度 / 位移 / 缩放 / 尺寸颜色 / 对齐 / 内边距 / 旋转")
    print("  点击「切换属性」触发属性变化")
    print()
    print("Part 2: 过渡动画 — AnimatedProps 组合（淡入淡出/缩放/滑动）")
    print("  点击「显示 / 隐藏」切换")
    print()
    print("Part 3: 合成层动画 — AnimatedProps 包裹效果组件")
    print("  Opacity 自动呼吸（repeat 循环）；按钮触发 Transform 旋转 / ClipRect 揭示")
    print()

    create_demo_window().run()


if __name__ == "__main__":
    main()
