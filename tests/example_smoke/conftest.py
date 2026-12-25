"""示例冒烟的全局状态隔离：演示点击可能切换全局主题，用例结束后恢复。"""

import pytest


@pytest.fixture(autouse=True)
def _restore_global_theme():
    from lyncui.theme import theme_manager

    previous = theme_manager.current_theme.name
    yield
    if theme_manager.current_theme.name != previous:
        theme_manager.set_theme(previous)
