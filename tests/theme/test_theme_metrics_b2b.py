"""B2b 主题令牌回归：feedback + navigation 内部间距/尺寸字面量 → metrics。

对应 ``docs/AUDIT_theme_2026-11-28_fixplan.md`` §B2 的 P2-6/P2-7/P2-8/P2-9/
P2-10/P2-11/P2-12/P2-13/P2-27 与 §0.1 决策 B-4/B-5：

- 组件在 layout / render / 内容重建时读取 ``*_metrics()``，不缓存到 ``__init__``；
- ``SeedTokens(components={"组件": {"key": value}})`` 覆盖生效；
- 默认值 = 迁移前字面量（零视觉变化）由各组件默认几何断言锁定。

Steps 说明：``_metrics.py`` 的 ``COMPONENT_METRICS_SCHEMA`` 尚未注册 ``"Steps"``
别名（B0 缺项，需改 ``_metrics.py``，超出 B2b 写入范围），``register()`` 会以
``Unknown component 'Steps'`` 拒绝；本文件用 ``monkeypatch`` 替换
``navigation.steps.steps_metrics`` 验证组件端的 key 读取，覆盖注册缺口由 Lead 决策。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Any, Dict, Iterator

import pytest

import tiny_gui.ui.navigation.steps as steps_module
from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Button,
    Component,
    ContextMenu,
    Drawer,
    Icon,
    Menu,
    Modal,
    Notification,
    Pagination,
    Popconfirm,
    Popover,
    Spin,
    Steps,
    TabItem,
    Tabs,
    Text,
    Tooltip,
    Window,
)
from tiny_gui.ui._metrics import (
    context_menu_metrics,
    drawer_metrics,
    loading_metrics,
    menu_metrics,
    modal_metrics,
    notification_metrics,
    pagination_metrics,
    popconfirm_metrics,
    popover_metrics,
    steps_metrics,
    tabs_metrics,
    tooltip_metrics,
)
from tiny_gui.ui.feedback.notification import NotificationItem
from tiny_gui.ui.navigation.menu import MenuItem
from tiny_gui.ui.navigation.steps import StepItem

_THEME_SEQ = itertools.count()
_DEFAULT_CONSTRAINTS = BoxConstraints(0, 800, 0, 600)


@contextmanager
def _seeded_theme(components: Dict[str, Dict[str, float]], **seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的组件覆盖主题并切换；退出时恢复原主题名。"""
    original = theme_manager.current_theme.name
    name = f"_b2b_feedback_nav_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _render(component: Component, width: float = 500, height: float = 500) -> HeadlessGraphicsContext:
    """直接 layout + render 到 headless 上下文（不依赖窗口，供纯绘制组件断言）。"""
    component.layout(BoxConstraints(0, width, 0, height))
    context = HeadlessGraphicsContext()
    component.render(context)
    return context


def _text_rect(context: HeadlessGraphicsContext, text: str):
    for call in context.calls:
        if call["method"] == "draw_text" and call["text"] == text:
            return call["rect"]
    raise AssertionError(f"未绘制文本 {text!r}；实际文本={context.texts()}")


def _ellipse_rects(context: HeadlessGraphicsContext):
    return [call["rect"] for call in context.calls if call["method"] == "draw_ellipse"]


def _line_calls(context: HeadlessGraphicsContext):
    return [call for call in context.calls if call["method"] == "draw_line"]


class _LayoutProbe(Component):
    """记录父级传入约束的探针组件（用于读取 layout 分给子组件的几何）。"""

    def __init__(self) -> None:
        super().__init__()
        self.received: Any = None

    def layout(self, constraints: BoxConstraints):
        self.received = constraints
        self.width, self.height = 10.0, 10.0
        return (10.0, 10.0)


# ==================== 默认值（迁移前字面量） ====================


class TestMetricsDefaults:
    """P2b 迁移前的默认几何必须原样保留（零视觉变化基线）。"""

    def test_feedback_defaults_match_pre_migration_literals(self):
        assert modal_metrics() == {
            "width": 520,
            # antd contentPadding = 20px 24px（竖 / 横两档）
            "padding_v": 20,
            "padding_h": 24,
            # antd `headerMarginBottom = marginXS(8)` / `footerMarginTop = marginSM(12)`
            "header_gap": 8,
            "title_icon_gap": 12,
            "content_gap": 12,
            "footer_gap": 8,
            # antd `modalCloseBtnSize = controlHeight(32)`，图标字号 fontSizeLG(16)
            "close_size": 16,
            "close_box_size": 32,
            # Phase 2 ComponentToken：字号 / 图标尺寸 / 表面圆角（Alias 派生）
            "title_font_size": 16,
            "title_line_height": 22,
            "content_font_size": 14,
            "icon_size": 22,
            "border_radius": 8,
        }
        drawer = drawer_metrics()
        # antd Drawer body `padding: paddingLG(24)` 四边等值；footer `paddingXS(8) padding(16)`
        assert (drawer["padding_h"], drawer["padding_v"], drawer["footer_padding_v"]) == (24, 24, 8)
        assert (drawer["header_height"], drawer["close_size"], drawer["close_gap"]) == (56, 24, 8)
        notification = notification_metrics()
        # antd `notificationPadding: paddingMD(20) paddingContentHorizontalLG(24)`
        assert (
            notification["padding_top"],
            notification["padding_bottom"],
            notification["padding_left"],
        ) == (20, 20, 24)
        # padding_right 是废弃别名（组件从未读取）；规范 key 为 group_right。
        assert "padding_right" not in notification
        # antd `notificationCloseButtonSize = controlHeightLG × 0.55` = 22
        assert (notification["icon_size"], notification["close_size"]) == (24, 22)
        assert (notification["group_left"], notification["group_right"]) == (12, 24)
        assert (notification["desc_gap"], notification["close_inset"]) == (8, 24)
        popconfirm = popconfirm_metrics()
        assert (popconfirm["icon_gap"], popconfirm["desc_gap"], popconfirm["icon_size"]) == (8, 4, 14)
        popover = popover_metrics()
        assert (popover["padding_h"], popover["title_gap"], popover["divider_gap"]) == (12, 8, 0)
        assert popover["title_font_size"] == 14
        # antd：minWidth = borderRadius×2 + sizePopupArrow(16) = 28
        assert tooltip_metrics()["min_width"] == 28
        assert loading_metrics()["gap"] == 8

    def test_navigation_defaults(self):
        menu = menu_metrics()
        assert {
            key: menu[key]
            for key in (
                "bar_pad_x",
                "bar_gap",
                "icon_gap",
                "shortcut_gap",
                "hover_inset",
                "indent",
                "base_indent",
                "bar_item_min_width",
                "popup_min_width",
                "arrow_size",
                "divider_height",
            )
        } == {
            "bar_pad_x": 8,
            "bar_gap": 4,
            "icon_gap": 6,
            "shortcut_gap": 16,
            "hover_inset": 4,
            # indent 已按 antd inlineIndent 对齐为 24（P1-18 曾误设为 0）
            "indent": 24,
            "base_indent": 20,
            "bar_item_min_width": 40,
            "popup_min_width": 160,
            # antd menuArrowSize = fontSize/7×5 = 10；divider = lineWidth×3 = 3
            "arrow_size": 10,
            "divider_height": 3,
        }
        context_menu = context_menu_metrics()
        assert (
            context_menu["icon_slot_extra"],
            context_menu["icon_gap"],
            context_menu["label_trailing"],
            context_menu["shortcut_gap"],
        ) == (4, 6, 8, 16)
        steps = steps_metrics()
        assert {key: steps[key] for key in ("circle_gap", "title_gap", "desc_gap", "line_gap")} == {
            "circle_gap": 4,
            "title_gap": 4,
            "desc_gap": 2,
            "line_gap": 4,
        }
        assert (
            steps["vertical_text_gap"],
            steps["vertical_width"],
            steps["check_size"],
            steps["number_size"],
        ) == (8, 200, 4, 8)
        tabs = tabs_metrics(_medium_size())
        assert (tabs["icon_gap"], tabs["extra_gap"], tabs["add_button_width"], tabs["min_tab_width"]) == (
            6,
            8,
            40,
            40,
        )
        pagination = pagination_metrics(_medium_size())
        assert (
            pagination["gap"],
            pagination["simple_label_pad"],
            pagination["jump_gap"],
            pagination["arrow_size"],
            pagination["size_select_width"],
            pagination["jump_input_width"],
        ) == (8, 8, 6, 12, 92, 50)


def _medium_size():
    from tiny_gui.ui.enums import ComponentSize

    return ComponentSize.MEDIUM


# ==================== P2-6 Modal ====================


class TestModalMetrics:
    def test_modal_default_layout_gaps(self):
        modal = Modal(title="标题", content="内容", on_cancel=lambda event: None)
        body = modal._modal_body
        # antd contentPadding = 竖 20 / 横 24（Column 均等 padding 之外由 frame 承担）
        assert modal._modal_body_frame.padding == (24, 20, 24, 20)
        assert body.padding == 0
        # children: [header, SizedBox(header_gap), Text, SizedBox(content_gap), footer]
        # antd `headerMarginBottom = marginXS(8)` / `footerMarginTop = marginSM(12)`
        assert body._children[1].preferred_height == 8
        assert body._children[3].preferred_height == 12
        header = body._children[0]
        # header_bg token 把标题行包进一层 Container（header._children[0]）
        inner_header = header._children[0]._children[0]
        assert inner_header._children[1].preferred_width == 12  # title_icon_gap
        # antd 关闭按钮 32 盒 / 图标 fontSizeLG(16)
        close_button = header._children[1]
        assert close_button.get_preferred_size() == (32, 32)
        assert close_button.size == 16  # close_size
        footer = body._children[4]
        assert footer._children[0]._children[1].preferred_width == 8  # footer_gap

    def test_modal_component_overrides(self):
        components = {
            "Modal": {
                "padding_v": 30,
                "padding_h": 40,
                "header_gap": 20,
                "title_icon_gap": 14,
                "content_gap": 26,
                "footer_gap": 18,
                "close_size": 22,
            }
        }
        with _seeded_theme(components):
            modal = Modal(title="标题", content="内容", on_cancel=lambda event: None)
        body = modal._modal_body
        assert modal._modal_body_frame.padding == (40, 30, 40, 30)
        assert body._children[1].preferred_height == 20
        assert body._children[3].preferred_height == 26
        header = body._children[0]
        assert header._children[0]._children[0]._children[1].preferred_width == 14
        assert header._children[1]._children[0].size == 22
        assert body._children[4]._children[0]._children[1].preferred_width == 18


# ==================== P2-7 Drawer ====================


class TestDrawerMetrics:
    def test_drawer_default_layout(self):
        probe = _LayoutProbe()
        drawer = Drawer(title="T", child=probe, placement="left", open=True)
        drawer.layout(BoxConstraints(0, 400, 0, 300))
        assert probe.offset_x == pytest.approx(24)  # padding_h
        assert probe.offset_y == pytest.approx(56 + 24)  # header_height + padding_v
        assert probe.received.max_width == pytest.approx(378 - 2 * 24)  # panel - 2*padding_h
        # antd drawer body padding = paddingLG(24) 四边等值
        assert probe.received.max_height == pytest.approx(300 - 56 - 2 * 24)

        extra = Text("EX")
        footer = Text("FOOT")
        drawer2 = Drawer(
            title="T", child=_LayoutProbe(), extra=extra, footer=footer, placement="left", open=True
        )
        drawer2.layout(BoxConstraints(0, 400, 0, 300))
        assert extra.offset_x == pytest.approx(378 - 24 - (24 + 8) - extra.width)
        assert extra.offset_y == pytest.approx((56 - extra.height) / 2)
        # antd footer `padding: paddingXS(8) padding(16)`
        assert footer.offset_x == pytest.approx(16)
        assert footer.offset_y == pytest.approx(300 - (footer.height + 2 * 8) + 8)
        assert drawer2._footer_area_height() == pytest.approx(footer.height + 2 * 8)

    def test_drawer_component_overrides(self):
        components = {
            "Drawer": {
                "padding_h": 30,
                "padding_v": 20,
                "footer_padding_v": 20,
                "header_height": 60,
                "close_size": 24,
                "close_gap": 30,
            }
        }
        with _seeded_theme(components):
            probe = _LayoutProbe()
            drawer = Drawer(title="T", child=probe, placement="left", open=True)
            drawer.layout(BoxConstraints(0, 400, 0, 300))
            extra = Text("EX")
            footer = Text("FOOT")
            drawer2 = Drawer(
                title="T", child=_LayoutProbe(), extra=extra, footer=footer, placement="left", open=True
            )
            drawer2.layout(BoxConstraints(0, 400, 0, 300))
            assert probe.offset_x == pytest.approx(30)
            assert probe.offset_y == pytest.approx(60 + 20)
            assert probe.received.max_width == pytest.approx(378 - 2 * 30)
            assert probe.received.max_height == pytest.approx(300 - 60 - 2 * 20)
            assert extra.offset_x == pytest.approx(378 - 30 - (24 + 30) - extra.width)
            # antd footer 横内边距来自独立 token（padding=16），不随 padding_h 覆盖
            assert footer.offset_x == pytest.approx(16)
            assert drawer2._footer_area_height() == pytest.approx(footer.height + 2 * 20)
            assert footer.offset_y == pytest.approx(300 - (footer.height + 2 * 20) + 20)


# ==================== P2-8 Notification ====================


def _mounted_notification(headless_runner):
    window = Window(width=800, height=600)
    headless_runner(window)
    view = Notification()
    window.show_overlay(view, layer="notification")
    item = NotificationItem(title="T", description="D")
    view.add_item(item)
    view.layout(_DEFAULT_CONSTRAINTS)
    return view, item


class TestNotificationMetrics:
    def test_notification_default_item_geometry(self, headless_runner):
        view, item = _mounted_notification(headless_runner)
        assert item.icon is not None
        # antd notificationPadding: paddingMD(20) / paddingContentHorizontalLG(24)
        assert item.icon.offset_x == pytest.approx(24)  # padding_left
        assert item.icon.offset_y == pytest.approx(20)  # padding_top
        assert item.icon.width == pytest.approx(24)  # icon_size
        assert view._get_item_height(item) == pytest.approx(20 + 24 + 20 + 8 + 24)

    def test_notification_component_overrides(self, headless_runner):
        components = {
            "Notification": {
                "padding_top": 16,
                "padding_bottom": 10,
                "padding_left": 21,
                "icon_size": 36,
                "desc_gap": 14,
            }
        }
        with _seeded_theme(components):
            view, item = _mounted_notification(headless_runner)
            assert item.icon is not None
            assert item.icon.offset_x == pytest.approx(21)
            assert item.icon.offset_y == pytest.approx(16)
            assert item.icon.width == pytest.approx(36)
            assert view._get_item_height(item) == pytest.approx(16 + 36 + 10 + 14 + 24)


# ==================== P2-9 Popconfirm / Popover / Tooltip ====================


def _open_popconfirm(headless_runner):
    popconfirm = Popconfirm(title=Text("TITLE"), description=Text("DESC"), child=Button(text="x"))
    window = Window(width=400, height=300, children=[popconfirm])
    runner = headless_runner(window)
    popconfirm.open = True
    runner.pump_frame()
    assert popconfirm._bubble is not None
    return popconfirm._bubble


class TestPopconfirmMetrics:
    def test_popconfirm_default_geometry(self, headless_runner):
        bubble = _open_popconfirm(headless_runner)
        assert bubble._icon_widget.offset_x == pytest.approx(16)  # padding_h
        assert bubble._icon_widget.size == pytest.approx(14)  # icon_size
        assert bubble._title_widget.offset_x == pytest.approx(16 + 14 + 8)  # + icon_gap
        assert bubble._title_widget.offset_y == pytest.approx(12)  # padding_v
        assert bubble._desc_widget.offset_y == pytest.approx(
            bubble._title_widget.offset_y + bubble._title_widget.height + 4
        )

    def test_popconfirm_component_overrides(self, headless_runner):
        components = {
            "Popconfirm": {
                "padding_h": 24,
                "padding_v": 18,
                "icon_gap": 20,
                "desc_gap": 10,
                "icon_size": 28,
            }
        }
        with _seeded_theme(components):
            bubble = _open_popconfirm(headless_runner)
        assert bubble._icon_widget.offset_x == pytest.approx(24)
        assert bubble._icon_widget.size == pytest.approx(28)
        assert bubble._title_widget.offset_x == pytest.approx(24 + 28 + 20)
        assert bubble._title_widget.offset_y == pytest.approx(18)
        assert bubble._title_widget.height == pytest.approx(14)
        assert bubble._desc_widget.offset_y == pytest.approx(18 + 14 + 10)


def _open_popover(headless_runner, content):
    popover = Popover(title="T", content=content, child=Button(text="x"))
    window = Window(width=400, height=300, children=[popover])
    runner = headless_runner(window)
    popover.open = True
    runner.pump_frame()
    assert popover._overlay is not None
    return popover._overlay


class TestPopoverMetrics:
    def test_popover_default_geometry(self, headless_runner):
        bubble = _open_popover(headless_runner, "abc")
        # title_h = font_size(14) + title_gap(8) + divider_gap(0)
        # content_h = font_size_base(14) + line_spacing(4)；padding_v * 2 = 24
        assert bubble.height == pytest.approx(14 + 8 + 0 + 14 + 4 + 2 * 12)

        content_bubble = _open_popover(headless_runner, Text("C"))
        content = content_bubble._children[0]
        assert content.offset_y == pytest.approx(12 + 14 + 8)  # padding_v + font_size + title_gap

    def test_popover_component_overrides(self, headless_runner):
        components = {"Popover": {"padding_v": 20, "title_gap": 18, "divider_gap": 10, "line_spacing": 14}}
        with _seeded_theme(components):
            bubble = _open_popover(headless_runner, "abc")
            content_bubble = _open_popover(headless_runner, Text("C"))
        assert bubble.height == pytest.approx(14 + 18 + 10 + 14 + 14 + 2 * 20)
        content = content_bubble._children[0]
        assert content.offset_y == pytest.approx(20 + 14 + 18)


class TestTooltipMetrics:
    def _open_tooltip(self, headless_runner):
        component = Text("x")
        tooltip = Tooltip(component=component)
        window = Window(width=400, height=300, children=[tooltip])
        runner = headless_runner(window)
        tooltip.show(100, 100)
        runner.pump_frame()
        assert tooltip._overlay is not None
        return tooltip._overlay, component

    def test_tooltip_default_min_width_not_binding(self, headless_runner):
        bubble, component = self._open_tooltip(headless_runner)
        assert component.width > 0
        assert bubble.width == pytest.approx(component.width + 2 * 8)  # 默认 padding_h=8

    def test_tooltip_component_override_min_width(self, headless_runner):
        with _seeded_theme({"Tooltip": {"min_width": 200}}):
            bubble, _component = self._open_tooltip(headless_runner)
        assert bubble.width == pytest.approx(200)


# ==================== P2-10 Menu / ContextMenu ====================


class TestMenuMetrics:
    def test_menu_default_indent_and_icon_gap(self):
        menu = Menu(
            items=[
                MenuItem(
                    "p",
                    "Parent",
                    children=[
                        MenuItem(
                            "c",
                            "Child",
                            children=[MenuItem("g", "Grandchild")],
                        )
                    ],
                )
            ],
            mode="inline",
            open_keys=["p", "c"],
        )
        context = _render(menu, 300, 300)
        # 子项：base_indent(20) + depth×indent(24) + 无图标时补 icon 槽(font_size+8)
        parent_x = _text_rect(context, "Parent").x
        child_x = _text_rect(context, "Child").x
        grandchild_x = _text_rect(context, "Grandchild").x
        assert parent_x == pytest.approx(20)
        assert child_x == pytest.approx(20 + 24 + 14 + 8)
        # 逐级 +inlineIndent(24)，不再退化为 0
        assert grandchild_x - child_x == pytest.approx(24)

        bar = Menu(items=[MenuItem("a", "A", icon="*")], mode="horizontal")
        context = _render(bar, 300, 300)
        # 图标后文字起点 = bar_pad_x(8) + item_pad_x(16) + font_size(14) + 4 + icon_gap(6)
        assert _text_rect(context, "A").x == pytest.approx(8 + 16 + 14 + 4 + 6)

    def test_menu_component_overrides_indent_and_icon_gap(self):
        components = {"Menu": {"indent": 30, "base_indent": 20, "icon_gap": 18}}
        with _seeded_theme(components):
            menu = Menu(
                items=[MenuItem("p", "Parent", children=[MenuItem("c", "Child")])],
                mode="inline",
                open_keys=["p"],
            )
            context = _render(menu, 300, 300)
            bar = Menu(items=[MenuItem("a", "A", icon="*")], mode="horizontal")
            bar_context = _render(bar, 300, 300)
        assert _text_rect(context, "Child").x == pytest.approx(30 + 20 + 14 + 8)
        assert _text_rect(bar_context, "A").x == pytest.approx(8 + 16 + 14 + 4 + 18)


class TestContextMenuMetrics:
    def test_context_menu_default_geometry(self):
        menu = ContextMenu(items=[MenuItem("copy", "Copy", icon="*")])
        menu.visible = True
        context = _render(menu, 400, 300)
        # padding_x(12) + (font_size(14) + icon_slot_extra(4)) + icon_gap(6)
        assert _text_rect(context, "Copy").x == pytest.approx(12 + 14 + 4 + 6)

    def test_context_menu_component_overrides_icon_gap(self):
        components = {"ContextMenu": {"icon_gap": 20, "padding_x": 20, "label_trailing": 16}}
        with _seeded_theme(components):
            menu = ContextMenu(items=[MenuItem("copy", "Copy", icon="*")])
            menu.visible = True
            context = _render(menu, 400, 300)
        assert _text_rect(context, "Copy").x == pytest.approx(20 + 14 + 4 + 20)


# ==================== P2-11 Steps ====================


class TestStepsMetrics:
    def test_steps_default_geometry(self):
        steps = Steps(
            items=[StepItem("Step1"), StepItem("Step2"), StepItem("Step3")],
            current=1,
        )
        context = _render(steps, 500, 500)
        # 圆点顶部 = circle_gap(4)；圆点直径 32（antd iconSize，F-NAV-20），
        # 标题 y = 2*circle_r(16) + circle_gap(4) + title_gap(4)
        assert _ellipse_rects(context)[0].y == pytest.approx(4)
        assert _text_rect(context, "Step1").y == pytest.approx(32 + 4 + 4)
        # 等待项数字最小占位宽 = number_size(8)（两位数按实测宽度取 max，F-NAV-20）
        assert _text_rect(context, "2").width == pytest.approx(8)
        # 已完成对勾第一段线 = cx - check_size(4)
        assert _line_calls(context)[0]["x1"] == pytest.approx(80 - 4)
        # 连接线端点 = cx + circle_r + line_gap(4)
        connector = [call for call in _line_calls(context) if call["y1"] == call["y2"] == 20]
        assert connector[0]["x1"] == pytest.approx(80 + 16 + 4)
        assert connector[0]["x2"] == pytest.approx(160 + 80 - 16 - 4)

        vertical = Steps(items=[StepItem("a")], orientation="vertical")
        assert vertical.get_preferred_size() == (200.0, 80.0)
        vertical_context = _render(vertical, 500, 500)
        # 垂直标题 x = (circle_r + circle_gap) + circle_r + vertical_text_gap(8)
        assert _text_rect(vertical_context, "a").x == pytest.approx(16 + 4 + 16 + 8)

    def test_steps_component_overrides(self, monkeypatch):
        # Steps 未注册组件覆盖别名（需改 _metrics.py），用 monkeypatch 验证组件读取链路。
        custom = dict(steps_metrics())
        custom.update(
            {
                "circle_gap": 10,
                "title_gap": 20,
                "desc_gap": 6,
                "line_gap": 12,
                "vertical_text_gap": 30,
                "vertical_width": 260,
                "check_size": 8,
                "number_size": 16,
            }
        )
        monkeypatch.setattr(steps_module, "steps_metrics", lambda: dict(custom))

        steps = Steps(
            items=[StepItem("Step1"), StepItem("Step2"), StepItem("Step3")],
            current=1,
        )
        context = _render(steps, 500, 500)
        assert _ellipse_rects(context)[0].y == pytest.approx(10)
        assert _text_rect(context, "Step1").y == pytest.approx(32 + 10 + 20)
        assert _text_rect(context, "2").width == pytest.approx(16)
        assert _line_calls(context)[0]["x1"] == pytest.approx(80 - 8)
        connector = [call for call in _line_calls(context) if call["y1"] == call["y2"] == 26]
        assert connector[0]["x1"] == pytest.approx(80 + 16 + 12)

        vertical = Steps(items=[StepItem("a")], orientation="vertical")
        assert vertical.get_preferred_size() == (260.0, 80.0)
        vertical_context = _render(vertical, 500, 500)
        assert _text_rect(vertical_context, "a").x == pytest.approx(16 + 10 + 16 + 30)


# ==================== P2-12 Tabs ====================


class TestTabsMetrics:
    def test_tabs_default_icon_gap_extra_and_add_width(self):
        tabs = Tabs(items=[TabItem("k", "A", icon=Icon("*", size=10))])
        context = _render(tabs, 400, 200)
        # 文字起点 = 图标宽 10 + icon_gap(6)
        assert _text_rect(context, "A").x == pytest.approx(10 + 6)

        extra = Text("EX")
        tabs_with_extra = Tabs(items=[TabItem("k", "A")], tab_bar_extra_content=extra)
        tabs_with_extra.layout(BoxConstraints(0, 400, 0, 200))
        assert tabs_with_extra.width - extra.offset_x - extra.width == pytest.approx(8)

        editable = Tabs(items=[TabItem("k", "A")], type="editable-card")
        editable.layout(BoxConstraints(0, 400, 0, 200))
        assert editable._add_button is not None
        assert editable._add_button.width == pytest.approx(40)

        overflow = Tabs(items=[TabItem(str(i), "x") for i in range(10)])
        overflow.layout(BoxConstraints(0, 200, 0, 200))
        assert overflow._tab_titles[0].width == pytest.approx(40)  # min_tab_width 兜底

    def test_tabs_component_overrides(self):
        components = {
            "Tabs": {"icon_gap": 20, "extra_gap": 30, "add_button_width": 60, "min_tab_width": 90}
        }
        with _seeded_theme(components):
            tabs = Tabs(items=[TabItem("k", "A", icon=Icon("*", size=10))])
            context = _render(tabs, 400, 200)
            extra = Text("EX")
            tabs_with_extra = Tabs(items=[TabItem("k", "A")], tab_bar_extra_content=extra)
            tabs_with_extra.layout(BoxConstraints(0, 400, 0, 200))
            editable = Tabs(items=[TabItem("k", "A")], type="editable-card")
            editable.layout(BoxConstraints(0, 400, 0, 200))
            overflow = Tabs(items=[TabItem(str(i), "x") for i in range(10)])
            overflow.layout(BoxConstraints(0, 200, 0, 200))
        assert _text_rect(context, "A").x == pytest.approx(10 + 20)
        assert tabs_with_extra.width - extra.offset_x - extra.width == pytest.approx(30)
        assert editable._add_button is not None
        assert editable._add_button.width == pytest.approx(60)
        assert overflow._tab_titles[0].width == pytest.approx(90)


# ==================== P2-13 Pagination ====================


class TestPaginationMetrics:
    def test_pagination_default_gap(self):
        pagination = Pagination(total=100)
        assert pagination.gap is None
        # antd itemSpacing：默认档 marginXS(8)
        assert pagination.effective_gap == 8
        rects = pagination._get_pager_rects()
        assert rects[1][1] == pytest.approx(pagination.effective_btn_size + 8)

    def test_pagination_component_override_gap(self):
        with _seeded_theme({"Pagination": {"gap": 20}}):
            pagination = Pagination(total=100)
            assert pagination.effective_gap == 20
            rects = pagination._get_pager_rects()
            assert rects[1][1] == pytest.approx(pagination.effective_btn_size + 20)


# ==================== P2-27 Spin tip 间距 ====================


class TestSpinTipMetrics:
    def test_spin_default_tip_gap(self):
        spin = Spin(tip="Loading")
        spin.layout(BoxConstraints(0, 500, 0, 500))
        context = HeadlessGraphicsContext()
        spin.render(context)
        assert spin.width == pytest.approx(24 + 8 + len("Loading") * 12 * 0.6)
        # tip 绘制起点 = 指示器直径 + gap(8)
        assert _text_rect(context, "Loading").x == pytest.approx(24 + 8)

    def test_spin_component_override_gap(self):
        with _seeded_theme({"Loading": {"gap": 16}}):
            spin = Spin(tip="Loading")
            spin.layout(BoxConstraints(0, 500, 0, 500))
            context = HeadlessGraphicsContext()
            spin.render(context)
            assert spin.width == pytest.approx(24 + 16 + len("Loading") * 12 * 0.6)
            assert _text_rect(context, "Loading").x == pytest.approx(24 + 16)
