from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Breadcrumb
from lyncui.ui.display import Text
from lyncui.ui.navigation.breadcrumb import BreadcrumbItem


class TestBreadcrumbItem:
    def test_default(self):
        item = BreadcrumbItem(title="首页")
        assert item.title == "首页"
        assert item.path is None

    def test_with_path(self):
        item = BreadcrumbItem(title="首页", path="/home")
        assert item.path == "/home"


class TestBreadcrumb:
    def test_default(self):
        b = Breadcrumb()
        assert b.separator == "/"

    def test_with_items(self):
        items = [
            BreadcrumbItem(title="首页", path="/home"),
            BreadcrumbItem(title="产品", path="/products"),
            BreadcrumbItem(title="详情"),
        ]
        b = Breadcrumb(items=items)
        assert len(b.items) == 3

    def test_custom_separator(self):
        b = Breadcrumb(separator=">")
        assert b.separator == ">"

    def test_layout(self):
        items = [
            BreadcrumbItem(title="首页", path="/home"),
            BreadcrumbItem(title="详情"),
        ]
        b = Breadcrumb(items=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = b.layout(constraints)
        assert w > 0
        assert h > 0


class TestBreadcrumbRenderLocalCoordinates:
    """局部坐标模型回归：Breadcrumb.paint 必须 translate(offset) 到自身位置"""

    def test_render_translates_offset(self):
        from unittest.mock import MagicMock

        items = [
            BreadcrumbItem(title="首页", path="/home"),
            BreadcrumbItem(title="详情"),
        ]
        b = Breadcrumb(items=items)
        b.offset_x = 30.0
        b.offset_y = 40.0
        b.layout(BoxConstraints(0, 500, 0, 500))

        ctx = MagicMock()
        ctx.measure_text = lambda text, font: (len(str(text)) * 7, 12)
        b.paint(ctx)

        assert any(
            args == (30.0, 40.0) for args, _ in ctx.translate.call_args_list
        ), "Breadcrumb.paint 必须 translate(offset_x, offset_y)"


def _iter_texts(component):
    for child in component.all_children:
        if isinstance(child, Text):
            yield child
        yield from _iter_texts(child)


class TestBreadcrumbThemeSwitch:
    """子 Text 的颜色是构建时快照：切主题后必须重建，不能沿用旧色"""

    def test_colors_follow_theme_after_switch(self):
        items = [BreadcrumbItem(title="首页", path="/home"), BreadcrumbItem(title="详情")]
        b = Breadcrumb(items=items)
        b.mount()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme("dark")
            dark = theme_manager.current_theme
            by_text = {t.text: t for t in _iter_texts(b)}
            # antd：链接 colorTextSecondary、分隔符 colorTextTertiary（F-NAV-22）
            assert by_text["首页"].effective_color == dark.text_secondary
            assert by_text["/"].effective_color == dark.text_tertiary
        finally:
            theme_manager.set_theme(original)
            b.unmount()

    def test_listener_removed_on_unmount(self):
        b = Breadcrumb(items=[BreadcrumbItem(title="首页")])
        b.mount()
        assert b._on_theme_changed in theme_manager._listeners
        b.unmount()
        assert b._on_theme_changed not in theme_manager._listeners
