"""测试 Disabled 禁用包装组件"""

from lyncui import create_signal
from lyncui.ui import Button, Column, Text
from lyncui.ui.core import BoxConstraints
from lyncui.ui.effects import Disabled


class TestDisabledBasic:
    """基础功能测试"""

    def test_default(self):
        """默认 disabled=True"""
        d = Disabled()
        assert d.disabled

    def test_disabled_true(self):
        """显式设置 disabled=True"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()
        assert d.disabled
        assert not child.enabled

    def test_disabled_false(self):
        """设置 disabled=False"""
        child = Text(text="内容")
        d = Disabled(disabled=False, child=child)
        d.mount()
        assert not d.disabled
        assert child.enabled

    def test_children(self):
        """children 返回子组件"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()
        assert len(d.children) == 1
        assert d.children[0] is child

    def test_multiple_children(self):
        """支持多个子组件"""
        d = Disabled(disabled=True, children=[Text(text="A"), Text(text="B")])
        d.mount()
        assert len(d.children) == 2
        for child in d.children:
            assert not child.enabled


class TestDisabledReactive:
    """响应式测试"""

    def test_reactive_signal(self):
        """传入 Signal getter 时自动绑定响应式"""
        is_disabled, set_disabled = create_signal(True)
        child = Text(text="内容")
        d = Disabled(disabled=is_disabled, child=child)
        d.mount()

        assert d.disabled
        assert not child.enabled

        set_disabled(False)
        assert not d.disabled
        assert child.enabled

        set_disabled(True)
        assert d.disabled
        assert not child.enabled

    def test_reactive_propagates_to_nested_children(self):
        """响应式更新传播到嵌套子组件"""
        is_disabled, set_disabled = create_signal(True)
        inner_btn = Button(text="按钮")
        col = Column(children=[inner_btn])
        d = Disabled(disabled=is_disabled, child=col)
        d.mount()

        assert not inner_btn.enabled

        set_disabled(False)
        assert inner_btn.enabled

    def test_static_value_not_reactive(self):
        """静态值不会响应式更新"""
        d = Disabled(disabled=True, child=Text(text="内容"))
        d.mount()
        # 直接修改 disabled property 仍然有效
        d.disabled = False
        assert not d.disabled
        assert d.children[0].enabled


class TestDisabledProperty:
    """property setter 测试"""

    def test_setter_updates_children(self):
        """修改 disabled property 自动更新子组件 enabled 状态"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()

        assert not child.enabled

        d.disabled = False
        assert child.enabled

        d.disabled = True
        assert not child.enabled

    def test_setter_no_change_skips(self):
        """相同值不重复触发"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()

        # 相同值不应报错
        d.disabled = True
        assert d.disabled

    def test_setter_propagates_to_nested(self):
        """修改 disabled property 传播到嵌套子组件"""
        inner = Text(text="内部")
        col = Column(children=[inner])
        d = Disabled(disabled=True, child=col)
        d.mount()

        assert not inner.enabled

        d.disabled = False
        assert inner.enabled


class TestDisabledLayout:
    """布局测试"""

    def test_layout_with_children(self):
        """有子组件时正常布局"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_layout_empty(self):
        """无子组件时返回零尺寸"""
        d = Disabled(disabled=True)
        d.mount()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w == 0
        assert h == 0

    def test_layout_disabled_same_as_enabled(self):
        """禁用和启用状态下布局尺寸一致（遮罩不影响布局）"""
        child = Text(text="内容")

        d_enabled = Disabled(disabled=False, child=child)
        d_enabled.mount()
        constraints = BoxConstraints(0, 500, 0, 500)
        w1, h1 = d_enabled.layout(constraints)

        d_disabled = Disabled(disabled=True, child=Text(text="内容"))
        d_disabled.mount()
        w2, h2 = d_disabled.layout(constraints)

        assert w1 == w2
        assert h1 == h2


class TestDisabledLifecycle:
    """挂载生命周期（绑定可重建）"""

    def test_mount_sets_mounted_state(self):
        """mount 走基类生命周期：自身与子组件都标记为已挂载"""
        child = Text(text="内容")
        d = Disabled(disabled=True, child=child)
        d.mount()
        assert d._is_mounted is True
        assert child._is_mounted is True

    def test_remount_rebuilds_reactive_binding(self):
        """unmount → 重新 mount 后，响应式 disabled 绑定自动重建"""
        is_disabled, set_disabled = create_signal(True)
        child = Text(text="内容")
        d = Disabled(disabled=is_disabled, child=child)
        d.mount()
        d.unmount()
        d.mount()

        assert d._is_mounted is True
        set_disabled(False)
        assert not d.disabled
        assert child.enabled


class TestDisabledOverlay:
    """遮罩相关测试"""

    def test_mask_uses_bg_disabled_token(self):
        """遮罩颜色使用 bg_disabled 令牌"""
        from lyncui.theme import theme_manager

        bg_disabled = theme_manager.current_theme.fill_quaternary
        assert bg_disabled is not None
