"""测试 MediaQuery 响应式断点系统"""

from unittest.mock import MagicMock

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.media_query import LayoutBuilder, MediaQuery, MediaQueryData


class _MockWindow(MagicMock):
    pass


class _MockComponent(Component):
    def __init__(self, preferred_w=50, preferred_h=50):
        super().__init__()
        self._pref_w = preferred_w
        self._pref_h = preferred_h

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        self._intrinsic_size = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = self._intrinsic_size
        return self._intrinsic_size


class TestMediaQueryData:
    def test_default_state(self):
        data = MediaQueryData()
        assert data.width == 0
        assert data.height == 0
        assert data.dpi_scale == 1.0
        assert data.breakpoint == "xs"

    def test_with_params(self):
        data = MediaQueryData(width=1024, height=768, dpi_scale=1.5)
        assert data.width == 1024
        assert data.height == 768
        assert data.dpi_scale == 1.5

    def test_update_changes_dimensions(self):
        data = MediaQueryData(width=800, height=600, dpi_scale=1.0)
        data.update(1920, 1080, dpi_scale=2.0)
        assert data.width == 1920
        assert data.height == 1080
        assert data.dpi_scale == 2.0

    def test_update_keeps_dpi_when_none(self):
        data = MediaQueryData(width=800, height=600, dpi_scale=1.5)
        data.update(1024, 768)
        assert data.width == 1024
        assert data.height == 768
        assert data.dpi_scale == 1.5

    def test_update_recalculates_breakpoint(self):
        data = MediaQueryData(width=500)
        assert data.breakpoint == "xs"
        data.update(800, 600)
        assert data.breakpoint == "sm"

    def test_breakpoint_xs(self):
        data = MediaQueryData(width=500)
        assert data.breakpoint == "xs"

    def test_breakpoint_sm(self):
        data = MediaQueryData(width=768)
        assert data.breakpoint == "sm"

    def test_breakpoint_md(self):
        data = MediaQueryData(width=992)
        assert data.breakpoint == "md"

    def test_breakpoint_lg(self):
        data = MediaQueryData(width=1200)
        assert data.breakpoint == "lg"

    def test_breakpoint_xl(self):
        data = MediaQueryData(width=1920)
        assert data.breakpoint == "xl"

    def test_breakpoint_sm_boundary(self):
        data = MediaQueryData(width=767)
        assert data.breakpoint == "xs"
        data.update(768, 600)
        assert data.breakpoint == "sm"

    def test_is_mobile(self):
        data = MediaQueryData(width=500)
        assert data.is_mobile is True
        data.update(800, 600)
        assert data.is_mobile is False

    def test_is_tablet(self):
        data = MediaQueryData(width=500)
        assert data.is_tablet is False
        data = MediaQueryData(width=800)
        assert data.is_tablet is True
        data = MediaQueryData(width=1000)
        assert data.is_tablet is False

    def test_is_desktop(self):
        data = MediaQueryData(width=800)
        assert data.is_desktop is False
        data = MediaQueryData(width=1000)
        assert data.is_desktop is True

    def test_is_large_desktop(self):
        data = MediaQueryData(width=1000)
        assert data.is_large_desktop is False
        data = MediaQueryData(width=1200)
        assert data.is_large_desktop is True

    def test_calc_breakpoint_static(self):
        assert MediaQueryData._calc_breakpoint(0) == "xs"
        assert MediaQueryData._calc_breakpoint(768) == "sm"
        assert MediaQueryData._calc_breakpoint(992) == "md"
        assert MediaQueryData._calc_breakpoint(1200) == "lg"
        assert MediaQueryData._calc_breakpoint(1920) == "xl"

    def test_repr(self):
        data = MediaQueryData(width=800, height=600, dpi_scale=1.5)
        rep = repr(data)
        assert "800" in rep
        assert "600" in rep
        assert "1.5" in rep
        assert "sm" in rep


class TestMediaQuery:
    def test_of_without_window_returns_default(self):
        comp = _MockComponent()
        data = MediaQuery.of(comp)
        assert data.width == 0
        assert data.height == 0

    def test_of_with_window(self):
        window = _MockWindow()
        window.width = 1024
        window.height = 768
        window.focus_manager = True
        window.hwnd = 12345
        window._media_query_data = None

        comp = _MockComponent()
        comp.parent = window
        comp._root_window = window

        data = MediaQuery.of(comp)
        assert data.width == 1024
        assert data.height == 768

    def test_of_uses_existing_data(self):
        window = _MockWindow()
        window.width = 800
        window.height = 600
        window.focus_manager = True
        window.hwnd = 12345
        existing = MediaQueryData(width=1024, height=768)
        window._media_query_data = existing

        comp = _MockComponent()
        comp.parent = window
        comp._root_window = window

        data = MediaQuery.of(comp)
        assert data is existing


class _ResizeProbe(Component):
    def __init__(self):
        super().__init__()
        self.seen = []

    def on_window_resize(self, new_w, new_h, old_w, old_h):
        self.seen.append((new_w, new_h, MediaQuery.of(self).width, MediaQuery.of(self).height))


class TestResizeNotifyOrdering:
    def test_on_window_resize_sees_updated_media_query(self):
        from lyncui.ui import Window

        window = Window(title="media query ordering", width=800, height=600)
        window._media_query_data = MediaQueryData(width=800, height=600)
        probe = _ResizeProbe()
        window.add_child(probe)

        window._notify_resize(800, 600, 1024, 768)

        assert probe.seen == [(1024, 768, 1024, 768)]
        window.unmount()


class TestLayoutBuilder:
    def test_default_state(self):
        lb = LayoutBuilder()
        assert lb._builder is None
        assert lb._built_child is None

    def test_with_builder(self):
        built = []

        def builder(constraints):
            child = _MockComponent(100, 50)
            built.append(constraints)
            return child

        lb = LayoutBuilder(builder=builder)
        constraints = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        lb.layout(constraints)
        assert len(built) == 1
        assert lb._built_child is not None

    def test_get_preferred_size_no_child(self):
        lb = LayoutBuilder()
        w, h = lb.get_preferred_size()
        assert w == 100
        assert h == 50

    def test_get_preferred_size_from_built_child(self):
        built_child = _MockComponent(80, 40)
        lb = LayoutBuilder(builder=lambda c: built_child)
        constraints = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        lb.layout(constraints)
        assert lb.get_preferred_size() == (80, 40)

    def test_rebuild_on_constraints_change(self):
        rebuild_count = [0]

        def builder(constraints):
            rebuild_count[0] += 1
            return _MockComponent(100, 50)

        lb = LayoutBuilder(builder=builder)
        constraints1 = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        lb.layout(constraints1)
        assert rebuild_count[0] == 1

        constraints2 = BoxConstraints(min_width=0, max_width=400, min_height=0, max_height=200)
        lb.layout(constraints2)
        assert rebuild_count[0] == 2

    def test_no_rebuild_on_same_constraints(self):
        rebuild_count = [0]

        def builder(constraints):
            rebuild_count[0] += 1
            return _MockComponent(100, 50)

        lb = LayoutBuilder(builder=builder)
        constraints = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        lb.layout(constraints)
        assert rebuild_count[0] == 1
        lb.layout(constraints)
        assert rebuild_count[0] == 1

    def test_no_builder_returns_zero(self):
        lb = LayoutBuilder()
        constraints = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        w, h = lb.layout(constraints)
        assert w == 0
        assert h == 0
