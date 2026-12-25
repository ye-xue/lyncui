"""组件尺寸/间距 token 层（ComponentSize 三档 → 主题 token）。

本模块是 **size 三档 → 主题 token** 的唯一权威：组件不再各自维护
私有尺寸映射表，只读取这里返回的度量字典。

分层约定（ADR 0006）：
- ``theme`` 持有 Alias token（``height_*`` / ``spacing_*`` …）；
- 本模块持有组件 metrics schema（组件名 → 三档 → key 类型）与默认值映射；
- 组件负责“具体值优先于档位”的 ``effective_xxx`` 出口（§17）。

覆盖：``SeedTokens(components={"Button": {...}})`` 中的尺寸 key 在此应用，
优先级为「实例参数 > 组件覆盖 > size 档位默认」。颜色 key 会被忽略
（由 ``ui/_component_tokens.py`` 处理）。

主题切换安全：按当前 ``Theme`` 实例 identity 缓存，切换主题后自动重建；
同一主题下热路径零重复构建（§6：禁止导入时冻结）。覆盖属于 Theme 的一部分，
因此不单独缓存。
"""

from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Set, Tuple, Type

from ..core import Color
from ..theme import Theme, theme_manager
from ._component_overrides import ensure_component_overrides_valid
from .enums import ComponentSize

_Metrics = Dict[ComponentSize, Dict[str, int]]

_SMALL = ComponentSize.SMALL
_MEDIUM = ComponentSize.MEDIUM
_LARGE = ComponentSize.LARGE

_SCHEMA_KEYS: Dict[str, Tuple[str, ...]] = {
    "control": (
        "height",
        "font_size",
        "padding_x",
        "padding_y",
        "icon_gap",
        "addon_pad_x",
        "resize_handle_size",
    ),
    "input_number": ("stepper_width", "handle_font_size", "control_width"),
    # Input 专属几何（control 提供高度 / 字号 / 内边距；这里是组件语义 key）
    "input": ("border_radius", "ring_spread", "ring_alpha", "clear_icon_size"),
    "text": ("font_size",),
    "tag": ("height", "font_size", "padding_x", "padding_y", "close_size"),
    "alert": (
        "padding_v",
        "padding_h",
        "padding_v_with_desc",
        "padding_h_with_desc",
        "icon_size",
        "icon_size_with_desc",
        "title_font_size",
        "title_font_size_with_desc",
        "border_radius",
    ),
    "select": (
        "height",
        "font_size",
        "padding_x",
        "padding_y",
        "item_height",
        "option_padding_x",
        "option_padding_y",
        "group_indent",
        "chip_padding_x",
        "chip_gap",
        "chip_close_gap",
        "chip_height",
        "clear_slot",
        "clear_icon_size",
        "icon_gap",
        "empty_padding",
        "border_radius",
        "panel_border_radius",
        # antd ``.ant-select-dropdown { padding: paddingXXS }`` + 选项行 ``borderRadiusSM``
        "panel_padding",
        "option_border_radius",
        "arrow_size",
        "chip_radius",
        "option_group_font_size",
    ),
    "picker": (
        "height",
        "font_size",
        "padding_x",
        "padding_y",
        "border_radius",
        "preset_gap",
        "preset_width",
        "icon_size",
        "sep_width",
        "clear_slot",
        "footer_link_pad_x",
        "footer_padding_h",
        "panel_padding",
        "panel_gap",
    ),
    "date_panel": (
        "width",
        "pad_x",
        "pad_y",
        "header_height",
        "header_pad",
        "weekday_height",
        "cell_width",
        "cell_height",
        "cell_size",
        "cell_radius",
        "mode_cell_height",
        "nav_size",
        "nav_icon_size",
        "footer_height",
        "title_gap",
        "title_padding_x",
        "nav_gap",
    ),
    "time_panel": (
        "item_height",
        "column_height",
        "column_width",
        "font_size",
        "footer_height",
        "cell_margin",
        "cell_radius",
        "scrollbar_width",
    ),
    "chart": (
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
        # Phase 2 ComponentToken：字号 / 字重 / 网格与轴描边宽度（Alias 派生）
        "title_font_size",
        "subtitle_font_size",
        "axis_font_size",
        "legend_font_size",
        "axis_font_weight",
        "legend_font_weight",
        "label_font_weight",
        "title_font_weight",
        "subtitle_font_weight",
        "grid_width",
        "axis_width",
    ),
    "card": (
        "padding",
        "header_padding",
        "header_gap",
        "content_gap",
        "actions_gap",
        "actions_padding",
        "loading_size",
        "preferred_width",
        "preferred_height",
        "header_font_size",
        "subtitle_font_size",
        "header_vertical_pad",
        "border_radius",
        "border_width",
    ),
    "divider": (
        "margin_vertical",
        "margin_vertical_with_title",
        "margin_vertical_small",
        "margin_vertical_medium",
        "margin_horizontal",
        "title_padding",
        "line_width",
        "dash_on",
        "dash_off",
        # Phase 3 ComponentToken：标题字号 / 字重（plain 档单独成 key，保持零视觉迁移）
        "title_font_size",
        "plain_title_font_size",
        "title_font_weight",
        "plain_title_font_weight",
    ),
    "timeline": (
        "dot_radius",
        "left_margin",
        "content_gap",
        "item_gap",
        "line_width",
        "row_gap",
        "min_height",
        # Phase 2 ComponentToken：字号 / 字重 / 节点纵向偏移（Alias 派生）
        "title_font_size",
        "content_font_size",
        "time_font_size",
        "title_weight",
        "content_weight",
        "time_weight",
        "dot_offset_y",
        # antd 6.6.8 Timeline：节点描边宽度 / 项底部间距
        "dot_border_width",
        "item_padding_bottom",
    ),
    "steps": (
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
        # Phase 2 ComponentToken：字号 / 字重 / 线宽（Alias 派生）
        "title_font_size",
        "desc_font_size",
        "number_font_size",
        "title_weight",
        "number_weight",
        "desc_weight",
        "line_width",
        "check_line_width",
    ),
    # Phase 3 ComponentToken：圆角 / 描边宽度（状态色见 COLOR_SCHEMAS）
    "checkbox": ("box_size", "font_size", "label_gap", "border_radius", "border_width"),
    "radio": (
        "dot_size",
        "font_size",
        "label_gap",
        "border_radius",
        "border_width",
        "button_padding_x",
    ),
    "switch": (
        "width",
        "height",
        "thumb_size",
        "font_size",
        "label_gap",
        "border_width",
        "border_radius",
        "track_padding",
    ),
    "slider": (
        "thumb_size",
        "thumb_size_hover",
        "track_height",
        "dot_size",
        "value_gap",
        "value_text_width",
        "mark_font_size",
        "thumb_border_width",
        "thumb_border_width_hover",
        "font_size",
    ),
    "rate": ("star_size", "gap", "hover_scale_percent", "border_radius", "border_width"),
    "progress": (
        "bar_height",
        "circle_size",
        "info_gap",
        "info_pad",
        "circle_text_font_size",
    ),
    "avatar": ("size", "border_radius", "text_weight", "font_size", "icon_font_size"),
    "pagination": (
        "btn_size",
        "font_size",
        "gap",
        "simple_label_pad",
        "total_gap",
        "jump_gap",
        "extra_gap",
        "arrow_size",
        "size_select_width",
        "jump_input_width",
        # Phase 2 ComponentToken：字重 / 描边 / 按钮圆角（Alias 派生）
        "font_weight",
        "active_font_weight",
        "border_width",
        "item_border_radius",
    ),
    "tabs": (
        "tab_height",
        "indicator_height",
        "font_size",
        "gap",
        "card_gap",
        "card_padding_x",
        "icon_gap",
        "extra_gap",
        "add_button_width",
        "min_tab_width",
        # antd horizontalMargin / verticalItemPadding / verticalItemMargin
        "horizontal_margin",
        "vertical_pad_y",
        "vertical_pad_x",
        "vertical_gap",
        # Phase 2 ComponentToken：字重 / 卡片描边 / 关闭图标（Alias 派生）
        "font_weight",
        "selected_font_weight",
        "card_border_width",
        "card_border_radius",
        "close_icon_size",
        "close_gap",
        "add_icon_size",
    ),
    "menu": (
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
        "collapsed_width",
        "horizontal_height",
        # Phase 2 ComponentToken：字号 / 字重 / 圆角 / 描边（Alias 派生）
        "font_size",
        "shortcut_font_size",
        "item_border_radius",
        "panel_border_radius",
        "font_weight",
        "selected_font_weight",
        "divider_width",
        "indicator_height",
        # antd 6.6.8 Menu：子菜单圆角 / 水平圆角 / 激活条宽度 / 收起图标尺寸
        "sub_menu_item_border_radius",
        "horizontal_item_border_radius",
        "active_bar_width",
        "collapsed_icon_size",
    ),
    # Dropdown 独立几何（antd Dropdown 弹层：controlHeight 32px 行高、面板 padding 4、
    # 行间 margin 0、item 圆角 borderRadiusSM、面板圆角 borderRadiusLG；与 Menu 分离）。
    "dropdown": (
        "item_height",
        "item_pad_x",
        "panel_pad_y",
        "item_margin_y",
        "hover_inset",
        "icon_gap",
        "icon_slot",
        "shortcut_gap",
        "popup_min_width",
        "popup_max_width",
        "arrow_size",
        "divider_height",
        # Phase 2 ComponentToken：字号 / 字重 / 圆角 / 描边（Alias 派生）
        "font_size",
        "shortcut_font_size",
        "item_border_radius",
        "panel_border_radius",
        "font_weight",
        "selected_font_weight",
        "divider_width",
    ),
    "context_menu": (
        "item_height",
        "padding_x",
        "min_width",
        "icon_slot_extra",
        "icon_gap",
        "label_trailing",
        "shortcut_gap",
    ),
    "breadcrumb": ("line_height", "separator_margin_x", "font_size", "border_radius"),
    "tree": (
        "indent",
        "search_pad_y",
        "search_height",
        "text_gap",
        "checkbox_gap",
        "checkbox_size",
        "arrow_size",
        # Phase 2 ComponentToken：字号 / 字重 / 行高 / 勾选与行圆角（Alias 派生）
        "row_height",
        "font_size",
        "font_weight",
        "item_border_radius",
        "checkbox_radius",
        "check_border_width",
        "check_mark_width",
        # antd：node-content-wrapper 的水平内缩（paddingInline 8）
        "highlight_inset_x",
    ),
    "scrollbar": ("size", "min_thumb_size"),
    "loading": ("spinner_size", "gap"),
    # Phase 3：独立加载指示器 / 图形组件的组件级 schema（此前只在
    # ``COMPONENT_METRICS_PENDING`` 中给实例参数入口）。
    # ``Spin`` 的默认尺寸是 ``height_small``（不是 LoadingService 的
    # ``spinner_size``），因此单独建 schema，不再借用 Loading。
    "spin": ("size", "dot_size", "content_height"),
    "simple_loading": ("size",),
    "dot_loading": ("size",),
    "svg": (),
    "modal_mask": (),
    # 浮层基座（AnchoredPanel）：锚定放置间距 + 显隐动效隐藏态几何。
    # ``hidden_scale_ratio`` 为百分比整数（80 = 0.8，与 Table 的 ratio 键同口径）。
    "overlay": ("gap", "margin", "hidden_scale_ratio", "hidden_offset_y"),
    "carousel": (
        "arrow_size",
        "dot_size_active",
        "dot_size_inactive",
        "dot_height",
        "dot_gap",
        "indicator_offset",
    ),
    "grid_view": ("spacing", "run_spacing"),
    "empty": (
        "icon_size",
        "padding",
        # Phase 3 ComponentToken：图形 / 文案几何与字号（Alias 派生）
        "gap",
        "description_font_size",
        "details_font_size",
        "border_width",
        "graphic_radius",
        "description_weight",
        "details_weight",
    ),
    "icon": ("size", "border_radius"),
    "upload": (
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
        # Phase 2 ComponentToken：字号 / 字重 / 描边 / 圆角 / 删除叉几何（Alias 派生）
        "font_size",
        "row_font_size",
        "row_text_line_height",
        "font_weight",
        "border_width",
        "row_border_radius",
        # antd Dragger：borderRadius = borderRadiusLG(8)
        "drop_border_radius",
        "remove_icon_size",
        "remove_icon_width",
    ),
    "console": ("padding_x", "padding_y", "line_spacing", "scrollbar_gap", "line_height"),
    "button": (
        "icon_gap",
        "loading_gap",
        "loading_icon_size",
        "border_radius",
        "font_weight",
        "only_icon_size",
    ),
    "collapse": (
        "extra_gap",
        "arrow_size",
        "arrow_gap",
        "text_pad_x",
        # Phase 3 ComponentToken：表头高度 / 字号 / 字重 / 描边 / 圆角（Alias 派生）
        "header_height",
        "header_font_size",
        "header_font_weight",
        "border_radius",
        "border_width",
        # antd：面板 body 的 contentPadding（四边 16）
        "content_padding",
    ),
    "badge": (
        "count_size",
        "dot_size",
        "offset",
        "text_width_ratio",
        # Phase 3 ComponentToken：字号 / 字重 / 内边距（Alias 派生）
        "font_size",
        "font_weight",
        "padding",
        # antd 6.6.8 Badge：状态点尺寸（statusSize）
        "status_size",
    ),
    "transfer": (
        "header_height",
        "item_height",
        # antd 6.6.8 Transfer：列表项垂直内边距（itemPaddingBlock）
        "item_padding_block",
        # antd：listWidth 180 / listHeight 200（固定面板尺寸）
        "list_width",
        "list_height",
        "header_padding_x",
        "check_padding_x",
        "label_offset_x",
        "scrollbar_margin",
        "gap_width",
        "scrollbar_width",
        "check_size",
        "button_size",
        # Phase 2 ComponentToken：字号 / 字重 / 描边 / 圆角 / 滚动条（Alias 派生）
        "font_size",
        "header_font_weight",
        "item_font_weight",
        "panel_border_width",
        "border_radius",
        "check_border_radius",
        "check_border_width",
        "track_width",
        "title_offset_y",
        "thumb_min_size",
    ),
    "modal": (
        "width",
        # antd ``contentPadding``：竖直 paddingMD(20) / 水平 paddingContentHorizontalLG(24)
        "padding_v",
        "padding_h",
        "header_gap",
        "title_icon_gap",
        "content_gap",
        "footer_gap",
        "close_size",
        "close_box_size",
        # Phase 2 ComponentToken：标题 / 正文 / 图标字号与表面圆角（Alias 派生）
        "title_font_size",
        "title_line_height",
        "content_font_size",
        "icon_size",
        "border_radius",
    ),
    "perf_overlay": (
        "width",
        "padding",
        "header_height",
        "fps_row_height",
        "chart_height",
        "row_height",
        "row_gap",
        "content_gap",
        "close_size",
        "corner_margin",
        "chart_bar_gap",
    ),
    "drawer": (
        "width",
        "large_width",
        "padding_h",
        "padding_v",
        "footer_padding_v",
        "footer_padding_h",
        "header_height",
        "close_size",
        "close_gap",
        # Phase 2 ComponentToken：标题字号 / 字重 / 表面圆角与描边（Alias 派生）
        "title_font_size",
        "title_weight",
        "border_radius",
        "border_width",
    ),
    "floating_window": (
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
        "title_font_size",
        "title_weight",
        "border_radius",
        "border_width",
    ),
    "notification": (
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
        # Phase 2 ComponentToken：字号 / 字重 / 间距 / 圆角（Alias 派生）
        "item_gap",
        "stack_gap",
        "title_font_size",
        "text_font_size",
        "desc_line_height",
        "title_weight",
        "text_weight",
        "border_radius",
    ),
    "message": (
        "top",
        # Phase 2 ComponentToken：内边距 / 间距 / 字号 / 圆角（Alias 派生）
        "padding_x",
        "padding_y",
        "icon_gap",
        "item_gap",
        "stack_peek",
        "max_width",
        "edge_margin",
        "border_radius",
        "font_size",
        "icon_size",
        "close_size",
    ),
    # Phase 2.4：补齐此前无组件级 schema 的公开组件
    "form": ("spacing", "padding", "label_width"),
    "form_item": (
        "label_gap",
        "body_gap",
        "help_gap",
        "horizontal_gap",
        "label_height",
        "label_font_size",
        "help_font_size",
    ),
    "form_list": ("spacing",),
    "image": ("border_width",),
    "preview_group": (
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
    "fullscreen": ("close_size", "corner_margin"),
    "tooltip": (
        "padding_v",
        "padding_h",
        "min_width",
        "min_height",
        "max_width",
        "arrow_size",
        "font_size",
        "border_radius",
        "font_weight",
    ),
    "popover": (
        "padding_v",
        "padding_h",
        "width",
        "title_min_width",
        "title_gap",
        "divider_gap",
        "line_spacing",
        # Phase 3 ComponentToken：气泡几何 / 字号 / 字重 / 圆角（Alias 派生）
        "arrow_size",
        "title_font_size",
        "content_font_size",
        "title_weight",
        "content_weight",
        "border_radius",
    ),
    "splitter": (
        "bar_size",
        "handle_size",
        "handle_thickness",
        "icon_size",
        "button_size",
        "border_radius",
    ),
    "skeleton": (
        "title_height",
        "row_height",
        "row_gap",
        "title_gap",
        "avatar_title_gap",
        "avatar_size",
        "block_radius",
    ),
    "descriptions": (
        "padding_v",
        "padding_h",
        "title_font_size",
        "label_font_size",
        "content_font_size",
        "row_gap",
        "label_gap",
        "label_min_width",
        "label_reserve",
        "title_margin_bottom",
        "item_padding_bottom",
    ),
    "statistic": ("title_font_size", "value_font_size", "gap"),
    "result": (
        "icon_size",
        "padding_v",
        "padding_h",
        "title_font_size",
        "sub_title_font_size",
        "gap",
        "extra_gap",
        "icon_title_gap",
        "extra_margin",
        "content_gap",
        "content_padding_v",
        "content_padding_h",
    ),
    "segmented": (
        "height",
        "padding",
        "item_padding_x",
        "item_gap",
        # Phase 3 ComponentToken：轨道 / 选项圆角与描边（按 size 档派生）
        "track_border_radius",
        "item_border_radius",
        "border_width",
    ),
    "popconfirm": (
        "padding_v",
        "padding_h",
        "min_width",
        "max_width",
        "button_gap",
        "arrow_size",
        "icon_gap",
        "desc_gap",
        "icon_size",
    ),
    "cascader": (
        "height",
        "font_size",
        "padding_x",
        "padding_y",
        "item_height",
        "menu_width",
        "trigger_width",
        "max_height",
        "checkbox_size",
        "row_padding_x",
        "option_padding_y",
        "row_gap",
        "panel_padding",
        "search_gap",
        "icon_gap",
        "tag_gap",
        "icon_size",
    ),
    "tree_select": (
        "max_height",
        "panel_padding_v",
        "panel_padding_h",
        "min_width",
        "icon_gap",
        "tag_gap",
        "icon_size",
        "trigger_width",
    ),
    "table": (
        "tree_indent",
        "expand_icon_size",
        "expand_column_padding",
        "cell_padding_x",
        "ellipsis_reserve",
        # antd：tableSelectionColumnWidth = controlHeight
        "selection_column_width",
        "header_padding_x",
        "summary_padding_x",
        "auto_wrap_extra",
        "row_height",
        "header_height",
        "expand_arrow_gap",
        "bar_radius",
        "data_bar_padding",
        # 色阶条件格式的半透明底 alpha（0-255，渲染期不写字面量）
        "color_scale_alpha",
        "icon_gap",
        "icon_slot",
        "tooltip_slack",
        # 进度条单元格：条高独立于字号（百分比文字改 font_size_sm 后条高不变）
        "progress_bar_height",
        # 展开三角：首列左侧视觉带宽度（渲染裁剪 / 命中带同源）与手绘三角几何
        "expand_caret_width",
        "expand_caret_half_height",
        "expand_caret_top_offset",
        # 排序指示器：上下三角与多列排序序号的手绘几何（渲染 / 布局同源）
        "sort_indicator_size",
        "sort_indicator_gap",
        "sort_indicator_arrow_size",
        "sort_indicator_up_ratio",
        "sort_indicator_down_ratio",
        "sort_indicator_number_gap",
        # Phase 1 ComponentToken：单元格 / 表头 / 表尾 / 进度 / 图片占位字号
        "cell_font_size",
        "header_font_size",
        "summary_font_size",
        "progress_font_size",
        "image_placeholder_font_size",
        # Phase 2 ComponentToken：表面圆角 / 行高 / 选中框与表头条圆角 / 字号（Alias 派生）
        "surface_border_radius",
        "cell_line_height",
        "focus_ring_radius",
        "header_indicator_radius",
        "selection_check_radius",
        "sort_number_font_size",
        "edit_error_font_size",
    ),
}

# 组件默认尺寸（原 Theme 扁平 token，T12b–T12d 归位）
_TAG_HEIGHTS = {_SMALL: 20, _MEDIUM: 22, _LARGE: 28}
_TAG_CLOSE_SIZE = 10
# antd Tag：``tagPaddingHorizontal = 8``，CSS ``paddingInline = 8 - lineWidth``
_TAG_PADDING_X = 7

# 控件水平内边距的组件特化（antd ComponentToken，覆盖 control schema 的通用值）。
# - Button：``paddingInline = paddingContentHorizontal(16) - lineWidth(1) = 15``；
#   ``paddingInlineSM = 8 - lineWidth = 7``；``paddingInlineLG`` 与默认同档。
# - Input / Select 触发器：``paddingInline = paddingSM(12) - lineWidth = 11``；
#   小档 ``paddingXS(8) - lineWidth = 7``，大档同 Button。
_COMPONENT_CONTROL_PADDING_X: Dict[str, Dict[ComponentSize, int]] = {
    "Button": {_SMALL: 7, _MEDIUM: 15, _LARGE: 15},
    # antd Input/Select：默认 `paddingInline = paddingSM(12) - lineWidth = 11`、
    # 小档 `controlPaddingHorizontalSM(8) - lineWidth = 7`；**大档不覆盖**（沿用 11）。
    # 早期误把 `paddingContentHorizontal(16)` 当来源，把大档写成 15（多 4px）。
    "Input": {_SMALL: 7, _MEDIUM: 11, _LARGE: 11},
    "Select": {_SMALL: 7, _MEDIUM: 11, _LARGE: 11},
}

# 控件字号的组件特化（antd ComponentToken）。
# - Button：``contentFontSizeSM ?? fontSize``（antd 未覆盖 ``contentFontSizeSM``，
#   故小档字号继承 ``fontSize(14)``，并非 ``fontSizeSM(12)``）；中大档同 control。
_COMPONENT_CONTROL_FONT_SIZE: Dict[str, Dict[ComponentSize, int]] = {
    "Button": {_SMALL: 14},
}

_CHECKBOX_SIZE = {_SMALL: 14, _MEDIUM: 16, _LARGE: 20}
_RADIO_SIZE = {_SMALL: 14, _MEDIUM: 16, _LARGE: 20}
#: antd Switch（``es/switch/style/index.ts`` ``prepareComponentToken``）：
#: 默认档 ``trackHeight = fontSize(14) × lineHeight(22/14) = 22``、
#: ``trackMinWidth = handleSize×2 + trackPadding×4 = 44``；
#: 小档 ``trackHeightSM = controlHeight/2 = 16``、``trackMinWidthSM = 28``。
#: 大档是本仓扩展（antd 无 ``-lg``），按同一比例外推。
_SWITCH_SIZE = {
    _SMALL: {"width": 28, "height": 16, "thumb_size": 12},
    _MEDIUM: {"width": 44, "height": 22, "thumb_size": 18},
    _LARGE: {"width": 56, "height": 28, "thumb_size": 24},
}
#: antd ``switchHandleActiveInset: '-30%'``：按下时拇指沿轴向拉伸的额外宽度比例。
SWITCH_HANDLE_STRETCH = 0.3

#: ``DragArea`` 判定"开始拖拽"的位移阈值（逻辑像素）。
#:
#: 必须**小于** ``ClickSynthesizer.CLICK_DISTANCE``（5px）：双击合成的抖动
#: 容差是 5px，阈值若 ≥5 就会把双击手势判成拖拽。取 4px 与 Windows 的
#: ``SM_CXDRAG`` 一致，同时给双击留 1px 余量。
DRAG_THRESHOLD = 4.0

#: antd Slider：railSize 固定 4、dotSize 8（均不随 size 档变化）
_SLIDER_RAIL_SIZE = 4
_SLIDER_DOT_SIZE = 8
_RATE_SIZE = {
    # antd Rate：starSize = controlHeight * 0.625（SM 24→15 / MD 32→20 / LG 40→25）；
    # 星间距固定 marginXS = 8（与档位无关）。
    _SMALL: {"star": 15, "gap": 8},
    _MEDIUM: {"star": 20, "gap": 8},
    _LARGE: {"star": 25, "gap": 8},
}
_PROGRESS_SIZE = {
    # antd：环形 small = 60 / 默认 = 120（es/progress/utils.js getSize）
    _SMALL: {"bar": 6, "circle": 60},
    _MEDIUM: {"bar": 8, "circle": 120},
    _LARGE: {"bar": 12, "circle": 160},
}
_AVATAR_SIZE = {_SMALL: 24, _MEDIUM: 32, _LARGE: 40}
_PAGINATION_SIZE = {_SMALL: 24, _MEDIUM: 32, _LARGE: 40}
_TABS_HEIGHT = {_SMALL: 32, _MEDIUM: 40, _LARGE: 48}
_TABS_INDICATOR_HEIGHT = 2
# AntD v5 Tabs：horizontalItemGutter 32（line 间距）/ cardGutter 2 / cardPadding 16
_TABS_SPACING = {"gap": 32, "card_gap": 2, "card_padding_x": 16}
_OPTION_HEIGHT = {_SMALL: 24, _MEDIUM: 32, _LARGE: 40}
_DATE_PANEL = {
    # antd panel = 288：水平 padding 18 + 7×36
    "width": 288,
    "pad_x": 18,
    "pad_y": 8,
    "header_height": 40,
    "header_pad": 8,
    "weekday_height": 30,
    "cell_width": 36,
    "cell_height": 30,
    "cell_size": 24,
    "cell_radius": 4,
    "mode_cell_height": 56,
    "nav_size": 28,
    "nav_icon_size": 12,
    "footer_height": 38,
}
_TIME_PANEL = {
    "item_height": 28,
    "column_height": 224,
    "column_width": 56,
    "footer_height": 38,
    "cell_margin": 4,
    "scrollbar_width": 8,
}
_MENU_ITEM_HEIGHT = 40
_CONTEXT_MENU_ITEM_HEIGHT = 32
_CONTEXT_MENU_PADDING_X = 12
_CONTEXT_MENU_MIN_WIDTH = 160
_TREE_INDENT = 24
_BADGE_DOT_SIZE = 6
# Divider 虚线节拍（on / off 像素）：线宽 1px 不变，虚线节拍随 compact 小幅收缩
_DIVIDER_DASH_ON = 5
_DIVIDER_DASH_OFF = 3
#: antd Transfer 固定面板尺寸：listWidth 180 / listHeight 200
_TRANSFER_LIST_WIDTH = 180
_TRANSFER_LIST_HEIGHT = 200
_MODAL_WIDTH = 520
_DRAWER_WIDTH = 378
_DRAWER_LARGE_WIDTH = 736
_NOTIFICATION_WIDTH = 384
_MESSAGE_TOP = 8
_TOOLTIP_PADDING = {"padding_v": 6, "padding_h": 8}
_POPOVER_PADDING = {"padding_v": 12, "padding_h": 12}
_SPLITTER_METRICS = {
    "bar_size": 6,
    "handle_size": 20,
    "handle_thickness": 1,
    "icon_size": 8,
    "button_size": 20,
}

# 公开组件名 → 内部 schema 名（覆盖校验与解析共用）
COMPONENT_METRICS_SCHEMA: Dict[str, str] = {
    "Control": "control",
    "Button": "control",
    "Input": "input",
    "InputNumber": "input_number",
    "Text": "text",
    "Tag": "tag",
    "Alert": "alert",
    "Chart": "chart",
    "Card": "card",
    "Divider": "divider",
    "Timeline": "timeline",
    "Steps": "steps",
    "Select": "select",
    "Picker": "picker",
    "DatePicker": "picker",
    "TimePicker": "picker",
    "Calendar": "date_panel",
    "TimePanel": "time_panel",
    "Checkbox": "checkbox",
    "Radio": "radio",
    "Switch": "switch",
    "Slider": "slider",
    "Rate": "rate",
    "Progress": "progress",
    "Avatar": "avatar",
    "Pagination": "pagination",
    "Tabs": "tabs",
    "Menu": "menu",
    "ContextMenu": "context_menu",
    "Dropdown": "dropdown",
    "Breadcrumb": "breadcrumb",
    "Tree": "tree",
    "Badge": "badge",
    "Scrollbar": "scrollbar",
    "Loading": "loading",
    "Spin": "spin",
    "SimpleLoading": "simple_loading",
    "DotLoading": "dot_loading",
    "Svg": "svg",
    "ModalMask": "modal_mask",
    "AnchoredPanel": "overlay",
    "Carousel": "carousel",
    "GridView": "grid_view",
    "Empty": "empty",
    "Icon": "icon",
    "Upload": "upload",
    "Console": "console",
    "Collapse": "collapse",
    "Transfer": "transfer",
    "Modal": "modal",
    "PerformanceOverlay": "perf_overlay",
    "Drawer": "drawer",
    "FloatingWindow": "floating_window",
    "Notification": "notification",
    "Message": "message",
    "Tooltip": "tooltip",
    "Popover": "popover",
    "Splitter": "splitter",
    "Skeleton": "skeleton",
    "Descriptions": "descriptions",
    "Statistic": "statistic",
    "Result": "result",
    "Segmented": "segmented",
    "Popconfirm": "popconfirm",
    "Cascader": "cascader",
    "TreeSelect": "tree_select",
    "Table": "table",
    # Phase 2.4：补齐此前无组件级 schema 的公开组件
    "Form": "form",
    "FormItem": "form_item",
    "FormList": "form_list",
    "Image": "image",
    "PreviewGroup": "preview_group",
    "Fullscreen": "fullscreen",
}

#: 组件实际消费的全部 metrics schema（一个组件可读取多个 schema）。
#: 覆盖校验按这里的并集放行 key；``_table(schema, component)`` 只应用本 schema 的 key，
#: 因此同一份覆盖会落到组件真正读取的各个 schema 上。
COMPONENT_METRICS_SCHEMAS: Dict[str, Tuple[str, ...]] = {
    name: (schema,) for name, schema in COMPONENT_METRICS_SCHEMA.items()
}
COMPONENT_METRICS_SCHEMAS.update(
    {
        # Button：control（高度 / 字号 / 内边距）+ button（icon / loading 间距与图标尺寸）
        "Button": ("control", "button"),
        # Input：control（触发器几何）+ input（圆角 / activeShadow 环）
        "Input": ("control", "input"),
        # 以下组件既读自己的 schema，也读通用 control（触发器几何）
        "Segmented": ("segmented", "control"),
        "TreeSelect": ("tree_select", "control"),
        "Console": ("console", "control"),
        "Skeleton": ("skeleton", "control"),
        # Dropdown 根 / 级联菜单由 MenuPanel 绘制，但几何走独立 dropdown schema
        # （antd Dropdown 32px 紧凑菜单），不再复用 menu schema 的 40px 行高。
        "Dropdown": ("dropdown",),
    }
)

#: 没有独立覆盖入口、复用父组件 schema 的公开组件名 → 父组件名。
#: 这些名字出现在 ``components`` 中会报错并提示改写的父名（不会静默失效）。
COMPONENT_METRICS_ALIASES: Dict[str, str] = {
    "CheckboxGroup": "Checkbox",
    "RadioGroup": "Radio",
    "RadioButton": "Radio",
    "CheckableTag": "Tag",
    "StatisticCountdown": "Statistic",
    "RangePicker": "DatePicker",
}

#: 尚无组件级 schema 的公开组件 → 当前可用入口提示。
#: 校验器拒绝这些名字并给出替代入口，避免“接受但覆盖不生效”的假入口。
#:
#: Phase 3 已清空：``Svg`` / ``Spin`` / ``SimpleLoading`` / ``DotLoading`` /
#: ``ModalMask`` 均补了真实 schema（``svg`` / ``spin`` / ``simple_loading`` /
#: ``dot_loading`` / ``modal_mask``），公开组件不再有「实例参数才可调」的缺口。
COMPONENT_METRICS_PENDING: Dict[str, str] = {}

#: 已废弃的组件覆盖 key → 规范 key（迁移期别名，校验与合并都按规范 key 处理）。
COMPONENT_OVERRIDE_ALIASES: Dict[str, Dict[str, str]] = {
    # 原 Element Plus 遗留键：组件从未读取（右侧让位实际读 group_right），保留别名兼容。
    "Notification": {"padding_right": "group_right"},
    # antd ``contentPadding`` 拆成竖直 / 水平两档；旧的均匀 padding 视作竖直档。
    "Modal": {"padding": "padding_v"},
    # Dropdown 旧 Container 圆角 → 共享 MenuPanel 的面板圆角（旧配置仍生效）。
    "Dropdown": {"border_radius": "panel_border_radius"},
}

# 组件名 → size → {key: 类型}（T9 覆盖校验读取；同时包含内部 schema 名与组件别名）
METRICS_SCHEMAS: Dict[str, Dict[ComponentSize, Dict[str, Type[int]]]] = {
    name: {
        size: {key: int for key in keys}
        for size in (_SMALL, _MEDIUM, _LARGE)
    }
    for name, keys in _SCHEMA_KEYS.items()
}
for _component, _schema in COMPONENT_METRICS_SCHEMA.items():
    METRICS_SCHEMAS[_component] = METRICS_SCHEMAS[_schema]


def component_metric_keys(component: str) -> Set[str]:
    """组件可覆盖的 metrics key（多 schema 组件取并集）。

    校验器使用本函数放行 ``components={component: {...}}``；消费侧按各自的
    ``_table(schema, component)`` 只应用本 schema 的 key，互不串扰。
    """
    keys: Set[str] = set()
    for schema_name in COMPONENT_METRICS_SCHEMAS.get(component, ()):
        keys.update(_SCHEMA_KEYS[schema_name])
    return keys


# 按主题 identity 缓存三档度量：ThemeScope 子树与全局主题可能在同一帧内交替
# 读取，单槽缓存会反复重建；这里按 id(theme) 分槽（值里保留 theme 引用，
# 避免 id 复用）。主题数量有限，缓存不设上限。
_metrics_cache: Dict[int, Tuple[Theme, Dict[str, _Metrics]]] = {}

# 控件水平内边距的组件特化表缓存：key = (id(control 表), 组件名)。
# 值里保留原表引用，避免 id 复用时取到别的主题的特化表。
_component_control_cache: Dict[Tuple[int, str], Tuple[_Metrics, _Metrics]] = {}


def _build(theme: Theme) -> Dict[str, _Metrics]:
    """从当前主题一次性构建全部组件的三档度量。"""
    small = _SMALL
    medium = _MEDIUM
    large = _LARGE

    control: _Metrics = {
        small: {
            "height": theme.height_small,
            "font_size": theme.font_size_sm,
            "padding_x": theme.control_padding_horizontal_sm,
            "padding_y": theme.control_padding_vertical,
            "icon_gap": 4,
            # antd Input group addon paddingInline：
            # small = controlPaddingHorizontalSM(8) - lineWidth = 7，
            # 默认 / large = paddingSM(12) - lineWidth = 11。
            "addon_pad_x": 7,
            "resize_handle_size": 12,
        },
        medium: {
            "height": theme.height_default,
            "font_size": theme.font_size_base,
            "padding_x": theme.control_padding_horizontal,
            "padding_y": theme.control_padding_vertical,
            "icon_gap": 4,
            "addon_pad_x": 11,
            "resize_handle_size": 12,
        },
        large: {
            "height": theme.height_large,
            "font_size": theme.font_size_lg,
            "padding_x": theme.control_padding_horizontal_lg,
            "padding_y": theme.control_padding_vertical,
            "icon_gap": 4,
            "addon_pad_x": 11,
            "resize_handle_size": 12,
        },
    }

    def _control_common(size: ComponentSize) -> Dict[str, int]:
        """复用 control 的通用四键，避免 control 专属 key 扩散到 Tag/Select/Picker/Cascader。"""
        metrics = control[size]
        return {key: metrics[key] for key in ("height", "font_size", "padding_x", "padding_y")}

    def _tag_row(size: ComponentSize) -> Dict[str, int]:
        """Tag 三档：字号取 ``fontSizeSM``，水平内边距取 antd ``tagPaddingHorizontal``。

        antd Tag 的 ``fontSize = token.fontSizeSM``（12）、
        ``paddingInline = tagPaddingHorizontal(8) - lineWidth``（7），与控件通用
        内边距不同，因此在 control 通用四键之上单独覆盖。
        """
        return {
            **_control_common(size),
            "font_size": theme.font_size_sm,
            "padding_x": _TAG_PADDING_X,
            "height": _TAG_HEIGHTS[size],
            "close_size": _TAG_CLOSE_SIZE,
        }

    tables: Dict[str, _Metrics] = {
        "control": control,
        "input": {
            # antd Input 三档圆角：默认 `borderRadius(6)` / `-sm borderRadiusSM(4)` /
            # `-lg borderRadiusLG(8)`（es/input/style/index.js genInputSmallStyle /
            # genInputLargeStyle）。早期三档统一 6，小/大档偏方或偏圆。
            small: {
                "border_radius": theme.border_radius_sm,
                # antd activeShadow：0 0 0 2px rgba(color, 0.1)
                "ring_spread": 2,
                "ring_alpha": 26,
                # antd allowClear = fontSizeIcon(12)
                "clear_icon_size": theme.font_size_sm,
            },
            medium: {
                "border_radius": theme.border_radius,
                "ring_spread": 2,
                "ring_alpha": 26,
                "clear_icon_size": theme.font_size_sm,
            },
            large: {
                "border_radius": theme.border_radius_lg,
                "ring_spread": 2,
                "ring_alpha": 26,
                "clear_icon_size": theme.font_size_sm,
            },
        },
        "input_number": {medium: {"stepper_width": 22, "handle_font_size": 8}},
        "text": {
            small: {"font_size": theme.font_size_sm},
            medium: {"font_size": theme.font_size_base},
            large: {"font_size": theme.font_size_lg},
        },
        "tag": {
            small: _tag_row(small),
            medium: _tag_row(medium),
            large: _tag_row(large),
        },
        "alert": {
            medium: {
                "padding_v": 8,
                "padding_h": 12,
                # antd `-with-description`：padding 20/24、icon 24、title 16
                "padding_v_with_desc": 20,
                "padding_h_with_desc": 24,
                "icon_size": theme.font_size_base,
                "icon_size_with_desc": theme.font_size_xxl,
                "title_font_size": theme.font_size_base,
                "title_font_size_with_desc": theme.font_size_lg,
                # antd Alert：borderRadius = borderRadiusLG
                "border_radius": theme.border_radius_lg,
            }
        },
        "chart": {
            medium: {
                "title_height": 22,
                "subtitle_height": 16,
                "legend_height": 20,
                "x_axis_height": 20,
                "y_label_gap": 5,
                "axis_top_margin": 5,
                "char_width": 7,
                "paint_margin": 4,
                "legend_swatch_size": 10,
                # 图例色块圆角独立于柱圆角（F-CHART-…：bar_radius=0 时图例不应变方）
                "legend_swatch_radius": theme.border_radius_xs,
                "legend_gap": 6,
                "legend_item_gap": 16,
                "legend_padding_y": 4,
                "title_padding_y": 4,
                "subtitle_padding_y": 4,
                "x_label_gap": 5,
                # 圆角默认跟随 Alias（自定义 border_radius 时同步）；作为「表面」用 lg=8
                "background_radius": theme.border_radius_lg,
                "bar_radius": theme.border_radius_xs,
                # Phase 2 ComponentToken：字号 / 字重 / 网格与轴描边（Alias 派生）
                "title_font_size": theme.font_size_base,
                "subtitle_font_size": theme.font_size_sm,
                "axis_font_size": theme.font_size_sm,
                "legend_font_size": theme.font_size_sm,
                "axis_font_weight": theme.font_weight_normal,
                "legend_font_weight": theme.font_weight_normal,
                "label_font_weight": theme.font_weight_strong,
                "title_font_weight": theme.font_weight_strong,
                "subtitle_font_weight": theme.font_weight_normal,
                "grid_width": theme.line_width,
                "axis_width": theme.line_width,
            }
        },
        "card": {
            medium: {
                # antd Card：bodyPadding / headerPadding = paddingLG(24)；
                # actions 区 li 外边距 paddingSM(12) 上下
                "padding": theme.spacing_lg,
                "header_padding": theme.spacing_lg,
                "header_gap": 4,
                "content_gap": 8,
                "actions_gap": 16,
                "actions_padding": theme.spacing_sm,
                "loading_size": 24,
                # 内容驱动测量时的回退首选尺寸（原 ``get_preferred_size`` 字面量 300×200，
                # 4px 网格；显式 ``preferred_width`` / ``preferred_height`` 仍优先）
                "preferred_width": 300,
                "preferred_height": 200,
                # Phase 1 ComponentToken：标题 / 副标题字号、表面圆角与描边（Alias 派生）
                "header_font_size": theme.font_size_lg,
                # antd `headerHeight = fontSizeLG × lineHeightLG + padding × 2`：
                # 垂直内边距是 seed `padding`(16)，不是横向 `headerPadding`(24)。
                "header_vertical_pad": theme.spacing_md,
                "subtitle_font_size": theme.font_size_sm,
                "border_radius": theme.border_radius_lg,
                "border_width": 1,
            }
        },
        # Divider：默认值全部由主题 Alias 派生（非 compact 基线零变化）；
        # ``title_padding`` 为非 plain 标题的 1em 留白，plain 仍按标题字号取 1em。
        "divider": {
            medium: {
                "margin_vertical": theme.spacing_lg,
                "margin_vertical_with_title": theme.spacing_md,
                "margin_vertical_small": theme.spacing_xs,
                "margin_vertical_medium": theme.spacing_md,
                "margin_horizontal": theme.spacing_xs,
                "title_padding": theme.font_size_lg,
                "line_width": theme.line_width,
                "dash_on": _DIVIDER_DASH_ON,
                "dash_off": _DIVIDER_DASH_OFF,
                # Phase 3 ComponentToken：plain 档单独成 key（默认值 = 迁移前字面选择）
                "title_font_size": theme.font_size_lg,
                "plain_title_font_size": theme.font_size_base,
                # antd：-with-text 标题 fontWeight 500（非 600）
                "title_font_weight": theme.font_weight_medium,
                "plain_title_font_weight": theme.font_weight_normal,
            }
        },
        "timeline": {
            medium: {
                "dot_radius": 6,
                "left_margin": 20,
                "content_gap": 12,
                "item_gap": 8,
                "line_width": theme.line_width_bold,
                "row_gap": 4,
                "min_height": 50,
                # Phase 2 ComponentToken：字号 / 字重 / 节点纵向偏移（Alias 派生）
                "title_font_size": theme.font_size_base,
                # antd Timeline 正文继承 fontSize(14)
                "content_font_size": theme.font_size_base,
                "time_font_size": theme.font_size_sm,
                "title_weight": theme.font_weight_strong,
                "content_weight": theme.font_weight_normal,
                "time_weight": theme.font_weight_normal,
                "dot_offset_y": 2,
            }
        },
        "steps": {
            medium: {
                "step_height": 80,
                # 圆点直径 32（antd Steps iconSize；迁前 28 偏小，F-NAV-20）
                "circle_radius": 16,
                "step_width": 160,
                "preferred_height": 60,
                "circle_gap": 4,
                "title_gap": 4,
                "desc_gap": 2,
                "line_gap": 4,
                "vertical_text_gap": 8,
                "vertical_width": 200,
                "check_size": 4,
                # 数字最小占位宽（两位数按实测文本宽度取 max，避免裁剪，F-NAV-20）
                "number_size": 8,
                # 图标槽宽（原 render 字面量 20；值不变，F-NAV-20）
                "icon_slot": 20,
                # Phase 2 ComponentToken：字号 / 字重 / 线宽（antd es/steps/style/index.js）
                "title_font_size": theme.font_size_lg,
                "desc_font_size": theme.font_size_base,
                # antd `iconFontSize: fontSize`（14）
                "number_font_size": theme.font_size_base,
                # antd Steps 标题无 fontWeight 声明（继承 400）；只有 subtitle 显式 400
                "title_weight": theme.font_weight_normal,
                "number_weight": theme.font_weight_strong,
                "desc_weight": theme.font_weight_normal,
                # antd `rail-size: lineWidth`（1px），不是 lineWidthBold
                "line_width": theme.line_width,
                "check_line_width": theme.line_width_bold,
            }
        },
        "select": {
            small: {
                **_control_common(small),
                "padding_x": _COMPONENT_CONTROL_PADDING_X["Select"][small],
                "item_height": _OPTION_HEIGHT[small],
                # antd ``optionPadding: "... controlPaddingHorizontal(12)px"``
                "option_padding_x": 12,
                "group_indent": 12,
                "chip_padding_x": 6,
                "chip_gap": 4,
                "chip_close_gap": 2,
                # antd ``multipleItemHeightSM = min(CH_SM - 2*paddingXXS, CH_SM - 2*lineWidth)``
                "chip_height": 16,
                "clear_slot": 18,
                # antd clear 图标 = ``fontSizeIcon``（12）、色 = ``colorTextQuaternary``
                "clear_icon_size": 12,
                "icon_gap": 6,
                "empty_padding": 10,
                # antd ``.ant-select-dropdown { padding: paddingXXS }``
                "panel_padding": 4,
                # antd ``.ant-select-item { borderRadius: borderRadiusSM }``
                "option_border_radius": theme.border_radius_sm,
            },
            medium: {
                **_control_common(medium),
                "padding_x": _COMPONENT_CONTROL_PADDING_X["Select"][medium],
                "item_height": _OPTION_HEIGHT[medium],
                "option_padding_x": 12,
                "group_indent": 12,
                "chip_padding_x": 6,
                "chip_gap": 4,
                "chip_close_gap": 2,
                "chip_height": 24,
                "clear_slot": 18,
                "clear_icon_size": 12,
                "icon_gap": 6,
                "empty_padding": 10,
                "panel_padding": 4,
                "option_border_radius": theme.border_radius_sm,
            },
            large: {
                **_control_common(large),
                "padding_x": _COMPONENT_CONTROL_PADDING_X["Select"][large],
                "item_height": _OPTION_HEIGHT[large],
                "option_padding_x": 12,
                "group_indent": 12,
                "chip_padding_x": 6,
                "chip_gap": 4,
                "chip_close_gap": 2,
                # antd ``multipleItemHeightLG = min(CH_LG - 2*paddingXXS, CH_LG - 2*lineWidth)``
                "chip_height": 32,
                "clear_slot": 18,
                "clear_icon_size": 12,
                "icon_gap": 6,
                "empty_padding": 10,
                "panel_padding": 4,
                "option_border_radius": theme.border_radius_sm,
            },
        },
        "picker": {
            small: {
                **_control_common(small),
                "font_size": theme.font_size_base,
                "padding_x": 7,
                "border_radius": theme.border_radius_sm,
                "preset_gap": 2,
                "preset_width": 96,
                "icon_size": 14,
                "sep_width": 14,
                "clear_slot": 18,
                "footer_link_pad_x": 4,
                "footer_padding_h": 8,
                "panel_padding": 8,
                "panel_gap": 8,
            },
            medium: {
                **_control_common(medium),
                "font_size": theme.font_size_base,
                "padding_x": 11,
                "border_radius": theme.border_radius,
                "preset_gap": 2,
                "preset_width": 96,
                "icon_size": 14,
                "sep_width": 14,
                "clear_slot": 18,
                "footer_link_pad_x": 4,
                "footer_padding_h": 8,
                "panel_padding": 8,
                "panel_gap": 8,
            },
            large: {
                **_control_common(large),
                "font_size": theme.font_size_lg,
                # antd Picker -lg paddingInline = paddingContentHorizontal(16) - lineWidth = 15
                "padding_x": 15,
                "border_radius": theme.border_radius_lg,
                "preset_gap": 2,
                "preset_width": 96,
                "icon_size": 14,
                "sep_width": 14,
                "clear_slot": 18,
                "footer_link_pad_x": 4,
                "footer_padding_h": 8,
                "panel_padding": 8,
                "panel_gap": 8,
            },
        },
        "date_panel": {
            medium: {
                **_DATE_PANEL,
                "title_gap": 4,
                "title_padding_x": 4,
                "nav_gap": 8,
            }
        },
        "time_panel": {
            medium: {
                **_TIME_PANEL,
                "font_size": theme.font_size_base,
                "cell_radius": theme.border_radius_sm,
            }
        },
        "checkbox": {
            small: {
                "box_size": _CHECKBOX_SIZE[small],
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            medium: {
                "box_size": _CHECKBOX_SIZE[medium],
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            large: {
                "box_size": _CHECKBOX_SIZE[large],
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
        },
        "radio": {
            small: {
                "dot_size": _RADIO_SIZE[small],
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            medium: {
                "dot_size": _RADIO_SIZE[medium],
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            large: {
                "dot_size": _RADIO_SIZE[large],
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
        },
        "switch": {
            small: {
                **_SWITCH_SIZE[small],
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
            },
            medium: {
                **_SWITCH_SIZE[medium],
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
            },
            large: {
                **_SWITCH_SIZE[large],
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
            },
        },
        "slider": {
            # antd 6.7.2 Slider：railSize 固定 4（不随 size 档变化）、
            # handleSize = controlHeightLG/4 = 10 / handleSizeHover = controlHeightSM/2 = 12、
            # dotSize = 8、mark 字号 = fontSize(14)
            small: {
                "thumb_size": theme.height_large // 4,
                "thumb_size_hover": theme.height_small // 2,
                "track_height": _SLIDER_RAIL_SIZE,
                "dot_size": _SLIDER_DOT_SIZE,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "font_size": theme.font_size_base,
            },
            medium: {
                "thumb_size": theme.height_large // 4,
                "thumb_size_hover": theme.height_small // 2,
                "track_height": _SLIDER_RAIL_SIZE,
                "dot_size": _SLIDER_DOT_SIZE,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "font_size": theme.font_size_base,
            },
            large: {
                "thumb_size": theme.height_large // 4,
                "thumb_size_hover": theme.height_small // 2,
                "track_height": _SLIDER_RAIL_SIZE,
                "dot_size": _SLIDER_DOT_SIZE,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "font_size": theme.font_size_base,
            },
        },
        "rate": {
            small: {
                "star_size": _RATE_SIZE[small]["star"],
                "gap": _RATE_SIZE[small]["gap"],
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            medium: {
                "star_size": _RATE_SIZE[medium]["star"],
                "gap": _RATE_SIZE[medium]["gap"],
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            large: {
                "star_size": _RATE_SIZE[large]["star"],
                "gap": _RATE_SIZE[large]["gap"],
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
        },
        "progress": {
            small: {
                "bar_height": _PROGRESS_SIZE[small]["bar"],
                "circle_size": _PROGRESS_SIZE[small]["circle"],
                "info_gap": theme.spacing_xs,
                "info_pad": 4,
            },
            medium: {
                "bar_height": _PROGRESS_SIZE[medium]["bar"],
                "circle_size": _PROGRESS_SIZE[medium]["circle"],
                "info_gap": theme.spacing_xs,
                "info_pad": 4,
            },
            large: {
                "bar_height": _PROGRESS_SIZE[large]["bar"],
                "circle_size": _PROGRESS_SIZE[large]["circle"],
                "info_gap": theme.spacing_xs,
                "info_pad": 4,
            },
        },
        # antd 6.7.2 Avatar：方形圆角按档位（md=borderRadius 6 / sm=borderRadiusSM 4 /
        # lg=borderRadiusLG 8）；textFontSize 三档均为 fontSize(14)
        "avatar": {
            small: {
                "size": _AVATAR_SIZE[small],
                "border_radius": theme.border_radius_sm,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
            },
            medium: {
                "size": _AVATAR_SIZE[medium],
                "border_radius": theme.border_radius,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
            },
            large: {
                "size": _AVATAR_SIZE[large],
                "border_radius": theme.border_radius_lg,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
            },
        },
        "pagination": {
            small: {
                "btn_size": _PAGINATION_SIZE[small],
                # 低于 antd 最小正文 12（F-NAV-23）：small 档与 medium 同用 font_size_sm
                "font_size": theme.font_size_sm,
                # antd itemSpacing：small = marginXXS / 默认 = marginXS / large = marginSM
                "gap": theme.spacing_xxs,
                "simple_label_pad": 8,
                "total_gap": 16,
                "jump_gap": 6,
                "extra_gap": 4,
                "arrow_size": 12,
                "size_select_width": 92,
                "jump_input_width": 48,
            },
            medium: {
                "btn_size": _PAGINATION_SIZE[medium],
                # antd：正文 font_size_base(14)
                "font_size": theme.font_size_base,
                "gap": theme.spacing_xs,
                "simple_label_pad": 8,
                "total_gap": 16,
                "jump_gap": 6,
                "extra_gap": 4,
                "arrow_size": 12,
                "size_select_width": 92,
                # antd quickJumperInputWidth = controlHeightLG × 1.25 = 50
                "jump_input_width": 50,
            },
            large: {
                "btn_size": _PAGINATION_SIZE[large],
                "font_size": theme.font_size_base,
                "gap": theme.spacing_sm,
                "simple_label_pad": 8,
                "total_gap": 16,
                "jump_gap": 6,
                "extra_gap": 4,
                "arrow_size": 12,
                "size_select_width": 92,
                "jump_input_width": 50,
            },
        },
        "tabs": {
            small: {
                "tab_height": _TABS_HEIGHT[small],
                "indicator_height": _TABS_INDICATOR_HEIGHT,
                # antd `titleFontSizeSM = fontSize`（14），小档不下探到 12
                "font_size": theme.font_size_base,
                **_TABS_SPACING,
                "icon_gap": 6,
                "extra_gap": 8,
                "add_button_width": 40,
                "min_tab_width": 40,
                # antd `horizontalMargin: 0 0 margin(16)px 0`：line 型 nav 与内容的下边距
                "horizontal_margin": theme.spacing_md,
                # antd `verticalItemPadding: paddingXS(8)px paddingLG(24)px`
                "vertical_pad_y": theme.spacing_xs,
                "vertical_pad_x": theme.spacing_lg,
                # antd `verticalItemMargin: margin(16)px 0 0 0`
                "vertical_gap": theme.spacing_md,
            },
            medium: {
                "tab_height": _TABS_HEIGHT[medium],
                "indicator_height": _TABS_INDICATOR_HEIGHT,
                "font_size": theme.font_size_base,
                **_TABS_SPACING,
                "icon_gap": 6,
                "extra_gap": 8,
                "add_button_width": 40,
                "min_tab_width": 40,
                "horizontal_margin": theme.spacing_md,
                "vertical_pad_y": theme.spacing_xs,
                "vertical_pad_x": theme.spacing_lg,
                "vertical_gap": theme.spacing_md,
            },
            large: {
                "tab_height": _TABS_HEIGHT[large],
                "indicator_height": _TABS_INDICATOR_HEIGHT,
                "font_size": theme.font_size_lg,
                **_TABS_SPACING,
                "icon_gap": 6,
                "extra_gap": 8,
                "add_button_width": 40,
                "min_tab_width": 40,
                "horizontal_margin": theme.spacing_md,
                "vertical_pad_y": theme.spacing_xs,
                "vertical_pad_x": theme.spacing_lg,
                "vertical_gap": theme.spacing_md,
            },
        },
        "menu": {
            medium: {
                "item_height": _MENU_ITEM_HEIGHT,
                # antd `itemPaddingInline: padding` = 16（es/menu/style/index.js:436）；
                # 早期 12 让文字整体左移 4px。
                "item_pad_x": theme.spacing_md,
                "bar_pad_x": 8,
                "bar_gap": 4,
                "icon_gap": 6,
                # 图标槽宽默认 = 字号 + 4（迁移前字面量，随 font_size_base / compact 派生）
                "icon_slot": theme.font_size_base + 4,
                "shortcut_gap": 16,
                # antd `itemMarginInline: marginXXS` = 4（hover 背景左右内缩）；
                # `itemMarginBlock` 同值：弹层行上下留白 / 相邻行间距（四边等距）
                "hover_inset": 4,
                "item_margin_y": 4,
                # antd `inlineIndent`（默认 24）：inline 子项每级 `paddingLeft` 递增
                # （rc-menu useDirectionStyle）；首级内容起点仍由 base_indent 承担
                "indent": 24,
                "base_indent": 20,
                "bar_item_min_width": 40,
                # antd `dropdownWidth: 160`（es/menu/style/index.js:377）
                "popup_min_width": 160,
                # 弹层宽度上限：超过后长标签以省略号截断（桌面菜单惯例；
                # antd 弹层随内容加宽，此处收口避免超长标签把面板拉得过宽）
                "popup_max_width": 360,
                # antd `menuArrowSize = fontSize / 7 × 5` = 10（menu.js: `calc(fontSize).div(7).mul(5)`）
                "arrow_size": round(theme.font_size_base * 5 / 7),
                # antd `-item-divider { marginBlock: lineWidth }` ⇒ 1px 线 + 上下各 1px = 3
                "divider_height": theme.line_width * 3,
                # antd `collapsedWidth = controlHeightLG × 2` = 80（menu.js:433）；
                # 收起后图标居中 = (collapsed_width - arrow/gap 预留) / 2
                "collapsed_width": theme.height_large * 2,
                # antd `horizontalLineHeight = controlHeightLG × 1.15` = 46（menu.js:437）
                "horizontal_height": round(theme.height_large * 1.15),
            }
        },
        "context_menu": {
            medium: {
                "item_height": _CONTEXT_MENU_ITEM_HEIGHT,
                "padding_x": _CONTEXT_MENU_PADDING_X,
                "min_width": _CONTEXT_MENU_MIN_WIDTH,
                "icon_slot_extra": 4,
                "icon_gap": 6,
                "label_trailing": 8,
                "shortcut_gap": 16,
            }
        },
        # antd Dropdown（es/dropdown/style/index.js）：菜单 ul padding = paddingXXS(4)、
        # 行高 controlHeight(32，由 paddingBlock 5 + lineHeight 22 推出)、行间 margin 0、
        # item 水平 padding = controlPaddingHorizontal(12)、图标槽 minWidth fontSize(14)
        # + marginInlineEnd marginXS(8)、分割线 1px + 上下 marginXXS(4) = 9。
        "dropdown": {
            medium: {
                "item_height": theme.height_default,
                "item_pad_x": theme.control_padding_horizontal,
                "panel_pad_y": theme.spacing_xxs,
                "item_margin_y": 0,
                "hover_inset": theme.spacing_xxs,
                "icon_gap": theme.spacing_xs,
                "icon_slot": theme.font_size_base,
                "shortcut_gap": theme.spacing_md,
                # antd dropdownWidth(160)；弹层上限沿用 Menu 的 360 收口
                "popup_min_width": 160,
                "popup_max_width": 360,
                # antd Dropdown 子菜单展开图标 fontSize = fontSizeIcon = fontSizeSM(12)
                "arrow_size": theme.font_size_sm,
                "divider_height": theme.line_width + 2 * theme.spacing_xxs,
            }
        },
        # Breadcrumb：行高走 line_height_sm 令牌（原 ``font_size_base + 4`` 字面量 18，
        # F-NAV-22）；分隔符左右留白对齐 antd ``margin: 0 8px``
        "breadcrumb": {
            medium: {
                "line_height": theme.line_height_sm,
                "separator_margin_x": 8,
                "font_size": theme.font_size_base,
                "border_radius": theme.border_radius_sm,
            }
        },
        "tree": {
            medium: {
                "indent": _TREE_INDENT,
                "search_pad_y": 4,
                "search_height": 36,
                # antd：switcher / checkbox 的 marginInlineEnd =
                # (switcherSize(24) - controlInteractiveSize(16)) / 2 = 4
                "text_gap": 4,
                "checkbox_gap": 4,
                # antd：勾选框尺寸 = controlInteractiveSize = controlHeight/2 = 16
                "checkbox_size": theme.height_default // 2,
                # antd：switcher 字形 fontSize = 10
                "arrow_size": theme.font_size_base - theme.spacing_xxs,
            }
        },
        "scrollbar": {medium: {"size": 8, "min_thumb_size": 20}},
        "loading": {medium: {"spinner_size": 24, "gap": 8}},
        # Phase 3：独立加载指示器默认尺寸与 ``_LoadingBase.effective_size`` 一致
        # （``height_small``，不是 LoadingService 的 ``spinner_size``）；图形 / 遮罩
        # 组件没有尺寸 token，空 schema 只为让组件名进入统一覆盖入口。
        "spin": {medium: {"size": theme.height_small}},
        "simple_loading": {medium: {"size": theme.height_small}},
        "dot_loading": {medium: {"size": theme.height_small}},
        "svg": {medium: {}},
        "modal_mask": {medium: {}},
        # 浮层基座（AnchoredPanel）：锚定放置间距走 4px 网格 spacing token（原构造器
        # 字面量 gap/margin=4.0）；hidden_pose 隐藏态几何 = 缩放 80% + 下移 8px
        #（原 anchored_panel 类属性字面量，默认视觉不变；compact 不参与收缩）。
        "overlay": {
            medium: {
                "gap": theme.spacing_xxs,
                "margin": theme.spacing_xxs,
                "hidden_scale_ratio": 80,
                "hidden_offset_y": 8,
            }
        },
        "carousel": {
            medium: {
                # antd：箭头 16；指示条 16×3 / 激活 24×3，gap 4，offset 12
                "arrow_size": 16,
                "dot_size_active": 24,
                "dot_size_inactive": 16,
                "dot_height": 3,
                "dot_gap": 4,
                "indicator_offset": 12,
            }
        },
        # 布局网格间距：4px 网格默认 12（compact 由 _apply_compact_tables 收缩）
        "grid_view": {medium: {"spacing": 12, "run_spacing": 12}},
        "empty": {
            medium: {
                # antd emptyImgHeight = controlHeightLG(40) × 2.5 = 100；
                # 描述字号 = fontSize(14)，颜色 colorTextDescription(text_tertiary)；
                # 外层仅 marginInline = marginXS(8)，无四边大内边距。
                "icon_size": 100,
                "padding": theme.spacing_xs,
                "gap": theme.spacing_xs,
                "description_font_size": theme.font_size_base,
                "details_font_size": theme.font_size_sm,
                "border_width": theme.line_width,
                "graphic_radius": theme.border_radius_sm,
                "description_weight": theme.font_weight_normal,
                "details_weight": theme.font_weight_normal,
            }
        },
        # 图标默认尺寸：未显式 size 时按主题基准字号派生（默认 14 + 2 = 16，compact 12 + 2 = 14）
        "icon": {medium: {"size": theme.font_size_base + 2, "border_radius": theme.border_radius_sm}},
        "upload": {
            medium: {
                "drop_height": 84,
                "row_height": 28,
                "pad": 8,
                "row_padding_x": 8,
                "row_padding_y": 5,
                "status_width": 70,
                "bar_width": 40,
                "bar_height": 4,
                "remove_size": 16,
                "row_gap": 2,
            }
        },
        # Console：4px 网格水平内边距（原 6 → 8）；行高取 line_height_sm（日志行高 20），
        # 行距是行框内留白（行高节拍 = line_height，见 Console._effective_line_height）
        "console": {
            medium: {
                "padding_x": 8,
                "padding_y": 4,
                "line_spacing": 2,
                "scrollbar_gap": 2,
                "line_height": theme.line_height_sm,
            }
        },
        "button": {
            # antd ``es/button/style/index.js``：
            # - ``iconGap: marginXS(8)``（prepareComponentToken）；
            # - 圆角按档位：默认 ``borderRadius(6)`` / ``-sm borderRadiusSM(4)`` /
            #   ``-lg borderRadiusLG(8)``；
            # - ``contentFontSizeSM = contentFontSizeSM ?? fontSize``（antd 默认
            #   未覆盖 contentFontSizeSM，即小档字号继承 14 而非 fontSizeSM 12）。
            small: {
                "icon_gap": theme.spacing_xs,
                "loading_gap": 6,
                "loading_icon_size": 12,
                "border_radius": theme.border_radius_sm,
            },
            medium: {
                "icon_gap": theme.spacing_xs,
                "loading_gap": 6,
                "loading_icon_size": 12,
                "border_radius": theme.border_radius,
            },
            large: {
                "icon_gap": theme.spacing_xs,
                "loading_gap": 6,
                "loading_icon_size": 12,
                "border_radius": theme.border_radius_lg,
            },
        },
        "collapse": {
            medium: {
                "extra_gap": 8,
                "arrow_size": 12,
                # antd：展开图标前置（左），与标题间距 = marginSM(12)
                "arrow_gap": theme.spacing_sm,
                "text_pad_x": theme.spacing_md,
                # Phase 3 ComponentToken：表头几何 / 字号 / 字重 / 描边 / 圆角
                # antd：header padding = paddingSM(12) padding(16) ⇒ 高度 12+22+12 = 46
                "header_height": theme.line_height_base + theme.spacing_sm * 2,
                "header_font_size": theme.font_size_base,
                # antd：表头字重继承（400），无 600
                "header_font_weight": theme.font_weight_normal,
                # antd：borderRadius = borderRadiusLG(8)
                "border_radius": theme.border_radius_lg,
                "border_width": theme.line_width,
                # antd：contentPadding = "16px 16px"
                "content_padding": theme.spacing_md,
            }
        },
        "badge": {
            medium: {
                # count 角标最小高度（默认 = 小字号 + 内边距，保持 2px 网格）
                "count_size": theme.font_size_sm + theme.spacing_xxs,
                "dot_size": _BADGE_DOT_SIZE,
                # 角标中心相对右上角的偏移基准（实际 inset = offset // 2）
                "offset": theme.spacing_xxs,
                # status 短文案宽度估算比例（百分比；无渲染上下文时的降级口径，
                # 与 ``core.text_utils.estimate_text_width`` 的 CJK 全角规则叠加）
                "text_width_ratio": 70,
                # Phase 3 ComponentToken：字号 / 字重 / 内边距
                "font_size": theme.font_size_sm,
                # antd Badge textFontWeight = 'normal'（400），不是 strong
                "font_weight": theme.font_weight_normal,
                "padding": theme.spacing_xxs,
            }
        },
        "transfer": {
            medium: {
                # antd Transfer：headerHeight = controlHeightLG(40)、itemHeight = controlHeight(32)
                "header_height": theme.height_large,
                "item_height": theme.height_default,
                "list_width": _TRANSFER_LIST_WIDTH,
                "list_height": _TRANSFER_LIST_HEIGHT,
                "header_padding_x": theme.spacing_sm,
                "check_padding_x": 10,
                "label_offset_x": 30,
                "scrollbar_margin": 2,
                "gap_width": 44,
                "scrollbar_width": 6,
                "check_size": 14,
                "button_size": 28,
            }
        },
        "modal": {
            medium: {
                "width": _MODAL_WIDTH,
                # antd ``contentPadding = paddingMD(20) / paddingContentHorizontalLG(24)``
                "padding_v": 20,
                "padding_h": 24,
                # antd `headerMarginBottom: marginXS(8)` / `footerMarginTop: marginSM(12)`
                "header_gap": 8,
                "title_icon_gap": 12,
                "content_gap": 12,
                "footer_gap": 8,
                # antd `modalCloseBtnSize: controlHeight(32)`，内部图标字号 `fontSizeLG(16)`
                "close_size": 16,
                "close_box_size": theme.height_default,
            }
        },
        "drawer": {
            medium: {
                "width": _DRAWER_WIDTH,
                "large_width": _DRAWER_LARGE_WIDTH,
                # antd drawer body `padding: paddingLG(24)`，四边一致
                "padding_h": 24,
                "padding_v": 24,
                # antd footer `padding: paddingXS(8) padding(16)`
                "footer_padding_v": 8,
                "footer_padding_h": 16,
                # antd header = padding(16) + lineHeightLG(24) + padding(16) = 56
                "header_height": 56,
                # antd close = fontSizeLG(16) + paddingXS(8) = 24 盒
                "close_size": 24,
                "close_gap": 8,
            }
        },
        "floating_window": {
            medium: {
                "width": 480,
                "height": 320,
                "min_width": 240,
                "min_height": 160,
                "header_height": 44,
                "padding_x": theme.spacing_md,
                "padding_y": theme.spacing_sm,
                "footer_padding_x": theme.spacing_md,
                "footer_padding_y": theme.spacing_xs,
                "header_gap": theme.spacing_xs,
                "footer_gap": theme.spacing_xs,
                # 与 Modal 同档：16px 图标 + controlHeight 命中/悬停盒。
                "close_size": 16,
                "close_box_size": theme.height_default,
                "close_gap": theme.spacing_xs,
                "margin": theme.spacing_xs,
                "frame_margin": theme.spacing_xs,
                "resize_handle": 8,
                "title_font_size": theme.font_size_lg,
                "title_weight": theme.font_weight_strong,
                "border_radius": theme.border_radius_lg,
                "border_width": theme.line_width,
            }
        },
        "perf_overlay": {
            medium: {
                "width": 232,
                "padding": 12,
                "header_height": 18,
                "fps_row_height": 30,
                "chart_height": 42,
                "row_height": 16,
                "row_gap": 2,
                "content_gap": 6,
                "close_size": 12,
                "corner_margin": 8,
                "chart_bar_gap": 1,
            }
        },
        "notification": {
            medium: {
                "width": _NOTIFICATION_WIDTH,
                # antd `notificationPadding: paddingMD(20) paddingContentHorizontalLG(24)`
                # （es/notification/style/index.js prepareNotificationToken）。
                # 20 是 antd 的 paddingMD，本仓 4px 间距阶梯无该档；组件内边距按
                # GUIDE_design §2.3 属「例外」，直接取 antd ComponentToken 值。
                "padding_top": 20,
                "padding_bottom": 20,
                "padding_left": theme.spacing_lg,
                "icon_size": 24,
                # antd `notificationCloseButtonSize = controlHeightLG × 0.55` = 22
                "close_size": round(theme.height_large * 0.55),
                "group_left": 12,
                "group_right": 24,
                "desc_gap": 8,
                # antd close：top = padding 20，insetInlineEnd = padding 24
                "close_inset": 24,
            }
        },
        "message": {medium: {"top": _MESSAGE_TOP}},
        "tooltip": {
            medium: {
                **_TOOLTIP_PADDING,
                # antd：minWidth = borderRadius×2 + sizePopupArrow(16) = 6×2+16 = 28；
                # minHeight = controlHeight(32)；maxWidth = 250；字号继承 fontSize(14)
                "min_width": 28,
                "min_height": theme.height_default,
                "max_width": 250,
                # antd `sizePopupArrow = 16`（roundedArrow.js）：半宽 = 8
                "arrow_size": 8,
                "font_size": theme.font_size_base,
                "border_radius": theme.border_radius,
                "font_weight": theme.font_weight_normal,
            }
        },
        "popover": {
            medium: {
                **_POPOVER_PADDING,
                # 0 = 内容驱动（max-content），可通过组件覆盖 / 实例 width 固定宽度
                "width": 0,
                "title_gap": 8,
                # antd 默认无分隔线（titleBorderBottom = none）；保留 key 作为可选额外间距
                "divider_gap": 0,
                "line_spacing": 4,
                # Phase 3 ComponentToken：箭头 / 字号 / 字重 / 圆角
                # antd `sizePopupArrow = 16` → 半宽 8（Popover 与 Tooltip 同源）
                "arrow_size": 8,
                # antd Popover title 继承 fontSize(14)
                "title_font_size": theme.font_size_base,
                "content_font_size": theme.font_size_base,
                "title_weight": theme.font_weight_strong,
                "content_weight": theme.font_weight_normal,
                "border_radius": theme.border_radius_lg,
            }
        },
        "splitter": {
            medium: {**_SPLITTER_METRICS, "border_radius": theme.border_radius_sm}
        },
        "skeleton": {
            medium: {
                # antd 6.7.2 Skeleton `prepareComponentToken`（es/skeleton/style/index.js）：
                # titleHeight = controlHeight/2 = 16、paragraphLiHeight = controlHeight/2 = 16；
                # 段落行间 `marginBlockStart: controlHeightXS` = 16；
                # 标题 → 段落 `marginBlockStart: controlHeightSM` = 24；
                # 默认 avatar size='large' = controlHeightLG = 40；blockRadius = borderRadiusSM
                "title_height": theme.height_default // 2,
                "row_height": theme.height_default // 2,
                "row_gap": theme.height_default // 2,
                "title_gap": theme.height_small,
                # antd paragraphMarginTop = marginLG + marginXXS = 28（有头像）
                "avatar_title_gap": theme.spacing_lg + theme.spacing_xxs,
                "avatar_size": theme.height_large,
                "block_radius": theme.border_radius_sm,
            }
        },
        "statistic": {
            medium: {
                # antd Statistic：titleFontSize = fontSize(14)，值 fontSizeHeading3(24)
                "title_font_size": theme.font_size_base,
                "value_font_size": theme.font_size_xxl,
                "gap": theme.spacing_xxs,
            }
        },
        "result": {
            medium: {
                # antd Result icon = fontSizeHeading3(24) × 3 = 72
                "icon_size": 72,
                "padding_v": 48,
                "padding_h": 32,
                "title_font_size": theme.font_size_xxl,
                "sub_title_font_size": theme.font_size_base,
                # title→subtitle / button spacing
                "gap": 8,
                "extra_gap": 8,
                # antd 图标→标题 marginTop 24、extra marginTop 24
                "icon_title_gap": 24,
                "extra_margin": 24,
                "content_gap": 24,
                # antd result-content padding: 24px 40px
                "content_padding_v": 24,
                "content_padding_h": 40,
            }
        },
        "segmented": {
            small: {
                "height": 24,
                "padding": 2,
                "item_padding_x": 8,
                "item_gap": 4,
                "track_border_radius": theme.border_radius_sm,
                "item_border_radius": theme.border_radius_xs,
                "border_width": theme.line_width,
            },
            medium: {
                "height": theme.height_default,
                "padding": 2,
                "item_padding_x": 11,
                "item_gap": 4,
                "track_border_radius": theme.border_radius,
                "item_border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            large: {
                "height": 40,
                "padding": 2,
                "item_padding_x": 14,
                "item_gap": 4,
                "track_border_radius": theme.border_radius_lg,
                "item_border_radius": theme.border_radius,
                "border_width": theme.line_width,
            },
        },
        "popconfirm": {
            medium: {
                "padding_v": 12,
                "padding_h": 16,
                "min_width": 180,
                "max_width": 320,
                "button_gap": 8,
                "arrow_size": 6,
                "icon_gap": 8,
                "desc_gap": 4,
                # antd Popconfirm 默认 icon = ExclamationCircleFilled（fontSize 14）
                "icon_size": theme.font_size_base,
            }
        },
        "tree_select": {
            medium: {
                "max_height": 320,
                # antd tree-select dropdown 垂直 paddingXS(8) / 水平 paddingXXS(4)
                "panel_padding_v": 8,
                "panel_padding_h": 4,
                "min_width": 200,
                "icon_gap": 4,
                "tag_gap": 4,
                "icon_size": 12,
                "trigger_width": 220,
            }
        },
        "table": {
            small: {
                "tree_indent": 16,
                "expand_icon_size": 12,
                "expand_column_padding": 4,
                # antd Table ``cellPaddingInline = 16``（三档行高只改密度，不改水平内边距）
                "cell_padding_x": 16,
                "ellipsis_reserve": 32,
                "header_padding_x": 16,
                "summary_padding_x": 16,
                "auto_wrap_extra": 8,
                # TODO(antd 对齐): antd 行高 = 2 × cellPaddingBlock + lineHeight（54/46/38），
                # 但 Table 行高与 ListView 行视觉共用同一 row_height，改动会级联到
                # 虚拟滚动全部命中 / 行索引 / 摘要高度。待独立的「行密度」批次处理。
                "row_height": 32,
                "header_height": 36,
                "selection_column_width": theme.height_default,
                "expand_arrow_gap": 8,
                "bar_radius": 100,
                "data_bar_padding": 4,
                # 色阶单元格半透明底 alpha（0-255；原 render 字面量 80）
                "color_scale_alpha": 80,
                "icon_gap": 8,
                "icon_slot": 24,
                "tooltip_slack": 16,
                "progress_bar_height": 16,
                "expand_caret_width": 14,
                "expand_caret_half_height": 3,
                "expand_caret_top_offset": 2,
                "sort_indicator_size": 16,
                "sort_indicator_gap": 4,
                "sort_indicator_arrow_size": 3,
                "sort_indicator_up_ratio": 30,
                "sort_indicator_down_ratio": 70,
                "sort_indicator_number_gap": 2,
            },
            medium: {
                "tree_indent": 16,
                "expand_icon_size": 12,
                "expand_column_padding": 4,
                # antd Table ``cellPaddingInline = 16``（三档行高只改密度，不改水平内边距）
                "cell_padding_x": 16,
                "ellipsis_reserve": 32,
                "header_padding_x": 16,
                "summary_padding_x": 16,
                "auto_wrap_extra": 8,
                # TODO(antd 对齐): MD 档 antd 行高 46（12×2+22），与 ListView 共用故暂缓
                "row_height": 40,
                "header_height": 44,
                "selection_column_width": theme.height_default,
                "expand_arrow_gap": 8,
                "bar_radius": 100,
                "data_bar_padding": 4,
                # 色阶单元格半透明底 alpha（0-255；原 render 字面量 80）
                "color_scale_alpha": 80,
                "icon_gap": 8,
                "icon_slot": 24,
                "tooltip_slack": 16,
                "progress_bar_height": 16,
                "expand_caret_width": 14,
                "expand_caret_half_height": 3,
                "expand_caret_top_offset": 2,
                "sort_indicator_size": 16,
                "sort_indicator_gap": 4,
                "sort_indicator_arrow_size": 3,
                "sort_indicator_up_ratio": 30,
                "sort_indicator_down_ratio": 70,
                "sort_indicator_number_gap": 2,
            },
            large: {
                "tree_indent": 16,
                "expand_icon_size": 12,
                "expand_column_padding": 4,
                # antd Table ``cellPaddingInline = 16``（三档行高只改密度，不改水平内边距）
                "cell_padding_x": 16,
                "ellipsis_reserve": 32,
                "header_padding_x": 16,
                "summary_padding_x": 16,
                "auto_wrap_extra": 8,
                # TODO(antd 对齐): large 档 antd 行高 54（16×2+22），与 ListView 共用故暂缓
                "row_height": 48,
                "header_height": 52,
                "selection_column_width": theme.height_default,
                "expand_arrow_gap": 8,
                "bar_radius": 100,
                "data_bar_padding": 4,
                # 色阶单元格半透明底 alpha（0-255；原 render 字面量 80）
                "color_scale_alpha": 80,
                "icon_gap": 8,
                "icon_slot": 24,
                "tooltip_slack": 16,
                "progress_bar_height": 16,
                "expand_caret_width": 14,
                "expand_caret_half_height": 3,
                "expand_caret_top_offset": 2,
                "sort_indicator_size": 16,
                "sort_indicator_gap": 4,
                "sort_indicator_arrow_size": 3,
                "sort_indicator_up_ratio": 30,
                "sort_indicator_down_ratio": 70,
                "sort_indicator_number_gap": 2,
            },
        },
        "cascader": {
            small: {
                **_control_common(small),
                "item_height": _OPTION_HEIGHT[small],
                # antd controlItemWidth = 111（最小列宽）/ dropdownHeight = 180
                "menu_width": 111,
                "trigger_width": 184,
                "max_height": 180,
                "checkbox_size": 16,
                # antd optionPadding horizontal = paddingSM(12)
                "row_padding_x": 12,
                "row_gap": 8,
                "panel_padding": 4,
                "search_gap": 4,
                "icon_gap": 4,
                "tag_gap": 4,
                "icon_size": 12,
            },
            medium: {
                **_control_common(medium),
                "item_height": _OPTION_HEIGHT[medium],
                "menu_width": 111,
                "trigger_width": 184,
                "max_height": 180,
                "checkbox_size": 16,
                "row_padding_x": 12,
                "row_gap": 8,
                "panel_padding": 4,
                "search_gap": 4,
                "icon_gap": 4,
                "tag_gap": 4,
                "icon_size": 12,
            },
            large: {
                **_control_common(large),
                "item_height": _OPTION_HEIGHT[large],
                "menu_width": 111,
                "trigger_width": 184,
                "max_height": 180,
                "checkbox_size": 16,
                "row_padding_x": 12,
                "row_gap": 8,
                "panel_padding": 4,
                "search_gap": 4,
                "icon_gap": 4,
                "tag_gap": 4,
                "icon_size": 12,
            },
        },
        "descriptions": {
            small: {
                "padding_v": 8,
                # antd bordered small：paddingXS(8) padding(16)
                "padding_h": theme.spacing_md,
                "title_font_size": theme.font_size_base,
                "label_font_size": theme.font_size_sm,
                "content_font_size": theme.font_size_sm,
                "row_gap": 0,
                "label_gap": 8,
                "label_min_width": 24,
                "label_reserve": 48,
            },
            medium: {
                "padding_v": 12,
                # antd bordered medium：paddingSM(12) paddingLG(24)
                "padding_h": theme.spacing_lg,
                "title_font_size": theme.font_size_lg,
                # antd：label / content 字号与 size 档无关，均为 fontSize(14)
                "label_font_size": theme.font_size_base,
                "content_font_size": theme.font_size_base,
                "row_gap": 0,
                "label_gap": 8,
                "label_min_width": 24,
                "label_reserve": 48,
            },
            large: {
                "padding_v": 16,
                # antd bordered default(large)：padding(16) paddingLG(24)
                "padding_h": theme.spacing_lg,
                "title_font_size": theme.font_size_xl,
                # antd：label / content 字号固定 fontSize(14)
                "label_font_size": theme.font_size_base,
                "content_font_size": theme.font_size_base,
                "row_gap": 0,
                "label_gap": 8,
                "label_min_width": 24,
                "label_reserve": 48,
            },
        },
        # Phase 2.4：补齐此前无组件级 schema 的公开组件（默认值由下方
        # ``_phase2_tokens`` 统一按 Alias 派生）。
        "form": {medium: {}},
        "form_item": {medium: {}},
        "form_list": {medium: {}},
        "image": {medium: {}},
        "preview_group": {medium: {}},
        "fullscreen": {medium: {}},
    }

    # Phase 1 ComponentToken：pilot 组件的圆角 / 字号默认值统一由 Alias 派生
    # （默认值与迁移前组件直读 Alias 完全一致，零视觉迁移）。
    _select_tokens = {
        # 触发器是「控件」表面（antd ``borderRadius`` 6），面板才是「浮层表面」8
        "border_radius": theme.border_radius,
        "panel_border_radius": theme.border_radius_lg,
        "arrow_size": 12,
        "chip_radius": theme.border_radius_sm,
        "option_group_font_size": theme.font_size_sm,
        # antd optionPadding 的垂直分档；默认 0 保持行高由 item_height 决定（零视觉迁移）
        "option_padding_y": 0,
    }
    _table_font_tokens = {
        "cell_font_size": theme.font_size_base,
        "header_font_size": theme.font_size_base,
        "summary_font_size": theme.font_size_base,
        "progress_font_size": theme.font_size_sm,
        "image_placeholder_font_size": theme.font_size_sm,
    }
    for size in (small, medium, large):
        tables["select"][size] = {**tables["select"][size], **_select_tokens}
        tables["table"][size] = {**tables["table"][size], **_table_font_tokens}

    # Phase 2 ComponentToken：高价值组件的字号 / 字重 / 圆角 / 描边 / 间距默认值，
    # 全部由 Alias 派生（零视觉迁移；compact / 自定义种子自动跟随）。
    _phase2_tokens: Dict[str, Dict[str, int]] = {
        "input_number": {
            # antd controlWidth（默认 90）；保留迁前 160 宽度（0 视觉迁移），可覆盖
            "control_width": 160,
        },
        "badge": {
            # antd Badge statusSize = fontSizeSM / 2（默认与 dotSize 同值）
            "status_size": _BADGE_DOT_SIZE,
        },
        "avatar": {
            # 0 = 按头像尺寸比例派生（占位人形默认 s×0.30）；>0 时指定图标头高
            "icon_font_size": 0,
        },
        "spin": {
            # dotSize 默认 0 = 继承 size；contentHeight 默认 0 = 不设包装最小高度
            "dot_size": 0,
            "content_height": 0,
        },
        "cascader": {
            # antd optionPadding 的垂直档（默认 0，保持行高由 item_height 决定）
            "option_padding_y": 0,
        },
        "descriptions": {
            # antd titleMarginBottom / itemPaddingBottom（默认保持迁前间距）
            "title_margin_bottom": theme.spacing_md,
            "item_padding_bottom": theme.spacing_xxs,
        },
        "button": {
            # antd Button：fontWeight = 400；onlyIconSize 默认 'inherit'（0 = 继承字号）
            "font_weight": theme.font_weight_normal,
            "only_icon_size": 0,
        },
        "timeline": {
            # antd dotBorderWidth / itemPaddingBottom：默认 0 保持既有视觉，
            # 覆盖后分别绘制节点外环与追加项底部间距
            "dot_border_width": 0,
            "item_padding_bottom": 0,
        },
        "radio": {
            # antd Radio.Button 水平内边距（默认 paddingSM = 12；语义 = spacing_sm）
            "button_padding_x": theme.spacing_sm,
        },
        "switch": {
            # antd Switch trackPadding（固定 2px；默认与 (height-thumb)/2 一致）
            "track_padding": 2,
        },
        "slider": {
            # antd handleLineWidthHover = lineWidth + 1.5（约比常态粗 1px）
            "thumb_border_width_hover": theme.line_width_bold + 1,
        },
        "progress": {
            # 0 = 按圆环尺寸自动派生（progress_info_font_size）；>0 时覆盖环内文本字号
            "circle_text_font_size": 0,
        },
        "popover": {
            # antd Popover：titleMinWidth = 177（有标题时的最小气泡宽度）
            "title_min_width": 177,
        },
        "rate": {
            # antd starHoverScale: scale(1.1) → 110（百分比整数，避免浮点 metrics）
            "hover_scale_percent": 110,
        },
        "message": {
            # antd Message：contentPadding = (controlHeightLG 40 - fontSize·lineHeight 22)/2 = 9
            # 竖直 / paddingSM(12) 水平；图标 fontSizeLG(16)、图标-文字 gap = marginXS(8)
            "padding_x": theme.spacing_sm,
            "padding_y": (theme.height_large - theme.line_height_base) // 2,
            "icon_gap": theme.spacing_xs,
            "item_gap": theme.spacing_md,
            "stack_peek": theme.spacing_xxs,
            # 0 = 不设上限（antd Message width: max-content，仅受窗口边距约束）
            "max_width": 0,
            "edge_margin": theme.spacing_lg,
            "border_radius": theme.border_radius_lg,
            "font_size": theme.font_size_base,
            "icon_size": theme.font_size_lg,
            "close_size": theme.font_size_base,
        },
        "notification": {
            "item_gap": theme.spacing_md,
            "stack_gap": theme.spacing_xs,
            "title_font_size": theme.font_size_lg,
            "text_font_size": theme.font_size_base,
            "desc_line_height": 24,
            "title_weight": theme.font_weight_strong,
            "text_weight": theme.font_weight_normal,
            "border_radius": theme.border_radius_lg,
        },
        "menu": {
            "font_size": theme.font_size_base,
            "shortcut_font_size": theme.font_size_sm,
            "item_border_radius": theme.border_radius_lg,
            "panel_border_radius": theme.border_radius_lg,
            "font_weight": theme.font_weight_normal,
            # antd Menu 选中项只改颜色（itemSelectedColor），不改字重
            "selected_font_weight": theme.font_weight_normal,
            "divider_width": theme.line_width,
            "indicator_height": theme.line_width_bold,
            # antd Menu：subMenuItemBorderRadius = borderRadiusSM；
            # horizontalItemBorderRadius 默认 0，保留既有 8 圆角（token 可覆盖）
            "sub_menu_item_border_radius": theme.border_radius_sm,
            "horizontal_item_border_radius": theme.border_radius_lg,
            # activeBarWidth 0 = 沿用左右内缩宽度；>0 时居中指定宽度
            "active_bar_width": 0,
            "collapsed_icon_size": 16,
        },
        "dropdown": {
            "font_size": theme.font_size_base,
            "shortcut_font_size": theme.font_size_sm,
            # antd Dropdown item borderRadius: borderRadiusSM(4)；面板 borderRadiusLG(8)
            "item_border_radius": theme.border_radius_sm,
            "panel_border_radius": theme.border_radius_lg,
            "font_weight": theme.font_weight_normal,
            "selected_font_weight": theme.font_weight_normal,
            "divider_width": theme.line_width,
        },
        "tabs": {
            "font_weight": theme.font_weight_normal,
            # antd：选中项只改颜色（itemSelectedColor），不改字重
            "selected_font_weight": theme.font_weight_normal,
            "card_border_width": theme.line_width,
            # antd：card 型 tab 顶部两角 borderRadiusLG(8)
            "card_border_radius": theme.border_radius_lg,
            "close_icon_size": theme.font_size_sm,
            "close_gap": theme.spacing_xs,
            "add_icon_size": 10,
        },
        "pagination": {
            "font_weight": theme.font_weight_normal,
            "active_font_weight": theme.font_weight_strong,
            "border_width": theme.line_width,
            # antd：item 圆角 = borderRadius(6)
            "item_border_radius": theme.border_radius,
        },
        "tree": {
            "font_size": theme.font_size_base,
            "row_height": theme.height_small,
            "font_weight": theme.font_weight_normal,
            "item_border_radius": theme.border_radius,
            "checkbox_radius": theme.border_radius_sm,
            "check_border_width": theme.line_width,
            "check_mark_width": theme.line_width_bold,
            # antd：node-content-wrapper `paddingInline: paddingXS(8)`
            "highlight_inset_x": theme.spacing_xs,
        },
        "upload": {
            "font_size": theme.font_size_base,
            "row_font_size": theme.font_size_sm,
            "row_text_line_height": 18,
            "font_weight": theme.font_weight_normal,
            "border_width": theme.line_width,
            "row_border_radius": theme.border_radius_sm,
            # antd Dragger 外框圆角 = borderRadiusLG(8)
            "drop_border_radius": theme.border_radius_lg,
            "remove_icon_size": 8,
            "remove_icon_width": theme.line_width,
        },
        "transfer": {
            "font_size": theme.font_size_base,
            # antd：header 文字无加粗
            "header_font_weight": theme.font_weight_normal,
            "item_font_weight": theme.font_weight_normal,
            "item_padding_block": 0,
            "panel_border_width": theme.line_width,
            # antd：面板圆角 = borderRadiusLG(8)
            "border_radius": theme.border_radius_lg,
            # antd：勾选框 / 穿梭按钮圆角 = borderRadiusSM(4)
            "check_border_radius": theme.border_radius_sm,
            "check_border_width": theme.line_width,
            "track_width": theme.line_width_bold,
            "title_offset_y": 8,
            "thumb_min_size": 20,
        },
        "modal": {
            "title_font_size": theme.font_size_lg,
            # antd Modal：titleLineHeight = lineHeightHeading5（约 1.4em ≈ 22）
            "title_line_height": theme.line_height_base,
            "content_font_size": theme.font_size_base,
            # antd status icon = fontHeight = fontSize × lineHeight（14 × 1.57 ≈ 22）
            "icon_size": theme.line_height_base,
            "border_radius": theme.border_radius_lg,
        },
        "drawer": {
            "title_font_size": theme.font_size_lg,
            "title_weight": theme.font_weight_strong,
            # antd Drawer 面板 `-section` 无圆角
            "border_radius": 0,
            "border_width": theme.line_width,
        },
        "table": {
            "surface_border_radius": theme.border_radius_lg,
            "cell_line_height": theme.line_height_base,
            "focus_ring_radius": theme.border_radius_sm,
            "header_indicator_radius": theme.border_radius_xs,
            "selection_check_radius": theme.border_radius_sm,
            "sort_number_font_size": theme.font_size_sm,
            "edit_error_font_size": theme.font_size_sm,
        },
        "form": {
            "spacing": theme.spacing_lg,
            "padding": 0,
            # 0 = 标签在控件上方（与 label_width=None 等价）；覆盖为正数启用左侧标签
            "label_width": 0,
        },
        "form_item": {
            "label_gap": theme.spacing_xxs,
            "body_gap": theme.spacing_xxs,
            "help_gap": theme.spacing_xs,
            "horizontal_gap": theme.spacing_sm,
            # antd：label > label height = controlHeight(32)；
            # labelFontSize = fontSize(14)；help / extra 字号 = fontSize(14)、色 = colorTextDescription(text_tertiary)
            "label_height": theme.height_default,
            "label_font_size": theme.font_size_base,
            "help_font_size": theme.font_size_base,
        },
        "form_list": {"spacing": theme.spacing_xxs},
        "image": {"border_width": theme.line_width},
        "preview_group": {
            "thumb_width": 120,
            "thumb_height": 90,
            "spacing": 8,
            "border_radius": theme.border_radius_sm,
            "preview_gap": theme.spacing_xs,
            "preview_row_gap": theme.spacing_md,
            # antd Image preview（组件 style/index.ts）：
            # 操作件 42×42 = fontSizeIcon(12)×1.5 + paddingSM(12)×2；
            # 距窗口边 marginSM(12)；footer 距底 marginXL(32)；图片 max-height 70%。
            "preview_control_icon_size": int(theme.font_size_sm * 3 // 2),
            "preview_control_size": int(theme.font_size_sm * 3 // 2) + 2 * int(theme.spacing_sm),
            "preview_control_margin": theme.spacing_sm,
            "preview_footer_offset": theme.spacing_xl,
            "preview_image_max_height_ratio": 70,
        },
        "fullscreen": {
            "close_size": 14,
            "corner_margin": theme.spacing_md,
        },
    }
    for _schema_name, _values in _phase2_tokens.items():
        _row = tables[_schema_name]
        for _size in list(_row):
            _row[_size] = {**_row[_size], **_values}

    if theme.compact:
        _apply_compact_tables(tables, theme)
    return tables


def _apply_compact_tables(tables: Dict[str, _Metrics], theme: Theme) -> None:
    """AntD compactAlgorithm 的组件 metrics 映射（按 size map 收缩比例推导）。"""
    small = _SMALL
    medium = _MEDIUM
    large = _LARGE
    control_h = {
        small: theme.height_small,
        medium: theme.height_default,
        large: theme.height_large,
    }
    tag_h = {small: 18, medium: 20, large: 24}
    tabs_h = {small: 28, medium: 34, large: 40}

    for size in (small, medium, large):
        tables["tag"][size] = {**tables["tag"][size], "height": tag_h[size]}
        tables["select"][size] = {
            **tables["select"][size],
            "item_height": control_h[size],
        }
        tables["tabs"][size] = {
            **tables["tabs"][size],
            "tab_height": tabs_h[size],
        }
        tables["segmented"][size] = {
            **tables["segmented"][size],
            "height": control_h[size],
        }
        tables["cascader"][size] = {
            **tables["cascader"][size],
            "item_height": control_h[size],
        }
    # 收缩档位必须保留 schema 中 B0 新增的其它 key（整表替换会丢 key → KeyError）
    tables["menu"] = {medium: {**tables["menu"][medium], "item_height": 32}}
    tables["context_menu"] = {
        medium: {**tables["context_menu"][medium], "item_height": 28, "padding_x": 10, "min_width": 140}
    }
    # Dropdown 不需要单独覆盖：dropdown schema 的 item_height 直接派生自
    # theme.height_default（compact 32 → 28），字号 / 图标槽随 compact 字阶自动跟随。
    tables["tree"] = {medium: {**tables["tree"][medium], "indent": 20}}
    tables["transfer"] = {medium: {**tables["transfer"][medium], "header_height": 32, "item_height": 24}}
    tables["tooltip"] = {medium: {**tables["tooltip"][medium], "padding_v": 4, "padding_h": 6}}
    tables["popover"] = {medium: {**tables["popover"][medium], "padding_v": 10, "padding_h": 12}}
    tables["floating_window"] = {
        medium: {
            **tables["floating_window"][medium],
            "height": 260,
            "header_height": 36,
            "padding_x": theme.spacing_sm,
            "padding_y": theme.spacing_xs,
            "footer_padding_x": theme.spacing_sm,
            "footer_padding_y": theme.spacing_xxs,
            "close_box_size": theme.height_default,
            "resize_handle": 6,
        }
    }
    tables["perf_overlay"] = {
        medium: {
            **tables["perf_overlay"][medium],
            "width": 200,
            "padding": 8,
            "header_height": 16,
            "fps_row_height": 28,
            "chart_height": 36,
            "row_height": 14,
            "content_gap": 4,
            "close_size": 10,
        }
    }
    # Console：compact 收缩水平内边距与行距；行高随 line_height_sm 令牌（20 → 18）
    tables["console"] = {
        medium: {
            **tables["console"][medium],
            "padding_x": 4,
            "padding_y": 4,
            "line_spacing": 0,
            "line_height": theme.line_height_sm,
        }
    }
    # Empty：图标随 compact 收缩（antd compact controlHeightLG 35 × 2.5 ≈ 88；
    # 外层 marginInline 同步按 sizeXS 收紧到 4）
    tables["empty"] = {
        medium: {
            **tables["empty"][medium],
            "icon_size": int(round(theme.height_large * 2.5)),
            "padding": theme.spacing_xs // 2,
        }
    }
    # 展示组件 compact 补档（F-DA-28）：Avatar / Card / Progress / Badge / Divider。
    # 收缩值保持 2px / 4px 网格；非 compact 基线零变化。
    # Avatar：三档尺寸 24/32/40 → 20/28/36（-4，下限 20）；字号继续随主题字号阶梯派生。
    tables["avatar"] = {
        small: {**tables["avatar"][small], "size": 20},
        medium: {**tables["avatar"][medium], "size": 28},
        large: {**tables["avatar"][large], "size": 36},
    }
    # Card：内容 / 标题内边距 24 → 16、操作区内边距 12 → 8、内容间距 8 → 4（4px 网格）。
    tables["card"] = {
        medium: {
            **tables["card"][medium],
            "padding": 16,
            "header_padding": 16,
            "actions_padding": 8,
            "content_gap": 4,
            # antd headerHeight 公式随 padding 一起收紧：lineHeightLG 24 + 16×2 = 56 → 40
            "header_vertical_pad": 8,
        }
    }
    # Progress：条高 -2（≥4）、圆环 -8；文案间距 8 → 6（≥4，最小高度内边距保持 4）。
    tables["progress"] = {
        small: {
            **tables["progress"][small],
            "bar_height": 4,
            # compact 环形收缩从基线派生（-8），避免基线调整后失配
            "circle_size": tables["progress"][small]["circle_size"] - 8,
            "info_gap": 6,
            "info_pad": 4,
        },
        medium: {
            **tables["progress"][medium],
            "bar_height": 6,
            "circle_size": tables["progress"][medium]["circle_size"] - 8,
            "info_gap": 6,
            "info_pad": 4,
        },
        large: {
            **tables["progress"][large],
            "bar_height": 10,
            "circle_size": tables["progress"][large]["circle_size"] - 8,
            "info_gap": 6,
            "info_pad": 4,
        },
    }
    # Badge：count 最小高度 16 → 14、圆点 6 → 4、偏移基准 4 → 2（均为 2px 网格）。
    tables["badge"] = {
        medium: {
            **tables["badge"][medium],
            "count_size": 14,
            "dot_size": 4,
            "offset": 2,
        }
    }
    # Divider：上下间距 24/16 → 20/12、标题留白 16 → 12（4px 网格）；
    # 1px 线宽不变，虚线节拍 5/3 → 4/2（2px 节拍）。
    tables["divider"] = {
        medium: {
            **tables["divider"][medium],
            "margin_vertical": 20,
            "margin_vertical_with_title": 12,
            "margin_vertical_small": 8,
            "margin_vertical_medium": 12,
            "margin_horizontal": 8,
            "title_padding": 12,
            "line_width": theme.line_width,
            "dash_on": 4,
            "dash_off": 2,
        }
    }
    # Icon：默认尺寸跟随基准字号派生（compact 基准 12 → 14）
    tables["icon"] = {
        medium: {**tables["icon"][medium], "size": theme.font_size_base + 2}
    }
    # Loading 服务：compact 下全屏 loading 的 spinner / 标语间距收缩
    #（32 → 28、8 → 4，均为 4px 网格；非 compact 基线不变）
    tables["loading"] = {
        medium: {**tables["loading"][medium], "spinner_size": 20, "gap": 4}
    }
    # GridView：compact 间距收缩到 8（仍为 4px 网格）
    tables["grid_view"] = {
        medium: {**tables["grid_view"][medium], "spacing": 8, "run_spacing": 8}
    }
    tables["alert"] = {
        medium: {
            **tables["alert"][medium],
            "padding_v": 4,
            "padding_h": 8,
        }
    }
    tables["skeleton"] = {
        medium: {
            "title_height": 14,
            "row_height": 14,
            "row_gap": 14,
            "title_gap": 18,
            "avatar_title_gap": 22,
            "avatar_size": 35,
            "block_radius": theme.border_radius_sm,
        }
    }
    tables["descriptions"] = {
        small: {
            "padding_v": 6,
            "padding_h": 6,
            "title_font_size": theme.font_size_sm,
            "label_font_size": theme.font_size_xs,
            "content_font_size": theme.font_size_xs,
            "row_gap": 0,
            "label_gap": 8,
            "label_min_width": 24,
            "label_reserve": 48,
            "title_margin_bottom": theme.spacing_md,
            "item_padding_bottom": theme.spacing_xxs,
        },
        medium: {
            "padding_v": 8,
            "padding_h": 8,
            "title_font_size": theme.font_size_base,
            "label_font_size": theme.font_size_sm,
            "content_font_size": theme.font_size_sm,
            "row_gap": 0,
            "label_gap": 8,
            "label_min_width": 24,
            "label_reserve": 48,
            "title_margin_bottom": theme.spacing_md,
            "item_padding_bottom": theme.spacing_xxs,
        },
        large: {
            "padding_v": 12,
            "padding_h": 12,
            "title_font_size": theme.font_size_lg,
            "label_font_size": theme.font_size_base,
            "content_font_size": theme.font_size_base,
            "row_gap": 0,
            "label_gap": 8,
            "label_min_width": 24,
            "label_reserve": 48,
            "title_margin_bottom": theme.spacing_md,
            "item_padding_bottom": theme.spacing_xxs,
        },
    }
    tables["statistic"] = {
        medium: {
            "title_font_size": theme.font_size_xs,
            "value_font_size": theme.font_size_xxl,
            "gap": theme.spacing_xxs,
        }
    }
    tables["result"] = {
        medium: {
            **tables["result"][medium],
            "icon_size": 56,
            "padding_v": 40,
            "padding_h": 24,
            "title_font_size": theme.font_size_xxl,
            "sub_title_font_size": theme.font_size_base,
            "gap": 10,
        }
    }
    tables["segmented"] = {
        small: {**tables["segmented"][small], "height": control_h[small], "padding": 2, "item_padding_x": 7},
        medium: {**tables["segmented"][medium], "height": control_h[medium], "padding": 2, "item_padding_x": 9},
        large: {**tables["segmented"][large], "height": control_h[large], "padding": 2, "item_padding_x": 12},
    }
    tables["popconfirm"] = {
        medium: {
            **tables["popconfirm"][medium],
            "padding_v": 10,
            "padding_h": 12,
            "min_width": 160,
            "max_width": 300,
            "button_gap": 6,
            "arrow_size": 6,
        }
    }
    tables["cascader"] = {
        size: {
            **tables["cascader"][size],
            "menu_width": 160,
            "max_height": 280,
            "checkbox_size": 16,
        }
        for size in (small, medium, large)
    }
    tables["tree_select"] = {
        medium: {
            **tables["tree_select"][medium],
            "max_height": 280,
            "panel_padding_v": 4,
            "panel_padding_h": 4,
            "min_width": 180,
        }
    }
    # Chart：compact 收缩标题 / 副标题 / 图例高度与轴标签间距、图例色块尺寸
    # （字号已随主题字号阶梯收缩；布局类收缩值保持 4px 网格，paint_margin 维持
    # 轴标签最小绘制余量 4，char_width 跟随轴字号口径不单独收缩）
    tables["chart"] = {
        medium: {
            **tables["chart"][medium],
            "title_height": 20,
            "subtitle_height": 12,
            "legend_height": 16,
            "x_axis_height": 16,
            "y_label_gap": 4,
            "axis_top_margin": 4,
            "paint_margin": 4,
            "legend_swatch_size": 8,
            "legend_gap": 4,
            "legend_item_gap": 12,
            "x_label_gap": 4,
        }
    }
    # Table / ListView：行高 32/40/48 → 28/32/40，表头 36/44/52 → 32/36/44
    # （与 compactAlgorithm 的 controlHeight 收缩同节奏；ListView 复用同一行高）。
    tables["table"] = {
        small: {**tables["table"][small], "row_height": 28, "header_height": 32},
        medium: {**tables["table"][medium], "row_height": 32, "header_height": 36},
        large: {**tables["table"][large], "row_height": 40, "header_height": 44},
    }
    # Upload：拖放区 84 → 72、文件行 28 → 24、内边距 / 状态列 / 进度条同步收缩
    tables["upload"] = {
        medium: {
            **tables["upload"][medium],
            "drop_height": 72,
            "row_height": 24,
            "pad": 6,
            "row_padding_y": 4,
            "status_width": 60,
            "bar_width": 36,
            "row_gap": 2,
        }
    }
    # Timeline：最小行高 50 → 44，节点 / 左侧留白 / 间距按 2px / 4px 网格收缩
    tables["timeline"] = {
        medium: {
            **tables["timeline"][medium],
            "dot_radius": 5,
            "left_margin": 16,
            "content_gap": 8,
            "item_gap": 6,
            "row_gap": 4,
            "min_height": 44,
        }
    }
    # Notification：padding 12 → 8、图标 24 → 20、关闭件 16 → 14（4px / 2px 网格）
    tables["notification"] = {
        medium: {
            **tables["notification"][medium],
            "padding_top": 8,
            "padding_bottom": 8,
            "padding_left": 8,
            "icon_size": 20,
            "close_size": 14,
            "group_left": 8,
            "group_right": 16,
            "desc_gap": 4,
            "close_inset": 12,
        }
    }
    # Picker 触发器 / 面板：内边距与图标收缩到 compact 档（字号已随主题阶梯收缩）
    tables["picker"] = {
        size: {
            **tables["picker"][size],
            "padding_x": 7,
            "icon_size": 12,
            "sep_width": 12,
            "clear_slot": 16,
            "footer_padding_h": 4,
            "panel_padding": 4,
            "panel_gap": 4,
            "preset_width": 88,
        }
        for size in (small, medium, large)
    }
    # 日期 / 时间面板：compact 面板宽度与单元格同步收缩（保持 4px 网格）
    tables["date_panel"] = {
        medium: {
            **tables["date_panel"][medium],
            "width": 240,
            "pad_x": 8,
            "pad_y": 4,
            "header_height": 32,
            "header_pad": 4,
            "weekday_height": 24,
            "cell_width": 32,
            "cell_height": 28,
            "cell_size": 24,
            "mode_cell_height": 48,
            "nav_size": 24,
            "nav_icon_size": 10,
            "footer_height": 32,
            "nav_gap": 8,
        }
    }
    tables["time_panel"] = {
        medium: {
            **tables["time_panel"][medium],
            "item_height": 24,
            "column_height": 192,
            "column_width": 48,
            "footer_height": 32,
            "scrollbar_width": 6,
            "font_size": theme.font_size_sm,
        }
    }
    # Scrollbar：compact 轨道 8 → 6、滑块绝对下限 20 → 16（两者均为 2px 倍数）。
    # 胶囊圆角由 ``size / 2`` 派生（F-PRIM-12），随轨道自动收缩；比例下限
    # ``MIN_THUMB_RATIO`` 仍在组件侧独立生效（F-PRIM-15 / F-GT-06）。
    tables["scrollbar"] = {
        medium: {**tables["scrollbar"][medium], "size": 6, "min_thumb_size": 16}
    }
    # Splitter：compact 分割条触发带 / 手柄长度 / 折叠按钮 / 箭头按 -2 / -4 收缩
    # （均为 2px 倍数）；``handle_thickness`` 是 1px 线宽，不参与收缩以保持可见。
    tables["splitter"] = {
        medium: {
            **tables["splitter"][medium],
            "bar_size": 4,
            "handle_size": 16,
            "icon_size": 6,
            "button_size": 16,
        }
    }
    # 导航域 compact 覆盖（F-NAV-26）：Pagination / Steps / Breadcrumb / Dropdown。
    # 收缩量按 antd compactAlgorithm 的 controlHeight / padding 比例小幅下调，
    # 布局类数值保持 2px / 4px 网格；字号继续由主题字号阶梯派生，不在此覆盖。
    tables["pagination"] = {
        small: {
            **tables["pagination"][small],
            "btn_size": 20,
            "gap": 2,
            "simple_label_pad": 6,
            "total_gap": 12,
            "jump_gap": 4,
            "extra_gap": 2,
            "arrow_size": 10,
            "size_select_width": 80,
            "jump_input_width": 40,
        },
        medium: {
            **tables["pagination"][medium],
            "btn_size": 28,
            "gap": 2,
            "simple_label_pad": 6,
            "total_gap": 12,
            "jump_gap": 4,
            "extra_gap": 2,
            "arrow_size": 10,
            "size_select_width": 80,
            "jump_input_width": 40,
        },
        large: {
            **tables["pagination"][large],
            "btn_size": 36,
            "gap": 2,
            "simple_label_pad": 6,
            "total_gap": 12,
            "jump_gap": 4,
            "extra_gap": 2,
            "arrow_size": 10,
            "size_select_width": 80,
            "jump_input_width": 40,
        },
    }
    tables["steps"] = {
        medium: {
            **tables["steps"][medium],
            "step_height": 72,
            "step_width": 144,
            "preferred_height": 56,
            "circle_radius": 14,
            "circle_gap": 2,
            "title_gap": 4,
            "line_gap": 2,
            "vertical_text_gap": 8,
            "vertical_width": 184,
            "icon_slot": 16,
        }
    }
    # Breadcrumb：行高随 line_height_sm 令牌（20 → 18），分隔符留白 8 → 4
    tables["breadcrumb"] = {
        medium: {
            **tables["breadcrumb"][medium],
            "line_height": theme.line_height_sm,
            "separator_margin_x": 4,
        }
    }


def _theme_tables(theme: Theme) -> Dict[str, _Metrics]:
    """按主题 identity 缓存三档默认表（纯派生，不含 ``theme.components`` 覆盖）。"""
    entry = _metrics_cache.get(id(theme))
    if entry is None or entry[0] is not theme:
        tables = _build(theme)
        _metrics_cache[id(theme)] = (theme, tables)
    else:
        tables = entry[1]
    return tables


def _color_token_keys(component: str) -> Set[str]:
    from ._component_tokens import COLOR_SCHEMAS

    return set(COLOR_SCHEMAS.get(component, {}))


def _coerce_color_override(component: str, key: str, value: Any) -> Color:
    if isinstance(value, Color):
        return value
    if isinstance(value, str) and value.startswith("#"):
        return Color.from_hex(value)
    raise ValueError(
        f"Component override '{component}.{key}' must be Color or '#RRGGBB', "
        f"got {type(value).__name__}: {value!r}"
    )


def _canonical_overrides(component: str, theme: Theme, allowed: Set[str]) -> Dict[str, Any]:
    """校验 + 废弃别名解析 + 类型转换（唯一覆盖合并入口）。

    ``allowed`` 限定本次消费的 token key；颜色 key 转 ``Color``，尺寸 key 转 ``int``。
    """
    overrides = theme.components.get(component)
    if not overrides:
        return {}
    ensure_component_overrides_valid(theme)
    key_aliases = COMPONENT_OVERRIDE_ALIASES.get(component, {})
    color_keys = _color_token_keys(component)
    effective: Dict[str, Any] = {}
    for key, value in overrides.items():
        canonical = key_aliases.get(key, key)
        if canonical != key and canonical in overrides:
            # 规范 key 与废弃别名同时出现时以规范 key 为准（与 dict 顺序无关）
            continue
        if canonical not in allowed:
            continue
        if canonical in color_keys:
            # 颜色覆盖为 None：不写入覆盖结果，恢复该 key 的派生默认。
            if value is not None:
                effective[canonical] = _coerce_color_override(component, key, value)
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(
                    f"Metrics override '{component}.{key}' must be int/float, got {type(value).__name__}"
                )
            effective[canonical] = int(value)
    return effective


def _apply_overrides(table: _Metrics, schema_name: str, component: str, theme: Theme) -> _Metrics:
    """把组件覆盖合并到 metrics 表；只处理本 schema 的尺寸 key。"""
    effective = _canonical_overrides(component, theme, set(_SCHEMA_KEYS[schema_name]))
    if not effective:
        return table
    return {
        size: {**metrics, **{key: value for key, value in effective.items() if key in metrics}}
        for size, metrics in table.items()
    }


def _with_component_control_padding(name: str, component: str, table: _Metrics) -> _Metrics:
    """控件水平内边距 / 字号的组件特化（antd ComponentToken，见模块常量注释）。

    只作用于 ``control`` schema；未登记的组件返回原表（零开销）。特化结果按
    「表对象 identity + 组件名」缓存：``control`` 表随主题缓存在 ``_metrics_cache``，
    因此 id 稳定且不会被复用，不必每次读取都复制字典。
    """
    if name != "control":
        return table
    padding = _COMPONENT_CONTROL_PADDING_X.get(component)
    font_size = _COMPONENT_CONTROL_FONT_SIZE.get(component)
    if not padding and not font_size:
        return table
    cache_key = (id(table), component)
    cached = _component_control_cache.get(cache_key)
    if cached is not None and cached[0] is table:
        return cached[1]

    def _specialize(size: ComponentSize, row: Dict[str, int]) -> Dict[str, int]:
        row = dict(row)
        if padding and size in padding:
            row["padding_x"] = padding[size]
        if font_size and size in font_size:
            row["font_size"] = font_size[size]
        return row

    specialized: _Metrics = {
        size: _specialize(size, row) for size, row in table.items()
    }
    _component_control_cache[cache_key] = (table, specialized)
    return specialized


def _table(name: str, component: Optional[str] = None) -> _Metrics:
    theme = theme_manager.current_theme
    table = _theme_tables(theme)[name]
    if not component:
        return table
    table = _with_component_control_padding(name, component, table)
    if not theme.components or not theme.components.get(component):
        return table
    return _apply_overrides(table, name, component, theme)


def build_component_tokens(
    component: str,
    size: ComponentSize = _MEDIUM,
    *,
    theme: Optional[Theme] = None,
) -> Dict[str, Any]:
    """组件的**默认 token**（纯派生，不含 ``theme.components`` / 实例覆盖）。

    合成该组件消费的全部 metrics schema 的 ``size`` 档默认值，再合并
    ``prepare_component_colors()`` 派生的静态颜色 token；主题切换 / compact
    自动跟随。状态矩阵组件（Button / Tag / Alert / Result）的颜色依赖
    variant / state，不在此返回，由各自 resolver 解析。
    """
    resolved_theme = theme if theme is not None else theme_manager.current_theme
    tables = _theme_tables(resolved_theme)
    tokens: Dict[str, Any] = {}
    for schema_name in COMPONENT_METRICS_SCHEMAS.get(component, ()):
        table = tables[schema_name]
        # 单档 schema（button / card / alert …）没有 size 维度：回退 MEDIUM 档
        row = table.get(size) or table.get(_MEDIUM)
        if row:
            row = dict(row)
            if schema_name == "control":
                # 与 ``_table`` 的组件特化保持同一来源（padding_x / font_size）
                padding_x = _COMPONENT_CONTROL_PADDING_X.get(component, {}).get(size)
                if padding_x is not None:
                    row["padding_x"] = padding_x
                font_size = _COMPONENT_CONTROL_FONT_SIZE.get(component, {}).get(size)
                if font_size is not None:
                    row["font_size"] = font_size
            tokens.update(row)
    from ._component_tokens import prepare_component_colors

    tokens.update(prepare_component_colors(component, resolved_theme))
    return tokens


def apply_component_overrides(
    tokens: Mapping[str, Any],
    component: str,
    *,
    theme: Optional[Theme] = None,
) -> Dict[str, Any]:
    """先派生、后覆盖：把 ``theme.components[component]`` 合入 token 映射。

    未知 key 由校验器在赋值期拒绝；这里只合并组件实际拥有的 key（多 schema
    组件按并集）。颜色 key 转 ``Color``、尺寸 key 转 ``int``。
    """
    resolved_theme = theme if theme is not None else theme_manager.current_theme
    effective = _canonical_overrides(component, resolved_theme, set(tokens))
    if not effective:
        return dict(tokens)
    return {**tokens, **effective}


#: 最终 token 解析缓存：``(id(theme), component, size)`` → (theme, resolved)。
#: 值里保留 theme 引用，避免 id 复用；主题切换 / ThemeScope 交替读取时无需重复合并。
_resolved_token_cache: Dict[Tuple[int, str, ComponentSize], Tuple[Theme, Mapping[str, Any]]] = {}


def resolve_component_tokens(
    component: str,
    size: ComponentSize = _MEDIUM,
    *,
    theme: Optional[Theme] = None,
) -> Mapping[str, Any]:
    """组件最终 token（默认 → ``theme.components``），只读映射。

    不合并实例级覆盖；结果按 ``(theme identity, component, size)`` 缓存，
    主题切换 / compact 后自动重建（值中保留 theme 引用，避免 id 复用）。
    """
    resolved_theme = theme if theme is not None else theme_manager.current_theme
    cache_key = (id(resolved_theme), component, size)
    cached = _resolved_token_cache.get(cache_key)
    if cached is not None and cached[0] is resolved_theme:
        return cached[1]
    base = build_component_tokens(component, size, theme=resolved_theme)
    merged = apply_component_overrides(base, component, theme=resolved_theme)
    resolved: Mapping[str, Any] = MappingProxyType(merged)
    _resolved_token_cache[cache_key] = (resolved_theme, resolved)
    return resolved


def input_metrics(size: ComponentSize) -> Dict[str, int]:
    """Input 专属几何：``border_radius`` / ``ring_spread`` / ``ring_alpha``（三档）。"""
    return _table("input", "Input")[size]


def button_tokens(size: ComponentSize = _MEDIUM) -> Mapping[str, Any]:
    """Button 最终 token（control + button 几何 + 颜色由 ``button_colors`` 解析）。"""
    return resolve_component_tokens("Button", size)


def input_tokens(size: ComponentSize = _MEDIUM) -> Mapping[str, Any]:
    """Input 最终 token：control 几何 + input 几何 + InputColors。"""
    return resolve_component_tokens("Input", size)


def card_tokens() -> Mapping[str, Any]:
    """Card 最终 token：card 几何 / 字号 / 圆角 + CardColors。"""
    return resolve_component_tokens("Card", _MEDIUM)


def table_tokens(size: ComponentSize = _MEDIUM) -> Mapping[str, Any]:
    """Table 最终 token：table 几何 / 字号 + TableColors。"""
    return resolve_component_tokens("Table", size)


def select_tokens(size: ComponentSize = _MEDIUM) -> Mapping[str, Any]:
    """Select 最终 token：select 几何 / 圆角 + SelectColors。"""
    return resolve_component_tokens("Select", size)


def control_metrics(size: ComponentSize, *, component: str = "Control") -> Dict[str, int]:
    """控件通用三档：``height`` / ``font_size`` / ``padding_x`` / ``padding_y`` /
    ``icon_gap`` / ``addon_pad_x`` / ``resize_handle_size``。

    ``component`` 用于应用组件级覆盖（如 ``Button`` / ``Input``）；默认
    ``Control`` 只消费通用覆盖。
    """
    return _table("control", component)[size]


def input_number_metrics() -> Dict[str, int]:
    """InputNumber 默认：``stepper_width``（步进按钮宽度，无 size 档位）。"""
    return _table("input_number", "InputNumber")[_MEDIUM]


def text_metrics(size: ComponentSize) -> Dict[str, int]:
    """Text 三档：``font_size``。"""
    return _table("text", "Text")[size]


def tag_metrics(size: ComponentSize) -> Dict[str, int]:
    """Tag 三档：``height`` / ``font_size`` / ``padding_x`` / ``padding_y`` / ``close_size``。"""
    return _table("tag", "Tag")[size]


def alert_metrics() -> Dict[str, int]:
    """Alert 默认间距：``padding_v`` / ``padding_h``（无 size 档位）。"""
    return _table("alert", "Alert")[_MEDIUM]


def chart_metrics() -> Dict[str, int]:
    """Chart 绘制常量：标题 / 副标题 / 图例高度、轴标签区、字符估算宽度、
    绘制边界余量与图例 / 标题 / 轴标签间距、圆角（无 size 档位；compact
    主题下标题 / 副标题 / 图例高与间距按 4px 网格收缩）。"""
    return _table("chart", "Chart")[_MEDIUM]


def card_metrics() -> Dict[str, int]:
    """Card 默认内边距与内部间距（``padding`` / ``header_padding`` / ``header_gap`` /
    ``content_gap`` / ``actions_gap`` / ``actions_padding`` / ``loading_size`` /
    ``preferred_width`` / ``preferred_height``（内容驱动测量时的回退首选尺寸）/
    ``header_font_size`` / ``subtitle_font_size`` / ``border_radius`` / ``border_width``
    （Phase 1 ComponentToken，Alias 派生）；无 size 档位；compact 主题下
    padding / header_padding 16 → 12、actions_padding / content_gap 8 → 4）。"""
    return _table("card", "Card")[_MEDIUM]


def divider_metrics() -> Dict[str, int]:
    """Divider 默认：上下间距 ``margin_vertical``（无标题 24）/ ``margin_vertical_with_title``
    （有标题 16）/ ``margin_vertical_small`` / ``margin_vertical_medium``（size 档位覆盖）、
    左右间距 ``margin_horizontal``、标题留白 ``title_padding``（非 plain 标题 1em）、
    ``line_width``（1px）与虚线段节拍 ``dash_on`` / ``dash_off``（无 size 档位）。

    compact 主题下间距 / 标题留白按 4px 网格收缩，1px 线宽不变，虚线节拍 5/3 → 4/2。"""
    return _table("divider", "Divider")[_MEDIUM]


def timeline_metrics() -> Dict[str, int]:
    """Timeline 默认：``dot_radius`` / ``left_margin`` / ``content_gap`` /
    ``item_gap`` / ``line_width`` / ``row_gap`` / ``min_height``（无 size 档位）。"""
    return _table("timeline", "Timeline")[_MEDIUM]


def steps_metrics() -> Dict[str, int]:
    """Steps 默认：几何（``step_height`` / ``circle_radius``（圆点 32）/ ``step_width`` /
    ``preferred_height`` / ``circle_gap``）与文字间距（``title_gap`` / ``desc_gap`` /
    ``line_gap`` / ``vertical_text_gap`` / ``vertical_width`` / ``check_size`` /
    ``number_size``（数字最小占位宽）/ ``icon_slot``（图标槽宽）；无 size 档位）。"""
    return _table("steps", "Steps")[_MEDIUM]


def select_metrics(size: ComponentSize) -> Dict[str, int]:
    """Select 三档：``height`` / ``font_size`` / ``padding_x`` / ``padding_y`` /
    ``item_height`` / ``option_padding_x`` / ``group_indent`` / ``chip_padding_x`` /
    ``chip_gap`` / ``chip_close_gap`` / ``clear_slot`` / ``clear_icon_size`` /
    ``icon_gap`` / ``empty_padding`` / ``border_radius`` / ``panel_border_radius`` /
    ``arrow_size`` / ``chip_radius`` / ``option_group_font_size``（Phase 1
    ComponentToken，Alias 派生）。"""
    return _table("select", "Select")[size]


def picker_metrics(size: ComponentSize, *, component: str = "Picker") -> Dict[str, int]:
    """日期/时间选择器触发器三档：``height`` / ``font_size`` / ``padding_x`` /
    ``padding_y`` / ``preset_gap`` / ``preset_width`` / ``icon_size`` / ``sep_width`` /
    ``clear_slot`` / ``footer_link_pad_x`` / ``footer_padding_h`` / ``panel_padding`` /
    ``panel_gap``。

    ``component`` 用于应用组件级覆盖（``DatePicker`` / ``TimePicker``）。
    """
    return _table("picker", component)[size]


def date_panel_metrics() -> Dict[str, int]:
    """月历面板固定尺寸（antd DatePicker 默认值，与输入框 size 无关）；含
    ``title_gap`` / ``title_padding_x`` / ``nav_gap``。"""
    return _table("date_panel", "Calendar")[_MEDIUM]


def time_panel_metrics() -> Dict[str, int]:
    """时间列面板固定尺寸（antd timeCellHeight 28 / timeColumnWidth 56 / 列高 224）。"""
    return _table("time_panel", "TimePanel")[_MEDIUM]


def checkbox_metrics(size: ComponentSize) -> Dict[str, int]:
    """Checkbox 三档：``box_size`` / ``font_size`` / ``label_gap``。"""
    return _table("checkbox", "Checkbox")[size]


def radio_metrics(size: ComponentSize) -> Dict[str, int]:
    """Radio 三档：``dot_size`` / ``font_size`` / ``label_gap``。"""
    return _table("radio", "Radio")[size]


def switch_metrics(size: ComponentSize) -> Dict[str, int]:
    """Switch 三档：``width`` / ``height`` / ``thumb_size`` / ``font_size`` / ``label_gap``。"""
    return _table("switch", "Switch")[size]


def slider_metrics(size: ComponentSize) -> Dict[str, int]:
    """Slider 三档：``thumb_size`` / ``track_height`` / ``value_gap`` / ``value_text_width``。"""
    return _table("slider", "Slider")[size]


def rate_metrics(size: ComponentSize) -> Dict[str, int]:
    """Rate 三档：``star_size`` / ``gap``。"""
    return _table("rate", "Rate")[size]


def progress_metrics(size: ComponentSize) -> Dict[str, int]:
    """Progress 三档：``bar_height`` / ``circle_size`` / 文案间距 ``info_gap`` /
    文案最小高度内边距 ``info_pad``（compact 主题下条高 -2（≥4）、圆环 -8、间距 8 → 6）。"""
    return _table("progress", "Progress")[size]


def progress_info_font_size(circle_size: float) -> int:
    """环形 / 仪表盘内信息字号：按圆环尺寸派生并夹到字号阶梯 token（≤ 24）。

    antd 环内百分比随半径放大，但必须落在 10/12/14/16/18/24 字阶内；
    ``size // 5`` 在 160 大档会得到 32，既超 24 上限也不是字阶值
    （GUIDE_design §2.2 P2）。字号阶梯在调用期读取，切主题 / compact 自动跟随。
    """
    theme = theme_manager.current_theme
    scale = sorted(
        {
            int(theme.font_size_xs),
            int(theme.font_size_sm),
            int(theme.font_size_base),
            int(theme.font_size_lg),
            int(theme.font_size_xl),
            int(theme.font_size_xxl),
        }
    )
    raw = int(circle_size // 5)
    chosen = scale[0]
    for step in scale:
        if step <= raw:
            chosen = step
    return chosen


def avatar_metrics(size: ComponentSize) -> Dict[str, int]:
    """Avatar 三档：``size``（compact 主题下三档 -4：20 / 28 / 36，字号继续随主题字号阶梯派生）。"""
    return _table("avatar", "Avatar")[size]


def pagination_metrics(size: ComponentSize) -> Dict[str, int]:
    """Pagination 三档：``btn_size`` / ``font_size`` / ``gap`` / ``simple_label_pad`` /
    ``total_gap`` / ``jump_gap`` / ``extra_gap`` / ``arrow_size`` / ``size_select_width`` /
    ``jump_input_width``。"""
    return _table("pagination", "Pagination")[size]


def tabs_metrics(size: ComponentSize) -> Dict[str, int]:
    """Tabs 三档：``tab_height`` / ``indicator_height`` / ``font_size`` / ``gap`` /
    ``card_gap`` / ``card_padding_x`` / ``icon_gap`` / ``extra_gap`` /
    ``add_button_width`` / ``min_tab_width``。"""
    return _table("tabs", "Tabs")[size]


def menu_metrics() -> Dict[str, int]:
    """Menu 默认：条内 / popup 内边距、图标槽、快捷键留白、缩进与几何
    （``item_height`` / ``item_pad_x`` / ``bar_pad_x`` / ``bar_gap`` / ``icon_gap`` /
    ``icon_slot`` / ``shortcut_gap`` / ``hover_inset`` / ``indent`` / ``base_indent`` /
    ``bar_item_min_width`` / ``popup_min_width`` / ``popup_max_width`` /
    ``arrow_size`` / ``divider_height``；无 size 档位）。"""
    return _table("menu", "Menu")[_MEDIUM]


def context_menu_metrics() -> Dict[str, int]:
    """ContextMenu 默认：``item_height`` / ``padding_x`` / ``min_width`` /
    ``icon_slot_extra`` / ``icon_gap`` / ``label_trailing`` / ``shortcut_gap``（无 size 档位）。"""
    return _table("context_menu", "ContextMenu")[_MEDIUM]


def dropdown_metrics() -> Dict[str, int]:
    """Dropdown 独立几何（antd Dropdown：item_height 32 / 面板 padding 4 / 行间距 0 /
    item 圆角 4；含 Dropdown 覆盖与 compact，默认 32 → compact 28）。"""
    return _table("dropdown", "Dropdown")[_MEDIUM]


def breadcrumb_metrics() -> Dict[str, int]:
    """Breadcrumb 默认：``line_height``（行高令牌）/ ``separator_margin_x``
    （分隔符左右留白；无 size 档位，compact 下按 2px/4px 网格收缩）。"""
    return _table("breadcrumb", "Breadcrumb")[_MEDIUM]


def tree_metrics() -> Dict[str, int]:
    """Tree 默认：``indent`` / ``search_pad_y`` / ``search_height`` / ``text_gap`` /
    ``checkbox_gap`` / ``checkbox_size`` / ``arrow_size``（无 size 档位）。"""
    return _table("tree", "Tree")[_MEDIUM]


def badge_metrics() -> Dict[str, int]:
    """Badge 默认：``count_size``（count 角标最小高度）/ ``dot_size``（圆点直径）/
    ``offset``（角标中心偏移基准，实际 inset = offset // 2）/
    ``text_width_ratio``（status 文案宽度估算比例，百分比）；无 size 档位；
    compact 主题下 16 / 6 / 4 → 14 / 4 / 2，保持 2px 网格。"""
    return _table("badge", "Badge")[_MEDIUM]


def scrollbar_metrics() -> Dict[str, int]:
    """Scrollbar 默认：``size``（轨道粗细）/ ``min_thumb_size``（无 size 档位；
    compact 主题下收缩为 6 / 16）。"""
    return _table("scrollbar", "Scrollbar")[_MEDIUM]


def loading_metrics() -> Dict[str, int]:
    """全窗 Loading 默认：``spinner_size`` / ``gap``（无 size 档位；默认 24 取下限
    档 ``height_small``，compact 主题下收缩为 20 / 4，仍落在 16 / 20 / 24 三档内）。"""
    return _table("loading", "Loading")[_MEDIUM]


def overlay_metrics() -> Dict[str, int]:
    """浮层基座（AnchoredPanel）默认：锚定放置间距 ``gap`` / ``margin``（4px 网格，
    默认 4）与显隐动效隐藏态几何 ``hidden_scale_ratio``（百分比，80 = 0.8）/
    ``hidden_offset_y``（下移 8px）。

    无 size 档位；组件级覆盖键为 ``AnchoredPanel``。放置间距默认值原为构造器
    字面量 4.0，隐藏态几何原为 ``AnchoredPanel.hidden_pose`` 类属性字面量，
    迁移后默认视觉不变（F-INFRA-09 / F-INFRA-10）。
    """
    return _table("overlay", "AnchoredPanel")[_MEDIUM]


def carousel_metrics() -> Dict[str, int]:
    """Carousel 默认：箭头 / 指示点几何（无 size 档位）。"""
    return _table("carousel", "Carousel")[_MEDIUM]


def empty_metrics() -> Dict[str, int]:
    """Empty 默认：``icon_size`` / 容器内边距 ``padding``（无 size 档位；
    compact 主题下 48 / 16 → 40 / 12，保持 4px 网格）。"""
    return _table("empty", "Empty")[_MEDIUM]


def icon_metrics() -> Dict[str, int]:
    """Icon 默认：``size``（无 size 档位；未显式指定时按主题基准字号派生，compact 收缩）。"""
    return _table("icon", "Icon")[_MEDIUM]


def grid_view_metrics() -> Dict[str, int]:
    """GridView 默认：``spacing`` / ``run_spacing``（4px 网格；compact 收缩到 8）。"""
    return _table("grid_view", "GridView")[_MEDIUM]


def upload_metrics() -> Dict[str, int]:
    """Upload 默认：拖放区 / 文件行高度、行内 padding、状态列 / 进度条 / 移除按钮与行距。"""
    return _table("upload", "Upload")[_MEDIUM]


def console_metrics() -> Dict[str, int]:
    """Console 默认：内边距、行距与滚动条间距（无 size 档位）。"""
    return _table("console", "Console")[_MEDIUM]


def button_metrics(size: ComponentSize = _MEDIUM) -> Dict[str, int]:
    """Button 三档：``icon_gap`` / ``loading_gap`` / ``loading_icon_size`` /
    ``border_radius``（antd Button ``iconGap = marginXS``、圆角按档 4/6/8）。"""
    return _table("button", "Button")[size]


def collapse_metrics() -> Dict[str, int]:
    """Collapse 默认：表头文字 / 箭头预留与间距（无 size 档位）。"""
    return _table("collapse", "Collapse")[_MEDIUM]


def transfer_metrics() -> Dict[str, int]:
    """Transfer 默认：列表头 / 行高、行内 padding、标签偏移、自绘滚动条与穿梭按钮几何
    （无 size 档位）。"""
    return _table("transfer", "Transfer")[_MEDIUM]


def modal_metrics() -> Dict[str, int]:
    """Modal 默认：``width``、内容内边距 ``padding_v`` / ``padding_h``、关闭按钮尺寸。

    antd ``contentPadding`` 是两档（竖直 20 / 水平 24），因此拆成``padding_v`` /
    ``padding_h``；旧的均匀 ``padding`` 覆盖名作为 ``padding_v`` 别名保留。
    """
    return _table("modal", "Modal")[_MEDIUM]


def perf_overlay_metrics() -> Dict[str, int]:
    """PerformanceOverlay 默认：面板宽度 / 内边距、header / FPS 行 / 波动图 / 明细行
    高度、关闭按钮尺寸、停靠边距与阴影范围（无 size 档位）。"""
    return _table("perf_overlay", "PerformanceOverlay")[_MEDIUM]


def drawer_metrics() -> Dict[str, int]:
    """Drawer 默认：``width`` / ``large_width`` 与 body / footer 内边距、header 高度、
    关闭按钮几何（无 size 档位）。"""
    return _table("drawer", "Drawer")[_MEDIUM]


def floating_window_metrics() -> Dict[str, int]:
    """FloatingWindow 几何：偏好/最小尺寸、头尾留白、圆角、边线与缩放热区。"""
    return _table("floating_window", "FloatingWindow")[_MEDIUM]


def notification_metrics() -> Dict[str, int]:
    """Notification 默认：``width``、上 / 下 / 左 padding、图标 / 关闭按钮尺寸、组间距
    （``group_left`` / ``group_right``）、描述行距与关闭按钮内缩（无 size 档位）。

    右侧没有独立 ``padding_right``：文字组右侧让位由 ``group_right`` 派生
    （历史废弃 key ``padding_right`` 作为 ``group_right`` 别名保留，见
    ``COMPONENT_OVERRIDE_ALIASES``）。
    """
    return _table("notification", "Notification")[_MEDIUM]


def message_metrics() -> Dict[str, int]:
    """Message 默认：``top``（无 size 档位）。"""
    return _table("message", "Message")[_MEDIUM]


def tooltip_metrics() -> Dict[str, int]:
    """Tooltip 默认：``padding_v`` / ``padding_h`` / ``min_width``（无 size 档位）。"""
    return _table("tooltip", "Tooltip")[_MEDIUM]


def popover_metrics() -> Dict[str, int]:
    """Popover 默认：``padding_v`` / ``padding_h`` / ``width`` / ``title_gap`` /
    ``divider_gap`` / ``line_spacing``（无 size 档位）。"""
    return _table("popover", "Popover")[_MEDIUM]


def splitter_metrics() -> Dict[str, int]:
    """Splitter 默认：``bar_size`` / ``handle_size`` / ``handle_thickness`` / ``icon_size`` /
    ``button_size``（无 size 档位；compact 主题下除 1px 线宽外按 -2 / -4 收缩）。"""
    return _table("splitter", "Splitter")[_MEDIUM]


def skeleton_metrics() -> Dict[str, int]:
    """Skeleton 默认：``title_height`` / ``row_height`` / ``row_gap`` / ``avatar_size`` /
    ``block_radius``（无 size 档位）。"""
    return _table("skeleton", "Skeleton")[_MEDIUM]


def descriptions_metrics(size: ComponentSize) -> Dict[str, int]:
    """Descriptions 三档：``padding_v`` / ``padding_h`` / ``title_font_size`` /
    ``label_font_size`` / ``content_font_size`` / ``row_gap`` / ``label_gap`` /
    ``label_min_width`` / ``label_reserve``。"""
    return _table("descriptions", "Descriptions")[size]


def statistic_metrics() -> Dict[str, int]:
    """Statistic 默认：``title_font_size`` / ``value_font_size`` / ``gap``（无 size 档位）。"""
    return _table("statistic", "Statistic")[_MEDIUM]


def result_metrics() -> Dict[str, int]:
    """Result 默认：``icon_size`` / ``padding_v`` / ``padding_h`` / ``title_font_size`` /
    ``sub_title_font_size`` / ``gap`` / ``extra_gap``（无 size 档位）。"""
    return _table("result", "Result")[_MEDIUM]


def segmented_metrics(size: ComponentSize) -> Dict[str, int]:
    """Segmented 三档：``height`` / ``padding`` / ``item_padding_x`` / ``item_gap``。"""
    return _table("segmented", "Segmented")[size]


def popconfirm_metrics() -> Dict[str, int]:
    """Popconfirm 默认：``padding_v`` / ``padding_h`` / ``min_width`` / ``max_width`` /
    ``button_gap`` / ``arrow_size`` / ``icon_gap`` / ``desc_gap`` / ``icon_size``（无 size 档位）。"""
    return _table("popconfirm", "Popconfirm")[_MEDIUM]


def table_metrics(size: ComponentSize = _MEDIUM) -> Dict[str, int]:
    """Table 指定档位：``tree_indent`` / ``expand_icon_size`` /
    ``expand_column_padding`` / ``cell_padding_x`` / ``ellipsis_reserve`` /
    ``header_padding_x`` / ``summary_padding_x`` / ``auto_wrap_extra`` /
    ``row_height`` / ``header_height`` / ``expand_arrow_gap`` / ``bar_radius`` /
    ``data_bar_padding`` / ``icon_gap`` / ``icon_slot`` / ``tooltip_slack`` /
    ``progress_bar_height`` / ``expand_caret_width`` /
    ``expand_caret_half_height`` / ``expand_caret_top_offset`` /
    ``sort_indicator_size`` / ``sort_indicator_gap`` /
    ``sort_indicator_arrow_size`` / ``sort_indicator_up_ratio`` /
    ``sort_indicator_down_ratio`` / ``sort_indicator_number_gap`` /
    ``cell_font_size`` / ``header_font_size`` / ``summary_font_size`` /
    ``progress_font_size`` / ``image_placeholder_font_size``（Phase 1
    ComponentToken，字号 Alias 派生）。"""
    return _table("table", "Table")[size]


def tree_select_metrics() -> Dict[str, int]:
    """TreeSelect 默认：``max_height`` / ``panel_padding`` / ``min_width`` /
    ``icon_gap`` / ``tag_gap`` / ``icon_size`` / ``trigger_width``（无 size 档位）。"""
    return _table("tree_select", "TreeSelect")[_MEDIUM]


def cascader_metrics(size: ComponentSize) -> Dict[str, int]:
    """Cascader 三档：触发器 ``height`` / ``font_size`` / ``padding_x`` / ``padding_y`` /
    ``item_height``，面板 ``menu_width`` / ``max_height`` / ``checkbox_size`` /
    ``row_padding_x`` / ``row_gap`` / ``panel_padding`` / ``search_gap`` / ``icon_gap`` /
    ``tag_gap`` / ``icon_size``。"""
    return _table("cascader", "Cascader")[size]


__all__ = [
    "COMPONENT_METRICS_SCHEMA",
    "COMPONENT_METRICS_SCHEMAS",
    "COMPONENT_METRICS_ALIASES",
    "COMPONENT_METRICS_PENDING",
    "COMPONENT_OVERRIDE_ALIASES",
    "METRICS_SCHEMAS",
    "DRAG_THRESHOLD",
    "component_metric_keys",
    "control_metrics",
    "input_number_metrics",
    "text_metrics",
    "tag_metrics",
    "alert_metrics",
    "chart_metrics",
    "card_metrics",
    "divider_metrics",
    "timeline_metrics",
    "steps_metrics",
    "select_metrics",
    "picker_metrics",
    "date_panel_metrics",
    "time_panel_metrics",
    "checkbox_metrics",
    "radio_metrics",
    "switch_metrics",
    "slider_metrics",
    "rate_metrics",
    "progress_metrics",
    "avatar_metrics",
    "pagination_metrics",
    "tabs_metrics",
    "menu_metrics",
    "context_menu_metrics",
    "dropdown_metrics",
    "breadcrumb_metrics",
    "tree_metrics",
    "badge_metrics",
    "scrollbar_metrics",
    "loading_metrics",
    "overlay_metrics",
    "carousel_metrics",
    "empty_metrics",
    "icon_metrics",
    "grid_view_metrics",
    "upload_metrics",
    "console_metrics",
    "button_metrics",
    "collapse_metrics",
    "transfer_metrics",
    "modal_metrics",
    "perf_overlay_metrics",
    "drawer_metrics",
    "floating_window_metrics",
    "notification_metrics",
    "message_metrics",
    "tooltip_metrics",
    "popover_metrics",
    "splitter_metrics",
    "skeleton_metrics",
    "descriptions_metrics",
    "statistic_metrics",
    "result_metrics",
    "segmented_metrics",
    "popconfirm_metrics",
    "cascader_metrics",
    "tree_select_metrics",
    "table_metrics",
    # Phase 1 ComponentToken 解析层
    "build_component_tokens",
    "apply_component_overrides",
    "resolve_component_tokens",
    "input_metrics",
    "button_tokens",
    "input_tokens",
    "card_tokens",
    "table_tokens",
    "select_tokens",
]
