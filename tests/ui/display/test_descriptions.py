"""Descriptions 描述列表测试。"""

import itertools

import pytest

from tiny_gui.core import Color
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints, Button, Descriptions, DescriptionsItem, Row, Text, Window
from tiny_gui.ui._metrics import descriptions_metrics
from tiny_gui.ui.enums import ComponentSize, DescriptionsLayout

_seq = itertools.count()


def _items(count=4, span=1):
    return [
        DescriptionsItem(key=f"k{i}", label=f"标签{i}", children=f"内容{i}", span=span)
        for i in range(count)
    ]


class TestDescriptionsBasics:
    def test_default(self):
        d = Descriptions(items=_items(2))
        assert d.bordered is False
        assert d.layout_mode == DescriptionsLayout.HORIZONTAL
        assert d.column == 3
        assert d.colon is True

    def test_labels_are_text_with_colon(self):
        d = Descriptions(items=[DescriptionsItem(key="a", label="姓名", children="张三")])
        labels = [w for w in d._managed if isinstance(w, Text) and w.text == "姓名:"]
        assert len(labels) == 1
        assert labels[0].type is not None

    def test_colon_false(self):
        d = Descriptions(items=[DescriptionsItem(key="a", label="姓名", children="张三")], colon=False)
        labels = [w for w in d._managed if isinstance(w, Text) and w.text == "姓名"]
        assert len(labels) == 1

    def test_layout_basic(self):
        d = Descriptions(items=_items(4))
        w, h = d.layout(BoxConstraints(0, 600, 0, 600))
        assert w == 600
        assert h > 0
        assert len(d._cell_rects) == 4

    def test_empty_items(self):
        d = Descriptions()
        assert d.layout(BoxConstraints(0, 300, 0, 300)) == (300, 0)

    def test_duplicate_and_invalid(self):
        with pytest.raises(ValueError):
            Descriptions(items=[DescriptionsItem(key="a"), DescriptionsItem(key="a")])
        with pytest.raises(ValueError):
            DescriptionsItem(key="a", span=0)
        with pytest.raises(ValueError):
            DescriptionsItem(key="")

    def test_unknown_style_key(self):
        with pytest.raises(ValueError):
            DescriptionsItem(key="a", label_style={"font_size": 12, "bogus": 1})
        with pytest.raises(ValueError):
            Descriptions(label_style={"className": "x"})


class TestDescriptionsHeader:
    def test_title_and_extra(self):
        extra = Button(text="编辑")
        d = Descriptions(items=_items(1), title="用户信息", extra=extra)
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert d._title_text is not None
        assert d._title_text.text == "用户信息"
        assert extra.parent is d
        # extra 右对齐
        assert extra.offset_x + extra.width == pytest.approx(600)
        # 内容在标题下方
        assert d._cell_rects[0][1] > 0

    def test_extra_row_aligned_without_overlap(self):
        extra = Row(children=[Button(text="编辑"), Button(text="更多")], spacing=8)
        d = Descriptions(items=_items(1), title="用户信息", extra=extra)
        d.layout(BoxConstraints(0, 600, 0, 600))
        # Row 默认 main_axis_size=MAX，不能用其 layout 返回值当自然宽度
        assert extra.width < 600
        assert extra.offset_x + extra.width == pytest.approx(600)
        assert extra.offset_x >= d._title_text.width

    def test_title_metric_font(self):
        d = Descriptions(items=_items(1), title="标题", size=ComponentSize.LARGE)
        assert d._title_text.font_size == descriptions_metrics(ComponentSize.LARGE)["title_font_size"]

    def test_extra_runtime_update(self):
        d = Descriptions(items=_items(1))
        btn = Button(text="操作")
        d.extra = btn
        assert btn.parent is d
        d.extra = None
        assert btn.parent is not d


class TestDescriptionsColumns:
    def test_span_wraps_row(self):
        items = [
            DescriptionsItem(key="a", label="A", children="1"),
            DescriptionsItem(key="b", label="B", children="2"),
            DescriptionsItem(key="c", label="C", children="3"),
            DescriptionsItem(key="d", label="D", children="4", span=2),
        ]
        d = Descriptions(items=items)
        d.layout(BoxConstraints(0, 600, 0, 600))
        rects = d._cell_rects
        assert len(rects) == 4
        assert rects[3][1] > rects[0][1]
        # span 钳制为剩余列宽
        assert rects[3][2] == pytest.approx(400)

    def test_span_clamped_to_columns(self):
        d = Descriptions(items=[DescriptionsItem(key="a", label="A", children="1", span=9)])
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert d._cell_rects[0][2] == pytest.approx(600)

    def test_bordered_row_fills_remaining_columns(self):
        items = [
            DescriptionsItem(key="a", label="A", children="1"),
            DescriptionsItem(key="b", label="B", children="2"),
            DescriptionsItem(key="c", label="C", children="3"),
        ]
        d = Descriptions(items=items, bordered=True, column=2)
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert len(d._filler_rects) == 1
        fx, fy, fw, fh = d._filler_rects[0]
        assert (fx, fw) == (pytest.approx(300), pytest.approx(300))
        last = d._cell_rects[2]
        assert (fy, fh) == (last[1], last[3])

    def test_unbordered_no_filler(self):
        d = Descriptions(items=_items(3), column=2)
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert d._filler_rects == []

    def test_responsive_column(self, monkeypatch):
        class _Data:
            breakpoint = "xs"

        monkeypatch.setattr(
            "tiny_gui.ui.display.descriptions.MediaQuery.of", staticmethod(lambda comp: _Data())
        )
        d = Descriptions(items=_items(2), column={"xs": 1, "md": 3})
        assert d._effective_column() == 1
        d.layout(BoxConstraints(0, 600, 0, 600))
        # 单列：每项独占一行
        assert d._cell_rects[0][2] == pytest.approx(600)
        assert d._cell_rects[1][1] > d._cell_rects[0][1]

    def test_responsive_fallback(self, monkeypatch):
        class _Data:
            breakpoint = "sm"

        monkeypatch.setattr(
            "tiny_gui.ui.display.descriptions.MediaQuery.of", staticmethod(lambda comp: _Data())
        )
        d = Descriptions(column={"md": 2})
        assert d._effective_column() == 3

    def test_invalid_column(self):
        with pytest.raises(ValueError):
            Descriptions(column=0)
        with pytest.raises(ValueError):
            Descriptions(column={"xxl": 2})
        with pytest.raises(ValueError):
            Descriptions(column={"xs": 0})


class TestDescriptionsLayoutModes:
    def test_vertical_positions(self):
        d = Descriptions(
            items=[DescriptionsItem(key="a", label="标签", children="内容")],
            layout="vertical",
        )
        assert d.layout_mode == DescriptionsLayout.VERTICAL
        d.layout(BoxConstraints(0, 600, 0, 600))
        label = next(w for w in d._managed if isinstance(w, Text) and w.text == "标签:")
        content = next(w for w in d._managed if isinstance(w, Text) and w.text == "内容")
        assert content.offset_y > label.offset_y
        assert label.offset_x == content.offset_x

    def test_horizontal_positions(self):
        d = Descriptions(items=[DescriptionsItem(key="a", label="标签", children="内容")])
        d.layout(BoxConstraints(0, 600, 0, 600))
        label = next(w for w in d._managed if isinstance(w, Text) and w.text == "标签:")
        content = next(w for w in d._managed if isinstance(w, Text) and w.text == "内容")
        assert content.offset_x > label.offset_x
        assert content.offset_y == label.offset_y

    def test_component_label_and_content(self):
        label = Text(text="自定义标签")
        content = Text(text="自定义内容")
        d = Descriptions(items=[DescriptionsItem(key="a", label=label, children=content)])
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert label.parent is d and content.parent is d
        assert content.offset_x > label.offset_x

    def test_bordered_bands(self):
        d = Descriptions(items=_items(2), bordered=True)
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert len(d._bands) == 2

    def test_vertical_band_stops_before_content(self):
        d = Descriptions(
            items=[DescriptionsItem(key="a", label="标签", children="内容")],
            layout="vertical",
            bordered=True,
        )
        d.layout(BoxConstraints(0, 600, 0, 600))
        content = next(w for w in d._managed if isinstance(w, Text) and w.text == "内容")
        band = d._bands[0]
        assert band[1] + band[3] <= content.offset_y
        assert band[1] + band[3] <= d._cell_rects[0][1] + d._cell_rects[0][3]

    def test_bordered_cells_share_row_height(self):
        items = [
            DescriptionsItem(key="a", label="A", children="短"),
            DescriptionsItem(key="b", label="B", children="第一行\n第二行"),
        ]
        d = Descriptions(items=items, bordered=True, column=2)
        d.layout(BoxConstraints(0, 600, 0, 600))
        rects = d._cell_rects
        assert rects[0][3] == rects[1][3] > 38
        # 标签带与单元格边框保持同高，避免行内边框错位
        assert d._bands[0][3] == rects[0][3]

    def test_unbordered_no_bands(self):
        d = Descriptions(items=_items(2))
        d.layout(BoxConstraints(0, 600, 0, 600))
        assert d._bands == []


class TestDescriptionsSizes:
    def test_size_metrics(self):
        d = Descriptions(items=_items(1), size="large")
        assert d.size == ComponentSize.LARGE
        metrics = descriptions_metrics(ComponentSize.LARGE)
        labels = [w for w, kind in d._texts if kind == "label"]
        assert labels[0].font_size == metrics["label_font_size"]

    def test_size_change_updates_fonts(self):
        d = Descriptions(items=_items(1), size="small")
        d.size = ComponentSize.LARGE
        metrics = descriptions_metrics(ComponentSize.LARGE)
        labels = [w for w, kind in d._texts if kind == "label"]
        assert labels[0].font_size == metrics["label_font_size"]

    def test_theme_change_updates_fonts(self):
        d = Descriptions(items=_items(1))
        called = []
        d.request_layout = lambda: called.append(True)
        d._on_theme_changed("light")
        assert called


class TestDescriptionsColors:
    """主题切换与 override 必须反映到最终 draw_text 的文字颜色。"""

    @staticmethod
    def _drawn_colors(ctx):
        return {
            call["text"]: call["color"]
            for call in ctx.calls
            if call["method"] == "draw_text"
        }

    @staticmethod
    def _mount(component):
        win = Window(title="descriptions", width=700, height=260, child=component)
        runner = HeadlessRunner(win)
        runner.setup()
        runner.pump_frame()
        return win, runner

    def test_colors_refresh_on_theme_switch_including_existing_title(self):
        before = theme_manager.current_theme.name
        light, dark = f"_desc_light_{next(_seq)}", f"_desc_dark_{next(_seq)}"
        themes = {
            light: Theme(SeedTokens(name=light, components={"Descriptions": {
                "label_color": "#112233", "content_color": "#445566",
                "title_color": "#778899", "label_bg": "#EEDDCC",
            }})),
            dark: Theme(SeedTokens(name=dark, components={"Descriptions": {
                "label_color": "#AABBCC", "content_color": "#CCDDEE",
                "title_color": "#F1E2D3", "label_bg": "#123456",
            }})),
        }
        for theme in themes.values():
            theme_manager.register(theme)
        try:
            theme_manager.set_theme(light)
            d = Descriptions(
                title="个人信息",
                bordered=True,
                items=[DescriptionsItem(key="a", label="姓名", children="张三")],
            )
            _win, runner = self._mount(d)
            try:
                # Snapshot the existing title before switching; it must update, not just newly created texts.
                title = d._title_text
                assert title is not None
                # Host pump ctx only provides frame calls; render directly via a recording context.
                from ._spy_context import SpyContext

                title_color = themes[light].components["Descriptions"]["title_color"]
                assert title.color == Color.from_hex(title_color)
                theme_manager.set_theme(dark)
                runner.pump_frame()
                assert d._title_text is title
                ctx = SpyContext()
                d.render(ctx)
                drawn = self._drawn_colors(ctx)
                assert drawn["个人信息"] == Color.from_hex("#F1E2D3")
                assert drawn["姓名:"] == Color.from_hex("#AABBCC")
                assert drawn["张三"] == Color.from_hex("#CCDDEE")
                # Label band uses the new token in the actual painted rectangles after layout.
                d.layout(BoxConstraints(0, 600, 0, 400))
                ctx = SpyContext()
                d.render(ctx)
                fills = [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]
                assert Color.from_hex("#123456") in fills
                assert Color.from_hex("#EEDDCC") not in fills
                assert d._title_text is title
            finally:
                runner.teardown()
        finally:
            theme_manager.set_theme(before)

    def test_explicit_colors_and_user_components_survive_theme_switch(self):
        before = theme_manager.current_theme.name
        light, dark = f"_desc_explicit_light_{next(_seq)}", f"_desc_explicit_dark_{next(_seq)}"
        for name, color in [(light, "#112233"), (dark, "#334455")]:
            theme_manager.register(Theme(SeedTokens(name=name, components={"Descriptions": {
                "label_color": color, "content_color": color, "title_color": color,
            }})))
        custom_label = Color.from_hex("#AA0000")
        custom_content = Color.from_hex("#00AA00")
        item_override = Color.from_hex("#0000AA")
        user_label = Text(text="UserLabel", color=Color.from_hex("#123123"))
        user_content = Text(text="UserContent", color=Color.from_hex("#321321"))
        try:
            theme_manager.set_theme(light)
            d = Descriptions(
                title="Title",
                items=[
                    DescriptionsItem(key="styles", label="Label", children="Content",
                                     label_style={"color": item_override},
                                     content_style={"color": item_override}),
                    DescriptionsItem(key="users", label=user_label, children=user_content),
                ],
            )
            # Both component styles are installed after switching to light.
            d2 = Descriptions(
                items=[DescriptionsItem(key="global", label="GlobalLabel", children="GlobalContent")],
                label_style={"color": custom_label},
                content_style={"color": custom_content},
            )
            # Test theme listeners directly; these unit objects are not mounted on a Window.
            d.on_mount()
            d2.on_mount()
            theme_manager.set_theme(dark)
            d.layout(BoxConstraints(0, 600, 0, 400))
            d2.layout(BoxConstraints(0, 600, 0, 400))
            from ._spy_context import SpyContext

            ctx = SpyContext()
            d.render(ctx)
            drawn = self._drawn_colors(ctx)
            assert drawn["Title"] == Color.from_hex("#334455")
            assert drawn["Label:"] == item_override
            assert drawn["Content"] == item_override
            assert drawn["UserLabel"] == Color.from_hex("#123123")
            assert drawn["UserContent"] == Color.from_hex("#321321")
            assert user_label.color == Color.from_hex("#123123")
            assert user_content.color == Color.from_hex("#321321")

            theme_manager.set_theme(dark)
            ctx = SpyContext()
            d2.render(ctx)
            drawn = self._drawn_colors(ctx)
            assert drawn["GlobalLabel:"] == custom_label
            assert drawn["GlobalContent"] == custom_content
        finally:
            d.on_unmount()
            d2.on_unmount()
            theme_manager.set_theme(before)
