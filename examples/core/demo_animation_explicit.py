"""
显式动画演示

Part 1 — AnimationController 三层架构
  AnimationController → CurvedAnimation → Tween.animate()
  - 不同缓动曲线（EaseOut / EaseInOut / FastOutSlowIn）
  - forward / reverse 切换
  - Tween 数值插值 + ColorTween 颜色插值
  插值结果写入组合组件属性（Transform.dx / Container.bg_color / Text.text），
  属性 setter 自动失效，不手写 render。

Part 2 — AnimationGroup 动画组
  - ParallelAnimationGroup：所有动画同时播放
  - SequentialAnimationGroup：动画依次播放
  进度通过 ClipRect.reveal 呈现（进度条由 Container / Text 组合）。

Part 3 — TweenSequence 多段补间
  - TweenSequence：按权重串联多段 Tween
  - FlippedTweenSequence：反向播放
  - ColorTween 多段颜色过渡
"""

from lyncui.core import Color
from lyncui.core.animation import (
    AnimationController,
    ColorTween,
    CurvedAnimation,
    Curves,
    FlippedTweenSequence,
    ParallelAnimationGroup,
    SequentialAnimationGroup,
    Tween,
    TweenSequence,
)
from lyncui.ui import Button, Column, Container, Positioned, Row, SizedBox, Stack, Text, Window
from lyncui.ui.effects import ClipRect, Transform


def _hex_color(value) -> Color:
    # Color.from_hex 同时接受 hex 字符串与 Color 对象（ColorTween 插值结果为 Color）
    return Color.from_hex(value)


# ═══════════════════════════════════════════════════════════
#  Part 1: AnimationController 三层架构
# ═══════════════════════════════════════════════════════════


class AnimatedBox(Container):
    """一个方块 + 进度标签：动画值逐帧写入组合组件的属性。

    内容全部由 Container / Stack / Positioned / Transform / Text 组合，
    本类只持有动画控制器与生命周期（注册 / 注销 AnimationManager）。
    """

    def __init__(self, label="Box", curve=None):
        curve = curve or Curves.ease_out
        controller = AnimationController(duration=1.5)
        curved = CurvedAnimation(controller, curve)
        x_anim = Tween(50.0, 350.0).animate(curved)
        color_anim = ColorTween("#409eff", "#e6a23c").animate(curved)

        body = Container(width=60, height=60, color=_hex_color(color_anim.value))
        mover = Transform(dx=x_anim.value, child=body)
        progress_text = Text(
            text=f"{label} ({curved.value:.2f})",
            font_size=11,
            color=Color.from_rgb(80, 80, 80),
        )

        super().__init__(
            width=450,
            height=90,
            child=Stack(
                children=[
                    Positioned(left=0, top=10, child=mover),
                    Positioned(left=10, top=30, child=progress_text),
                ]
            ),
        )

        self._label = label
        self._controller = controller
        self._curved = curved
        self._x_anim = x_anim
        self._color_anim = color_anim
        self._body = body
        self._mover = mover
        self._progress_text = progress_text
        self._animating = False

    def mount(self):
        super().mount()
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.register(self._controller)
        self._controller.forward()
        self._animating = True
        self._x_anim.add_listener(self._on_animation_changed)

    def unmount(self):
        self._x_anim.remove_listener(self._on_animation_changed)
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.unregister(self._controller)
        super().unmount()

    def _on_animation_changed(self):
        # 写入组合组件属性：setter 自带 repaint / layout 失效，无需手动 request_repaint
        self._mover.dx = self._x_anim.value
        self._body.bg_color = _hex_color(self._color_anim.value)
        self._progress_text.text = f"{self._label} ({self._curved.value:.2f})"

    def toggle(self):
        if self._animating:
            self._controller.reverse()
        else:
            self._controller.forward()
        self._animating = not self._animating
        self._ensure_running()

    def _ensure_running(self):
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.register(self._controller)
            if not window.animation_manager._is_running:
                window.animation_manager.start()


# ═══════════════════════════════════════════════════════════
#  Part 2: AnimationGroup 动画组
# ═══════════════════════════════════════════════════════════


class GroupDemo(Container):
    """三条进度条：动画组逐帧写入 ClipRect.reveal（揭示宽度）。

    进度条本身由 Container（底色条）+ Text（标签）组合，不手写 render。
    """

    def __init__(self):
        controllers = [AnimationController(duration=0.8) for _ in range(3)]
        curved_list = [CurvedAnimation(ctrl, Curves.ease_out) for ctrl in controllers]
        parallel_group = ParallelAnimationGroup(controllers)
        seq_controllers = [
            AnimationController(duration=0.6),
            AnimationController(duration=0.6),
            AnimationController(duration=0.6),
        ]
        seq_curved = [
            CurvedAnimation(seq_controllers[0], Curves.ease_out),
            CurvedAnimation(seq_controllers[1], Curves.ease_in),
            CurvedAnimation(seq_controllers[2], Curves.ease_in_out),
        ]
        seq_group = SequentialAnimationGroup(seq_controllers)

        mode_text = Text(text="并行 (Parallel)", font_size=11, color=Color.from_rgb(80, 80, 80))
        clips = []
        for label, color in (("EaseOut", "#409eff"), ("EaseIn", "#67c23a"), ("EaseInOut", "#e6a23c")):
            bar = Container(
                width=360,
                height=22,
                color=_hex_color(color),
                child=Text(text=label, font_size=10, color=Color(255, 255, 255)),
            )
            clips.append(ClipRect(reveal=60 / 360, child=bar))

        super().__init__(
            width=450,
            child=Column(children=[mode_text, *clips], spacing=8, cross_axis_align="start"),
        )

        self._controllers = controllers
        self._curved_list = curved_list
        self._parallel_group = parallel_group
        self._seq_controllers = seq_controllers
        self._seq_curved = seq_curved
        self._seq_group = seq_group
        self._mode_text = mode_text
        self._clips = clips
        self._mode = "parallel"

    def mount(self):
        super().mount()
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.register(self._parallel_group)
            window.animation_manager.register(self._seq_group)
        self._parallel_group.start()
        self._mode = "parallel"
        for curved in self._curved_list:
            curved.add_listener(self._on_animation_changed)
        for curved in self._seq_curved:
            curved.add_listener(self._on_animation_changed)

    def unmount(self):
        for curved in self._curved_list:
            curved.remove_listener(self._on_animation_changed)
        for curved in self._seq_curved:
            curved.remove_listener(self._on_animation_changed)
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.unregister(self._parallel_group)
            window.animation_manager.unregister(self._seq_group)
        super().unmount()

    def _on_animation_changed(self):
        curved_list = self._curved_list if self._mode == "parallel" else self._seq_curved
        for clip, curved in zip(self._clips, curved_list):
            clip.reveal = (60 + 300 * curved.value) / 360

    def start_parallel(self):
        self._mode = "parallel"
        self._mode_text.text = "并行 (Parallel)"
        self._seq_group.stop()
        self._parallel_group.start()
        self._ensure_running(self._parallel_group)

    def start_sequential(self):
        self._mode = "sequential"
        self._mode_text.text = "顺序 (Sequential)"
        self._parallel_group.stop()
        self._seq_group.start()
        self._ensure_running(self._seq_group)

    def _ensure_running(self, group=None):
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            if group:
                window.animation_manager.register(group)
            if not window.animation_manager._is_running:
                window.animation_manager.start()


# ═══════════════════════════════════════════════════════════
#  Part 3: TweenSequence 多段补间
# ═══════════════════════════════════════════════════════════


class TweenSequenceDemo(Container):
    """
    演示 TweenSequence 的多段补间动画

    三段动画按权重串联：
      0→100 (权重0.3) → 100→200 (权重0.4) → 200→50 (权重0.3)

    两条进度条由 Stack（底色条 + ClipRect 揭示填充 + 定位文字）组合。
    """

    def __init__(self):
        controller = AnimationController(duration=2.0)
        curved = CurvedAnimation(controller, Curves.ease_in_out)

        # 多段 Tween 串联
        sequence = TweenSequence(
            [
                (Tween(0.0, 100.0), 0.3),  # 前 30%: 0→100
                (Tween(100.0, 200.0), 0.4),  # 中 40%: 100→200
                (Tween(200.0, 50.0), 0.3),  # 后 30%: 200→50
            ]
        )
        seq_anim = sequence.animate(curved)

        # 颜色也用多段
        color_seq = TweenSequence(
            [
                (ColorTween("#409eff", "#67c23a"), 0.3),
                (ColorTween("#67c23a", "#e6a23c"), 0.4),
                (ColorTween("#e6a23c", "#f56c6c"), 0.3),
            ]
        )
        color_anim = color_seq.animate(curved)

        # 反向序列
        flipped = FlippedTweenSequence(
            [
                (Tween(0.0, 100.0), 0.3),
                (Tween(100.0, 200.0), 0.4),
                (Tween(200.0, 50.0), 0.3),
            ]
        )
        flipped_anim = flipped.animate(curved)

        forward_fill = Container(width=400, height=25, color=_hex_color(color_anim.value))
        forward_clip = ClipRect(reveal=curved.value, child=forward_fill)
        forward_label = Text(
            text=f"Sequence: {seq_anim.value:.1f}  (progress: {curved.value:.2f})",
            font_size=10,
            color=Color.from_rgb(255, 255, 255),
        )
        forward_bar = Stack(
            children=[
                Container(width=400, height=25, color=Color.from_rgb(240, 240, 240)),
                forward_clip,
                Positioned(left=5, top=4, child=forward_label),
            ]
        )

        flipped_fill = Container(width=400, height=25, color=Color.from_rgb(144, 147, 153))
        flipped_clip = ClipRect(reveal=1.0 - curved.value, child=flipped_fill)
        flipped_label = Text(
            text=f"Flipped: {flipped_anim.value:.1f}  (progress: {1 - curved.value:.2f})",
            font_size=10,
            color=Color.from_rgb(255, 255, 255),
        )
        flipped_bar = Stack(
            children=[
                Container(width=400, height=25, color=Color.from_rgb(240, 240, 240)),
                flipped_clip,
                Positioned(left=5, top=4, child=flipped_label),
            ]
        )

        legend = Text(
            text="0→100 (30%)  →  100→200 (40%)  →  200→50 (30%)",
            font_size=10,
            color=Color.from_rgb(120, 120, 120),
        )

        super().__init__(
            width=450,
            child=Column(children=[forward_bar, flipped_bar, legend], spacing=12, cross_axis_align="start"),
        )

        self._controller = controller
        self._curved = curved
        self._seq_anim = seq_anim
        self._color_anim = color_anim
        self._flipped_anim = flipped_anim
        self._forward_fill = forward_fill
        self._forward_clip = forward_clip
        self._forward_label = forward_label
        self._flipped_clip = flipped_clip
        self._flipped_label = flipped_label
        self._animating = False

    def mount(self):
        super().mount()
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.register(self._controller)
        self._seq_anim.add_listener(self._on_animation_changed)
        self._color_anim.add_listener(self._on_animation_changed)

    def unmount(self):
        self._seq_anim.remove_listener(self._on_animation_changed)
        self._color_anim.remove_listener(self._on_animation_changed)
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.unregister(self._controller)
        super().unmount()

    def _on_animation_changed(self):
        self._forward_clip.reveal = self._curved.value
        self._flipped_clip.reveal = 1.0 - self._curved.value
        self._forward_fill.bg_color = _hex_color(self._color_anim.value)
        self._forward_label.text = f"Sequence: {self._seq_anim.value:.1f}  (progress: {self._curved.value:.2f})"
        self._flipped_label.text = f"Flipped: {self._flipped_anim.value:.1f}  (progress: {1 - self._curved.value:.2f})"

    def toggle(self):
        if self._animating:
            self._controller.reverse()
        else:
            self._controller.forward()
        self._animating = not self._animating
        self._ensure_running()

    def _ensure_running(self):
        window = self.get_root_window()
        if window and hasattr(window, "animation_manager"):
            window.animation_manager.register(self._controller)
            if not window.animation_manager._is_running:
                window.animation_manager.start()


# ═══════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════


def create_demo_window():
    box1 = AnimatedBox("EaseOut", Curves.ease_out)
    box2 = AnimatedBox("EaseInOut", Curves.ease_in_out)
    box3 = AnimatedBox("FastOutSlowIn", Curves.fast_out_slow_in)

    btn_toggle = Button(
        text="播放 / 反转",
        type="primary",
        on_click=lambda e: [box1.toggle(), box2.toggle(), box3.toggle()],
    )

    group_demo = GroupDemo()

    btn_parallel = Button(color="success", variant="solid", text="并行", on_click=lambda e: group_demo.start_parallel())
    btn_sequential = Button(color="warning", variant="solid", text="顺序", on_click=lambda e: group_demo.start_sequential())

    seq_demo = TweenSequenceDemo()
    btn_seq = Button(
        text="播放 / 反转",
        type="primary",
        on_click=lambda e: seq_demo.toggle(),
    )

    content = Column(
        children=[
            Text(text="Part 1: AnimationController 三层架构", font_size=14, strong=True),
            SizedBox(height=5),
            btn_toggle,
            box1,
            box2,
            box3,
            SizedBox(height=30),
            Text(text="Part 2: AnimationGroup 动画组", font_size=14, strong=True),
            SizedBox(height=5),
            Row(children=[btn_parallel, btn_sequential], spacing=8),
            group_demo,
            SizedBox(height=30),
            Text(text="Part 3: TweenSequence 多段补间", font_size=14, strong=True),
            SizedBox(height=5),
            btn_seq,
            seq_demo,
        ],
        spacing=10,
    )

    window = Window(
        title="Explicit Animation Demo",
        width=500,
        height=800,
    )
    window.add_child(content)
    return window


def main():
    print("=" * 60)
    print("显式动画演示")
    print("=" * 60)
    print()
    print("Part 1: AnimationController 三层架构")
    print("  AnimationController → CurvedAnimation → Tween.animate()")
    print("  点击「播放 / 反转」切换 forward / reverse")
    print()
    print("Part 2: AnimationGroup 动画组")
    print("  点击「并行」— 所有动画同时播放")
    print("  点击「顺序」— 动画依次播放")
    print()
    print("Part 3: TweenSequence 多段补间")
    print("  点击「播放 / 反转」切换方向")
    print()

    create_demo_window().run()


if __name__ == "__main__":
    main()
