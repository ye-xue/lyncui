"""Alert 运行期重建（属性 / 主题变化）的生命周期一致性"""

from lyncui.ui import Alert


def test_rebuild_swaps_root_lifecycle():
    alert = Alert(description="提示")
    alert.mount()

    old_root = alert._root
    assert old_root is not None and old_root._is_mounted

    alert._rebuild()
    new_root = alert._root

    assert new_root is not old_root
    assert new_root in alert._children
    assert old_root not in alert._children
    assert new_root._is_mounted is True
    assert old_root._is_mounted is False
