"""宿主条目记录 / 查询 API（O5.3 / B5）

账本私有化后，原先直接测账本的用例迁移为通过 ``OverlayHost`` 查询/动词验证同等语义：
条目顺序、数量、activity、层内重排、清理、终态与幂等。

B5：``entries / entry_count / get_entry / get_render_list / content_components /
visual_layers`` 已下沉为下划线内部查询，白盒测试直接使用内部方法；用户面用
``window.overlays`` / ``layer_for`` / ``contains`` / 句柄。
"""

import pytest

from lyncui.ui import Container, Text, Window


def _make_window(headless_runner):
    win = Window(title="host-records", width=300, height=200, child=Text("page"))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestEntryQueries:
    def test_entries_follow_adoption_order(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a, b = Container(width=20, height=20), Container(width=20, height=20)

        win.show_overlay(a, layer="popover")
        win.show_overlay(b, layer="popover")
        runner.pump_frame()

        assert [entry.component for entry in win.overlay_host._entries] == [a, b]
        assert win.overlay_host._entry_count == 2
        assert win.overlay_host.contains(a) is True
        assert win.overlay_host._get_render_list() == [a, b]

    def test_entry_metadata_is_exposed(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=20, height=20)
        win.show_overlay(panel, layer="modal", dismiss_on_outside_click=True, consume_outside_press=True)
        runner.pump_frame()

        entry = win.overlay_host._get_entry(panel)
        assert entry is not None
        assert entry.layer_name == "modal"
        assert entry.barrier is True
        assert entry.dismiss_on_outside_click is True
        assert entry.consume_outside_press is True

    def test_adopt_is_idempotent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=20, height=20)

        win.show_overlay(panel, layer="tooltip")
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert win.overlay_host._entry_count == 1
        assert len([c for c in win.overlay_host.layer_for(panel).children if c is panel]) == 1

    def test_release_keeps_entry_queryable_as_inactive(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=20, height=20)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.release(panel)
        runner.pump_frame()

        assert win.overlay_host._entry_count == 0
        assert win.overlay_host.contains(panel) is False
        assert win.overlay_host.layer_for(panel) is not None  # 层保留
        assert win.overlays == ()


class TestOrdering:
    def test_move_to_front_and_back_global(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a, b = Container(width=20, height=20), Container(width=20, height=20)
        win.show_overlay(a, layer="popover")
        win.show_overlay(b, layer="popover")
        runner.pump_frame()
        assert win.overlays == (a, b)

        win.overlay_host.move_to_front(a)
        runner.pump_frame()
        assert win.overlays == (b, a)

        win.overlay_host.move_to_back(a)
        runner.pump_frame()
        assert win.overlays == (a, b)

    def test_cross_entry_move_does_not_change_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal = Container(width=20, height=20)
        tip = Container(width=20, height=20)
        win.show_overlay(modal, layer="modal")
        win.show_overlay(tip, layer="tooltip")
        runner.pump_frame()
        # 插入序 = z 序：tip 后显示，在上
        assert win.overlays == (modal, tip)
        assert win.find_component_at(5, 5) is tip

        win.overlay_host.move_to_front(modal)
        runner.pump_frame()

        assert win.overlay_host.layer_for(modal).name == "modal"
        assert win.overlay_host.layer_for(tip).name == "tooltip"
        # 插入序变化：modal 提到最上，层名不变
        assert win.overlays == (tip, modal)
        assert win.find_component_at(5, 5) is modal


class TestLifecycle:
    def test_clear_disposes_all_entries_and_hidden_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panels = [Container(width=20, height=20) for _ in range(3)]
        for panel in panels:
            win.show_overlay(panel, layer="popover")
        runner.pump_frame()
        win.overlay_host.release(panels[0])
        runner.pump_frame()
        assert win.overlay_host._entry_count == 2

        win.overlay_host.clear()
        runner.pump_frame()

        assert win.overlay_host._entry_count == 0
        for panel in panels:
            assert win.overlay_host.layer_for(panel) is None
            assert panel._is_mounted is False

    def test_dispose_is_terminal_for_readoption(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=20, height=20)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.dispose(panel)
        with pytest.raises(RuntimeError):
            win.show_overlay(panel, layer="tooltip")

    def test_window_close_clears_entries(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.show_overlay(Container(width=20, height=20), layer="popover")
        runner.pump_frame()

        win.close()

        assert win.overlay_host._entry_count == 0
        assert win.overlays == ()
