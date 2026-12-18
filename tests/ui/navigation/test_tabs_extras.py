"""Tabs P1：closable / type / tabPosition / tab_bar_extra_content / icon 测试。"""

import pytest

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Row, TabItem, Tabs, Text, Window
from tiny_gui.ui.display.icons import Search


def _items():
    return [
        TabItem("a", "标签 A", children=Text("内容 A")),
        TabItem("b", "标签 B", children=Text("内容 B")),
        TabItem("c", "标签 C", children=Text("内容 C"), disabled=True),
    ]


def _mount(tabs, width=520, height=360):
    win = Window(title="t", width=width, height=height, children=[tabs])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestTabsIcon:
    def test_icon_is_child_and_rendered(self):
        icon = Search(size=12)
        tabs = Tabs(items=[TabItem("a", "搜索", children=Text("x"), icon=icon)])
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[0]
            assert title._icon is icon
            assert icon.parent is title
            assert tabs.get_preferred_size()[0] > 0
        finally:
            runner.teardown()


class TestTabsClosable:
    def test_editable_card_marks_titles_closable(self):
        tabs = Tabs(items=_items(), type="editable-card")
        assert all(title._closable for title in tabs._tab_titles)
        tabs.type = "line"
        assert not any(title._closable for title in tabs._tab_titles)

    def test_item_closable_overrides_type(self):
        tabs = Tabs(
            items=[
                TabItem("a", "A", children=Text("a"), closable=True),
                TabItem("b", "B"),
                TabItem("c", "C", children=Text("c"), closable=False),
            ],
            type="editable-card",
        )
        assert tabs._tab_titles[0]._closable is True
        assert tabs._tab_titles[1]._closable is True
        assert tabs._tab_titles[2]._closable is False

    def test_close_click_callback(self):
        closed = []
        tabs = Tabs(items=_items(), type="editable-card", on_edit=lambda key, action: closed.append((key, action)))
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[0]
            x, y, w, h = title._close_rect()

            class FakeEvent:
                local_x = x + w / 2
                local_y = y + h / 2

            title._handle_click(FakeEvent())
            assert closed == [("a", "remove")]
            # 关闭不自动移除条目不切换激活项
            assert [item.key for item in tabs.items] == ["a", "b", "c"]
        finally:
            runner.teardown()

    def test_close_icon_geometry_matches_antd(self):
        """AntD tab-remove：字号 12 的图标，与文字间距 marginXS=8，右对齐。"""
        tabs = Tabs(items=[TabItem("a", "标签一", children=Text("x"), closable=True)])
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[0]
            icon_x, icon_y, icon_w, icon_h = title._close_icon_rect()
            label_end = title._content_start() + title._label_width()
            assert icon_x - label_end == 8
            assert (icon_w, icon_h) == (12, 12)
            assert icon_y == (title.height - 12) / 2
            # 关闭按钮在本标签矩形内，不越界
            assert icon_x + icon_w == title.width
        finally:
            runner.teardown()

    def test_close_icon_color_no_backdrop(self):
        """关闭图标默认 colorTextDescription，悬停 colorText，且无底色圆。"""
        tabs = Tabs(items=[TabItem("a", "标签一", children=Text("x"), closable=True)])
        win, runner = _mount(tabs)
        try:
            theme = theme_manager.current_theme
            title = tabs._tab_titles[0]
            close_button = title._close_button
            assert close_button is not None

            runner.pump_frame()
            assert close_button._icon.color == theme.text_tertiary

            title._close_hovered = True
            title.request_repaint()
            runner.pump_frame()  # render 同步目标并启动 0.3s 颜色过渡
            for _ in range(30):
                win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
            assert close_button._icon.color == theme.text
            # 行内关闭件无 hover 底：背景始终透明
            assert close_button.background is None
            assert close_button.hover_background is None
            assert close_button.active_background is None
        finally:
            runner.teardown()


class TestTabsContentHeight:
    """回归：水平 Tabs 总高必须覆盖内容偏移（含 horizontalMargin），内容不得被裁切。"""

    @pytest.mark.parametrize("tab_position", ["top", "bottom"])
    def test_active_content_bottom_within_tabs_height(self, tab_position):
        content = Text(
            text="Tabs 内容区可承载任意组件；键值 + 标签 + 禁用项，指示条自动跟随当前项。",
            font_size=13,
            wrap=True,
        )
        tabs = Tabs(
            items=[
                TabItem("overview", "组件概览", children=content),
                TabItem("api", "API 设计", children=Text("API")),
            ],
            tab_position=tab_position,
        )
        tabs.layout(BoxConstraints(0, 830, 0, 10000))
        assert content.offset_y >= 0
        assert content.offset_y + content.height <= tabs.height + 0.01


class TestTabsType:
    def test_card_type_renders(self):
        tabs = Tabs(items=_items(), type="card")
        _, runner = _mount(tabs)
        try:
            ctx = runner.pump_frame()
            assert "标签 A" in ctx.texts()
            assert tabs.type.value == "card"
        finally:
            runner.teardown()

    def test_editable_card_add_button(self):
        edits = []
        tabs = Tabs(items=_items(), type="editable-card", on_edit=lambda key, action: edits.append((key, action)))
        _, runner = _mount(tabs)
        try:
            assert tabs._add_button is not None
            assert tabs._add_button.offset_x >= sum(t.width for t in tabs._tab_titles) - 0.5
            tabs._add_button._handle_click()
            assert edits == [(None, "add")]
            tabs.type = "line"
            assert tabs._add_button is None
        finally:
            runner.teardown()

    def test_editable_card_add_button_sets_hand_cursor(self):
        """P3：``+`` 按钮旧实现写死 ``self.cursor = "hand"`` 死属性，悬停无手型。"""
        from tiny_gui.platform.window import CursorType

        tabs = Tabs(items=_items(), type="editable-card")
        _, runner = _mount(tabs)
        try:
            button = tabs._add_button
            assert button is not None
            abs_x, abs_y = button.get_absolute_position()
            runner.move_mouse(int(abs_x + button.width / 2), int(abs_y + button.height / 2))
            assert runner.headless_window.cursor == CursorType.HAND
            # 移出按钮：恢复箭头
            runner.move_mouse(1, int(tabs.height) - 1)
            assert runner.headless_window.cursor != CursorType.HAND
        finally:
            runner.teardown()


class TestTabsPositions:
    def test_bottom_position_layout(self):
        tabs = Tabs(items=_items(), tab_position="bottom")
        _, runner = _mount(tabs)
        try:
            titles = tabs._tab_titles
            assert titles[0].offset_y > 0
            content = tabs.items[0].children
            assert content is not None
            assert content.offset_y == 0
        finally:
            runner.teardown()

    def test_left_position_layout(self):
        tabs = Tabs(items=_items(), tab_position="left")
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[0]
            # antd `verticalItemPadding: 8px 24px`：竖向标签左内边距 24
            from tiny_gui.ui._metrics import tabs_metrics

            assert title.offset_x == tabs_metrics(tabs.size)["vertical_pad_x"]
            content = tabs.items[0].children
            assert content is not None
            assert content.offset_x > 0
        finally:
            runner.teardown()

    def test_right_position_layout(self):
        tabs = Tabs(items=_items(), tab_position="right")
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[0]
            assert title.offset_x > 0
            content = tabs.items[0].children
            assert content is not None
            assert content.offset_x == 0
        finally:
            runner.teardown()

    def test_position_hit_testing(self):
        tabs = Tabs(items=_items(), tab_position="left")
        _, runner = _mount(tabs)
        try:
            title = tabs._tab_titles[1]
            hit = tabs.find_component_at(
                title.offset_x + title.width / 2, title.offset_y + title.height / 2
            )
            assert hit is title
        finally:
            runner.teardown()


class TestTabsVerticalIndicator:
    """回归：竖向 ink bar 贴标签栏与内容区边界（antd ``right: 0`` / ``left: 0``）。

    旧实现按标题内缩矩形（``bar_w - 2 * vertical_pad_x``）定位，ink bar 会掉进内容区
    22px（还会切到内容文字），分割线 / 内容区也被同一内缩宽度带偏。
    """

    @staticmethod
    def _ink_rect(ctx):
        color = theme_manager.current_theme.primary
        for call in ctx.find_calls("draw_rectangle"):
            if call["fill"] == color:
                return call["rect"]
        return None

    @staticmethod
    def _divider_x(ctx) -> float:
        vertical = [call for call in ctx.find_calls("draw_line") if call["x1"] == call["x2"]]
        assert len(vertical) == 1, "竖向 Tabs 只应有一条竖直分割线"
        return vertical[0]["x1"]

    def test_left_indicator_hugs_nav_right_edge(self):
        tabs = Tabs(items=_items(), tab_position="left")
        _, runner = _mount(tabs)
        try:
            bar = tabs._bar_width
            assert bar > 0
            title = tabs._title_rects[0]
            rect = tabs._active_indicator_rect()
            assert rect is not None
            x, y, width, height = rect
            # 横向固定贴标签栏右沿，纵向覆盖激活标题
            assert x + width == pytest.approx(bar)
            assert y == pytest.approx(title[1])
            assert height == pytest.approx(title[3])
            # 标题仍保留 vertical_pad_x 内缩，ink bar 不跟内缩矩形
            assert title[0] > 0
            # 内容区从标签栏外沿开始，ink bar 不侵入内容
            content = tabs.items[0].children
            assert content is not None
            assert content.offset_x == pytest.approx(bar)
            assert x + width <= content.offset_x
            assert tabs._content_rect[0] == pytest.approx(bar)
            assert tabs._content_rect[2] == pytest.approx(tabs.width - bar)

            ctx = runner.pump_frame()
            assert self._divider_x(ctx) == pytest.approx(bar)
            ink = self._ink_rect(ctx)
            assert ink is not None
            assert ink.x == pytest.approx(x)
            assert ink.width == pytest.approx(width)
        finally:
            runner.teardown()

    def test_right_indicator_hugs_nav_left_edge(self):
        tabs = Tabs(items=_items(), tab_position="right")
        _, runner = _mount(tabs)
        try:
            boundary = tabs.width - tabs._bar_width
            title = tabs._title_rects[0]
            rect = tabs._active_indicator_rect()
            assert rect is not None
            x, y, width, height = rect
            assert x == pytest.approx(boundary)
            assert y == pytest.approx(title[1])
            assert height == pytest.approx(title[3])
            # 标题在标签栏内左右各缩 vertical_pad_x
            from tiny_gui.ui._metrics import tabs_metrics

            assert title[0] == pytest.approx(boundary + tabs_metrics(tabs.size)["vertical_pad_x"])
            content = tabs.items[0].children
            assert content is not None
            assert content.offset_x == 0
            assert tabs._content_rect[0] == 0
            assert tabs._content_rect[2] == pytest.approx(boundary)
            assert x >= tabs._content_rect[0] + tabs._content_rect[2]

            ctx = runner.pump_frame()
            assert self._divider_x(ctx) == pytest.approx(boundary)
            ink = self._ink_rect(ctx)
            assert ink is not None
            assert ink.x == pytest.approx(x)
        finally:
            runner.teardown()

    def test_vertical_switch_keeps_x_moves_y(self):
        tabs = Tabs(items=_items(), tab_position="left")
        _, runner = _mount(tabs)
        try:
            first = tabs._active_indicator_rect()
            tabs._on_tab_click(1)
            runner.pump_frame()
            second = tabs._active_indicator_rect()
            assert first is not None and second is not None
            assert second[0] == pytest.approx(first[0])
            assert second[2] == pytest.approx(first[2])
            assert second[1] > first[1]
        finally:
            runner.teardown()

    def test_horizontal_indicator_geometry_unchanged(self):
        tabs = Tabs(items=_items(), tab_position="top")
        _, runner = _mount(tabs)
        try:
            title = tabs._title_rects[0]
            ind = float(tabs.effective_indicator_height)
            indicator = tabs._active_indicator_rect()
            assert indicator == pytest.approx(
                (title[0], title[1] + title[3] - ind, title[2], ind)
            )
            assert tabs._bar_width == 0
        finally:
            runner.teardown()


class TestTabsExtra:
    def test_extra_layout_and_hit(self):
        extra = Row(children=[Text("额外内容")])
        tabs = Tabs(items=_items(), tab_bar_extra_content=extra)
        _, runner = _mount(tabs)
        try:
            assert extra.parent is tabs
            assert extra.offset_x > 0
            ctx = runner.pump_frame()
            assert "额外内容" in ctx.texts()
            hit = tabs.find_component_at(
                extra.offset_x + 4, extra.offset_y + extra.height / 2
            )
            assert hit is not None and hit is not tabs
        finally:
            runner.teardown()
