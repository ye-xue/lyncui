"""Tabs 运行期标题重建的生命周期一致性"""

from lyncui.ui import Tabs, Text
from lyncui.ui.navigation.tabs import TabItem


def test_title_rebuild_swaps_lifecycle():
    tabs = Tabs(
        items=[
            TabItem("标签1", "标签1", children=Text(text="内容1")),
            TabItem("标签2", "标签2", children=Text(text="内容2")),
        ]
    )
    tabs.mount()

    old_titles = list(tabs._tab_titles)
    assert old_titles
    assert all(title._is_mounted for title in old_titles)

    tabs._rebuild_tab_titles()
    new_titles = list(tabs._tab_titles)

    assert new_titles and all(title._is_mounted for title in new_titles)
    assert all(title._is_mounted is False for title in old_titles), "旧标题应被卸载"
    assert all(title not in tabs._children for title in old_titles)
    assert tabs._children[: len(new_titles)] == new_titles, "标题应保持在子组件列表前部"
