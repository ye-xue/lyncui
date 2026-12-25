"""Select 运行期重建（trigger / 下拉面板）的生命周期一致性"""

from lyncui.ui import Select, Window


def _opts(*labels):
    return [{"label": label, "value": label} for label in labels]


def test_trigger_rebuild_swaps_lifecycle():
    select = Select(options=_opts('a', 'b'))
    select.mount()

    old_trigger = select._trigger
    assert old_trigger is not None and old_trigger._is_mounted

    select._rebuild_trigger()
    new_trigger = select._trigger

    assert new_trigger is not old_trigger
    assert new_trigger in select._children
    assert old_trigger not in select._children
    assert new_trigger._is_mounted is True
    assert old_trigger._is_mounted is False


def test_overlay_rebuild_unmounts_old_panel_and_keeps_filter_input(headless_runner):
    select = Select(options=[{"label": f"选项{i}", "value": f"选项{i}"} for i in range(5)], show_search=True)
    window = Window(title="T", width=400, height=300, children=[select])
    runner = headless_runner(window)
    runner.pump_frame()

    select._open_dropdown()
    runner.pump_frame()

    overlay = select._overlay
    assert overlay is not None
    old_panel = overlay._dropdown_panel
    filter_input = select._filter_input
    assert old_panel is not None and old_panel._is_mounted
    assert filter_input is not None and filter_input._is_mounted

    overlay._rebuild()
    runner.pump_frame()

    new_panel = overlay._dropdown_panel
    assert new_panel is not old_panel
    assert new_panel in overlay._children
    assert new_panel._is_mounted is True
    assert old_panel not in overlay._children
    assert old_panel._is_mounted is False, "旧下拉面板应整体卸载"
    assert filter_input._is_mounted is True, "过滤框应转移保留（不卸载）"
    assert filter_input.parent is not None
