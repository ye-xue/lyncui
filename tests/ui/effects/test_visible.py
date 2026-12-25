"""测试 Visible 可见性控制组件（从 test_control_flow.py 拆出）"""

from lyncui import create_signal
from lyncui.ui import Text
from lyncui.ui.effects import Visible


def test_visible_with_boolean():
    """测试 Visible 组件使用普通布尔值"""
    visible_true = Visible(when=True, child=Text(text="显示的内容"))
    visible_true.mount()
    assert len(visible_true.children) == 1, "应该有1个子组件"
    assert visible_true.children[0].visible, "子组件应该可见"

    visible_false = Visible(when=False, child=Text(text="隐藏的内容"))
    visible_false.mount()
    assert len(visible_false.children) == 1, "应该有1个子组件"
    assert not visible_false.children[0].visible, "子组件应该不可见"


def test_visible_with_reactive():
    """测试 Visible 组件使用响应式信号"""
    show_flag, set_show = create_signal(True)

    visible_comp = Visible(when=show_flag, child=Text(text="响应式内容"))
    visible_comp.mount()
    assert len(visible_comp.children) == 1, "应该有1个子组件"
    assert visible_comp.children[0].visible, "子组件应该可见"

    set_show(False)
    assert len(visible_comp.children) == 1, "应该有1个子组件（不会被销毁）"
    assert not visible_comp.children[0].visible, "子组件应该不可见"

    set_show(True)
    assert len(visible_comp.children) == 1, "应该有1个子组件"
    assert visible_comp.children[0].visible, "子组件应该可见"


def test_visible_runtime_switch():
    """测试 Visible 运行时在静态值与响应式值之间切换"""
    visible_comp = Visible(when=True, child=Text(text="内容"))
    visible_comp.mount()
    assert visible_comp.children[0].visible

    # 静态值 → 响应式值
    show_flag, set_show = create_signal(False)
    visible_comp.when = show_flag
    assert not visible_comp.children[0].visible, "切换到响应式信号后应同步初始值"

    set_show(True)
    assert visible_comp.children[0].visible, "响应式更新应生效"

    # 响应式值 → 静态值
    visible_comp.when = False
    assert not visible_comp.children[0].visible, "切换回静态值应生效"
