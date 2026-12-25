"""Window 分层渲染协作测试（层机制由渲染器统一管理）

验证「窗口层只做组件→视觉组归因与声明，渲染器（平台层）自管层机制」：
- supports_layers=False（默认单层渲染器）：零分层开销，行为与原路径一致
- supports_layers=True：
  * 帧首声明视觉组列表（自底向上 base + 浮层栈序），干净帧不绘制任何组
  * 浮层内组件 repaint 仅上报浮层 token；base 组件 repaint 仅上报 base
  * 布局帧由渲染器全量标记（mark_all_layers_dirty）
  * 结构变化（浮层增/删）由声明列表驱动渲染器收敛
  * 绘制期间（_painting）的请求挂起且脏标记仍上报渲染器
- 动画帧逐帧失效：直接 Animatable 组件（Spin/Progress/Message/Modal 淡入淡出/
  Scrollbar 淡出）必须在 on_animation_frame / 动画 listener 中调用 request_repaint()
  标脏所在视觉组，否则帧循环空转、视觉冻结（回归：demo_loading 仅在滚动时动画、
  dialog 只在悬浮划过的位置显示碎片）
"""

from datetime import time

import pytest

from lyncui.core.events import (
    EventType,
    MouseEvent,
    MouseInputEvent,
    WindowEvent,
    WindowInputEvent,
)
from lyncui.ui import (
    Button,
    Column,
    Container,
    DotLoading,
    Modal,
    OverlayPlacement,
    Popover,
    Progress,
    Scrollbar,
    Select,
    SimpleLoading,
    SizedBox,
    Spin,
    Text,
    TimePanel,
    TimePicker,
    Tooltip,
    Transform,
    Window,
)
from lyncui.ui.enums import ScrollbarMode
from lyncui.ui.overlay import OverlayHost
from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer, make_layered_window


# 分层渲染测试桩为共享基建（§5）：见 tests/ui/_layered.py
def _make_layered_window(headless_runner):
    """构造带分层测试渲染器的 Window（含一个 base 子组件）。"""
    text = Text("hello")
    win, runner, renderer = make_layered_window(headless_runner, child=text)
    return win, runner, renderer, text


def _add_overlay(win, runner, content_text):
    """经 show_overlay 添加一个 Modal 风格浮层（独立条目），并驱动一帧布局。"""
    overlay = Container(child=Text(content_text), width=100, height=50)
    win.show_overlay(overlay, layer="modal")
    runner.pump_frame()
    return overlay


def _token_of(win, component):
    """浮层组件对应的视觉组 token（条目根组件自身，ADR 0005）。"""
    return component


@pytest.mark.characterization
class TestLayeredWindowRendering:
    def test_initial_frame_declares_and_paints_base(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()

        assert renderer.declared_tokens == [BASE_LAYER]
        assert renderer.frames[-1] == [BASE_LAYER]
        assert renderer.present_count == 1
        assert "hello" in renderer.layer_context(BASE_LAYER).texts()

    def test_clean_frame_paints_nothing(self, headless_runner):
        _win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        runner.pump_frame()
        # 无任何变更：所有组干净，帧只做声明/提呈（干净组由合成器复用表面）
        assert renderer.frames[-1] == []
        assert renderer.present_count == 2

    def test_overlay_insert_declares_new_group(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()

        overlay = _add_overlay(win, runner, "popup")
        layer = _token_of(win, overlay)

        # 声明列表含新浮层（自底向上：base 在前，栈序在后）
        assert renderer.declared_tokens == [BASE_LAYER, layer]
        # 布局帧全量重绘：base + 浮层
        assert set(renderer.frames[-1]) == {BASE_LAYER, layer}
        assert "popup" in renderer.layer_context(layer).texts()

    def test_dirty_overlay_marks_and_paints_only_its_group(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        layer = _token_of(win, overlay)

        renderer.frames.clear()
        overlay._children[0].request_repaint()

        # 归因到浮层视觉组并上报渲染器（附带脏区提示）
        hwnd, token, rect = renderer.dirty_marks[-1]
        assert (hwnd, token) == (win.hwnd, layer)
        assert rect is not None and rect.x == 0 and rect.y == 0 and rect.width > 0
        runner.pump_frame()
        assert renderer.frames[-1] == [layer]  # base 未参与绘制

    def test_dirty_base_marks_and_paints_only_base(self, headless_runner):
        win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()
        _add_overlay(win, runner, "popup")

        renderer.frames.clear()
        text.request_repaint()

        hwnd, token, rect = renderer.dirty_marks[-1]
        assert (hwnd, token) == (win.hwnd, BASE_LAYER)
        assert rect is not None and rect.width > 0 and rect.height > 0
        runner.pump_frame()
        assert renderer.frames[-1] == [BASE_LAYER]  # 浮层未参与绘制

    def test_base_layout_frame_marks_only_base_group(self, headless_runner):
        """条目级布局根（§1）：base 内容布局只重排/重绘 base，不碰浮层。"""
        win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        layer = _token_of(win, overlay)

        renderer.frames.clear()
        renderer.all_dirty_calls = 0
        text.text = "changed"

        runner.pump_frame()
        assert renderer.all_dirty_calls == 0  # 无整窗布局
        assert renderer.frames[-1] == [BASE_LAYER]
        assert layer not in renderer.frames[-1]

    def test_structural_layout_frame_marks_all_groups(self, headless_runner):
        """结构性变化（窗口 resize）仍走整窗布局 + 全量失效。"""
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        layer = _token_of(win, overlay)

        renderer.frames.clear()
        renderer.all_dirty_calls = 0
        win.handle_event(
            WindowInputEvent(EventType.WINDOW_RESIZE, WindowEvent())
        )

        runner.pump_frame()
        assert renderer.all_dirty_calls == 1
        assert set(renderer.frames[-1]) == {BASE_LAYER, layer}

    def test_overlay_removal_converges_by_declaration(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        overlay.request_repaint()

        win.overlay_host.release(overlay)
        renderer.frames.clear()
        runner.pump_frame()

        # 声明列表收敛为 [base]；被移除组不再绘制（出栈 hide 触发布局帧，base 全量重绘）
        assert renderer.declared_tokens == [BASE_LAYER]
        assert renderer.frames[-1] == [BASE_LAYER]

    def test_repaint_during_paint_defers_and_reports(self, headless_runner):
        win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        layer = _token_of(win, overlay)

        # 模拟绘制周期内请求：挂起补帧标记 + 脏标记仍上报渲染器
        win._painting = True
        try:
            overlay._children[0].request_repaint()
            text.request_repaint()
        finally:
            win._painting = False

        assert win._pending_repaint is True
        reported = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in reported and BASE_LAYER in reported

        runner.pump_frame()
        assert set(renderer.frames[-1]) == {BASE_LAYER, layer}

    def test_repaint_reports_damage_rect(self, headless_runner):
        """组件 repaint 附带脏区提示（组件在层内的绘制范围，逻辑像素）"""
        _win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()

        text.request_repaint()
        _hwnd, token, rect = renderer.dirty_marks[-1]
        assert token == BASE_LAYER
        assert rect is not None
        assert rect.x == 0 and rect.y == 0
        assert rect.width > 0 and rect.height > 0

    def test_layout_request_reports_full_layer(self, headless_runner):
        """布局请求可能移动任意内容：脏区提示为整组（None）"""
        _win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()

        text.text = "changed"  # 触发 request_layout → 整组失效
        _hwnd, token, rect = renderer.dirty_marks[-1]
        assert token == BASE_LAYER
        assert rect is None

    def test_transform_ancestor_falls_back_to_full_layer(self, headless_runner):
        """路径上存在绘制期变换（Transform）时，布局坐标不可靠 → 整组"""
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        inner = Text("wrapped")
        win = Window(
            title="layers", width=320, height=240, child=Transform(dx=5, dy=5, child=inner), renderer=renderer
        )
        runner = headless_runner(win)
        runner.pump_frame()

        inner.request_repaint()
        _hwnd, token, rect = renderer.dirty_marks[-1]
        assert token == BASE_LAYER
        assert rect is None

    def test_hidden_overlay_surface_reclaimed(self, headless_runner):
        """淡出收尾：隐藏条目不声明视觉组，表面由渲染器回收（无残影）。"""
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = _add_overlay(win, runner, "popup")
        token = _token_of(win, overlay)

        overlay.visible = False
        runner.pump_frame()  # 隐藏帧：条目不再声明，表面销毁

        renderer.frames.clear()
        overlay.request_repaint()  # 无活动条目：不应再标脏
        runner.pump_frame()

        assert token not in renderer.declared_tokens
        assert renderer.declared_tokens == [BASE_LAYER]
        assert renderer.frames[-1] == []



class TestSingleLayerZeroOverhead:
    def test_default_headless_renderer_has_no_layer_bookkeeping(self, headless_window):
        win, runner = headless_window
        runner.pump_frame()

        assert win.renderer.supports_layers is False
        assert not hasattr(win, "_dirty_layers")
        assert not hasattr(win.renderer, "dirty_marks")


@pytest.mark.characterization
class TestAnimationFrameInvalidation:
    """动画帧逐帧失效（回归：分层渲染下动画组件的 on_animation_frame 必须标脏所在视觉组）

    帧循环（schedule_repaint → WM_TIMER → invalidate）只驱动 WM_PAINT；
    分层渲染下干净组由 should_paint_layer 跳过——若动画组件不在每帧调用
    request_repaint() 上报脏标记，则视觉冻结，只有其他操作弄脏该组时才跳变
    （历史症状：demo_loading 的指示器仅在滚动 ListView 时转动）。
    """

    @pytest.mark.parametrize(
        "factory",
        [
            pytest.param(lambda: Spin(size=30), id="spinner"),
            pytest.param(lambda: SimpleLoading(size=30), id="simple-loading"),
            pytest.param(lambda: DotLoading(size=30), id="dot-loading"),
        ],
    )
    def test_loading_indicator_animation_marks_base_layer(self, headless_runner, factory):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        indicator = factory()
        win = Window(title="anim", width=320, height=240, child=indicator, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()  # 挂载 + 首帧

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 动画帧：TRANSIENT 推进指示器并逐帧失效

        assert any(token == BASE_LAYER for _hwnd, token, _rect in renderer.dirty_marks)
        assert renderer.frames[-1] == [BASE_LAYER]

    def test_reused_button_spinner_repaints_base_layer(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        button = Button(text="Submit")
        win = Window(width=320, height=240, child=button, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        for _ in range(2):
            button.loading = True
            runner.pump_frame()
            renderer.dirty_marks.clear()
            renderer.frames.clear()
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()

            assert any(token == BASE_LAYER for _hwnd, token, _rect in renderer.dirty_marks)
            assert renderer.frames[-1] == [BASE_LAYER]
            assert renderer.layer_context(BASE_LAYER).method_count("draw_arc") == 1

            button.loading = False
            runner.pump_frame()
            renderer.dirty_marks.clear()
            runner.pump_frame()
            assert renderer.dirty_marks == []
            assert renderer.frames[-1] == []

    def test_indeterminate_progress_animation_marks_base_layer(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        progress = Progress(indeterminate=True)
        win = Window(title="anim", width=320, height=240, child=progress, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()

        assert any(token == BASE_LAYER for _hwnd, token, _rect in renderer.dirty_marks)
        assert renderer.frames[-1] == [BASE_LAYER]

    def test_message_entrance_animation_marks_overlay_layer(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        win = Window(title="anim", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        win.message.open("hello", duration=100.0)
        runner.pump_frame()  # 布局帧：创建消息 + 启动入场动画
        layer = _token_of(win, win.message.view)
        assert layer is not None

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 动画帧：入场 listener 标脏消息浮层

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in marks
        assert renderer.frames[-1] == [layer]

    def test_notification_hover_animation_repaints_only_overlay_layer(self, headless_runner):
        """回归：堆叠通知展开动画逐帧只重绘通知层，不能整窗布局/重绘背景。"""
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win = Window(title="anim", width=400, height=300, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()
        for index in range(5):
            win.notification.info(f"n{index}", duration=0)
        for _ in range(20):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
        layer = _token_of(win, win.notification.view)
        geometry = win.notification.view._layouts[win.notification.view.items[-1]]

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        view = win.notification.view
        origin_x, origin_y = view.get_absolute_position()
        event = MouseInputEvent(
            EventType.MOUSE_MOVE,
            MouseEvent(origin_x + geometry.paint_x + 50, origin_y + geometry.paint_y + 20),
            source=win.hwnd,
        )
        event.current_target = view
        view._handle_mouse_move(event)
        for _ in range(12):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)

        assert renderer.frames
        # hover 触发布局一次（条目级布局根：只重绘通知层，base 不参与）
        assert renderer.frames[0] == [layer]
        # 动画结束后允许干净帧（无重绘），但任何重绘都只能落在通知层
        assert all(frame in ([layer], []) for frame in renderer.frames[1:])
        assert any(frame == [layer] for frame in renderer.frames[1:])

    def test_message_repaint_dirty_rect_covers_centered_box(self, headless_runner):
        """回归：消息在窗口内水平居中绘制（超出自身布局框），分层脏区必须覆盖
        实际绘制区域，否则部分更新落在错误位置 → 消息不可见，直到下次布局帧
        整层重绘才出现（历史症状：点击按钮只显示一个图标/消息要再点一次才出现）。
        """
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        win = Window(title="anim", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        win.message.open("hello", duration=100.0)
        runner.pump_frame()  # 布局帧：创建消息 + 启动入场动画
        layer = _token_of(win, win.message.view)

        renderer.dirty_marks.clear()
        runner.pump_frame()
        win.message.view.request_repaint()

        marks = [(token, rect) for _hwnd, token, rect in renderer.dirty_marks if token is layer]
        assert marks
        _token, rect = marks[-1]
        msg = win.message.active_messages[0]
        assert msg.msg_offset_x > 0  # 居中绘制，不是从 0 开始
        assert rect is not None
        assert rect.x <= msg.msg_offset_x
        assert rect.y <= msg.msg_offset_y
        assert rect.x + rect.width >= msg.msg_offset_x + msg.msg_width
        assert rect.y + rect.height >= msg.msg_offset_y + msg.msg_height

    def test_message_close_plays_exit_animation(self, headless_runner):
        """关闭消息播放退出动画：动画期间消息保留并逐帧标脏，完成后才真正移除。"""
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        win = Window(title="anim", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        win.message.open("hello", duration=100.0)
        runner.pump_frame()  # 布局帧：创建消息 + 启动入场动画
        msg = win.message.active_messages[0]
        layer = _token_of(win, win.message.view)
        # 入场动画直接置为完成态（聚焦退出动画本身，reverse 从当前进度反向）
        msg.motion.controller._elapsed = msg.motion.controller.duration

        win.message.destroy(msg.id)
        assert msg in win.message.active_messages  # 退出动画期间保留，不立即消失

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        all_dirty_before = renderer.all_dirty_calls
        runner.pump_frame()  # 关闭触发布局：条目级布局，只重绘消息层
        assert msg in win.message.active_messages
        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in marks
        assert renderer.frames[0] == [layer]
        assert renderer.all_dirty_calls == all_dirty_before
        renderer.frames.clear()
        runner.pump_frame()
        assert renderer.frames[-1] == [layer]

        # 推进到退场动画自然完成（on_end）→ 真正移除
        ctrl = msg.motion.controller
        assert ctrl is not None
        ctrl._elapsed = ctrl._duration
        runner.pump_frame()
        assert msg not in win.message.active_messages

    def test_modal_show_animation_marks_overlay_layer(self, headless_runner):
        """回归：dialog/modal 淡入必须是逐帧标脏，否则表面停留在进度 0
        （开始帧只画一次近乎透明的空对话框，视觉上对话框不显示/显示不全）。"""
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        modal = Modal(child=Text("content"))
        win = Window(title="anim", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        win.add_child(modal)
        modal.show()
        runner.pump_frame()  # 布局帧：对话框上屏 + 启动淡入动画
        layer = _token_of(win, modal)
        assert layer is not None

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 动画帧：淡入 listener 标脏浮层视觉组

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in marks
        assert renderer.frames[-1] == [layer]

    def test_modal_hide_animation_marks_overlay_layer(self, headless_runner):
        """回归：dialog/modal 淡出同样必须逐帧标脏，否则关闭时浮层冻结残留。"""
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        modal = Modal(child=Text("content"))
        win = Window(title="anim", width=320, height=240, child=Text("base"), renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        win.add_child(modal)
        modal.show()
        runner.pump_frame()
        layer = _token_of(win, modal)
        # 跳过淡入动画（直接置完成态），聚焦淡出逐帧标脏
        modal._anim_ctrl.stop()
        modal._anim_ctrl._elapsed = modal._anim_ctrl._duration

        modal.hide()
        runner.pump_frame()  # 布局帧：启动淡出动画

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 动画帧：淡出 listener 标脏浮层视觉组

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in marks
        assert renderer.frames[-1] == [layer]

    def test_scrollbar_fade_animation_marks_base_layer(self, headless_runner):
        """回归：Scrollbar 自动隐藏淡出必须逐帧标脏（AUTO 模式延迟后启动淡出）。"""
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        bar = Scrollbar(
            mode=ScrollbarMode.AUTO,
            scroll_offset=0,
            max_scroll=100,
            viewport_size=80,
            content_size=200,
        )
        win = Window(title="anim", width=320, height=240, child=bar, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        bar.notify_scroll_active()
        bar._on_auto_hide_delay()  # 直接触发延迟到点（跳过 timer），启动淡出动画

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 动画帧：淡出 listener 标脏所在视觉组

        assert any(token == BASE_LAYER for _hwnd, token, _rect in renderer.dirty_marks)
        assert renderer.frames[-1] == [BASE_LAYER]


class TestTooltipBubbleLayerInvalidation:
    """回归：可见 Tooltip 的内容/位置更新必须标脏气泡所在浮层组

    Tooltip 气泡由浮层区中的 ``_TooltipBubble`` 绘制（独立视觉组），
    而 Tooltip 组件本身在宿主组件树内（base 层）。若更新只标脏 base 组，
    分层渲染下气泡表面永远干净 → 内容/位置冻结（历史症状：demo_select
    长选项之间移动鼠标时悬停提示不消失也不切换；首次上屏由浮层结构变化
    驱动，故只有"可见期间更新"不生效）。
    """

    def test_show_update_marks_and_paints_bubble_layer(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        tooltip = Tooltip(title="第一条提示文字")
        win = Window(title="tip", width=320, height=240, child=tooltip, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        tooltip.show(100, 100)
        runner.pump_frame()  # 新浮层组上屏
        bubble = tooltip._overlay
        assert bubble is not None
        layer = _token_of(win, bubble)

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        tooltip.title = "第二条提示文字"
        tooltip.show(140, 160)  # 可见期间更新：必须标脏气泡浮层
        runner.pump_frame()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert layer in marks
        assert layer in renderer.frames[-1]

    def test_hide_removes_bubble_layer(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        tooltip = Tooltip(title="提示文字")
        win = Window(title="tip", width=320, height=240, child=tooltip, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        tooltip.show(100, 100)
        runner.pump_frame()
        bubble = tooltip._overlay
        layer = _token_of(win, bubble)
        assert layer in renderer.declared_tokens

        tooltip.hide()
        runner.pump_frame()
        # 退场 zoom-big-fast 动画期间条目保留在栈内，settled 后才 release
        win.animation_manager.finish_all()
        runner.pump_frame()
        assert layer not in renderer.declared_tokens

    def test_select_option_tooltip_switch_repaints_bubble_layer(self, headless_runner):
        """demo_select 场景：两条截断长选项间移动时 tooltip 浮层必须重绘。"""
        long1 = "中华人民共和国北京市海淀区中关村大街一号院"
        long2 = "上海市浦东新区世纪大道某某某某号大厦"
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        select = Select(options=[{"label": long1, "value": long1}, {"label": long2, "value": long2}, {"label": '短选项', "value": '短选项'}])
        win = Window(title="select", width=400, height=300, children=[select], renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()
        select._open_dropdown()
        runner.pump_frame()
        # 下拉面板 slide-up 入场（0.2s）结束后面板才处于稳定 pose：面板对子树施加
        # 绘制期缩放/平移，命中按 pose 逆变换与视觉同源（批次 1-C）。未稳定前按
        # 布局坐标悬停会落在视觉面板之外。
        for _ in range(20):
            if not win.animation_manager.has_active_animations():
                break
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()

        overlay = select._overlay
        list_view = overlay._options_list
        panel = overlay._dropdown_panel
        item_height = select.effective_item_height
        mx = int(panel.x + 10)

        runner.dispatch_mouse(
            EventType.MOUSE_MOVE, mx, int(panel.y + list_view.offset_y + item_height // 2)
        )
        tooltip = select._option_tooltip
        assert tooltip._visible_tooltip is True
        assert tooltip.title == long1
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None
        bubble_layer = _token_of(win, bubble)

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        # 移到第二个长选项：tooltip 内容切换 → 气泡浮层必须重绘
        runner.dispatch_mouse(
            EventType.MOUSE_MOVE,
            mx,
            int(panel.y + list_view.offset_y + item_height + item_height // 2),
        )
        assert select._hovered_index == 1
        assert tooltip.title == long2
        runner.pump_frame()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert bubble_layer in marks
        assert bubble_layer in renderer.frames[-1]

        # 移到未截断选项：tooltip 隐藏，气泡浮层随声明列表收敛移除
        renderer.dirty_marks.clear()
        runner.dispatch_mouse(
            EventType.MOUSE_MOVE,
            mx,
            int(panel.y + list_view.offset_y + item_height * 2 + item_height // 2),
        )
        assert tooltip._visible_tooltip is False
        runner.pump_frame()
        # 退场 zoom-big-fast 动画 settled 后才 release，气泡组随之收敛
        win.animation_manager.finish_all()
        runner.pump_frame()
        assert bubble_layer not in renderer.declared_tokens


def _rect_contains(outer, inner) -> bool:
    """outer 脏区矩形是否完整覆盖 inner（x, y, w, h 元组或 Rect）。"""
    ox, oy, ow, oh = (outer.x, outer.y, outer.width, outer.height) if hasattr(outer, "x") else outer
    ix, iy, iw, ih = inner
    return ox <= ix and oy <= iy and ox + ow >= ix + iw and oy + oh >= iy + ih


class TestOverlayProxyDirtyBounds:
    """回归：锚定气泡移动/变高时所在浮层必须整组重绘

    气泡是参与正常布局的真实浮层组件；位置/尺寸变化会触发整窗布局，
    视觉组以整组重绘（表面清空后重画），不再需要"上一次绘制区域 ∪ 本次
    绘制区域"的手工脏区并集。若只重绘新区域，DComp 局部更新会残留旧气泡。
    """

    def test_tooltip_move_marks_dirty_rect_covering_old_and_new_bubble(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        tooltip = Tooltip(title="提示文字")
        win = Window(title="tip", width=400, height=300, child=tooltip, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        tooltip.show(100, 100)
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None
        layer = _token_of(win, bubble)
        old_pos = bubble.get_absolute_position()
        assert bubble.width > 0 and bubble.height > 0

        renderer.dirty_marks.clear()
        renderer.all_dirty_calls = 0
        tooltip.show(260, 200)

        rects = [rect for _hwnd, token, rect in renderer.dirty_marks if token is layer]
        assert rects, "气泡移动必须标脏气泡所在浮层组"
        runner.pump_frame()
        # 位置变化走布局：本帧全量声明脏组，整层清空重绘（旧位置不残留）
        assert renderer.all_dirty_calls >= 1
        assert layer in renderer.frames[-1]
        assert (bubble.offset_x, bubble.offset_y) != old_pos

    def test_popover_content_update_marks_bubble_layer_bounds(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        popover = Popover(title="标题", content="短内容", child=Text("触发"))
        win = Window(title="pop", width=400, height=300, child=popover, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble is not None
        layer = _token_of(win, bubble)
        old_width = bubble.width
        assert old_width > 0

        renderer.dirty_marks.clear()
        # max-content：内容变长时气泡先横向增长（超过窗口宽度才换行）
        popover.content = "更新后的内容明显更长，需要换行展示更多文字信息"

        marks = [(token, rect) for _hwnd, token, rect in renderer.dirty_marks]
        rects = [rect for token, rect in marks if token is layer]
        assert rects, "可见期内容更新必须标脏气泡所在浮层组"
        assert all(token is not BASE_LAYER for token, _rect in marks), (
            "气泡内容更新不应标脏宿主所在的 base 组"
        )
        runner.pump_frame()
        assert bubble.width > old_width
        assert layer in renderer.frames[-1]


class TestOverlayHostVisualGroups:
    """ADR 0005：视觉组 = 条目（token = 条目根组件），token 顺序 = 插入序。"""

    def test_visual_group_order_follows_insertion_order(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()

        modal_panel = Container(width=60, height=60)
        tooltip_panel = Container(width=60, height=60)
        # 视觉组顺序只看条目插入序（与层名无关）
        win.show_overlay(tooltip_panel, layer="tooltip")
        win.show_overlay(modal_panel, layer="modal")
        runner.pump_frame()

        assert renderer.declared_tokens == [BASE_LAYER, tooltip_panel, modal_panel]

    def test_each_entry_has_its_own_token(self, headless_runner):
        win, runner, renderer, text = _make_layered_window(headless_runner)
        runner.pump_frame()

        first = Container(width=80, height=60)
        second = Container(width=80, height=60)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()
        assert [token for token, _c in win.overlay_host._visual_layers()] == [
            BASE_LAYER,
            first,
            second,
        ]

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        second.request_repaint()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert marks == [second]  # 只标脏 second 条目
        runner.pump_frame()
        assert renderer.frames[-1] == [second]  # base 与 first 不参与

    def test_entry_token_released_when_entry_removed(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        panel = Container(width=60, height=60)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        token = _token_of(win, panel)
        assert token in renderer.declared_tokens

        win.overlay_host.release(panel)  # 层内保留实例，但不再声明视觉组
        runner.pump_frame()
        assert token not in renderer.declared_tokens
        assert renderer.declared_tokens == [BASE_LAYER]

    def test_repaint_after_release_reports_no_group(self, headless_runner):
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()
        panel = Container(width=60, height=60)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        win.overlay_host.release(panel)
        runner.pump_frame()

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        panel.request_repaint()  # 无活动层的保留实例：无组可标脏
        runner.pump_frame()

        assert renderer.dirty_marks == []
        assert renderer.frames[-1] == []

    def test_nested_host_layer_attributes_to_base_group(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=320, height=240)
        inner_host = OverlayHost(layers=["tooltip"])
        content = SizedBox(width=200, height=150, child=inner_host)
        win = Window(title="nested", width=320, height=240, child=content, renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        panel = Container(width=60, height=60)
        inner_host.adopt(panel, layer="tooltip")
        runner.pump_frame()
        assert inner_host.layer_for(panel) is not None

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        panel.request_repaint()  # 嵌套宿主的层随外层 base 绘制 → 归因 BASE_LAYER
        runner.pump_frame()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert marks == [BASE_LAYER]
        assert renderer.frames[-1] == [BASE_LAYER]

    def test_nested_host_content_inside_entry_attributes_to_outer_entry(self, headless_runner):
        """嵌套宿主的 base 内容在浮层条目内 → 归因外层条目，不标脏 BASE_LAYER。

        回归：原归因按 ``isinstance(node, BaseLayer)`` 截断，嵌套 BaseLayer 被误判
        为根内容区 → 重绘落到 BASE_LAYER，外层条目不重绘（内容冻结）。
        """
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()

        inner_host = OverlayHost(layers=["tooltip"])
        outer = Container(child=inner_host, width=220, height=160)
        win.show_overlay(outer, layer="popover")
        runner.pump_frame()
        content = Text("nested base")
        inner_host.add_content(content)
        runner.pump_frame()

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        content.request_repaint()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert marks == [outer]
        runner.pump_frame()
        assert renderer.frames[-1] == [outer]
        assert BASE_LAYER not in renderer.frames[-1]

    def test_nested_host_entry_inside_entry_attributes_to_outer_entry(self, headless_runner):
        """嵌套宿主的浮层条目在浮层条目内 → 归因外层条目（防回归）。"""
        win, runner, renderer, _text = _make_layered_window(headless_runner)
        runner.pump_frame()

        inner_host = OverlayHost(layers=["tooltip"])
        outer = Container(child=inner_host, width=220, height=160)
        win.show_overlay(outer, layer="popover")
        runner.pump_frame()

        panel = Container(width=60, height=60)
        inner_host.adopt(panel, layer="tooltip")
        runner.pump_frame()

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        panel.request_repaint()

        marks = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert marks == [outer]
        runner.pump_frame()
        assert renderer.frames[-1] == [outer]
        assert BASE_LAYER not in renderer.frames[-1]


class _LayoutProbe(Container):
    """记录 layout 调用次数的容器（验证部分布局是否真的发生）。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout_count = 0

    def layout(self, constraints):
        self.layout_count += 1
        return super().layout(constraints)


def _geometry_snapshot(root) -> dict:
    """组件树几何快照 ``{id(component): (abs_x, abs_y, width, height)}``。"""
    result = {}
    stack = [root]
    while stack:
        node = stack.pop()
        abs_x, abs_y = node.get_absolute_position()
        result[id(node)] = (abs_x, abs_y, node.width, node.height)
        stack.extend(node.all_children)
    return result


class TestEntryLevelLayoutRoot:
    """§1：可见条目是独立布局根（relayout boundary）。

    - 条目内 ``request_layout()`` 只重排该条目并只标脏该条目层；
    - base 内容布局只重排/重绘 base，不碰浮层；
    - 锚点在 base 内容时，base 布局后 anchored 条目重新定位；
    - 隐藏条目的布局请求保留到再次可见；
    - 结构性变化（resize / 主题 / 建层）仍整窗布局 + 全量失效。
    """

    def test_entry_layout_only_relayouts_and_repaints_entry(self, headless_runner):
        win, runner, renderer, base_text = _make_layered_window(headless_runner)
        runner.pump_frame()
        inner = Text("one")
        overlay = Container(child=inner, width=120, height=80)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()
        base_bounds = (base_text.offset_x, base_text.offset_y, base_text.width, base_text.height)

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        inner.text = "a much longer label"
        assert win._layout_dirty_tokens == {overlay}

        runner.pump_frame()
        assert renderer.all_dirty_calls == all_dirty_before  # 无整窗布局
        assert renderer.frames[-1] == [overlay]
        assert BASE_LAYER not in renderer.frames[-1]
        # base 内容尺寸/位置不变
        assert (base_text.offset_x, base_text.offset_y, base_text.width, base_text.height) == base_bounds
        # 条目内子组件已按新文本重排
        assert inner.width > 0

    def test_entry_partial_layout_updates_absolute_positions(self, headless_runner):
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()
        inner = Text("child")
        overlay = Container(child=inner, width=100, height=60, padding=(5, 6, 7, 8))
        win.show_overlay(overlay, layer="tooltip")
        runner.pump_frame()

        renderer.reset_recording()
        inner.text = "much longer text content"
        runner.pump_frame()

        # 部分布局后绝对坐标与 offset 链一致（_position_dirty 惰性重算正确）
        abs_pos = inner.get_absolute_position()
        assert abs_pos == (
            overlay.x + inner.offset_x,
            overlay.y + inner.offset_y,
        )
        assert overlay.get_absolute_position() == (overlay.offset_x, overlay.offset_y)

    def test_base_layout_does_not_repaint_entry(self, headless_runner):
        win, runner, renderer, base_text = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = Container(child=Text("popup"), width=120, height=80)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()
        entry_bounds = (overlay.offset_x, overlay.offset_y, overlay.width, overlay.height)

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        base_text.text = "changed base label"
        assert win._layout_dirty_tokens == {BASE_LAYER}

        runner.pump_frame()
        assert renderer.all_dirty_calls == all_dirty_before
        assert renderer.frames[-1] == [BASE_LAYER]
        assert (overlay.offset_x, overlay.offset_y, overlay.width, overlay.height) == entry_bounds

    def test_anchored_entry_repositioned_after_base_layout(self, headless_runner):
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        spacer = SizedBox(width=10, height=10)
        trigger = Container(width=40, height=20)
        win.add_child(Column(children=[spacer, trigger]))
        runner.pump_frame()

        panel = Container(width=60, height=30)
        win.show_overlay(
            panel,
            layer="popover",
            placement=OverlayPlacement(anchor=trigger),
        )
        runner.pump_frame()
        old_y = panel.offset_y
        assert old_y > 0

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        spacer.preferred_height = 70  # base 布局：锚点下移

        runner.pump_frame()
        assert renderer.all_dirty_calls == all_dirty_before
        assert panel.offset_y > old_y  # 锚点跟随
        assert set(renderer.frames[-1]) == {BASE_LAYER, panel}

    def test_anchor_width_entry_measured_once_per_partial_layout(self, headless_runner):
        """``match_anchor_width`` 条目在条目布局 + 锚点重定位中只 layout 一次。"""
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        trigger = Container(width=80, height=20)
        win.add_child(trigger)
        runner.pump_frame()

        inner = Text("a")
        panel = _LayoutProbe(child=inner, height=30)
        win.show_overlay(
            panel,
            layer="popover",
            placement=OverlayPlacement(anchor=trigger, match_anchor_width=True),
        )
        runner.pump_frame()
        assert panel.width == pytest.approx(80)  # 宽度跟随锚点
        layouts_before = panel.layout_count

        inner.text = "changed inside anchored panel"
        runner.pump_frame()
        assert win._layout_dirty_tokens == set()
        assert panel.layout_count == layouts_before + 1  # 单次布局约束

    def test_partial_layout_geometry_matches_full_layout(self, headless_runner):
        """部分布局后的绝对坐标 / 尺寸必须与整窗布局完全一致（1c）。"""
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        spacer = SizedBox(width=10, height=10)
        trigger = Container(width=40, height=20)
        win.add_child(Column(children=[spacer, trigger]))
        anchored = Container(child=Text("tip"), width=80, height=30)
        plain = Container(child=Text("plain"), width=90, height=40)
        runner.pump_frame()
        win.show_overlay(
            anchored, layer="popover", placement=OverlayPlacement(anchor=trigger)
        )
        win.show_overlay(plain, layer="modal")
        runner.pump_frame()

        # 部分布局：base 高度变化 → 锚点下移 → anchored 条目重定位
        spacer.preferred_height = 55
        runner.pump_frame()
        partial = _geometry_snapshot(win)

        # 强制整窗布局：几何必须完全一致（无陈旧绝对坐标 / 陈旧放置）
        win._needs_layout = True
        runner.pump_frame()
        assert _geometry_snapshot(win) == partial

    def test_hidden_entry_layout_request_retained_until_visible(self, headless_runner):
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()
        inner = Text("a")
        overlay = Container(child=inner, width=100, height=60)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()

        overlay.visible = False
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        inner.text = "hidden layout request"
        assert overlay in win._layout_dirty_tokens  # 隐藏条目：布局脏组保留

        runner.pump_frame()
        assert renderer.frames[-1] == []  # 隐藏条目无组可绘制
        assert overlay in win._layout_dirty_tokens  # 仍未重排，保留

        overlay.visible = True
        runner.pump_frame()
        assert overlay not in win._layout_dirty_tokens
        assert renderer.frames[-1] == [overlay]
        assert renderer.all_dirty_calls == all_dirty_before

    def test_layout_request_during_paint_defers_to_token_set(self, headless_runner):
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()
        inner = Text("a")
        overlay = _LayoutProbe(child=inner, width=100, height=60)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()
        layouts_before = overlay.layout_count

        renderer.reset_recording()
        win._painting = True
        try:
            inner.text = "deferred much longer label"
        finally:
            win._painting = False
        assert overlay in win._pending_layout_tokens
        assert win._needs_layout is False

        runner.pump_frame()  # 帧末把 pending token 合入布局脏组（本帧仅重绘）
        assert overlay in win._layout_dirty_tokens
        assert overlay.layout_count == layouts_before  # 尚未重排

        runner.pump_frame()  # 下一帧执行条目级布局
        assert win._layout_dirty_tokens == set()
        assert overlay.layout_count == layouts_before + 1
        assert renderer.frames[-1] == [overlay]

    def test_entry_structure_change_uses_full_layout(self, headless_runner):
        """条目增删是结构性变化：整窗布局 + 全量失效。"""
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()

        renderer.reset_recording()
        win.show_overlay(Container(width=50, height=50), layer="modal")
        runner.pump_frame()
        assert renderer.all_dirty_calls == 1
        assert renderer.declared_tokens[0] == BASE_LAYER

    def test_released_entry_layout_token_dropped(self, headless_runner):
        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()
        inner = Text("a")
        overlay = Container(child=inner, width=100, height=60)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()

        overlay.visible = False
        runner.pump_frame()
        inner.text = "pending"
        assert overlay in win._layout_dirty_tokens

        win.overlay_host.release(overlay)  # 出栈：条目不再被采用
        runner.pump_frame()
        assert win._layout_dirty_tokens == set()
        # release 是结构性变化：整窗布局（base 全量重绘）
        assert renderer.all_dirty_calls >= 1
        assert renderer.frames[-1] == [BASE_LAYER]

    def test_unreliable_attribution_falls_back_to_full_layout(self, headless_runner):
        """绘制期变换（Transform）路径：归因不可靠 → 整窗布局 + 全量失效。"""
        inner = Text("wrapped")
        win, runner, renderer = make_layered_window(
            headless_runner,
            child=Transform(dx=5, dy=5, child=inner),
        )
        runner.pump_frame()
        overlay = Container(child=Text("popup"), width=100, height=60)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        inner.text = "changed"

        runner.pump_frame()
        assert renderer.all_dirty_calls == all_dirty_before + 1
        assert set(renderer.frames[-1]) == {BASE_LAYER, overlay}

    def test_theme_switch_still_uses_full_layout(self, headless_runner):
        from lyncui.theme import theme_manager

        win, runner, renderer, _base = _make_layered_window(headless_runner)
        runner.pump_frame()
        overlay = Container(child=Text("popup"), width=100, height=60)
        win.show_overlay(overlay, layer="modal")
        runner.pump_frame()

        original = theme_manager.current_theme.name
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        theme_manager.set_theme("dark")
        try:
            runner.pump_frame()
            assert renderer.all_dirty_calls == all_dirty_before + 1
            assert set(renderer.frames[-1]) == {BASE_LAYER, overlay}
        finally:
            theme_manager.set_theme(original)

    def test_single_layer_renderer_keeps_full_layout(self, headless_runner):
        win = Window(title="single", width=320, height=240, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        assert win.renderer.supports_layers is False

        win.children[0].text = "changed"
        assert win._needs_layout is True
        assert win._layout_dirty_tokens == set()

    def test_time_panel_snap_animation_repaints_only_picker_layer(self, headless_runner):
        """§1/§4 验收：TimePanel.value 吸附动画帧只重绘选择器条目层。

        通过公开组件路径（TimePanel 作为浮层条目 + value setter）触发，
        不直接构造私有 ``_TimeColumn``；动画稳定帧不含 ``BASE_LAYER`` 且不触发
        ``mark_all_layers_dirty``。
        """
        win, runner, renderer = make_layered_window(
            headless_runner, width=500, height=400
        )
        runner.pump_frame()
        panel = TimePanel(value=time(8, 0, 0))
        win.show_overlay(panel, layer="popover")
        runner.pump_frame()

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        panel.value = time(11, 0, 0)

        for _ in range(40):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
            if not win.animation_manager.has_active_animations():
                break

        assert renderer.frames, "吸附动画应产生重绘帧"
        assert all(BASE_LAYER not in frame for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before
        assert any(frame == [panel] for frame in renderer.frames)
        assert panel.columns[0]._list.scroll_offset == pytest.approx(11 * 28, abs=0.5)


class TestPickerPanelFade:
    """§4 回归：选择器面板淡入/淡出动画帧只重绘选择器条目层（不含 BASE_LAYER）。"""

    @staticmethod
    def _make(headless_runner):
        picker = TimePicker(value="08:00:30")
        win, runner, renderer = make_layered_window(
            headless_runner, width=500, height=400, children=[picker]
        )
        runner.pump_frame()
        return picker, win, runner, renderer

    def test_panel_open_fade_repaints_only_picker_layer(self, headless_runner):
        picker, win, runner, renderer = self._make(headless_runner)

        runner.click(20, 10)  # 公开路径：点击触发器打开面板
        assert picker.panel_visible is True
        overlay = picker._overlay
        assert overlay is not None
        runner.pump_frame()  # 打开布局帧（结构性变化：整窗布局一次）

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        for _ in range(20):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
            if not win.animation_manager.has_active_animations():
                break

        assert renderer.frames
        # 面板淡入帧必须重绘选择器条目层；同帧的 BASE_LAYER 来自并发的触发器
        # Input 聚焦状态过渡（批次 1-A 的 base 层动画），不属面板淡入本身。
        assert all(overlay in frame for frame in renderer.frames if frame)
        # 无 BASE_LAYER 的淡入帧必须恰好只重绘条目层（面板自身归因不扩散到 base）
        assert all(
            frame == [overlay] for frame in renderer.frames if frame and BASE_LAYER not in frame
        )
        assert renderer.all_dirty_calls == all_dirty_before

    def test_panel_close_fade_repaints_only_picker_layer(self, headless_runner):
        picker, win, runner, renderer = self._make(headless_runner)
        runner.click(20, 10)
        runner.pump_frame()
        for _ in range(20):
            runner.pump_frame()
            if not win.animation_manager.has_active_animations():
                break
        overlay = picker._overlay
        assert overlay is not None and win.overlay_host.contains(overlay)

        runner.click(490, 390)  # 面板外点击 → 淡出
        assert picker.panel_visible is False
        runner.pump_frame()  # 关闭动作帧：触发器文本同步 → base 局部重绘一次
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        fade_frames = []
        for _ in range(20):
            if not win.overlay_host.contains(overlay):
                break
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
            fade_frames.append(renderer.frames[-1])

        assert fade_frames, "淡出应产生重绘帧"
        # 淡出帧必须重绘选择器条目层；BASE_LAYER 同帧出现来自触发器 Input 失焦
        # 过渡（批次 1-A 的 base 层动画），不属面板淡出本身。
        assert all(overlay in frame for frame in fade_frames if frame)
        # 无 BASE_LAYER 的淡出帧必须恰好只重绘条目层（面板自身归因不扩散到 base）
        assert all(
            frame == [overlay] for frame in fade_frames if frame and BASE_LAYER not in frame
        )
        assert renderer.all_dirty_calls == all_dirty_before

