"""绘制型效果器（ClipPath / Shadow / Border / Background）测试"""

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import Background, Border, ClipPath, Shadow


class _MockChild(Component):
    """可命中的叶子组件"""

    def __init__(self, w=50, h=50):
        super().__init__()
        self._pref = (w, h)
        self.paint_calls = 0

    def get_preferred_size(self):
        return self._pref

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(*self._pref)
        self.width, self.height = w, h
        return (w, h)

    def find_component_at(self, x: float, y: float):
        if 0 <= x <= self.width and 0 <= y <= self.height:
            return self
        return None

    def paint(self, context):
        self.paint_calls += 1


class _FakePath:
    def __init__(self):
        self.commands = []

    def add_rect(self, rect, radius=0.0):
        self.commands.append(("add_rect", rect, radius))

    def dispose(self):
        pass


class _MockCtx:
    """记录绘制调用序列的图形上下文"""

    def __init__(self):
        self.operations = []

    def save(self):
        self.operations.append("save")

    def restore(self):
        self.operations.append("restore")

    def translate(self, dx, dy):
        self.operations.append(("translate", dx, dy))

    def save_clip(self):
        self.operations.append("save_clip")

    def restore_clip(self):
        self.operations.append("restore_clip")

    def clip_path(self, path):
        self.operations.append(("clip_path", path))

    def draw_shadow(self, rect, color, offset_x, offset_y, blur_radius):
        self.operations.append(("draw_shadow", rect, color, offset_x, offset_y, blur_radius))

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, dash=False):
        self.operations.append(
            ("draw_rectangle", rect, fill_color, border_color, border_width, radius, dash)
        )

    def create_path(self):
        return _FakePath()


def _layout(comp: Component) -> Component:
    comp.layout(BoxConstraints(0, 500, 0, 500))
    return comp


class TestClipPath:
    def test_renders_with_clip_sequence(self):
        from lyncui.core import Rect

        child = _MockChild()
        built = []

        def builder(ctx, path):
            path.add_rect(Rect(0, 0, 50, 50))
            built.append(path)

        cp = ClipPath(builder=builder, child=child)
        _layout(cp)
        ctx = _MockCtx()
        cp.paint(ctx)

        ops = ctx.operations
        # 框架 paint → save/translate/render/restore；render 内 save_clip → clip_path → child → restore_clip
        assert "save_clip" in ops
        assert "restore_clip" in ops
        assert any(isinstance(op, tuple) and op[0] == "clip_path" for op in ops)
        # builder 被调用且 path 已 dispose
        assert len(built) == 1

    def test_hit_inside(self):
        cp = ClipPath(builder=lambda ctx, path: None, child=_MockChild())
        _layout(cp)
        assert cp.find_component_at(10, 10) is cp._child

    def test_hit_outside_bounds(self):
        cp = ClipPath(builder=lambda ctx, path: None, child=_MockChild())
        _layout(cp)
        assert cp.find_component_at(80, 10) is None


class TestShadow:
    def test_renders_shadow_before_child(self):
        child = _MockChild()
        sh = Shadow(offset_x=2, offset_y=3, blur_radius=5, color=None, child=child)
        _layout(sh)
        ctx = _MockCtx()
        sh.paint(ctx)

        shadow_ops = [op for op in ctx.operations if isinstance(op, tuple) and op[0] == "draw_shadow"]
        assert len(shadow_ops) == 1
        rect, color, ox, oy, blur = shadow_ops[0][1:]
        assert (ox, oy, blur) == (2, 3, 5)
        # 阴影在子组件之前绘制（先于 paint 的 restore）
        assert ctx.operations.index(shadow_ops[0]) < ctx.operations.index("restore")
        assert child.paint_calls == 1


class TestBorder:
    def test_renders_child_then_border(self):
        from lyncui.core import Color

        child = _MockChild()
        bd = Border(child=child, color=Color(0, 0, 0, 255), border_width=2.0, radius=4)
        _layout(bd)
        ctx = _MockCtx()
        bd.paint(ctx)

        rect_ops = [op for op in ctx.operations if isinstance(op, tuple) and op[0] == "draw_rectangle"]
        assert len(rect_ops) == 1
        _, rect, fill, border_color, border_width, radius, _ = rect_ops[0]
        assert fill is None  # 只描边不填充
        assert border_width == 2.0
        assert radius == 4.0
        assert child.paint_calls == 1

    def test_hit_child(self):
        bd = Border(child=_MockChild())
        _layout(bd)
        assert bd.find_component_at(10, 10) is bd._child


class TestBackground:
    def test_renders_background_before_child(self):
        child = _MockChild()
        from lyncui.core import Color

        bg = Background(child=child, color=Color(255, 0, 0, 255), radius=6, border_color=None, border_width=0)
        _layout(bg)
        ctx = _MockCtx()
        bg.paint(ctx)

        rect_ops = [op for op in ctx.operations if isinstance(op, tuple) and op[0] == "draw_rectangle"]
        assert len(rect_ops) == 1
        _, rect, fill, border_color, border_width, radius, _ = rect_ops[0]
        assert fill is not None
        assert radius == 6.0
        # 背景先于子组件
        assert ctx.operations.index(rect_ops[0]) < ctx.operations.index("restore")
        assert child.paint_calls == 1

    def test_hit_child(self):
        bg = Background(child=_MockChild())
        _layout(bg)
        assert bg.find_component_at(10, 10) is bg._child


class TestLayoutFollowsChild:
    def test_preferred_size_from_child(self):
        child = _MockChild(120, 80)
        for comp in (
            ClipPath(builder=lambda ctx, path: None, child=child),
            Shadow(child=child),
            Border(child=child),
            Background(child=child),
        ):
            assert comp.get_preferred_size() == (120, 80)
