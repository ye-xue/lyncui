"""Slider range / marks / show_value 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Slider, Window
from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer


def _mount(slider, width=400, height=160):
    win = Window(title="t", width=width, height=height, children=[slider])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestSliderRange:
    def test_range_value_normalized(self):
        slider = Slider(range=True, value=(80, 20))
        assert slider.value == (20, 80)

    def test_range_from_scalar(self):
        slider = Slider(value=40)
        slider.range = True
        assert slider.value == (40, 40)
        slider.range = False
        assert slider.value == 40

    def test_drag_lower_thumb(self):
        changes = []
        slider = Slider(range=True, value=(20, 80), on_change=changes.append)
        _, runner = _mount(slider)
        try:
            thumb = slider.effective_thumb_size
            padding = thumb / 2
            track_w = slider.width - thumb
            x = padding + 0.4 * track_w
            runner.click(int(x), int(slider.height / 2))
            assert abs(slider.value[0] - 40) <= 1
            assert slider.value[1] == 80
            assert abs(changes[-1][0] - 40) <= 1
            assert changes[-1][1] == 80
        finally:
            runner.teardown()

    def test_drag_upper_thumb(self):
        slider = Slider(range=True, value=(20, 80))
        _, runner = _mount(slider)
        try:
            thumb = slider.effective_thumb_size
            padding = thumb / 2
            track_w = slider.width - thumb
            x = padding + 0.6 * track_w
            runner.click(int(x), int(slider.height / 2))
            assert slider.value[0] == 20
            assert abs(slider.value[1] - 60) <= 1
        finally:
            runner.teardown()

    def test_drag_cannot_cross(self):
        slider = Slider(range=True, value=(40, 60))
        _, runner = _mount(slider)
        try:
            thumb = slider.effective_thumb_size
            padding = thumb / 2
            track_w = slider.width - thumb
            x = padding + 0.9 * track_w
            runner.click(int(x), int(slider.height / 2))
            # 最近的是 upper（60），拖到 90 应保持 lower ≤ upper
            assert slider.value[0] <= slider.value[1]
            assert 88 <= slider.value[1] <= 90
        finally:
            runner.teardown()


class TestSliderMarks:
    def test_marks_increase_height(self):
        plain = Slider()
        marked = Slider(marks={0: "0", 50: "50", 100: "100"})
        assert marked.get_preferred_size()[1] > plain.get_preferred_size()[1]
        assert marked.marks == {0: "0", 50: "50", 100: "100"}

    def test_marks_render(self):
        slider = Slider(marks={0: "零", 50: "半", 100: "满"})
        _, runner = _mount(slider)
        try:
            ctx = runner.pump_frame()
            assert "零" in ctx.texts()
            assert "半" in ctx.texts()
            assert "满" in ctx.texts()
        finally:
            runner.teardown()

    def test_marks_setter(self):
        slider = Slider()
        assert slider.marks == {}
        slider.marks = {25: "25%"}
        assert slider.marks == {25: "25%"}

    def test_range_with_marks(self):
        slider = Slider(range=True, value=(20, 80), marks={0: "0", 100: "100"}, show_value=True)
        _, runner = _mount(slider)
        try:
            ctx = runner.pump_frame()
            assert "20 - 80" in ctx.texts()
            assert "0" in ctx.texts() and "100" in ctx.texts()
        finally:
            runner.teardown()


class TestSliderShowValueRepaint:
    def test_paint_bounds_cover_value_text(self):
        """值文本绘制在布局矩形右侧之外，paint_bounds 必须覆盖其区域。"""
        slider = Slider(value=40, show_value=True)
        _, runner = _mount(slider)
        try:
            x, y, w, h = slider.paint_bounds()
            # 焦点环固定外扩 2px（P1-A 焦点接入）；值文本在右侧 +8 起、宽 80
            assert x == -2 and y == -2
            assert w >= slider.width + 8 + 80
            assert h >= slider.height
        finally:
            runner.teardown()

    def test_paint_bounds_default_without_show_value(self):
        slider = Slider(value=40)
        _, runner = _mount(slider)
        try:
            # 即使无 hover / 值文本，paint_bounds 也包含焦点环外扩（2px）
            assert slider.paint_bounds() == (-2.0, -2.0, slider.width + 4.0, slider.height + 4.0)
        finally:
            runner.teardown()

    def test_drag_reports_dirty_rect_covering_value_text(self, headless_runner):
        """回归：拖动后分层脏区必须覆盖值文本区域。

        show_value 文本绘制在 self.width + 8 起；若脏区止于组件布局矩形，
        DComp 部分更新不会重绘文本 → 拖动后显示的数值停滞（只剩滑块移动）。
        """
        renderer = LayeredHeadlessRenderer(width=400, height=240)
        slider = Slider(value=20, show_value=True)
        win = Window(title="t", width=400, height=240, children=[slider], renderer=renderer)
        runner = headless_runner(win)
        runner.pump_frame()

        renderer.dirty_marks.clear()
        origin_x, origin_y = slider.get_absolute_position()
        thumb = slider.effective_thumb_size
        track_w = slider.width - thumb
        x = origin_x + thumb / 2 + 0.5 * track_w
        y = origin_y + slider.height / 2
        runner.click(int(x), int(y))
        assert slider.value != 20

        rects = [r for _hwnd, token, r in renderer.dirty_marks if token is BASE_LAYER and r is not None]
        assert rects
        text_x0 = origin_x + slider.width + 8
        text_x1 = text_x0 + 80
        assert any(r.x <= text_x0 and r.x + r.width >= text_x1 for r in rects)
