"""颜色梯度生成算法 - 移植 @ant-design/colors v8 / Ant Design darkAlgorithm。

- ``generate_palette``：按 AntD 的 10 级色板算法生成 1..10 档（基色位于 6），
  并复现 AntD ``generateColorPalettes`` 的索引映射；亮/暗主题分支不同。
- ``generate_neutral_palette``：复现 AntD ``generateNeutralColorPalettes``
  （light / dark 两套 alpha 与 solid 派生）。
- ``mix`` / ``alpha``：通用颜色工具。

参考：``@ant-design/colors@8.0.1`` ``lib/generate.js``、
``antd@6.6.8`` ``theme/themes/{default,dark}/colors.js``。
"""

import math
from typing import Dict, List, Tuple

from ..core import Color

_ANTD_DARK_BG = "#141414"

# AntD generateColorPalettes 的 1..10 → 10 级色板下标映射
_LIGHT_INDEX_MAP = {
    1: 0,
    2: 1,
    3: 2,
    4: 3,
    5: 4,
    6: 5,
    7: 6,
    8: 4,
    9: 5,
    10: 6,
}
_DARK_INDEX_MAP = {
    1: 0,
    2: 1,
    3: 2,
    4: 3,
    5: 6,
    6: 5,
    7: 4,
    8: 6,
    9: 5,
    10: 4,
}

# AntD dark generate() 的混色表：(源色板下标, 与 #141414 混合百分比)
_DARK_MAP = (
    (7, 15),
    (6, 25),
    (5, 30),
    (5, 45),
    (5, 65),
    (5, 85),
    (4, 90),
    (3, 95),
    (2, 97),
    (1, 98),
)


def _js_round(value: float) -> int:
    """JS Math.round 语义（.5 向上取整，负数同样 floor(x+0.5)）。"""
    return int(math.floor(value + 0.5))


def _round2(value: float) -> float:
    return _js_round(value * 100) / 100


def _mix_js(color1: Color, color2: Color, weight: float) -> Color:
    """与 FastColor.mix 一致的通道混合（JS 四舍五入）。"""
    return Color(
        max(0, min(255, _js_round(color1.r * (1 - weight) + color2.r * weight))),
        max(0, min(255, _js_round(color1.g * (1 - weight) + color2.g * weight))),
        max(0, min(255, _js_round(color1.b * (1 - weight) + color2.b * weight))),
        max(0, min(255, _js_round(color1.a * (1 - weight) + color2.a * weight))),
    )


def _get_hue(hsv: Tuple[float, float, float], i: int, light: bool, hue_step: float) -> float:
    hue_value = _js_round(hsv[0])
    if 60 <= hue_value <= 240:
        hue = hue_value - hue_step * i if light else hue_value + hue_step * i
    else:
        hue = hue_value + hue_step * i if light else hue_value - hue_step * i
    if hue < 0:
        hue += 360
    elif hue >= 360:
        hue -= 360
    return hue


def _get_saturation(
    hsv: Tuple[float, float, float],
    i: int,
    light: bool,
    saturation_step: float,
    saturation_step2: float,
    light_count: int,
    dark_count: int,
) -> float:
    if hsv[0] == 0 and hsv[1] == 0:
        return hsv[1]

    if light:
        saturation = hsv[1] - saturation_step * i
    elif i == dark_count:
        saturation = hsv[1] + saturation_step
    else:
        saturation = hsv[1] + saturation_step2 * i

    if saturation > 1:
        saturation = 1
    if light and i == light_count and saturation > 0.1:
        saturation = 0.1
    if saturation < 0.06:
        saturation = 0.06
    return _round2(saturation)


def _get_value(
    hsv: Tuple[float, float, float], i: int, light: bool, brightness_step1: float, brightness_step2: float
) -> float:
    value = hsv[2] + brightness_step1 * i if light else hsv[2] - brightness_step2 * i
    value = max(0.0, min(1.0, value))
    return _round2(value)


def _antd_colors(
    base_color: str,
    *,
    hue_step: float,
    saturation_step: float,
    saturation_step2: float,
    brightness_step1: float,
    brightness_step2: float,
    light_count: int,
    dark_count: int,
    is_dark: bool,
) -> List[Color]:
    seed = Color.from_hex(base_color)
    hsv = seed.to_hsv()
    patterns: List[Color] = []

    for i in range(light_count, 0, -1):
        patterns.append(
            Color.from_hsv(
                _get_hue(hsv, i, True, hue_step),
                _get_saturation(
                    hsv,
                    i,
                    True,
                    saturation_step,
                    saturation_step2,
                    light_count,
                    dark_count,
                ),
                _get_value(hsv, i, True, brightness_step1, brightness_step2),
                seed.a,
            )
        )
    patterns.append(seed)
    for i in range(1, dark_count + 1):
        patterns.append(
            Color.from_hsv(
                _get_hue(hsv, i, False, hue_step),
                _get_saturation(
                    hsv,
                    i,
                    False,
                    saturation_step,
                    saturation_step2,
                    light_count,
                    dark_count,
                ),
                _get_value(hsv, i, False, brightness_step1, brightness_step2),
                seed.a,
            )
        )

    if is_dark:
        background = Color.from_hex(_ANTD_DARK_BG)
        return [_mix_js(background, patterns[index], amount / 100) for index, amount in _DARK_MAP]
    return patterns


def generate_palette(
    base_color: str,
    hue_step: float = 2.0,
    saturation_step: float = 0.16,
    saturation_step2: float = 0.05,
    brightness_step1: float = 0.05,
    brightness_step2: float = 0.15,
    light_color_count: int = 5,
    dark_color_count: int = 4,
    is_dark: bool = False,
) -> "Dict[int, Color]":
    """从种子色生成 AntD 10 级色板（1..10，基色位于 6）。

    Args:
        base_color: 种子色（十六进制字符串）
        hue_step: 色相阶梯度数
        saturation_step: 浅色/最暗色饱和度阶梯
        saturation_step2: 深色饱和度阶梯
        brightness_step1: 浅色亮度阶梯
        brightness_step2: 深色亮度阶梯
        light_color_count: 浅色数量（AntD 默认 5）
        dark_color_count: 深色数量（AntD 默认 4）
        is_dark: 是否使用 AntD dark 色板（与 #141414 混合）

    Returns:
        {1: Color, ..., 10: Color}；1..10 与 AntD ``generateColorPalettes`` 一致，
        8/9/10 复用 4/5/6 档（AntD 的 textHover/text/textActive 映射）。
    """
    colors = _antd_colors(
        base_color,
        hue_step=hue_step,
        saturation_step=saturation_step,
        saturation_step2=saturation_step2,
        brightness_step1=brightness_step1,
        brightness_step2=brightness_step2,
        light_count=light_color_count,
        dark_count=dark_color_count,
        is_dark=is_dark,
    )
    index_map = _DARK_INDEX_MAP if is_dark else _LIGHT_INDEX_MAP
    return {level: colors[index] for level, index in index_map.items()}


def alpha(color: str, opacity: float) -> Color:
    """将颜色转为指定透明度的 rgba。

    Args:
        color: 颜色（十六进制字符串）
        opacity: 透明度 (0.0-1.0)

    Returns:
        带指定透明度的 Color
    """
    c = Color.from_hex(color)
    return Color(c.r, c.g, c.b, int(round(opacity * 255)))


def mix(color1: str, color2: str, weight: float = 0.5) -> Color:
    """两色混合。

    Args:
        color1: 颜色 1
        color2: 颜色 2
        weight: color2 的比例 (0.0-1.0)

    Returns:
        混合后的 Color
    """
    c1 = Color.from_hex(color1)
    c2 = Color.from_hex(color2)
    return c1.mix(c2, weight)


def _solid(base: Color, brightness: float, lighten: bool) -> Color:
    """AntD getSolidColor：亮色主题 darken，暗色主题 lighten。"""
    target = Color.from_hex("#FFFFFF" if lighten else "#000000")
    return _mix_js(base, target, brightness / 100)


def generate_neutral_palette(
    bg_base: str,
    text_base: str,
    is_dark: bool = False,
) -> "Dict[str, Color]":
    """从背景基色 + 文字基色生成 AntD 中性色集。

    Args:
        bg_base: 背景基色（亮色 '#FFFFFF'，暗色 '#000000'）
        text_base: 文字基色（亮色 '#000000'，暗色 '#FFFFFF'）
        is_dark: 是否使用 AntD darkAlgorithm 的中性色板

    Returns:
        中性色字典（text* / fill* / bg* / border*）
    """
    bg = Color.from_hex(bg_base)
    text = Color.from_hex(text_base)

    if is_dark:
        return {
            "text": text.with_alpha(0.85),
            "text_secondary": text.with_alpha(0.65),
            "text_tertiary": text.with_alpha(0.45),
            "text_quaternary": text.with_alpha(0.25),
            "fill": text.with_alpha(0.18),
            "fill_secondary": text.with_alpha(0.12),
            "fill_tertiary": text.with_alpha(0.08),
            "fill_quaternary": text.with_alpha(0.04),
            "bg_layout": _solid(bg, 0, True),
            "bg_container": _solid(bg, 8, True),
            "bg_elevated": _solid(bg, 12, True),
            "bg_spotlight": _solid(bg, 26, True),
            "border": _solid(bg, 26, True),
            "border_secondary": _solid(bg, 19, True),
            "border_disabled": _solid(bg, 26, True),
        }

    return {
        "text": text.with_alpha(0.88),
        "text_secondary": text.with_alpha(0.65),
        "text_tertiary": text.with_alpha(0.45),
        "text_quaternary": text.with_alpha(0.25),
        "fill": text.with_alpha(0.15),
        "fill_secondary": text.with_alpha(0.06),
        "fill_tertiary": text.with_alpha(0.04),
        "fill_quaternary": text.with_alpha(0.02),
        "bg_layout": _solid(bg, 4, False),
        "bg_container": bg,
        "bg_elevated": bg,
        "bg_spotlight": text.with_alpha(0.85),
        "border": _solid(bg, 15, False),
        "border_secondary": _solid(bg, 6, False),
        "border_disabled": _solid(bg, 15, False),
    }
