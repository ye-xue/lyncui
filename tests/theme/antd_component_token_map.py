"""Ant Design 组件 token → 本仓 ComponentToken 映射（parity 数据）。

版本锁定：**antd 6.6.8**（与 ``tests/theme/antd_reference_data.py`` 的
``ANTD_VERSION`` 一致）。视觉规范（字阶 / 间距 / 颜色语义）仍以
``docs/GUIDE_design.md``（antd 6.7.2 基准）为准；本文件只锁定**组件 token
名称与默认值**的对照数据，两套基准的分工见
``docs/GUIDE_implementation_patterns.md`` §6.4.3。

状态定义：

- ``covered``：antd token 与本仓 ComponentToken 同名同义，可直接覆盖；
- ``renamed``：语义一致但 key 名不同（如 antd ``footerBg`` → ``summary_bg``）；
- ``derived``：本仓没有独立 key，由几何 / 另一 token 派生（如行高由 padding + 行高推导）；
- ``partial``：只覆盖了 antd token 的一部分（如只覆盖水平 padding，垂直维度缺失）；
- ``missing``：本仓暂无对应 token；
- ``n/a``：antd 该 token 在本仓渲染模型下不适用（CSS / DOM / 无对应能力）。

``ours`` 目标语法：

- ``components.<Component>.<key>``：ComponentToken（``_token_meta.TOKEN_META`` 可校验）；
- ``alias:<theme_token>``：共享语义仍走 Alias（``Theme`` 上的 Color 属性）；
- ``instance:<param>``：typed 实例参数（非 token，仅记录替代入口）。

新增 / 修改映射必须同步 ``tests/theme/test_antd_component_token_map.py``；
升级 antd 版本时先更新 ``ANTD_VERSION`` 与参考数据，再逐项复核本表。
"""

from typing import Dict, Tuple

#: parity 数据锁定的 antd 版本（与 tests/theme/antd_reference_data.py 一致）。
ANTD_VERSION = "6.6.8"

#: 状态集合（与文档 §6.4.3 一一对应）。
STATUSES = ("covered", "renamed", "derived", "partial", "missing", "n/a")

#: 组件 → antd token → (状态, 本仓目标)。
COMPONENT_TOKEN_MAP: Dict[str, Dict[str, Tuple[str, str]]] = {
    "Button": {
        "defaultBg": ("covered", "components.Button.bg"),
        "defaultColor": ("covered", "components.Button.text"),
        "defaultBorderColor": ("covered", "components.Button.border"),
        "defaultHoverBg": ("covered", "components.Button.bg_hover"),
        "defaultHoverColor": ("covered", "components.Button.text_hover"),
        "defaultHoverBorderColor": ("covered", "components.Button.border_hover"),
        "defaultActiveBg": ("covered", "components.Button.bg_active"),
        "defaultActiveColor": ("covered", "components.Button.text_active"),
        "defaultActiveBorderColor": ("covered", "components.Button.border_active"),
        "textHoverBg": ("covered", "components.Button.bg_hover"),
        "paddingInline": ("covered", "components.Button.padding_x"),
        "paddingInlineSM": ("partial", "components.Button.padding_x"),
        "paddingInlineLG": ("partial", "components.Button.padding_x"),
        "contentFontSize": ("covered", "components.Button.font_size"),
        "contentFontSizeSM": ("partial", "components.Button.font_size"),
        "contentFontSizeLG": ("partial", "components.Button.font_size"),
        "iconGap": ("covered", "components.Button.icon_gap"),
        "primaryColor": ("derived", "alias:primary"),
        "dangerColor": ("derived", "alias:error"),
        "primaryShadow": ("missing", ""),
        "defaultShadow": ("missing", ""),
        "dangerShadow": ("missing", ""),
        "onlyIconSize": ("missing", ""),
        "fontWeight": ("missing", ""),
    },
    "Input": {
        "paddingBlock": ("covered", "components.Input.padding_y"),
        "paddingInline": ("covered", "components.Input.padding_x"),
        "activeBg": ("covered", "components.Input.bg"),
        "activeBorderColor": ("covered", "components.Input.border_focus"),
        "hoverBorderColor": ("covered", "components.Input.border_hover"),
        "activeShadow": ("derived", "components.Input.ring_spread"),
        "inputFontSize": ("covered", "components.Input.font_size"),
        "errorActiveShadow": ("missing", ""),
        "warningActiveShadow": ("missing", ""),
    },
    "Select": {
        "optionSelectedBg": ("covered", "components.Select.option_selected_bg"),
        "optionSelectedColor": ("covered", "components.Select.option_selected_color"),
        "optionActiveBg": ("covered", "components.Select.option_hover_bg"),
        "optionHeight": ("covered", "components.Select.item_height"),
        "optionFontSize": ("covered", "components.Select.font_size"),
        "optionPadding": ("partial", "components.Select.option_padding_x"),
        "optionSelectedFontWeight": ("missing", ""),
        "selectorBg": ("covered", "components.Select.selector_bg"),
        "multipleItemBg": ("covered", "components.Select.chip_bg"),
        "multipleItemColor": ("covered", "components.Select.chip_text"),
        "multipleItemBorderColor": ("missing", ""),
        "multipleItemHeight": ("missing", ""),
        "multipleSelectorBgDisabled": ("covered", "components.Select.disabled_bg"),
        "multipleItemColorDisabled": ("missing", ""),
    },
    "Table": {
        "headerBg": ("covered", "components.Table.header_bg"),
        "headerColor": ("covered", "components.Table.header_color"),
        "rowHoverBg": ("covered", "components.Table.row_hover_bg"),
        "rowSelectedBg": ("covered", "components.Table.row_selected_bg"),
        "borderColor": ("covered", "components.Table.border"),
        "footerBg": ("renamed", "components.Table.summary_bg"),
        "footerColor": ("renamed", "components.Table.summary_color"),
        "cellPaddingBlock": ("derived", "components.Table.row_height"),
        "cellPaddingInline": ("covered", "components.Table.cell_padding_x"),
        "cellFontSize": ("covered", "components.Table.cell_font_size"),
        "headerBorderRadius": ("renamed", "components.Table.surface_border_radius"),
        "rowSelectedHoverBg": ("missing", ""),
        "headerSplitColor": ("missing", ""),
        "cellPaddingBlockMD": ("missing", ""),
        "cellPaddingBlockSM": ("missing", ""),
        "cellPaddingInlineMD": ("missing", ""),
        "cellPaddingInlineSM": ("missing", ""),
        "cellFontSizeMD": ("missing", ""),
        "cellFontSizeSM": ("missing", ""),
    },
    "Card": {
        "headerFontSize": ("covered", "components.Card.header_font_size"),
        "headerPadding": ("covered", "components.Card.header_padding"),
        "bodyPadding": ("renamed", "components.Card.padding"),
        "headerBg": ("missing", ""),
        "headerHeight": ("missing", ""),
        "actionsBg": ("missing", ""),
        "actionsIconSize": ("missing", ""),
    },
    "Menu": {
        "itemBg": ("covered", "components.Menu.bg"),
        "itemColor": ("covered", "components.Menu.item_color"),
        "itemHoverBg": ("covered", "components.Menu.item_hover_bg"),
        "itemSelectedBg": ("covered", "components.Menu.item_selected_bg"),
        "itemSelectedColor": ("covered", "components.Menu.item_selected_color"),
        "itemHeight": ("covered", "components.Menu.item_height"),
        "itemBorderRadius": ("covered", "components.Menu.item_border_radius"),
        "itemMarginBlock": ("covered", "components.Menu.item_margin_y"),
        "itemMarginInline": ("covered", "components.Menu.hover_inset"),
        "itemPaddingInline": ("covered", "components.Menu.item_pad_x"),
        "iconSize": ("derived", "components.Menu.icon_slot"),
        "dropdownWidth": ("partial", "components.Menu.popup_min_width"),
        "itemHoverColor": ("missing", ""),
        "activeBarBorderWidth": ("missing", ""),
        "groupTitleColor": ("missing", ""),
    },
    "Tabs": {
        "cardBg": ("covered", "components.Tabs.card_bg"),
        "cardBgActive": ("covered", "components.Tabs.card_bg_active"),
        "cardGutter": ("covered", "components.Tabs.card_gap"),
        "cardHeight": ("covered", "components.Tabs.tab_height"),
        "cardPadding": ("covered", "components.Tabs.card_padding_x"),
        "horizontalItemGutter": ("covered", "components.Tabs.gap"),
        "inkBarColor": ("covered", "components.Tabs.ink"),
        "itemColor": ("covered", "components.Tabs.item_color"),
        "itemSelectedColor": ("covered", "components.Tabs.item_selected_color"),
        "itemHoverColor": ("covered", "components.Tabs.item_hover_color"),
        "itemFontSize": ("covered", "components.Tabs.font_size"),
        "cardBorderColor": ("renamed", "components.Tabs.card_border"),
        "itemActiveColor": ("missing", ""),
    },
    "Modal": {
        "contentBg": ("covered", "components.Modal.bg"),
        "titleColor": ("covered", "components.Modal.title"),
        "titleFontSize": ("covered", "components.Modal.title_font_size"),
        # antd ``contentPadding = 20px 24px`` → 本仓拆成 padding_v / padding_h 两档
        "contentPadding": ("covered", "components.Modal.padding_v"),
        "headerBg": ("missing", ""),
        "headerPadding": ("missing", ""),
        "footerBg": ("missing", ""),
    },
    "Drawer": {
        "footerPaddingBlock": ("covered", "components.Drawer.footer_padding_v"),
        "footerPaddingInline": ("partial", "components.Drawer.padding_h"),
        "contentBg": ("renamed", "components.Drawer.bg"),
        "headerHeight": ("covered", "components.Drawer.header_height"),
        "draggerSize": ("n/a", ""),
        "headerBg": ("missing", ""),
    },
    "Tag": {
        "defaultBg": ("covered", "components.Tag.bg"),
        "defaultColor": ("covered", "components.Tag.text"),
        "defaultBorderColor": ("covered", "components.Tag.border"),
        "closeIconSize": ("missing", ""),
    },
    "Alert": {
        "withDescriptionPadding": ("partial", "components.Alert.padding_v"),
        "noIconPadding": ("missing", ""),
        "iconSize": ("missing", ""),
        "closeSize": ("missing", ""),
    },
    "Steps": {
        "tailColor": ("renamed", "components.Steps.line"),
        "iconSize": ("derived", "components.Steps.icon_slot"),
        "iconFontSize": ("partial", "components.Steps.number_font_size"),
        "dotSize": ("missing", ""),
        "iconTop": ("missing", ""),
    },
    "Timeline": {
        "tailColor": ("covered", "components.Timeline.tail"),
        "tailWidth": ("covered", "components.Timeline.line_width"),
        "dotBg": ("covered", "components.Timeline.dot"),
        "dotSize": ("renamed", "components.Timeline.dot_radius"),
        "dotBorderColor": ("missing", ""),
    },
    "Pagination": {
        "itemBg": ("covered", "components.Pagination.item_bg"),
        "itemActiveColor": ("covered", "components.Pagination.item_active_color"),
        "itemSize": ("covered", "components.Pagination.btn_size"),
        "itemLinkMargin": ("renamed", "components.Pagination.gap"),
        "itemInputWidth": ("covered", "components.Pagination.jump_input_width"),
        "itemActiveBg": ("missing", ""),
        "itemSizeSM": ("missing", ""),
        "itemActiveBorderColor": ("missing", ""),
    },
    "Checkbox": {
        "ComponentToken": ("n/a", ""),
    },
    "Progress": {
        "remainingColor": ("covered", "components.Progress.remaining"),
        "circleTextColor": ("covered", "components.Progress.text"),
        "defaultColor": ("renamed", "components.Progress.bg"),
        "lineBorderRadius": ("derived", "components.Progress.bar_height"),
        "circleTextFontSize": ("missing", ""),
    },
    "Switch": {
        "trackHeight": ("covered", "components.Switch.height"),
        "trackMinWidth": ("covered", "components.Switch.width"),
        "handleSize": ("covered", "components.Switch.thumb_size"),
        "handleBg": ("covered", "components.Switch.thumb"),
        "colorPrimary": ("covered", "components.Switch.track_checked"),
        "colorPrimaryHover": ("covered", "components.Switch.track_checked_hover"),
        "colorTextQuaternary": ("covered", "components.Switch.track"),
        "colorTextTertiary": ("covered", "components.Switch.track_hover"),
    },
    "Slider": {
        "railSize": ("covered", "components.Slider.track_height"),
        "railBg": ("covered", "components.Slider.rail"),
        "trackBg": ("covered", "components.Slider.track"),
        "handleColor": ("covered", "components.Slider.thumb_border"),
        "handleBg": ("covered", "components.Slider.thumb_bg"),
        "handleSize": ("covered", "components.Slider.thumb_size"),
        "handleLineWidth": ("covered", "components.Slider.thumb_border_width"),
        "handleActiveColorDisabled": ("covered", "components.Slider.disabled_thumb"),
        "handleActiveColor": ("partial", "components.Slider.track"),
        "railHoverBg": ("missing", ""),
        "trackHoverBg": ("missing", ""),
        "dotSize": ("missing", ""),
        "dotActiveSize": ("missing", ""),
        "dotBorderColor": ("missing", ""),
        "dotActiveBorderColor": ("missing", ""),
        "handleSizeHover": ("missing", ""),
    },
    "Segmented": {
        "trackBg": ("covered", "components.Segmented.track_bg"),
        "trackPadding": ("covered", "components.Segmented.padding"),
        "itemHoverBg": ("covered", "components.Segmented.item_hover_bg"),
        "itemSelectedBg": ("covered", "components.Segmented.thumb_bg"),
        "itemColor": ("missing", ""),
        "itemHoverColor": ("missing", ""),
        "itemSelectedColor": ("missing", ""),
    },
    "Tooltip": {
        "colorBgSpotlight": ("covered", "components.Tooltip.bg"),
        "colorTextLightSolid": ("covered", "components.Tooltip.text"),
        "zIndexPopup": ("n/a", ""),
    },
    "Skeleton": {
        "color": ("covered", "components.Skeleton.bg"),
        "colorGradientEnd": ("covered", "components.Skeleton.highlight"),
        "titleHeight": ("covered", "components.Skeleton.title_height"),
        "blockRadius": ("covered", "components.Skeleton.block_radius"),
        "paragraphMarginTop": ("renamed", "components.Skeleton.row_gap"),
        "paragraphLiHeight": ("renamed", "components.Skeleton.row_height"),
    },
}

__all__ = ["ANTD_VERSION", "STATUSES", "COMPONENT_TOKEN_MAP"]
