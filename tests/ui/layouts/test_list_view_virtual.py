"""P1-1: ListView 固定尺寸虚拟化测试

覆盖：
- item_extent 模式下只布局视口可见项 + overscan 缓冲（1000 项不全量布局）
- 滚动只平移视口并懒布局进入项，不触发 request_layout
- 内容总长 / max_scroll / 滚动定位正确
- 固定 extent 强制生效；隐藏项跳过
- 未设置 item_extent 时保持全量布局（向后兼容）
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import BoxConstraints, Component, ListView


class _FixedChild(Component):
    def __init__(self, width=100, height=20, name=""):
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


def _make_items(n, w=100, h=20):
    return [_FixedChild(w, h, f"item{i}") for i in range(n)]


def _wheel(delta=120):
    return MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=10, y=10, wheel_delta=delta))


class TestListViewVirtualization:
    def test_only_visible_plus_buffer_laid_out(self):
        items = _make_items(1000)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0, overscan_count=3)

        lv.layout(BoxConstraints(0, 300, 0, 300))

        laid_out = sum(1 for c in items if c.layout_calls > 0)
        visible = 300 // 20  # 15 项完全可见
        assert laid_out <= visible + 2 * 3 + 2
        assert laid_out >= visible
        assert laid_out < 1000

    def test_content_size_and_max_scroll(self):
        items = _make_items(1000, h=20)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 300))

        assert lv._content_size == 1000 * 20
        assert lv.max_scroll == 1000 * 20 - 300

    def test_scroll_does_not_request_layout(self):
        items = _make_items(1000)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 300))

        layout_requests = []
        repaints = []
        lv.request_layout = lambda: layout_requests.append(1)  # type: ignore[method-assign]
        lv.request_repaint = lambda: repaints.append(1)  # type: ignore[method-assign]

        # Windows 约定：delta 为负 = 向下滚动（offset 增大）
        consumed = lv._handle_mouse_wheel(_wheel(-120))

        assert consumed is True
        assert lv.scroll_offset == 40  # 120/120*40
        assert layout_requests == []
        assert repaints == [1]

    def test_scroll_lays_out_only_entering_items(self):
        items = _make_items(1000)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0, overscan_count=0)
        lv.layout(BoxConstraints(0, 200, 0, 200))

        calls_before = sum(c.layout_calls for c in items)
        lv.scroll_offset = 200  # 下移 10 项
        lv._sync_virtual_viewport()
        calls_after = sum(c.layout_calls for c in items)

        # 只新增布局“进入视口”的少量项，而不是全部 1000 项
        assert calls_after - calls_before <= 200 // 20 + 2 + 10

    def test_scroll_updates_item_offsets(self):
        items = _make_items(100)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0, overscan_count=0)
        lv.layout(BoxConstraints(0, 200, 0, 200))

        lv.scroll_offset = 50
        lv._sync_virtual_viewport()

        # 第 3 项（index=2）虚拟位置 = 2*20 - 50 = -10
        assert items[2].offset_y == -10
        # 第 4 项 = 80 - 50 = 30
        assert items[4].offset_y == 30

    def test_fixed_extent_forces_item_height(self):
        items = _make_items(10, h=999)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 200, 0, 200))

        assert items[0].height == 20
        for c in items[:10]:
            assert c.height == 20

    def test_spacing_and_padding_in_virtual_layout(self):
        items = _make_items(100)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=5, padding=10)
        lv.layout(BoxConstraints(0, 300, 0, 200))

        assert lv._content_size == 2 * 10 + 100 * 20 + 99 * 5
        assert items[0].offset_y == 10
        assert items[1].offset_y == 10 + 25

    def test_hidden_items_skipped(self):
        items = _make_items(100)
        items[3].visible = False
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 200))

        assert lv._content_size == 99 * 20
        # 隐藏项不参与虚拟索引：第 3 项（items[4]）位于 index=3 → y=60
        assert items[4].offset_y == 3 * 20

    def test_scroll_clamped(self):
        items = _make_items(100)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 200))

        lv.scroll_offset = 99999
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert lv.scroll_offset == lv.max_scroll

        lv.scroll_offset = -100
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert lv.scroll_offset == 0

    def test_horizontal_virtual_layout(self):
        items = _make_items(1000, w=30, h=50)
        lv = ListView(
            children=items,
            scrollbar_mode="never",
            scroll_direction="horizontal",
            item_extent=30,
            spacing=0,
            padding=0,
        )
        lv.layout(BoxConstraints(0, 300, 0, 100))

        laid_out = sum(1 for c in items if c.layout_calls > 0)
        assert laid_out <= 300 // 30 + 2 * 3 + 2
        assert lv.max_scroll == 1000 * 30 - 300

    def test_non_virtual_mode_still_lays_out_all(self):
        items = _make_items(100)
        lv = ListView(children=items, scrollbar_mode="never", spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 100))

        assert all(c.layout_calls == 1 for c in items)


class TestListViewVirtualRenderHitConsistency:
    def test_render_skips_off_viewport_items(self):
        """渲染只绘制视口内的项（平移烤进 offset）"""
        items = _make_items(1000)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 300))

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
            orig = c.paint

            def _paint(_ctx, _c=c, _orig=orig):
                painted.append(_c)
                _orig(_ctx)

            c.paint = _paint  # type: ignore[method-assign]

        lv.render(ctx)

        assert 0 < len(painted) <= 300 // 20 + 2

    def test_hit_test_returns_visible_item(self):
        items = _make_items(1000, h=20)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 300))

        hit = lv.find_component_at(10, 10)
        assert hit is items[0]

        hit2 = lv.find_component_at(10, 45)
        assert hit2 is items[2]

    def test_hit_test_after_scroll(self):
        items = _make_items(1000, h=20)
        lv = ListView(children=items, scrollbar_mode="never", item_extent=20, spacing=0, padding=0)
        lv.layout(BoxConstraints(0, 300, 0, 300))

        lv.scroll_offset = 40
        lv._sync_virtual_viewport()

        assert lv.find_component_at(10, 5) is items[2]
