"""GridView 分数 / 负偏移几何取整（F-PRIM-18）。

审计发现布局与命中中的 ``int(x)`` / ``int(y)`` 对负数是**向零截断**：虚拟滚动
产生的负行坐标（如 ``-10.5``）被截成 ``-10``，分数 / 负滚动偏移下格子位置与
命中几何出现半像素级偏差。修复统一走 ``math.floor``：

- 负值向下取整（``-10.5 → -11``），行序单调、命中与视觉同源；
- 非负值与 ``int()`` 完全一致（合法非负整数几何视觉零变化）。

本组测试覆盖：

- ``_pixel_floor`` 取整语义（负分数 / 非负分数 / 整数）；
- 分数滚动偏移下虚拟行坐标按 floor 落位，且 ``find_component_at`` 与落位后
  的可视矩形一致（命中 / 视觉同源）；
- 合法非负分数几何（非虚拟布局）与旧 ``int()`` 结果逐项一致。
"""

from __future__ import annotations

import math

from lyncui.ui import BoxConstraints, Component, GridView
from lyncui.ui.layouts.grid_view import _pixel_floor


class _FixedChild(Component):
    def __init__(self, width: float = 50, height: float = 30, name: str = ""):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.name = name

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


def _make_virtual_grid(count: int = 40):
    items = [_FixedChild(50, 30, f"item{i}") for i in range(count)]
    grid = GridView(
        children=items,
        columns=4,
        run_spacing=0,
        item_extent=50,
        scrollbar_mode="never",
        overscan_count=2,
    )
    grid.layout(BoxConstraints(0, 400, 0, 200))
    return grid, items


# ==================== 取整语义 ====================


class TestPixelFloor:
    def test_negative_fraction_floors_away_from_zero(self):
        assert _pixel_floor(-0.5) == -1
        assert _pixel_floor(-10.5) == -11
        assert _pixel_floor(-60.5) == -61
        # 与 int() 的向零截断区分（修复点）
        assert _pixel_floor(-10.5) != int(-10.5)

    def test_non_negative_matches_int(self):
        for value in (0, 1.0, 12.0, 12.7, 36.6667, 73.3333, 400.0):
            assert _pixel_floor(value) == int(value), f"{value} 非负值应与 int() 一致"

    def test_exact_negative_integers_unchanged(self):
        for value in (-1.0, -10.0, -61.0):
            assert _pixel_floor(value) == int(value)


# ==================== 分数滚动偏移：几何与命中同源 ====================


class TestFractionalScrollGeometry:
    def test_negative_row_offsets_use_floor(self):
        grid, items = _make_virtual_grid()
        grid.scroll_offset = 60.5
        grid._sync_virtual_viewport()

        # stride=50：行 0 y=-60.5、行 1 y=-10.5、行 2 y=39.5
        assert items[0].offset_y == math.floor(-60.5) == -61
        assert items[4].offset_y == math.floor(-10.5) == -11
        assert items[4].offset_y != int(-10.5), "负偏移不得向零截断"
        assert items[8].offset_y == math.floor(39.5) == 39

    def test_hit_test_matches_floored_visual_rect(self):
        grid, items = _make_virtual_grid()
        grid.scroll_offset = 60.5
        grid._sync_virtual_viewport()

        # 行 1（items[4]）落位 [-11, 39)：落位矩形的中间命中该行
        first_visible = items[4]
        assert first_visible.offset_y == -11
        assert grid.find_component_at(10, 5) is first_visible
        assert grid.find_component_at(10, 38) is first_visible
        # 落位矩形下边界（y=39）起属于下一行：命中与视觉同源（不重叠、不空洞）
        assert grid.find_component_at(10, 39) is items[8]

    def test_fractional_row_height_alignment(self):
        grid, items = _make_virtual_grid()
        # 分数单元格：400 宽 4 列 + 默认 gutter 16 → 88.0；用分数滚动校验行内 sibling 对齐
        grid.scroll_offset = 0.5
        grid._sync_virtual_viewport()

        assert items[0].offset_y == math.floor(-0.5) == -1
        # 同一行（row 1）四个格子 y 对齐
        row_y = items[4].offset_y
        assert items[5].offset_y == items[6].offset_y == items[7].offset_y == row_y
        # 行内几何仍与行 stride 对齐（视觉行高 50）
        assert items[8].offset_y == math.floor(100.0 - 0.5) == 99


# ==================== 非负场景几何零变化 ====================


class TestNonNegativeGeometryUnchanged:
    def test_fractional_cell_layout_matches_int_reference(self):
        children = [_FixedChild(100, 50, f"c{i}") for i in range(5)]
        grid = GridView(children=children, columns=3, spacing=10, run_spacing=0)
        grid.layout(BoxConstraints(0, 100, 0, 500))

        # 旧实现（int 向零截断）在非负区间与 floor 相同：逐项与 int() 参考值一致
        cell_width = (100 - 10 * 2) / 3
        assert children[1].offset_x == int(cell_width + 10) == 36
        assert children[2].offset_x == int(2 * (cell_width + 10)) == 73
        assert children[3].offset_y == 50
        assert children[0].offset_x == 0
        assert all(child.offset_x >= 0 and child.offset_y >= 0 for child in children)
