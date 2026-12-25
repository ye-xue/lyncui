"""Phase 2：高价值组件 ComponentToken + 全局 token + 补缺失 schema。

对应 ``docs/PLAN_component_token_system.md`` Phase 2：

- 2.1 扩颜色 schema：Menu / Tabs / Modal / Drawer / Message / Notification /
  Steps / Timeline / Pagination / Tree / Upload / Transfer / Chart / Image /
  PreviewGroup / Fullscreen；
- 2.2 全局 token：``line_width`` / ``line_width_bold`` / ``font_weight_*``，替换
  1 / 2 / 400 / 600 / 700 字面量；
- 2.3 高频直读 Alias → 组件 token（Message / Notification / Steps / Timeline /
  Menu / Table / Card / Chart）；
- 2.4 补 missing schema：Form / FormItem / FormList / Image / PreviewGroup /
  Fullscreen；
- 2.5 public token 文档由 ``GUIDE_implementation_patterns.md`` §6.4.2 承载；
- 2.6 测试矩阵：token × 组件 × 主题 × size × 状态。
"""

import itertools
import re
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from lyncui.core import Color
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    BoxConstraints,
    Chart,
    Drawer,
    Form,
    Fullscreen,
    Image,
    Menu,
    MenuItem,
    Message,
    MessageItem,
    Modal,
    Notification,
    NotificationItem,
    Pagination,
    PreviewGroup,
    StepItem,
    Steps,
    TabItem,
    Tabs,
    Timeline,
    TimelineItem,
    Transfer,
    TransferItem,
    Tree,
    TreeNode,
    Upload,
)
from lyncui.ui._component_overrides import validate_component_overrides
from lyncui.ui._component_tokens import COLOR_SCHEMAS, prepare_component_colors
from lyncui.ui._metrics import (
    _SCHEMA_KEYS,
    COMPONENT_METRICS_SCHEMAS,
    resolve_component_tokens,
)
from lyncui.ui._token_meta import (
    TOKEN_META,
    TokenMeta,
    internal_token_keys,
    public_token_keys,
    token_meta,
)
from lyncui.ui.enums import ComponentSize

MEDIUM = ComponentSize.MEDIUM
_UI_ROOT = Path(__file__).resolve().parents[2] / "src" / "lyncui" / "ui"
_OVERRIDE_COLOR = "#123456"
_OVERRIDE_SIZE = 987
_seq = itertools.count()

#: Phase 2 覆盖的组件（Table 在 Phase 1 基础上扩了字号 / 圆角 / 行高 key）。
PHASE2_COMPONENTS = (
    "Table",
    "Menu",
    "Tabs",
    "Modal",
    "Drawer",
    "Message",
    "Notification",
    "Steps",
    "Timeline",
    "Pagination",
    "Tree",
    "Upload",
    "Transfer",
    "Chart",
    "Form",
    "FormItem",
    "FormList",
    "Image",
    "PreviewGroup",
    "Fullscreen",
)


@pytest.fixture
def theme_scope():
    """注册唯一命名主题并切换；退出恢复原主题。"""
    original = theme_manager.current_theme.name

    def _make(components: Optional[Dict[str, Dict[str, Any]]] = None, **seed_kwargs) -> Theme:
        name = f"_phase2_{next(_seq)}"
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


# ==================== 2.1 / 2.4 TokenMeta 覆盖 ====================


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_phase2_token_meta_registers_every_schema_key(component):
    """Phase 2 组件每个 schema / 颜色 key 都有 TokenMeta（新增 key 必须补登记）。"""
    assert set(TOKEN_META[component]) == _schema_keys(component)


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_phase2_public_internal_partition(component):
    public = set(public_token_keys(component))
    internal = set(internal_token_keys(component))
    assert public
    assert public | internal == set(TOKEN_META[component])
    assert not public & internal
    for key in public:
        meta = token_meta(component, key)
        assert meta.invalidates == ("repaint" if meta.kind == "color" else "layout")
        assert meta.stability in ("stable", "experimental")


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_phase2_every_public_key_is_accepted_by_validator(component):
    for key in public_token_keys(component):
        meta = token_meta(component, key)
        validate_component_overrides({component: {key: _override_value(meta)}})


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_color_schema_matches_token_meta(component):
    """颜色 schema 与 ``TOKEN_META`` 的颜色 key 单一来源（无遗漏 / 无幽灵 key）。"""
    color_keys = set(COLOR_SCHEMAS.get(component, {}))
    meta_color_keys = {key for key, meta in TOKEN_META[component].items() if meta.kind == "color"}
    assert color_keys == meta_color_keys


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_prepare_component_colors_matches_schema(component):
    theme = theme_manager.current_theme
    prepared = prepare_component_colors(component, theme)
    assert set(prepared) == set(COLOR_SCHEMAS.get(component, {}))
    assert prepared == prepare_component_colors(component, theme)


# ==================== 2.1 颜色覆盖 ====================


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_phase2_color_tokens_overridable(component, theme_scope):
    keys = [key for key in public_token_keys(component) if token_meta(component, key).kind == "color"]
    if not keys:
        pytest.skip("no color tokens")
    theme_scope({component: {key: _OVERRIDE_COLOR for key in keys}})
    resolved = resolve_component_tokens(component, MEDIUM)
    for key in keys:
        assert resolved[key] == Color.from_hex(_OVERRIDE_COLOR), (component, key)


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
@pytest.mark.parametrize("size", (ComponentSize.SMALL, MEDIUM, ComponentSize.LARGE))
def test_phase2_metric_tokens_overridable(component, size, theme_scope):
    keys = [key for key in public_token_keys(component) if token_meta(component, key).kind != "color"]
    if not keys:
        pytest.skip("no metric tokens")
    theme_scope({component: {key: _OVERRIDE_SIZE for key in keys}})
    resolved = resolve_component_tokens(component, size)
    for key in keys:
        # 单档 schema（Menu/Modal/...）没有 size 维度：覆盖仍应落在唯一档位
        assert resolved[key] == _OVERRIDE_SIZE, (component, key, size)


def test_phase2_unknown_key_rejected(theme_scope):
    with pytest.raises(ValueError, match="Unknown token"):
        theme_scope({"Menu": {"nope": 1}})


def test_phase2_color_type_rejected(theme_scope):
    with pytest.raises(ValueError, match="must be Color"):
        theme_scope({"Menu": {"item_selected_bg": 12}})


# ==================== 2.3 组件读取层 ====================


def test_message_reads_tokens(theme_scope):
    theme_scope(
        {
            "Message": {
                "bg": "#101010",
                "text": "#202020",
                "icon_gap": 9,
                "border_radius": 12,
                "font_size": 17,
            }
        }
    )
    message = Message()
    item = MessageItem("hello", duration=0)
    message.append_item(item)
    message.layout(BoxConstraints(0, 600, 0, 200))

    text = item.parts["content"]
    assert text.font_size == 17
    assert text.color == Color.from_hex("#202020")

    ctx = HeadlessGraphicsContext()
    message.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    radii = [call["radius"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#101010") in fills
    assert 12 in radii


def test_notification_reads_tokens(theme_scope):
    theme_scope(
        {
            "Notification": {
                "bg": "#101010",
                "title": "#202020",
                "title_font_size": 20,
                "title_weight": 700,
                "desc_line_height": 30,
            }
        }
    )
    notification = Notification()
    notification.add_item(NotificationItem("标题", description="内容"))
    notification.layout(BoxConstraints(0, 800, 0, 600))

    ctx = HeadlessGraphicsContext()
    notification.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#101010") in fills
    title = [call for call in ctx.find_calls("draw_text") if call["text"] == "标题"]
    assert title and title[0]["color"] == Color.from_hex("#202020")
    assert title[0]["font"].size == 20
    assert title[0]["font"].weight == 700


def test_steps_reads_tokens(theme_scope):
    theme_scope(
        {
            "Steps": {
                "finish_bg": "#010101",
                "title": "#020202",
                "title_font_size": 21,
                "line_width": 3,
            }
        }
    )
    steps = Steps(items=[StepItem("一"), StepItem("二")], current=1)
    steps.layout(BoxConstraints(0, 400, 0, 200))
    ctx = HeadlessGraphicsContext()
    steps.render(ctx)
    ellipse_fills = [call["fill"] for call in ctx.find_calls("draw_ellipse")]
    assert Color.from_hex("#010101") in ellipse_fills
    labels = [call for call in ctx.find_calls("draw_text") if call["text"] == "一"]
    assert labels and labels[0]["color"] == Color.from_hex("#020202")
    assert labels[0]["font"].size == 21


def test_timeline_reads_tokens(theme_scope):
    theme_scope(
        {
            "Timeline": {
                "tail": "#010101",
                "title": "#020202",
                "title_font_size": 19,
                "dot_offset_y": 6,
            }
        }
    )
    timeline = Timeline(
        items=[TimelineItem("创建", "内容", "2024-01-01"), TimelineItem("发布", "", "2024-02-01")]
    )
    timeline.layout(BoxConstraints(0, 400, 0, 200))
    ctx = HeadlessGraphicsContext()
    timeline.render(ctx)
    lines = [call["color"] for call in ctx.find_calls("draw_line")]
    assert Color.from_hex("#010101") in lines
    title = [call for call in ctx.find_calls("draw_text") if call["text"] == "创建"]
    assert title and title[0]["color"] == Color.from_hex("#020202")
    assert title[0]["font"].size == 19
    dots = ctx.find_calls("draw_ellipse")
    assert dots and dots[0]["rect"].y == 6


def test_menu_reads_tokens(theme_scope):
    theme_scope(
        {
            "Menu": {
                "bg": "#010101",
                "item_selected_bg": "#020202",
                "item_selected_color": "#030303",
                "font_size": 18,
            }
        }
    )
    menu = Menu(items=[MenuItem(key="a", label="首页")], selected_keys=["a"])
    menu.layout(BoxConstraints(0, 300, 0, 200))
    ctx = HeadlessGraphicsContext()
    menu.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in fills
    label = [call for call in ctx.find_calls("draw_text") if call["text"] == "首页"]
    assert label and label[0]["color"] == Color.from_hex("#030303")
    assert label[0]["font"].size == 18


def test_tabs_reads_tokens(theme_scope):
    theme_scope(
        {
            "Tabs": {
                "card_bg": "#010101",
                "card_border": "#020202",
                "item_selected_color": "#030303",
                "selected_font_weight": 700,
            }
        }
    )
    tabs = Tabs(items=[TabItem(key="a", label="标签A"), TabItem(key="b", label="标签B")], type="card")
    tabs.layout(BoxConstraints.tight(400, 200))
    ctx = HeadlessGraphicsContext()
    tabs.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in borders
    label = [call for call in ctx.find_calls("draw_text") if call["text"].strip() == "标签A"]
    assert label and label[0]["color"] == Color.from_hex("#030303")
    assert label[0]["font"].weight == 700


def test_pagination_reads_tokens(theme_scope):
    theme_scope(
        {
            "Pagination": {
                "item_color": "#010101",
                "item_active_color": "#020202",
                "item_bg": "#030303",
            }
        }
    )
    pagination = Pagination(total=100, current=2)
    pagination.layout(BoxConstraints(0, 600, 0, 100))
    ctx = HeadlessGraphicsContext()
    pagination.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#030303") in fills
    labels = [call for call in ctx.find_calls("draw_text") if call["text"] == "2"]
    assert labels and labels[0]["color"] == Color.from_hex("#020202")
    others = [call for call in ctx.find_calls("draw_text") if call["text"] == "1"]
    assert others and others[0]["color"] == Color.from_hex("#010101")


def test_tree_reads_tokens(theme_scope):
    theme_scope(
        {
            "Tree": {
                "selected_bg": "#010101",
                "selected_color": "#020202",
                "row_height": 33,
                "font_size": 18,
            }
        }
    )
    tree = Tree(tree_data=[TreeNode("节点", "a")], selected_keys=["a"])
    tree.layout(BoxConstraints(0, 400, 0, 200))
    assert tree.effective_row_height == 33
    ctx = HeadlessGraphicsContext()
    tree.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010101") in fills
    label = [call for call in ctx.find_calls("draw_text") if call["text"] == "节点"]
    assert label and label[0]["color"] == Color.from_hex("#020202")
    assert label[0]["font"].size == 18


def test_upload_reads_tokens(theme_scope):
    theme_scope(
        {
            "Upload": {
                "drop_bg": "#010101",
                "drop_border": "#020202",
                "row_text_line_height": 26,
            }
        }
    )
    upload = Upload()
    upload.layout(BoxConstraints(0, 400, 0, 200))
    ctx = HeadlessGraphicsContext()
    upload.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in borders


def test_transfer_reads_tokens(theme_scope):
    theme_scope(
        {
            "Transfer": {
                "panel_bg": "#010101",
                "panel_border": "#020202",
                "item_selected_color": "#030303",
            }
        }
    )
    transfer = Transfer(data_source=[TransferItem(key="a", title="项目")], target_keys=["a"])
    transfer.layout(BoxConstraints(0, 600, 0, 300))
    ctx = HeadlessGraphicsContext()
    transfer.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010101") in fills
    assert Color.from_hex("#020202") in borders


def test_chart_reads_tokens(theme_scope):
    theme_scope(
        {
            "Chart": {
                "title": "#010101",
                "axis_text": "#020202",
                "title_font_size": 22,
                "axis_font_size": 15,
            }
        }
    )
    chart = Chart(title="标题", labels=["A", "B"], datasets=[{"label": "S", "data": [1, 2]}])
    chart.layout(BoxConstraints(0, 500, 0, 300))
    ctx = HeadlessGraphicsContext()
    chart.render(ctx)
    title = [call for call in ctx.find_calls("draw_text") if call["text"] == "标题"]
    assert title and title[0]["color"] == Color.from_hex("#010101")
    assert title[0]["font"].size == 22
    axis = [call for call in ctx.find_calls("draw_text") if call["text"] in ("A", "B")]
    assert axis and axis[0]["color"] == Color.from_hex("#020202")
    assert axis[0]["font"].size == 15


def test_modal_reads_tokens(theme_scope):
    theme_scope(
        {
            "Modal": {
                "bg": "#010101",
                "title": "#020202",
                "content": "#030303",
                "title_font_size": 23,
            }
        }
    )
    modal = Modal(title="标题", content="正文")
    assert modal._modal_container is not None
    assert modal._modal_container.bg_color == Color.from_hex("#010101")


def test_drawer_reads_tokens(theme_scope):
    theme_scope({"Drawer": {"bg": "#010101", "title": "#020202", "title_font_size": 24, "border": "#030303"}})
    drawer = Drawer(title="标题")
    drawer.width, drawer.height = 400, 300
    ctx = HeadlessGraphicsContext()
    drawer._render_header(ctx, 0, 0, 400)
    fills = [call["color"] for call in ctx.find_calls("draw_text")]
    assert Color.from_hex("#020202") in fills
    title = [call for call in ctx.find_calls("draw_text") if call["text"] == "标题"]
    assert title and title[0]["font"].size == 24
    lines = [call["color"] for call in ctx.find_calls("draw_line")]
    assert Color.from_hex("#030303") in lines


def test_form_family_reads_tokens(theme_scope):
    theme_scope(
        {
            "Form": {"spacing": 42, "padding": 7, "label_width": 111},
            "FormItem": {"horizontal_gap": 13},
        }
    )
    form = Form(children=[])
    assert form.spacing == 42
    assert form.padding == 7
    assert form.label_width == 111


def test_image_reads_tokens(theme_scope):
    theme_scope({"Image": {"placeholder_bg": "#010101", "border": "#020202", "border_width": 4}})
    image = Image()
    image.width, image.height = 100, 80
    ctx = HeadlessGraphicsContext()
    image._render_placeholder(ctx)
    call = ctx.find_calls("draw_rectangle")[0]
    assert call["fill"] == Color.from_hex("#010101")
    assert call["border"] == Color.from_hex("#020202")
    assert call["border_width"] == 4


def test_preview_group_reads_tokens(theme_scope):
    theme_scope({"PreviewGroup": {"thumb_width": 140, "thumb_height": 70, "spacing": 12, "border_radius": 9}})
    group = PreviewGroup(sources=[])
    assert group._thumb_width == 140
    assert group._thumb_height == 70
    assert group._spacing == 12
    assert group._root is not None


def test_fullscreen_reads_tokens(theme_scope):
    theme_scope({"Fullscreen": {"bg": "#010101", "corner_margin": 21}})
    fullscreen = Fullscreen()
    assert fullscreen.effective_background_color == Color.from_hex("#010101")


# ==================== 2.2 全局 token ====================


def test_global_typography_and_line_tokens():
    theme = theme_manager.current_theme
    assert (theme.line_width, theme.line_width_bold) == (1, 2)
    assert (theme.font_weight_normal, theme.font_weight_strong, theme.font_weight_bold) == (400, 600, 700)


def test_global_tokens_overridable(theme_scope):
    theme = theme_scope(overrides={"line_width": 3, "line_width_bold": 5, "font_weight_strong": 650})
    assert theme.line_width == 3
    assert theme.line_width_bold == 5
    assert theme.font_weight_strong == 650
    # antd Steps `rail-size: lineWidth`（不是 lineWidthBold）
    assert resolve_component_tokens("Steps")["line_width"] == 3
    assert resolve_component_tokens("Menu")["divider_width"] == 3


#: 允许保留的字面量：文档示例 / 光学常量（1.2 眼睛描边、0.5 极细网格）。
_LITERAL_ALLOWLIST = {
    "effects/border.py",
    "form/input.py",
    "chart/chart.py",
}
_LITERAL_PATTERNS = (
    re.compile(r"border_width\s*=\s*(1|1\.0|2)\b"),
    re.compile(r"weight\s*=\s*(400|600|700)\b"),
)


def test_no_border_or_weight_literals_in_components():
    violations = []
    for path in _UI_ROOT.rglob("*.py"):
        relative = path.relative_to(_UI_ROOT).as_posix()
        if relative in _LITERAL_ALLOWLIST or relative.startswith("_"):
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for pattern in _LITERAL_PATTERNS:
                if pattern.search(line):
                    violations.append(f"{relative}:{lineno}: {line.strip()}")
    assert not violations, "组件仍有 1/2/400/600/700 字面量:\n" + "\n".join(violations)


# ==================== 2.6 主题 / compact / 缓存 ====================


@pytest.mark.parametrize("component", PHASE2_COMPONENTS)
def test_phase2_tokens_follow_theme_switch(component):
    """切主题后重新解析（缓存按主题 identity 失效）。"""
    light = resolve_component_tokens(component, MEDIUM)
    theme_manager.set_theme("dark")
    try:
        dark = resolve_component_tokens(component, MEDIUM)
        assert dark is not light
    finally:
        theme_manager.set_theme("light")


@pytest.mark.parametrize(
    "component",
    ("Menu", "Tabs", "Modal", "Drawer", "Message", "Notification", "Steps", "Timeline", "Pagination", "Tree", "Upload", "Transfer", "Chart", "Image"),
)
def test_phase2_colors_follow_theme_switch(component):
    """带颜色的组件：light ↔ dark 的默认 token 值必须变化。"""
    light = dict(resolve_component_tokens(component, MEDIUM))
    theme_manager.set_theme("dark")
    try:
        dark = dict(resolve_component_tokens(component, MEDIUM))
        assert light != dark
    finally:
        theme_manager.set_theme("light")


def test_phase2_resolution_is_cached_per_theme():
    first = resolve_component_tokens("Notification", MEDIUM)
    second = resolve_component_tokens("Notification", MEDIUM)
    assert first is second
    theme_manager.set_theme("dark")
    try:
        assert resolve_component_tokens("Notification", MEDIUM) is not first
    finally:
        theme_manager.set_theme("light")


def test_phase2_compact_font_tokens_follow_theme(theme_scope):
    normal = theme_scope()
    steps_title = resolve_component_tokens("Steps")["title_font_size"]
    assert steps_title == normal.font_size_lg
    theme_scope(compact=True)
    assert resolve_component_tokens("Steps")["title_font_size"] == theme_manager.current_theme.font_size_lg
    assert resolve_component_tokens("Form")["spacing"] == theme_manager.current_theme.spacing_lg
