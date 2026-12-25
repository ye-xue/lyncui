"""Breadcrumb 运行期重建（items / separator 变化）的生命周期一致性"""

from lyncui.ui import Breadcrumb
from lyncui.ui.navigation.breadcrumb import BreadcrumbItem


def test_rebuild_swaps_root_lifecycle():
    crumb = Breadcrumb(items=[BreadcrumbItem(title="首页", path="/")])
    crumb.mount()

    old_root = crumb._root
    assert old_root is not None and old_root._is_mounted

    crumb._rebuild()
    new_root = crumb._root

    assert new_root is not old_root
    assert new_root in crumb._children
    assert old_root not in crumb._children
    assert new_root._is_mounted is True
    assert old_root._is_mounted is False
