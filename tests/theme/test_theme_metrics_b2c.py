"""B2c 主题令牌回归：display / form 剩余内部间距/尺寸字面量 → ``*_metrics()``。

对应 ``docs/AUDIT_theme_2026-11-28_fixplan.md`` §B2 的 P2-14～P2-24 / P2-26：

- Card / Timeline / Upload / Tree / Image 预览浮层；
- Select / Cascader / RangePicker / PickerFooter / Calendar / Transfer;
- Checkbox / Radio / Switch / Slider 标签间距、Input / Segmented / TreeSelect / InputNumber;
- Console 滚动条间距。

约定：
- 组件在 layout / render / 内容重建时读取 metrics，不在 ``__init__`` 缓存；
- ``SeedTokens(components={"组件": {"key": value}})`` 覆盖生效（每个 P2 项至少 1 个几何断言）；
- 默认值 = 迁移前字面量（零视觉变化）由各组件默认几何断言锁定。
"""

from __future__ import annotations

import datetime as dt
import itertools
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional

from tests.ui.display._spy_context import SpyContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Card,
    Cascader,
    Checkbox,
    CheckboxGroup,
    Component,
    ComponentSize,
    Console,
    Icon,
    Input,
    InputNumber,
    InputType,
    Radio,
    RadioGroup,
    RangePicker,
    Segmented,
    SegmentedOption,
    Select,
    Slider,
    Switch,
    Text,
    Timeline,
    TimelineItem,
    Transfer,
    TransferItem,
    Tree,
    TreeNode,
    TreeSelect,
    Upload,
    UploadFile,
    Window,
)
from tiny_gui.ui._metrics import (
    card_metrics,
    cascader_metrics,
    checkbox_metrics,
    console_metrics,
    control_metrics,
    date_panel_metrics,
    input_number_metrics,
    picker_metrics,
    radio_metrics,
    resolve_component_tokens,
    segmented_metrics,
    select_metrics,
    slider_metrics,
    switch_metrics,
    timeline_metrics,
    transfer_metrics,
    tree_metrics,
    tree_select_metrics,
    upload_metrics,
)
from tiny_gui.ui.display.image import _show_image_preview
from tiny_gui.ui.form._calendar_panel import Calendar as CalendarPanel
from tiny_gui.ui.form._picker_panel import PickerFooter
from tiny_gui.ui.layouts import Column, Container, Row

_THEME_SEQ = itertools.count()


@contextmanager
def _seeded_theme(components: Optional[Dict[str, Dict[str, Any]]] = None, **seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的组件覆盖主题并切换；退出时恢复原主题名。"""
    original = theme_manager.current_theme.name
    name = f"_b2c_display_form_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components or {}, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _walk(component: Component) -> Iterator[Component]:
    yield component
    for child in getattr(component, "_children", ()):
        yield from _walk(child)


def _render(component: Component, width: float = 500, height: float = 500) -> SpyContext:
    component.layout(BoxConstraints(0, width, 0, height))
    context = SpyContext()
    component.render(context)
    return context


def _text_calls(context: SpyContext, text: str) -> List[Dict[str, Any]]:
    return [call for call in context.calls if call["method"] == "draw_text" and call["text"] == text]


def _rect_calls(context: SpyContext) -> List[Dict[str, Any]]:
    return [call for call in context.calls if call["method"] == "draw_rectangle"]


def _containers(component: Component) -> List[Container]:
    return [node for node in _walk(component) if isinstance(node, Container)]


def _columns(component: Component) -> List[Column]:
    return [node for node in _walk(component) if isinstance(node, Column)]


def _rows(component: Component) -> List[Row]:
    return [node for node in _walk(component) if isinstance(node, Row)]


# ==================== P2-14 Card ====================


class TestCardMetrics:
    def test_defaults_are_migration_literals(self):
        metrics = card_metrics()
        assert metrics["header_gap"] == 4
        assert metrics["content_gap"] == 8
        assert metrics["actions_gap"] == 16
        # antd Card actions：li 上下外边距 paddingSM(12)
        assert metrics["actions_padding"] == 12
        assert metrics["loading_size"] == 24

        card = Card(title="T", subtitle="S", children=[Text(text="body")], actions=[Text(text="op")])
        spacings = {getattr(node, "spacing", None) for node in _walk(card)}
        assert {4, 8, 16} <= spacings
        assert (12, 12, 12, 12) in {container.padding for container in _containers(card)}
        loading_default = Card(title="T", loading=True)._loading_view
        assert loading_default is not None
        assert loading_default.avatar is not None
        assert loading_default.avatar.size == 24

    def test_component_overrides_drive_geometry(self):
        with _seeded_theme(
            {
                "Card": {
                    "header_gap": 12,
                    "content_gap": 6,
                    "actions_gap": 10,
                    "actions_padding": 20,
                    "loading_size": 40,
                }
            }
        ):
            card = Card(title="T", subtitle="S", children=[Text(text="body")], actions=[Text(text="op")])
            spacings = {getattr(node, "spacing", None) for node in _walk(card)}
            assert {12, 6, 10} <= spacings
            assert (20, 20, 20, 20) in {container.padding for container in _containers(card)}
            loading_card = Card(title="T", loading=True)
            loading_skeleton = loading_card._loading_view
            assert loading_skeleton is not None
            assert loading_skeleton.avatar is not None
            assert loading_skeleton.avatar.size == 40
            loading_card.layout(BoxConstraints.tight(300.0, 200.0))
            assert loading_skeleton.loading is True


# ==================== P2-15 Timeline ====================


class TestTimelineMetrics:
    def test_defaults_and_override_drive_row_rhythm(self):
        metrics = timeline_metrics()
        assert metrics["row_gap"] == 4
        assert metrics["min_height"] == 50

        timeline = Timeline(items=[TimelineItem(title="T", content="C", timestamp="TS")])
        assert timeline.get_preferred_size()[1] == 56.0
        context = _render(timeline, 300, 200)
        default_y = {call["text"]: call["rect"].y for call in context.calls if call["method"] == "draw_text"}
        assert default_y["T"] == 0
        assert default_y["C"] == 14 + 4
        # antd：Timeline 正文继承 fontSize(14)
        assert default_y["TS"] == default_y["C"] + metrics["content_font_size"] + 4

        with _seeded_theme({"Timeline": {"row_gap": 10, "min_height": 70}}):
            timeline = Timeline(items=[TimelineItem(title="T", content="C", timestamp="TS")])
            assert timeline.get_preferred_size()[1] == 70.0
            context = _render(timeline, 300, 200)
            seeded_y = {call["text"]: call["rect"].y for call in context.calls if call["method"] == "draw_text"}
            assert seeded_y["C"] == 14 + 10
            assert seeded_y["TS"] == seeded_y["C"] + metrics["content_font_size"] + 10


# ==================== P2-16 Upload ====================


def _single_file_upload() -> Upload:
    return Upload(
        file_list=[
            UploadFile(name="a.txt", path="a.txt", size=10, progress=50.0, status="uploading"),
        ]
    )


class TestUploadRowMetrics:
    def test_defaults_are_migration_literals(self):
        metrics = upload_metrics()
        assert metrics["row_padding_x"] == 8
        assert metrics["row_padding_y"] == 5
        assert metrics["status_width"] == 70
        assert metrics["bar_width"] == 40
        assert metrics["bar_height"] == 4
        assert metrics["remove_size"] == 16
        assert metrics["row_gap"] == 2

        upload = _single_file_upload()
        upload.layout(BoxConstraints.tight(360.0, 200.0))
        context = SpyContext()
        upload.render(context)

        assert upload._remove_rects[0] == (338.0, 97.0, 16, 16)
        name_rect = _text_calls(context, "a.txt")[0]["rect"]
        status_rect = _text_calls(context, "50%")[0]["rect"]
        assert (name_rect.x, name_rect.y) == (8, 97)
        assert (status_rect.x, status_rect.width) == (360 - 140, 70)
        row_bg = [call for call in _rect_calls(context) if call["rect"].height == 26]
        bar = [call for call in _rect_calls(context) if call["rect"].height == 4]
        assert row_bg and (row_bg[0]["rect"].width, row_bg[0]["rect"].x) == (360.0, 0)
        assert bar and (bar[0]["rect"].x, bar[0]["rect"].width) == (294.0, 40)

    def test_component_overrides_drive_row_geometry(self):
        with _seeded_theme(
            {
                "Upload": {
                    "row_padding_x": 12,
                    "row_padding_y": 8,
                    "status_width": 60,
                    "bar_width": 30,
                    "bar_height": 8,
                    "remove_size": 20,
                    "row_gap": 4,
                }
            }
        ):
            upload = _single_file_upload()
            upload.layout(BoxConstraints.tight(360.0, 200.0))
            # 未布局前也可直接断言命中矩形（layout 内读 metrics）
            assert upload._remove_rects[0] == (360 - 20 - 12 + 4, 92 + (28 - 4 - 20) / 2, 20, 20)

            upload._remove_hovered = 0
            context = SpyContext()
            upload.render(context)

            name_rect = _text_calls(context, "a.txt")[0]["rect"]
            status_rect = _text_calls(context, "50%")[0]["rect"]
            assert (name_rect.x, name_rect.y) == (12, 92 + 8)
            assert (status_rect.x, status_rect.width) == (360 - 120, 60)

            row_bg = [call for call in _rect_calls(context) if call["rect"].height == 28 - 4]
            bars = [call for call in _rect_calls(context) if call["rect"].height == 8]
            hover = [
                call
                for call in _rect_calls(context)
                if call["rect"].width == 20 + 4 and call["rect"].height == 20 + 4
            ]
            assert row_bg and row_bg[0]["rect"].height == 24
            assert bars and (bars[0]["rect"].x, bars[0]["rect"].width) == (
                360 - (12 + 20 + 4 + 30),
                30,
            )
            assert bars[0]["radius"] == 4.0  # 胶囊半径 = bar_height/2（B-2）
            assert hover and hover[0]["rect"].x == 360 - 20 - 12
            assert hover[0]["radius"] == 12.0  # (remove_size + row_gap) / 2


# ==================== P2-17 Tree ====================


def _tree_nodes() -> List[TreeNode]:
    return [TreeNode(title="root", key="r", children=[TreeNode(title="child", key="c")])]


class TestTreeSearchAndIndentMetrics:
    def test_defaults_lock_search_bar_and_gaps(self, monkeypatch):
        import tiny_gui.ui.display.tree as tree_module

        monkeypatch.setattr(tree_module, "paint_glyph_cached", lambda *args, **kwargs: None)
        metrics = tree_metrics()
        assert (metrics["search_pad_y"], metrics["search_height"]) == (4, 36)
        # antd：switcher 字形 10；勾选框 16；switcher / checkbox 右侧间距 = (24 - 16) / 2 = 4
        assert (metrics["text_gap"], metrics["checkbox_gap"], metrics["arrow_size"]) == (4, 4, 10)

        tree = Tree(tree_data=_tree_nodes(), show_search=True, checkable=True)
        tree.layout(BoxConstraints(0, 420, 0, 320))
        assert tree._search_height == 36.0
        assert tree._search_input.height == 28.0
        assert tree._search_input.offset_y == 4.0

        tree = Tree(tree_data=_tree_nodes(), checkable=True)
        tree.layout(BoxConstraints(0, 420, 0, 320))
        context = SpyContext()
        tree.render(context)
        # antd：switcher 24 + text_gap 4 + checkbox 16 + checkbox_gap 4 + wrapper paddingInline 8
        assert _text_calls(context, "root")[0]["rect"].x == 24 + 4 + 16 + 4 + 8

    def test_component_overrides_drive_search_and_indent(self, monkeypatch):
        captured: List[float] = []

        import tiny_gui.ui.display.tree as tree_module

        def fake_paint_glyph_cached(context, owner, key, factory, x, y, size, *, color=None):
            captured.append(size)

        monkeypatch.setattr(tree_module, "paint_glyph_cached", fake_paint_glyph_cached)

        with _seeded_theme(
            {
                "Tree": {
                    "search_pad_y": 6,
                    "search_height": 44,
                    "text_gap": 30,
                    "checkbox_gap": 26,
                    "arrow_size": 16,
                }
            }
        ):
            tree = Tree(tree_data=_tree_nodes(), show_search=True, checkable=True)
            tree.layout(BoxConstraints(0, 420, 0, 320))
            assert tree._search_height == 44.0
            assert tree._search_input.height == 44 - 6 * 2
            assert tree._search_input.offset_y == 6.0

            tree = Tree(tree_data=_tree_nodes(), checkable=True)
            tree.layout(BoxConstraints(0, 420, 0, 320))
            context = SpyContext()
            tree.render(context)
            assert _text_calls(context, "root")[0]["rect"].x == 24 + 30 + 16 + 26 + 8
            assert captured == [16.0]
            # 勾选框尺寸 = controlHeight/2 = 16（antd controlInteractiveSize）
            assert any(
                call["rect"].width == 16 and call["rect"].height == 16
                for call in _rect_calls(context)
            )


# ==================== P2-18 Image 预览浮层 ====================


class _FakeWindow:
    width = 800
    height = 600

    def __init__(self):
        self.overlays: List[Any] = []

    def show_overlay(self, component, **kwargs):
        self.overlays.append(component)
        return SimpleNamespace(close=lambda: None)


def _preview_viewer() -> Component:
    window = _FakeWindow()
    _show_image_preview(window, ["missing-a.png", "missing-b.png"], 0)
    assert len(window.overlays) == 1
    viewer = window.overlays[0].child
    assert viewer is not None
    return viewer


class TestImagePreviewMetrics:
    def _layout_viewer(self, width=800.0, height=600.0):
        viewer = _preview_viewer()
        viewer.layout(BoxConstraints(0, width, 0, height))
        return viewer

    def test_preview_control_geometry_defaults_follow_antd(self):
        viewer = self._layout_viewer()
        image, prev_btn, next_btn, close_btn, counter = viewer._children
        assert image.offset_x == 0 and image.width == 800
        assert image.height == 420
        assert image.offset_y == (600 - 420) / 2
        # 操作件 42，边距 12，贴边垂直居中；关闭件贴右上角
        assert (prev_btn.width, prev_btn.height) == (42, 42)
        assert (prev_btn.offset_x, prev_btn.offset_y) == (12, (600 - 42) / 2)
        assert (next_btn.offset_x, next_btn.offset_y) == (800 - 12 - 42, (600 - 42) / 2)
        assert (close_btn.offset_x, close_btn.offset_y) == (800 - 12 - 42, 12)
        # 计数贴底居中，距底 32
        assert counter.offset_x == (800 - counter.width) / 2
        assert counter.offset_y + counter.height == 600 - 32

    def test_preview_spacing_follows_seed_spacing_unit(self):
        with _seeded_theme(spacing_unit=6) as theme:
            assert (theme.spacing_xs, theme.spacing_md) == (12, 24)
            tokens = resolve_component_tokens("PreviewGroup")
            viewer = self._layout_viewer()
            _image, prev_btn, _next_btn, _close_btn, _counter = viewer._children
            assert prev_btn.width == tokens["preview_control_size"] == 54
            assert prev_btn.offset_x == tokens["preview_control_margin"] == 18
            assert tokens["preview_footer_offset"] == theme.spacing_xl

    def test_preview_geometry_follows_component_overrides(self):
        with _seeded_theme(
            components={
                "PreviewGroup": {
                    "preview_control_size": 30,
                    "preview_control_icon_size": 10,
                    "preview_control_margin": 5,
                    "preview_footer_offset": 7,
                    "preview_image_max_height_ratio": 50,
                }
            }
        ):
            viewer = self._layout_viewer()
            image, prev_btn, next_btn, close_btn, counter = viewer._children
            assert image.height == 300
            assert (prev_btn.width, prev_btn.height) == (30, 30)
            assert prev_btn.offset_x == 5
            assert next_btn.offset_x == 800 - 5 - 30
            assert (close_btn.offset_x, close_btn.offset_y) == (800 - 5 - 30, 5)
            assert counter.offset_y + counter.height == 600 - 7


# ==================== P2-19 Select ====================


def _grouped_options() -> List[Any]:
    return [
        {"label": "a", "value": "a"},
        {"label": "G", "options": [{"label": "b", "value": "b"}]},
    ]


def _open_select(headless_runner, **kwargs) -> Select:
    select = Select(options=_grouped_options(), **kwargs)
    window = Window(title="t", width=400, height=300, children=[select])
    runner = headless_runner(window)
    runner.pump_frame()
    select._open_dropdown()
    runner.pump_frame()
    return select


class TestSelectMetrics:
    def test_defaults_lock_option_and_chip_geometry(self, headless_runner):
        metrics = select_metrics(ComponentSize.MEDIUM)
        assert (metrics["option_padding_x"], metrics["group_indent"]) == (12, 12)
        assert (metrics["chip_padding_x"], metrics["chip_gap"], metrics["chip_close_gap"]) == (6, 4, 2)
        assert (metrics["clear_slot"], metrics["clear_icon_size"], metrics["icon_gap"]) == (18, 12, 6)
        assert metrics["empty_padding"] == 10
        assert metrics["panel_padding"] == 4
        assert metrics["option_border_radius"] == 4

        select = _open_select(headless_runner)
        overlay = select._overlay
        pads = [row.padding for row in overlay._option_rows]
        assert (12, 0, 12, 0) in pads
        assert (24, 0, 12, 0) in pads

        select = _open_select(headless_runner, mode="multiple", value=["a"], allow_clear=True)
        assert select._multi_view is not None
        assert select._multi_view._chip_fixed_width() == 6 * 2 + 10 + 2
        assert select._clear_icon_rect()[2] == 12.0

        select = _open_select(headless_runner, show_search=True)
        select._filter_text = "zzz"
        select._overlay._rebuild()
        no_result = [
            node
            for node in _containers(select._overlay._dropdown_panel)
            if node.padding == (10, 10, 10, 10)
        ]
        assert no_result

    def test_component_overrides_drive_option_chip_and_clear(self, headless_runner):
        with _seeded_theme(
            {
                "Select": {
                    "option_padding_x": 16,
                    "group_indent": 20,
                    "chip_padding_x": 10,
                    "chip_gap": 8,
                    "chip_close_gap": 4,
                    "clear_slot": 24,
                    "clear_icon_size": 18,
                    "icon_gap": 10,
                    "empty_padding": 16,
                }
            }
        ):
            select = _open_select(headless_runner)
            pads = [row.padding for row in select._overlay._option_rows]
            assert (16, 0, 16, 0) in pads
            assert (16 + 20, 0, 16, 0) in pads

            select = _open_select(headless_runner, mode="multiple", value=["a", "b"], allow_clear=True)
            select.layout(BoxConstraints.tight(240.0, 32.0))
            assert select._multi_view._chip_fixed_width() == 10 * 2 + 10 + 4
            chips = select._multi_view._chips
            assert len(chips) == 2
            assert chips[1][1] - (chips[0][1] + chips[0][3]) == 8

            rect = select._clear_icon_rect()
            assert rect[2] == 18.0
            # 右让位 = padding_x + 箭头 12 + icon_gap + clear_slot，clear 图标在槽内居中
            assert rect[0] == select.width - 11 - 12 - 10 - 24 + (24 - 18) / 2

            select = _open_select(headless_runner, show_search=True)
            select._filter_text = "zzz"
            select._overlay._rebuild()
            no_result = [
                node
                for node in _containers(select._overlay._dropdown_panel)
                if node.padding == (16, 16, 16, 16)
            ]
            assert no_result


# ==================== P2-20 Cascader ====================


def _make_cascader(**kwargs) -> Cascader:
    return Cascader(
        options=[
            {"value": "a", "label": "A", "children": [{"value": "a1", "label": "A1"}]},
            {"value": "b", "label": "B"},
        ],
        **kwargs,
    )


class TestCascaderMetrics:
    def test_defaults_lock_trigger_and_panel_geometry(self):
        metrics = cascader_metrics(ComponentSize.MEDIUM)
        assert (metrics["row_padding_x"], metrics["row_gap"]) == (12, 8)
        assert (metrics["panel_padding"], metrics["search_gap"], metrics["icon_gap"]) == (4, 4, 4)
        assert (metrics["tag_gap"], metrics["icon_size"]) == (4, 12)
        assert (metrics["menu_width"], metrics["trigger_width"], metrics["max_height"]) == (111, 184, 180)

        cascader = _make_cascader()
        cascader.layout(BoxConstraints.tight(240.0, 32.0))
        assert cascader._arrow_icon.width == 12.0

        cascader = _make_cascader()
        cascader._request_open(True)
        panel = cascader._panel
        assert panel is not None
        rows = panel._column_rows[0]
        assert rows[0].padding == (12, 0, 12, 0)
        assert rows[0]._children[0].spacing == 8

    def test_component_overrides_drive_trigger_and_panel(self):
        with _seeded_theme(
            {
                "Cascader": {
                    "row_padding_x": 16,
                    "row_gap": 10,
                    "panel_padding": 8,
                    "search_gap": 8,
                    "icon_gap": 8,
                    "tag_gap": 8,
                    "icon_size": 16,
                }
            }
        ):
            cascader = _make_cascader(allow_clear=True, value=["b"])
            cascader._hovered = True
            cascader._sync_clear_visibility()
            cascader.layout(BoxConstraints.tight(240.0, 32.0))
            assert cascader._arrow_icon.width == 16.0
            assert cascader._clear_icon.width == 16.0
            assert cascader._arrow_icon.offset_x == 240 - 12 - 16
            assert cascader._clear_icon.offset_x == 240 - 12 - 16 - 8 - 16

            cascader = _make_cascader(show_search=True)
            cascader._request_open(True)
            panel = cascader._panel
            assert panel is not None
            rows = panel._column_rows[0]
            assert rows[0].padding == (16, 0, 16, 0)
            assert rows[0]._children[0].spacing == 10
            assert panel._search_height() == 32 - 8 * 2
            # 面板左右内边距 + 搜索 gap：宽度 = 列宽 + 2*panel_padding
            panel.layout(BoxConstraints(0, 600, 0, 400))
            assert panel._columns[0].offset_x == 8
            assert panel._search_input.offset_x == 8


# ==================== P2-21 RangePicker / PickerFooter / Calendar ====================


class TestPickerMetrics:
    def test_defaults_lock_trigger_footer_and_calendar(self):
        metrics = picker_metrics(ComponentSize.MEDIUM)
        assert (metrics["preset_gap"], metrics["preset_width"]) == (2, 96)
        assert (metrics["icon_size"], metrics["sep_width"]) == (14, 14)
        assert metrics["border_radius"] == 6
        assert (metrics["clear_slot"], metrics["footer_link_pad_x"], metrics["footer_padding_h"]) == (18, 4, 8)
        panel_metrics = date_panel_metrics()
        assert (panel_metrics["title_gap"], panel_metrics["title_padding_x"], panel_metrics["nav_gap"]) == (4, 4, 8)

        range_picker = RangePicker(presets=[{"label": "last7", "value": ("2024-06-01", "2024-06-08")}])
        range_picker.layout(BoxConstraints.tight(300.0, 32.0))
        trigger = range_picker._trigger
        assert trigger._icon.width == 14.0
        assert trigger.clear_rect()[2] == 14.0
        assert trigger._text_areas() == (11.0, 138.0, 113.0, 113.0)

        panel = range_picker._build_panel()
        panel.layout(BoxConstraints(0, 600, 0, 500))
        preset_box = [
            node for node in _containers(panel) if node._children and isinstance(node._children[0], Column)
        ]
        assert preset_box and preset_box[0].width == 96
        assert preset_box[0]._children[0].spacing == 2

        footer = PickerFooter(
            height=38, today_text="today", on_today=lambda: None, ok_text="OK", on_ok=lambda: None
        )
        content = footer._children[1]
        assert content.padding == (8, 0, 12, 0)
        link = [node for node in _walk(footer) if isinstance(node, Container) and node.padding == (4, 0, 4, 0)]
        assert link

        calendar = CalendarPanel(value=dt.date(2024, 6, 1))
        calendar.layout(BoxConstraints.tight(288.0, 400.0))
        assert calendar._title_date.spacing == 4
        assert calendar._title_date._children[0].padding == (4, 0, 4, 0)
        assert calendar._nav_prev.offset_x - calendar._nav_super_prev.offset_x == 28 + 8

    def test_component_overrides_drive_picker_geometry(self):
        with _seeded_theme(
            {
                "DatePicker": {
                    "preset_gap": 6,
                    "preset_width": 120,
                    "icon_size": 18,
                    "sep_width": 20,
                    "clear_slot": 26,
                },
                "Picker": {
                    "footer_link_pad_x": 8,
                    "footer_padding_h": 12,
                },
                "Calendar": {
                    "title_gap": 10,
                    "title_padding_x": 8,
                    "nav_gap": 14,
                },
            }
        ):
            range_picker = RangePicker(
                presets=[{"label": "last7", "value": ("2024-06-01", "2024-06-08")}]
            )
            range_picker.layout(BoxConstraints.tight(300.0, 32.0))
            trigger = range_picker._trigger
            assert trigger._icon.width == 18.0
            assert trigger.clear_rect()[2] == 18.0
            # sep_width 变大 → 左右文本区收窄（(239 - 11 - 20) / 2 = 104）
            assert trigger._text_areas() == (11.0, 135.0, 104.0, 104.0)

            panel = range_picker._build_panel()
            panel.layout(BoxConstraints(0, 800, 0, 500))
            preset_box = [
                node for node in _containers(panel) if node._children and isinstance(node._children[0], Column)
            ]
            assert preset_box and preset_box[0].width == 120
            assert preset_box[0]._children[0].spacing == 6

            footer = PickerFooter(
                height=38, today_text="today", on_today=lambda: None, ok_text="OK", on_ok=lambda: None
            )
            assert footer._children[1].padding == (12, 0, 12 + 8, 0)
            link = [
                node
                for node in _walk(footer)
                if isinstance(node, Container) and node.padding == (8, 0, 8, 0)
            ]
            assert link

            calendar = CalendarPanel(value=dt.date(2024, 6, 1))
            calendar.layout(BoxConstraints.tight(288.0, 400.0))
            assert calendar._title_date.spacing == 10
            assert calendar._title_date._children[0].padding == (8, 0, 8, 0)
            assert calendar._nav_prev.offset_x - calendar._nav_super_prev.offset_x == 28 + 14


# ==================== P2-22 Checkbox / Radio / Switch / Slider ====================


class TestCheckboxRadioSwitchSliderLabelGap:
    def test_defaults_lock_label_gap(self):
        assert checkbox_metrics(ComponentSize.MEDIUM)["label_gap"] == 8
        assert radio_metrics(ComponentSize.MEDIUM)["label_gap"] == 8
        assert switch_metrics(ComponentSize.MEDIUM)["label_gap"] == 8

        checkbox = Checkbox(text="label")
        context = _render(checkbox, 300, 40)
        assert _text_calls(context, "label")[0]["rect"].x == 16 + 8

        radio = Radio(text="label")
        context = _render(radio, 300, 40)
        assert _text_calls(context, "label")[0]["rect"].x == 16 + 8

        switch = Switch(text="label")
        context = _render(switch, 300, 40)
        assert _text_calls(context, "label")[0]["rect"].x == 44 + 8

        assert CheckboxGroup(options=["a", "b"]).spacing == 8
        assert RadioGroup(options=["a", "b"]).spacing == 8

    def test_component_overrides_drive_label_gap_and_group_spacing(self):
        with _seeded_theme(
            {
                "Checkbox": {"label_gap": 12},
                "Radio": {"label_gap": 14},
                "Switch": {"label_gap": 16},
            }
        ) as theme:
            checkbox = Checkbox(text="label")
            context = _render(checkbox, 300, 40)
            assert _text_calls(context, "label")[0]["rect"].x == 16 + 12

            radio = Radio(text="label")
            context = _render(radio, 300, 40)
            assert _text_calls(context, "label")[0]["rect"].x == 16 + 14

            switch = Switch(text="label")
            context = _render(switch, 300, 40)
            assert _text_calls(context, "label")[0]["rect"].x == 44 + 16

            # 组默认 spacing 跟随主题 spacing_xs（显式值优先）
            with _seeded_theme(spacing_unit=6) as spacing_theme:
                assert spacing_theme.spacing_xs == 12
                assert CheckboxGroup(options=["a", "b"]).spacing == 12
                assert RadioGroup(options=["a", "b"]).spacing == 12
            assert CheckboxGroup(options=["a", "b"], spacing=20).spacing == 20
            assert theme.spacing_xs == 8

    def test_slider_value_gap_and_text_width(self):
        metrics = slider_metrics(ComponentSize.MEDIUM)
        assert (metrics["value_gap"], metrics["value_text_width"]) == (8, 80)

        slider = Slider(show_value=True)
        slider.layout(BoxConstraints(0, 240, 0, 40))
        rect = slider._get_value_text_rect()
        assert (rect.x, rect.width) == (slider.width + 8, 80)

        with _seeded_theme({"Slider": {"value_gap": 14, "value_text_width": 100}}):
            slider = Slider(show_value=True)
            slider.layout(BoxConstraints(0, 240, 0, 40))
            rect = slider._get_value_text_rect()
            assert (rect.x, rect.width) == (slider.width + 14, 100)


# ==================== P2-23 Input / Segmented / TreeSelect / InputNumber ====================


class TestInputSegmentedTreeSelectInputNumberMetrics:
    def test_defaults_lock_internal_gaps(self):
        metrics = control_metrics(ComponentSize.MEDIUM, component="Input")
        assert (metrics["icon_gap"], metrics["addon_pad_x"], metrics["resize_handle_size"]) == (4, 11, 12)
        assert input_number_metrics()["stepper_width"] == 22
        assert segmented_metrics(ComponentSize.MEDIUM)["item_gap"] == 4
        tree_select = tree_select_metrics()
        assert (tree_select["icon_gap"], tree_select["tag_gap"], tree_select["icon_size"]) == (4, 4, 12)
        assert tree_select["trigger_width"] == 220
        assert (tree_select["panel_padding_v"], tree_select["panel_padding_h"]) == (8, 4)

        inp = Input(value="secret", type=InputType.PASSWORD, allow_clear=True, visibility_toggle=True, show_count=True)
        inp.layout(BoxConstraints.tight(320.0, 32.0))
        assert inp._control_gap == 4
        assert inp._addon_pad_x == 11
        assert inp._resize_handle_size == 12

        number = InputNumber(value=1)
        number._hovered = True
        number.layout(BoxConstraints.tight(160.0, 32.0))
        assert number._stepper_rects()[0] == (160 - 22, 1.0, 22.0, 15.0)

        assert TreeSelect(tree_data=[TreeNode("r", "r")]).get_preferred_size()[0] == 220.0

        segmented = Segmented(
            options=[SegmentedOption(label="A", value="a", icon=Icon(text="x")), SegmentedOption(label="B", value="b")]
        )
        assert segmented._item_gap == 4.0
        assert segmented._content_width(segmented._items[0]) == 16 + 14 + 4

    def test_component_overrides_drive_internal_gaps(self):
        with _seeded_theme(
            {
                "Input": {"icon_gap": 10, "addon_pad_x": 14, "resize_handle_size": 20},
                "InputNumber": {"stepper_width": 30},
                "Segmented": {"item_gap": 12},
                "TreeSelect": {"icon_gap": 10, "tag_gap": 10, "icon_size": 18, "trigger_width": 260},
            }
        ):
            inp = Input(
                value="secret",
                type=InputType.PASSWORD,
                allow_clear=True,
                visibility_toggle=True,
                max_length=20,
                show_count=True,
                suffix=Text("kg"),
            )
            inp.layout(BoxConstraints.tight(320.0, 32.0))
            assert inp._control_gap == 10
            assert inp._addon_pad_x == 14
            assert inp._resize_handle_size == 20
            slots = inp._right_slots()
            by_kind = {kind: (x, w) for kind, x, w in slots}
            clear_x, clear_w = by_kind["clear"]
            suffix_x, suffix_w = by_kind["suffix"]
            assert suffix_x - (clear_x + clear_w) == 10
            toggle_x, _toggle_w = by_kind["toggle"]
            assert toggle_x - (suffix_x + suffix_w) == 10

            number = InputNumber(value=1)
            number._hovered = True
            number.layout(BoxConstraints.tight(160.0, 32.0))
            assert number._stepper_rects()[0] == (160 - 30, 1.0, 30.0, 15.0)

            segmented = Segmented(
                options=[
                    SegmentedOption(label="A", value="a", icon=Icon(text="x")),
                    SegmentedOption(label="B", value="b"),
                ]
            )
            assert segmented._item_gap == 12.0
            assert segmented._content_width(segmented._items[0]) == 16 + 14 + 12

            tree_select = TreeSelect(
                tree_data=[TreeNode("r", "r"), TreeNode("s", "s")],
                multiple=True,
                value=["r", "s"],
            )
            assert tree_select.get_preferred_size()[0] == 260.0
            tree_select.layout(BoxConstraints.tight(240.0, 32.0))
            assert tree_select._arrow_icon.width == 18.0
            tags = tree_select._tag_widgets
            assert len(tags) == 2
            assert tags[1].offset_x - (tags[0].offset_x + tags[0].width) == 10


# ==================== P2-24 Transfer ====================


def _make_transfer() -> Transfer:
    items = [TransferItem(key=str(i), title=f"item{i}") for i in range(20)]
    transfer = Transfer(data_source=items, target_keys=["0"])
    transfer._left_checked = {"1"}
    return transfer


class TestTransferMetrics:
    def test_defaults_lock_inline_geometry(self, monkeypatch):
        import tiny_gui.ui.form.transfer as transfer_module

        monkeypatch.setattr(transfer_module, "paint_glyph_cached", lambda *args, **kwargs: None)

        metrics = transfer_metrics()
        assert (metrics["header_padding_x"], metrics["check_padding_x"], metrics["label_offset_x"]) == (12, 10, 30)
        assert (metrics["scrollbar_margin"], metrics["gap_width"], metrics["scrollbar_width"]) == (2, 44, 6)
        assert (metrics["check_size"], metrics["button_size"]) == (14, 28)

        transfer = _make_transfer()
        # antd itemHeight 32 / headerHeight 40：给足高度让滚动条因内容溢出出现
        transfer.layout(BoxConstraints.tight(480.0, 200.0))
        context = SpyContext()
        transfer.render(context)

        geometry = transfer._panel_geometry()
        assert (geometry.panel_w, geometry.gap_w, geometry.scrollbar_w) == (218.0, 44.0, 6.0)
        title = [call for call in context.calls if call["method"] == "draw_text" and call["text"].startswith("列表")][0]
        assert (title["rect"].x, title["rect"].width) == (12, 218 - 24)
        assert _text_calls(context, "item1")[0]["rect"].x == 30
        checkboxes = [
            call
            for call in _rect_calls(context)
            if call["rect"].width == 14 and call["rect"].height == 14
        ]
        assert checkboxes and checkboxes[0]["rect"].x == 10
        buttons = [
            call
            for call in _rect_calls(context)
            if call["rect"].width == 28 and call["rect"].height == 28
        ]
        assert len(buttons) == 2
        # 滚动条轨道高度 = 面板列表高度 − 2 × scrollbar_margin
        list_h = 200.0 - metrics["header_height"]
        sb_margin = metrics["scrollbar_margin"]
        track = [
            call
            for call in _rect_calls(context)
            if call["rect"].width == 2 and call["rect"].height == list_h - 2 * sb_margin
        ]
        thumb = [
            call
            for call in _rect_calls(context)
            if call["rect"].width == 6 and call["rect"].height < list_h - 2 * sb_margin
        ]
        assert track and track[0]["rect"].x == 218 - 6 - 2 + (6 - 2) / 2
        assert thumb and (thumb[0]["rect"].x, thumb[0]["rect"].y) == (
            218 - 6 - 2,
            metrics["header_height"] + 2,
        )

    def test_component_overrides_drive_inline_geometry(self, monkeypatch):
        import tiny_gui.ui.form.transfer as transfer_module

        monkeypatch.setattr(transfer_module, "paint_glyph_cached", lambda *args, **kwargs: None)

        with _seeded_theme(
            {
                "Transfer": {
                    "header_padding_x": 20,
                    "check_padding_x": 6,
                    "label_offset_x": 44,
                    "scrollbar_margin": 4,
                    "gap_width": 60,
                    "scrollbar_width": 8,
                    "check_size": 18,
                    "button_size": 36,
                }
            }
        ):
            transfer = _make_transfer()
            transfer.layout(BoxConstraints.tight(480.0, 200.0))
            context = SpyContext()
            transfer.render(context)

            geometry = transfer._panel_geometry()
            assert (geometry.panel_w, geometry.gap_w, geometry.scrollbar_w) == (210.0, 60.0, 8.0)
            title = [
                call
                for call in context.calls
                if call["method"] == "draw_text" and call["text"].startswith("列表")
            ][0]
            assert (title["rect"].x, title["rect"].width) == (20, 210 - 40)
            assert _text_calls(context, "item1")[0]["rect"].x == 44
            checkboxes = [
                call
                for call in _rect_calls(context)
                if call["rect"].width == 18 and call["rect"].height == 18
            ]
            assert checkboxes and checkboxes[0]["rect"].x == 6
            buttons = [
                call
                for call in _rect_calls(context)
                if call["rect"].width == 36 and call["rect"].height == 36
            ]
            assert len(buttons) == 2
            # 滚动条：宽度 8 → 胶囊半径 4；margin 4 决定轨道右缩进与上下缩进
            header_h = transfer_metrics()["header_height"]
            list_h = 200.0 - header_h
            track = [
                call
                for call in _rect_calls(context)
                if call["rect"].width == 2 and call["rect"].height == list_h - 2 * 4
            ]
            thumb = [call for call in _rect_calls(context) if call["rect"].width == 8]
            assert track and track[0]["rect"].x == 210 - 8 - 4 + (8 - 2) / 2
            assert thumb and (thumb[0]["rect"].x, thumb[0]["rect"].y) == (210 - 8 - 4, header_h + 4)
            assert thumb[0]["radius"] == 4.0


# ==================== P2-26 Console ====================


class TestConsoleMetrics:
    def test_defaults_and_override_drive_scrollbar_gap(self):
        assert console_metrics()["scrollbar_gap"] == 2

        console = Console()
        console.layout(BoxConstraints.tight(300.0, 100.0))
        assert console.scrollbar is not None
        assert console.scrollbar.offset_x == 300 - console.scrollbar.fixed_size - 2

        with _seeded_theme({"Console": {"scrollbar_gap": 10}}):
            console = Console()
            console.layout(BoxConstraints.tight(300.0, 100.0))
            assert console.scrollbar.offset_x == 300 - console.scrollbar.fixed_size - 10
