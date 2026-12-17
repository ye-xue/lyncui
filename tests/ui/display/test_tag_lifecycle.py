"""Tag.closable 运行期切换的生命周期一致性"""

from tiny_gui.ui import Tag


def test_closable_toggle_mounts_and_unmounts_icon():
    tag = Tag(text="标签")
    tag.mount()

    tag.closable = True
    close_button = tag._close_button
    assert close_button is not None
    assert close_button in tag._children
    assert close_button._is_mounted is True, "运行期新增的关闭按钮应随父组件挂载"

    tag.closable = False
    assert close_button not in tag._children
    assert close_button._is_mounted is False, "移除的关闭按钮应被卸载"
