"""Modal 构造参数契约（A6）

- ``panel_width=`` 是唯一宽度参数，``effective_panel_width`` 优先取它；
- 旧参数 ``width=`` 已移除，必须抛 ``TypeError``（不能被基类 kwargs 吞掉）。
"""

import pytest

from lyncui.ui import Modal
from lyncui.ui._metrics import modal_metrics


def test_panel_width_used_by_effective_width():
    dialog = Modal(panel_width=420)
    assert dialog.panel_width == 420
    assert dialog.effective_panel_width == 420


def test_effective_panel_width_falls_back_to_theme():
    dialog = Modal()
    assert dialog.panel_width is None
    assert dialog.effective_panel_width == modal_metrics()["width"]


def test_width_keyword_removed_raises_type_error():
    with pytest.raises(TypeError):
        Modal(width=420)


def test_default_layer_declared_once():
    assert Modal.__dict__["default_layer"] == "modal"
