#!/usr/bin/env python
from lyncui.ui.enums import ComponentType, MessageType, ModalType, NotificationType


def test_component_type_values():
    assert ComponentType.DEFAULT.value == "default"
    assert ComponentType.PRIMARY.value == "primary"
    assert ComponentType.SUCCESS.value == "success"
    assert ComponentType.WARNING.value == "warning"
    assert ComponentType.ERROR.value == "error"
    assert ComponentType.INFO.value == "info"
    assert ComponentType.CONFIRM.value == "confirm"


def test_component_type_comparison():
    assert ComponentType.ERROR == ComponentType.ERROR
    assert ComponentType.ERROR != ComponentType.SUCCESS
    assert ComponentType.PRIMARY != ComponentType.DEFAULT


def test_component_type_iteration():
    all_types = list(ComponentType)
    assert len(all_types) == 7
    assert ComponentType.DEFAULT in all_types
    assert ComponentType.PRIMARY in all_types
    assert ComponentType.CONFIRM in all_types


def test_component_type_name():
    assert ComponentType.PRIMARY.name == "PRIMARY"
    assert ComponentType.ERROR.name == "ERROR"
    assert ComponentType.DEFAULT.name == "DEFAULT"


def test_status_enums_are_domain_specific():
    """B08：反馈状态使用领域枚举，成员值一致但不是同一类型。"""
    assert MessageType is not ComponentType
    assert ModalType is not ComponentType
    assert NotificationType is not ComponentType
    assert NotificationType is not MessageType
    assert MessageType.SUCCESS.value == "success"
    assert ModalType.CONFIRM.value == "confirm"
    assert {t.value for t in MessageType} == {"success", "info", "warning", "error", "loading"}
    assert {t.value for t in NotificationType} == {"success", "info", "warning", "error"}
    assert {t.value for t in ModalType} == {"success", "info", "warning", "error", "confirm"}
