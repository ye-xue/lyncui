"""Card 运行期重建（主题切换 / 属性变化）的生命周期一致性"""

from lyncui.ui import Card
from tests.ui.lifecycle.lifecycle_asserts import LifecycleProbe


def test_rebuild_replaces_root_with_lifecycle():
    probe = LifecycleProbe(text="content")
    card = Card(child=probe)
    card.mount()
    assert probe.mount_count == 1

    old_root = card._root
    assert old_root is not None
    card._rebuild()
    new_root = card._root

    assert new_root is not old_root
    assert new_root in card._children
    assert old_root not in card._children
    assert new_root._is_mounted is True, "新 root 应随父组件挂载"
    assert old_root._is_mounted is False, "旧 root 应被卸载"

    assert probe.unmount_count == 1, "旧子树应执行 on_unmount"
    assert probe.mount_count == 2, "复用的子组件应在新子树中重新挂载"


def test_constructor_build_does_not_require_mount():
    probe = LifecycleProbe(text="content")
    card = Card(child=probe)
    assert card._root in card._children
    assert card._root._is_mounted is False
    assert probe._is_mounted is False
