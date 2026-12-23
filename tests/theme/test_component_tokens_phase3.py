"""Phase 3：剩余组件 ComponentToken 全覆盖 + raw style 语义色 + 治理。

对应 ``docs/PLAN_component_token_system.md`` Phase 3：

- 3.1 剩余组件迁移：所有公开组件（display / form / navigation / feedback /
  layout）都有完整的 ``TokenMeta`` 覆盖；表单状态控件 / 展示 / 导航 / 反馈
  组件新增组件级颜色 schema 并改为读 component token；
- 3.2 raw style：``TableColumn.cell_style`` / ``Table.row_classes`` /
  ``RowSeriesNumber.style`` 接受语义色名（主题 token 名），非法值告警回退；
- 治理：直读 Alias 预算（棘轮）、颜色 schema 无幽灵 key、PENDING 名单为空。

测试结构与 Phase 1 / Phase 2 对齐：meta 覆盖 → 覆盖解析 → 组件读取层 →
主题 / compact / 缓存 → 静态纪律。
"""

import itertools
import re
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from tests.ui.display._spy_context import SpyContext
from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    Avatar,
    Badge,
    BoxConstraints,
    Breadcrumb,
    BreadcrumbItem,
    Checkbox,
    Collapse,
    CollapseItem,
    Divider,
    DotLoading,
    Dropdown,
    Empty,
    Icon,
    ModalMask,
    Progress,
    Radio,
    RadioButton,
    Rate,
    Scrollbar,
    Segmented,
    SimpleLoading,
    Skeleton,
    Slider,
    Spin,
    Splitter,
    Svg,
    Switch,
    Text,
)
from tiny_gui.ui._color import resolve_style_color
from tiny_gui.ui._component_overrides import validate_component_overrides
from tiny_gui.ui._component_tokens import COLOR_SCHEMAS, prepare_component_colors
from tiny_gui.ui._metrics import (
    _SCHEMA_KEYS,
    COMPONENT_METRICS_PENDING,
    COMPONENT_METRICS_SCHEMAS,
    resolve_component_tokens,
)
from tiny_gui.ui._token_meta import (
    TOKEN_META,
    TokenMeta,
    internal_token_keys,
    public_token_keys,
    token_meta,
)
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.enums import ComponentSize

MEDIUM = ComponentSize.MEDIUM
_UI_ROOT = Path(__file__).resolve().parents[2] / "src" / "tiny_gui" / "ui"
_OVERRIDE_COLOR = "#123456"
_OVERRIDE_SIZE = 987
_seq = itertools.count()

#: Phase 3 迁移的组件（表单状态控件 / 展示 / 导航 / 反馈 / 布局）。
PHASE3_COMPONENTS = (
    "Cascader",
    "TreeSelect",
    "Checkbox",
    "Radio",
    "Switch",
    "Slider",
    "Rate",
    "Progress",
    "Segmented",
    "Avatar",
    "Badge",
    "Collapse",
    "Divider",
    "Carousel",
    "Empty",
    "Icon",
    "Scrollbar",
    "Skeleton",
    "Breadcrumb",
    "Dropdown",
    "Tooltip",
    "Popover",
    "Splitter",
    "Svg",
    "Spin",
    "SimpleLoading",
    "DotLoading",
    "ModalMask",
)


@pytest.fixture
def theme_scope():
    """注册唯一命名主题并切换；退出恢复原主题。"""
    original = theme_manager.current_theme.name

    def _make(components: Optional[Dict[str, Dict[str, Any]]] = None, **seed_kwargs) -> Theme:
        name = f"_phase3_{next(_seq)}"
        theme = Theme(SeedTokens(name=name, components=components, **seed_kwargs))
        theme_manager.register(theme)
        theme_manager.set_theme(name)
        return theme_manager.current_theme

    yield _make
    theme_manager.set_theme(original)


def _schema_keys(component: str) -> set:
    keys = set(COLOR_SCHEMAS.get(component, {}))
    for schema in COMPONENT_METRICS_SCHEMAS[component]:
        keys |= set(_SCHEMA_KEYS[schema])
    return keys


def _override_value(meta: TokenMeta) -> Any:
    return _OVERRIDE_COLOR if meta.kind == "color" else _OVERRIDE_SIZE


def _fills(ctx: SpyContext):
    return [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]


def _ellipse_fills(ctx: SpyContext):
    return [call["fill"] for call in ctx.calls if call["method"] == "draw_ellipse"]


def _text_calls(ctx: SpyContext):
    return [call for call in ctx.calls if call["method"] == "draw_text"]


def _layout(component, width: float = 400, height: float = 200):
    component.layout(BoxConstraints(0, width, 0, height))
    return component


# ==================== 3.1 TokenMeta 全覆盖 ====================


def test_token_meta_covers_every_component():
    """所有 metrics / 颜色 schema 组件都登记了 TokenMeta（无幽灵组件）。"""
    expected = set(COMPONENT_METRICS_SCHEMAS) | set(COLOR_SCHEMAS)
    assert set(TOKEN_META) == expected


@pytest.mark.parametrize("component", sorted(TOKEN_META))
def test_token_meta_registers_every_schema_key(component):
    """每个组件 schema / 颜色 key 都有 TokenMeta（新增 key 必须补登记）。"""
    assert set(TOKEN_META[component]) == _schema_keys(component)


@pytest.mark.parametrize("component", sorted(TOKEN_META))
def test_token_meta_kind_and_invalidation(component):
    for key, meta in TOKEN_META[component].items():
        assert meta.kind in ("color", "size", "font", "enum")
        expected = "repaint" if meta.kind in ("color", "enum") else "layout"
        assert meta.invalidates == expected, (component, key)
        assert meta.stability in ("stable", "experimental")
    public = set(public_token_keys(component))
    internal = set(internal_token_keys(component))
    assert public | internal == set(TOKEN_META[component])
    assert not public & internal


@pytest.mark.parametrize("component", sorted(TOKEN_META))
def test_every_schema_key_is_accepted_by_validator(component):
    for key in TOKEN_META[component]:
        validate_component_overrides({component: {key: _override_value(token_meta(component, key))}})


@pytest.mark.parametrize("component", sorted(TOKEN_META))
def test_color_schema_matches_token_meta(component):
    color_keys = set(COLOR_SCHEMAS.get(component, {}))
    meta_color_keys = {key for key, meta in TOKEN_META[component].items() if meta.kind == "color"}
    assert color_keys == meta_color_keys


@pytest.mark.parametrize("component", sorted(TOKEN_META))
def test_prepare_component_colors_matches_schema(component):
    if component in {"Button", "Tag", "Alert", "Result"}:
        # 状态矩阵组件由各自 resolver（button_colors 等）解析，不参与静态颜色派生
        assert prepare_component_colors(component, theme_manager.current_theme) == {}
        return
    theme = theme_manager.current_theme
    prepared = prepare_component_colors(component, theme)
    assert set(prepared) == set(COLOR_SCHEMAS.get(component, {}))


def test_no_pending_component_names_left():
    """Phase 3 收口：Svg / Spin / SimpleLoading / DotLoading / ModalMask 都有 schema。"""
    assert COMPONENT_METRICS_PENDING == {}
    for component in ("Svg", "Spin", "SimpleLoading", "DotLoading", "ModalMask"):
        assert component in COMPONENT_METRICS_SCHEMAS
        validate_component_overrides({component: {}})


# ==================== 3.1 覆盖 → 解析 ====================


@pytest.mark.parametrize("component", PHASE3_COMPONENTS)
def test_phase3_color_tokens_overridable(component, theme_scope):
    keys = [key for key in public_token_keys(component) if token_meta(component, key).kind == "color"]
    if not keys:
        pytest.skip("no color tokens")
    theme_scope({component: {key: _OVERRIDE_COLOR for key in keys}})
    resolved = resolve_component_tokens(component, MEDIUM)
    for key in keys:
        assert resolved[key] == Color.from_hex(_OVERRIDE_COLOR), (component, key)


@pytest.mark.parametrize("component", PHASE3_COMPONENTS)
@pytest.mark.parametrize("size", (ComponentSize.SMALL, MEDIUM, ComponentSize.LARGE))
def test_phase3_metric_tokens_overridable(component, size, theme_scope):
    keys = [key for key in public_token_keys(component) if token_meta(component, key).kind != "color"]
    if not keys:
        pytest.skip("no metric tokens")
    theme_scope({component: {key: _OVERRIDE_SIZE for key in keys}})
    resolved = resolve_component_tokens(component, size)
    for key in keys:
        assert resolved[key] == _OVERRIDE_SIZE, (component, key, size)


def test_phase3_unknown_key_rejected(theme_scope):
    with pytest.raises(ValueError, match="Unknown token"):
        theme_scope({"Collapse": {"nope": 1}})


def test_phase3_color_type_rejected(theme_scope):
    with pytest.raises(ValueError, match="must be Color"):
        theme_scope({"Collapse": {"header_bg": 12}})


# ==================== 3.1 表单状态控件读取层 ====================


def test_checkbox_reads_tokens(theme_scope):
    theme_scope(
        {
            "Checkbox": {
                "checked_bg": "#010101",
                "checked_bg_hover": "#010101",
                "check_mark": "#020202",
                "label": "#030303",
                "border_radius": 9,
                "border_width": 3,
            }
        }
    )
    cb = _layout(Checkbox(text="选项", checked=True))
    assert cb.effective_color == Color.from_hex("#010101")
    assert cb.effective_hover_color == Color.from_hex("#010101")
    ctx = SpyContext()
    cb.render(ctx)
    assert Color.from_hex("#010101") in _fills(ctx)
    assert 9 in [call["radius"] for call in ctx.calls if call["method"] == "draw_rectangle"]
    label = [call for call in _text_calls(ctx) if call["text"] == "选项"]
    assert label and label[0]["color"] == Color.from_hex("#030303")


def test_checkbox_disabled_border_matches_antd_color_border(theme_scope):
    """antd Checkbox 禁用边框用 colorBorder，不灰化成 text_disabled。"""
    theme = theme_scope({})
    tokens = resolve_component_tokens("Checkbox", MEDIUM)
    assert tokens["disabled_border"] == theme.border
    assert tokens["disabled_border"] != theme.text_disabled

    ctx = SpyContext()
    _layout(Checkbox(text="选项", disabled=True)).render(ctx)
    box = next(call for call in ctx.calls if call["method"] == "draw_rectangle")
    assert box["border"] == theme.border


def test_radio_reads_tokens(theme_scope):
    theme_scope(
        {
            "Radio": {
                "bg": "#000000",
                "checked_bg": "#010101",
                "dot": "#020202",
                "label": "#030303",
                "border_radius": 7,
            }
        }
    )
    radio = _layout(Radio(text="选项", checked=True))
    assert radio.effective_color == Color.from_hex("#010101")
    ctx = SpyContext()
    radio.render(ctx)
    # antd：选中态外框填 checked_bg，圆点取 dot token（默认白色）
    assert Color.from_hex("#010101") in _fills(ctx)
    assert Color.from_hex("#020202") in _fills(ctx)
    label = [call for call in _text_calls(ctx) if call["text"] == "选项"]
    assert label and label[0]["color"] == Color.from_hex("#030303")


def test_radio_button_reads_tokens(theme_scope):
    theme_scope(
        {
            "Radio": {
                "button_bg": "#010101",
                "button_border": "#020202",
                "button_text": "#030303",
            }
        }
    )
    radio = _layout(RadioButton(text="按钮", value="a"))
    ctx = SpyContext()
    radio.render(ctx)
    assert Color.from_hex("#010101") in _fills(ctx)
    label = [call for call in _text_calls(ctx) if call["text"] == "按钮"]
    assert label and label[0]["color"] == Color.from_hex("#030303")


def test_switch_reads_tokens(theme_scope):
    theme_scope(
        {
            "Switch": {
                "track": "#010101",
                "track_checked": "#020202",
                "thumb": "#030303",
                "label": "#040404",
            }
        }
    )
    switch = _layout(Switch(checked=True, text="开关"))
    assert switch.effective_active_color == Color.from_hex("#020202")
    assert switch.effective_inactive_color == Color.from_hex("#010101")
    ctx = SpyContext()
    switch.render(ctx)
    fills = _fills(ctx)
    assert Color.from_hex("#020202") in fills
    assert Color.from_hex("#030303") in fills
    label = [call for call in _text_calls(ctx) if call["text"] == "开关"]
    assert label and label[0]["color"] == Color.from_hex("#040404")


def test_slider_reads_tokens(theme_scope):
    theme_scope(
        {
            "Slider": {
                "rail": "#010101",
                "track": "#020202",
                "accent": "#050505",
                "thumb_bg": "#030303",
                "value_text": "#040404",
            }
        }
    )
    slider = _layout(Slider(value=50, show_value=True), width=300, height=60)
    # antd：effective_color = handleActiveColor(colorPrimary)；轨道是独立的 trackBg
    assert slider.effective_color == Color.from_hex("#050505")
    ctx = SpyContext()
    slider.render(ctx)
    fills = _fills(ctx)
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in fills
    assert Color.from_hex("#030303") in fills
    values = [call for call in _text_calls(ctx) if call["text"] == "50"]
    assert values and values[0]["color"] == Color.from_hex("#040404")


def test_rate_reads_tokens(theme_scope):
    theme_scope({"Rate": {"star": "#010101", "star_void": "#020202"}})
    rate = _layout(Rate(value=3))
    assert rate.effective_color == Color.from_hex("#010101")
    assert rate.effective_void_color == Color.from_hex("#020202")
    ctx = SpyContext()
    rate.render(ctx)
    colors = [call["color"] for call in _text_calls(ctx)]
    assert Color.from_hex("#010101") in colors


def test_progress_reads_tokens(theme_scope):
    theme_scope(
        {
            "Progress": {
                "bg": "#010101",
                "text": "#020202",
                "remaining": "#030303",
            }
        }
    )
    progress = _layout(Progress(percent=50), width=300, height=40)
    assert progress.effective_color == Color.from_hex("#010101")
    assert progress.effective_track_color == Color.from_hex("#030303")
    ctx = SpyContext()
    progress.render(ctx)
    assert Color.from_hex("#010101") in _fills(ctx)
    assert Color.from_hex("#030303") in _fills(ctx)
    texts = _text_calls(ctx)
    assert texts and texts[0]["color"] == Color.from_hex("#020202")


def test_segmented_reads_tokens(theme_scope):
    theme_scope(
        {
            "Segmented": {
                "track_bg": "#010101",
                "thumb_bg": "#020202",
                "item_hover_bg": "#030303",
            }
        }
    )
    segmented = _layout(Segmented(options=["a", "b"], value="a"), width=300, height=60)
    ctx = SpyContext()
    segmented.render(ctx)
    fills = _fills(ctx)
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in fills


# ==================== 3.1 展示组件读取层 ====================


def test_avatar_reads_tokens(theme_scope):
    theme_scope({"Avatar": {"bg": "#010101", "text": "#020202", "border_radius": 11}})
    avatar = _layout(Avatar(text="A"), width=80, height=80)
    assert avatar.effective_color == Color.from_hex("#010101")
    assert avatar.effective_text_color == Color.from_hex("#020202")
    ctx = SpyContext()
    avatar.render(ctx)
    assert Color.from_hex("#010101") in _fills(ctx)
    texts = _text_calls(ctx)
    assert texts and texts[0]["color"] == Color.from_hex("#020202")


def test_badge_reads_tokens(theme_scope):
    theme_scope(
        {
            "Badge": {
                "bg": "#010101",
                "text": "#020202",
                "ring": "#030303",
                "padding": 6,
            }
        }
    )
    badge = _layout(Badge(count=5, child=Text("x")), width=120, height=60)
    assert badge.effective_color == Color.from_hex("#010101")
    assert badge._badge_padding == 6
    ctx = SpyContext()
    badge.render(ctx)
    assert Color.from_hex("#010101") in _ellipse_fills(ctx)
    texts = _text_calls(ctx)
    assert any(call["color"] == Color.from_hex("#020202") for call in texts)


def test_collapse_reads_tokens(theme_scope):
    theme_scope(
        {
            "Collapse": {
                "header_bg": "#010101",
                "header_text": "#020202",
                "border": "#030303",
                "arrow": "#040404",
            }
        }
    )
    collapse = Collapse(items=[CollapseItem("标题", "k", show_arrow=False)])
    _layout(collapse, width=300, height=120)
    ctx = SpyContext()
    collapse.render(ctx)
    fills = _fills(ctx)
    assert Color.from_hex("#010101") in fills
    texts = _text_calls(ctx)
    assert texts and texts[0]["color"] == Color.from_hex("#020202")


def test_divider_reads_tokens(theme_scope):
    theme_scope({"Divider": {"line": "#010101", "title": "#020202"}})
    divider = _layout(Divider(title="分组"), width=300, height=60)
    ctx = SpyContext()
    divider.render(ctx)
    # 实线分割线以 1px 矩形绘制（dash 才走 draw_line）
    assert Color.from_hex("#010101") in _fills(ctx)
    texts = _text_calls(ctx)
    assert texts and texts[0]["color"] == Color.from_hex("#020202")


def test_empty_reads_tokens(theme_scope):
    theme_scope(
        {
            "Empty": {
                "description": "#010101",
                "details": "#020202",
                "description_font_size": 20,
                "details_font_size": 13,
            }
        }
    )
    empty = Empty(description="空", details="下一步")
    assert empty._description_widget.font_size == 20
    assert empty._description_widget.color == Color.from_hex("#010101")
    assert empty._details_widget is not None
    assert empty._details_widget.font_size == 13
    assert empty._details_widget.color == Color.from_hex("#020202")


def test_icon_reads_tokens(theme_scope):
    theme_scope({"Icon": {"color": "#010101", "hover": "#020202", "active": "#030303"}})
    icon = Icon(text="X")
    assert icon.effective_color == Color.from_hex("#010101")


def test_scrollbar_reads_tokens(theme_scope):
    theme_scope(
        {
            "Scrollbar": {
                "thumb": "#010101",
                "thumb_hover": "#020202",
                "track": "#030303",
            }
        }
    )
    scrollbar = Scrollbar()
    assert scrollbar._get_thumb_color() == Color.from_hex("#010101")
    assert scrollbar._get_track_color() == Color.from_hex("#030303")
    scrollbar.hovered = True
    assert scrollbar._get_thumb_color() == Color.from_hex("#020202")


def test_skeleton_reads_tokens(theme_scope):
    theme_scope(
        {
            "Skeleton": {
                "bg": "#010101",
                "row_bg": "#020202",
                "control_bg": "#030303",
                "highlight": "#040404",
            }
        }
    )
    skeleton = _layout(Skeleton(loading=True), width=300, height=120)
    ctx = SpyContext()
    skeleton.render(ctx)
    fills = _fills(ctx)
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in fills


# ==================== 3.1 导航 / 反馈读取层 ====================


def test_breadcrumb_reads_tokens(theme_scope):
    theme_scope(
        {
            "Breadcrumb": {
                "link": "#010101",
                "link_hover": "#020202",
                "separator": "#030303",
                "last": "#040404",
                "font_size": 15,
            }
        }
    )
    breadcrumb = Breadcrumb(items=[BreadcrumbItem("首页", "/"), BreadcrumbItem("详情")])
    _layout(breadcrumb, width=400, height=40)
    assert breadcrumb._links and breadcrumb._links[0]._label.color == Color.from_hex("#010101")
    assert breadcrumb._links[0]._label.font_size == 15
    assert breadcrumb._item_nodes[-1].color == Color.from_hex("#040404")
    separators = [node._children[0].color for node in breadcrumb._sep_nodes]
    assert separators and separators[0] == Color.from_hex("#030303")


def test_dropdown_reads_tokens(theme_scope):
    from tiny_gui.ui._metrics import dropdown_metrics, menu_metrics
    from tiny_gui.ui.navigation._menu_panel import MenuPanel, resolve_component_tokens

    theme_scope(
        {
            "Dropdown": {
                "panel_bg": "#010101",
                "panel_border_radius": 12,
                "item_selected_bg": "#020202",
                "item_selected_color": "#030303",
            },
            "Menu": {"panel_bg": "#050505"},  # 独立组件名：Dropdown 调优不串改 Menu
        }
    )
    dropdown = Dropdown(child=Text("触发"), menu=[])
    panel = dropdown._build_root_panel()
    assert isinstance(panel, MenuPanel)
    dropdown._panel = panel
    assert panel._tokens()["panel_bg"] == Color.from_hex("#010101")
    assert panel._tokens()["panel_border_radius"] == 12
    assert panel._tokens()["item_selected_bg"] == Color.from_hex("#020202")
    assert panel._tokens()["item_selected_color"] == Color.from_hex("#030303")
    assert resolve_component_tokens("Menu")["panel_bg"] == Color.from_hex("#050505")
    # 几何来自独立 dropdown schema（antd Dropdown 32px 紧凑），不再与 Menu 同源。
    for key, value in dropdown_metrics().items():
        expected = 12 if key == "panel_border_radius" else value
        assert panel._tokens()[key] == expected, key
    assert panel._tokens()["item_height"] == 32
    assert menu_metrics()["item_height"] == 40


def test_tooltip_reads_tokens(theme_scope):
    theme_scope(
        {
            "Tooltip": {
                "bg": "#010101",
                "text": "#020202",
                "font_size": 13,
                "border_radius": 7,
            }
        }
    )
    from tiny_gui.ui import Tooltip

    tooltip = Tooltip(title="提示")
    assert tooltip.effective_color == Color.from_hex("#010101")
    assert tooltip.effective_text_color == Color.from_hex("#020202")
    assert tooltip.effective_font_size == 13


def test_popover_reads_tokens(theme_scope):
    from tiny_gui.ui.feedback.popover import Popover, _PopoverBubble

    theme_scope({"Popover": {"title_font_size": 40}})
    bubble = _PopoverBubble(Popover(title="标题", content="正文"))
    _, height = bubble._measure(400)
    # 标题字号覆盖到 40 → 气泡高度必须大于默认 title_font_size(16) 的版本
    assert height > 40


def test_splitter_reads_tokens(theme_scope):
    theme_scope(
        {
            "Splitter": {
                "bar": "#010101",
                "bar_active": "#020202",
                "handle": "#030303",
                "border_radius": 9,
            }
        }
    )
    splitter = _layout(Splitter(children=[Text("a"), Text("b")]), width=300, height=120)
    ctx = SpyContext()
    splitter.render(ctx)
    lines = [call["color"] for call in ctx.calls if call["method"] == "draw_line"]
    assert Color.from_hex("#010101") in lines


def test_svg_reads_tokens(theme_scope):
    theme_scope({"Svg": {"color": "#010101"}})
    svg = Svg(svg='<svg viewBox="0 0 24 24"><path d="M0 0h24v24H0z"/></svg>')
    assert svg.effective_color == Color.from_hex("#010101")


def test_loading_indicators_read_tokens(theme_scope):
    theme_scope(
        {
            "Spin": {"color": "#010101", "size": 33, "mask": "#020202"},
            "SimpleLoading": {"color": "#030303", "size": 34},
            "DotLoading": {"color": "#040404", "size": 35},
        }
    )
    spin = Spin()
    assert spin.effective_color == Color.from_hex("#010101")
    assert spin.effective_size == 33
    assert spin._mask_color() == Color.from_hex("#020202")

    simple = SimpleLoading()
    assert simple.effective_color == Color.from_hex("#030303")
    assert simple.effective_size == 34

    dots = DotLoading()
    assert dots.effective_color == Color.from_hex("#040404")
    assert dots.effective_size == 35


def test_modal_mask_reads_tokens(theme_scope):
    theme_scope({"ModalMask": {"mask": "#010101"}})
    mask = ModalMask()
    assert mask.effective_mask_color == Color.from_hex("#010101")


# ==================== 主题 / compact / 快照 ====================


@pytest.mark.parametrize("component", PHASE3_COMPONENTS)
def test_phase3_tokens_follow_theme_switch(component):
    light = resolve_component_tokens(component, MEDIUM)
    theme_manager.set_theme("dark")
    try:
        dark = resolve_component_tokens(component, MEDIUM)
        assert dark is not light
    finally:
        theme_manager.set_theme("light")


@pytest.mark.parametrize(
    "component",
    (
        "Checkbox",
        "Radio",
        "Switch",
        "Slider",
        "Rate",
        "Progress",
        "Segmented",
        "Avatar",
        "Badge",
        "Collapse",
        "Divider",
        "Empty",
        "Icon",
        "Scrollbar",
        "Skeleton",
        "Breadcrumb",
        "Dropdown",
        "Tooltip",
        "Popover",
        "Splitter",
    ),
)
def test_phase3_colors_follow_theme_switch(component):
    light = dict(resolve_component_tokens(component, MEDIUM))
    theme_manager.set_theme("dark")
    try:
        dark = dict(resolve_component_tokens(component, MEDIUM))
        assert light != dark
    finally:
        theme_manager.set_theme("light")


def test_phase3_compact_font_tokens_follow_theme(theme_scope):
    theme_scope()
    normal = theme_manager.current_theme
    # antd Tooltip 字号继承 fontSize(14)
    assert resolve_component_tokens("Tooltip")["font_size"] == normal.font_size_base
    assert resolve_component_tokens("Empty")["description_font_size"] == normal.font_size_base

    theme_scope(compact=True)
    compact = theme_manager.current_theme
    assert resolve_component_tokens("Tooltip")["font_size"] == compact.font_size_base
    assert resolve_component_tokens("Empty")["description_font_size"] == compact.font_size_base


def test_live_component_reads_latest_tokens(theme_scope):
    """快照回归：存活实例在主题覆盖变化后按最新 token 解析（不缓存构造期值）。"""
    theme_scope({"Checkbox": {"checked_bg": "#010101"}})
    cb = _layout(Checkbox(text="x", checked=True))
    assert cb.effective_color == Color.from_hex("#010101")
    theme_scope({"Checkbox": {"checked_bg": "#020202"}})
    assert cb.effective_color == Color.from_hex("#020202")


# ==================== 3.2 raw style 语义色 ====================


def test_resolve_style_color_accepts_theme_tokens():
    theme = theme_manager.current_theme
    assert resolve_style_color("primary") == theme.primary
    assert resolve_style_color("text_secondary") == theme.text_secondary
    assert resolve_style_color("#123456") == Color.from_hex("#123456")
    exact = Color.from_hex("#654321")
    assert resolve_style_color(exact) is exact


def test_resolve_style_color_unknown_token_raises():
    with pytest.raises(ValueError, match="未知颜色 token"):
        resolve_style_color("nope_token")


def test_table_cell_style_accepts_semantic_color(theme_scope):
    theme = theme_scope()
    table = Table(
        columns=[
            TableColumn(
                data_index="name",
                title="名称",
                width=120,
                cell_style=lambda value, record, index: {"color": "primary"},
            )
        ],
        data_source=[{"name": "row0"}],
    )
    table.layout(BoxConstraints.tight(300, 160))
    ctx = SpyContext()
    table.paint(ctx)
    calls = [call for call in _text_calls(ctx) if call["text"] == "row0"]
    assert calls and calls[0]["color"] == theme.primary


def test_table_row_classes_accept_semantic_color(theme_scope):
    theme = theme_scope()
    table = Table(
        columns=[TableColumn(data_index="name", title="名称", width=120)],
        data_source=[{"name": "row0", "status": "warn"}],
        row_class_name=lambda record, index: "warn",
        row_classes={"warn": {"bg_color": "warning_bg"}},
    )
    table.layout(BoxConstraints.tight(300, 160))
    ctx = SpyContext()
    table.paint(ctx)
    assert theme.warning_bg in _fills(ctx)


def test_table_row_series_style_accepts_semantic_color(theme_scope):
    theme = theme_scope()
    from tiny_gui.ui import TableRowSeriesNumber

    table = Table(
        columns=[TableColumn(data_index="name", title="名称", width=120)],
        data_source=[{"name": "row0"}],
        row_series_number=TableRowSeriesNumber(style={"color": "text_secondary"}),
    )
    table.layout(BoxConstraints.tight(300, 160))
    ctx = SpyContext()
    table.paint(ctx)
    calls = [call for call in _text_calls(ctx) if call["text"] == "1"]
    assert calls and calls[0]["color"] == theme.text_secondary


# ==================== 3.5 视觉回归（headless 矩阵） ====================


def _render_factories():
    return (
        ("Checkbox", lambda: Checkbox(text="选项", checked=True)),
        ("Radio", lambda: Radio(text="选项", checked=True)),
        ("RadioButton", lambda: RadioButton(text="按钮", value="a")),
        ("Switch", lambda: Switch(checked=True, text="开关")),
        ("Slider", lambda: Slider(value=50, show_value=True)),
        ("Rate", lambda: Rate(value=3)),
        ("Progress", lambda: Progress(percent=50)),
        ("Segmented", lambda: Segmented(options=["a", "b"], value="a")),
        ("Avatar", lambda: Avatar(text="A")),
        ("Badge", lambda: Badge(count=5, child=Text("x"))),
        ("Collapse", lambda: Collapse(items=[CollapseItem("标题", "k", show_arrow=False)])),
        ("Divider", lambda: Divider(title="分组")),
        ("Empty", lambda: Empty(description="空", details="下一步")),
        ("Icon", lambda: Icon(text="X")),
        ("Scrollbar", lambda: Scrollbar()),
        ("Skeleton", lambda: Skeleton(loading=True)),
        ("Breadcrumb", lambda: Breadcrumb(items=[BreadcrumbItem("首页", "/"), BreadcrumbItem("详情")])),
        ("Splitter", lambda: Splitter(children=[Text("a"), Text("b")])),
        ("Svg", lambda: Svg(svg='<svg viewBox="0 0 24 24"><path d="M0 0h24v24H0z"/></svg>')),
        ("Spin", lambda: Spin()),
        ("SimpleLoading", lambda: SimpleLoading()),
        ("DotLoading", lambda: DotLoading()),
        ("ModalMask", lambda: ModalMask()),
    )


@pytest.mark.parametrize("theme_name", ("light", "dark"))
@pytest.mark.parametrize(("name", "factory"), _render_factories(), ids=lambda v: getattr(v, "__name__", str(v)))
def test_phase3_components_render_under_theme(theme_name, name, factory):
    """light / dark 下 Phase 3 组件渲染不报错（headless 视觉矩阵冒烟）。"""
    from tiny_gui.platform.headless import HeadlessGraphicsContext

    original = theme_manager.current_theme.name
    theme_manager.set_theme(theme_name)
    try:
        component = factory()
        component.layout(BoxConstraints(0, 400, 0, 200))
        component.render(HeadlessGraphicsContext())
    finally:
        theme_manager.set_theme(original)


@pytest.mark.parametrize(("name", "factory"), _render_factories(), ids=lambda v: getattr(v, "__name__", str(v)))
def test_phase3_components_render_under_compact(name, factory):
    """compact 下 Phase 3 组件渲染不报错（布局 token 全部由 metrics / token 派生）。"""
    from tiny_gui.platform.headless import HeadlessGraphicsContext

    original = theme_manager.current_theme.name
    theme_manager.register(Theme(SeedTokens(name="_phase3_compact_render", compact=True)))
    theme_manager.set_theme("_phase3_compact_render")
    try:
        component = factory()
        component.layout(BoxConstraints(0, 400, 0, 200))
        component.render(HeadlessGraphicsContext())
    finally:
        theme_manager.set_theme(original)


# ==================== 治理：直读 Alias 预算（棘轮） ====================


#: Phase 3 迁移文件的直读 Alias 预算：只能减少，不能增加。
#: 剩余读数是共享语义（派生字号 / 焦点环 / 圆角几何），组件专属值已全部走 token。
_DIRECT_ALIAS_BUDGET = {
    "form/checkbox.py": 3,
    "form/radio.py": 4,
    "form/switch.py": 3,
    "form/slider.py": 4,
    "form/rate.py": 1,
    "display/progress.py": 4,
    "display/avatar.py": 6,
    "display/badge.py": 3,
    "display/divider.py": 3,
    "display/carousel.py": 1,
    "display/icon.py": 3,
    "layouts/scrollbar.py": 1,
}

_DIRECT_ALIAS_PATTERN = re.compile(
    r"theme(?:\.|_manager\.current_theme\.)"
    r"(?:font_size_[a-z0-9_]*|spacing_[a-z0-9_]*|border_radius_[a-z0-9_]*|"
    r"height_[a-z0-9_]*|line_width[a-z_]*|line_height_[a-z0-9_]*|font_weight_[a-z]*)"
)


@pytest.mark.parametrize(("relative", "budget"), sorted(_DIRECT_ALIAS_BUDGET.items()))
def test_direct_alias_reads_within_budget(relative, budget):
    source = (_UI_ROOT / relative).read_text(encoding="utf-8")
    actual = len(_DIRECT_ALIAS_PATTERN.findall(source))
    assert actual <= budget, f"{relative} 直读 Alias {actual} 处，超过预算 {budget}"


def test_color_schema_keys_are_referenced_in_component_sources():
    """Phase 3 颜色 schema key 必须在组件源码中以 ``"key"`` 形式读取（防幽灵 key）。"""
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in _UI_ROOT.rglob("*.py")
        if path.name not in {"_component_tokens.py", "_token_meta.py"}
    )
    missing = []
    for component in PHASE3_COMPONENTS:
        for key in COLOR_SCHEMAS.get(component, {}):
            if f'"{key}"' not in sources:
                missing.append(f"{component}.{key}")
    assert not missing, "颜色 schema 存在无人读取的 key:\n" + "\n".join(missing)
