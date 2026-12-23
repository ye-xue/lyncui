"""Phase 1：ComponentToken 基础 + 试点（Button / Input / Card / Table / Select）。

对应 ``docs/PLAN_component_token_system.md`` Phase 1：

- 1.1 pilot 的 public token 子集 + ``TokenMeta`` 登记；
- 1.2 ``_build(theme)`` 派生 + ``prepare_component_colors``（无两套默认值）；
- 1.3 组件读 component token（而非直读 Alias）；
- 1.4 ``build_component_tokens()`` / ``apply_component_overrides()`` 拆层；
- 1.5 每个 public token 可被 ``components`` 覆盖；
- 1.6 主题切换 / compact / 状态（hover / focus / disabled）。
"""

import itertools
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

import pytest

from tiny_gui.core import Color, Rect
from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints, Button, Card, Input, Select, Table, TableColumn
from tiny_gui.ui._component_overrides import validate_component_overrides
from tiny_gui.ui._component_tokens import COLOR_SCHEMAS, button_colors
from tiny_gui.ui._metrics import (
    _SCHEMA_KEYS,
    COMPONENT_METRICS_SCHEMAS,
    build_component_tokens,
    button_tokens,
    card_tokens,
    input_tokens,
    resolve_component_tokens,
    select_tokens,
    table_tokens,
)
from tiny_gui.ui._token_meta import (
    TOKEN_META,
    TokenMeta,
    internal_token_keys,
    public_token_keys,
    token_meta,
)
from tiny_gui.ui.enums import ComponentSize

PILOTS = ("Button", "Input", "Card", "Table", "Select")
_MEDIUM = ComponentSize.MEDIUM
_UI_ROOT = Path(__file__).resolve().parents[2] / "src" / "tiny_gui" / "ui"
_OVERRIDE_COLOR = "#123456"
_OVERRIDE_SIZE = 987
_seq = itertools.count()


@pytest.fixture
def theme_scope():
    """注册唯一命名主题并切换；退出恢复原主题。"""
    original = theme_manager.current_theme.name

    def _make(components: Optional[Dict[str, Dict[str, Any]]] = None, **seed_kwargs) -> Theme:
        name = f"_phase1_{next(_seq)}"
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


# ==================== 1.1 TokenMeta 元数据 ====================


@pytest.mark.parametrize("component", PILOTS)
def test_token_meta_registers_every_schema_key(component):
    """pilot 的每个 schema / 颜色 key 都有 TokenMeta（新增 key 必须补登记）。"""
    assert set(TOKEN_META[component]) == _schema_keys(component)


@pytest.mark.parametrize("component", PILOTS)
def test_public_and_internal_keys_partition_token_meta(component):
    public = set(public_token_keys(component))
    internal = set(internal_token_keys(component))
    assert public
    assert public | internal == set(TOKEN_META[component])
    assert not public & internal
    for key in public:
        meta = token_meta(component, key)
        assert meta.public
        assert meta.stability in ("stable", "experimental")
        assert meta.kind in ("color", "size", "font", "enum")
        assert meta.invalidates in ("layout", "repaint")
        # 颜色走 repaint，尺寸 / 字号走 layout
        assert meta.invalidates == ("repaint" if meta.kind == "color" else "layout")


def test_pilot_subset_is_curated_not_whole_schema():
    """public 子集经过筛选（内部几何标 public=False），不是 schema 全量。"""
    assert any(internal_token_keys(component) for component in PILOTS)
    for component in PILOTS:
        public = set(public_token_keys(component))
        assert public <= set(TOKEN_META[component])


@pytest.mark.parametrize("component", PILOTS)
def test_every_public_key_is_accepted_by_validator(component):
    """public key 100% 可写入 ``components``（Phase 1 验收）。"""
    for key in public_token_keys(component):
        meta = token_meta(component, key)
        validate_component_overrides({component: {key: _override_value(meta)}})


@pytest.mark.parametrize("component", PILOTS)
def test_internal_keys_remain_accepted_during_migration(component):
    """迁移期：``public=False`` 仍被校验器接受（后续批次才收紧）。"""
    for key in internal_token_keys(component):
        meta = token_meta(component, key)
        validate_component_overrides({component: {key: _override_value(meta)}})


# ==================== 1.2 / 1.4 派生 + 拆分 ====================


@pytest.mark.parametrize("component", PILOTS)
def test_build_tokens_are_pure_defaults(theme_scope, component):
    """``build_component_tokens`` 不应用 ``theme.components``（先派生、后覆盖）。"""
    key = {"Card": "padding", "Table": "row_height"}.get(component, "height")
    theme = theme_scope({component: {key: 44}})
    base = build_component_tokens(component, _MEDIUM, theme=theme)
    resolved = resolve_component_tokens(component, _MEDIUM, theme=theme)
    assert resolved[key] == 44
    assert base[key] != 44


def test_apply_component_overrides_does_not_recompute_dependents(theme_scope):
    """覆盖是最终值 merge：改 border 不重算 border_hover（显式 full matrix 语义）。"""
    theme = theme_scope({"Input": {"border": "#111111"}})
    resolved = resolve_component_tokens("Input", _MEDIUM, theme=theme)
    assert resolved["border"] == Color.from_hex("#111111")
    assert resolved["border_hover"] == theme.primary_hover


def test_resolved_tokens_are_read_only(theme_scope):
    theme_scope()
    resolved = resolve_component_tokens("Select", _MEDIUM)
    assert isinstance(resolved, Mapping)
    with pytest.raises(TypeError):
        resolved["height"] = 99  # type: ignore[index]


@pytest.mark.parametrize("component", PILOTS)
def test_resolve_is_stable_for_same_theme(component):
    first = resolve_component_tokens(component, _MEDIUM)
    second = resolve_component_tokens(component, _MEDIUM)
    assert dict(first) == dict(second)


@pytest.mark.parametrize(
    "component, accessor",
    (
        ("Button", lambda size: button_tokens(size)),
        ("Input", lambda size: input_tokens(size)),
        ("Card", lambda size: card_tokens()),
        ("Table", lambda size: table_tokens(size)),
        ("Select", lambda size: select_tokens(size)),
    ),
)
def test_component_token_accessors_match_resolver(component, accessor, theme_scope):
    key = "padding" if component == "Card" else ("row_height" if component == "Table" else "height")
    theme_scope({component: {key: 40}})
    tokens = accessor(_MEDIUM)
    assert dict(tokens) == dict(resolve_component_tokens(component, _MEDIUM))
    assert tokens[key] == 40


# ==================== 1.5 每个 public token 可覆盖 ====================


@pytest.mark.parametrize("component", PILOTS)
@pytest.mark.parametrize("size", (ComponentSize.SMALL, _MEDIUM, ComponentSize.LARGE))
def test_each_metric_public_token_overridable(component, size, theme_scope):
    """尺寸 / 字号 public token：覆盖 → resolve 读回（三档都合并）。"""
    keys = [
        key
        for key in public_token_keys(component)
        if token_meta(component, key).kind != "color"
    ]
    theme_scope({component: {key: _OVERRIDE_SIZE for key in keys}})
    resolved = resolve_component_tokens(component, size)
    for key in keys:
        assert resolved[key] == _OVERRIDE_SIZE, (component, key, size)


@pytest.mark.parametrize(
    ("key", "state", "slot"),
    (
        ("bg", "normal", "bg"),
        ("border", "normal", "border"),
        ("text", "normal", "text"),
        ("bg_hover", "hover", "bg"),
        ("border_hover", "hover", "border"),
        ("text_hover", "hover", "text"),
        ("bg_active", "active", "bg"),
        ("border_active", "active", "border"),
        ("text_active", "active", "text"),
        ("bg_disabled", "disabled", "bg"),
        ("border_disabled", "disabled", "border"),
        ("text_disabled", "disabled", "text"),
    ),
)
def test_each_button_color_token_overridable(key, state, slot, theme_scope):
    """Button 12 个状态色 public token 都能被 ``components`` 覆盖。"""
    theme = theme_scope({"Button": {key: _OVERRIDE_COLOR}})
    # State tokens drive non-solid roles; solid text uses its independent role token.
    variant = "outlined"
    colors = button_colors(
        theme,
        "primary",
        variant,
        custom_color=None,
        state=state,
    )
    assert getattr(colors, slot) == Color.from_hex(_OVERRIDE_COLOR)


@pytest.mark.parametrize("component", ("Input", "Card", "Table", "Select"))
def test_each_static_color_token_overridable(component, theme_scope):
    """静态颜色 public token：覆盖 → resolve 读回为 ``Color``。"""
    keys = [
        key
        for key in public_token_keys(component)
        if token_meta(component, key).kind == "color"
    ]
    theme_scope({component: {key: _OVERRIDE_COLOR for key in keys}})
    resolved = resolve_component_tokens(component, _MEDIUM)
    for key in keys:
        assert resolved[key] == Color.from_hex(_OVERRIDE_COLOR), (component, key)


@pytest.mark.parametrize(
    "component, key, pattern",
    (
        ("Input", "nope", "Unknown token"),
        ("Card", "bg", "must be Color"),
        ("Table", "cell_font_size", "must be int/float"),
        ("Select", "border_radius", "must be int/float"),
        ("Button", "bg", "must be Color"),
    ),
)
def test_invalid_override_rejected(component, key, pattern, theme_scope):
    with pytest.raises(ValueError, match=pattern):
        theme_scope({component: {key: "not-a-token" if key != "bg" else 123}})


def test_direct_theme_resolver_fallback_validates(theme_scope):
    """直接构造 ``Theme``（未经 manager）时 resolver 兜底校验。"""
    theme = Theme(SeedTokens(name=f"_direct_{next(_seq)}", components={"Table": {"nope": 1}}))
    with pytest.raises(ValueError, match="Unknown token"):
        resolve_component_tokens("Table", _MEDIUM, theme=theme)


def test_component_overrides_are_isolated_per_component(theme_scope):
    theme_scope({"Input": {"border_radius": 12}})
    assert resolve_component_tokens("Input", _MEDIUM)["border_radius"] == 12
    assert resolve_component_tokens("Select", _MEDIUM)["border_radius"] != 12
    assert resolve_component_tokens("Button", _MEDIUM)["border_radius"] != 12


# ==================== 1.3 组件读取层 ====================


def test_button_reads_border_radius_token(theme_scope):
    theme_scope({"Button": {"border_radius": 10}})
    button = Button(text="x")
    assert button.effective_border_radius == 10
    button.border_radius = 3
    assert button.effective_border_radius == 3


def test_input_reads_tokens_in_render(theme_scope):
    theme_scope(
        {
            "Input": {
                "bg": "#101010",
                "border": "#202020",
                "placeholder": "#303030",
                "border_radius": 9,
            }
        }
    )
    component = Input(placeholder="hi")
    component.layout(BoxConstraints(0, 200, 0, 40))
    ctx = HeadlessGraphicsContext()
    component.render(ctx)

    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#101010") in fills
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#202020") in borders
    radii = [call["radius"] for call in ctx.find_calls("draw_rectangle")]
    assert 9 in radii
    placeholder = [call for call in ctx.find_calls("draw_text") if call["text"] == "hi"]
    assert placeholder and placeholder[0]["color"] == Color.from_hex("#303030")


def test_input_reads_hover_and_focus_tokens(theme_scope):
    theme_scope(
        {
            "Input": {
                "border": "#111111",
                "border_hover": "#222222",
                "border_focus": "#333333",
            }
        }
    )
    component = Input()
    component.layout(BoxConstraints(0, 200, 0, 40))

    component._hover_progress.snap_to(1.0)
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    assert Color.from_hex("#222222") in [call["border"] for call in ctx.find_calls("draw_rectangle")]

    component._hover_progress.snap_to(0.0)
    component._focus_progress.snap_to(1.0)
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    calls = ctx.find_calls("draw_rectangle")
    assert Color.from_hex("#333333") in [call["border"] for call in calls]
    ring_colors = [call["fill"] for call in calls if call["fill"] is not None]
    assert any(color.r == Color.from_hex("#333333").r for color in ring_colors)


def test_input_disabled_uses_disabled_tokens(theme_scope):
    theme_scope({"Input": {"disabled_bg": "#010203", "disabled_text": "#040506", "disabled_border": "#070809"}})
    component = Input(placeholder="hi")
    component.disabled = True
    component.layout(BoxConstraints(0, 200, 0, 40))
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle")]
    assert Color.from_hex("#010203") in fills
    assert Color.from_hex("#070809") in borders
    placeholder = [call for call in ctx.find_calls("draw_text") if call["text"] == "hi"]
    assert placeholder and placeholder[0]["color"] == Color.from_hex("#040506")


def test_card_reads_tokens(theme_scope):
    theme_scope(
        {
            "Card": {
                "bg": "#111111",
                "border": "#222222",
                "border_radius": 14,
                "header_font_size": 20,
                "subtitle_font_size": 13,
            }
        }
    )
    card = Card(title="t", subtitle="s")
    assert card.effective_border_radius == 14
    assert card._root is not None
    assert card._root.bg_color == Color.from_hex("#111111")
    assert card._root.border_color == Color.from_hex("#222222")
    assert card._root.border_radius == 14
    # antd headerHeight = fontSizeLG × lineHeightLG + padding × 2（垂直内边距是 seed padding）
    theme = theme_manager.current_theme
    line_ratio = theme.line_height_lg / theme.font_size_lg
    expected_header = (
        20 * line_ratio
        + card_metrics_header_pad() * 2
        + 13
        + card_metrics_header_gap()
    )
    assert card._get_header_height() == expected_header


def card_metrics_header_pad() -> int:
    from tiny_gui.ui._metrics import card_metrics

    return int(card_metrics()["header_vertical_pad"])


def card_metrics_header_gap() -> int:
    from tiny_gui.ui._metrics import card_metrics

    return int(card_metrics()["header_gap"])


def test_card_disabled_uses_disabled_tokens(theme_scope):
    theme_scope({"Card": {"disabled_bg": "#010203", "disabled_border": "#040506"}})
    card = Card(title="t")
    card.disabled = True
    card.render(HeadlessGraphicsContext())
    assert card._root is not None
    assert card._root.bg_color == Color.from_hex("#010203")
    assert card._root.border_color == Color.from_hex("#040506")


def test_table_reads_font_and_color_tokens(theme_scope):
    theme_scope(
        {
            "Table": {
                "cell_font_size": 17,
                "header_font_size": 18,
                "header_bg": "#010101",
                "border": "#020202",
            }
        }
    )
    table = Table(
        columns=[TableColumn(data_index="name", title="名称", width=160)],
        data_source=[{"key": "0", "name": "张三"}],
    )
    assert table._get_body_font().size == 17
    table.layout(BoxConstraints.tight(400, 300))
    ctx = HeadlessGraphicsContext()
    table.render(ctx)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle") if call["fill"] is not None]
    assert Color.from_hex("#010101") in fills
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle") if call["border"] is not None]
    line_colors = [call["color"] for call in ctx.find_calls("draw_line") if call["color"] is not None]
    assert Color.from_hex("#020202") in borders + line_colors


def test_table_row_state_tokens(theme_scope):
    theme_scope({"Table": {"row_hover_bg": "#010101", "row_selected_bg": "#020202", "stripe_bg": "#030303"}})
    table = Table(
        columns=[TableColumn(data_index="name", title="名称", width=160)],
        data_source=[{"key": "0", "name": "a"}, {"key": "1", "name": "b"}],
        stripe=True,
    )
    table.layout(BoxConstraints.tight(400, 300))
    table._hovered_row = 0
    row_rect = Rect(0, 0, 100, 40)

    ctx = HeadlessGraphicsContext()
    table._render_row_background(ctx, 0, row_rect)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle") if call["fill"] is not None]
    assert Color.from_hex("#010101") in fills

    ctx = HeadlessGraphicsContext()
    table._render_row_background(ctx, 1, row_rect)
    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle") if call["fill"] is not None]
    assert Color.from_hex("#030303") in fills


def test_select_reads_tokens(theme_scope):
    theme_scope(
        {
            "Select": {
                "selector_bg": "#111111",
                "selector_border": "#222222",
                "selector_border_hover": "#666666",
                "selector_border_active": "#333333",
                "placeholder": "#444444",
                "border_radius": 11,
                "arrow": "#555555",
            }
        }
    )
    select = Select(options=[{"label": "a", "value": "a"}], placeholder="pick")
    assert select._trigger is not None
    assert select._trigger.bg_color == Color.from_hex("#111111")
    assert select._trigger.border_color == Color.from_hex("#222222")
    assert select._trigger.border_radius == 11
    assert select._trigger_text is not None
    assert select._trigger_text.color == Color.from_hex("#444444")
    assert select._trigger_arrow is not None
    assert select._trigger_arrow.color == Color.from_hex("#555555")

    select._hovered = True
    select._sync_trigger()
    assert select._trigger.border_color == Color.from_hex("#666666")


def test_select_option_tokens(theme_scope):
    from tiny_gui.ui.form.select import _SelectOverlay

    theme_scope(
        {
            "Select": {
                "dropdown_bg": "#111111",
                "option_selected_bg": "#222222",
                "option_hover_bg": "#333333",
                "panel_border_radius": 13,
            }
        }
    )
    select = Select(options=[{"label": "a", "value": "a"}, {"label": "b", "value": "b"}], value="a")
    panel = _SelectOverlay(select)
    select._hovered_index = 1
    assert panel._option_base_bg(select._options[0]) == Color.from_hex("#222222")
    assert panel._option_bg(1, select._options[1]) == Color.from_hex("#333333")
    assert select_tokens(select.size)["dropdown_bg"] == Color.from_hex("#111111")
    assert select_tokens(select.size)["panel_border_radius"] == 13


# ==================== 1.6 主题切换 / compact / 状态 ====================


@pytest.mark.parametrize("component", PILOTS)
def test_default_tokens_follow_theme_switch(component, theme_scope):
    """light ↔ dark：默认 token 跟随主题（覆盖随新主题重新应用）。"""
    theme_scope()  # light 默认主题
    if component == "Button":
        # Button 的颜色是状态矩阵（variant / color 维度），几何 token 不随主题变；
        # 状态色由 button_colors 逐主题解析。
        light = button_colors(theme_manager.current_theme, "primary", "solid", custom_color=None)
        theme_manager.set_theme("dark")
        dark = button_colors(theme_manager.current_theme, "primary", "solid", custom_color=None)
        assert (light.bg, light.border, light.text) != (dark.bg, dark.border, dark.text)
        return
    light = dict(resolve_component_tokens(component, _MEDIUM))
    theme_manager.set_theme("dark")
    dark = dict(resolve_component_tokens(component, _MEDIUM))
    assert light
    assert dark
    assert light != dark


def test_overrides_follow_theme_switch(theme_scope):
    theme = theme_scope({"Card": {"border_radius": 20}})
    assert dict(card_tokens())["border_radius"] == 20
    # 切到无覆盖的暗色主题：默认派生重新计算（不沿用旧覆盖）
    theme_manager.set_theme("dark")
    assert dict(card_tokens())["border_radius"] == theme_manager.current_theme.border_radius_lg
    assert theme_manager.current_theme.primary != theme.primary
    # 切回带覆盖的主题：覆盖重新生效
    theme_manager.set_theme(theme.name)
    assert dict(card_tokens())["border_radius"] == 20


def test_compact_theme_derives_component_tokens(theme_scope):
    theme = theme_scope(compact=True)
    assert theme.compact
    card = dict(card_tokens())
    assert card["padding"] == 16
    assert card["header_padding"] == 16
    assert card["header_font_size"] == theme.font_size_lg
    assert dict(select_tokens(_MEDIUM))["item_height"] == theme.height_default
    # 控件表面圆角取 Alias borderRadius（不再是小件档）
    assert dict(input_tokens(_MEDIUM))["border_radius"] == theme.border_radius


def test_compact_tokens_still_overridable(theme_scope):
    theme_scope({"Card": {"padding": 21}, "Select": {"item_height": 33}}, compact=True)
    assert dict(card_tokens())["padding"] == 21
    assert dict(select_tokens(_MEDIUM))["item_height"] == 33


def test_button_state_tokens_override(theme_scope):
    theme_scope(
        {
            "Button": {
                "bg_hover": "#111111",
                "bg_active": "#222222",
                "bg_disabled": "#333333",
                "border_disabled": "#333333",
                "text_disabled": "#444444",
            }
        }
    )
    button = Button(text="x", type="primary")
    button._hovered = True
    assert button._get_state_colors()[0] == Color.from_hex("#111111")
    button._hovered = False
    button._pressed = True
    assert button._get_state_colors()[0] == Color.from_hex("#222222")
    button._pressed = False
    button.disabled = True
    assert button._get_state_colors() == (
        Color.from_hex("#333333"),
        Color.from_hex("#333333"),
        Color.from_hex("#444444"),
    )


def test_card_hover_border_uses_token(theme_scope):
    theme_scope({"Card": {"border": "#111111", "border_hover": "#222222"}})
    card = Card(title="t", hoverable=True)
    card.layout(BoxConstraints(0, 300, 0, 200))
    card._hovered = True
    card._hover_motion.snap_to(1.0)
    ctx = HeadlessGraphicsContext()
    card.render(ctx)
    borders = [call["border"] for call in ctx.find_calls("draw_rectangle") if call["border"] is not None]
    assert Color.from_hex("#222222") in borders


# ==================== 1.3 直读 Alias 纪律（public 子集） ====================


_TOKENIZED_ALIASES = {
    "display/button.py": ("current_theme.border_radius",),
    "form/input.py": (
        "current_theme.bg_container",
        "current_theme.border_radius_sm",
        "current_theme.text_placeholder",
        "current_theme.text_disabled",
        "current_theme.text_selection_bg",
        "current_theme.text_tertiary",
        "current_theme.fill_tertiary",
        "current_theme.control_padding_vertical",
        "surface_colors(",
    ),
    "display/card.py": (
        "current_theme.bg_container",
        "current_theme.border_secondary",
        "current_theme.fill_quaternary",
        "current_theme.border_disabled",
        "current_theme.font_size_lg",
        "current_theme.font_size_sm",
        "current_theme.border_radius_lg",
        "surface_colors(",
    ),
    "form/select.py": (
        "current_theme.bg_elevated",
        "current_theme.border_radius_sm",
        "current_theme.border_radius_lg",
        "current_theme.text_placeholder",
        "current_theme.text_disabled",
        "current_theme.text_quaternary",
        "current_theme.text_tertiary",
        "current_theme.fill_quaternary",
        "current_theme.fill_tertiary",
        "current_theme.fill_secondary",
        "current_theme.bg_container",
        "current_theme.border_disabled",
        "surface_colors(",
    ),
    "display/virtual_table/render/render_mixin.py": (
        "current_theme.font_size_base",
        "current_theme.border_secondary",
        "current_theme.bg_container",
        "current_theme.fill_quaternary",
        "current_theme.fill_tertiary",
        "surface_colors(",
    ),
    "display/virtual_table/render/cells_mixin.py": (
        "current_theme.font_size_base",
        "current_theme.border_secondary",
        "current_theme.bg_container",
        "current_theme.fill_secondary",
    ),
    "display/virtual_table/render/theme_cache.py": ("current_theme.font_size_base",),
}


@pytest.mark.parametrize(("relative", "aliases"), sorted(_TOKENIZED_ALIASES.items()))
def test_public_tokens_have_no_direct_alias_reads(relative, aliases):
    """pilot public token 的取值只经 component token，不再直读 Alias。"""
    source = (_UI_ROOT / relative).read_text(encoding="utf-8")
    violations = []
    for alias in aliases:
        if alias in source:
            line = next(
                (i for i, text in enumerate(source.splitlines(), 1) if alias in text),
                0,
            )
            violations.append(f"{relative}:{line}: {alias}")
    assert not violations, "public token 仍直读 Alias:\n" + "\n".join(violations)
