from tiny_gui.core import Color
from tiny_gui.theme import generate_palette, theme_manager
from tiny_gui.ui import BoxConstraints, Button
from tiny_gui.ui.enums import ButtonColor, ButtonShape, ButtonType, ButtonVariant


def test_button_default():
    btn = Button()
    assert btn.text == "Button"
    assert btn.type == ButtonType.DEFAULT
    assert btn.effective_variant == ButtonVariant.OUTLINED
    assert btn.shape == ButtonShape.DEFAULT


def test_button_type_shorthand():
    assert Button(text="默认", type=ButtonType.DEFAULT).effective_variant == ButtonVariant.OUTLINED
    assert Button(text="主要", type=ButtonType.PRIMARY).effective_variant == ButtonVariant.SOLID
    assert Button(text="文字", type=ButtonType.TEXT).effective_variant == ButtonVariant.TEXT
    assert Button(text="主要", type="primary").type == ButtonType.PRIMARY


def test_button_type_setter():
    btn = Button(text="按钮", type=ButtonType.DEFAULT)
    assert btn.type == ButtonType.DEFAULT
    btn.type = ButtonType.PRIMARY
    assert btn.type == ButtonType.PRIMARY


def test_button_internal_storage():
    btn = Button(text="Enum类型", type=ButtonType.PRIMARY)
    assert btn.type == ButtonType.PRIMARY
    assert isinstance(btn.type, ButtonType)


def test_button_text_setter():
    btn = Button(text="原始")
    assert btn.text == "原始"
    btn.text = "修改"
    assert btn.text == "修改"


def test_button_preferred_height_default():
    btn = Button()
    h = btn.get_preferred_size()[1]
    assert h == theme_manager.current_theme.height_default


def test_button_height_with_sized_box():
    from tiny_gui.ui.layouts.sized_box import SizedBox

    btn = Button()
    sb = SizedBox(height=60, child=btn)
    sb.layout(BoxConstraints(0, 500, 0, 500))
    assert btn.height == 60


def test_button_text_variant_preferred_size():
    btn = Button(text="测试", variant="text")
    pw, ph = btn.get_preferred_size()
    assert pw > 0
    assert ph == btn.effective_font_size + 4


def test_button_variant_override():
    btn = Button(text="x", type=ButtonType.PRIMARY, variant="filled")
    assert btn.effective_variant == ButtonVariant.FILLED
    assert btn.effective_color_token == ButtonColor.PRIMARY


def test_button_effective_xxx_defaults():
    """样式参数默认 None，effective_xxx 返回主题默认值"""
    from tiny_gui.ui._metrics import control_metrics

    btn = Button(text="x")
    assert btn.font_size is None
    assert btn.padding_x is None
    assert btn.effective_font_size == theme_manager.current_theme.font_size_base
    # antd Button paddingInline 是组件级 token（15），不是通用 control 内边距
    assert btn.effective_padding_x == control_metrics(btn.size, component="Button")["padding_x"] == 15
    assert btn.effective_height == theme_manager.current_theme.height_default


def test_button_effective_xxx_override():
    """用户显式值优先于默认值"""
    btn = Button(text="x", font_size=20, padding_x=16)
    assert btn.font_size == 20
    assert btn.padding_x == 16
    assert btn.effective_font_size == 20
    assert btn.effective_padding_x == 16


def test_button_effective_height_override():
    """§17: height 用户值优先于默认值"""
    btn = Button(text="x", height=50)
    assert btn.effective_height == 50

    btn_default = Button(text="x")
    assert btn_default.effective_height == theme_manager.current_theme.height_default


def test_button_effective_border_radius_round():
    """§17: shape=round 时 effective_border_radius 覆盖用户值；getter 无副作用"""
    btn_round = Button(text="x", shape="round", border_radius=4)
    assert btn_round.effective_border_radius == theme_manager.current_theme.height_default // 2
    assert btn_round.border_radius == 4

    btn_normal = Button(text="x", border_radius=8)
    assert btn_normal.effective_border_radius == 8


def test_button_color_override():
    """color 参数覆盖 type 派生色"""
    theme = theme_manager.current_theme
    btn_default = Button(text="x")
    assert btn_default.color is None
    assert btn_default.effective_color == theme.text

    btn_primary = Button(text="x", type=ButtonType.PRIMARY)
    assert btn_primary.effective_color == theme.primary

    custom = Color.from_hex("#123456")
    btn_override = Button(text="x", type=ButtonType.PRIMARY, color=custom)
    assert btn_override.color == custom
    assert btn_override.effective_color == custom

    btn_hex = Button(text="x", color="#123456")
    assert btn_hex.effective_color == custom


def test_button_unknown_color_rejected():
    import pytest

    with pytest.raises(ValueError):
        Button(text="x", color="purple")


# ==================== AntD 状态矩阵（_get_state_colors）====================


def test_button_state_colors_outlined_default():
    """DEFAULT outlined：AntD default 规格（容器底 + primary 状态）"""
    theme = theme_manager.current_theme
    btn = Button(text="x")
    assert btn._get_state_colors() == (theme.bg_container, theme.border, theme.text)
    btn._hovered = True
    assert btn._get_state_colors() == (theme.bg_container, theme.primary_hover, theme.primary_hover)
    btn._hovered = False
    btn._pressed = True
    assert btn._get_state_colors() == (theme.bg_container, theme.primary_active, theme.primary_active)
    btn._pressed = False
    btn.disabled = True
    assert btn._get_state_colors() == (theme.fill_tertiary, theme.border_disabled, theme.text_disabled)


def test_button_state_colors_solid_primary():
    """primary solid：X / hover=X_hover / active=X_active；文字由 primaryColor 角色控制。"""
    theme = theme_manager.current_theme
    btn = Button(text="x", type=ButtonType.PRIMARY)
    solid_text = theme.text_light_solid
    assert btn._get_state_colors() == (theme.primary, theme.primary, solid_text)
    btn._hovered = True
    assert btn._get_state_colors() == (theme.primary_hover, theme.primary_hover, solid_text)
    btn._hovered = False
    btn._pressed = True
    assert btn._get_state_colors() == (theme.primary_active, theme.primary_active, solid_text)
    btn._pressed = False
    btn.disabled = True
    assert btn._get_state_colors() == (theme.primary_border, theme.primary_border, theme.text_disabled)


def test_button_state_colors_filled_primary():
    """filled：bg=colorPrimaryBg / border 同底 / 文字=primary。"""
    theme = theme_manager.current_theme
    btn = Button(text="x", type=ButtonType.PRIMARY, variant="filled")
    assert btn._get_state_colors() == (theme.primary_bg, theme.primary_bg, theme.primary)
    btn._hovered = True
    assert btn._get_state_colors() == (theme.primary_bg_hover, theme.primary_bg_hover, theme.primary)
    btn._hovered = False
    btn.disabled = True
    assert btn._get_state_colors() == (theme.fill_tertiary, theme.fill_tertiary, theme.text_disabled)


def test_button_radius_and_small_font_follow_antd():
    """antd Button：圆角按档 4/6/8；SM 字号 contentFontSizeSM ?? fontSize = 14。"""
    assert [Button(size=s).effective_border_radius for s in ("small", "medium", "large")] == [4, 6, 8]
    assert [Button(size=s).effective_font_size for s in ("small", "medium", "large")] == [14, 14, 16]
    assert Button().get_preferred_size()[0] > 0


def test_button_state_colors_text_variant():
    """text：默认色 hover colorFillTertiary / active colorFill；语义色用 light 色板。"""
    theme = theme_manager.current_theme
    btn = Button(text="x", type=ButtonType.PRIMARY, variant="text")
    assert btn._get_state_colors() == (None, None, theme.primary)
    btn._hovered = True
    bg, border, text = btn._get_state_colors()
    # antd variant.js：color-light-hover = colorPrimaryBgHover
    assert bg == theme.primary_bg_hover and border is None and text == theme.primary
    btn._hovered = False
    btn._pressed = True
    bg, border, text = btn._get_state_colors()
    # color-light-active = colorPrimaryBorder
    assert bg == theme.primary_border and border is None and text == theme.primary
    btn._pressed = False
    btn.disabled = True
    assert btn._get_state_colors() == (None, None, theme.text_disabled)

    neutral = Button(text="x", variant="text")
    neutral._hovered = True
    bg, border, text = neutral._get_state_colors()
    assert bg == theme.fill_tertiary and border is None and text == theme.text
    neutral._hovered = False
    neutral._pressed = True
    bg, border, text = neutral._get_state_colors()
    assert bg == theme.fill and border is None and text == theme.text


def test_button_state_colors_custom_color_uses_antd_algorithm():
    """自定义 color 按 AntD 色板派生（hover=palette[5]，active=palette[7]）。"""
    theme = theme_manager.current_theme
    c = Color.from_hex("#123456")
    palette = generate_palette(c.to_hex(), is_dark=theme.is_dark)
    btn = Button(text="x", type=ButtonType.PRIMARY, color=c)
    assert btn._get_state_colors() == (c, c, theme.text_light_solid)
    btn._hovered = True
    assert btn._get_state_colors() == (palette[5], palette[5], theme.text_light_solid)
    btn._hovered = False
    btn._pressed = True
    assert btn._get_state_colors() == (palette[7], palette[7], theme.text_light_solid)


def test_button_state_colors_all_semantic_colors():
    """全部语义颜色都有独立的 hover/active 变体"""
    for color in (ButtonColor.PRIMARY, ButtonColor.DANGER, ButtonColor.SUCCESS, ButtonColor.WARNING, ButtonColor.INFO):
        btn = Button(text="x", color=color, variant="solid")
        btn._hovered = True
        bg, _, _ = btn._get_state_colors()
        assert bg != btn.effective_color, f"{color} 悬停色应不同于基色"
        assert isinstance(bg, Color)


# ==================== 渲染路径（headless 无崩溃回归）====================


def test_button_render_all_states_no_crash(headless_runner):
    """outlined/solid/filled/text × 常规/悬停/点击/禁用 渲染不崩溃"""
    from tiny_gui.ui import Column, Window

    buttons = [
        Button(text="默认"),
        Button(text="主色", type=ButtonType.PRIMARY),
        Button(text="填充", type=ButtonType.PRIMARY, variant="filled"),
        Button(text="文字", type=ButtonType.PRIMARY, variant="text"),
    ]
    win = Window(title="T", width=500, height=400, child=Column(children=buttons))
    runner = headless_runner(win)
    assert runner.pump_frame() is not None

    for btn in buttons:
        for attr in ("_hovered", "_pressed"):
            setattr(btn, attr, True)
            assert runner.pump_frame() is not None
            setattr(btn, attr, False)
        btn.disabled = True
        assert runner.pump_frame() is not None
        btn.disabled = False


# ==================== 按压事件跟踪（EP :active 与 on_click 无关）====================


def _dispatch_mouse(win, event_type, btn, dx=2, dy=2):
    from tiny_gui.core.events import MouseEvent, MouseInputEvent

    ax, ay = btn.get_absolute_position()
    win.handle_event(MouseInputEvent(event_type, MouseEvent(int(ax + dx), int(ay + dy))))


def test_button_pressed_feedback_without_on_click(headless_runner):
    """回归：未绑定 on_click 的按钮按压也有 :active 视觉反馈"""
    from tiny_gui.core.events import EventType
    from tiny_gui.ui import Window

    btn = Button(text="x", type=ButtonType.PRIMARY)
    win = Window(title="T", width=200, height=100, child=btn)
    runner = headless_runner(win)
    runner.pump_frame()

    assert EventType.MOUSE_DOWN in btn._event_callbacks
    assert EventType.MOUSE_UP in btn._event_callbacks

    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    assert btn._pressed is True
    theme = theme_manager.current_theme
    assert btn._get_state_colors() == (
        theme.primary_active,
        theme.primary_active,
        theme.text_light_solid,
    )

    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert btn._pressed is False


def test_button_pressed_feedback_with_on_click_fires_once(headless_runner):
    """绑定 on_click 的按钮：按压反馈正常且回调仅触发一次（回调接收 Event）"""
    from tiny_gui.core.events import EventType
    from tiny_gui.ui import Window

    calls = []
    btn = Button(text="x", on_click=lambda e: calls.append(1))
    win = Window(title="T", width=200, height=100, child=btn)
    runner = headless_runner(win)
    runner.pump_frame()

    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    assert btn._pressed is True
    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert btn._pressed is False
    assert calls == [1]


def test_button_callback_can_be_replaced_and_removed(headless_runner):
    """B04：构造后赋值/替换/置 None 均生效。"""
    from tiny_gui.core.events import EventType
    from tiny_gui.ui import Window

    calls = []
    btn = Button(text="x")
    win = Window(title="T", width=200, height=100, child=btn)
    runner = headless_runner(win)
    runner.pump_frame()

    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert calls == []

    btn.on_click = lambda e: calls.append("a")
    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert calls == ["a"]

    btn.on_click = lambda e: calls.append("b")
    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert calls == ["a", "b"]

    btn.on_click = None
    _dispatch_mouse(win, EventType.MOUSE_DOWN, btn)
    _dispatch_mouse(win, EventType.MOUSE_UP, btn)
    assert calls == ["a", "b"]


class TestButtonAntdTypes:
    def test_dashed_type_variant_and_dash_flag(self):
        from ._spy_context import SpyContext

        button = Button(text="虚线", type="dashed")
        assert button.effective_variant is ButtonVariant.DASHED
        button.layout(BoxConstraints.tight(120, 32))
        ctx = SpyContext()
        button.render(ctx)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert rects and rects[0]["dash"] is True

    def test_link_type_and_variant(self):
        button = Button(text="链接", type="link")
        assert button.effective_variant is ButtonVariant.LINK
        assert button.effective_color_token is ButtonColor.PRIMARY
        button2 = Button(text="链接", variant="link")
        assert button2.effective_variant is ButtonVariant.LINK

    def test_danger_flag(self):
        button = Button(text="删除", type="primary", danger=True)
        assert button.effective_color_token is ButtonColor.DANGER
        assert button.effective_variant is ButtonVariant.SOLID
        button.danger = False
        assert button.effective_color_token is ButtonColor.PRIMARY

    def test_danger_conflicts_with_color(self):
        try:
            Button(text="x", danger=True, color="success")
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("danger 与 color 同时设置应抛 ValueError")
        button = Button(text="x", color="success")
        try:
            button.danger = True
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("danger 与已有 color 冲突应抛 ValueError")
        danger_button = Button(text="x", danger=True)
        try:
            danger_button.color = "success"
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("已有 danger 时设置 color 应抛 ValueError")

    def test_circle_shape_is_square(self):
        button = Button(text="+", shape="circle")
        button.layout(BoxConstraints(0, 200, 0, 200))
        assert button.width == button.height
        assert button.effective_border_radius == button.effective_height // 2

    def test_explicit_type_wins_over_href(self):
        button = Button(text="x", href="https://example.com", type="primary")
        assert button.effective_variant is ButtonVariant.SOLID
        link = Button(text="x", href="https://example.com", variant="link")
        assert link.effective_variant is ButtonVariant.LINK
