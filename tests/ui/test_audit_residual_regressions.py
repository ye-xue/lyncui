"""docs/AUDIT_component_2026-11-23.md §10.2 残尾（R1–R14）回归测试。

覆盖 2026-11-25 复核确认的遗留项：

- R1/R2 Disabled：恢复子组件自身 disabled / 保护响应式绑定 / 动态 add_child 传播 /
  单子组件透明代理父约束
- R3 Splitter：零宽分割条拖拽结束后按命中带判 hover
- R4 Segmented：窄约束下项宽收敛、标签不越出槽位
- R5 GridView / Wrap：无界约束按内容固有尺寸收敛（不再把 10000 当真实宽度）
- R6 For：重复 key 槽位复用旧节点并正常卸载
- R7 Switch：命中分支未变不执行 builder
- R8 Upload / Carousel：绘制裁剪到布局矩形
- R9–R12 Border docstring / Stack 首选尺寸 / RouterView 首选尺寸 / Container 约束取交集
- R14 theme_cache 死代码已删除（见 tests/ui/display/test_theme_cache.py）
"""

import re

import pytest

from lyncui import create_signal
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import (
    BoxConstraints,
    Button,
    Carousel,
    Container,
    Disabled,
    For,
    GridView,
    Positioned,
    RouterView,
    Segmented,
    Splitter,
    SplitterPanel,
    Stack,
    Text,
    Upload,
    Wrap,
)
from lyncui.ui.control_flow import Match, Switch
from lyncui.ui.core import Component
from lyncui.ui.effects import Border

# ==================== R1/R2：Disabled ====================


class _FillChild(Component):
    """填充型子组件：按 tight 约束撑满（用于验证透明代理）。"""

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(constraints.max_width, constraints.max_height)
        return (self.width, self.height)


class TestDisabledResiduals:
    def test_enable_keeps_child_own_disabled(self):
        """启用包装器时恢复原值，而不是强制写 False。"""
        child = Button(text="x", disabled=True)
        wrapper = Disabled(disabled=True, child=child)
        wrapper.mount()

        assert child.disabled is True
        wrapper.disabled = False
        assert child.disabled is True, "子组件自身的 disabled=True 不应被包装器覆盖"

    def test_reactive_child_binding_survives_wrapper_toggle(self):
        """带响应式 disabled 绑定的子组件不被静态改写，绑定继续生效。"""
        sig, set_disabled = create_signal(False)
        child = Button(text="x", disabled=sig)
        wrapper = Disabled(disabled=True, child=child)
        wrapper.mount()

        assert child.disabled is False
        set_disabled(True)
        assert child.disabled is True

        wrapper.disabled = False
        set_disabled(False)
        assert child.disabled is False, "包装器启用后响应式绑定仍应生效"

    def test_add_child_while_disabled_propagates(self):
        """运行期新增子树也要传播，启用时恢复。"""
        wrapper = Disabled(disabled=True)
        wrapper.mount()

        child = Button(text="new")
        wrapper.add_child(child)
        assert child.disabled is True

        wrapper.disabled = False
        assert child.disabled is False

    def test_single_child_layout_proxies_tight_constraints(self):
        """红线 11：父约束原样下传，填充型子组件不收缩。"""
        wrapper = Disabled(disabled=False, child=_FillChild())
        wrapper.mount()

        width, height = wrapper.layout(BoxConstraints.tight(300, 200))
        assert (width, height) == (300, 200)
        child = wrapper.children[0]
        assert (child.width, child.height) == (300, 200)
        assert (wrapper.width, wrapper.height) == (300, 200)

    def test_empty_layout_returns_zero(self):
        wrapper = Disabled(disabled=False)
        wrapper.mount()
        assert wrapper.layout(BoxConstraints(0, 500, 0, 500)) == (0, 0)


# ==================== R3：Splitter ====================


def _mouse(event_type: EventType, x: float, y: float, target) -> MouseInputEvent:
    event = MouseInputEvent(event_type, MouseEvent(int(x), int(y)))
    event.current_target = target
    return event


def _make_splitter() -> Splitter:
    splitter = Splitter(
        children=[SplitterPanel(child=Text("L")), SplitterPanel(child=Text("R"))],
        orientation="horizontal",
    )
    splitter.layout(BoxConstraints(0, 500, 0, 300))
    return splitter


class TestSplitterHover:
    def test_drag_end_keeps_hover_on_zero_width_bar(self):
        splitter = _make_splitter()
        bar = splitter._bar_widgets[0]
        assert bar.width == 0

        abs_x, abs_y = bar.get_absolute_position()
        bar.dragging = True
        bar._on_mouse_up(_mouse(EventType.MOUSE_UP, abs_x, abs_y + 10, bar))

        assert bar.hovered is True, "拖拽结束后指针仍在 ±bar_size/2 命中带内应保持 hover"
        assert splitter.panels[0].collapsed is False

    def test_mouse_move_restores_hover_without_enter(self):
        splitter = _make_splitter()
        bar = splitter._bar_widgets[0]
        bar.hovered = False

        abs_x, abs_y = bar.get_absolute_position()
        bar._on_mouse_move(_mouse(EventType.MOUSE_MOVE, abs_x, abs_y + 10, bar))

        assert bar.hovered is True


# ==================== R4：Segmented ====================


class TestSegmentedWidths:
    def _seg(self, **kwargs) -> Segmented:
        return Segmented(
            options=["很长很长的标签甲", "很长很长的标签乙", "很长很长的标签丙"],
            **kwargs,
        )

    def test_non_block_shrinks_into_constraints(self):
        seg = self._seg()
        seg.layout(BoxConstraints(0, 120, 0, 100))

        assert seg.width <= 120
        assert seg._item_rects
        for x, _y, item_w, _h in seg._item_rects:
            assert x >= 0
            assert x + item_w <= seg.width + 1e-6, "项矩形不得越出布局矩形"

        for child in seg.children:
            assert child.offset_x >= 0
            assert child.offset_x + child.width <= seg.width + 1e-6, "标签不得画到项外"

    def test_block_mode_fits_available_width(self):
        seg = self._seg(block=True)
        seg.layout(BoxConstraints(0, 90, 0, 100))

        assert seg.width == pytest.approx(90)
        total = sum(item_w for _x, _y, item_w, _h in seg._item_rects)
        assert total <= seg.width + 1e-6


# ==================== R5：GridView / Wrap 无界约束 ====================


class TestUnboundedExtent:
    def test_grid_view_unbounded_width_uses_content(self):
        children = [Text("a"), Text("bb")]
        grid = GridView(children=children, columns=2, spacing=10)
        grid.mount()

        max_pref = max(child.get_preferred_size()[0] for child in children)
        width, _height = grid.layout(BoxConstraints(0, float("inf"), 0, float("inf")))

        assert width < 1000, "无界宽度不得把 10000 当自身宽度"
        assert width == pytest.approx(max(max_pref, 1.0) * 2 + 10)

    def test_wrap_unbounded_width_uses_content(self):
        children = [Text("a"), Text("bb"), Text("ccc")]
        wrap = Wrap(children=children, spacing=5)
        wrap.mount()

        expected = sum(child.get_preferred_size()[0] for child in children) + 5 * 2
        width, _height = wrap.layout(BoxConstraints(0, float("inf"), 0, float("inf")))

        assert width < 1000, "无界宽度不得把 10000 当自身宽度"
        assert width == pytest.approx(expected)


# ==================== R6：For 重复 key ====================


class _Probe(Text):
    def __init__(self, text, log):
        super().__init__(text=text)
        self._unmount_log = log

    def on_unmount(self):
        self._unmount_log.append(self.text)
        super().on_unmount()


class TestForDuplicateKey:
    def test_duplicate_rows_are_unmounted_on_rebuild(self):
        log = []
        for_each = For(
            each=[1, 2],
            key=lambda item: "dup",
            builder=lambda item: _Probe(str(item), log),
        )
        for_each.mount()
        old_children = list(for_each.children)
        assert len(old_children) == 2

        for_each.each = [3, 4]

        assert len(log) == 2, "重复 key 的旧行必须在重建时卸载"
        assert all(not child._is_mounted for child in old_children)
        assert [child.text for child in for_each.children] == ["3", "4"]


# ==================== R7：Switch 分支未变 ====================


class TestSwitchBuilderReuse:
    def test_unchanged_branch_does_not_rerun_builder(self):
        sig, set_sig = create_signal(1)
        built = []

        def builder():
            built.append(len(built))
            return Text(f"v{len(built)}")

        switch = Switch(cases=[Match(when=sig, builder=builder)])
        switch.mount()
        assert built == [0]
        child = switch.children[0]

        set_sig(2)  # 真值仍为 True → 命中分支不变

        assert built == [0], "分支未变不得重新执行 builder"
        assert switch.children[0] is child


# ==================== R8：Upload / Carousel 绘制边界 ====================


class _RecordingContext:
    def __init__(self):
        self.rects = []
        self.clips = []
        self.clip_saves = 0

    # 文本测量
    def measure_text(self, text, font):
        return (len(str(text)) * 7.0, font.size)

    # 裁剪
    def save_clip(self):
        self.clip_saves += 1

    def clip_rect(self, x, y, width, height):
        self.clips.append((x, y, width, height))

    def restore_clip(self):
        pass

    # 绘制（只记录几何）
    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=0, radius=0, dash=False):
        self.rects.append(rect)

    def draw_text(self, text, rect, font, color=None):
        self.rects.append(rect)

    def draw_line(self, *args, **kwargs):
        pass

    def draw_ellipse(self, rect, fill_color=None):
        self.rects.append(rect)


class TestDrawingBounds:
    def test_upload_clips_to_layout_rect(self, tmp_path):
        upload = Upload()
        path = tmp_path / "very-long-file-name.txt"
        path.write_bytes(b"x")
        upload.add_files([str(path)])
        upload.layout(BoxConstraints.tight(80, 140))

        ctx = _RecordingContext()
        upload.render(ctx)

        assert ctx.clip_saves == 1
        assert ctx.clips == [(0, 0, 80, 140)]
        for rect in ctx.rects:
            assert rect.width >= 0, "窄宽下不得产生负宽度矩形"
            assert rect.height >= 0

    def test_carousel_indicators_stay_inside(self):
        carousel = Carousel(children=[Text(f"page{i}") for i in range(30)])
        carousel.layout(BoxConstraints.tight(100, 60))

        ctx = _RecordingContext()
        carousel._render_indicators(ctx)

        assert 0 < len(ctx.rects) < 30, "放不下的指示点应跳过"
        for rect in ctx.rects:
            assert rect.x >= 0
            assert rect.x + rect.width <= carousel.width + 1e-6

    def test_carousel_arrows_clamped_in_narrow_layout(self):
        carousel = Carousel(children=[Text("a")], arrows=True)
        carousel.layout(BoxConstraints.tight(30, 60))

        left, right = carousel._arrow_rects()
        assert left.x >= 0 and left.x + left.width <= carousel.width + 1e-6
        assert right.x >= 0 and right.x + right.width <= carousel.width + 1e-6


# ==================== R9–R12：文档 / 首选尺寸 / 约束 ====================


class TestPreferredSizeAndDocs:
    def test_border_docstring_uses_border_width(self):
        doc = Border.__doc__ or ""
        assert "border_width=" in doc
        assert re.search(r"(?<!border_)width=", doc) is None, "示例不得再使用不存在的 width="

    def test_stack_preferred_size_no_magic_100(self):
        positioned_only = Stack(children=[Positioned(left=0, top=0, child=Text("p"))])
        assert positioned_only.get_preferred_size() == (0, 0)

        text_only = Stack(children=[Text("abc")])
        expected = Text("abc").get_preferred_size()
        assert text_only.get_preferred_size() == expected

    def test_router_view_preferred_size_without_page(self):
        assert RouterView().get_preferred_size() == (0, 0)

    def test_container_extra_constraints_intersect_parent(self):
        box = Container(
            child=Text("x"),
            constraints=BoxConstraints(min_width=100, max_width=100),
        )
        width, _height = box.layout(BoxConstraints(0, 50, 0, 50))
        assert width <= 50, "additional 约束不得把父约束上限放宽"
