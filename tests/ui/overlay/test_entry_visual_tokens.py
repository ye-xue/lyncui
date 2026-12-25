"""每条目视觉组 token 与脏区归因（ADR 0005）

- 视觉组 = BASE_LAYER + 每个可见条目（token = 条目根组件），顺序 = 插入序；
- 隐藏 / release 条目不再声明 token（表面回收），再次显示重建；
- 嵌套宿主的条目归入外层 BASE_LAYER，不出现在根宿主 token 列表；
- 条目内组件 repaint 只标脏条目 token。
"""

import pytest

from lyncui.ui import Container, SizedBox, Text, Window
from lyncui.ui.overlay import OverlayHost
from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer


def _make_window(headless_runner, content=None, renderer=None):
    win = Window(title="entry-tokens", width=400, height=300, child=content, renderer=renderer)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _tokens(host):
    return [token for token, _component in host._visual_layers()]


class TestEntryTokenDeclarations:
    def test_token_list_is_base_plus_visible_entries(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=40, height=40)
        second = Container(width=40, height=40)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="modal")
        runner.pump_frame()

        assert _tokens(win.overlay_host) == [BASE_LAYER, first, second]

    def test_hidden_entry_reclaims_and_reshow_rebuilds_token(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win, runner = _make_window(headless_runner, renderer=renderer)
        panel = Container(width=40, height=40)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        assert panel in renderer.declared_tokens

        panel.visible = False
        runner.pump_frame()
        assert panel not in _tokens(win.overlay_host)
        assert renderer.declared_tokens == [BASE_LAYER]

        panel.visible = True
        runner.pump_frame()
        assert panel in _tokens(win.overlay_host)

    def test_release_then_readopt_rebuilds_token_at_top(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win, runner = _make_window(headless_runner, renderer=renderer)
        first = Container(width=40, height=40)
        second = Container(width=40, height=40)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()
        assert _tokens(win.overlay_host) == [BASE_LAYER, first, second]

        win.overlay_host.release(first)
        runner.pump_frame()
        assert first not in renderer.declared_tokens
        assert _tokens(win.overlay_host) == [BASE_LAYER, second]

        win.show_overlay(first, layer="tooltip")
        runner.pump_frame()
        assert _tokens(win.overlay_host) == [BASE_LAYER, second, first]

    def test_nested_host_entries_stay_in_their_scope(self, headless_runner):
        inner = OverlayHost(layers=["tooltip"])
        win, runner = _make_window(
            headless_runner, content=SizedBox(width=200, height=150, child=inner)
        )
        panel = Container(width=40, height=40)
        inner.adopt(panel, layer="tooltip")
        runner.pump_frame()

        assert _tokens(win.overlay_host) == [BASE_LAYER]
        assert _tokens(inner) == [BASE_LAYER, panel]

    def test_layer_change_does_not_change_z(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=40, height=40)
        second = Container(width=40, height=40)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()
        assert win.overlays == (first, second)

        # show=False：只换层 / 预设，不触发"显示即置顶"
        win.overlay_host.adopt(first, layer="modal", show=False)
        runner.pump_frame()

        assert win.overlays == (first, second)
        assert win.overlay_host.layer_for(first).name == "modal"
        assert _tokens(win.overlay_host) == [BASE_LAYER, first, second]


class TestDirtyAttribution:
    def test_message_animation_marks_only_message_token(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win, runner = _make_window(headless_runner, content=Text("base"), renderer=renderer)

        win.message.open("hello", duration=100.0)
        runner.pump_frame()
        message_view = win.message.view

        renderer.dirty_marks.clear()
        renderer.frames.clear()
        runner.pump_frame()  # 入场动画帧

        tokens = {token for _hwnd, token, _rect in renderer.dirty_marks}
        assert tokens == {message_view}
        assert renderer.frames[-1] == [message_view]

    def test_entry_child_repaint_marks_entry_token(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win, runner = _make_window(headless_runner, renderer=renderer)
        child = Text("inside")
        entry = Container(width=120, height=40, child=child)
        win.show_overlay(entry, layer="tooltip")
        runner.pump_frame()

        renderer.dirty_marks.clear()
        child.request_repaint()

        reports = [(token, rect) for _hwnd, token, rect in renderer.dirty_marks]
        assert [token for token, _rect in reports] == [entry]
        rect = reports[0][1]
        assert rect is not None and rect.width > 0 and rect.height > 0

        runner.pump_frame()
        assert renderer.frames[-1] == [entry]

    def test_nested_host_entry_attributes_to_base(self, headless_runner):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        inner = OverlayHost(layers=["tooltip"])
        win, runner = _make_window(
            headless_runner,
            content=SizedBox(width=200, height=150, child=inner),
            renderer=renderer,
        )
        panel = Container(width=40, height=40)
        inner.adopt(panel, layer="tooltip")
        runner.pump_frame()

        renderer.dirty_marks.clear()
        panel.request_repaint()

        tokens = [token for _hwnd, token, _rect in renderer.dirty_marks]
        assert tokens == [BASE_LAYER]

    @pytest.mark.parametrize("release", [False, True])
    def test_hidden_entry_repaint_reports_no_group(self, headless_runner, release):
        renderer = LayeredHeadlessRenderer(width=400, height=300)
        win, runner = _make_window(headless_runner, renderer=renderer)
        panel = Container(width=40, height=40)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        if release:
            win.overlay_host.release(panel)
        else:
            panel.visible = False
        runner.pump_frame()

        renderer.dirty_marks.clear()
        panel.request_repaint()
        assert renderer.dirty_marks == []
