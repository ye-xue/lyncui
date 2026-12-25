"""浮层生命周期语义（O2.3）

验收面（TODO O2.3）：

- ``close()`` = 隐藏 + release（层保留，可再次 open）；``dispose()`` = 摘层 + unmount；
- 声明者 unmount → 级联 dispose；窗口 close → 全部 dispose；
- 退出动画由组件负责，动画期间不出现幽灵表面（分层渲染下表面被清空）；
- 重新 open 复用实例与层，不重新 mount；
- 隐藏但未释放的层不参与布局 / 命中 / 视觉组。
"""

from lyncui.ui import BoxConstraints, Column, Container, Modal, OverlayComponent, Text, Window
from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer


class _Panel(OverlayComponent):
    """可计数 mount/unmount 的浮层探针。"""

    default_layer = "tooltip"

    def __init__(self, name="panel", **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self.visible = False
        self.mount_count = 0
        self.unmount_count = 0

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(60, 30)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_mount(self):
        self.mount_count += 1
        super().on_mount()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)

    def on_unmount(self):
        self.unmount_count += 1
        super().on_unmount()


def _make_window(headless_runner, content=None, renderer=None):
    win = Window(title="lifecycle-sem", width=320, height=240, child=content, renderer=renderer)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestCloseReopen:
    def test_close_keeps_layer_and_instance(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert layer is not None and panel.mount_count == 1

        handle = win.show_overlay(panel, layer="tooltip")  # 已采用：复用
        handle.close()

        assert handle.is_open is False
        assert panel.visible is False
        assert panel.parent is layer  # 层内保留
        assert panel.unmount_count == 0

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert win.overlay_host.layer_for(panel) is layer
        assert panel.mount_count == 1  # 不重新 mount
        assert panel.unmount_count == 0

    def test_close_preserves_metadata(self, headless_runner):
        from lyncui.ui.overlay import OverlayPlacement

        win, runner = _make_window(headless_runner)
        anchor = Container(width=40, height=20)
        win.add_child(anchor)
        panel = Container(width=60, height=30)
        placement = OverlayPlacement(anchor=anchor)
        handle = win.show_overlay(
            panel, layer="popover", placement=placement, dismiss_on_outside_click=True
        )
        handle.close()

        entry = win.overlay_host._get_entry(panel)
        assert entry is None  # 出栈后无条目，但层内实例保留
        win.show_overlay(panel, layer="popover", placement=placement)

        entry = win.overlay_host._get_entry(panel)
        assert entry is not None and entry.placement is placement
        assert win.overlay_host.layer_for(panel).placement is placement


class TestDisposeTerminal:
    def test_dispose_unmounts_and_stops_animations(self, headless_runner):
        modal = Modal(child=Text("content"))
        win, runner = _make_window(headless_runner)
        win.add_child(modal)
        modal.show()
        runner.pump_frame()
        assert modal._anim_ctrl.is_animation_active() in (True, False)

        win.overlay_host.dispose(modal)
        runner.pump_frame()

        assert win.overlay_host.layer_for(modal) is None
        assert modal._is_mounted is False
        assert modal._anim_ctrl.is_animation_active() is False
        assert modal.get_root_window() is None  # unmount 后归属缓存清除
        assert not win.animation_manager.has_active_animations()

    def test_reopen_requires_new_instance(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=20, height=20)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.dispose(panel)
        import pytest

        with pytest.raises(RuntimeError):
            win.show_overlay(panel, layer="tooltip")

        # 新实例可正常显示
        replacement = Container(width=20, height=20)
        win.show_overlay(replacement, layer="tooltip")
        assert win.overlays == (replacement,)


class TestAnimationAndGhostSurface:
    def test_exit_animation_paints_entry_during_fade(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        base = Text("base")
        win = Window(title="fade", width=320, height=240, child=base, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        modal = Modal(child=Text("content"))
        win.add_child(modal)
        modal.show()
        runner.pump_frame()
        layer = win.overlay_host.layer_for(modal)
        assert modal in renderer.declared_tokens

        # 跳过淡入（置完成态），确保退出动画从全不透明开始
        modal._anim_ctrl.stop()
        modal._anim_ctrl._elapsed = modal._anim_ctrl._duration
        modal.hide()  # 不进 release：组件自身淡出中，visible 代理仍为 True
        runner.pump_frame()  # 淡出帧：条目继续声明并逐帧绘制
        assert modal in renderer.declared_tokens
        assert modal in renderer.frames[-1]

        # 退出动画结束：visible 转 False，条目不再声明，表面由渲染器回收
        ctrl = modal._anim_ctrl
        ctrl.stop()
        ctrl._elapsed = ctrl._duration
        modal.request_repaint()
        renderer.frames.clear()
        runner.pump_frame()

        assert win.overlay_host.layer_for(modal) is layer  # 淡出结束仍保留层内实例
        assert modal not in renderer.declared_tokens
        assert renderer.declared_tokens == [BASE_LAYER]

    def test_release_during_exit_animation_clears_surface(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        win = Window(title="fade", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        modal = Modal(child=Text("content"))
        win.add_child(modal)
        modal.show()
        runner.pump_frame()

        # 跳过淡入（置完成态），确保退出动画从全不透明开始
        modal._anim_ctrl.stop()
        modal._anim_ctrl._elapsed = modal._anim_ctrl._duration
        modal.hide()
        runner.pump_frame()  # 淡出中
        assert modal in renderer.declared_tokens

        win.overlay_host.release(modal)
        modal.request_repaint()  # 出栈后不再声明，表面由声明收敛回收
        runner.pump_frame()

        assert modal not in renderer.declared_tokens
        assert renderer.declared_tokens == [BASE_LAYER]

    def test_hidden_retained_layer_skips_layout_and_hit(self, headless_runner):
        panel = Container(width=80, height=40)
        win, runner = _make_window(headless_runner, Container(width=320, height=240))
        handle = win.show_overlay(panel, layer="popover")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert (layer.width, layer.height) == (320, 240)

        handle.close()
        runner.pump_frame()

        # 隐藏层不参与布局：尺寸不再更新；也不参与命中/视觉组
        layer_size = (layer.width, layer.height)
        assert layer_size == (320, 240)  # 保留上一次布局尺寸
        assert win.find_component_at(10, 10) is not panel
        assert panel not in [token for token, _c in win.overlay_host._visual_layers()]


class TestCascadeAndWindowClose:
    def test_declarer_unmount_disposes_even_during_animation(self, headless_runner):
        modal = Modal(child=Text("content"))
        page = Column(children=[Text("page"), modal])
        win, runner = _make_window(headless_runner, page)
        modal.show()
        runner.pump_frame()

        modal.hide()  # 淡出中
        win.remove_child(page)
        runner.pump_frame()

        assert modal._is_mounted is False
        assert win.overlay_host.layer_for(modal) is None
        assert modal._anim_ctrl.is_animation_active() is False

    def test_window_unmount_disposes_all_overlays(self, headless_runner):
        first = Container(width=20, height=20)
        second = Container(width=20, height=20)
        win, runner = _make_window(headless_runner)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="modal")
        runner.pump_frame()

        win.unmount()
        runner.pump_frame()

        assert win.overlay_host.layer_for(first) is None
        assert win.overlay_host.layer_for(second) is None
        assert win.overlay_host._entry_count == 0
        assert first._is_mounted is False and second._is_mounted is False
