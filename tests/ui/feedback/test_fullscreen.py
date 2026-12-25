from lyncui import create_signal
from lyncui.ui import BoxConstraints
from lyncui.ui.display.text import Text
from lyncui.ui.feedback.fullscreen import Fullscreen


class TestFullscreen:
    def test_default(self):
        fs = Fullscreen()
        assert fs.active is False
        assert fs.visible is False
        assert fs.is_active() is False

    def test_init_active_true(self):
        fs = Fullscreen(active=True)
        assert fs.active is True
        assert fs.visible is True

    def test_with_child(self):
        child = Text(text="全屏内容")
        fs = Fullscreen(child=child)
        assert len(fs.children) > 0

    def test_enter(self):
        fs = Fullscreen()
        assert fs.active is False
        fs.enter()
        assert fs.active is True

    def test_exit(self):
        fs = Fullscreen(active=True)
        assert fs.active is True
        fs.exit()
        assert fs.active is False

    def test_toggle(self):
        fs = Fullscreen()
        fs.toggle()
        assert fs.active is True
        fs.toggle()
        assert fs.active is False

    def test_visible_delegates_to_active(self):
        fs = Fullscreen()
        assert fs.visible is False
        fs.visible = True
        assert fs.active is True
        assert fs.visible is True
        fs.visible = False
        assert fs.active is False

    def test_enter_idempotent(self):
        fs = Fullscreen()
        fs.enter()
        assert fs.active is True
        fs.enter()
        assert fs.active is True

    def test_exit_idempotent(self):
        fs = Fullscreen(active=True)
        fs.exit()
        assert fs.active is False
        fs.exit()
        assert fs.active is False

    def test_callbacks(self):
        calls = []
        fs = Fullscreen(
            on_enter=lambda: calls.append("enter"),
            on_exit=lambda: calls.append("exit"),
        )
        fs.enter()
        assert calls == ["enter"]
        fs.exit()
        assert calls == ["enter", "exit"]

    def test_layout_inactive(self):
        fs = Fullscreen()
        constraints = BoxConstraints(0, 800, 0, 600)
        w, h = fs.layout(constraints)
        assert w == 0
        assert h == 0
        assert fs.width == 0
        assert fs.height == 0

    def test_layout_active(self):
        fs = Fullscreen()
        fs.enter()
        constraints = BoxConstraints(0, 800, 0, 600)
        w, h = fs.layout(constraints)
        assert w == 800
        assert h == 600
        assert fs.width == 800
        assert fs.height == 600

    def test_layout_active_tight_constraints(self):
        fs = Fullscreen(active=True)
        constraints = BoxConstraints.tight(1024, 768)
        w, h = fs.layout(constraints)
        assert w == 1024
        assert h == 768

    def test_layout_active_with_child(self):
        child = Text(text="全屏内容")
        fs = Fullscreen(child=child, active=True)
        constraints = BoxConstraints(0, 800, 0, 600)
        w, h = fs.layout(constraints)
        assert w == 800
        assert h == 600
        # 子组件的 layout 在 Fullscreen 的 tight 约束下已完成
        # （Text 等叶子组件按自身内容计算尺寸后 clamp 到约束）
        assert child.width > 0

    def test_render_inactive_skipped(self):
        child = Text(text="内容")
        fs = Fullscreen(child=child)

        # 提供一个 mock context
        class MockContext:
            rendered = False

            def save(self):
                pass

            def translate(self, dx, dy):
                pass

            def restore(self):
                pass

            def draw_text(self, *a, **kw):
                self.rendered = True

        ctx = MockContext()
        fs.paint(ctx)
        # 未激活时不应调用 child.render
        assert ctx.rendered is False

    def test_find_component_at_inactive(self):
        child = Text(text="内容")
        fs = Fullscreen(child=child)
        result = fs.find_component_at(10, 10)
        assert result is None

    def test_find_component_at_active(self):
        child = Text(text="内容")
        fs = Fullscreen(child=child, active=True)
        # 激活时 find_component_at 应返回自身（模拟遮罩层效果）
        result = fs.find_component_at(10, 10)
        assert result is not None

    def test_hit_test_inactive(self):
        fs = Fullscreen()
        assert fs.hit_test(100, 100) is False

    def test_hit_test_active(self):
        fs = Fullscreen(active=True)
        assert fs.hit_test(100, 100) is True

    def test_reactive_signal_binding(self):
        active, set_active = create_signal(False)
        fs = Fullscreen(active=active)
        assert fs.active is False
        set_active(True)
        assert fs.active is True
        set_active(False)
        assert fs.active is False

    def test_reactive_visible_binding(self):
        visible, set_visible = create_signal(False)
        fs = Fullscreen()
        fs.visible = visible
        assert fs.active is False
        set_visible(True)
        assert fs.active is True
        set_visible(False)
        assert fs.active is False
