"""Pagination P1：show_size_changer / quick_jumper / simple / disabled 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Pagination, Window


def _mount(pagination, width=700, height=120):
    win = Window(title="t", width=width, height=height, children=[pagination])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestPageSizeChanger:
    def test_creates_select_and_changes_size(self):
        changes = []
        pagination = Pagination(
            total=100,
            page_size=10,
            show_size_changer=True,
            on_change=lambda page, size: changes.append((page, size)),
        )
        _, runner = _mount(pagination)
        try:
            assert pagination._size_select is not None
            assert pagination._size_inner is not None
            assert pagination._size_rect is not None
            pagination._on_size_changed("20")
            assert pagination.page_size == 20
            assert pagination.current == 1
            assert pagination._size_inner.value == "20"
            assert changes == [(1, 20)]
            assert pagination._total_pages == 5
        finally:
            runner.teardown()

    def test_page_size_setter_syncs_select(self):
        pagination = Pagination(total=100, show_size_changer=True)
        pagination.page_size = 50
        assert pagination._size_inner is not None
        assert pagination._size_inner.value == "50"

    def test_toggle_size_changer_runtime(self):
        pagination = Pagination(total=100)
        assert pagination._size_select is None
        pagination.show_size_changer = True
        assert pagination._size_select is not None
        pagination.show_size_changer = False
        assert pagination._size_select is None


class TestQuickJumper:
    def test_jump_to_page(self):
        changes = []
        pagination = Pagination(
            total=100,
            page_size=10,
            quick_jumper=True,
            on_change=lambda page, size: changes.append((page, size)),
        )
        _, runner = _mount(pagination)
        try:
            assert pagination._jump_input is not None
            assert pagination._jump_rect is not None
            inner = pagination._jump_input._children[0]
            inner.value = "3"
            pagination._on_jump_submit()
            assert pagination.current == 3
            assert inner.value == ""
            assert changes == [(3, 10)]
        finally:
            runner.teardown()

    def test_jump_clamped(self):
        pagination = Pagination(total=100, page_size=10, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            inner = pagination._jump_input._children[0]
            inner.value = "999"
            pagination._on_jump_submit()
            assert pagination.current == 10
        finally:
            runner.teardown()

    def test_invalid_jump_clears_input(self):
        pagination = Pagination(total=100, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            inner = pagination._jump_input._children[0]
            inner.value = "abc"
            pagination._on_jump_submit()
            assert pagination.current == 1
            assert inner.value == ""
        finally:
            runner.teardown()


class TestSimplePagination:
    def test_simple_rects_and_render(self):
        pagination = Pagination(total=100, page_size=10, current=2, simple=True)
        _, runner = _mount(pagination)
        try:
            assert len(pagination._get_pager_rects()) == 3
            ctx = runner.pump_frame()
            assert "2 / 10" in ctx.texts()
            assert pagination._size_rect is None
        finally:
            runner.teardown()

    def test_simple_total_width_smaller(self):
        simple = Pagination(total=1000, page_size=10, simple=True)
        full = Pagination(total=1000, page_size=10)
        assert simple.get_preferred_size()[0] < full.get_preferred_size()[0]


class TestDisabledPagination:
    def test_disabled_blocks_click(self):
        changes = []
        pagination = Pagination(total=100, page_size=10, disabled=True, on_change=lambda p, s: changes.append(p))
        _, runner = _mount(pagination)
        try:
            rects = pagination._get_pager_rects()
            next_rect = rects[-1]
            _, rx, _, rw, rh = next_rect
            offset = pagination._get_offset_x()
            runner.click(int(offset + rx + rw / 2), int(rh / 2))
            assert changes == []
            assert pagination.current == 1
        finally:
            runner.teardown()

    def test_disabled_propagates_to_widgets(self):
        pagination = Pagination(total=100, show_size_changer=True, quick_jumper=True, disabled=True)
        _, runner = _mount(pagination)
        try:
            assert pagination._size_inner.disabled is True
            assert pagination._jump_input._children[0].disabled is True
            pagination.disabled = False
            assert pagination._size_inner.disabled is False
        finally:
            runner.teardown()


class TestAddonAlignment:
    """第 6 节：每页条数选择器 / 跳页输入框与页码按钮同高、文字垂直居中。"""

    def test_addon_boxes_match_button_height(self):
        pagination = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            btn = pagination.effective_btn_size
            assert pagination._size_rect is not None
            assert pagination._jump_rect is not None
            assert pagination._size_rect == (pagination._size_rect[0], 0.0, 92.0, btn)
            assert pagination._jump_rect[3] == btn
            # 内部控件（Select / Input）自身的首选高度也要跟随，否则触发框仍是旧高度
            assert pagination._size_inner.effective_height == btn
            assert pagination._jump_input._children[0].effective_height == btn
        finally:
            runner.teardown()

    def test_addon_boxes_vertically_centered(self):
        pagination = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            for rect in (pagination._size_rect, pagination._jump_rect):
                _, y, _, h = rect
                assert y == (pagination.height - h) / 2
        finally:
            runner.teardown()

    def test_jump_labels_vertically_centered(self):
        pagination = Pagination(total=200, page_size=10, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            for rect in (pagination._jump_prefix_rect, pagination._jump_suffix_rect):
                _, y, _, h = rect
                assert y + h / 2 == pagination.height / 2
        finally:
            runner.teardown()

    def test_addon_boxes_follow_btn_size(self):
        """btn_size 覆盖后（不重新构建控件）附加控件高度照样跟随。"""
        pagination = Pagination(total=200, page_size=10, show_size_changer=True, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            pagination.btn_size = 40
            runner.pump_frame()
            assert pagination._size_rect[3] == 40
            assert pagination._jump_rect[3] == 40
            assert pagination._size_inner.effective_height == 40
            assert pagination._jump_input._children[0].effective_height == 40
        finally:
            runner.teardown()


class TestSimpleLayout:
    """第 7 节：简洁模式中间文本按实测宽度占位，两位数页码不与下一页箭头重叠。"""

    def test_two_digit_label_does_not_overlap_next(self):
        pagination = Pagination(total=100, page_size=10, current=10, simple=True)
        _, runner = _mount(pagination)
        try:
            prev, label, nxt = pagination._get_pager_rects()
            assert prev[1] + prev[3] < label[1]
            assert label[1] + label[3] < nxt[1]
            assert pagination.width >= nxt[1] + nxt[3]
        finally:
            runner.teardown()

    def test_label_width_grows_with_digits(self):
        one = Pagination(total=100, page_size=10, current=2, simple=True)
        two = Pagination(total=100, page_size=10, current=10, simple=True)
        assert one.get_preferred_size()[0] < two.get_preferred_size()[0]
        assert one._simple_rects()[1][3] < two._simple_rects()[1][3]

    def test_simple_label_drawn_inside_middle_rect(self):
        pagination = Pagination(total=100, page_size=10, current=10, simple=True)
        _, runner = _mount(pagination)
        try:
            ctx = runner.pump_frame()
            drawn = [c for c in ctx.calls if c.get("method") == "draw_text" and c["text"] == "10 / 10"]
            assert len(drawn) == 1
            text_rect = drawn[0]["rect"]
            offset = pagination._get_offset_x()
            _, lx, _, lw, _ = pagination._get_pager_rects()[1]
            assert offset + lx <= text_rect.x
            assert text_rect.x + text_rect.width <= offset + lx + lw
        finally:
            runner.teardown()

    def test_simple_arrows_use_vector_glyphs(self):
        """上一页/下一页用矢量箭头（与完整模式同一套），不再用 ‹ › 文字字形。"""
        pagination = Pagination(total=100, page_size=10, current=2, simple=True)
        _, runner = _mount(pagination)
        try:
            ctx = runner.pump_frame()
            assert "‹" not in ctx.texts()
            assert "›" not in ctx.texts()
            assert ctx.method_count("draw_path") >= 2
        finally:
            runner.teardown()

    def test_simple_toggle_hides_addons(self):
        pagination = Pagination(total=100, show_size_changer=True, quick_jumper=True)
        _, runner = _mount(pagination)
        try:
            assert pagination._size_select.visible is True
            pagination.simple = True
            runner.pump_frame()
            assert pagination._size_select.visible is False
            assert pagination._jump_input.visible is False
            pagination.simple = False
            runner.pump_frame()
            assert pagination._size_select.visible is True
            assert pagination._jump_input.visible is True
        finally:
            runner.teardown()
