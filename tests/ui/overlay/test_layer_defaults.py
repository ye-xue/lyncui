"""层默认策略单一来源契约（A10）。

``LAYER_BARRIER_DEFAULTS`` / ``LAYER_FOCUS_TRAP_DEFAULTS`` 只在
``ui/overlay/_defaults.py`` 定义一份；``host`` / ``_records`` / 公共导出
共享同一对象，不存在第二套映射。
"""

from lyncui.ui.overlay import LAYER_BARRIER_DEFAULTS, _defaults, host
from lyncui.ui.overlay._records import _OverlayRecord


def test_host_and_public_export_share_defaults_object():
    assert host.LAYER_BARRIER_DEFAULTS is _defaults.LAYER_BARRIER_DEFAULTS
    assert host.LAYER_FOCUS_TRAP_DEFAULTS is _defaults.LAYER_FOCUS_TRAP_DEFAULTS
    assert LAYER_BARRIER_DEFAULTS is _defaults.LAYER_BARRIER_DEFAULTS


def test_record_uses_unified_table_without_local_copy():
    assert not hasattr(_OverlayRecord, "LAYER_OPAQUE_DEFAULTS")
    component = object()
    assert _OverlayRecord(component, layer_name="modal").barrier is True
    assert _OverlayRecord(component, layer_name="loading").barrier is True
    assert _OverlayRecord(component, layer_name="tooltip").barrier is False
    assert _OverlayRecord(component, layer_name="popover").barrier is False


def test_explicit_barrier_wins_over_layer_default():
    component = object()
    assert _OverlayRecord(component, layer_name="modal", barrier=False).barrier is False
    assert _OverlayRecord(component, layer_name="tooltip", barrier=True).barrier is True
