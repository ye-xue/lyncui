from tiny_gui.platform.headless import HeadlessGraphicsContext, HeadlessRunner
from tiny_gui.ui import BoxConstraints, Pagination, Window


def _mount(pagination, width=700, height=120):
    window = Window(title="t", width=width, height=height, children=[pagination])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


class TestPagination:
    def test_default(self):
        p = Pagination()
        assert p.total == 0
        assert p.page_size == 10
        assert p.current == 1
        assert p.show_total is None

    def test_with_total(self):
        p = Pagination(total=100)
        assert p.total == 100

    def test_page_size(self):
        p = Pagination(total=100, page_size=20)
        assert p.page_size == 20

    def test_current(self):
        p = Pagination(total=100, current=3)
        assert p.current == 3

    def test_total_pages(self):
        p = Pagination(total=100, page_size=10)
        assert p._total_pages == 10

    def test_total_pages_round_up(self):
        p = Pagination(total=95, page_size=10)
        assert p._total_pages == 10

    def test_layout(self):
        p = Pagination(total=100)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w > 0
        assert h > 0

    def test_pagers(self):
        p = Pagination(total=100, page_size=10, current=1, pager_count=7)
        pagers = p._get_pagers()
        assert len(pagers) > 0
        assert 1 in pagers


class TestPagerCountConsistency:
    """pager_count 含首末页与省略号：项数与页码行宽度不随 current 抖动。"""

    def test_pager_items_constant_count_across_currents(self):
        for total in (100, 500):
            for current in range(1, 11):
                p = Pagination(total=total, page_size=10, current=current)
                pagers = p._get_pagers()
                assert len(pagers) == 7
                assert 1 in pagers
                assert current in pagers
                assert p._total_pages in pagers

    def test_pager_row_width_constant_across_currents(self):
        p = Pagination(total=100, page_size=10)
        widths = set()
        for current in range(1, 11):
            p.current = current
            p.layout(BoxConstraints.loose(1000, 100))
            widths.add(round(p.width, 4))
        assert len(widths) == 1

    def test_pager_count_below_five_uses_minimum_five_items(self):
        p = Pagination(total=500, page_size=10, current=10, pager_count=3)
        assert len(p._get_pagers()) == 5


class TestInteractionRelayout:
    """用户翻页必须重排（只 repaint 会让宽度 / 几何陈旧，尾部元素被裁掉）。"""

    def test_click_next_in_simple_mode_reflows_growing_label(self):
        p = Pagination(total=100, page_size=10, current=9, simple=True)
        _, runner = _mount(p)
        try:
            before = p.width
            rects = p._get_pager_rects()
            key, rx, ry, rw, rh = rects[-1]
            assert key == "next"
            offset = p._get_offset_x()
            runner.click(int(offset + rx + rw / 2), int(ry + rh / 2))
            runner.pump_frame()
            assert p.current == 10
            assert p.width > before
            assert p.width == p.get_preferred_size()[0]
        finally:
            runner.teardown()

    def test_clicking_through_pages_keeps_next_arrow_inside_bounds(self):
        p = Pagination(total=100, page_size=10)
        _, runner = _mount(p)
        try:
            for expected in range(2, 7):
                rects = p._get_pager_rects()
                key, rx, ry, rw, rh = rects[-1]
                assert key == "next"
                offset = p._get_offset_x()
                runner.click(int(offset + rx + rw / 2), int(ry + rh / 2))
                runner.pump_frame()
                assert p.current == expected
                assert p._get_pager_rects()[-1][0] == "next"
                right = max(
                    offset + rx2 + rw2 for _key, rx2, _ry, rw2, _rh in p._get_pager_rects()
                )
                assert right <= p.width + 1e-6
        finally:
            runner.teardown()

    def test_jump_submit_requests_layout(self, monkeypatch):
        p = Pagination(total=100, page_size=10, simple=True, quick_jumper=True)
        calls = []
        monkeypatch.setattr(p, "request_layout", lambda: calls.append(True))
        inner = p._jump_input._children[0]
        inner.value = "10"
        p._on_jump_submit()
        assert p.current == 10
        assert calls


class TestNarrowLayoutFitting:
    """窄约束下只绘制完整放得下的元素，不允许越出 layout 矩形。"""

    def test_no_drawing_outside_layout_bounds(self):
        for width in (460, 300, 220, 120, 80):
            p = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
            ctx = HeadlessGraphicsContext()
            p.layout(BoxConstraints.loose(width, 120))
            p.paint(ctx)
            offset = p._get_offset_x()
            for _key, rx, _ry, rw, _rh in p._get_pager_rects():
                assert offset + rx + rw <= p.width + 1e-6
            for call in ctx.calls:
                if call.get("method") not in ("draw_rectangle", "draw_text"):
                    continue
                rect = call["rect"]
                assert rect.x >= -1e-6
                assert rect.y >= -1e-6
                assert rect.x + rect.width <= p.width + 1e-6
                assert rect.y + rect.height <= p.height + 1e-6
            for rect in (p._size_rect, p._jump_rect):
                if rect is not None:
                    assert rect[0] + rect[2] <= p.width + 1e-6

    def test_too_narrow_hides_addons_as_whole(self):
        p = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
        p.layout(BoxConstraints.loose(220, 120))
        assert p._size_rect is None
        assert p._jump_rect is None
        assert p._jump_prefix_rect is None
        assert p._jump_suffix_rect is None
        assert p._size_select.visible is False
        assert p._jump_input.visible is False
        # 随后放宽约束，控件应恢复显示并可完整绘制
        p.layout(BoxConstraints.loose(700, 120))
        assert p._size_rect is not None
        assert p._jump_rect is not None
        assert p._size_select.visible is True
        assert p._jump_input.visible is True

    def test_partial_width_hides_only_overflowing_addon(self):
        p = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
        p.layout(BoxConstraints.loose(460, 120))
        assert p._size_rect is not None
        assert p._size_rect[0] + p._size_rect[2] <= p.width + 1e-6
        assert p._jump_rect is None
        assert p._jump_input.visible is False
        assert p._size_select.visible is True
