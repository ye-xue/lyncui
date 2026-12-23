"""Ant Design 6.6.8 官方 ComponentTokenMap 的活跃字段静态基线（自动生成）。

来源：ant-design/ant-design ``antd@6.6.8`` npm tarball 的 `es/` 声明文件：
`es/theme/interface/components.d.ts` 的 ComponentTokenMap + 各组件
`style/index.d.ts` 或 `style/token.d.ts` 的 ComponentToken 接口（递归合并继承，
剔除带 `@deprecated` 的字段；不包含标为 `@private` 的 Wave）。

生成：`python tools/gen_antd_component_tokens.py --tgz <antd-6.6.8.tgz>`；
校验：`python tools/gen_antd_component_tokens.py --from-es <package/es> --check`。
普通测试不运行 Node / npm / 网络，只消费本静态清单。

范围：这是“声明层面完整”的官方活跃 token 名基线，不是本仓的可覆盖能力清单；
本仓实际覆盖与语义状态见 ``antd_component_token_map.py``（精选代表样本）。
"""

from typing import Dict, Tuple

ANTD_VERSION = "6.6.8"
ANTD_TARBALL_SHA256 = "8eb361740b62dc79762f21d036dea685d5e7c1d714315ea3247b9aa5d2269dfa"
ANTD_SHA512_INTEGRITY = "sha512-e+hDj/0myqbLBn8UGS0dYhPROAENruNscWe4gzyTnwx7yTip7D72wJUNxtsTplPXwRM1Mo4tXNSgaSb3UmV3RQ=="
ANTD_SHASUM = "efdd0397de161b52b853a56554cdcfa980c58229"
GENERATED_BY = "tools/gen_antd_component_tokens.py"
GENERATED_AT = "2026-12-23"

#: 组件 → antd 6.6.8 ComponentToken 活跃字段名（声明顺序）。
COMPONENT_ACTIVE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "Affix": ("zIndexPopup",),
    "Addon": (),
    "Alert": (
        "borderRadius", "defaultPadding", "withDescriptionPadding", "withDescriptionIconSize",
    ),
    "Anchor": ("linkPaddingBlock", "linkPaddingInlineStart"),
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
    "BorderBeam": (),
    "Button": (
        "fontWeight", "iconGap", "defaultShadow", "primaryShadow", "dangerShadow", "primaryColor",
        "defaultColor", "defaultBg", "defaultBorderColor", "dangerColor", "defaultHoverBg",
        "defaultHoverColor", "defaultHoverBorderColor", "defaultActiveBg", "defaultActiveColor",
        "defaultActiveBorderColor", "borderColorDisabled", "defaultGhostColor", "ghostBg",
        "defaultGhostBorderColor", "solidTextColor", "textTextColor", "textTextHoverColor",
        "textTextActiveColor", "paddingInline", "paddingInlineLG", "paddingInlineSM",
        "paddingBlock", "paddingBlockLG", "paddingBlockSM", "onlyIconSize", "onlyIconSizeLG",
        "onlyIconSizeSM", "linkHoverBg", "textHoverBg", "contentFontSize", "contentFontSizeLG",
        "contentFontSizeSM", "contentLineHeight", "contentLineHeightLG", "contentLineHeightSM",
        "defaultBgDisabled", "dashedBgDisabled",
    ),
    "Breadcrumb": (
        "itemColor", "iconFontSize", "linkColor", "linkHoverColor", "lastItemColor",
        "separatorMargin", "separatorColor",
    ),
    "Card": (
        "headerBg", "headerFontSize", "headerFontSizeSM", "headerHeight", "headerHeightSM",
        "bodyPaddingSM", "headerPaddingSM", "bodyPadding", "headerPadding", "actionsBg",
        "actionsLiMargin", "tabsMarginBottom", "extraColor",
    ),
    "Carousel": (
        "dotWidth", "dotHeight", "dotGap", "dotOffset", "dotWidthActive", "dotActiveWidth",
        "arrowSize", "arrowOffset",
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
    "Masonry": (),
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
        "colorBgHeader", "colorBgBody", "colorBgTrigger", "bodyBg", "headerBg", "headerHeight",
        "headerPadding", "headerColor", "footerPadding", "footerBg", "siderBg", "triggerHeight",
        "triggerBg", "triggerColor", "zeroTriggerWidth", "zeroTriggerHeight", "lightSiderBg",
        "lightTriggerBg", "lightTriggerColor",
    ),
    "List": (
        "contentWidth", "itemPaddingLG", "itemPaddingSM", "itemPadding", "headerBg", "footerBg",
        "emptyTextPadding", "metaMarginBottom", "avatarMarginRight", "titleMarginBottom",
        "descriptionFontSize",
    ),
    "Listy": ("itemPaddingBlock", "itemPaddingInline"),
    "Mentions": (
        "paddingInline", "paddingInlineSM", "paddingInlineLG", "paddingBlock", "paddingBlockSM",
        "paddingBlockLG", "addonBg", "hoverBorderColor", "activeBorderColor", "activeShadow",
        "errorActiveShadow", "warningActiveShadow", "hoverBg", "activeBg", "inputFontSize",
        "inputFontSizeLG", "inputFontSizeSM", "zIndexPopup", "dropdownHeight", "controlItemWidth",
    ),
    "Notification": (
        "zIndexPopup", "width", "progressBg", "colorSuccessBg", "colorErrorBg", "colorInfoBg",
        "colorWarningBg",
    ),
    "Pagination": (
        "itemBg", "itemSize", "itemSizeSM", "itemSizeLG", "itemActiveBg", "itemActiveColor",
        "itemActiveColorHover", "itemLinkBg", "itemActiveBgDisabled", "itemActiveColorDisabled",
        "itemInputBg", "miniOptionsSizeChangerTop",
    ),
    "Popover": ("width", "minWidth", "titleMinWidth", "zIndexPopup"),
    "Popconfirm": ("zIndexPopup",),
    "Rate": ("starColor", "starSize", "starSizeSM", "starSizeLG", "starHoverScale", "starBg"),
    "Radio": (
        "radioSize", "dotSize", "dotColorDisabled", "buttonBg", "buttonCheckedBg", "buttonColor",
        "buttonPaddingInline", "buttonCheckedBgDisabled", "buttonCheckedColorDisabled",
        "buttonSolidCheckedColor", "buttonSolidCheckedBg", "buttonSolidCheckedHoverBg",
        "buttonSolidCheckedActiveBg", "wrapperMarginInlineEnd",
    ),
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
        "color", "colorGradientEnd", "gradientFromColor", "gradientToColor", "titleHeight",
        "blockRadius", "paragraphMarginTop", "paragraphLiHeight",
    ),
    "Slider": (
        "controlSize", "railSize", "handleSize", "handleSizeHover", "handleLineWidth",
        "handleLineWidthHover", "dotSize", "railBg", "railHoverBg", "trackBg", "trackHoverBg",
        "handleColor", "handleActiveColor", "handleActiveOutlineColor", "handleColorDisabled",
        "dotBorderColor", "dotActiveBorderColor", "trackBgDisabled",
    ),
    "Spin": ("contentHeight", "dotSize", "dotSizeSM", "dotSizeLG"),
    "Statistic": ("titleFontSize", "contentFontSize"),
    "Switch": (
        "trackHeight", "trackHeightSM", "trackMinWidth", "trackMinWidthSM", "trackPadding",
        "handleBg", "handleShadow", "handleSize", "handleSizeSM", "innerMinMargin",
        "innerMaxMargin", "innerMinMarginSM", "innerMaxMarginSM",
    ),
    "Splitter": ("resizeSpinnerSize", "splitBarDraggableSize", "splitBarSize", "splitTriggerSize"),
    "Tag": ("defaultBg", "defaultColor", "solidTextColor"),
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
    "Timeline": (
        "tailColor", "tailWidth", "dotBorderWidth", "dotSize", "dotBg", "itemPaddingBottom",
    ),
    "Transfer": (
        "listWidth", "listWidthLG", "listHeight", "itemHeight", "itemPaddingBlock", "headerHeight",
    ),
    "Tabs": (
        "zIndexPopup", "cardBg", "cardHeight", "cardHeightSM", "cardHeightLG", "cardPadding",
        "cardPaddingSM", "cardPaddingLG", "titleFontSize", "titleFontSizeLG", "titleFontSizeSM",
        "inkBarColor", "horizontalMargin", "horizontalItemGutter", "horizontalItemMargin",
        "horizontalItemMarginRTL", "horizontalItemPadding", "horizontalItemPaddingLG",
        "horizontalItemPaddingSM", "verticalItemPadding", "verticalItemMargin", "itemColor",
        "itemActiveColor", "itemHoverColor", "itemSelectedColor", "cardGutter",
    ),
    "Calendar": (
        "yearControlWidth", "monthControlWidth", "miniContentHeight", "fullBg", "fullPanelBg",
        "itemActiveBg",
    ),
    "Steps": (
        "descriptionMaxWidth", "customIconSize", "customIconTop", "customIconFontSize", "iconSize",
        "iconTop", "iconFontSize", "dotSize", "dotCurrentSize", "navArrowColor",
        "navContentMaxWidth", "iconSizeSM", "titleLineHeight",
    ),
    "Menu": (
        "dropdownWidth", "zIndexPopup", "colorGroupTitle", "groupTitleColor",
        "groupTitleLineHeight", "groupTitleFontSize", "radiusItem", "itemBorderRadius",
        "radiusSubMenuItem", "subMenuItemBorderRadius", "colorItemText", "itemColor",
        "colorItemTextHover", "itemHoverColor", "colorItemTextHoverHorizontal",
        "horizontalItemHoverColor", "colorItemTextSelected", "itemSelectedColor",
        "subMenuItemSelectedColor", "colorItemTextSelectedHorizontal",
        "horizontalItemSelectedColor", "colorItemTextDisabled", "itemDisabledColor",
        "colorDangerItemText", "dangerItemColor", "colorDangerItemTextHover",
        "dangerItemHoverColor", "colorDangerItemTextSelected", "dangerItemSelectedColor",
        "colorDangerItemBgActive", "dangerItemActiveBg", "colorDangerItemBgSelected",
        "dangerItemSelectedBg", "colorItemBg", "itemBg", "colorItemBgHover", "itemHoverBg",
        "colorSubItemBg", "subMenuItemBg", "colorItemBgActive", "itemActiveBg",
        "colorItemBgSelected", "itemSelectedBg", "colorItemBgSelectedHorizontal",
        "horizontalItemSelectedBg", "colorActiveBarWidth", "activeBarWidth",
        "colorActiveBarHeight", "activeBarHeight", "colorActiveBarBorderSize",
        "activeBarBorderWidth", "itemMarginInline", "horizontalItemHoverBg",
        "horizontalItemBorderRadius", "itemHeight", "collapsedWidth", "popupBg", "itemMarginBlock",
        "itemPaddingInline", "horizontalLineHeight", "iconMarginInlineEnd", "iconSize",
        "collapsedIconSize", "darkPopupBg", "darkItemColor", "darkDangerItemColor", "darkItemBg",
        "darkSubMenuItemBg", "darkItemSelectedColor", "darkItemSelectedBg", "darkItemHoverBg",
        "darkGroupTitleColor", "darkItemHoverColor", "darkItemDisabledColor",
        "darkDangerItemSelectedBg", "darkDangerItemHoverColor", "darkDangerItemSelectedColor",
        "darkDangerItemActiveBg",
    ),
    "Modal": (
        "headerBg", "titleLineHeight", "titleFontSize", "titleColor", "contentBg", "footerBg",
    ),
    "Message": ("zIndexPopup", "contentBg", "contentPadding"),
    "Upload": ("actionsColor", "pictureCardSize"),
    "Tooltip": ("maxWidth", "zIndexPopup"),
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
    "Space": (),
    "Progress": (
        "defaultColor", "remainingColor", "circleTextColor", "lineBorderRadius",
        "circleTextFontSize", "circleIconFontSize",
    ),
    "Tour": ("zIndexPopup", "closeBtnSize", "primaryPrevBtnBg", "primaryNextBtnHoverBg"),
    "QRCode": (),
    "App": (),
}

__all__ = ["ANTD_VERSION", "ANTD_TARBALL_SHA256", "COMPONENT_ACTIVE_TOKENS"]
