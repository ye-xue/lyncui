"""布局公开面边界（0.14：仅 Flutter 词汇）。"""

import importlib

import pytest

from lyncui import Column, Row
from lyncui.ui import CrossAxisAlignment, MainAxisAlignment, MainAxisSize


def test_row_and_column_are_public_flutter_components():
    assert Row.__name__ == "Row"
    assert Column.__name__ == "Column"


def test_antd_layout_vocabulary_removed():
    import lyncui
    import lyncui.ui

    for name in ("Col", "Flex", "Space", "Layout", "Sider", "Header", "Footer", "Content"):
        assert not hasattr(lyncui.ui, name)
    for name in ("Col", "Flex", "HBox", "VBox"):
        assert not hasattr(lyncui, name)


def test_antd_layout_modules_removed():
    for module in (
        "lyncui.ui.layouts.grid",
        "lyncui.ui.layouts.flex",
        "lyncui.ui.layouts.space",
        "lyncui.ui.layouts.layout",
        "lyncui.ui.layouts.primitives",
    ):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(module)


def test_row_column_defaults():
    row = Row()
    assert row.main_axis_align == MainAxisAlignment.START
    assert row.cross_axis_align == CrossAxisAlignment.CENTER
    assert row.main_axis_size == MainAxisSize.MAX
    assert row.spacing == 0
    assert row.padding == 0

    column = Column()
    assert column.cross_axis_align == CrossAxisAlignment.CENTER
    assert column.main_axis_size == MainAxisSize.MAX
