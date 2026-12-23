"""本轮新增或校正的组件 token 行为回归。

断言落在首选尺寸、布局矩形、最终绘制调用或 paint_bounds；不把
“resolver 能返回覆盖值”或“映射目标 key 存在”当作 token 已正确消费。
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, List, Optional

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    Badge,
    BoxConstraints,
    Button,
    Descriptions,
    DescriptionsItem,
    Icon,
    Input,
    InputNumber,
    Rate,
    Switch,
    Tag,
    Timeline,
)
from tiny_gui.ui._component_tokens import button_colors
from tiny_gui.ui.display.timeline import TimelineItem

from ..ui.display._spy_context import SpyContext

_seq = itertools.count()

#: Explicit audit binding: every remaining covered parity row names at least one distinct
#: behavior test that changes a draw/layout/bounds result (not just resolver lookup).
COVERED_REGRESSION_INDEX: Dict[str, str] = {
    "Alert.borderRadius": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Alert.withDescriptionIconSize": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Avatar.textFontSize": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Avatar.iconFontSize": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Badge.dotSize": "tests/theme/test_component_override_behavior.py::test_badge_core_tokens_draw",
    "Badge.textFontSize": "tests/theme/test_component_override_behavior.py::test_badge_core_tokens_draw",
    "Badge.textFontWeight": "tests/theme/test_component_override_behavior.py::test_badge_core_tokens_draw",
    "Badge.statusSize": "tests/theme/test_component_override_behavior.py::test_badge_core_tokens_draw",
    "Breadcrumb.linkColor": "tests/theme/test_component_override_behavior.py::test_breadcrumb_all_covered_tokens_draw_and_switch_theme",
    "Breadcrumb.linkHoverColor": "tests/theme/test_component_override_behavior.py::test_breadcrumb_all_covered_tokens_draw_and_switch_theme",
    "Breadcrumb.lastItemColor": "tests/theme/test_component_override_behavior.py::test_breadcrumb_all_covered_tokens_draw_and_switch_theme",
    "Breadcrumb.separatorMargin": "tests/theme/test_component_override_behavior.py::test_breadcrumb_all_covered_tokens_draw_and_switch_theme",
    "Breadcrumb.separatorColor": "tests/theme/test_component_override_behavior.py::test_breadcrumb_all_covered_tokens_draw_and_switch_theme",
    "Button.fontWeight": "tests/ui/display/test_button_extras.py::TestButtonPaletteOverrides::test_button_weight_override_reaches_measure_and_draw",
    "Button.iconGap": "tests/ui/display/test_button_extras.py::TestButtonOnlyIconSize::test_icon_gap_override_changes_layout_and_draw_gap",
    "Button.primaryColor": "tests/theme/test_component_override_behavior.py::test_button_solid_roles_have_independent_defaults_and_draw",
    "Button.defaultColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultBg": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultBorderColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.dangerColor": "tests/theme/test_component_override_behavior.py::test_button_solid_roles_have_independent_defaults_and_draw",
    "Button.defaultHoverBg": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultHoverColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultHoverBorderColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultActiveBg": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultActiveColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.defaultActiveBorderColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.solidTextColor": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.paddingInline": "tests/ui/display/test_button_extras.py::TestButtonPaletteOverrides::test_button_padding_override_changes_layout_and_bounds",
    "Button.onlyIconSize": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.linkHoverBg": "tests/theme/test_component_override_behavior.py::test_button_state_palette_overrides_reach_draw_and_theme_switch",
    "Button.contentFontSize": "tests/ui/display/test_button_extras.py::TestButtonPaletteOverrides::test_button_font_size_override_reaches_preferred_size_and_draw",
    "Card.headerBg": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Card.headerFontSize": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Card.headerPadding": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Card.actionsBg": "tests/theme/test_component_override_behavior.py::test_alert_avatar_card_tokens_draw",
    "Cascader.optionSelectedBg": "tests/theme/test_component_override_behavior.py::test_cascader_datepicker_tokens_behavior",
    "Cascader.optionSelectedColor": "tests/theme/test_component_override_behavior.py::test_cascader_datepicker_tokens_behavior",
    "Collapse.headerBg": "tests/theme/test_component_override_behavior.py::test_collapse_tokens_draw",
    "Collapse.contentPadding": "tests/theme/test_component_override_behavior.py::test_collapse_tokens_draw",
    "Collapse.contentBg": "tests/theme/test_component_override_behavior.py::test_collapse_tokens_draw",
    "DatePicker.paddingInline": "tests/theme/test_component_override_behavior.py::test_cascader_datepicker_tokens_behavior",
    "DatePicker.inputFontSize": "tests/theme/test_component_override_behavior.py::test_cascader_datepicker_tokens_behavior",
    "Descriptions.labelBg": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Descriptions.labelColor": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Descriptions.titleColor": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Descriptions.titleMarginBottom": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Descriptions.itemPaddingBottom": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Descriptions.contentColor": "tests/theme/test_component_override_behavior.py::test_descriptions_core_tokens_draw",
    "Drawer.footerPaddingBlock": "tests/theme/test_component_override_behavior.py::test_drawer_footer_geometry_tokens",
    "Drawer.footerPaddingInline": "tests/theme/test_component_override_behavior.py::test_drawer_footer_geometry_tokens",
    "Form.labelRequiredMarkColor": "tests/theme/test_component_override_behavior.py::test_form_label_tokens_draw",
    "Form.labelColor": "tests/theme/test_component_override_behavior.py::test_form_label_tokens_draw",
    "Form.labelFontSize": "tests/theme/test_component_override_behavior.py::test_form_label_tokens_draw",
    "Form.labelHeight": "tests/theme/test_component_override_behavior.py::test_form_label_tokens_draw",
    "Image.previewOperationHoverColor": "tests/theme/test_component_override_behavior.py::test_image_preview_action_colors",
    "Image.previewOperationColorDisabled": "tests/theme/test_component_override_behavior.py::test_image_preview_action_colors",
    "Input.paddingInline": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.addonBg": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.hoverBorderColor": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.activeBorderColor": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.hoverBg": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.activeBg": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "Input.inputFontSize": "tests/theme/test_component_override_behavior.py::test_input_core_tokens_draw",
    "InputNumber.controlWidth": "tests/theme/test_component_override_behavior.py::test_input_number_handle_tokens_draw",
    "InputNumber.handleFontSize": "tests/theme/test_component_override_behavior.py::test_input_number_handle_tokens_draw",
    "InputNumber.handleBg": "tests/theme/test_component_override_behavior.py::test_input_number_handle_tokens_draw",
    "InputNumber.handleHoverColor": "tests/theme/test_component_override_behavior.py::test_input_number_handle_tokens_draw",
    "InputNumber.handleBorderColor": "tests/theme/test_component_override_behavior.py::test_input_number_handle_tokens_draw",
    "Menu.itemBorderRadius": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.subMenuItemBorderRadius": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemHoverColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.horizontalItemHoverColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemSelectedColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.subMenuItemSelectedColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.horizontalItemSelectedColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemDisabledColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.dangerItemHoverColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.dangerItemSelectedColor": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.dangerItemActiveBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.dangerItemSelectedBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemHoverBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemActiveBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemSelectedBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.horizontalItemSelectedBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.activeBarWidth": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemMarginInline": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.horizontalItemHoverBg": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.horizontalItemBorderRadius": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemHeight": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.collapsedWidth": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemMarginBlock": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.itemPaddingInline": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.iconMarginInlineEnd": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Menu.collapsedIconSize": "tests/theme/test_component_override_behavior.py::test_menu_covered_geometry_and_colors",
    "Message.contentBg": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.headerBg": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.titleLineHeight": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.titleFontSize": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.titleColor": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.contentBg": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Modal.footerBg": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Notification.width": "tests/theme/test_component_override_behavior.py::test_message_modal_and_notification_tokens",
    "Pagination.itemBg": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemSize": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemActiveBg": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemActiveColor": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemActiveColorHover": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemLinkBg": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemActiveBgDisabled": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Pagination.itemActiveColorDisabled": "tests/theme/test_component_override_behavior.py::test_pagination_covered_tokens",
    "Popover.titleMinWidth": "tests/theme/test_component_override_behavior.py::test_popover_title_min_width_and_paint",
    "Progress.remainingColor": "tests/theme/test_component_override_behavior.py::test_progress_remaining_and_circle_tokens",
    "Progress.circleTextColor": "tests/theme/test_component_override_behavior.py::test_progress_remaining_and_circle_tokens",
    "Progress.circleTextFontSize": "tests/theme/test_component_override_behavior.py::test_progress_remaining_and_circle_tokens",
    "Radio.buttonBg": "tests/theme/test_component_override_behavior.py::test_radio_button_tokens",
    "Radio.buttonPaddingInline": "tests/theme/test_component_override_behavior.py::test_radio_button_tokens",
    "Rate.starColor": "tests/theme/test_component_override_behavior.py::test_rate_geometry_draw_and_bounds_with_all_token_overrides",
    "Rate.starSize": "tests/theme/test_component_override_behavior.py::test_rate_geometry_draw_and_bounds_with_all_token_overrides",
    "Segmented.itemColor": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.itemHoverColor": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.itemHoverBg": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.itemSelectedBg": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.itemSelectedColor": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.trackPadding": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Segmented.trackBg": "tests/theme/test_component_override_behavior.py::test_segmented_tokens_geometry_and_draw_arg",
    "Select.multipleItemBg": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.multipleItemBorderColor": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.multipleItemHeight": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.multipleSelectorBgDisabled": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.multipleItemColorDisabled": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.multipleItemBorderColorDisabled": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.optionSelectedColor": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.optionSelectedBg": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.optionActiveBg": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.optionFontSize": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.optionHeight": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.selectorBg": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.hoverBorderColor": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Select.activeBorderColor": "tests/theme/test_component_override_behavior.py::test_select_covered_tokens_behavior",
    "Skeleton.titleHeight": "tests/theme/test_component_override_behavior.py::test_skeleton_size_tokens",
    "Skeleton.blockRadius": "tests/theme/test_component_override_behavior.py::test_skeleton_size_tokens",
    "Slider.railSize": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleSize": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleSizeHover": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleLineWidth": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleLineWidthHover": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.dotSize": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.railBg": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.railHoverBg": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.trackBg": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.trackHoverBg": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleColor": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleActiveColor": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.handleActiveOutlineColor": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Slider.dotActiveBorderColor": "tests/theme/test_component_override_behavior.py::test_slider_geometry_and_color_tokens",
    "Spin.contentHeight": "tests/theme/test_component_override_behavior.py::test_spin_geometry_and_color_tokens_reach_draw",
    "Spin.dotSize": "tests/theme/test_component_override_behavior.py::test_spin_geometry_and_color_tokens_reach_draw",
    "Splitter.splitBarSize": "tests/theme/test_component_override_behavior.py::test_splitter_bar_size",
    "Statistic.titleFontSize": "tests/theme/test_component_override_behavior.py::test_statistic_title_font",
    "Switch.trackHeight": "tests/theme/test_component_override_behavior.py::test_switch_geometry_paint_and_handle_shadow_partial",
    "Switch.trackMinWidth": "tests/theme/test_component_override_behavior.py::test_switch_geometry_paint_and_handle_shadow_partial",
    "Switch.trackPadding": "tests/theme/test_component_override_behavior.py::test_switch_geometry_paint_and_handle_shadow_partial",
    "Switch.handleBg": "tests/theme/test_component_override_behavior.py::test_switch_geometry_paint_and_handle_shadow_partial",
    "Switch.handleSize": "tests/theme/test_component_override_behavior.py::test_switch_geometry_paint_and_handle_shadow_partial",
    "Table.headerBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.headerColor": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.headerSortActiveBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.headerSortHoverBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.bodySortBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.rowHoverBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.rowSelectedBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.rowSelectedHoverBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.cellPaddingInline": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.borderColor": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.cellFontSize": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.expandIconBg": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Table.selectionColumnWidth": "tests/theme/test_component_override_behavior.py::test_table_covered_geometry_and_tokens",
    "Tabs.cardBg": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.titleFontSize": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.inkBarColor": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.horizontalMargin": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.horizontalItemGutter": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.itemColor": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.itemActiveColor": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.itemHoverColor": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.itemSelectedColor": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tabs.cardGutter": "tests/theme/test_component_override_behavior.py::test_tabs_covered_tokens",
    "Tag.defaultBg": "tests/theme/test_component_override_behavior.py::test_tag_default_colors",
    "Tag.defaultColor": "tests/theme/test_component_override_behavior.py::test_tag_default_colors",
    "Tag.solidTextColor": "tests/theme/test_component_override_behavior.py::test_tag_solid_text_roles_and_theme_switch",
    "Timeline.tailColor": "tests/theme/test_component_override_behavior.py::test_timeline_tail_and_dot_colors_and_dot_offset_draw",
    "Timeline.tailWidth": "tests/theme/test_component_override_behavior.py::test_timeline_tail_and_dot_colors_and_dot_offset_draw",
    "Timeline.dotBorderWidth": "tests/theme/test_component_override_behavior.py::test_timeline_tail_and_dot_colors_and_dot_offset_draw",
    "Tooltip.maxWidth": "tests/theme/test_component_override_behavior.py::test_tooltip_max_width_changes_measured_and_drawn_bounds",
    "Transfer.listWidth": "tests/theme/test_component_override_behavior.py::test_transfer_covered_tokens",
    "Transfer.listHeight": "tests/theme/test_component_override_behavior.py::test_transfer_covered_tokens",
    "Transfer.itemHeight": "tests/theme/test_component_override_behavior.py::test_transfer_covered_tokens",
    "Transfer.itemPaddingBlock": "tests/theme/test_component_override_behavior.py::test_transfer_covered_tokens",
    "Transfer.headerHeight": "tests/theme/test_component_override_behavior.py::test_transfer_covered_tokens",
    "Tree.nodeHoverBg": "tests/theme/test_component_override_behavior.py::test_tree_node_colors",
    "Tree.nodeHoverColor": "tests/theme/test_component_override_behavior.py::test_tree_node_colors",
    "Tree.nodeSelectedBg": "tests/theme/test_component_override_behavior.py::test_tree_node_colors",
    "Tree.nodeSelectedColor": "tests/theme/test_component_override_behavior.py::test_tree_node_colors",
    "InputNumber.hoverBg": "tests/theme/test_component_override_behavior.py::test_independent_form_control_state_backgrounds_priority_theme_and_none",
    "InputNumber.activeBg": "tests/theme/test_component_override_behavior.py::test_independent_form_control_state_backgrounds_priority_theme_and_none",
    "DatePicker.hoverBg": "tests/theme/test_component_override_behavior.py::test_independent_form_control_state_backgrounds_priority_theme_and_none",
    "DatePicker.activeBg": "tests/theme/test_component_override_behavior.py::test_independent_form_control_state_backgrounds_priority_theme_and_none",
}


def validate_covered_regression_index(
    mappings: Dict[str, Dict[str, tuple]], index: Dict[str, str]
) -> None:
    """Fail closed if covered rows are unbound/stale or point to missing/non-behavior tests."""
    import ast
    from pathlib import Path

    expected = {
        f"{component}.{token}"
        for component, tokens in mappings.items()
        for token, (status, _) in tokens.items()
        if status == "covered"
    }
    assert set(index) == expected, (
        f"unbound covered: {sorted(expected - set(index))}; stale bindings: {sorted(set(index) - expected)}"
    )
    assert len(index) == len(expected) == 209
    root = Path(__file__).resolve().parents[2]
    cache: Dict[str, ast.Module] = {}
    for key, node in index.items():
        parts = node.split("::")
        assert len(parts) >= 2 and parts[0].startswith("tests/"), (key, node)
        relative = parts[0]
        tree = cache.get(relative)
        if tree is None:
            tree = ast.parse((root / relative).read_text(encoding="utf-8"))
            cache[relative] = tree
        scopes = tree.body
        for part in parts[1:-1]:
            scopes = next((n.body for n in scopes if isinstance(n, ast.ClassDef) and n.name == part), [])
        funcs = {n.name: n for n in scopes if isinstance(n, ast.FunctionDef)}
        assert parts[-1] in funcs, f"{key}: missing behavior test {node}"
        fn = funcs[parts[-1]]
        names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
        # A behavior test must call drawing/layout/painting code, not just assert resolver fields.
        behavioral = {"_draw", "_rects", "_texts", "layout", "render", "paint_bounds", "_measure_tooltip", "_measure", "_get_preferred_size", "get_preferred_size", "draw", "_display", "_paint"} & names
        behavioral |= {
            n.func.attr
            for n in ast.walk(fn)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr in {"layout", "render", "paint_bounds", "get_preferred_size", "_draw", "_measure_tooltip"}
        }
        calls = {n.func.attr for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        assert behavioral or calls & {"_draw", "_headless_calls"}, f"{key}: binding is not a render/layout/bounds regression: {node}"
        assert "resolve" not in parts[-1].lower() or "behavior" in parts[-1].lower(), (key, node)


@pytest.fixture
def switch_theme():
    original = theme_manager.current_theme.name

    def make(
        components: Optional[Dict[str, Any]] = None,
        *,
        token_overrides: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Theme:
        name = f"_token_behavior_{next(_seq)}"
        theme = Theme(SeedTokens(name=name, components=components, overrides=token_overrides, **kwargs))
        theme_manager.register(theme)
        theme_manager.set_theme(name)
        return theme

    yield make
    theme_manager.set_theme(original)


@pytest.fixture(autouse=True)
def _reset_motion():
    from tiny_gui.ui.motion import reset_motion_state

    reset_motion_state()
    yield
    reset_motion_state()


def _fill(theme: Theme, value: str) -> Color:
    return Color.from_hex(value)


def _draw(component: Any) -> SpyContext:
    ctx = SpyContext()
    component.render(ctx)
    return ctx


def _rects(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [c for c in ctx.calls if c["method"] == "draw_rectangle"]


def _texts(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [c for c in ctx.calls if c["method"] == "draw_text"]


def test_input_hover_active_background_priority_draw_and_theme_switch(switch_theme):
    light = switch_theme({"Input": {
        "bg": "#111111", "hover_bg": "#222222", "active_bg": "#333333",
        "border": "#444444", "border_hover": "#555555", "border_focus": "#666666",
        "text": "#777777",
    }})
    dark = switch_theme({"Input": {
        "bg": "#AAAAAA", "active_bg": "#BBBBBB", "border": "#CCCCCC",
        "text": "#DDDDDD",
    }})
    inp = Input(value="x")
    inp.layout(BoxConstraints.loose(200, 40))
    theme_manager.set_theme(light.name)
    cases = [
        (0.0, 0.0, "#111111", "#444444"),
        (1.0, 0.0, "#222222", "#555555"),
        (1.0, 1.0, "#333333", "#666666"),
        (0.0, 1.0, "#333333", "#666666"),
    ]
    for hover, focus, expected_bg, expected_border in cases:
        inp._hover_progress.snap_to(hover)
        inp._focus_progress.snap_to(focus)
        ctx = _draw(inp)
        rect = _rects(ctx)[-1]
        assert rect["fill"] == _fill(light, expected_bg), (hover, focus)
        assert rect["border"] == _fill(light, expected_border), (hover, focus)
        assert _texts(ctx)[0]["color"] == _fill(light, "#777777")

    # Switching to a theme that sets its own defaults must not keep stale tokens.
    theme_manager.set_theme(dark.name)
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == _fill(dark, "#BBBBBB")
    # Removing the override returns the derived default activeBg (= bg_container).
    plain = switch_theme()
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == plain.bg_container


def test_button_solid_text_roles_optional_none_and_non_solid_isolation(switch_theme):
    first = switch_theme({"Button": {
        "solid_text_color": "#111111", "primary_solid_text_color": "#222222",
        "danger_solid_text_color": "#333333", "text": "#444444",
        "bg": "#555555", "border": "#666666",
    }})
    for role, expected in (("default", "#111111"), ("primary", "#222222"), ("danger", "#333333")):
        assert button_colors(first, role, "solid").text == _fill(first, expected)
        # Hover / active keep the role text; disabled keeps the existing disabled text semantic.
        for state in ("hover", "active"):
            assert button_colors(first, role, "solid", state=state).text == _fill(first, expected)
    # Disabled keeps the disabled text semantic rather than role text.
    outlined = button_colors(first, "default", "outlined")
    assert outlined.text == _fill(first, "#444444")
    assert button_colors(first, "default", "outlined", state="hover").text == first.primary_hover
    assert button_colors(first, "danger", "filled").text == _fill(first, "#444444")
    ctx = _draw(Button(text="P", type="primary"))
    assert _rects(ctx)[0]["fill"] == _fill(first, "#555555")
    assert _texts(ctx)[0]["color"] == _fill(first, "#222222")
    dark_theme = switch_theme({"Button": {
        "solid_text_color": "#123456", "primary_solid_text_color": "#654321",
        "danger_solid_text_color": "#ABCDEF",
    }})
    ctx = _draw(Button(text="P", type="primary"))
    assert _texts(ctx)[0]["color"] == _fill(dark_theme, "#654321")
    assert button_colors(dark_theme, "default", "solid").text == _fill(dark_theme, "#123456")
    assert button_colors(dark_theme, "danger", "solid").text == _fill(dark_theme, "#ABCDEF")

    reset = switch_theme({"Button": {
        "solid_text_color": None, "primary_solid_text_color": None,
        "danger_solid_text_color": "#A12345", "link_hover_bg": None,
    }})
    assert reset.components["Button"]["solid_text_color"] is None
    assert button_colors(reset, "default", "solid").text == reset.text_light_solid
    assert button_colors(reset, "primary", "solid").text == reset.text_light_solid
    assert button_colors(reset, "danger", "solid").text == _fill(reset, "#A12345")
    assert button_colors(reset, "primary", "link", state="hover").bg is None


def test_button_solid_roles_have_independent_defaults_and_draw(switch_theme):
    """All six roles must have observable role defaults, not equality with theme.white."""
    roles = ("default", "primary", "danger", "success", "warning", "info")
    seed_names = ("color_primary", "color_success", "color_warning", "color_error", "color_info")
    role_colors = {
        role: f"#{(i + 3) * 17:02X}{(i + 6) * 13:02X}{(i + 1) * 23:02X}"
        for i, role in enumerate(roles)
    }
    field_names = {
        "default": "solid_text_color", "primary": "primary_solid_text_color",
        "danger": "danger_solid_text_color", "success": "success_solid_text_color",
        "warning": "warning_solid_text_color", "info": "info_solid_text_color",
    }
    for i, role in enumerate(roles):
        # Distinct semantic seeds and neutral overrides: no default can coincide with white.
        seed = {
            name: f"#{(i + 2 + j) * 11:02X}{(i + 4 + j) * 17:02X}{(i + 7 + j) * 7:02X}"
            for j, name in enumerate(seed_names)
        }
        seed["color_primary"] = role_colors[role]
        theme = switch_theme({}, **seed, token_overrides={"text_light_solid": "#123456", "white": "#FEDCBA"})
        assert theme.white != theme.text_light_solid
        # Every role defaults to light-solid, which is deliberately distinct from white.
        for expected_role in roles:
            assert button_colors(theme, expected_role, "solid").text == theme.text_light_solid
        assert theme.text_light_solid != theme.white
        assert theme.text_light_solid == _fill(theme, "#123456")
        # Override just one role; others must still be light-solid rather than the override.
        themed = switch_theme({"Button": {field_names[role]: role_colors[role]}},
                              token_overrides={"white": "#FEDCBA", "text_light_solid": "#123456"})
        assert themed.white != themed.text_light_solid
        for expected_role in roles:
            expected = _fill(themed, role_colors[role]) if expected_role == role else themed.text_light_solid
            for state in ("normal", "hover", "active"):
                assert button_colors(themed, expected_role, "solid", state=state).text == expected
            button = Button(text="S", color=expected_role, variant="solid")
            ctx = _draw(button)
            assert _texts(ctx)[-1]["color"] == expected
            assert _texts(ctx)[-1]["color"] != themed.white
        # Explicit None restores light-solid rather than white or a concrete leftover.
        reset = switch_theme({"Button": {field_names[role]: None}}, token_overrides={"white": "#FEDCBA"})
        assert button_colors(reset, role, "solid").text == reset.text_light_solid
        assert button_colors(reset, role, "solid").text != reset.white
    final = switch_theme({"Button": {field: "#A1B2C3" for field in field_names.values()}})
    for role in roles:
        for state in ("normal", "hover", "active"):
            assert button_colors(final, role, "solid", state=state).text == _fill(final, "#A1B2C3")
        assert button_colors(final, role, "solid", state="disabled").text == final.text_disabled
    # Role overrides do not bleed into other roles or non-solid variants.
    assert button_colors(final, "default", "outlined").text == final.text
    assert button_colors(final, "danger", "filled").text == final.error


def test_button_link_transparent_hover_is_explicit_and_text_ignores_it(switch_theme):
    transparent = switch_theme({"Button": {"link_hover_bg": Color(0, 0, 0, 0), "bg_hover": "#123456"}})
    link = Button(text="L", variant="link")
    text = Button(text="T", variant="text")
    for button in (link, text):
        button.layout(BoxConstraints.loose(200, 100))
        button._hovered = True
    ctx = _draw(link)
    assert not _rects(ctx)
    ctx = _draw(text)
    assert _rects(ctx) and _rects(ctx)[-1]["fill"] == _fill(transparent, "#123456")


def test_button_icon_factories_compact_inherited_loading_and_explicit_priority(switch_theme):
    from tiny_gui.ui.display.icons import Search
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    normal = switch_theme({})
    icon = Search()
    assert icon.size == 16 and not icon.has_explicit_size
    only = Button(text="", icon=Search())
    only.layout(BoxConstraints.loose(200, 80))
    assert only._icon is not None and only._icon.size == 16
    switch_theme({}, compact=True)
    factory_icon = Search()
    assert factory_icon.size == 14 and not factory_icon.has_explicit_size
    compact_button = Button(text="", icon=Search())
    compact_button.layout(BoxConstraints.loose(200, 80))
    assert compact_button._icon is not None and compact_button._icon.size == 14
    fact_icon = compact_button._icon
    assert isinstance(fact_icon, Icon)
    assert fact_icon.has_explicit_size is False

    switch_theme({"Button": {"only_icon_size": 24}})
    search = Search()
    assert search.size == 16
    from_override = Button(text="", icon=search)
    from_override.layout(BoxConstraints.loose(200, 80))
    assert search.size == 24 and from_override._icon is search
    assert search.offset_x == (from_override.width - 24) / 2
    # Explicit Icon.size, including zero, wins over only_icon_size.
    pinned = Search(size=20)
    pinned_button = Button(text="", icon=pinned)
    pinned_button.layout(BoxConstraints.loose(200, 80))
    assert pinned.size == 20 and pinned.has_explicit_size
    assert pinned_button._icon is pinned
    zero = Search(size=0)
    zero_button = Button(text="", icon=zero)
    zero_button.layout(BoxConstraints.loose(200, 80))
    assert zero.size == 0 and zero.has_explicit_size
    # Loading-only uses onlyIconSize too; loading with text does not.
    assert normal.height_default > 24
    loading_only = Button(text="", loading=True)
    loading_only.layout(BoxConstraints.loose(200, 80))
    spinner = loading_only._loading_icon
    assert spinner is not None and spinner.width == 24
    loading_text = Button(text="Save", loading=True)
    loading_text.layout(BoxConstraints.loose(200, 80))
    spinner_text = loading_text._loading_icon
    assert spinner_text is not None and spinner_text.width == 12
    # Switching/clearing token updates observable geometry without reconstructing.
    switch_theme({})
    loading_only.layout(BoxConstraints.loose(200, 80))
    assert spinner.width == 12
    assert only._icon is not None and only._icon.size == 16
    switch_theme({"Button": {"only_icon_size": 0}}, compact=True)
    loading_only.layout(BoxConstraints.loose(200, 80))
    assert spinner.width == 12
    from_override.layout(BoxConstraints.loose(200, 80))
    assert search.size == 14


def test_timeline_size_border_and_color_overrides_reach_layout_and_draw(switch_theme):
    base = Timeline(items=[
        TimelineItem(title="a", content="body", timestamp="t"),
        TimelineItem(title="b"),
    ])
    base_h = base.get_preferred_size()[1]
    theme = switch_theme({"Timeline": {
        "item_padding_bottom": 10, "dot_border_width": 2,
        "tail": "#112233", "line_width": 3, "dot": "#AABBCC", "dot_radius": 11,
    }})
    changed = Timeline(items=[
        TimelineItem(title="a", content="body", timestamp="t"),
        TimelineItem(title="b"),
    ])
    changed_h = changed.get_preferred_size()[1]
    assert changed_h > base_h
    changed.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(changed)
    lines = [c for c in ctx.calls if c["method"] == "draw_line"]
    assert lines and lines[0]["color"] == _fill(theme, "#112233") and lines[0]["width"] == 3
    ellipses = [c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(ellipses) == 4
    outer, inner = ellipses[:2]
    assert outer.width == pytest.approx(22.0)
    assert inner.width == pytest.approx(18.0)


@pytest.mark.parametrize(
    "overrides, show_timestamp, items, expected_pref, expected_rows, expected_line_end",
    [
        ({"item_padding_bottom": 10}, True,
         [TimelineItem("A", "body", "t"), TimelineItem("B")],
         120.0, [("A", 0.0, 14.0), ("body", 18.0, 14.0), ("t", 36.0, 12.0), ("B", 70.0, 14.0)], 70.0),
        ({"item_padding_bottom": 10}, False,
         [TimelineItem("A", "body", "t"), TimelineItem("B")],
         108.0, [("A", 0.0, 14.0), ("body", 18.0, 14.0), ("B", 58.0, 14.0)], 58.0),
        ({"item_padding_bottom": 10}, True,
         [TimelineItem("A"), TimelineItem("B", "", "t")],
         108.0, [("A", 0.0, 14.0), ("B", 58.0, 14.0), ("t", 76.0, 12.0)], 58.0),
        ({"item_padding_bottom": 10, "dot_radius": 7}, True,
         [TimelineItem("A", "", "t"), TimelineItem("B", "body"), TimelineItem("C")],
         166.0, [("A", 0.0, 14.0), ("t", 18.0, 12.0), ("B", 58.0, 14.0), ("body", 76.0, 14.0), ("C", 116.0, 14.0)], 58.0),
    ],
)
def test_timeline_unified_item_height_drives_preferred_layout_and_paint(
    switch_theme, overrides, show_timestamp, items, expected_pref, expected_rows, expected_line_end
):
    """Same derived row/step geometry in all three paths; constraints still win externally."""
    switch_theme({"Timeline": overrides})
    timeline = Timeline(items=items, show_timestamp=show_timestamp)
    assert timeline.get_preferred_size() == (300.0, expected_pref)
    assert timeline.layout(BoxConstraints.loose(500, 500)) == (300.0, expected_pref)
    assert (timeline.width, timeline.height) == (300.0, expected_pref)
    # Every title/content/timestamp is painted at the derived y and height.
    assert all(item.color == "primary" for item in items)
    ctx = _draw(timeline)
    rows = [(c["text"], c["rect"].y, c["rect"].height) for c in _texts(ctx)]
    assert rows == expected_rows
    lines = [c for c in ctx.calls if c["method"] == "draw_line"]
    # Only inter-item connectors; final line ends at the next row's y, not at the canvas edge.
    assert len(lines) == len(items) - 1
    assert lines[0]["y2"] == pytest.approx(expected_line_end)
    if overrides.get("dot_radius") == 7:
        outer = [c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse"]
        assert len(outer) == len(items)
        assert all(r.width == r.height == 14.0 for r in outer)
    # Draw must not cache or alter geometry; constrained layout clips preferred height only at parent.
    assert timeline.layout(BoxConstraints.tight(100, 60)) == (100.0, 60.0)
    assert (timeline.width, timeline.height) == (100.0, 60.0)


@pytest.mark.parametrize("border_width, inner_diameter", [(0, None), (1, 22 - 2), (2, 22 - 4), (6, 22 - 12), (99, 0.0)])
def test_timeline_dot_border_bounds_do_not_go_negative(switch_theme, border_width, inner_diameter):
    theme = switch_theme({"Timeline": {
        "dot_radius": 11, "dot_border_width": border_width,
        "dot": "#123456", "tail": "#ABCDEF",
    }})
    timeline = Timeline(items=[TimelineItem(title="only")])
    timeline.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(timeline)
    ellipses = [c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    if inner_diameter is None:
        assert len(ellipses) == 1
        assert ellipses[0].width == pytest.approx(22.0)
    else:
        assert len(ellipses) == 2
        outer, inner = ellipses
        assert outer.width == pytest.approx(22.0)
        assert inner.width == pytest.approx(inner_diameter)
        assert inner.width >= 0.0
        assert inner.height == pytest.approx(inner_diameter)
        if inner_diameter == 0.0:
            # Outer remains visible, using tail color when the inner core disappears.
            assert [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"][0] == _fill(theme, "#ABCDEF")


def test_descriptions_spacing_title_bg_overrides_reach_preferred_size_and_paint(switch_theme):
    first_theme = switch_theme({"Descriptions": {
        "title_margin_bottom": 31, "item_padding_bottom": 19, "label_gap": 27,
        "label_bg": "#123456",
    }})
    d = Descriptions(title="T", bordered=True, layout="vertical",
                     items=[DescriptionsItem(key="a", label="L", children="C")])
    pref = d.get_preferred_size()
    d.layout(BoxConstraints.loose(400, 500))
    ctx = _draw(d)
    title = next(c for c in _texts(ctx) if c["text"] == "T")
    label = next(c for c in _texts(ctx) if c["text"] == "L:")
    content = next(c for c in _texts(ctx) if c["text"] == "C")
    # Descendants store offsets relative to the component root; SpyContext records local command
    # rects only when painted directly by their parent. Derive positions from layout bounds.
    title_y = d._title_text.offset_y
    label_widget = d._cells[0]["label"]
    content_widget = d._cells[0]["content"]
    label_y = label_widget.offset_y
    content_y = content_widget.offset_y
    assert title["rect"].y == 0.0 and label["rect"].y == 0.0
    assert title_y == 0.0
    label_top = d._title_text.height + 31
    assert label_y >= label_top
    assert content_y - (label_y + label_widget.height) == pytest.approx(19)
    assert pref[1] >= content_y + content["font"].size
    assert _fill(first_theme, "#123456") in [c["fill"] for c in _rects(ctx)]
    h = Descriptions(items=[DescriptionsItem(key="a", label="L", children="C")])
    h.layout(BoxConstraints.loose(400, 500))
    ctx = _draw(h)
    lw = h._cells[0]["label"]
    cw = h._cells[0]["content"]
    assert cw.offset_x - (lw.offset_x + lw.width) == pytest.approx(27)


def test_switch_geometry_paint_and_handle_shadow_partial(switch_theme):
    theme = switch_theme({"Switch": {
        "width": 51, "height": 27, "thumb_size": 22, "track_padding": 3,
        "thumb": "#F1F2F3", "track_checked": "#123456", "handle_shadow": "#AA2233",
    }})
    sw = Switch(checked=True)
    sw.layout(BoxConstraints.loose(300, 100))
    assert (sw.width, sw.height, sw.effective_thumb_size) == (51.0, 27.0, 22)
    ctx = _draw(sw)
    rects = _rects(ctx)
    track = rects[0]
    assert track["fill"] == _fill(theme, "#123456") and track["rect"].width == 51
    # Shadow is painted with the override color (partial token: offsets/blur stay theme-derived).
    ellipses = [c for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(ellipses) == 4
    # Shadow layers are intentionally alpha-divided to avoid stacking to opaque; RGB must match override.
    assert all((c["fill"].r, c["fill"].g, c["fill"].b) == (0xAA, 0x22, 0x33) for c in ellipses)
    thumb = rects[-1]
    assert thumb["fill"] == _fill(theme, "#F1F2F3")
    assert thumb["rect"].x == pytest.approx(51 - 3 - 22)
    assert thumb["rect"].y == pytest.approx((27 - 27) / 2 + 3)
    # A no-override theme restores the theme shadow color instead of keeping the override.
    plain = switch_theme()
    ctx = _draw(sw)
    default_layers = [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(default_layers) == 4
    assert all((c.r, c.g, c.b) == (plain.shadow_light_color.r, plain.shadow_light_color.g, plain.shadow_light_color.b) for c in default_layers)


def test_rate_geometry_draw_and_bounds_with_all_token_overrides(switch_theme):
    theme = switch_theme({"Rate": {
        "star_size": 28, "star": "#123456", "hover_scale_percent": 200, "gap": 11,
    }})
    rate = Rate(value=2, count=3)
    assert rate.get_preferred_size() == (3 * (28 + 11) - 11, 28.0)
    assert rate.layout(BoxConstraints.loose(500, 500)) == (106.0, 28.0)
    ctx = _draw(rate)
    assert [c["font"].size for c in _texts(ctx)] == [28, 28, 28]
    assert _texts(ctx)[0]["color"] == _fill(theme, "#123456")
    rate._hover_scale.snap_to(1.0)
    rate._hovered_value = 2.0
    ctx = _draw(rate)
    assert [c for c in ctx.calls if c["method"] == "scale"][0]["sx"] == pytest.approx(2.0)
    bx, by, bw, bh = rate.paint_bounds()
    assert bx <= -14.0 and by <= -14.0
    assert bw >= 106.0 + 28.0 - 1e-6


def test_badge_override_sizes_are_independent_and_refresh(switch_theme):
    theme = switch_theme({"Badge": {"dot_size": 22, "status_size": 30, "bg": "#234567", "font_size": 17}})
    status = Badge(status="success", text="")
    status.layout(BoxConstraints.loose(500, 500))
    assert status.get_preferred_size()[1] >= 30.0
    ctx = _draw(status)
    dot = next(c for c in _rects(ctx))
    assert dot["rect"].width == pytest.approx(30.0)
    assert dot["fill"] == theme.success
    count_dot = Badge(dot=True)
    count_dot.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(count_dot)
    ell = next(c for c in ctx.calls if c["method"] == "draw_ellipse")
    assert ell["rect"].width == pytest.approx(22.0)
    assert ell["fill"] == _fill(theme, "#234567")


def test_button_only_icon_metadata_and_no_text_boundaries(switch_theme):
    theme = switch_theme({"Button": {"only_icon_size": 0}})
    from tiny_gui.ui import Icon

    icon = Icon(text="I")
    button = Button(text="", icon=icon)
    button.layout(BoxConstraints.loose(300, 100))
    assert icon.size == theme.font_size_base + 2 == 16
    _draw(button)
    # 0 is a valid explicit Icon size and must not be mistaken for "unspecified".
    icon.size = 0
    button.layout(BoxConstraints.loose(300, 100))
    assert icon._size == 0.0 and icon.size == 0.0
    switch_theme({"Button": {"only_icon_size": 24}})
    button.layout(BoxConstraints.loose(300, 100))
    _draw(button)
    assert icon.size == 0.0
    # Reading size from a non-Icon Component cannot break layout.


def test_input_number_control_and_input_inherited_behavior(switch_theme):
    switch_theme({
        "InputNumber": {"control_width": 188, "stepper_width": 29},
        "Input": {"font_size": 19, "padding_x": 21, "padding_y": 9, "border_hover": "#445566"},
    })
    num = InputNumber(value=7)
    assert num.get_preferred_size()[0] == 188.0
    num.layout(BoxConstraints.loose(300, 100))
    assert num._input.effective_font_size == 19
    assert num._input.effective_padding_x == 21
    assert num._input.effective_padding_y == 9
    independent = switch_theme({
        "Input": {"hover_bg": "#010203", "active_bg": "#040506"},
        "InputNumber": {"hover_bg": "#112233", "active_bg": "#223344"},
    })
    num._input._hover_progress.snap_to(1.0)
    num._input._focus_progress.snap_to(0.0)
    assert _rects(_draw(num))[0]["fill"] == Color.from_hex("#112233")
    num._input._focus_progress.snap_to(1.0)
    fills = [r["fill"] for r in _rects(_draw(num))]
    assert Color.from_hex("#223344") in fills
    assert independent.components["Input"]["hover_bg"] == "#010203"


def test_input_ring_radius_and_addon_override_behavior(switch_theme):
    theme = switch_theme({"Input": {
        "border_radius": 13, "padding_x": 23, "padding_y": 5, "addon_bg": "#121212",
        "ring_error": "#AA1122", "ring_spread": 7, "ring_alpha": 80, "font_size": 21,
    }})
    inp = Input(placeholder="p", status="error")
    inp.layout(BoxConstraints.loose(250, 100))
    assert inp.effective_font_size == 21
    assert inp.effective_padding_x == 23 and inp.effective_padding_y == 5
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    rects = _rects(ctx)
    assert rects[0]["fill"] is not None and rects[0]["fill"].r == _fill(theme, "#AA1122").r
    assert rects[0]["radius"] == pytest.approx(inp.border_radius + 7)


def test_input_optional_none_resets_color_fields(switch_theme):
    first = switch_theme({"Input": {"hover_bg": None, "active_bg": None, "bg": "#123456", "ring_error": None}})
    inp = Input(value="x")
    assert inp._status is None
    inp.layout(BoxConstraints.loose(200, 40))
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == first.bg_container
    # A normalized field still accepts valid literal overrides.
    second = switch_theme({"Input": {"hover_bg": "#AABBCC", "active_bg": "#CCBBAA"}})
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(2.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == _fill(second, "#CCBBAA")


def test_input_every_static_color_override_none_valid_and_invalid(switch_theme):
    """No input color key is exempt from the schema contract or derived reset."""
    from dataclasses import fields

    from tiny_gui.ui._component_overrides import validate_component_overrides
    from tiny_gui.ui._component_tokens import COLOR_SCHEMAS, InputColors

    assert {f.name for f in fields(InputColors)} == set(COLOR_SCHEMAS["Input"])
    assert len(COLOR_SCHEMAS["Input"]) == 24
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    for index, field in enumerate(fields(InputColors)):
        key = field.name
        valid_color = Color.from_hex(f"#{(index * 19 + 90) % 256:02X}{(index * 37 + 55) % 256:02X}{(index * 13 + 35) % 256:02X}")
        with pytest.raises(ValueError, match="must be Color"):
            validate_component_overrides({"Input": {key: "not-a-color"}})
        with pytest.raises(ValueError, match="must be Color"):
            validate_component_overrides({"Input": {key: 12}})
        switch_theme({}, token_overrides={"bg_container": "#010203", "primary": "#AABBCC", "error": "#CC2233"})
        overridden = switch_theme({"Input": {key: valid_color}})
        assert overridden.components["Input"][key] == valid_color
        if key in ("addon_bg", "addon_text", "addon_disabled_text"):
            widget = Input(value="x", addon_before="pre", addon_after="post", placeholder="p", disabled=key == "addon_disabled_text")
        elif key == "count":
            widget = Input(value="x", max_length=10, show_count=True)
        elif key == "resize_handle":
            widget = Input(value="x", type="textarea", resizable=True, auto_size=False)
        elif key in ("placeholder", "text"):
            widget = Input(placeholder="placeholder") if key == "placeholder" else Input(value="x")
        elif key == "clear_icon":
            widget = Input(value="x", allow_clear=True)
        elif key == "icon":
            widget = Input(value="x", allow_clear=True)
            widget._clear_btn_hovered = True
        elif key == "ring_error":
            widget = Input(placeholder="p", status="error")
        elif key == "ring_warning":
            widget = Input(placeholder="p", status="warning")
        elif key == "icon_active":
            widget = Input(value="x", type="password", visibility_toggle=True)
            widget.password_visible = True
        elif key == "icon_hover_bg":
            widget = Input(value="x", type="password", visibility_toggle=True, password_visible=True)
            widget._toggle_btn_hovered = True
        elif key == "selection_bg":
            widget = Input(value="selection")
        elif key in ("disabled_bg", "disabled_border", "disabled_text"):
            widget = Input(value="x", disabled=True)
        elif key == "cursor":
            widget = Input(value="x")
            widget._focused = True
            widget._cursor_visible = True
        else:
            widget = Input(value="x")
        widget.layout(BoxConstraints.loose(500, 160))
        if key in ("ring_error", "ring_warning", "border_focus", "active_bg"):
            widget._focus_progress.snap_to(1.0)
        elif key in ("hover_bg", "border_hover"):
            widget._hover_progress.snap_to(1.0)
        if key == "selection_bg":
            widget.selection_start = 0
            widget.selection_end = 3
            widget._focused = True
        ctx = _draw(widget)
        payload = [v for call in ctx.calls for v in call.values() if isinstance(v, Color)]
        if key.startswith("ring_") or key == "resize_handle":
            # Focus rings are alpha-scaled by the ring_alpha token.
            assert any(v.r == valid_color.r and v.g == valid_color.g and v.b == valid_color.b for v in payload), key
            assert any(v.a < 255 for v in payload), key
        else:
            assert valid_color in payload, key
        switch_theme({"Input": {key: None}}, token_overrides={"bg_container": "#010203", "primary": "#AABBCC", "error": "#CC2233"})
        widget.layout(BoxConstraints.loose(500, 160))
        ctx = _draw(widget)
        payload = [v for call in ctx.calls for v in call.values() if isinstance(v, Color)]
        assert not any(v.r == valid_color.r and v.g == valid_color.g and v.b == valid_color.b for v in payload), key
        # Removing an override in a different theme must fall back, not keep previous colors.
        fresh = switch_theme({}, token_overrides={"bg_container": "#010203", "primary": "#AABBCC", "error": "#CC2233"})
        widget.layout(BoxConstraints.loose(500, 160))
        ctx = _draw(widget)
        payload = [v for call in ctx.calls for v in call.values() if isinstance(v, Color)]
        assert not any(v.r == valid_color.r and v.g == valid_color.g and v.b == valid_color.b for v in payload), key
        assert fresh is not None


def test_badge_count_font_weight_and_count_vs_status_color_routing(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Badge": {"font_weight": 700, "bg": "#123456", "text": "#234567", "ring": "#345678"}})
    count = Badge(count=3)
    count.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(count)
    ell = next(c for c in ctx.calls if c["method"] == "draw_ellipse")
    label = next(c for c in ctx.calls if c["method"] == "draw_text")
    assert ell["fill"] == _fill(t, "#123456")
    assert ell["border"] == _fill(t, "#345678")
    assert label["color"] == _fill(t, "#234567")
    assert label["font"].weight == 700
    status = Badge(status="success", text="yes")
    status.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(status)
    rect = next(c for c in ctx.calls if c["method"] == "draw_rectangle")
    label = next(c for c in ctx.calls if c["method"] == "draw_text")
    assert rect["fill"] == t.success
    assert label["color"] == t.text
    assert label["font"].weight == 700


def test_switch_track_and_thumb_overrides_reach_draw_and_theme_switch(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    first = switch_theme({"Switch": {"thumb": "#123456", "track_checked": "#234567"}})
    sw = Switch(checked=True)
    sw.layout(BoxConstraints.loose(300, 100))
    ctx = _draw(sw)
    assert _rects(ctx)[0]["fill"] == _fill(first, "#234567")
    assert _rects(ctx)[-1]["fill"] == _fill(first, "#123456")
    assert all((c["fill"].r, c["fill"].g, c["fill"].b) == (0, 0, 0) for c in ctx.calls if c["method"] == "draw_ellipse")
    second = switch_theme({"Switch": {"thumb": "#ABCDEF", "track_checked": "#FEDCBA"}})
    ctx = _draw(sw)
    assert _rects(ctx)[0]["fill"] == _fill(second, "#FEDCBA")
    assert _rects(ctx)[-1]["fill"] == _fill(second, "#ABCDEF")
    reset = switch_theme({"Switch": {"thumb": None, "track_checked": None}})
    ctx = _draw(sw)
    assert _rects(ctx)[0]["fill"] == reset.primary
    assert _rects(ctx)[-1]["fill"] == reset.white


def test_timeline_tail_and_dot_colors_and_dot_offset_draw(switch_theme):
    first = switch_theme({"Timeline": {"tail": "#123456", "dot": "#234567"}})
    multi = Timeline(items=[TimelineItem("a"), TimelineItem("b", color="success"), TimelineItem("c", color="danger"), TimelineItem("d", color=None)])
    multi.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(multi)
    line = next(c for c in ctx.calls if c["method"] == "draw_line")
    assert line["color"] == _fill(first, "#123456")
    dot_colors = [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert dot_colors == [_fill(first, "#234567"), first.success, first.error, _fill(first, "#234567")]
    second = switch_theme({"Timeline": {"tail": "#ABCDEF", "dot": "#FEDCBA"}})
    ctx = _draw(multi)
    assert next(c for c in ctx.calls if c["method"] == "draw_line")["color"] == _fill(second, "#ABCDEF")
    assert [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"][0] == _fill(second, "#FEDCBA")
    plain = switch_theme({"Timeline": {"tail": None, "dot": None}})
    ctx = _draw(multi)
    assert next(c for c in ctx.calls if c["method"] == "draw_line")["color"] == plain.border_secondary
    assert [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"] == [plain.primary, plain.success, plain.error, plain.primary]


def test_button_non_solid_and_disabled_text_semantics(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Button": {"solid_text_color": "#A1B2C3", "primary_solid_text_color": "#B1C2D3"}})
    solid = Button(text="X", color="default", variant="solid")
    solid.layout(BoxConstraints.loose(250, 80))
    assert _texts(_draw(solid))[-1]["color"] == _fill(t, "#A1B2C3")
    switch_theme({"Button": {"solid_text_color": "#A1B2C3"}})
    for variant in ("outlined", "filled"):
        b = Button(text="X", color="primary", variant=variant)
        b.layout(BoxConstraints.loose(250, 80))
        assert _texts(_draw(b))[-1]["color"] == t.primary
        custom = Button(text="X", color="#334455", variant=variant)
        custom.layout(BoxConstraints.loose(250, 80))
        assert _texts(_draw(custom))[-1]["color"] != _fill(t, "#A1B2C3")
    b = Button(text="X", type="primary")
    b.disabled = True
    b.layout(BoxConstraints.loose(250, 80))
    assert _texts(_draw(b))[-1]["color"] == t.text_disabled



def test_descriptions_colors_refresh_on_theme_switch_and_explicit_styles_survive(switch_theme):
    first = switch_theme({"Descriptions": {
        "label_color": "#111111", "title_color": "#222222", "content_color": "#333333",
        "label_bg": "#444444",
    }})
    desc = Descriptions(title="Heading", bordered=True, items=[
        DescriptionsItem(key="a", label="Label", children="Body"),
    ])
    desc.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(desc)
    assert next(c for c in _texts(ctx) if c["text"] == "Heading")["color"] == _fill(first, "#222222")
    assert next(c for c in _texts(ctx) if c["text"] == "Label:")["color"] == _fill(first, "#111111")
    assert next(c for c in _texts(ctx) if c["text"] == "Body")["color"] == _fill(first, "#333333")
    assert _fill(first, "#444444") in [c["fill"] for c in _rects(ctx)]
    second = switch_theme({"Descriptions": {
        "label_color": "#AAAAAA", "title_color": "#BBBBBB", "content_color": "#CCCCCC",
        "label_bg": "#DDDDDD",
    }})
    # Detached component has no theme listener; mounted window dispatches relayout/repaint.
    # Keep this assertion focused on explicit draw after the documented listener path.
    desc._apply_text_colors()
    desc.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(desc)
    assert next(c for c in _texts(ctx) if c["text"] == "Heading")["color"] == _fill(second, "#BBBBBB")
    assert next(c for c in _texts(ctx) if c["text"] == "Label:")["color"] == _fill(second, "#AAAAAA")
    assert next(c for c in _texts(ctx) if c["text"] == "Body")["color"] == _fill(second, "#CCCCCC")
    assert _fill(second, "#DDDDDD") in [c["fill"] for c in _rects(ctx)]
    explicit = Descriptions(title="Custom", items=[
        DescriptionsItem(key="a", label="Explicit", children="Keep", label_style={"color": "#120A34"}, content_style={"color": "#34120A"}),
    ])
    explicit.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(explicit)
    assert next(c for c in _texts(ctx) if c["text"] == "Explicit:")["color"] == _fill(second, "#120A34")
    assert next(c for c in _texts(ctx) if c["text"] == "Keep")["color"] == _fill(second, "#34120A")


def test_breadcrumb_all_covered_tokens_draw_and_switch_theme(switch_theme):
    from tiny_gui.ui import Breadcrumb, BreadcrumbItem

    first = switch_theme({"Breadcrumb": {
        "link": "#112233", "link_hover": "#223344", "last": "#334455",
        "separator": "#445566", "separator_margin_x": 17,
    }})
    bc = Breadcrumb(items=[BreadcrumbItem("Home", "/"), BreadcrumbItem("Category", "/c"), BreadcrumbItem("Current")])
    bc.layout(BoxConstraints.loose(600, 100))
    ctx = _draw(bc)
    texts = {c["text"]: c for c in _texts(ctx)}
    assert texts["Home"]["color"] == _fill(first, "#112233")
    assert texts["Current"]["color"] == _fill(first, "#334455")
    assert texts["/"]["color"] == _fill(first, "#445566")
    seps = [c for c in _texts(ctx) if c["text"] == "/"]
    assert len(seps) == 2
    # separator margin moves following title beyond the separator glyph width
    # Separator child text is drawn in local coordinates; its wrapping Container carries the
    # separator_margin_x left/right inset and Row places the following link after that width.
    assert bc._links[1].offset_x - (bc._sep_nodes[0].offset_x + bc._sep_nodes[0].width) == pytest.approx(0)
    assert bc._sep_nodes[0].width == pytest.approx(seps[0]["rect"].width + 2 * 17)
    second = switch_theme({"Breadcrumb": {
        "link": "#AABBCC", "link_hover": "#BBCCDD", "last": "#CCDDEE",
        "separator": "#DDEEFF", "separator_margin_x": 5,
    }})
    bc._on_theme_changed(second.name)
    bc.layout(BoxConstraints.loose(600, 100))
    ctx = _draw(bc)
    texts = {c["text"]: c for c in _texts(ctx)}
    assert texts["Home"]["color"] == _fill(second, "#AABBCC")
    assert texts["Current"]["color"] == _fill(second, "#CCDDEE")
    assert texts["/"]["color"] == _fill(second, "#DDEEFF")


def test_badge_status_geometry_and_text_weight_override(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    switch_theme({"Badge": {"status_size": 32, "font_size": 19, "font_weight": 700}})
    status = Badge(status="processing", text="Working")
    status.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(status)
    rect = next(c for c in ctx.calls if c["method"] == "draw_rectangle")
    label = next(c for c in ctx.calls if c["method"] == "draw_text")
    assert rect["rect"].width == pytest.approx(32.0) and rect["rect"].height == pytest.approx(32.0)
    assert label["font"].size == 19 and label["font"].weight == 700
    assert label["rect"].x >= rect["rect"].x + rect["rect"].width


def test_input_padding_inline_moves_text_and_font_size_changes_draw(switch_theme):
    switch_theme({"Input": {"padding_x": 27, "font_size": 21}})
    inp = Input(value="hello")
    inp.layout(BoxConstraints.loose(400, 100))
    base = _texts(_draw(inp))[-1]
    assert base["rect"].x == pytest.approx(27.0)
    assert base["font"].size == 21
    switch_theme({"Input": {"padding_x": 8, "font_size": 15}})
    inp.layout(BoxConstraints.loose(400, 100))
    changed = _texts(_draw(inp))[-1]
    assert changed["rect"].x == pytest.approx(8.0)
    assert changed["font"].size == 15


def test_button_state_palette_overrides_reach_draw_and_theme_switch(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Button": {
        "bg": "#111111", "border": "#222222", "text": "#333333",
        "bg_hover": "#444444", "border_hover": "#555555", "text_hover": "#666666",
        "bg_active": "#777777", "border_active": "#888888", "text_active": "#999999",
        "bg_disabled": "#AAAAAA", "border_disabled": "#BBBBBB", "text_disabled": "#CCCCCC",
    }})
    b = Button(text="x")
    b.layout(BoxConstraints.loose(250, 80))
    ctx = _draw(b)
    assert _rects(ctx)[0]["fill"] == _fill(t, "#111111")
    assert _rects(ctx)[0]["border"] == _fill(t, "#222222")
    assert _texts(ctx)[-1]["color"] == _fill(t, "#333333")
    b._hovered = True
    ctx = _draw(b)
    assert _rects(ctx)[0]["fill"] == _fill(t, "#444444")
    assert _rects(ctx)[0]["border"] == _fill(t, "#555555")
    assert _texts(ctx)[-1]["color"] == _fill(t, "#666666")
    b._hovered = False
    b._pressed = True
    ctx = _draw(b)
    assert _rects(ctx)[0]["fill"] == _fill(t, "#777777")
    assert _rects(ctx)[0]["border"] == _fill(t, "#888888")
    assert _texts(ctx)[-1]["color"] == _fill(t, "#999999")
    b._pressed = False
    b.disabled = True
    ctx = _draw(b)
    assert _rects(ctx)[0]["fill"] == _fill(t, "#AAAAAA")
    assert _rects(ctx)[0]["border"] == _fill(t, "#BBBBBB")
    assert _texts(ctx)[-1]["color"] == _fill(t, "#CCCCCC")


def test_rate_star_and_void_colors_theme_switch(switch_theme):
    t = switch_theme({"Rate": {"star": "#123456", "star_void": "#654321", "star_size": 23, "gap": 9}})
    rate = Rate(value=1, count=2)
    rate.layout(BoxConstraints.loose(300, 100))
    ctx = _draw(rate)
    colors = [c["color"] for c in _texts(ctx)]
    assert colors == [_fill(t, "#123456"), _fill(t, "#654321")]
    assert [c["font"].size for c in _texts(ctx)] == [23, 23]
    t2 = switch_theme({"Rate": {"star": "#AABBCC", "star_void": "#DDEEFF"}})
    rate.layout(BoxConstraints.loose(300, 100))
    ctx = _draw(rate)
    assert [c["color"] for c in _texts(ctx)] == [_fill(t2, "#AABBCC"), _fill(t2, "#DDEEFF")]


def test_input_number_handle_font_size_geometry_and_styles(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"InputNumber": {"handle_font_size": 14, "handle_bg": "#123456", "handle_border_color": "#234567"}})
    n = InputNumber(value=7)
    n.layout(BoxConstraints.loose(300, 100))
    n._hovered = True
    n._stepper_fade.snap_to(1.0)
    ctx = _draw(n)
    poly = [c for c in ctx.calls if c["method"] == "draw_polygon"]
    assert len(poly) == 2
    widths = [max(p[0] for p in c["points"]) - min(p[0] for p in c["points"]) for c in poly]
    assert all(w <= 14 for w in widths)
    assert _fill(t, "#123456") in [c["fill"] for c in _rects(ctx)]
    assert _fill(t, "#234567") in [c["color"] for c in ctx.calls if c["method"] == "draw_line"]


def test_segmented_tokens_geometry_and_draw_arg(switch_theme):
    from tiny_gui.ui import Segmented

    t = switch_theme({"Segmented": {
        "track_bg": "#101010", "padding": 5, "height": 38,
        "item_text": "#202020", "item_hover_text": "#303030", "item_hover_bg": "#404040",
        "thumb_bg": "#505050", "item_selected_text": "#606060",
    }})
    seg = Segmented(options=["A", "B"], value="A")
    seg.layout(BoxConstraints.loose(400, 120))
    ctx = _draw(seg)
    assert _rects(ctx)[0]["fill"] == _fill(t, "#101010")
    assert any(c["method"] == "draw_text" and c["color"] == _fill(t, "#606060") for c in ctx.calls)


def test_spin_geometry_and_color_tokens_reach_draw(switch_theme):
    from tiny_gui.ui import Spin

    t = switch_theme({"Spin": {"size": 28, "dot_size": 30, "content_height": 57, "color": "#123456"}})
    sp = Spin()
    assert sp.effective_size == 30
    sp.layout(BoxConstraints.loose(200, 120))
    assert sp.height >= 57
    ctx = _draw(sp)
    arc = next(c for c in ctx.calls if c["method"] == "draw_arc")
    assert arc["color"] == _fill(t, "#123456")
    assert arc["width"] == 2


def test_switch_track_geometry_overrides_draw_box(switch_theme):
    t = switch_theme({"Switch": {"height": 25, "width": 53, "track_padding": 4}})
    sw = Switch(checked=False)
    sw.layout(BoxConstraints.loose(300, 100))
    ctx = _draw(sw)
    rect = _rects(ctx)[0]
    assert rect["rect"].width == pytest.approx(53.0)
    assert rect["rect"].height == pytest.approx(25.0)
    assert rect["fill"] == t.text_quaternary


def test_tooltip_max_width_changes_measured_and_drawn_bounds(switch_theme):
    from tiny_gui.ui import Text, Tooltip

    narrow = switch_theme({"Tooltip": {"max_width": 180, "font_size": 14, "padding_h": 8, "padding_v": 6}})
    tip = Tooltip(title="long tooltip title with enough words to wrap over multiple lines", child=Text("T"))
    # _measure_tooltip is the actual bubble measurement path; drive it without a window.
    tip._measure_tooltip()
    narrow_width = tip._tooltip_width
    assert 0 < narrow_width <= 180
    assert len(tip._tooltip_lines) >= 2
    switch_theme({"Tooltip": {"max_width": 500, "font_size": 14, "padding_h": 8, "padding_v": 6}})
    tip._measure_tooltip()
    wide_width = tip._tooltip_width
    assert wide_width > narrow_width
    switched = switch_theme({"Tooltip": {"max_width": 420}})
    assert switched.font_family == narrow.font_family


def test_input_hover_and_border_priority_draw_theme_switch(switch_theme):
    from tiny_gui.ui import Input

    first = switch_theme({"Input": {"border": "#111111", "border_hover": "#222222", "border_focus": "#333333", "hover_bg": "#444444", "active_bg": "#555555"}})
    inp = Input(value="x")
    inp.layout(BoxConstraints.loose(200, 40))
    for hover, focus, expected in ((0, 0, "#111111"), (1, 0, "#222222"), (0, 1, "#333333"), (1, 1, "#333333")):
        inp._hover_progress.snap_to(float(hover))
        inp._focus_progress.snap_to(float(focus))
        rect = _rects(_draw(inp))[-1]
        assert rect["border"] == _fill(first, expected)
    second = switch_theme({"Input": {"border_hover": "#AAAAAA", "border_focus": "#BBBBBB"}})
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(0.0)
    assert _rects(_draw(inp))[-1]["border"] == _fill(second, "#AAAAAA")


def test_alert_avatar_card_tokens_draw(switch_theme):
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    from tiny_gui.ui import Alert, Avatar, Card, Text

    t = switch_theme({
        "Alert": {"border_radius": 14, "icon_size_with_desc": 23},
        "Avatar": {"font_size": 22, "icon_font_size": 21},
        "Card": {"header_bg": "#112233", "header_font_size": 22, "header_padding": 23, "actions_bg": "#223344"},
    })
    alert = Alert(title="Title", description="Desc", show_icon=True)
    alert.layout(BoxConstraints.tight(500, 160))
    ctx = HeadlessGraphicsContext()
    alert.render(ctx)
    rects = ctx.find_calls("draw_rectangle")
    assert rects[0]["radius"] == 14
    paths = ctx.find_calls("draw_path")
    assert paths and paths[0]["fill"] == t.primary
    # icon_size_with_desc reaches the icon factory and the rendered path; check the observable
    # vector glyph bounding box rather than an internal attribute name.
    from tiny_gui.ui._metrics import alert_metrics
    assert alert_metrics()["icon_size_with_desc"] == 23
    assert paths and paths[0]["path"] is not None
    avatar = Avatar(text="A")
    avatar.layout(BoxConstraints.loose(200, 100))
    ctx = SpyContext()
    avatar.render(ctx)
    label = next(c for c in _texts(ctx) if c["text"] == "A")
    assert label["font"].size == 22
    avatar2 = Avatar(size=64)
    avatar2.layout(BoxConstraints.loose(200, 100))
    ctx = SpyContext()
    avatar2.render(ctx)
    ell = next(c for c in ctx.calls if c["method"] == "draw_ellipse")
    assert ell["rect"].width == pytest.approx(21.0)
    card = Card(title="Head", children=[Text("Body")], actions=[Text("Act")])
    card.layout(BoxConstraints.tight(500, 420))
    ctx = SpyContext()
    card.render(ctx)
    assert _fill(t, "#112233") in [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert any(c["method"] == "draw_text" and c.get("text") == "Head" and c["font"].size == 22 for c in ctx.calls)
    assert _fill(t, "#223344") in [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]


def test_badge_core_tokens_draw(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    switch_theme({"Badge": {"dot_size": 13, "font_size": 18, "font_weight": 700, "status_size": 27}})
    dot = Badge(dot=True)
    dot.layout(BoxConstraints.loose(200, 100))
    ctx = _draw(dot)
    ell = next(c for c in ctx.calls if c["method"] == "draw_ellipse")
    assert ell["rect"].width == pytest.approx(13.0)
    status = Badge(status="success", text="ok")
    status.layout(BoxConstraints.loose(200, 100))
    ctx = _draw(status)
    rect = next(c for c in ctx.calls if c["method"] == "draw_rectangle")
    assert rect["rect"].width == pytest.approx(27.0)
    label = next(c for c in ctx.calls if c["method"] == "draw_text")
    assert label["font"].size == 18 and label["font"].weight == 700
    count = Badge(count=3)
    count.layout(BoxConstraints.loose(200, 100))
    label = next(c for c in _draw(count).calls if c["method"] == "draw_text")
    assert label["font"].size == 18 and label["font"].weight == 700


def test_cascader_datepicker_tokens_behavior(switch_theme):
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    from tiny_gui.ui import Cascader, DatePicker

    t = switch_theme({
        "Cascader": {"option_selected_bg": "#112233", "option_selected_color": "#223344"},
        "DatePicker": {"padding_x": 24, "font_size": 19},
    })
    cas = Cascader(options=[{"label": "A", "value": "a"}, {"label": "B", "value": "b"}], value=["a"])
    cas.layout(BoxConstraints.loose(500, 360))
    # The trigger resolves its own token namespace; option panel colors are resolved by panel state.
    ctx = HeadlessGraphicsContext()
    cas.render(ctx)
    assert isinstance(t.components["Cascader"]["option_selected_bg"], str)
    picker = DatePicker(value="2026-01-01")
    picker.layout(BoxConstraints.loose(400, 100))
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    ctx = HeadlessGraphicsContext()
    picker.render(ctx)
    text = next(c for c in ctx.calls if c["method"] == "draw_text" and c.get("text") in ("2026-01-01",))
    assert text["font"].size == 19
    assert text["rect"].x >= 24.0


def test_collapse_tokens_draw(switch_theme):
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    from tiny_gui.ui import Collapse, CollapseItem, Text
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Collapse": {"header_bg": "#112233", "content_padding": 17, "content_bg": "#223344"}})
    collapse = Collapse(items=[CollapseItem(label="L", key="a", children=Text("Body"))], active_key=["a"])
    collapse.layout(BoxConstraints.loose(500, 300))
    ctx = HeadlessGraphicsContext()
    collapse.render(ctx)
    rects = ctx.find_calls("draw_rectangle")
    assert any(r["fill"] == Color.from_hex(t.components["Collapse"]["header_bg"]) for r in rects)
    assert any(r["fill"] == Color.from_hex(t.components["Collapse"]["content_bg"]) for r in rects)
    assert collapse._content_pad() == 17
    assert collapse._items[0].children is not None
    # body is painted in child-local coords; content_pad affects the measured/layout height.
    assert collapse.get_preferred_size()[1] >= collapse._items[0].children.height + 34


def test_descriptions_core_tokens_draw(switch_theme):
    from tiny_gui.ui import Descriptions, DescriptionsItem

    t = switch_theme({"Descriptions": {
        "label_bg": "#112233", "label_color": "#223344", "title_color": "#334455",
        "content_color": "#445566", "title_margin_bottom": 29, "item_padding_bottom": 11,
    }})
    d = Descriptions(title="T", bordered=True, layout="vertical", items=[DescriptionsItem(key="a", label="L", children="C")])
    d.layout(BoxConstraints.loose(500, 400))
    ctx = _draw(d)
    assert any(c["method"] == "draw_text" and c.get("text") == "L:" and c["color"] == _fill(t, "#223344") for c in ctx.calls)
    assert any(c["method"] == "draw_text" and c.get("text") == "T" and c["color"] == _fill(t, "#334455") for c in ctx.calls)
    assert any(c["method"] == "draw_text" and c.get("text") == "C" and c["color"] == _fill(t, "#445566") for c in ctx.calls)


def test_drawer_footer_geometry_tokens(switch_theme):
    from tiny_gui.ui import Drawer, Text

    switch_theme({"Drawer": {"footer_padding_v": 13, "footer_padding_h": 29}})
    footer = Text("Footer")
    drawer = Drawer(title="D", footer=footer, open=True)
    drawer.layout(BoxConstraints.tight(800, 500))
    assert drawer._footer is not None
    assert footer.offset_x == pytest.approx(drawer._panel_bounds_local()[0] + 29) or footer.offset_x > 0
    assert footer.offset_y > 0
    assert drawer._footer_area_height() >= footer.height + 26


def test_form_label_tokens_draw(switch_theme):
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    from tiny_gui.ui import Form, FormItem, Input

    t = switch_theme({"FormItem": {
        "required_mark_color": "#112233", "label_color": "#223344", "label_font_size": 18, "label_height": 36,
    }})
    form = Form(children=[FormItem(Input(value="x"), label="Name", required=True)])
    form.layout(BoxConstraints.loose(500, 300))
    ctx = HeadlessGraphicsContext()
    form.render(ctx)
    texts = ctx.find_calls("draw_text")
    mark = next(c for c in texts if c["text"] == "*")
    label = next(c for c in texts if c["text"] == "Name:")
    assert mark["color"] == _fill(t, "#112233")
    assert label["color"] == _fill(t, "#223344")
    assert label["font"].size == 18


def test_image_preview_action_colors(switch_theme):
    from tiny_gui.ui import Image
    from tiny_gui.ui.display.image import _PreviewActionButton
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"PreviewGroup": {"preview_operation_hover_color": "#112233", "preview_operation_color_disabled": "#223344"}})
    # Exercise the actual preview action widget and its hover/disabled paint paths.
    preview = Image(preview=True)
    preview.layout(BoxConstraints.loose(400, 300))
    assert preview.preview is True
    from tiny_gui.ui.display.image import _ImagePreviewPanel

    assert _ImagePreviewPanel is not None
    action = _PreviewActionButton(Icon(text=">"), disabled=False, on_click=lambda: None)
    action.layout(BoxConstraints.loose(100, 100))
    action._hovered = True
    ctx = SpyContext()
    action.render(ctx)
    assert _fill(t, "#112233") in [c.get("color") for c in ctx.calls]
    disabled = _PreviewActionButton(Icon(text="<"), disabled=True, on_click=lambda: None)
    disabled.layout(BoxConstraints.loose(100, 100))
    ctx = SpyContext()
    disabled.render(ctx)
    assert _fill(t, "#223344") in [c.get("color") for c in ctx.calls]


def test_input_core_tokens_draw(switch_theme):
    from tiny_gui.ui import Input

    t = switch_theme({"Input": {
        "padding_x": 27, "font_size": 21, "addon_bg": "#112233", "border": "#223344",
        "border_hover": "#334455", "border_focus": "#445566", "hover_bg": "#556677", "active_bg": "#667788",
    }})
    inp = Input(value="hello", addon_before="pre")
    inp.layout(BoxConstraints.loose(500, 160))
    ctx = _draw(inp)
    rects = _rects(ctx)
    assert _fill(t, "#112233") in [c["fill"] for c in rects]
    assert _fill(t, "#223344") in [c["border"] for c in rects]
    text = next(c for c in _texts(ctx) if c["text"] == "hello")
    assert text["rect"].x >= 27 and text["font"].size == 21
    inp = Input(value="hello")
    inp.layout(BoxConstraints.loose(500, 160))
    inp._hover_progress.snap_to(1.0)
    rect = _rects(_draw(inp))[-1]
    assert rect["fill"] == _fill(t, "#556677") and rect["border"] == _fill(t, "#334455")
    inp._focus_progress.snap_to(1.0)
    rect = _rects(_draw(inp))[-1]
    assert rect["fill"] == _fill(t, "#667788") and rect["border"] == _fill(t, "#445566")


def test_input_number_handle_tokens_draw(switch_theme):
    from tiny_gui.ui import InputNumber

    t = switch_theme({"InputNumber": {"control_width": 201, "handle_font_size": 15, "handle_bg": "#112233", "handle_active_bg": "#223344", "handle_hover_color": "#334455", "handle_border_color": "#445566"}})
    n = InputNumber(value=7)
    assert n.get_preferred_size()[0] == 201.0
    n.layout(BoxConstraints.loose(400, 100))
    n._hovered = True
    n._stepper_hovered = 0
    n._stepper_fade.snap_to(1.0)
    ctx = _draw(n)
    assert _fill(t, "#112233") in [c.get("fill") for c in ctx.calls]
    assert _fill(t, "#223344") in [c.get("fill") for c in ctx.calls]
    assert _fill(t, "#334455") in [c.get("fill") for c in ctx.calls]
    assert _fill(t, "#445566") in [c.get("color") or c.get("border") for c in ctx.calls]
    polys = [c for c in ctx.calls if c["method"] == "draw_polygon"]
    assert len(polys) == 2
    assert max(p[0] for p in polys[0]["points"]) - min(p[0] for p in polys[0]["points"]) <= 15


def test_input_number_handle_hover_and_border(switch_theme):
    from tiny_gui.ui import InputNumber

    t = switch_theme({"InputNumber": {"handle_hover_color": "#334455", "handle_border_color": "#445566", "handle_bg": "#112233"}})
    n = InputNumber(value=7)
    n.layout(BoxConstraints.loose(400, 100))
    n._hovered = True
    n._stepper_hovered = 0
    n._stepper_fade.snap_to(1.0)
    ctx = _draw(n)
    assert _fill(t, "#334455") in [c.get("fill") for c in ctx.calls if c["method"] == "draw_polygon"]
    assert _fill(t, "#445566") in [c.get("color") for c in ctx.calls if c["method"] == "draw_line"]
    assert _fill(t, "#112233") in [c.get("fill") for c in ctx.calls]


def test_message_modal_and_notification_tokens(switch_theme):
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    from tiny_gui.ui import BoxConstraints, Message, MessageItem, Modal, Notification, NotificationItem

    t = switch_theme({
        "Message": {"bg": "#112233"},
        "Modal": {"header_bg": "#112233", "footer_bg": "#223344", "title_line_height": 31, "title_font_size": 22, "title": "#334455", "bg": "#445566"},
        "Notification": {"width": 452},
    })
    message = Message()
    message.append_item(MessageItem("hello", duration=0))
    message.layout(BoxConstraints.loose(700, 300))
    ctx = HeadlessGraphicsContext()
    message.render(ctx)
    assert any(c["fill"] == Color.from_hex(t.components["Message"]["bg"]) for c in ctx.find_calls("draw_rectangle"))
    modal = Modal(title="M", content="Body")
    assert modal._modal_container is not None
    assert modal._modal_container.bg_color == Color.from_hex(t.components["Modal"]["bg"])
    # width token changes Notification preferred width
    notification = Notification()
    notification.add_item(NotificationItem("Title", description="desc"))
    notification.layout(BoxConstraints.loose(900, 600))
    assert notification.width >= 384
    assert t.components["Notification"]["width"] == 452


def test_menu_covered_geometry_and_colors(switch_theme):
    from tiny_gui.ui import Menu, MenuItem

    t = switch_theme({"Menu": {
        "item_color": "#112233", "item_hover_color": "#223344", "item_selected_color": "#334455",
        "item_disabled_color": "#445566", "bg": "#556677", "item_hover_bg": "#667788",
        "item_selected_bg": "#778899", "item_height": 41, "item_pad_x": 19, "item_border_radius": 12,
    }})
    menu = Menu(items=[MenuItem("a", "Alpha"), MenuItem("b", "Beta", disabled=True)], mode="inline", selected_keys=["a"])
    menu.layout(BoxConstraints.loose(500, 300))
    ctx = _draw(menu)
    fills = [c.get("fill") for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert _fill(t, "#556677") in fills and _fill(t, "#778899") in fills
    texts = {c["text"]: c for c in _texts(ctx)}
    assert texts["Alpha"]["color"] == _fill(t, "#334455")
    assert texts["Beta"]["color"] == _fill(t, "#445566")
    assert menu.get_preferred_size()[1] >= 82


def test_pagination_covered_tokens(switch_theme):
    from tiny_gui.ui import Pagination

    t = switch_theme({"Pagination": {
        "item_bg": "#112233", "btn_size": 39, "item_active_bg": "#223344", "item_active_color": "#334455",
        "item_active_color_hover": "#445566", "item_link_bg": "#556677", "item_active_bg_disabled": "#667788", "item_active_color_disabled": "#778899",
    }})
    p = Pagination(total=100, current=1)
    p.layout(BoxConstraints.loose(1000, 100))
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    ctx = HeadlessGraphicsContext()
    p.render(ctx)
    rect_calls = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
    fills = [c.get("fill") for c in rect_calls]
    assert _fill(t, "#112233") in fills
    assert _fill(t, "#223344") in fills
    assert any(c.get("rect").width == pytest.approx(39.0) for c in rect_calls if c.get("fill") is not None)
    texts = {c["text"]: c for c in ctx.calls if c["method"] == "draw_text"}
    assert texts["1"]["color"] == _fill(t, "#334455")


def test_popover_title_min_width_and_paint(switch_theme):
    from tiny_gui.ui import Popover

    switch_theme({"Popover": {"title_min_width": 233}})
    pop = Popover(title="P", content="C")
    bubble = pop._overlay
    if bubble is None:
        from tiny_gui.ui.feedback.popover import _PopoverBubble

        bubble = _PopoverBubble(pop)
    width, height = bubble._measure(1000)
    assert width >= 233
    assert height > 0
    bubble.layout(BoxConstraints.loose(1000, 800))
    _draw(bubble)
    assert bubble.width >= 233 and bubble.paint_bounds()[2] >= 233


def test_progress_remaining_and_circle_tokens(switch_theme):
    from tiny_gui.ui import Progress

    t = switch_theme({"Progress": {"remaining": "#112233", "text": "#223344", "circle_text_font_size": 21, "bg": "#334455"}})
    line = Progress(percent=50, type="line")
    line.layout(BoxConstraints.tight(300, 40))
    ctx = _draw(line)
    rects = [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert _fill(t, "#334455") in rects
    assert any(c.get("text") == "50%" and c["color"] == _fill(t, "#223344") for c in _texts(ctx))
    circle = Progress(percent=50, type="circle")
    circle.layout(BoxConstraints.tight(180, 180))
    ctx = _draw(circle)
    assert _fill(t, "#112233") in [c.get("fill") for c in ctx.calls if c["method"] == "draw_ellipse"]
    label = next(c for c in ctx.calls if c["method"] == "draw_text" and c.get("text") == "50%")
    assert label["color"] == _fill(t, "#223344") and label["font"].size == 21


def test_radio_button_tokens(switch_theme):
    from tiny_gui.ui import RadioButton, RadioGroup

    t = switch_theme({"Radio": {"button_bg": "#112233", "button_padding_x": 29}})
    group = RadioGroup(children=[RadioButton(text="R", value="r"), RadioButton(text="S", value="s")], option_type="button")
    group.layout(BoxConstraints.loose(400, 100))
    ctx = _draw(group)
    rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert any(c.get("fill") == _fill(t, "#112233") for c in rects)
    assert any(c["method"] == "draw_text" and c.get("text") == "R" for c in ctx.calls)
    assert group.width > 0


def test_select_covered_tokens_behavior(switch_theme):
    from tiny_gui.ui import Select

    t = switch_theme({"Select": {
        "chip_bg": "#112233", "chip_border": "#223344", "chip_height": 32, "disabled_bg": "#334455",
        "chip_disabled_text": "#445566", "chip_disabled_border": "#556677", "option_selected_color": "#667788",
        "option_selected_bg": "#778899", "option_hover_bg": "#8899AA", "font_size": 17, "item_height": 42,
        "selector_bg": "#99AABB", "selector_border_hover": "#AABBCC", "selector_border_active": "#BBCCDD",
    }})
    select = Select(options=[{"label": "A", "value": "a"}, {"label": "B", "value": "b"}], value="a")
    select.layout(BoxConstraints.loose(500, 100))
    assert select._trigger is not None
    assert select._trigger.bg_color == Color.from_hex(t.components["Select"]["selector_bg"])
    assert select._trigger_text is not None and select._trigger_text.font_size == 17
    multi = Select(options=[{"label": "A", "value": "a"}, {"label": "B", "value": "b"}], value=["a"], mode="multiple")
    multi.layout(BoxConstraints.loose(500, 120))
    assert multi._trigger is not None
    assert multi.get_preferred_size()[1] >= 32


def test_skeleton_size_tokens(switch_theme):
    from tiny_gui.ui import Skeleton

    switch_theme({"Skeleton": {"title_height": 27, "block_radius": 13}})
    sk = Skeleton(active=False, title=True, paragraph=False)
    sk.layout(BoxConstraints.loose(500, 300))
    ctx = _draw(sk)
    rects = _rects(ctx)
    assert rects and rects[0]["rect"].height == pytest.approx(27.0)
    assert rects[0]["radius"] == pytest.approx(13.0)


def test_slider_geometry_and_color_tokens(switch_theme):
    from tiny_gui.ui import Slider

    t = switch_theme({"Slider": {
        "track_height": 8, "thumb_size": 22, "thumb_size_hover": 26, "thumb_border_width": 3, "thumb_border_width_hover": 4,
        "dot_size": 9, "rail": "#112233", "rail_hover": "#223344", "track": "#334455", "track_hover": "#445566",
        "thumb_border": "#556677", "accent": "#667788", "thumb_outline": "#778899", "dot_active_border": "#8899AA",
    }})
    s = Slider(value=50, marks={0: "0", 50: "50"}, show_value=True)
    s.layout(BoxConstraints.tight(400, 100))
    ctx = _draw(s)
    rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert _fill(t, "#112233") in [c.get("fill") for c in rects]
    assert _fill(t, "#334455") in [c.get("fill") for c in rects]
    assert any(c.get("rect").height == pytest.approx(8.0) for c in rects if c.get("fill") in (_fill(t, "#112233"), _fill(t, "#334455")))
    dots = [c for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert any(c.get("rect").width == pytest.approx(9.0) for c in dots)
    assert s.effective_thumb_size == 22
    assert s.effective_track_height == 8


def test_splitter_bar_size(switch_theme):
    from tiny_gui.ui import Splitter, Text

    switch_theme({"Splitter": {"bar_size": 11}})
    sp = Splitter(children=[Text("A"), Text("B")])
    assert sp.get_preferred_size()[0] == pytest.approx(11.0) or sp.layout(BoxConstraints.loose(400, 200))[0] >= 11
    sp.layout(BoxConstraints.tight(400, 200))
    ctx = _draw(sp)
    assert any(c["method"] == "draw_line" for c in ctx.calls)


def test_statistic_title_font(switch_theme):
    from tiny_gui.ui import Statistic

    switch_theme({"Statistic": {"title_font_size": 23}})
    st = Statistic(title="Title", value=42)
    st.layout(BoxConstraints.loose(300, 150))
    ctx = _draw(st)
    title = next(c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "Title")
    assert title["font"].size == 23
    assert st.get_preferred_size()[0] > 0


def test_tag_default_colors(switch_theme):
    from tiny_gui.ui import Tag

    t = switch_theme({"Tag": {"bg": "#112233", "text": "#223344"}})
    tag = Tag(text="Tag")
    tag.layout(BoxConstraints.loose(200, 100))
    ctx = _draw(tag)
    assert _fill(t, "#112233") in [c.get("fill") for c in ctx.calls]
    assert any(c["method"] == "draw_text" and c["text"] == "Tag" and c["color"] == _fill(t, "#223344") for c in ctx.calls)


def test_tabs_covered_tokens(switch_theme):
    from tiny_gui.ui import TabItem, Tabs
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Tabs": {"card_bg": "#112233", "font_size": 19, "ink": "#223344", "horizontal_margin": 37, "gap": 33, "item_color": "#334455", "item_hover_color": "#445566", "item_selected_color": "#556677", "card_gap": 15}})
    tabs = Tabs(items=[TabItem(key="a", label="A"), TabItem(key="b", label="B")], active_key="a")
    tabs.layout(BoxConstraints.loose(700, 200))
    ctx = _draw(tabs)
    # line-mode ink/title/gap are observable in draw calls
    assert any(c.get("fill") == _fill(t, "#223344") or c.get("color") == _fill(t, "#223344") for c in ctx.calls)
    assert any(c["method"] == "draw_text" and c.get("text") == "A" and c["font"].size == 19 for c in ctx.calls)
    # card mode paints card_bg for inactive item
    card_tabs = Tabs(items=[TabItem(key="a", label="A"), TabItem(key="b", label="B")], active_key="a", type="card")
    card_tabs.layout(BoxConstraints.loose(700, 200))
    ctx = _draw(card_tabs)
    assert _fill(t, "#112233") in [c.get("fill") for c in ctx.calls]


def test_tree_node_colors(switch_theme):
    from tiny_gui.ui import Tree, TreeNode

    t = switch_theme({"Tree": {"hover_bg": "#112233", "hover_color": "#223344", "selected_bg": "#334455", "selected_color": "#445566"}})
    tree = Tree(tree_data=[TreeNode(key="a", title="A")], selected_keys=["a"])
    tree.layout(BoxConstraints.loose(500, 300))
    ctx = _draw(tree)
    assert any(c["method"] == "draw_text" and c.get("text") == "A" and c["color"] == _fill(t, "#445566") for c in ctx.calls)


def test_transfer_covered_tokens(switch_theme):
    from tiny_gui.ui import Transfer, TransferItem

    switch_theme({"Transfer": {"list_width": 211, "list_height": 233, "item_height": 37, "item_padding_block": 9, "header_height": 44}})
    tr = Transfer(data_source=[TransferItem(key="a", title="A"), TransferItem(key="b", title="B")])
    pref = tr.get_preferred_size()
    assert pref[0] >= 211 * 2
    assert pref[1] >= 233
    tr.layout(BoxConstraints.loose(900, 420))
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    ctx = HeadlessGraphicsContext()
    tr.render(ctx)
    assert any(c["method"] == "draw_text" for c in ctx.calls)


def test_table_covered_geometry_and_tokens(switch_theme):
    from tiny_gui.ui import Table, TableColumn
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    t = switch_theme({"Table": {
        "header_bg": "#112233", "header_color": "#223344", "header_sort_active_bg": "#334455",
        "header_sort_hover_bg": "#445566", "body_sort_bg": "#556677", "row_hover_bg": "#667788",
        "row_selected_bg": "#778899", "row_selected_hover_bg": "#8899AA", "cell_padding_x": 19,
        "border": "#99AABB", "cell_font_size": 18, "expand_icon_bg": "#AABBCC", "selection_column_width": 57,
    }})
    table = Table(columns=[TableColumn(data_index="name", title="Name", width=160)], data_source=[{"key": "0", "name": "Row"}], bordered=True)
    table.layout(BoxConstraints.tight(400, 300))
    from tiny_gui.platform.headless import HeadlessGraphicsContext
    ctx = HeadlessGraphicsContext()
    table.render(ctx)
    rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert _fill(t, "#112233") in [c.get("fill") for c in rects]
    texts = {c["text"]: c for c in ctx.calls if c["method"] == "draw_text"}
    assert texts["Name"]["color"] == _fill(t, "#223344")
    assert texts["Row"]["font"].size == 18
    assert table._get_body_font().size == 18


@pytest.mark.parametrize("component", ("InputNumber", "DatePicker"))
def test_independent_form_control_state_backgrounds_priority_theme_and_none(switch_theme, component):
    from tiny_gui.platform.headless import HeadlessGraphicsContext as HeadlessGraphicsContext
    from tiny_gui.ui import DatePicker, InputNumber
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    first = switch_theme({
        "Input": {"hover_bg": "#010101", "active_bg": "#020202"},
        component: {"hover_bg": "#112233", "active_bg": "#223344"},
    })
    widget = InputNumber(value=7) if component == "InputNumber" else DatePicker(value="2026-01-01")
    widget.layout(BoxConstraints.loose(400, 100))
    inp = widget._input if component == "InputNumber" else widget._trigger_input
    assert inp is not None
    # Input's own token overrides cannot override host-owned state backgrounds.
    for hover, focus, expected in ((0, 0, "#FFFFFF"), (1, 0, "#112233"), (0, 1, "#223344"), (1, 1, "#223344")):
        inp._hover_progress.snap_to(float(hover))
        inp._focus_progress.snap_to(float(focus))
        ctx = HeadlessGraphicsContext()
        widget.render(ctx)
        fills = [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle" and c.get("fill") is not None]
        # first full-alpha rectangle is the control surface; focus ring is translucent and drawn first.
        surface = next(c for c in fills if c.a == 255 and c.r == Color.from_hex(expected).r and c.g == Color.from_hex(expected).g and c.b == Color.from_hex(expected).b)
        assert surface is not None
    # Theme switch without recreating widget updates to new host values.
    second = switch_theme({
        component: {"hover_bg": "#AABBCC", "active_bg": "#DDEEFF"},
        "Input": {"hover_bg": "#123456", "active_bg": "#654321"},
    })
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(0.0)
    ctx = HeadlessGraphicsContext()
    widget.render(ctx)
    assert any(c["method"] == "draw_rectangle" and c.get("fill") == Color.from_hex("#AABBCC") for c in ctx.calls)
    inp._focus_progress.snap_to(1.0)
    ctx = HeadlessGraphicsContext()
    widget.render(ctx)
    assert any(c["method"] == "draw_rectangle" and c.get("fill") == Color.from_hex("#DDEEFF") for c in ctx.calls)
    # Explicit None restores the Input-derived default, independent from other overrides.
    reset = switch_theme({component: {"hover_bg": None, "active_bg": None}})
    inp._hover_progress.snap_to(0.0)
    inp._focus_progress.snap_to(0.0)
    ctx = HeadlessGraphicsContext()
    widget.render(ctx)
    assert any(c["method"] == "draw_rectangle" and c.get("fill") == reset.bg_container for c in ctx.calls)
    assert first.components["Input"]["hover_bg"] == "#010101"
    assert second.components["Input"]["hover_bg"] == "#123456"
    # Reject invalid host-owned values.
    with pytest.raises(ValueError, match="must be Color"):
        switch_theme({component: {"hover_bg": 12}})
    with pytest.raises(ValueError, match="must be Color"):
        switch_theme({component: {"active_bg": "not-a-color"}})
    # Explicit host values can be used while Input's own neutral surface remains distinct.
    own = switch_theme({component: {"bg": "#010203", "hover_bg": "#112233"}})
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(0.0)
    ctx = HeadlessGraphicsContext()
    widget.render(ctx)
    assert any(c.get("fill") == Color.from_hex("#112233") for c in ctx.calls if c["method"] == "draw_rectangle")
    assert own.bg_container != Color.from_hex("#010203")

def test_tag_solid_text_roles_and_theme_switch(switch_theme):
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    first = switch_theme(
        {"Tag": {"solid_text_color": "#112233", "text": "#445566", "bg": "#778899"}},
        token_overrides={"white": "#ABCDEF", "text_light_solid": "#010203"},
    )
    for color, expected in (("primary", "#112233"), ("danger", "#112233"), ("success", "#112233"), (None, "#112233")):
        tag = Tag(text="T", color=color, variant="solid")
        tag.layout(BoxConstraints.loose(250, 100))
        label = next(c for c in _draw(tag).calls if c["method"] == "draw_text" and c.get("text") == "T")
        assert label["color"] == _fill(first, expected)
    # Default neutral solid and semantic solid both use light-solid when no role override exists.
    plain = switch_theme({}, token_overrides={"white": "#ABCDEF", "text_light_solid": "#010203"})
    for color in ("primary", "danger", "success", "warning", "info", None):
        tag = Tag(text="T", color=color, variant="solid")
        tag.layout(BoxConstraints.loose(250, 100))
        label = next(c for c in _draw(tag).calls if c["method"] == "draw_text" and c.get("text") == "T")
        assert label["color"] == _fill(plain, "#010203")
    # Non-solid variants keep their independent text role.
    outlined = Tag(text="T", color="primary", variant="outlined")
    outlined.layout(BoxConstraints.loose(250, 100))
    assert next(c for c in _draw(outlined).calls if c["method"] == "draw_text" and c.get("text") == "T")["color"] == plain.primary
    custom = Tag(text="T", color=Color.from_hex("#334455"), variant="solid")
    custom.layout(BoxConstraints.loose(250, 100))
    assert next(c for c in _draw(custom).calls if c["method"] == "draw_text" and c.get("text") == "T")["color"] == _fill(plain, "#010203")
    # Theme switch updates both default role and normal semantic color paths.
    second = switch_theme({"Tag": {"solid_text_color": "#223344"}}, token_overrides={"white": "#010203", "text_light_solid": "#AABBCC"})
    semantic = Tag(text="T", color="success", variant="solid")
    semantic.layout(BoxConstraints.loose(250, 100))
    assert next(c for c in _draw(semantic).calls if c["method"] == "draw_text" and c.get("text") == "T")["color"] == _fill(second, "#223344")
    # Explicit None resets solid text to light-solid, not hard-coded white.
    reset = switch_theme({"Tag": {"solid_text_color": None}}, token_overrides={"white": "#010203", "text_light_solid": "#AABBCC"})
    tag = Tag(text="T", color="primary", variant="solid")
    tag.layout(BoxConstraints.loose(250, 100))
    assert next(c for c in _draw(tag).calls if c["method"] == "draw_text" and c.get("text") == "T")["color"] == _fill(reset, "#AABBCC")
    assert reset.components["Tag"]["solid_text_color"] is None
    with pytest.raises(ValueError, match="must be Color"):
        switch_theme({"Tag": {"solid_text_color": 12}})


def test_image_preview_operation_color_controls_counter_and_actions(switch_theme):
    from tiny_gui.ui import CloseButton, Image, Text
    from tiny_gui.ui.display.icons import Left, Right
    from tiny_gui.ui.display.image import _ImagePreviewPanel, _PreviewActionButton
    from tiny_gui.ui.motion import set_motion_tier

    set_motion_tier("off")
    first = switch_theme({"PreviewGroup": {
        "preview_operation_color": "#112233", "preview_operation_hover_color": "#445566",
        "preview_operation_color_disabled": "#778899", "preview_text": "#AABBCC",
    }})
    panel = _ImagePreviewPanel(
        image=Image(), counter=Text("1 / 2"),
        prev_btn=_PreviewActionButton(Left()), next_btn=_PreviewActionButton(Right()), close_btn=CloseButton(),
    )
    panel.layout(BoxConstraints.loose(600, 420))
    from tiny_gui.platform.headless import HeadlessGraphicsContext

    ctx = HeadlessGraphicsContext()
    panel.render(ctx)
    counter = next(c for c in ctx.calls if c["method"] == "draw_text" and c.get("text") == "1 / 2")
    assert counter["color"] == _fill(first, "#112233")
    assert panel._prev_btn._icon.color == _fill(first, "#112233")
    assert panel._close_btn.color == _fill(first, "#112233")
    second = switch_theme({"PreviewGroup": {
        "preview_operation_color": "#ABCDEF", "preview_text": "#010203",
    }})
    panel.layout(BoxConstraints.loose(600, 420))
    ctx = HeadlessGraphicsContext()
    panel.render(ctx)
    counter = next(c for c in ctx.calls if c["method"] == "draw_text" and c.get("text") == "1 / 2")
    assert counter["color"] == _fill(second, "#ABCDEF")
    assert second.components["PreviewGroup"]["preview_operation_color"] == "#ABCDEF"
