"""docs/AUDIT_component_2026-11-23.md Phase 1（P1）回归测试。

每个用例对应审计报告 §五 P1 清单中的一条（或一组），修复前为红、修复后
必须常绿。文件按缺陷域分节，命名与报告编号对齐。
"""

from __future__ import annotations

import pytest

from lyncui import create_context, create_signal, use_context
from lyncui.core import Color
from lyncui.core.animation import Animatable
from lyncui.core.events import EventType, KeyEvent, WindowEvent, WindowInputEvent
from lyncui.ui import (
    BoxConstraints,
    Button,
    Cascader,
    Collapse,
    CollapseItem,
    Form,
    FormList,
    Input,
    LayoutBuilder,
    Modal,
    Pagination,
    Progress,
    Provider,
    RouterView,
    Spin,
    Table,
    TableColumn,
    Tag,
    Text,
    Tooltip,
    Window,
)
from lyncui.ui.control_flow import Match, Switch

# ==================== 测试辅助 ====================


class _FakeMouseEvent:
    """事件桩：直接提供 local_x / local_y（handler 级测试用）。"""

    def __init__(self, local_x: float = 0.0, local_y: float = 0.0):
        self.mouse = object()
        self.local_x = local_x
        self.local_y = local_y
        self.is_stopped = False

    def stop_propagation(self):
        self.is_stopped = True


class _FakeKeyEvent:
    def __init__(self, key_code: int = 27):
        self.key = KeyEvent(key_code)
        self.is_stopped = False
        self.is_handled = False

    def stop_propagation(self):
        self.is_stopped = True


class _ActiveAnim(Animatable):
    def is_animation_active(self) -> bool:
        return True


def _pump(runner, window):
    runner_headless = runner(window)
    runner_headless.pump_frame()
    return runner_headless


def _center(component):
    ax, ay = component.get_absolute_position()
    return int(ax + component.width / 2), int(ay + component.height / 2)


def _win_event(event_type: EventType) -> WindowInputEvent:
    return WindowInputEvent(event_type, WindowEvent())


# ==================== #1 Table summary 高度回退 ====================


class TestTableSummaryHeight:
    def test_summary_without_height_falls_back_to_row_height(self):
        t = Table(
            columns=[TableColumn("a", "A", width=100)],
            data_source=[{"a": 1}],
            summary={"show": True},
        )
        w, h = t.layout(BoxConstraints.loose(400, 600))
        assert t._summary_height == t.row_height == 40.0
        assert h == t.header_height + t.row_height + t.row_height

    def test_summary_explicit_height_wins(self):
        t = Table(
            columns=[TableColumn("a", "A", width=100)],
            data_source=[{"a": 1}],
            summary={"height": 30, "cells": {}},
        )
        t.layout(BoxConstraints.loose(400, 600))
        assert t._summary_height == 30.0

    def test_row_height_change_updates_summary_fallback(self):
        t = Table(
            columns=[TableColumn("a", "A", width=100)],
            data_source=[{"a": 1}],
            summary={"cells": {}},
        )
        t.row_height = 52
        assert t._summary_height == 52.0


# ==================== #2 Table 子组件命中 ====================


class TestTableChildHitTesting:
    def test_custom_render_component_receives_click(self, headless_runner):
        clicks = []
        button = Button(text="edit", on_click=lambda event: clicks.append(True))
        col = TableColumn("a", "A", width=120, render=lambda v, r, i: button)
        t = Table(columns=[col], data_source=[{"a": 1}])
        win = Window(title="t", width=400, height=300, child=t)
        runner = headless_runner(win)
        runner.pump_frame()

        x, y = _center(button)
        runner.click(x, y)
        runner.pump_frame()
        assert clicks == [True], "custom_render 子组件必须参与命中"

    def test_expand_component_receives_click(self, headless_runner):
        clicks = []
        button = Button(text="detail", on_click=lambda event: clicks.append(True))
        t = Table(
            columns=[TableColumn("a", "A", width=120)],
            data_source=[{"key": "r0", "a": 1}],
            expandable=True,
            expand_render=lambda record, idx: button,
            expand_height=40,
            expanded_row_keys=["r0"],
        )
        win = Window(title="t", width=400, height=300, child=t)
        runner = headless_runner(win)
        runner.pump_frame()

        x, y = _center(button)
        runner.click(x, y)
        runner.pump_frame()
        assert clicks == [True], "展开区子组件必须参与命中"


# ==================== #3 Table 行命中 body 下界 ====================


class TestTableRowHitBounds:
    def _table(self):
        calls = []
        t = Table(
            columns=[TableColumn("a", "A", width=100)],
            data_source=[{"a": i} for i in range(50)],
            summary={"height": 40, "cells": {}},
            on_row_click=lambda idx, data: calls.append(idx),
        )
        return t, calls

    def test_row_index_outside_body_is_negative(self):
        t, _ = self._table()
        t.layout(BoxConstraints.tight(300, 300))
        body = t._body_clip()
        body_bottom = body[1] + body[3]
        assert t._get_row_idx_at_y(body[1] + 1) == 0
        assert t._get_row_idx_at_y(body_bottom - 1) >= 0
        assert t._get_row_idx_at_y(body_bottom + 1) == -1, "汇总行 / body 之外不得命中数据行"

    def test_click_on_summary_row_does_not_select(self, headless_runner):
        t, calls = self._table()
        win = Window(title="t", width=400, height=300, child=t)
        runner = headless_runner(win)
        runner.pump_frame()

        body = t._body_clip()
        runner.click(10, int(body[1] + body[3]) + 10)
        runner.pump_frame()
        assert calls == [], "点击表尾汇总行不得选中数据行"


# ==================== #4 Table 树展开三角随水平滚动 ====================


class TestTableTreeCaretHit:
    def test_caret_hit_follows_horizontal_scroll(self):
        data = [
            {
                "key": "a",
                "name": "A",
                "children": [{"key": "a1", "name": "A1", "children": [{"key": "a11", "name": "A11"}]}],
            }
        ]
        t = Table(
            columns=[
                TableColumn("name", "名称", width=200),
                TableColumn("other", "其它", width=200),
            ],
            data_source=data,
            default_expand_all_rows=True,
        )
        t.layout(BoxConstraints.tight(300, 400))
        assert t._h_max_scroll > 0
        t._h_scroll_offset = 10

        before = t._get_total_row_count()
        row_y = t.header_height + t._get_row_y_position(1) - t.scroll_offset + t.row_height / 2
        event = _FakeMouseEvent(local_x=20, local_y=row_y)
        t._handle_mouse_down(event)

        # 深度 1 行的三角随首列左移 10px：x=20 命中新热区（旧实现用未滚动前缀会错位）
        assert t._get_total_row_count() == before - 1
        assert event.is_stopped is True


# ==================== #5 Collapse 内容纳入组件树 ====================


class TestCollapseContentTree:
    def test_content_is_mounted_and_clickable(self, headless_runner):
        clicks = []
        button = Button(text="内", on_click=lambda event: clicks.append(True))
        item = CollapseItem(label="A", key="a", children=button)
        collapse = Collapse(items=[item], active_key=["a"])
        win = Window(title="t", width=500, height=300, child=collapse)
        runner = headless_runner(win)
        runner.pump_frame()

        assert button._is_mounted is True
        assert button in collapse._children
        x, y = _center(button)
        runner.click(x, y)
        runner.pump_frame()
        assert clicks == [True], "折叠面板内容必须可命中并派发点击"

    def test_collapsed_content_is_not_hit(self):
        button = Button(text="内")
        collapse = Collapse(items=[CollapseItem(label="A", key="a", children=button)])
        collapse.layout(BoxConstraints.loose(400, 400))
        # 折叠态：内容区不计入高度，但热区守卫仍必须按“可见裁剪高度”拒绝命中
        collapse.height = 200
        assert collapse.find_component_at(10, button.offset_y + 2) is collapse

    def test_items_replacement_unmounts_old_content(self):
        old = Button(text="旧")
        collapse = Collapse(items=[CollapseItem(label="A", key="a", children=old)])
        collapse.mount()
        assert old._is_mounted is True
        collapse.items = [CollapseItem(label="B", key="b")]
        assert old._is_mounted is False
        assert old not in collapse._children


# ==================== #9 Input addon 命中 ====================


class TestInputAddonHit:
    def test_addon_component_receives_click(self, headless_runner):
        clicks = []
        addon = Button(text="前缀", on_click=lambda event: clicks.append(True))
        inp = Input(value="100", addon_before=addon)
        win = Window(title="t", width=500, height=120, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()

        x, y = _center(addon)
        runner.click(x, y)
        runner.pump_frame()
        assert clicks == [True], "addon_before 组件必须参与命中"


# ==================== #10 / #11 Cascader 列挂载 ====================


class TestCascaderColumnTree:
    OPTIONS = [
        {
            "value": "zj",
            "label": "浙江",
            "children": [{"value": "hz", "label": "杭州", "children": [{"value": "xh", "label": "西湖"}]}],
        }
    ]

    def _mount(self, headless_runner, cascader):
        win = Window(title="t", width=800, height=500, child=cascader)
        runner = headless_runner(win)
        runner.pump_frame()
        return runner

    def test_each_column_is_child_exactly_once(self, headless_runner):
        c = Cascader(options=self.OPTIONS, value=["zj", "hz"])
        runner = self._mount(headless_runner, c)
        c.open = True
        runner.pump_frame()
        panel = c._panel
        assert panel is not None
        for column in panel._columns:
            assert panel._children.count(column) == 1
            assert column.parent is panel

    def test_search_result_click_selects(self, headless_runner):
        c = Cascader(options=self.OPTIONS, show_search=True)
        runner = self._mount(headless_runner, c)
        c.open = True
        runner.pump_frame()

        c._handle_search_change("西")
        runner.pump_frame()
        panel = c._panel
        assert panel is not None and len(panel._columns) == 1
        column = panel._columns[0]
        assert column.parent is panel and column in panel._children

        row = panel._column_rows[0][0]
        runner.click(*_center(row))
        runner.pump_frame()
        assert c.value == ["zj", "hz", "xh"], "搜索结果项必须可点击"


# ==================== #6 / #7 / #8 可见性动画协议 ====================


class TestVisibilityAnimationProtocol:
    def test_progress_not_pruned_when_hidden(self, headless_runner):
        progress = Progress(indeterminate=True)
        win = Window(title="t", width=400, height=200, child=progress)
        runner = headless_runner(win)
        runner.pump_frame()
        manager = win.animation_manager
        assert progress in manager._animatables

        progress.visible = False
        manager._process_frame(1 / 60)
        assert progress in manager._animatables, "隐藏时只能暂停，不能被剪枝注销"
        assert progress.is_animation_paused() is True
        offset = progress._anim_offset
        manager._process_frame(1 / 60)
        assert progress._anim_offset == offset, "暂停期间不得推进"

        progress.visible = True
        manager._process_frame(1 / 60)
        assert progress._anim_offset != offset, "恢复可见后必须续播"

    def test_spin_not_pruned_when_hidden(self, headless_runner):
        spinner = Spin()
        win = Window(title="t", width=200, height=120, child=spinner)
        runner = headless_runner(win)
        runner.pump_frame()
        manager = win.animation_manager

        spinner.visible = False
        manager._process_frame(1 / 60)
        assert spinner in manager._animatables, "隐藏时只能暂停，不能被剪枝注销"
        assert spinner.is_animation_paused() is True
        frame = spinner.animation_frame
        manager._process_frame(1 / 60)
        assert spinner.animation_frame == frame

        spinner.visible = True
        manager._process_frame(1 / 60)
        assert spinner.animation_frame != frame


# ==================== #13 Tag disabled ====================


class TestTagDisabled:
    def test_disabled_checkable_tag_ignores_click(self):
        changes = []
        tag = Tag(text="x", checkable=True, on_change=changes.append)
        tag.disabled = True
        tag._handle_check_click(_FakeMouseEvent())
        assert tag.checked is False
        assert changes == []

    def test_disabled_closable_tag_does_not_close(self):
        tag = Tag(text="x", closable=True)
        tag.layout(BoxConstraints.loose(100, 100))
        tag.disabled = True
        cx, cy, cw, ch = tag._close_rect
        tag._handle_mouse_down(_FakeMouseEvent(cx + cw / 2, cy + ch / 2))
        tag._handle_mouse_up(_FakeMouseEvent(cx + cw / 2, cy + ch / 2))
        assert tag.visible is True


# ==================== #14 Switch 重挂载 ====================


class TestSwitchRemount:
    def test_remount_rebuilds_branch(self):
        flag = create_signal(True)
        switch = Switch(cases=[Match(when=flag, builder=lambda: Text(text="one"))])
        switch.mount()
        assert len(switch._children) == 1
        switch.unmount()
        assert len(switch._children) == 0
        switch.mount()
        assert len(switch._children) == 1, "重挂载后必须重建订阅与分支"


# ==================== #20 Tabs 默认激活高亮 ====================


class TestTabsDefaultActive:
    def test_first_tab_title_is_active_on_items_set(self):
        from lyncui.ui import TabItem, Tabs

        tabs = Tabs(items=[TabItem(key="a", label="A"), TabItem(key="b", label="B")])
        assert tabs.active_key == "a"
        assert tabs._tab_titles[0]._is_active is True
        assert tabs._tab_titles[1]._is_active is False


# ==================== #21 Pagination 换页重排 ====================


class TestPaginationCurrentRelayout:
    def test_current_change_requests_layout(self, monkeypatch):
        p = Pagination(total=500, page_size=10)
        calls = []
        monkeypatch.setattr(p, "request_layout", lambda: calls.append(True))
        p.current = 2
        assert calls, "当前页变化必须重排（页码宽度会变）"
        p.current = 2
        assert calls == [True], "同值赋值应有相等守卫"

    def test_current_change_updates_width(self):
        p = Pagination(total=500, page_size=10)
        p.layout(BoxConstraints.loose(1000, 100))
        before = p.width
        p.current = 50
        p.layout(BoxConstraints.loose(1000, 100))
        assert p.width == before  # 页码数量恒定，宽度不抖动


# ==================== #22 Modal ESC 可见性守卫 ====================


class TestModalEscapeGuard:
    def test_hidden_modal_does_not_consume_escape(self):
        cancels = []
        modal = Modal(child=Text(text="内容"), on_cancel=lambda event: cancels.append(True))
        modal.visible = True
        modal.visible = False
        event = _FakeKeyEvent(27)
        modal._handle_key_down(event)
        assert cancels == []
        assert event.is_stopped is False

    def test_visible_modal_handles_escape(self):
        cancels = []
        modal = Modal(child=Text(text="内容"), on_cancel=lambda event: cancels.append(True))
        modal.visible = True
        event = _FakeKeyEvent(27)
        modal._handle_key_down(event)
        assert cancels == [True]
        assert event.is_stopped is True


# ==================== #23 Tooltip 脏组归因 ====================


class TestTooltipDirtyAttribution:
    def test_content_change_targets_bubble(self, headless_runner, monkeypatch):
        tooltip = Tooltip(title="short", child=Text(text="hover"))
        win = Window(title="t", width=400, height=200, child=tooltip)
        runner = headless_runner(win)
        runner.pump_frame()
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None and bubble._is_mounted

        layout_calls = []
        repaint_calls = []
        monkeypatch.setattr(bubble, "request_layout", lambda: layout_calls.append(True))
        monkeypatch.setattr(bubble, "request_repaint", lambda: repaint_calls.append(True))

        tooltip.title = "a much longer title"
        assert layout_calls, "标题变化必须重排气泡（独立视觉组）"
        tooltip.font_size = 20
        assert len(layout_calls) == 2

        tooltip.bg_color = Color.from_hex("#112233")
        assert repaint_calls, "颜色变化必须标脏气泡视觉组"


# ==================== #19 RouterView / LayoutBuilder 作用域 ====================


class TestDynamicBuilderContext:
    def test_router_page_reads_provider(self, headless_runner):
        from lyncui import Router

        theme_ctx = create_context("light")
        seen = {}

        class ProbePage(Text):
            def __init__(self, **kwargs):
                super().__init__(text="page", **kwargs)

            def on_mount(self):
                super().on_mount()
                seen["value"] = use_context(theme_ctx)

        router = Router()
        router.add_route("/home", ProbePage)
        rv = RouterView()
        root = Provider(context=theme_ctx, value="dark", child=lambda: rv)
        win = Window(title="t", width=400, height=300, child=root, router=router)
        runner = headless_runner(win)
        runner.pump_frame()

        router.push("/home")
        runner.pump_frame()
        assert seen.get("value") == "dark", "路由页必须能读取上层 Provider"

    def test_layout_builder_reads_provider(self, headless_runner):
        theme_ctx = create_context("light")
        seen = []

        def builder(constraints):
            seen.append(use_context(theme_ctx))
            return Text(text="built")

        holder = LayoutBuilder(builder=builder)
        root = Provider(context=theme_ctx, value="dark", child=lambda: holder)
        win = Window(title="t", width=400, height=300, child=root)
        runner = headless_runner(win)
        runner.pump_frame()
        assert "dark" in seen, "LayoutBuilder 的 builder 必须运行在 Provider 作用域内"


# ==================== #24 FormList reset 复核 ====================


class TestFormListReset:
    def test_reset_fields_restores_initial_rows(self, headless_runner):
        def builder(fields, ops):
            return Text(text=",".join(str(index) for index, _ in enumerate(fields)))

        form = Form(
            children=[FormList(name="users", builder=builder)],
            initial_values={"users": [{"name": "A"}]},
        )
        win = Window(title="t", width=500, height=400, child=form)
        runner = headless_runner(win)
        runner.pump_frame()

        form_list = form._list_registrations[0][1]
        form_list.add({"name": "B"})
        runner.pump_frame()
        assert len(form.values["users"]) == 2

        form.reset_fields()
        runner.pump_frame()
        assert form.values["users"] == [{"name": "A"}], "reset_fields 必须恢复列表初始行"


# ==================== #11（窗口）最小化恢复帧循环 ====================


class TestResizeResumesFrameLoop:
    def test_resize_after_minimize_resumes_frame_loop(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        anim = _ActiveAnim()
        win.animation_manager.register(anim)
        try:
            win.handle_event(_win_event(EventType.WINDOW_MINIMIZE))
            assert win._animations_paused is True

            start = len(runner.headless_window.calls)
            ev = _win_event(EventType.WINDOW_RESIZE)
            win.handle_event(ev)

            assert win._animations_paused is False
            assert win._frame_scheduled is True
            methods = [c["method"] for c in runner.headless_window.calls[start:]]
            assert "schedule_repaint" in methods
            assert ev.is_stopped is True
        finally:
            win.animation_manager.unregister(anim)

    def test_resize_without_pause_is_harmless(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        start = len(runner.headless_window.calls)
        win.handle_event(_win_event(EventType.WINDOW_RESIZE))
        methods = [c["method"] for c in runner.headless_window.calls[start:]]
        assert "schedule_repaint" not in methods, "未挂起时 resume 必须幂等"


# ==================== 布局：Row/Column spacing 对齐（#12） ====================


class TestFlexSpacingAlignment:
    def test_end_alignment_includes_spacing(self):
        from lyncui.ui import Row, SizedBox
        from lyncui.ui.enums import MainAxisAlignment

        children = [SizedBox(width=30, height=20), SizedBox(width=40, height=20)]
        row = Row(
            children=children,
            main_axis_align=MainAxisAlignment.END,
            main_axis_size="max",
            spacing=10,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert children[0].offset_x == 220
        assert children[1].offset_x == 260
        assert children[1].offset_x + children[1].width == 300

    @pytest.mark.parametrize("align", ["center", "end"])
    def test_alignment_never_overflows(self, align):
        from lyncui.ui import Column, SizedBox
        from lyncui.ui.enums import MainAxisAlignment

        children = [
            SizedBox(width=50, height=40),
            SizedBox(width=50, height=40),
            SizedBox(width=50, height=40),
        ]
        column = Column(
            children=children,
            main_axis_align=MainAxisAlignment(align),
            main_axis_size="max",
            spacing=8,
        )
        column.layout(BoxConstraints(0, 200, 0, 300))
        last = children[-1]
        assert last.offset_y + last.height <= 300
