from lyncui.ui import BoxConstraints, Tabs, Text
from lyncui.ui.navigation.tabs import TabItem


class TestTabItem:
    def test_default(self):
        item = TabItem("标签", "标签")
        assert item.label == "标签"
        assert item.children is None
        assert item.disabled is False

    def test_with_child(self):
        child = Text(text="内容")
        item = TabItem("标签", "标签", children=child)
        assert item.children is not None

    def test_disabled(self):
        item = TabItem("禁用", "禁用", disabled=True)
        assert item.disabled is True


class TestTabs:
    def test_default(self):
        t = Tabs()
        assert t.active_key == ""
        assert t.tab_height is None
        assert t.effective_tab_height == 40

    def test_with_items(self):
        items = [
            TabItem("标签1", "标签1", children=Text(text="内容1")),
            TabItem("标签2", "标签2", children=Text(text="内容2")),
        ]
        t = Tabs(items=items)
        assert len(t.items) == 2

    def test_active_key(self):
        items = [
            TabItem("k1", "标签1", children=Text(text="内容1")),
            TabItem("k2", "标签2", children=Text(text="内容2")),
        ]
        t = Tabs(items=items, active_key="k2")
        assert t.active_key == "k2"

    def test_custom_tab_height(self):
        t = Tabs(tab_height=50)
        assert t.tab_height == 50

    def test_layout(self):
        items = [
            TabItem("标签1", "标签1", children=Text(text="内容1")),
            TabItem("标签2", "标签2", children=Text(text="内容2")),
        ]
        t = Tabs(items=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0


class TestTabTitleWidths:
    """水平标签按内容宽度排列（对齐 AntD），指示条与标签等宽。"""

    def _layout(self, labels, **kwargs):
        t = Tabs(items=[TabItem(label, label) for label in labels], **kwargs)
        t.layout(BoxConstraints(0, 600, 0, 400))
        return t

    def test_line_tabs_hug_label_with_gap(self):
        t = self._layout(["首页", "设置", "关于"])
        rects = [t._title_rects[i] for i in range(3)]
        # 两字中文 = 2 × 字号 14；标签间距 32（AntD horizontalItemGutter）
        assert [r[2] for r in rects] == [28, 28, 28]
        assert [r[0] for r in rects] == [0, 60, 120]

    def test_indicator_matches_active_tab_not_third_of_bar(self):
        t = self._layout(["首页", "设置", "关于"], active_key="设置")
        active_idx = t._active_index_of()
        assert t._title_rects[active_idx][2] == 28
        assert t._title_rects[active_idx][2] < t.width / 3

    def test_card_tabs_use_card_padding_and_gutter(self):
        t = self._layout(["首页", "设置"], type="card")
        assert [r[2] for r in (t._title_rects[0], t._title_rects[1])] == [60, 60]
        assert t._title_rects[1][0] == 62

    def test_editable_card_add_button_follows_last_tab(self):
        t = self._layout(["首页"], type="editable-card")
        assert t._add_button is not None
        rect = t._title_rects[0]
        assert t._add_button.offset_x == rect[0] + rect[2] + 2

    def test_overflow_falls_back_to_equal_width(self):
        t = self._layout([f"标签{i}" for i in range(30)])
        widths = {round(t._title_rects[i][2]) for i in range(30)}
        assert widths == {40}
