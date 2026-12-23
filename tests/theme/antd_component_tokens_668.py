"""Ant Design 6.6.8 各组件 ``ComponentToken`` 的活跃 token 名（parity 校验基线）。

来源：``antd@6.6.8`` 的 ``es/<component>/style/{index,token}.d.ts`` 中
``ComponentToken`` 接口（含本地继承的 token 接口，已剔除 ``@deprecated``）。

用途：``test_antd_component_token_map.py`` 校验 parity 表只能引用该版本真实存在
的活跃组件 token，防止再次混入旧版 / 已废弃 / alias token。
"""

from typing import Dict, Tuple

ANTD_VERSION = "6.6.8"

#: 组件 → 6.6.8 活跃 ComponentToken 名（声明顺序）。
COMPONENT_ACTIVE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "Affix": ("zIndexPopup",),
    "Alert": ("borderRadius", "defaultPadding", "withDescriptionPadding", "withDescriptionIconSize"),
    "Anchor": ("linkPaddingBlock", "linkPaddingInlineStart"),
    "App": (),
    "Avatar": (
        "containerSize", "containerSizeLG", "containerSizeSM", "textFontSize", "textFontSizeLG",
        "textFontSizeSM", "iconFontSize", "iconFontSizeLG", "iconFontSizeSM", "groupSpace",
        "groupOverlapping", "groupBorderColor",
    ),
    "BackTop": ("zIndexPopup",),
    "Badge": (
        "indicatorZIndex", "indicatorHeight", "indicatorHeightSM", "dotSize", "textFontSize",
        "textFontSizeSM", "textFontWeight", "statusSize", "paddingInline",
    ),
    "Breadcrumb": (
        "itemColor", "iconFontSize", "linkColor", "linkHoverColor", "lastItemColor",
        "separatorMargin", "separatorColor",
    ),
    "Button": (
        "fontWeight", "iconGap", "defaultShadow", "primaryShadow", "dangerShadow", "primaryColor",
        "defaultColor", "defaultBg", "defaultBorderColor", "dangerColor", "defaultHoverBg",
        "defaultHoverColor", "defaultHoverBorderColor", "defaultActiveBg", "defaultActiveColor",
        "defaultActiveBorderColor", "defaultGhostColor", "ghostBg", "defaultGhostBorderColor",
        "solidTextColor", "textTextColor", "textTextHoverColor", "textTextActiveColor",
        "paddingInline", "paddingInlineLG", "paddingInlineSM", "onlyIconSize", "onlyIconSizeLG",
        "onlyIconSizeSM", "linkHoverBg", "textHoverBg", "contentFontSize", "contentFontSizeLG",
        "contentFontSizeSM", "defaultBgDisabled", "dashedBgDisabled",
    ),
    "Card": (
        "headerBg", "headerFontSize", "headerFontSizeSM", "headerHeight", "headerHeightSM",
        "bodyPaddingSM", "headerPaddingSM", "bodyPadding", "headerPadding", "actionsBg",
        "actionsLiMargin", "tabsMarginBottom", "extraColor",
    ),
    "Carousel": (
        "dotWidth", "dotHeight", "dotGap", "dotOffset", "dotActiveWidth", "arrowSize", "arrowOffset",
    ),
    "Cascader": (
        "controlWidth", "controlItemWidth", "dropdownHeight", "optionSelectedBg",
        "optionSelectedColor", "optionSelectedFontWeight", "optionPadding", "menuPadding",
    ),
    "Checkbox": (),
    "ColorPicker": (),
    "Collapse": (
        "headerPadding", "headerPaddingSM", "headerPaddingLG", "headerBg", "contentPadding",
        "contentPaddingSM", "contentPaddingLG", "contentBg", "borderlessContentPadding",
        "borderlessContentBg",
    ),
    "DatePicker": (
        "paddingInline", "paddingInlineSM", "paddingInlineLG", "paddingBlock", "paddingBlockSM",
        "paddingBlockLG", "hoverBorderColor", "activeBorderColor", "activeShadow",
        "errorActiveShadow", "warningActiveShadow", "hoverBg", "activeBg", "inputFontSize",
        "inputFontSizeLG", "inputFontSizeSM", "multipleItemBg", "multipleItemBorderColor",
        "multipleItemHeight", "multipleItemHeightSM", "multipleItemHeightLG",
        "multipleSelectorBgDisabled", "multipleItemColorDisabled",
        "multipleItemBorderColorDisabled", "cellHoverBg", "cellActiveWithRangeBg",
        "cellHoverWithRangeBg", "cellBgDisabled", "cellRangeBorderColor", "timeColumnWidth",
        "timeColumnHeight", "timeCellHeight", "cellHeight", "cellWidth", "textHeight",
        "withoutTimeCellHeight", "presetsWidth", "presetsMaxWidth", "zIndexPopup",
    ),
    "Descriptions": (
        "labelBg", "labelColor", "titleColor", "titleMarginBottom", "itemPaddingBottom",
        "itemPaddingEnd", "colonMarginRight", "colonMarginLeft", "contentColor", "extraColor",
    ),
    "Divider": ("textPaddingInline", "orientationMargin", "verticalMarginInline"),
    "Drawer": ("zIndexPopup", "footerPaddingBlock", "footerPaddingInline", "draggerSize"),
    "Dropdown": ("zIndexPopup", "paddingBlock"),
    "Empty": (),
    "Flex": (),
    "FloatButton": (),
    "Form": (
        "labelRequiredMarkColor", "labelColor", "labelFontSize", "labelHeight",
        "labelColonMarginInlineStart", "labelColonMarginInlineEnd", "itemMarginBottom",
        "inlineItemMarginBottom", "verticalLabelPadding", "verticalLabelMargin",
    ),
    "Grid": (),
    "Image": (
        "zIndexPopup", "previewOperationSize", "previewOperationColor",
        "previewOperationHoverColor", "previewOperationColorDisabled", "progressAnimationDuration",
    ),
    "Input": (
        "paddingInline", "paddingInlineSM", "paddingInlineLG", "paddingBlock", "paddingBlockSM",
        "paddingBlockLG", "addonBg", "hoverBorderColor", "activeBorderColor", "activeShadow",
        "errorActiveShadow", "warningActiveShadow", "hoverBg", "activeBg", "inputFontSize",
        "inputFontSizeLG", "inputFontSizeSM",
    ),
    "InputNumber": (
        "paddingInline", "paddingInlineSM", "paddingInlineLG", "paddingBlock", "paddingBlockSM",
        "paddingBlockLG", "addonBg", "hoverBorderColor", "activeBorderColor", "activeShadow",
        "errorActiveShadow", "warningActiveShadow", "hoverBg", "activeBg", "inputFontSize",
        "inputFontSizeLG", "inputFontSizeSM", "controlWidth", "handleWidth", "handleFontSize",
        "handleVisible", "handleBg", "handleActiveBg", "handleHoverColor", "handleBorderColor",
        "filledHandleBg",
    ),
    "Layout": (
        "bodyBg", "headerBg", "headerHeight", "headerPadding", "headerColor", "footerPadding",
        "footerBg", "siderBg", "triggerHeight", "triggerBg", "triggerColor", "zeroTriggerWidth",
        "zeroTriggerHeight", "lightSiderBg", "lightTriggerBg", "lightTriggerColor",
    ),
    "List": (
        "contentWidth", "itemPaddingLG", "itemPaddingSM", "itemPadding", "headerBg", "footerBg",
        "emptyTextPadding", "metaMarginBottom", "avatarMarginRight", "titleMarginBottom",
        "descriptionFontSize",
    ),
    "Listy": ("itemPaddingBlock", "itemPaddingInline"),
    "Masonry": (),
    "Mentions": (
        "paddingInline", "paddingInlineSM", "paddingInlineLG", "paddingBlock", "paddingBlockSM",
        "paddingBlockLG", "addonBg", "hoverBorderColor", "activeBorderColor", "activeShadow",
        "errorActiveShadow", "warningActiveShadow", "hoverBg", "activeBg", "inputFontSize",
        "inputFontSizeLG", "inputFontSizeSM", "zIndexPopup", "dropdownHeight", "controlItemWidth",
    ),
    "Menu": (
        "dropdownWidth", "zIndexPopup", "groupTitleColor", "groupTitleLineHeight",
        "groupTitleFontSize", "itemBorderRadius", "subMenuItemBorderRadius", "itemColor",
        "itemHoverColor", "horizontalItemHoverColor", "itemSelectedColor",
        "subMenuItemSelectedColor", "horizontalItemSelectedColor", "itemDisabledColor",
        "dangerItemColor", "dangerItemHoverColor", "dangerItemSelectedColor", "dangerItemActiveBg",
        "dangerItemSelectedBg", "itemBg", "itemHoverBg", "subMenuItemBg", "itemActiveBg",
        "itemSelectedBg", "horizontalItemSelectedBg", "activeBarWidth", "activeBarHeight",
        "activeBarBorderWidth", "itemMarginInline", "horizontalItemHoverBg",
        "horizontalItemBorderRadius", "itemHeight", "collapsedWidth", "popupBg", "itemMarginBlock",
        "itemPaddingInline", "horizontalLineHeight", "iconMarginInlineEnd", "iconSize",
        "collapsedIconSize", "darkPopupBg", "darkItemColor", "darkDangerItemColor", "darkItemBg",
        "darkSubMenuItemBg", "darkItemSelectedColor", "darkItemSelectedBg", "darkItemHoverBg",
        "darkGroupTitleColor", "darkItemHoverColor", "darkItemDisabledColor",
        "darkDangerItemSelectedBg", "darkDangerItemHoverColor", "darkDangerItemSelectedColor",
        "darkDangerItemActiveBg",
    ),
    "Message": ("zIndexPopup", "contentBg", "contentPadding"),
    "Modal": ("headerBg", "titleLineHeight", "titleFontSize", "titleColor", "contentBg", "footerBg"),
    "Notification": (
        "zIndexPopup", "width", "progressBg", "colorSuccessBg", "colorErrorBg", "colorInfoBg",
        "colorWarningBg",
    ),
    "Pagination": (
        "itemBg", "itemSize", "itemSizeSM", "itemSizeLG", "itemActiveBg", "itemActiveColor",
        "itemActiveColorHover", "itemLinkBg", "itemActiveBgDisabled", "itemActiveColorDisabled",
        "itemInputBg", "miniOptionsSizeChangerTop",
    ),
    "Popconfirm": ("zIndexPopup",),
    "Popover": ("titleMinWidth", "zIndexPopup"),
    "Progress": (
        "defaultColor", "remainingColor", "circleTextColor", "lineBorderRadius",
        "circleTextFontSize", "circleIconFontSize",
    ),
    "QRCode": (),
    "Radio": (
        "radioSize", "dotSize", "dotColorDisabled", "buttonBg", "buttonCheckedBg", "buttonColor",
        "buttonPaddingInline", "buttonCheckedBgDisabled", "buttonCheckedColorDisabled",
        "buttonSolidCheckedColor", "buttonSolidCheckedBg", "buttonSolidCheckedHoverBg",
        "buttonSolidCheckedActiveBg", "wrapperMarginInlineEnd",
    ),
    "Rate": ("starColor", "starSize", "starSizeSM", "starSizeLG", "starHoverScale", "starBg"),
    "Result": ("titleFontSize", "subtitleFontSize", "iconFontSize", "extraMargin"),
    "Segmented": (
        "itemColor", "itemHoverColor", "itemHoverBg", "itemActiveBg", "itemSelectedBg",
        "itemSelectedColor", "trackPadding", "trackBg",
    ),
    "Select": (
        "multipleItemBg", "multipleItemBorderColor", "multipleItemHeight", "multipleItemHeightSM",
        "multipleItemHeightLG", "multipleSelectorBgDisabled", "multipleItemColorDisabled",
        "multipleItemBorderColorDisabled", "zIndexPopup", "optionSelectedColor",
        "optionSelectedFontWeight", "optionSelectedBg", "optionActiveBg", "optionPadding",
        "optionFontSize", "optionLineHeight", "optionHeight", "selectorBg", "clearBg",
        "singleItemHeightLG", "showArrowPaddingInlineEnd", "hoverBorderColor", "activeBorderColor",
        "activeOutlineColor",
    ),
    "Skeleton": (
        "gradientFromColor", "gradientToColor", "titleHeight", "blockRadius", "paragraphMarginTop",
        "paragraphLiHeight",
    ),
    "Slider": (
        "controlSize", "railSize", "handleSize", "handleSizeHover", "handleLineWidth",
        "handleLineWidthHover", "dotSize", "railBg", "railHoverBg", "trackBg", "trackHoverBg",
        "handleColor", "handleActiveColor", "handleActiveOutlineColor", "handleColorDisabled",
        "dotBorderColor", "dotActiveBorderColor", "trackBgDisabled",
    ),
    "Space": (),
    "Spin": ("contentHeight", "dotSize", "dotSizeSM", "dotSizeLG"),
    "Splitter": ("splitBarDraggableSize", "splitBarSize", "splitTriggerSize"),
    "Statistic": ("titleFontSize", "contentFontSize"),
    "Steps": (
        "customIconSize", "customIconTop", "customIconFontSize", "iconSize", "iconTop",
        "iconFontSize", "dotSize", "dotCurrentSize", "navArrowColor", "navContentMaxWidth",
        "iconSizeSM",
    ),
    "Switch": (
        "trackHeight", "trackHeightSM", "trackMinWidth", "trackMinWidthSM", "trackPadding",
        "handleBg", "handleShadow", "handleSize", "handleSizeSM", "innerMinMargin",
        "innerMaxMargin", "innerMinMarginSM", "innerMaxMarginSM",
    ),
    "Table": (
        "headerBg", "headerColor", "headerSortActiveBg", "headerSortHoverBg", "bodySortBg",
        "rowHoverBg", "rowSelectedBg", "rowSelectedHoverBg", "rowExpandedBg", "cellPaddingBlock",
        "cellPaddingInline", "cellPaddingBlockMD", "cellPaddingInlineMD", "cellPaddingBlockSM",
        "cellPaddingInlineSM", "borderColor", "headerBorderRadius", "footerBg", "footerColor",
        "cellFontSize", "cellFontSizeMD", "cellFontSizeSM", "headerSplitColor",
        "fixedHeaderSortActiveBg", "headerFilterHoverBg", "filterDropdownMenuBg",
        "filterDropdownBg", "expandIconBg", "selectionColumnWidth", "stickyScrollBarBg",
        "stickyScrollBarBorderRadius",
    ),
    "Tabs": (
        "zIndexPopup", "cardBg", "cardHeight", "cardHeightSM", "cardHeightLG", "cardPadding",
        "cardPaddingSM", "cardPaddingLG", "titleFontSize", "titleFontSizeLG", "titleFontSizeSM",
        "inkBarColor", "horizontalMargin", "horizontalItemGutter", "horizontalItemMargin",
        "horizontalItemMarginRTL", "horizontalItemPadding", "horizontalItemPaddingLG",
        "horizontalItemPaddingSM", "verticalItemPadding", "verticalItemMargin", "itemColor",
        "itemActiveColor", "itemHoverColor", "itemSelectedColor", "cardGutter",
    ),
    "Tag": ("defaultBg", "defaultColor", "solidTextColor"),
    "Timeline": ("tailColor", "tailWidth", "dotBorderWidth", "dotSize", "dotBg", "itemPaddingBottom"),
    "Tooltip": ("maxWidth", "zIndexPopup"),
    "Tour": ("zIndexPopup", "closeBtnSize", "primaryPrevBtnBg", "primaryNextBtnHoverBg"),
    "Transfer": ("listWidth", "listWidthLG", "listHeight", "itemHeight", "itemPaddingBlock", "headerHeight"),
    "Tree": (
        "titleHeight", "switcherSize", "indentSize", "nodeHoverBg", "nodeHoverColor",
        "nodeSelectedBg", "nodeSelectedColor", "directoryNodeSelectedColor",
        "directoryNodeSelectedBg",
    ),
    "TreeSelect": (
        "titleHeight", "switcherSize", "indentSize", "nodeHoverBg", "nodeHoverColor",
        "nodeSelectedBg", "nodeSelectedColor",
    ),
    "Typography": ("titleMarginTop", "titleMarginBottom"),
    "Upload": ("actionsColor", "pictureCardSize"),
}

__all__ = ["ANTD_VERSION", "COMPONENT_ACTIVE_TOKENS"]
