"""测试枚举定义"""

from lyncui.ui.enums import (
    ComponentSize,
    ComponentType,
    CrossAxisAlignment,
    DividerOrientation,
    DrawerPlacement,
    ImageFit,
    InputType,
    MainAxisAlignment,
    MainAxisSize,
    MenuMode,
    MessagePosition,
    MessageType,
    ModalType,
    NotificationPosition,
    NotificationType,
    PopoverPosition,
    ScrollbarMode,
    ScrollDirection,
    ScrollPhysics,
    SortOrder,
    StackFit,
    StepsOrientation,
    TableColumnAlign,
    TooltipPosition,
    TriggerMode,
)


def test_component_type_values():
    assert ComponentType.DEFAULT.value == "default"
    assert ComponentType.PRIMARY.value == "primary"
    assert ComponentType.SUCCESS.value == "success"
    assert ComponentType.WARNING.value == "warning"
    assert ComponentType.ERROR.value == "error"
    assert ComponentType.INFO.value == "info"


def test_component_size_values():
    assert ComponentSize.SMALL.value == "small"
    assert ComponentSize.MEDIUM.value == "medium"
    assert ComponentSize.LARGE.value == "large"


def test_divider_direction_values():
    assert DividerOrientation.HORIZONTAL.value == "horizontal"
    assert DividerOrientation.VERTICAL.value == "vertical"


def test_message_type_values():
    assert MessageType.SUCCESS.value == "success"
    assert MessageType.WARNING.value == "warning"
    assert MessageType.ERROR.value == "error"
    assert MessageType.INFO.value == "info"


def test_message_position_values():
    assert MessagePosition.TOP.value == "top"
    assert MessagePosition.BOTTOM.value == "bottom"


def test_notification_type_matches_antd():
    assert {t.value for t in NotificationType} == {"success", "info", "warning", "error"}


def test_input_type_values():
    assert InputType.TEXT.value == "text"
    assert InputType.PASSWORD.value == "password"
    assert InputType.TEXTAREA.value == "textarea"


def test_main_axis_alignment_values():
    assert MainAxisAlignment.START.value == "start"
    assert MainAxisAlignment.CENTER.value == "center"
    assert MainAxisAlignment.END.value == "end"
    assert MainAxisAlignment.SPACE_BETWEEN.value == "space_between"
    assert MainAxisAlignment.SPACE_AROUND.value == "space_around"
    assert MainAxisAlignment.SPACE_EVENLY.value == "space_evenly"


def test_cross_axis_alignment_values():
    assert CrossAxisAlignment.START.value == "start"
    assert CrossAxisAlignment.CENTER.value == "center"
    assert CrossAxisAlignment.END.value == "end"
    assert CrossAxisAlignment.STRETCH.value == "stretch"


def test_main_axis_size_values():
    assert MainAxisSize.MIN.value == "min"
    assert MainAxisSize.MAX.value == "max"


def test_stack_fit_values():
    assert StackFit.LOOSE.value == "loose"
    assert StackFit.EXPAND.value == "expand"


def test_scroll_direction_values():
    assert ScrollDirection.VERTICAL.value == "vertical"
    assert ScrollDirection.HORIZONTAL.value == "horizontal"


def test_scroll_physics_values():
    assert ScrollPhysics.CLAMPING.value == "clamping"


def test_dialog_type_values():
    assert ModalType.INFO.value == "info"
    assert ModalType.SUCCESS.value == "success"
    assert ModalType.WARNING.value == "warning"
    assert ModalType.ERROR.value == "error"
    assert ModalType.CONFIRM.value == "confirm"


def test_drawer_direction_values():
    assert DrawerPlacement.LEFT.value == "left"
    assert DrawerPlacement.RIGHT.value == "right"
    assert DrawerPlacement.TOP.value == "top"
    assert DrawerPlacement.BOTTOM.value == "bottom"


def test_tooltip_position_values():
    assert TooltipPosition.TOP.value == "top"
    assert TooltipPosition.BOTTOM.value == "bottom"
    assert TooltipPosition.LEFT.value == "left"
    assert TooltipPosition.RIGHT.value == "right"


def test_notification_position_values():
    assert NotificationPosition.TOP.value == "top"
    assert NotificationPosition.TOP_LEFT.value == "topLeft"
    assert NotificationPosition.TOP_RIGHT.value == "topRight"
    assert NotificationPosition.BOTTOM.value == "bottom"
    assert NotificationPosition.BOTTOM_LEFT.value == "bottomLeft"
    assert NotificationPosition.BOTTOM_RIGHT.value == "bottomRight"


def test_menu_mode_values():
    assert MenuMode.HORIZONTAL.value == "horizontal"
    assert MenuMode.INLINE.value == "inline"


def test_trigger_mode_values():
    assert TriggerMode.HOVER.value == "hover"
    assert TriggerMode.CLICK.value == "click"


def test_table_column_align_values():
    assert TableColumnAlign.LEFT.value == "left"
    assert TableColumnAlign.CENTER.value == "center"
    assert TableColumnAlign.RIGHT.value == "right"


def test_sort_order_values():
    assert SortOrder.ASCEND.value == "ascend"
    assert SortOrder.DESCEND.value == "descend"


def test_steps_direction_values():
    assert StepsOrientation.HORIZONTAL.value == "horizontal"
    assert StepsOrientation.VERTICAL.value == "vertical"


def test_image_fit_values():
    assert ImageFit.FILL.value == "fill"
    assert ImageFit.CONTAIN.value == "contain"
    assert ImageFit.COVER.value == "cover"
    assert ImageFit.NONE.value == "none"


def test_scrollbar_mode_values():
    assert ScrollbarMode.ALWAYS.value == "always"
    assert ScrollbarMode.AUTO.value == "auto"
    assert ScrollbarMode.HOVER.value == "hover"
    assert ScrollbarMode.THUMB_ONLY.value == "thumb_only"
    assert ScrollbarMode.NEVER.value == "never"


def test_popover_position_values():
    assert PopoverPosition.TOP.value == "top"
    assert PopoverPosition.BOTTOM.value == "bottom"
    assert PopoverPosition.LEFT.value == "left"
    assert PopoverPosition.RIGHT.value == "right"
