"""ComponentToken 元数据层。

每个组件 token 声明一条 :class:`TokenMeta`：类型（颜色 / 尺寸 / 字号 / 枚举）、
失效语义（layout / repaint）、是否公开契约、稳定性。

设计约束（``docs/PLAN_component_token_system.md`` §2.3）：

- **public key 是契约**，internal key 只给组件内部使用；
- 新增公开 key 必须同时补 ``TOKEN_META`` 与测试
  （``tests/theme/test_component_tokens_phase1.py`` /
  ``test_component_tokens_phase2.py`` / ``test_component_tokens_phase3.py``）；
- 颜色 key 从 ``COLOR_SCHEMAS`` 自动派生（单一来源），尺寸 / 字号 / 枚举在本模块
  显式登记；迁移期校验器仍接受 schema 全量 key（``public=False`` 仅作标注，
  不拒绝覆盖），收紧到 ``public`` 子集留给后续批次；
- **Phase 3 起全覆盖**：显式登记表之外的组件由 ``_fill_missing_meta()`` 按
  schema key 的命名自动分类（``*_font_size`` → font，``*_weight`` → internal
  size，其余 → size）。所有公开组件都不再有「有 schema 无 meta」的缺口，
  新增 schema key 也无需两处维护。
"""

from dataclasses import dataclass
from typing import Dict, Literal, Sequence, Tuple

from ._component_tokens import COLOR_SCHEMAS

TokenKind = Literal["color", "size", "font", "enum"]
TokenInvalidates = Literal["layout", "repaint"]
TokenStability = Literal["stable", "experimental"]


@dataclass(frozen=True)
class TokenMeta:
    """单个组件 token 的元数据。"""

    kind: TokenKind
    invalidates: TokenInvalidates
    public: bool = True
    stability: TokenStability = "stable"


def _color(*, public: bool = True, stability: TokenStability = "stable") -> TokenMeta:
    return TokenMeta("color", "repaint", public=public, stability=stability)


def _size(*, public: bool = True, stability: TokenStability = "stable") -> TokenMeta:
    return TokenMeta("size", "layout", public=public, stability=stability)


def _font(*, public: bool = True, stability: TokenStability = "stable") -> TokenMeta:
    return TokenMeta("font", "layout", public=public, stability=stability)


def _enum(*, public: bool = True, stability: TokenStability = "stable") -> TokenMeta:
    return TokenMeta("enum", "repaint", public=public, stability=stability)


def _meta_map(
    component: str,
    *,
    sizes: Sequence[str] = (),
    fonts: Sequence[str] = (),
    enums: Sequence[str] = (),
    internal: Sequence[str] = (),
) -> Dict[str, TokenMeta]:
    """按类别批量声明（``internal`` = 尺寸类但暂不承诺公开）。

    颜色 key 直接来自 ``COLOR_SCHEMAS[component]``，避免 schema 与 meta 两处维护。
    """
    meta: Dict[str, TokenMeta] = {key: _color() for key in COLOR_SCHEMAS.get(component, ())}
    for key in sizes:
        meta[key] = _size()
    for key in fonts:
        meta[key] = _font()
    for key in enums:
        meta[key] = _enum()
    for key in internal:
        meta[key] = _size(public=False)
    return meta


#: 组件 → token key → 元数据。
#:
#: Phase 1 pilot + Phase 2 高价值组件全量登记；Phase 3 起其余组件的 schema key
#: 由 ``_fill_missing_meta()`` 自动补齐（见文件头），因此本表只需要维护
#: 「需要人工决定 public / stability」的 key。
TOKEN_META: Dict[str, Dict[str, TokenMeta]] = {
    "Button": _meta_map(
        "Button",
        sizes=(
            "height",
            "padding_x",
            "padding_y",
            "icon_gap",
            "loading_gap",
            "loading_icon_size",
            "border_radius",
        ),
        fonts=("font_size",),
        # control schema 的下述 key 对 Button 无消费路径，schema 放行但非公开契约
        internal=("addon_pad_x", "resize_handle_size"),
    ),
    "Input": _meta_map(
        "Input",
        sizes=("height", "padding_x", "padding_y", "addon_pad_x", "resize_handle_size", "border_radius"),
        fonts=("font_size",),
        internal=("icon_gap", "ring_spread", "ring_alpha"),
    ),
    "Card": _meta_map(
        "Card",
        sizes=(
            "padding",
            "header_padding",
            "header_gap",
            "content_gap",
            "actions_gap",
            "actions_padding",
            "loading_size",
            "border_radius",
            "border_width",
        ),
        fonts=("header_font_size", "subtitle_font_size"),
        internal=("preferred_width", "preferred_height"),
    ),
    "Table": _meta_map(
        "Table",
        sizes=(
            "cell_padding_x",
            "header_padding_x",
            "summary_padding_x",
            "row_height",
            "header_height",
            "tree_indent",
            "icon_gap",
            "expand_icon_size",
            "progress_bar_height",
            # Phase 2：表面圆角 / 行高 / 焦点与选中框 / 排序与编辑字号
            "surface_border_radius",
            "cell_line_height",
            "focus_ring_radius",
            "header_indicator_radius",
            "selection_check_radius",
        ),
        fonts=(
            "cell_font_size",
            "header_font_size",
            "summary_font_size",
            "sort_number_font_size",
            "edit_error_font_size",
        ),
        internal=(
            "expand_column_padding",
            "ellipsis_reserve",
            "auto_wrap_extra",
            "expand_arrow_gap",
            "bar_radius",
            "data_bar_padding",
            "color_scale_alpha",
            "icon_slot",
            "tooltip_slack",
            "expand_caret_width",
            "expand_caret_half_height",
            "expand_caret_top_offset",
            "sort_indicator_size",
            "sort_indicator_gap",
            "sort_indicator_arrow_size",
            "sort_indicator_up_ratio",
            "sort_indicator_down_ratio",
            "sort_indicator_number_gap",
            "progress_font_size",
            "image_placeholder_font_size",
        ),
    ),
    "Select": _meta_map(
        "Select",
        sizes=(
            "height",
            "padding_x",
            "padding_y",
            "item_height",
            "option_padding_x",
            "group_indent",
            "chip_padding_x",
            "chip_gap",
            "chip_close_gap",
            "clear_slot",
            "clear_icon_size",
            "icon_gap",
            "empty_padding",
            "border_radius",
            "panel_border_radius",
            "arrow_size",
            "chip_radius",
        ),
        fonts=("font_size", "option_group_font_size"),
    ),
    # ==================== Phase 2：高价值组件 ====================
    "Menu": _meta_map(
        "Menu",
        sizes=(
            "item_height",
            "item_pad_x",
            "bar_pad_x",
            "bar_gap",
            "icon_gap",
            "icon_slot",
            "shortcut_gap",
            "hover_inset",
            "item_margin_y",
            "indent",
            "base_indent",
            "bar_item_min_width",
            "popup_min_width",
            "popup_max_width",
            "arrow_size",
            "divider_height",
            "item_border_radius",
            "panel_border_radius",
            "divider_width",
            "indicator_height",
        ),
        fonts=("font_size", "shortcut_font_size"),
        internal=("font_weight", "selected_font_weight"),
    ),
    "Tabs": _meta_map(
        "Tabs",
        sizes=(
            "tab_height",
            "indicator_height",
            "gap",
            "card_gap",
            "card_padding_x",
            "icon_gap",
            "extra_gap",
            "add_button_width",
            "min_tab_width",
            "card_border_width",
            "card_border_radius",
            "close_icon_size",
            "close_gap",
            "add_icon_size",
        ),
        fonts=("font_size",),
        internal=("font_weight", "selected_font_weight"),
    ),
    "Modal": _meta_map(
        "Modal",
        sizes=(
            "width",
            "padding_v",
            "padding_h",
            "header_gap",
            "title_icon_gap",
            "content_gap",
            "footer_gap",
            "close_size",
            "icon_size",
            "border_radius",
        ),
        fonts=("title_font_size", "content_font_size"),
    ),
    "Drawer": _meta_map(
        "Drawer",
        sizes=(
            "width",
            "large_width",
            "padding_h",
            "padding_v",
            "footer_padding_v",
            "footer_padding_h",
            "header_height",
            "close_size",
            "close_gap",
            "border_radius",
            "border_width",
        ),
        fonts=("title_font_size",),
        internal=("title_weight",),
    ),
    "FloatingWindow": _meta_map(
        "FloatingWindow",
        sizes=(
            "width",
            "height",
            "min_width",
            "min_height",
            "header_height",
            "padding_x",
            "padding_y",
            "footer_padding_x",
            "footer_padding_y",
            "header_gap",
            "footer_gap",
            "close_size",
            "close_box_size",
            "close_gap",
            "margin",
            "frame_margin",
            "resize_handle",
            "border_radius",
            "border_width",
        ),
        fonts=("title_font_size",),
        internal=("title_weight",),
    ),
    "Message": _meta_map(
        "Message",
        sizes=(
            "top",
            "padding_x",
            "padding_y",
            "icon_gap",
            "item_gap",
            "stack_peek",
            "max_width",
            "edge_margin",
            "border_radius",
            "icon_size",
            "close_size",
        ),
        fonts=("font_size",),
    ),
    "Notification": _meta_map(
        "Notification",
        sizes=(
            "width",
            "padding_top",
            "padding_bottom",
            "padding_left",
            "icon_size",
            "close_size",
            "group_left",
            "group_right",
            "desc_gap",
            "close_inset",
            "item_gap",
            "stack_gap",
            "desc_line_height",
            "border_radius",
        ),
        fonts=("title_font_size", "text_font_size"),
        internal=("title_weight", "text_weight"),
    ),
    "Steps": _meta_map(
        "Steps",
        sizes=(
            "step_height",
            "circle_radius",
            "step_width",
            "preferred_height",
            "circle_gap",
            "title_gap",
            "desc_gap",
            "line_gap",
            "vertical_text_gap",
            "vertical_width",
            "check_size",
            "number_size",
            "icon_slot",
            "line_width",
            "check_line_width",
        ),
        fonts=("title_font_size", "desc_font_size", "number_font_size"),
        internal=("title_weight", "number_weight", "desc_weight"),
    ),
    "Timeline": _meta_map(
        "Timeline",
        sizes=("dot_radius", "left_margin", "content_gap", "item_gap", "line_width", "row_gap", "min_height", "dot_offset_y"),
        fonts=("title_font_size", "content_font_size", "time_font_size"),
        internal=("title_weight", "content_weight", "time_weight"),
    ),
    "Pagination": _meta_map(
        "Pagination",
        sizes=(
            "btn_size",
            "gap",
            "simple_label_pad",
            "total_gap",
            "jump_gap",
            "extra_gap",
            "arrow_size",
            "size_select_width",
            "jump_input_width",
            "border_width",
            "item_border_radius",
        ),
        fonts=("font_size",),
        internal=("font_weight", "active_font_weight"),
    ),
    "Tree": _meta_map(
        "Tree",
        sizes=(
            "indent",
            "search_pad_y",
            "search_height",
            "text_gap",
            "checkbox_gap",
            "checkbox_size",
            "arrow_size",
            "row_height",
            "item_border_radius",
            "checkbox_radius",
            "check_border_width",
            "check_mark_width",
        ),
        fonts=("font_size",),
        internal=("font_weight",),
    ),
    "Upload": _meta_map(
        "Upload",
        sizes=(
            "drop_height",
            "row_height",
            "pad",
            "row_padding_x",
            "row_padding_y",
            "status_width",
            "bar_width",
            "bar_height",
            "remove_size",
            "row_gap",
            "row_text_line_height",
            "border_width",
            "row_border_radius",
            "remove_icon_size",
            "remove_icon_width",
        ),
        fonts=("font_size", "row_font_size"),
        internal=("font_weight",),
    ),
    "Transfer": _meta_map(
        "Transfer",
        sizes=(
            "header_height",
            "item_height",
            "header_padding_x",
            "check_padding_x",
            "label_offset_x",
            "scrollbar_margin",
            "gap_width",
            "scrollbar_width",
            "check_size",
            "button_size",
            "panel_border_width",
            "border_radius",
            "check_border_width",
            "track_width",
            "title_offset_y",
            "thumb_min_size",
        ),
        fonts=("font_size",),
        internal=("header_font_weight", "item_font_weight"),
    ),
    "Chart": _meta_map(
        "Chart",
        sizes=(
            "title_height",
            "subtitle_height",
            "legend_height",
            "x_axis_height",
            "y_label_gap",
            "axis_top_margin",
            "char_width",
            "paint_margin",
            "legend_swatch_size",
            "legend_swatch_radius",
            "legend_gap",
            "legend_item_gap",
            "legend_padding_y",
            "title_padding_y",
            "subtitle_padding_y",
            "x_label_gap",
            "background_radius",
            "bar_radius",
            "grid_width",
            "axis_width",
        ),
        fonts=("title_font_size", "subtitle_font_size", "axis_font_size", "legend_font_size"),
        internal=(
            "axis_font_weight",
            "legend_font_weight",
            "label_font_weight",
            "title_font_weight",
            "subtitle_font_weight",
        ),
    ),
    # ==================== Phase 2.4：补齐缺失 schema ====================
    "Form": _meta_map("Form", sizes=("spacing", "padding", "label_width")),
    "FormItem": _meta_map("FormItem", sizes=("label_gap", "body_gap", "help_gap", "horizontal_gap")),
    "FormList": _meta_map("FormList", sizes=("spacing",)),
    "Image": _meta_map("Image", sizes=("border_width",)),
    "PreviewGroup": _meta_map(
        "PreviewGroup",
        sizes=(
            "thumb_width",
            "thumb_height",
            "spacing",
            "border_radius",
            "preview_gap",
            "preview_row_gap",
            "preview_control_size",
            "preview_control_icon_size",
            "preview_control_margin",
            "preview_footer_offset",
            "preview_image_max_height_ratio",
        ),
    ),
    "Fullscreen": _meta_map("Fullscreen", sizes=("close_size", "corner_margin")),
}


def _auto_meta(key: str) -> TokenMeta:
    """未显式登记 key 的自动分类（Phase 3 全覆盖兜底）。

    规则只依赖 key 命名（与既有 schema 命名规范一致）：

    - ``*_font_size`` → ``font``；
    - ``*_weight`` → ``size`` 且 ``public=False``（字重是组件内部排版细节）；
    - 其余 → ``size``。

    显式登记（``TOKEN_META`` 字面量 / ``_meta_map``）始终优先：自动层只补缺，
    不会覆盖人工标注的 ``public`` / ``stability``。
    """
    if key.endswith("font_size"):
        return _font()
    if key.endswith("weight"):
        return _size(public=False)
    return _size()


def _fill_missing_meta() -> None:
    """为全部 metrics / 颜色 schema key 补齐 ``TOKEN_META``（Phase 3 全覆盖）。

    延迟到函数内 import ``_metrics``：``_metrics`` 在导入期不反向依赖本模块，
    这里追加依赖仍保持单向（``_token_meta`` → ``_metrics`` / ``_component_tokens``）。
    """
    from ._metrics import _SCHEMA_KEYS, COMPONENT_METRICS_SCHEMAS

    for component, schemas in COMPONENT_METRICS_SCHEMAS.items():
        meta = TOKEN_META.setdefault(component, {})
        for key in COLOR_SCHEMAS.get(component, ()):
            meta.setdefault(key, _color())
        for schema_name in schemas:
            for key in _SCHEMA_KEYS[schema_name]:
                meta.setdefault(key, _auto_meta(key))


_fill_missing_meta()


def token_meta(component: str, key: str) -> TokenMeta:
    """取组件 token 元数据；未登记时抛 ``KeyError``（新增 key 必须补登记）。"""
    return TOKEN_META[component][key]


def public_token_keys(component: str) -> Tuple[str, ...]:
    """组件公开 token key（稳定排序，测试与文档消费）。"""
    return tuple(sorted(key for key, meta in TOKEN_META[component].items() if meta.public))


def internal_token_keys(component: str) -> Tuple[str, ...]:
    """组件内部 token key（迁移期仍可覆盖，但不是公开契约）。"""
    return tuple(sorted(key for key, meta in TOKEN_META[component].items() if not meta.public))


__all__ = [
    "TokenMeta",
    "TokenKind",
    "TokenInvalidates",
    "TokenStability",
    "TOKEN_META",
    "token_meta",
    "public_token_keys",
    "internal_token_keys",
]
