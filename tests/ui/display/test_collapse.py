from unittest.mock import MagicMock

import pytest

from tiny_gui.core.animation import AnimationFrame
from tiny_gui.ui import BoxConstraints, Collapse, Text
from tiny_gui.ui._metrics import collapse_metrics
from tiny_gui.ui.display.collapse import CollapseItem


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class TestCollapseItem:
    def test_default(self):
        item = CollapseItem(label="标题", key="a")
        assert item.label == "标题"
        assert item.key == "a"
        assert item.children is None
        assert item.disabled is False

    def test_with_child(self):
        child = Text(text="内容")
        item = CollapseItem(label="标题", key="a", children=child)
        assert item.children is not None

    def test_disabled(self):
        item = CollapseItem(label="禁用", key="a", disabled=True)
        assert item.disabled is True

    def test_key_required(self):
        with pytest.raises(ValueError):
            Collapse(items=[CollapseItem(label="A", key="")])


class TestCollapse:
    def test_default(self):
        c = Collapse()
        assert c.accordion is False
        assert c.items == []
        assert c.active_key == []

    def test_with_items(self):
        items = [
            CollapseItem(label="项目1", key="1"),
            CollapseItem(label="项目2", key="2"),
        ]
        c = Collapse(items=items)
        assert len(c.items) == 2

    def test_accordion(self):
        c = Collapse(accordion=True)
        assert c.accordion is True

    def test_layout(self):
        items = [
            CollapseItem(label="项目1", key="1", children=Text(text="内容1")),
            CollapseItem(label="项目2", key="2", children=Text(text="内容2")),
        ]
        c = Collapse(items=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_empty(self):
        c = Collapse()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_active_key_toggle_without_window_snaps_progress(self):
        items = [CollapseItem(label="A", key="a", children=Text(text="内容"))]
        c = Collapse(items=items)
        item = items[0]
        assert item._progress == 0.0
        c._toggle_key("a")
        c._start_toggle_anim()
        assert c.active_key == ["a"]
        assert item._progress == 1.0

    def test_programmatic_active_key_is_silent(self):
        calls = []
        items = [CollapseItem(label="A", key="a")]
        c = Collapse(items=items, on_change=calls.append)
        c.active_key = ["a"]
        assert calls == []
        assert c.active_key == ["a"]

    def test_unknown_key_rejected(self):
        c = Collapse(items=[CollapseItem(label="A", key="a")])
        with pytest.raises(ValueError):
            c.active_key = ["nope"]

    def test_accordion_rejects_multiple_keys(self):
        c = Collapse(
            items=[CollapseItem(label="A", key="a"), CollapseItem(label="B", key="b")],
            accordion=True,
        )
        with pytest.raises(ValueError):
            c.active_key = ["a", "b"]

    def test_toggle_animates_progress_with_window(self):
        root = _MockRoot()
        items = [CollapseItem(label="A", key="a", children=Text(text="内容"))]
        c = Collapse(items=items)
        c.parent = root
        item = items[0]
        c._toggle_key("a")
        c._start_toggle_anim()
        assert c._anim_ctrl.is_running is True
        assert root.animation_manager.register.called
        assert 0.0 <= item._progress <= 1.0
        c._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.15))
        assert 0.0 < item._progress < 1.0
        c._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.15))
        assert item._progress == pytest.approx(1.0)

    def test_toggle_off_animates_to_zero(self):
        root = _MockRoot()
        items = [CollapseItem(label="A", key="a", children=Text(text="内容"))]
        c = Collapse(items=items, active_key=["a"])
        c.parent = root
        item = items[0]
        assert item._progress == 1.0
        c._toggle_key("a")
        c._start_toggle_anim()
        c._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.3))
        assert item._progress == pytest.approx(0.0)

    def test_click_second_header_after_first_expanded_toggles_second(self):
        """回归：展开首项后，点击第二个表头必须切换第二项，不能命中第三项。

        历史事故：命中偏移漏算内容区 ``contentPadding×2``，展开首项后下方表头
        的命中区域整体上移 32px，点击第二个表头下半部会落到第三个表头上。
        """
        items = [
            CollapseItem(label="A", key="a", children=Text(text="内容A")),
            CollapseItem(label="B", key="b", children=Text(text="内容B")),
            CollapseItem(label="C", key="c", children=Text(text="内容C")),
        ]
        c = Collapse(items=items, active_key=["a"])
        c.layout(BoxConstraints(0, 500, 0, 500))
        header_h = c._get_header_height()
        pad = collapse_metrics()["content_padding"]
        # 与 layout 同源的表头 top：表头 + (内容高 + 上下 contentPadding) × 进度
        second_top = header_h + (items[0].children.height + pad * 2) * items[0]._progress
        event = type("E", (), {"local_y": second_top + header_h * 0.8, "mouse": object()})()
        c._handle_mouse_down(event)
        assert c.active_key == ["a", "b"]

    def test_preferred_height_matches_layout_with_expanded_content(self):
        child = Text(text="内容")
        items = [CollapseItem(label="A", key="a", children=child)]
        c = Collapse(items=items, active_key=["a"])
        header_h = c._get_header_height()
        pad = collapse_metrics()["content_padding"]
        _, pref_h = c.get_preferred_size()
        assert pref_h == pytest.approx(header_h + (child.get_preferred_size()[1] + pad * 2))
        _, layout_h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert layout_h == pytest.approx(pref_h)

    def test_layout_uses_progress_height(self):
        child = Text(text="内容")
        items = [CollapseItem(label="A", key="a", children=child)]
        c = Collapse(items=items)
        item = items[0]
        item._progress = 0.5
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        child_h = child.get_preferred_size()[1]
        # antd：面板内容带 contentPadding（16 四边），按展开进度计入高度
        pad = collapse_metrics()["content_padding"]
        assert h == pytest.approx(46 + (child_h + pad * 2) * 0.5)


class TestCollapseItemExtras:
    def _mount(self, root, width=520, height=320):
        from tiny_gui.platform.headless import HeadlessRunner
        from tiny_gui.ui import Window

        win = Window(title="t", width=width, height=height, children=[root])
        runner = HeadlessRunner(win)
        runner.setup()
        runner.pump_frame()
        return win, runner

    def test_item_children_extra_and_show_arrow_defaults(self):
        item = CollapseItem(label="A", key="a", children=Text("内容"))
        assert item.children is not None
        assert item.extra is None
        assert item.show_arrow is True

        item2 = CollapseItem(label="B", key="b", extra=Text("附加"), show_arrow=False)
        assert item2.show_arrow is False

    def test_old_child_param_removed(self):
        try:
            CollapseItem(label="A", key="a", child=Text("内容"))
        except TypeError:
            pass
        else:  # pragma: no cover
            raise AssertionError("CollapseItem child 已移除，应抛 TypeError")

    def test_extra_layout_and_click_independent(self):
        extra = Text("详情")
        item = CollapseItem(label="A", key="a", children=Text("内容"), extra=extra)
        collapse = Collapse(items=[item])
        _, runner = self._mount(collapse)
        try:
            assert extra.parent is collapse
            assert extra.width > 0
            assert extra.offset_x > collapse.width / 2
            # 点击 extra 区域仍切换面板（行级命中）
            collapse._handle_mouse_down(type("E", (), {"local_y": extra.offset_y + 2, "mouse": object()})())
            assert collapse.active_key == ["a"]
        finally:
            runner.teardown()

    def test_show_arrow_false_hides_arrow(self):
        from tiny_gui.ui import BoxConstraints

        from ._spy_context import SpyContext

        item = CollapseItem(label="A", key="a", show_arrow=False)
        collapse = Collapse(items=[item])
        collapse.layout(BoxConstraints.tight(300, 200))
        ctx = SpyContext()
        collapse.render(ctx)
        # 无箭头绘制：既无图标组件绘制也无三角 glyph 文本
        assert all(call["method"] != "draw_polygon" for call in ctx.calls)
