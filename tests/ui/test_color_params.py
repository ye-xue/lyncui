"""测试颜色系统重构：组件颜色参数统一接受 Color / 颜色字面量

覆盖提交 3fd408a / 10a9c7f 中未测试的组件颜色参数类型变更：
- Alert.color / effective_color
- Container.color(bg_color) / border_color / gradient
- 表单组件 Checkbox / Radio / Rate / Slider / Switch 接受 Color 对象
- 反馈组件 Loading / Modal / Tooltip 接受 Color 对象
- P0：颜色参数接受 Color / "#RRGGBB" / "rgb(...)" / RGB(A) 元组，
  赋值时统一归一化为 Color（Container 不再保留原始字符串）。
"""


import pytest

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui import Container
from lyncui.ui.enums import AlertType
from lyncui.ui.feedback import Alert
from lyncui.ui.form import Checkbox, CheckboxGroup, Radio, Rate, Slider, Switch
from lyncui.ui.layouts import LinearGradient

# ==================== Alert 颜色参数 ====================


class TestAlertColor:
    def test_default_color_is_none(self):
        a = Alert(title="test")
        assert a.color is None

    def test_custom_color_in_constructor(self):
        c = Color.from_hex("#FF0000")
        a = Alert(title="test", color=c)
        assert a.color is c

    def test_color_setter(self):
        a = Alert(title="test")
        c = Color.from_hex("#00FF00")
        a.color = c
        assert a.color is c

    def test_color_setter_to_none(self):
        a = Alert(title="test", color=Color.from_hex("#FF0000"))
        a.color = None
        assert a.color is None

    def test_effective_color_uses_custom_when_set(self):
        custom = Color.from_hex("#123456")
        a = Alert(title="test", color=custom)
        assert a.effective_color is custom

    def test_effective_color_falls_back_to_type_default(self):
        a = Alert(title="test", type=AlertType.SUCCESS)
        expected = theme_manager.current_theme.success
        assert a.effective_color == expected

    def test_effective_color_falls_back_to_default_type(self):
        a = Alert(title="test", type=AlertType.INFO)
        # DEFAULT 类型回退到 info 色（antd 默认 Alert 语义）
        assert a.effective_color == theme_manager.current_theme.info

    def test_effective_color_changes_with_type(self):
        a_success = Alert(title="t", type=AlertType.SUCCESS)
        a_warning = Alert(title="t", type=AlertType.WARNING)
        assert a_success.effective_color != a_warning.effective_color

    def test_color_overrides_only_title_not_bg(self):
        """color 仅覆盖 title 颜色，不影响背景/边框"""
        custom = Color.from_hex("#FF0000")
        a = Alert(title="t", type=AlertType.SUCCESS, color=custom)
        colors = a._get_colors()
        assert colors["title"] is custom
        # 背景仍为 SUCCESS 类型的 bg（AntD colorSuccessBg）
        assert colors["bg"] == theme_manager.current_theme.success_bg

    def test_color_is_color_instance(self):
        """effective_color 应返回 Color 实例"""
        a = Alert(title="t")
        assert isinstance(a.effective_color, Color)


# ==================== Container 颜色参数 ====================


class TestContainerColor:
    def test_default_color_is_none(self):
        c = Container()
        assert c.bg_color is None

    def test_default_border_color_is_none(self):
        c = Container()
        assert c.border_color is None

    def test_default_gradient_is_none(self):
        c = Container()
        assert c.gradient is None

    def test_color_in_constructor(self):
        color = Color.from_hex("#409EFF")
        c = Container(color=color)
        assert c.bg_color is color

    def test_border_color_in_constructor(self):
        color = Color.from_hex("#FF0000")
        c = Container(border_color=color)
        assert c.border_color is color

    def test_gradient_in_constructor(self):
        grad = LinearGradient(
            colors=[Color.from_hex("#FFF"), Color.from_hex("#000")],
            horizontal=True,
        )
        c = Container(gradient=grad)
        assert c.gradient is grad

    def test_bg_color_setter(self):
        c = Container()
        color = Color.from_hex("#123456")
        c.bg_color = color
        assert c.bg_color is color

    def test_border_color_setter(self):
        c = Container()
        color = Color.from_hex("#ABCDEF")
        c.border_color = color
        assert c.border_color is color

    def test_bg_color_setter_to_none(self):
        c = Container(color=Color.from_hex("#FFF"))
        c.bg_color = None
        assert c.bg_color is None

    def test_color_and_border_together(self):
        bg = Color.from_hex("#111111")
        border = Color.from_hex("#222222")
        c = Container(color=bg, border_color=border, border_width=2, border_radius=8)
        assert c.bg_color is bg
        assert c.border_color is border
        assert c.border_width == 2
        assert c.border_radius == 8

    def test_color_string_is_normalized(self):
        """P0：Container 颜色参数接受颜色字面量并在赋值时归一化为 Color"""
        c = Container(color="#FF0000")
        assert c.bg_color == Color.from_hex("#FF0000")
        assert isinstance(c.bg_color, Color)

    def test_invalid_color_string_raises(self):
        """非法颜色字符串在赋值时抛 ValueError（不留到绘制期）"""
        with pytest.raises(ValueError, match="颜色必须是"):
            Container(color="not-a-color")

    def test_border_width_setter(self):
        c = Container()
        c.border_width = 3
        assert c.border_width == 3

    def test_border_radius_setter(self):
        c = Container()
        c.border_radius = 10
        assert c.border_radius == 10

    def test_gradient_setter(self):
        c = Container()
        grad = LinearGradient(
            colors=[Color.from_hex("#F00"), Color.from_hex("#00F")],
        )
        c.gradient = grad
        assert c.gradient is grad

    def test_gradient_horizontal_flag(self):
        grad_h = LinearGradient(colors=[Color.from_hex("#FFF")], horizontal=True)
        grad_v = LinearGradient(colors=[Color.from_hex("#FFF")], horizontal=False)
        c1 = Container(gradient=grad_h)
        c2 = Container(gradient=grad_v)
        assert c1.gradient.horizontal is True
        assert c2.gradient.horizontal is False

    def test_gradient_multicolor_keeps_all_colors(self):
        colors = [Color.from_hex("#F00"), Color.from_hex("#0F0"), Color.from_hex("#00F")]
        grad = LinearGradient(colors=colors)
        assert grad.colors == colors
        assert len(grad.colors) == 3

    def test_gradient_angle_param(self):
        grad = LinearGradient(
            colors=[Color.from_hex("#FFF"), Color.from_hex("#000")],
            horizontal=False,
            angle=45.0,
        )
        assert grad.angle == 45.0
        assert grad.horizontal is False

    def test_gradient_angle_default_is_none(self):
        grad = LinearGradient(colors=[Color.from_hex("#FFF"), Color.from_hex("#000")])
        assert grad.angle is None

    def test_multi_color_gradient_render_passes_all_colors(self, headless_runner):
        from lyncui.ui import Window

        colors = [Color.from_hex("#FF0000"), Color.from_hex("#00FF00"), Color.from_hex("#0000FF")]
        win = Window(
            width=300,
            height=200,
            child=Container(
                width=200,
                height=100,
                gradient=LinearGradient(colors=colors, angle=45.0),
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        calls = ctx.find_calls("draw_gradient_rect")
        assert calls
        call = calls[0]
        assert call["colors"] == colors
        assert call["angle"] == 45.0

    def test_radial_gradient_render_passes_center_outer(self, headless_runner):
        from lyncui.ui import Window
        from lyncui.ui.layouts import RadialGradient

        center = Color.from_hex("#FFF8E1")
        outer = Color.from_hex("#FF9800")
        win = Window(
            width=300,
            height=200,
            child=Container(
                width=200,
                height=100,
                gradient=RadialGradient(center_color=center, outer_color=outer, center_x_ratio=0.25),
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        calls = ctx.find_calls("draw_radial_gradient")
        assert calls
        call = calls[0]
        assert call["center_color"] == center
        assert call["outer_color"] == outer
        assert call["center_x_ratio"] == 0.25


# ==================== 表单组件颜色参数 ====================


class TestFormComponentColorParams:
    """验证表单组件接受 Color 对象作为颜色参数"""

    def test_checkbox_default_color(self):
        cb = Checkbox(text="test")
        # color 默认 None，effective_color 动态解析主题色
        assert cb.color is None
        assert cb.effective_color == theme_manager.current_theme.primary
        assert isinstance(cb.effective_color, Color)

    def test_checkbox_custom_color(self):
        c = Color.from_hex("#FF0000")
        cb = Checkbox(text="test", color=c)
        assert cb.color is c

    def test_checkbox_color_setter(self):
        cb = Checkbox(text="test")
        c = Color.from_hex("#00FF00")
        cb.color = c
        assert cb.color is c

    def test_checkbox_group_effective_color_cascade(self):
        success = theme_manager.current_theme.success
        group = CheckboxGroup(color=success, children=[Checkbox(text="A", value="a")])
        child = group._value_children()[0]
        assert child.effective_color == success

    def test_checkbox_group_child_color_overrides_group(self):
        custom = Color.from_hex("#123456")
        group = CheckboxGroup(
            color=theme_manager.current_theme.success,
            children=[Checkbox(text="A", value="a", color=custom)],
        )
        child = group._value_children()[0]
        assert child.effective_color is custom

    def test_checkbox_group_color_setter(self):
        group = CheckboxGroup()
        assert group.color is None
        custom = Color.from_hex("#00FF00")
        group.color = custom
        assert group.color is custom

    def test_radio_default_color_is_none(self):
        r = Radio(text="test", value="a")
        # Radio 默认 color=None，通过 effective_color 回退到主题色
        assert r.color is None

    def test_radio_custom_color(self):
        c = Color.from_hex("#FF0000")
        r = Radio(text="test", value="a", color=c)
        assert r.color is c

    def test_radio_effective_color_uses_custom(self):
        c = Color.from_hex("#123456")
        r = Radio(text="test", value="a", color=c)
        assert r.effective_color is c

    def test_radio_effective_color_falls_back(self):
        r = Radio(text="test", value="a")
        assert r.effective_color == theme_manager.current_theme.primary

    def test_rate_default_colors(self):
        r = Rate()
        # antd 语义：starColor = yellow6，starBg = colorFillSecondary
        assert r.color is None
        assert r.effective_color == theme_manager.current_theme.yellow
        assert r.void_color is None
        assert r.effective_void_color == theme_manager.current_theme.fill_secondary
        assert isinstance(r.effective_color, Color)

    def test_rate_custom_colors(self):
        active = Color.from_hex("#FF0000")
        void = Color.from_hex("#CCCCCC")
        r = Rate(color=active, void_color=void)
        assert r.color is active
        assert r.void_color is void

    def test_slider_default_color(self):
        s = Slider()
        assert s.color is None
        assert s.effective_color == theme_manager.current_theme.primary
        assert isinstance(s.effective_color, Color)

    def test_slider_custom_color(self):
        c = Color.from_hex("#FF0000")
        s = Slider(color=c)
        assert s.color is c

    def test_switch_default_colors(self):
        s = Switch()
        # antd 语义：active 默认 colorPrimary，inactive 默认 colorTextQuaternary
        assert s.active_color is None
        assert s.effective_active_color == theme_manager.current_theme.primary
        assert s.inactive_color is None
        assert s.effective_inactive_color == theme_manager.current_theme.text_quaternary
        assert isinstance(s.effective_active_color, Color)

    def test_switch_custom_colors(self):
        active = Color.from_hex("#FF0000")
        inactive = Color.from_hex("#CCCCCC")
        s = Switch(active_color=active, inactive_color=inactive)
        assert s.active_color is active
        assert s.inactive_color is inactive


# ==================== 反馈组件颜色参数 ====================


class TestFeedbackComponentColorParams:
    """验证反馈组件接受 Color 对象作为颜色参数"""

    def test_spinner_default_color_uses_theme(self):
        from lyncui.ui.feedback import Spin

        s = Spin()
        # color 默认 None，effective_color 动态解析主题色（主题切换安全）
        assert s.color is None
        assert s.effective_color == theme_manager.current_theme.primary
        assert isinstance(s.effective_color, Color)

    def test_spinner_custom_color(self):
        from lyncui.ui.feedback import Spin

        c = Color.from_hex("#FF0000")
        s = Spin(color=c)
        assert s.color is c

    def test_spinner_color_setter_falls_back_to_theme(self):
        from lyncui.ui.feedback import Spin

        s = Spin(color=Color.from_hex("#FF0000"))
        s.color = None
        assert s.color is None
        assert s.effective_color == theme_manager.current_theme.primary

    def test_modal_default_mask_color(self):
        from lyncui.ui.feedback import ModalMask

        m = ModalMask(child=None)
        # antd 语义：默认遮罩 colorBgMask
        assert m.mask_color is None
        assert m.effective_mask_color == theme_manager.current_theme.bg_mask
        assert isinstance(m.effective_mask_color, Color)

    def test_modal_custom_mask_color(self):
        from lyncui.ui.feedback import ModalMask

        c = Color.from_hex("#000000")
        m = ModalMask(child=None, mask_color=c)
        assert m.mask_color is c

    def test_tooltip_accepts_color_params(self):
        from lyncui.ui.feedback import Tooltip

        bg = Color.from_hex("#333333")
        text_c = Color.from_hex("#FFFFFF")
        t = Tooltip(title="hello", color=bg, text_color=text_c)
        assert t.bg_color is bg
        assert t.text_color is text_c

    def test_tooltip_default_colors_are_none(self):
        from lyncui.ui.feedback import Tooltip

        t = Tooltip(title="hello")
        assert t.bg_color is None
        assert t.text_color is None

    def test_fullscreen_accepts_background_color(self):
        from lyncui.ui.feedback import Fullscreen

        c = Color.from_hex("#000000")
        f = Fullscreen(child=None, background_color=c)
        assert f.background_color is c

    def test_fullscreen_default_background_color_uses_theme(self):
        from lyncui.ui.feedback import Fullscreen

        f = Fullscreen(child=None)
        # None 时回退到 theme_manager.current_theme.bg_layout
        assert f.background_color is None
        assert f.effective_background_color == theme_manager.current_theme.bg_layout
        assert isinstance(f.effective_background_color, Color)

    def test_fullscreen_background_color_setter_falls_back(self):
        from lyncui.ui.feedback import Fullscreen

        f = Fullscreen(child=None, background_color=Color.from_hex("#FF0000"))
        f.background_color = None
        assert f.background_color is None
        assert f.effective_background_color == theme_manager.current_theme.bg_layout
