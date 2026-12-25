"""P1-1: GridView 固定行高虚拟滚动测试

覆盖：
- item_extent 模式下只布局可见行 + overscan 缓冲
- 滚动平移视口并懒布局进入行，不触发 request_layout
- 内容高度 / max_scroll 正确
- 裁剪、命中、渲染一致（行固定高度，hit 随滚动更新）
- 未设置 item_extent 时保持原全量网格布局
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import BoxConstraints, Component, GridView


class _FixedChild(Component):
    def __init__(self, width=50, height=30, name=""):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.name = name
        self.layout_calls = 0

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        self.layout_calls += 1
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


def _make_items(n, w=50, h=30):
    return [_FixedChild(w, h, f"item{i}") for i in range(n)]


def _wheel(delta=-120):
    return MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=10, y=10, wheel_delta=delta))


class TestGridViewVirtualization:
    def test_only_visible_rows_laid_out(self):
        items = _make_items(1000)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=0,
            item_extent=50,
            scrollbar_mode="never",
            overscan_count=1,
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        laid_out = sum(1 for c in items if c.layout_calls > 0)
        visible_rows = 200 // 50
        assert laid_out <= (visible_rows + 2 * 1 + 2) * 4
        assert laid_out < 1000

    def test_content_size_and_max_scroll(self):
        items = _make_items(1000)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=10,
            item_extent=50,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        rows = 1000 // 4
        expected_content = rows * 50 + (rows - 1) * 10
        assert gv._content_size == expected_content
        assert gv.max_scroll == expected_content - 200

    def test_scroll_does_not_request_layout(self):
        items = _make_items(1000)
        gv = GridView(children=items, columns=4, item_extent=50, scrollbar_mode="never")
        gv.layout(BoxConstraints(0, 400, 0, 200))

        layout_requests = []
        repaints = []
        gv.request_layout = lambda: layout_requests.append(1)  # type: ignore[method-assign]
        gv.request_repaint = lambda: repaints.append(1)  # type: ignore[method-assign]

        consumed = gv._handle_mouse_wheel(_wheel())

        assert consumed is True
        assert gv.scroll_offset == 40
        assert layout_requests == []
        assert repaints == [1]

    def test_fixed_row_extent(self):
        items = _make_items(20, h=999)
        gv = GridView(children=items, columns=4, spacing=0, run_spacing=0, item_extent=50, scrollbar_mode="never")
        gv.layout(BoxConstraints(0, 400, 0, 200))
        assert items[0].height == 50
        assert items[1].offset_y == items[0].offset_y

    def test_scroll_offsets_rows(self):
        items = _make_items(100)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=0,
            item_extent=50,
            scrollbar_mode="never",
            overscan_count=0,
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        gv.scroll_offset = 60
        gv._sync_virtual_viewport()
        # 第二行（items[4..7]）y = 50 - 60 = -10
        assert items[4].offset_y == -10
        # 第三行（items[8..11]）y = 100 - 60 = 40
        assert items[8].offset_y == 40

    def test_hit_test_within_viewport(self):
        items = _make_items(1000)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=0,
            item_extent=50,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        # 第一行第一列
        assert gv.find_component_at(10, 10) is items[0]
        # 第二行第二列
        assert gv.find_component_at(110, 60) is items[4 + 1]

    def test_hit_test_outside_clip_returns_none(self):
        items = _make_items(100)
        gv = GridView(children=items, columns=4, item_extent=50, scrollbar_mode="never")
        gv.layout(BoxConstraints(0, 400, 0, 200))

        assert gv.find_component_at(-1, 10) is None
        assert gv.find_component_at(10, 500) is None

    def test_hit_test_after_scroll(self):
        items = _make_items(1000)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=0,
            item_extent=50,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        gv.scroll_offset = 50
        gv._sync_virtual_viewport()

        # 顶部现在是第二行
        assert gv.find_component_at(10, 5) is items[4]

    def test_render_skips_off_viewport_rows(self):
        items = _make_items(1000)
        gv = GridView(
            children=items,
            columns=4,
            spacing=0,
            run_spacing=0,
            item_extent=50,
            scrollbar_mode="never",
        )
        gv.layout(BoxConstraints(0, 400, 0, 200))

        painted = []

        class _Context:
            def save_clip(self):
                pass

            def clip_rect(self, *a):
                pass

            def restore_clip(self):
                pass

            def save(self):
                pass

            def translate(self, *a):
                pass

            def restore(self):
                pass

        ctx = _Context()
        for c in items:
            original = c.paint

            def _paint(_ctx, _c=c, _orig=original):
                painted.append(_c)
                _orig(_ctx)

            c.paint = _paint  # type: ignore[method-assign]

        gv.render(ctx)

        assert 0 < len(painted) <= (200 // 50 + 2) * 4

    def test_non_virtual_mode_unchanged(self):
        items = _make_items(12)
        gv = GridView(children=items, columns=3, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 300, 0, 300))

        assert all(c.layout_calls == 1 for c in items)
        assert gv.max_scroll == 0
