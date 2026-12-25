"""布局系统测试

验证 ``HeadlessRunner`` 驱动的 Flutter 风格布局系统在无头环境下正确工作：
- ``BoxConstraints`` 的 constrain / tighten / loosen / is_tight 等方法
- ``Window`` 将客户区约束传递给子组件
- ``SizedBox`` 强制固定尺寸
- ``Column`` / ``Row`` 的线性布局
- ``Padding`` 添加内边距
- ``Center`` 居中子组件
- ``Container`` 的显式尺寸与背景
- ``resize()`` 后重新布局
"""


from lyncui.ui import (
    BoxConstraints,
    Center,
    Column,
    Container,
    Padding,
    Row,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.core import Component

# ==================== BoxConstraints ====================


class TestBoxConstraints:
    def test_constrain_clamps_to_range(self):
        c = BoxConstraints(min_width=10, max_width=100, min_height=20, max_height=200)
        w, h = c.constrain(50, 50)
        assert w == 50
        assert h == 50

    def test_constrain_clamps_below_min(self):
        c = BoxConstraints(min_width=10, max_width=100, min_height=20, max_height=200)
        w, h = c.constrain(5, 5)
        assert w == 10
        assert h == 20

    def test_constrain_clamps_above_max(self):
        c = BoxConstraints(min_width=10, max_width=100, min_height=20, max_height=200)
        w, h = c.constrain(200, 300)
        assert w == 100
        assert h == 200

    def test_tight_factory(self):
        c = BoxConstraints.tight(50, 60)
        assert c.is_tight()
        assert c.min_width == c.max_width == 50
        assert c.min_height == c.max_height == 60

    def test_loose_factory(self):
        c = BoxConstraints.loose(100, 200)
        assert c.min_width == 0
        assert c.max_width == 100
        assert c.min_height == 0
        assert c.max_height == 200
        assert not c.is_tight()

    def test_expand_factory(self):
        c = BoxConstraints.expand()
        assert c.max_width == float("inf")
        assert c.max_height == float("inf")

    def test_tighten_with_both(self):
        c = BoxConstraints.loose(100, 200)
        t = c.tighten(50, 60)
        assert t.min_width == t.max_width == 50
        assert t.min_height == t.max_height == 60

    def test_loosen(self):
        c = BoxConstraints.tight(50, 60)
        loose = c.loosen()
        assert loose.min_width == 0
        assert loose.min_height == 0
        assert loose.max_width == 50
        assert loose.max_height == 60

    def test_is_tight_true(self):
        assert BoxConstraints.tight(10, 20).is_tight()

    def test_is_tight_false(self):
        assert not BoxConstraints.loose(10, 20).is_tight()

    def test_has_bounded_width(self):
        assert BoxConstraints.loose(100, 200).has_bounded_width
        assert not BoxConstraints.expand().has_bounded_width

    def test_has_bounded_height(self):
        assert BoxConstraints.loose(100, 200).has_bounded_height
        assert not BoxConstraints.expand().has_bounded_height

    def test_deflate(self):
        c = BoxConstraints.tight(100, 100)
        d = c.deflate(left=10, top=10, right=10, bottom=10)
        assert d.min_width == 80
        assert d.max_width == 80


# ==================== Window 布局传递 ====================


class TestWindowLayout:
    def test_window_passes_client_rect_to_child(self, headless_runner):
        """Window 应将客户区尺寸作为 tight 约束传给子组件。"""
        child = SizedBox(width=100, height=50, child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=child)
        runner = headless_runner(win)
        runner.pump_frame()
        # SizedBox 在 400x300 内应保持 100x50
        assert child.width == 100
        assert child.height == 50

    def test_child_fills_window_when_unconstrained(self, headless_runner):
        """无显式尺寸的组件应填充窗口（Window 传 tight 约束）。"""

        class FillChild(Component):
            def __init__(self):
                super().__init__()

            def layout(self, constraints):
                self.width = constraints.max_width
                self.height = constraints.max_height
                return self.width, self.height

        c = FillChild()
        win = Window(title="T", width=400, height=300, child=c)
        runner = headless_runner(win)
        runner.pump_frame()
        assert c.width == 400
        assert c.height == 300

    def test_resize_triggers_relayout(self, headless_runner):
        """resize 后下一帧子组件应使用新尺寸。"""

        class FillChild(Component):
            def __init__(self):
                super().__init__()

            def layout(self, constraints):
                self.width = constraints.max_width
                self.height = constraints.max_height
                return self.width, self.height

        c = FillChild()
        win = Window(title="T", width=400, height=300, child=c)
        runner = headless_runner(win)
        runner.pump_frame()
        assert c.width == 400
        runner.resize(500, 400)
        runner.pump_frame()
        assert c.width == 500
        assert c.height == 400


# ==================== SizedBox ====================


class TestSizedBox:
    def test_sizedbox_forces_explicit_size(self, headless_runner):
        sb = SizedBox(width=120, height=80, child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=sb)
        runner = headless_runner(win)
        runner.pump_frame()
        assert sb.width == 120
        assert sb.height == 80

    def test_sizedbox_without_child(self, headless_runner):
        sb = SizedBox(width=50, height=50)
        win = Window(title="T", width=400, height=300, child=sb)
        runner = headless_runner(win)
        runner.pump_frame()
        assert sb.width == 50
        assert sb.height == 50


# ==================== Column / Row ====================


class TestLinearLayout:
    def test_column_lays_out_children_vertically(self, headless_runner):
        c1 = SizedBox(width=100, height=30)
        c2 = SizedBox(width=100, height=40)
        col = Column(children=[c1, c2])
        win = Window(title="T", width=400, height=300, child=col)
        runner = headless_runner(win)
        runner.pump_frame()
        # Column 自身高度 = 30 + 40 = 70
        assert col.height >= 70
        # 第二个孩子在第一个下方
        assert c2.offset_y >= c1.offset_y + c1.height

    def test_row_lays_out_children_horizontally(self, headless_runner):
        c1 = SizedBox(width=50, height=30)
        c2 = SizedBox(width=60, height=30)
        row = Row(children=[c1, c2])
        win = Window(title="T", width=400, height=300, child=row)
        runner = headless_runner(win)
        runner.pump_frame()
        # Row 自身宽度 = 50 + 60 = 110
        assert row.width >= 110
        # 第二个孩子在第一个右侧
        assert c2.offset_x >= c1.offset_x + c1.width


# ==================== Padding ====================


class TestPadding:
    def test_padding_insets_child(self, headless_runner):
        inner = SizedBox(width=100, height=50)
        pad = Padding(padding=20, child=inner)
        win = Window(title="T", width=400, height=300, child=pad)
        runner = headless_runner(win)
        runner.pump_frame()
        # 内部孩子应偏移 padding 量
        assert inner.offset_x >= 20
        assert inner.offset_y >= 20


# ==================== Center ====================


class TestCenter:
    def test_center_centers_child(self, headless_runner):
        inner = SizedBox(width=100, height=50)
        center = Center(child=inner)
        win = Window(title="T", width=400, height=300, child=center)
        runner = headless_runner(win)
        runner.pump_frame()
        # 居中：x = (400-100)/2 = 150, y = (300-50)/2 = 125
        assert abs(inner.offset_x - 150) < 1
        assert abs(inner.offset_y - 125) < 1


# ==================== Container ====================


class TestContainer:
    def test_container_with_explicit_size(self, headless_runner):
        cont = Container(width=200, height=100, child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=cont)
        runner = headless_runner(win)
        runner.pump_frame()
        assert cont.width == 200
        assert cont.height == 100

    def test_container_renders_background(self, headless_runner):
        from lyncui.core import Color

        cont = Container(width=200, height=100, color=Color(255, 0, 0), child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=cont)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        # Container 应绘制至少一个矩形（背景）
        assert ctx.method_count("draw_rectangle") >= 1


# ==================== 多帧布局稳定性 ====================


class TestLayoutStability:
    def test_multiple_frames_keep_stable_layout(self, headless_runner):
        sb = SizedBox(width=100, height=50, child=Text("hi"))
        win = Window(title="T", width=400, height=300, child=sb)
        runner = headless_runner(win)
        runner.pump_frame()
        w1, h1 = sb.width, sb.height
        runner.pump_frame()
        w2, h2 = sb.width, sb.height
        runner.pump_frame()
        w3, h3 = sb.width, sb.height
        assert (w1, h1) == (w2, h2) == (w3, h3)

    def test_layout_after_resize_uses_new_constraints(self, headless_runner):
        sb = SizedBox(width=100, height=50)
        win = Window(title="T", width=400, height=300, child=sb)
        runner = headless_runner(win)
        runner.pump_frame()
        # SizedBox 尺寸不随窗口变化（它是显式 fixed）
        assert sb.width == 100
        runner.resize(800, 600)
        runner.pump_frame()
        assert sb.width == 100  # 仍是 100
