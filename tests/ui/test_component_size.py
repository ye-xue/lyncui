"""组件 size 参数（ComponentSize 三档）统一行为测试

优先级链（§17）：具体值参数（默认 None）> size 档位 > 组件 schema 默认值。
DEFAULT 档取值必须与组件历史默认视觉一致（无回归）。
"""

from lyncui.ui import (
    Avatar,
    BoxConstraints,
    Button,
    Checkbox,
    CheckboxGroup,
    ComponentSize,
    Input,
    Pagination,
    Progress,
    Radio,
    RadioGroup,
    Rate,
    Select,
    Slider,
    Switch,
    TabItem,
    Tabs,
    Tag,
    Text,
)


def _preferred_height(comp) -> float:
    w, h = comp.get_preferred_size()
    return h


class TestButtonSize:
    def test_tiers(self):
        # antd contentFontSizeSM ?? fontSize：小档未覆盖 contentFontSizeSM → 14
        assert (Button(size="small").effective_height, Button(size="small").effective_font_size) == (24, 14)
        assert (Button().effective_height, Button().effective_font_size) == (32, 14)
        assert (Button(size=ComponentSize.LARGE).effective_height, Button(size=ComponentSize.LARGE).effective_font_size) == (
            40,
            16,
        )

    def test_padding_x_tiers(self):
        # antd Button paddingInline = paddingContentHorizontal(16) - lineWidth → 15；SM = 8 - 1
        assert Button(size="small").effective_padding_x == 7
        assert Button().effective_padding_x == 15
        assert Button(size="large").effective_padding_x == 15

    def test_string_conversion(self):
        assert Button(size="small").size == ComponentSize.SMALL
        assert Button(size="large").size == ComponentSize.LARGE

    def test_concrete_overrides_size(self):
        b = Button(size="large", height=48, font_size=20, padding_x=24)
        assert b.effective_height == 48
        assert b.effective_font_size == 20
        assert b.effective_padding_x == 24

    def test_runtime_switch(self):
        b = Button()
        assert b.effective_height == 32
        b.size = "large"
        assert b.effective_height == 40


class TestInputSize:
    def test_tiers(self):
        assert Input(size="small").effective_height == 24
        assert Input().effective_height == 32
        assert Input(size="large").effective_height == 40

    def test_concrete_overrides_size(self):
        i = Input(size="large", font_size=18, padding_x=24)
        assert i.effective_font_size == 18
        assert i.effective_padding_x == 24

    def test_textarea_resize_wins(self):
        i = Input(size="large", type="textarea")
        i._resize_height = 120
        assert i.effective_height == 120


class TestSelectSize:
    def test_tiers(self):
        s = Select(options=[{"label": 'a', "value": 'a'}], size="small")
        assert s.effective_height == 24
        assert s.effective_item_height == 24
        assert s.effective_font_size == 12
        assert Select(options=[{"label": 'a', "value": 'a'}]).effective_height == 32
        s2 = Select(options=[{"label": 'a', "value": 'a'}], size="large")
        assert s2.effective_height == 40
        assert s2.effective_item_height == 40

    def test_height_concrete_override(self):
        s = Select(options=[{"label": 'a', "value": 'a'}], size="large", height=48)
        assert s.effective_height == 48

    def test_item_height_concrete_override(self):
        s = Select(options=[{"label": 'a', "value": 'a'}], size="large", item_height=50)
        assert s.effective_item_height == 50


class TestTagSize:
    def test_tiers(self):
        assert Tag(text="t", size="small").effective_height == 20
        assert Tag(text="t").effective_height == 22
        assert Tag(text="t", size="large").effective_height == 28

    def test_font_tiers(self):
        # antd Tag 字号统一取 fontSizeSM（12），不随尺寸档变化
        assert Tag(text="t", size="small").effective_font_size == 12
        assert Tag(text="t").effective_font_size == 12
        assert Tag(text="t", size="large").effective_font_size == 12

    def test_concrete_overrides_size(self):
        t = Tag(text="t", size="large", height=40, font_size=20)
        assert t.effective_height == 40
        assert t.effective_font_size == 20


class TestTextSize:
    def test_tiers(self):
        assert Text(size="small").effective_font_size == 12
        assert Text().effective_font_size == 14
        assert Text(size="large").effective_font_size == 16

    def test_concrete_overrides_size(self):
        assert Text(size="large", font_size=20).effective_font_size == 20


class TestCheckboxSize:
    def test_tiers(self):
        assert Checkbox(size="small").effective_box_size == 14
        assert Checkbox().effective_box_size == 16
        assert Checkbox(size="large").effective_box_size == 20

    def test_concrete_overrides_size(self):
        c = Checkbox(size="large", box_size=24)
        assert c.effective_box_size == 24


class TestCheckboxGroupSize:
    def test_group_size_inherited(self):
        group = CheckboxGroup(size="large", children=[Checkbox(text="a", value="a")])
        child = group._value_children()[0]
        assert child.effective_box_size == 20
        assert child.effective_font_size == 16

    def test_child_size_overrides_group(self):
        group = CheckboxGroup(size="large", children=[Checkbox(text="a", value="a", size="small")])
        child = group._value_children()[0]
        assert child.effective_box_size == 14

    def test_group_concrete_wins_over_tier(self):
        group = CheckboxGroup(size="large", box_size=26, children=[Checkbox(text="a", value="a")])
        child = group._value_children()[0]
        assert child.effective_box_size == 26

    def test_child_concrete_beats_group_concrete(self):
        group = CheckboxGroup(box_size=26, children=[Checkbox(text="a", value="a", box_size=18)])
        child = group._value_children()[0]
        assert child.effective_box_size == 18

    def test_select_all_inherits_group_size(self):
        group = CheckboxGroup(size="large", show_select_all=True)
        assert group.select_all_checkbox.effective_box_size == 20


class TestRadioGroupSize:
    def test_tiers(self):
        assert Radio(size="small").effective_dot_size == 14
        assert Radio().effective_dot_size == 16
        assert Radio(size="large").effective_dot_size == 20

    def test_group_size_inherited(self):
        group = RadioGroup(size="large", children=[Radio(text="a", value="a")])
        child = next(c for c in group._children if isinstance(c, Radio))
        assert child.effective_dot_size == 20
        assert child.effective_font_size == 16

    def test_child_size_overrides_group(self):
        group = RadioGroup(size="large", children=[Radio(text="a", value="a", size="small")])
        child = next(c for c in group._children if isinstance(c, Radio))
        assert child.effective_dot_size == 14

    def test_group_concrete_wins_over_tier(self):
        group = RadioGroup(size="large", dot_size=26, children=[Radio(text="a", value="a")])
        child = next(c for c in group._children if isinstance(c, Radio))
        assert child.effective_dot_size == 26


class TestSwitchSize:
    def test_tiers(self):
        s = Switch()
        assert (s.effective_width, s.effective_height, s.effective_thumb_size) == (44, 22, 18)
        sm = Switch(size="small")
        # antd：trackMinWidthSM = handleSizeSM×2 + trackPadding×2 = 28
        assert (sm.effective_width, sm.effective_height, sm.effective_thumb_size) == (28, 16, 12)
        lg = Switch(size="large")
        assert (lg.effective_width, lg.effective_height, lg.effective_thumb_size) == (56, 28, 24)

    def test_preferred_size(self):
        assert Switch(size="small").get_preferred_size() == (28, 16.0)
        assert Switch().get_preferred_size() == (44, 22.0)

    def test_concrete_overrides_size(self):
        s = Switch(size="large", thumb_size=20)
        assert s.effective_thumb_size == 20


class TestSliderSize:
    def test_tiers(self):
        # antd Slider：railSize 固定 4 / handleSize = controlHeightLG/4 = 10，不随 size 档变化
        assert Slider(size="small").effective_track_height == 4
        assert Slider().effective_track_height == 4
        assert Slider(size="large").effective_track_height == 4
        assert Slider(size="small").effective_thumb_size == 10
        assert Slider(size="large").effective_thumb_size == 10

    def test_preferred_height_follows_thumb(self):
        # 手柄 10 + 上下留白 10（handleSizeHover 12 仍在框内）
        assert _preferred_height(Slider(size="small")) == 20
        assert _preferred_height(Slider()) == 20
        assert _preferred_height(Slider(size="large")) == 20

    def test_concrete_overrides_size(self):
        s = Slider(size="large", track_height=8, thumb_size=22)
        assert s.effective_track_height == 8
        assert s.effective_thumb_size == 22


class TestRateSize:
    def test_tiers(self):
        assert (Rate(size="small").effective_star_size, Rate(size="small").effective_gap) == (15, 8)
        assert (Rate().effective_star_size, Rate().effective_gap) == (20, 8)
        assert (Rate(size="large").effective_star_size, Rate(size="large").effective_gap) == (25, 8)

    def test_concrete_overrides_size(self):
        r = Rate(size="large", star_size=32, gap=2)
        assert r.effective_star_size == 32
        assert r.effective_gap == 2


class TestProgressSize:
    def test_linear_tiers(self):
        assert Progress(size="small").effective_bar_height == 6
        assert Progress().effective_bar_height == 8
        assert Progress(size="large").effective_bar_height == 12

    def test_circle_tiers(self):
        # antd：环形 small = 60 / 默认 120 / large 160
        assert Progress(type="circle", size="small").effective_circle_size == 60
        assert Progress(type="circle").effective_circle_size == 120
        assert Progress(type="circle", size="large").effective_circle_size == 160

    def test_concrete_overrides_size(self):
        p = Progress(size="large", bar_height=14, circle_size=200)
        assert p.effective_bar_height == 14
        assert p.effective_circle_size == 200


class TestAvatarSize:
    def test_tiers(self):
        assert Avatar(size="small").effective_avatar_size == 24
        assert Avatar().effective_avatar_size == 32
        assert Avatar(size="large").effective_avatar_size == 40

    def test_int_is_concrete(self):
        assert Avatar(size=48).effective_avatar_size == 48
        assert Avatar(size=48).size == 48

    def test_runtime_switch(self):
        a = Avatar(size=48)
        a.size = "small"
        assert a.effective_avatar_size == 24


class TestTabsSize:
    def test_tiers(self):
        assert Tabs(items=[TabItem("A", "A")], size="small").effective_tab_height == 32
        assert Tabs(items=[TabItem("A", "A")]).effective_tab_height == 40
        assert Tabs(items=[TabItem("A", "A")], size="large").effective_tab_height == 48

    def test_font_tiers(self):
        # antd titleFontSizeSM = fontSize（14），只有大档升到 fontSizeLG(16)
        assert Tabs(items=[TabItem("A", "A")], size="small").effective_font_size == 14
        assert Tabs(items=[TabItem("A", "A")]).effective_font_size == 14
        assert Tabs(items=[TabItem("A", "A")], size="large").effective_font_size == 16

    def test_concrete_overrides_size(self):
        t = Tabs(items=[TabItem("A", "A")], size="large", tab_height=56)
        assert t.effective_tab_height == 56


class TestPaginationSize:
    def test_tiers(self):
        assert Pagination(total=100, size="small").effective_btn_size == 24
        assert Pagination(total=100).effective_btn_size == 32
        assert Pagination(total=100, size="large").effective_btn_size == 40

    def test_font_tiers(self):
        # antd：分页正文字号 = font_size_base(14)；small 档仍保持 >= 最小正文 12
        assert Pagination(total=100, size="small").effective_font_size == 12
        assert Pagination(total=100).effective_font_size == 14
        assert Pagination(total=100, size="large").effective_font_size == 14

    def test_concrete_overrides_size(self):
        p = Pagination(total=100, size="large", btn_size=36)
        assert p.effective_btn_size == 36


class TestLayoutIntegration:
    """布局链路：get_preferred_size 在约束范围内采用 size 档位首选尺寸。"""

    def test_button_layout_respects_tier(self):
        b = Button(text="OK", size="small")
        w, h = b.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 24

        b2 = Button(text="OK", size="large")
        w2, h2 = b2.layout(BoxConstraints(0, 500, 0, 500))
        assert h2 == 40

    def test_progress_layout_respects_tier(self):
        p = Progress(size="large", show_info=False)
        w, h = p.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 12
