"""锚定气泡轮廓（``build_bubble_path``）回归：四角圆弧齐全、箭头只在朝向锚点一侧伸出。"""

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.ui.feedback._anchored_bubble import build_bubble_path, outward_offset
from lyncui.ui.overlay.placement import OverlaySide

WIDTH = 100.0
HEIGHT = 40.0
RADIUS = 4.0
ARROW = 6.0

# 每个方向箭头伸出面板外的距离（与放置协议的主轴间距一致）
_TIP = {
    OverlaySide.TOP: (50.0, HEIGHT + ARROW),
    OverlaySide.BOTTOM: (50.0, -ARROW),
    OverlaySide.LEFT: (WIDTH + ARROW, 20.0),
    OverlaySide.RIGHT: (-ARROW, 20.0),
}


def _ops(side, tip):
    ctx = HeadlessGraphicsContext()
    path = build_bubble_path(
        ctx,
        width=WIDTH,
        height=HEIGHT,
        tip_x=tip[0],
        tip_y=tip[1],
        side=side,
        arrow_size=ARROW,
        radius=RADIUS,
        clamp_tip=True,
    )
    ops = list(path.ops)
    path.dispose()
    return ops


def _points(ops):
    return [
        (op["x"], op["y"]) for op in ops if op["op"] in ("move_to", "line_to")
    ]


@pytest.mark.parametrize("side", list(OverlaySide))
def test_all_four_corners_are_rounded(side):
    arcs = [op for op in _ops(side, (50.0, 20.0)) if op["op"] == "arc_to"]
    assert len(arcs) == 4
    centers = {
        (round(arc["rect"].x + arc["rect"].width / 2, 3), round(arc["rect"].y + arc["rect"].height / 2, 3))
        for arc in arcs
    }
    assert centers == {
        (RADIUS, RADIUS),
        (WIDTH - RADIUS, RADIUS),
        (RADIUS, HEIGHT - RADIUS),
        (WIDTH - RADIUS, HEIGHT - RADIUS),
    }


@pytest.mark.parametrize("side", list(OverlaySide))
def test_arrow_apex_is_only_point_outside_panel(side):
    tip = _TIP[side]
    points = _points(_ops(side, tip))

    assert points.count(tip) == 1
    for x, y in points:
        if (x, y) == tip:
            continue
        assert 0.0 <= x <= WIDTH, (side, x, y)
        assert 0.0 <= y <= HEIGHT, (side, x, y)


@pytest.mark.parametrize(
    "side,expected",
    [
        (OverlaySide.TOP, (0.0, 6.0)),
        (OverlaySide.BOTTOM, (0.0, 6.0)),
        (OverlaySide.LEFT, (6.0, 0.0)),
        (OverlaySide.RIGHT, (6.0, 0.0)),
    ],
)
def test_outward_offset_follows_side(side, expected):
    assert outward_offset(side, 6) == expected
