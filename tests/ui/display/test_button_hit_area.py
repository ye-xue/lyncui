"""Button P1-4：text / link 命中区外扩到 ≥24×24，视觉与布局不变。

视觉高度仍是 18（字号 14 + padding_y 4）；命中矩形以中心外扩，solid 等
高度 ≥24 的按钮 ``expand_hit_rect`` 恒等，行为零变化。
"""

import pytest

from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Button

_BOUNDS = BoxConstraints(0, 500, 0, 500)


def _laid_out(**kwargs):
    button = Button(**kwargs)
    button.layout(_BOUNDS)
    return button


@pytest.mark.parametrize("button_type", ["text", "link"])
def test_text_and_link_visual_height_stays_18(button_type):
    button = _laid_out(text="链接", type=button_type)
    assert button.height == 18


@pytest.mark.parametrize("button_type", ["text", "link"])
def test_text_and_link_hit_area_expands_around_visual_rect(button_type):
    button = _laid_out(text="链接", type=button_type)
    hit_rect = button._hit_rect()
    assert hit_rect[2] >= 24
    assert hit_rect[3] >= 24
    assert button.find_component_at(10, -2) is button
    assert button.find_component_at(10, -4) is None


def test_hit_test_converts_absolute_coordinates():
    button = _laid_out(text="链接", type="text")
    button.set_bounds_internal(20, 30, button.width, button.height)
    # 局部 (10, -2) 落在 24 高命中带内，(10, -4) 在其外
    assert button.hit_test(30, 28) is True
    assert button.hit_test(30, 26) is False


def test_unlaid_out_button_has_no_ghost_hit():
    button = Button(text="链接", type="text")
    assert button.width == 0 and button.height == 0
    assert button.find_component_at(0, 0) is None
    assert button.hit_test(0, 0) is False


def test_solid_button_hit_rect_matches_visual_rect():
    button = _laid_out(text="确定")
    assert button.height == theme_manager.current_theme.height_default
    assert button._hit_rect() == (0.0, 0.0, float(button.width), float(button.height))
    assert button.find_component_at(5, 5) is button
    # solid 命中不外扩：视觉矩形外仍不命中（零行为变化）
    assert button.find_component_at(5, -2) is None
