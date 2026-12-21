import pytest

from tiny_gui.core.events import EventType
from tiny_gui.ui import (
    BoxConstraints,
    Button,
    Column,
    ListView,
    Menu,
    Padding,
    Row,
    SizedBox,
    Window,
)
from tiny_gui.ui._metrics import menu_metrics, resolve_component_tokens, scrollbar_metrics
from tiny_gui.ui.display.icon import Icon
from tiny_gui.ui.enums import MenuMode
from tiny_gui.ui.navigation._menu_items import POPUP_GAP as _POPUP_GAP
from tiny_gui.ui.navigation._menu_items import WINDOW_MARGIN as _WINDOW_MARGIN
from tiny_gui.ui.navigation._menu_panel import _AUTO_CLOSE_DELAY_MS
from tiny_gui.ui.navigation.menu import _OVERFLOW_KEY, MenuItem

from ..display._spy_context import SpyContext

# B2：分割线高度改由 menu metrics 提供（默认 9，与迁移前字面量一致）
DIVIDER_HEIGHT = menu_metrics()["divider_height"]
# antd itemMarginBlock：弹层行上下留白 / 行间距（与 hover 背景左右内缩 hover_inset 同值）
ITEM_MARGIN_Y = menu_metrics()["item_margin_y"]


class TestMenuItem:
    def test_default(self):
        item = MenuItem(key="1", label="菜单项")
        assert item.key == "1"
        assert item.label == "菜单项"
        assert item.children is None
        assert item.disabled is False
        assert item.divided is False

    def test_with_children(self):
        child = MenuItem(key="1-1", label="子菜单")
        parent = MenuItem(key="1", label="父菜单", children=[child])
        assert len(parent.children) == 1

    def test_disabled(self):
        item = MenuItem(key="1", label="禁用", disabled=True)
        assert item.disabled is True


class TestMenu:
    def test_default(self):
        m = Menu()
        assert m.mode == MenuMode.INLINE
        assert m.active_key == ""

    def test_with_items(self):
        items = [
            MenuItem(key="1", label="首页"),
            MenuItem(key="2", label="关于"),
        ]
        m = Menu(items=items)
        assert len(m._items) == 2

    def test_mode_string(self):
        m = Menu(mode="inline")
        assert m.mode == MenuMode.INLINE

    def test_mode_inline(self):
        m = Menu(mode=MenuMode.INLINE)
        assert m.mode == MenuMode.INLINE

    def test_selected_keys(self):
        m = Menu(items=[MenuItem(key="1", label="A")], selected_keys=["1"])
        assert m.selected_keys == ["1"]
        assert m.active_key == "1"

    def test_collapsed(self):
        m = Menu(inline_collapsed=True)
        assert m.inline_collapsed is True

    def test_show_icon_default(self):
        m = Menu()
        assert m.show_icon is True

    def test_show_icon_false(self):
        m = Menu(show_icon=False)
        assert m.show_icon is False

    def test_show_icon_setter(self):
        m = Menu()
        m.show_icon = False
        assert m.show_icon is False
        m.show_icon = True
        assert m.show_icon is True

    def test_layout(self):
        items = [
            MenuItem(key="1", label="首页"),
            MenuItem(key="2", label="关于"),
        ]
        m = Menu(items=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = m.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_children_nested(self):
        m = Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(
                    key="user",
                    label="用户管理",
                    children=[
                        MenuItem(key="user-list", label="用户列表"),
                        MenuItem(key="user-role", label="角色管理"),
                    ],
                ),
                MenuItem(key="settings", label="系统设置"),
            ],
            mode=MenuMode.INLINE,
        )
        assert m.mode == MenuMode.INLINE
        assert len(m._items) == 3
        assert m._items[0].key == "home"
        assert m._items[0].label == "首页"
        assert m._items[0].children is None
        assert m._items[1].key == "user"
        assert m._items[1].label == "用户管理"
        assert m._items[1].children is not None
        assert len(m._items[1].children) == 2
        assert m._items[1].children[0].key == "user-list"
        assert m._items[1].children[1].key == "user-role"
        assert m._items[2].key == "settings"
        assert m._items[2].children is None

    def test_children_flatten_collapsed(self):
        m = Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(
                    key="user",
                    label="用户管理",
                    children=[MenuItem(key="user-list", label="用户列表")],
                ),
            ],
            mode=MenuMode.INLINE,
        )
        visible = m._flatten_visible_items()
        assert len(visible) == 2
        assert visible[0][0].key == "home"
        assert visible[1][0].key == "user"

    def test_children_flatten_expanded(self):
        m = Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(
                    key="user",
                    label="用户管理",
                    children=[MenuItem(key="user-list", label="用户列表")],
                ),
            ],
            mode=MenuMode.INLINE,
        )
        m.open_keys = ["user"]
        visible = m._flatten_visible_items()
        assert len(visible) == 3
        assert visible[0][0].key == "home"
        assert visible[0][1] == 0
        assert visible[1][0].key == "user"
        assert visible[1][1] == 0
        assert visible[2][0].key == "user-list"
        assert visible[2][1] == 1

    def test_data_with_label_key(self):
        m = Menu(
            items=MenuItem.from_list([
                {
                    "label": "计划管理",
                    "key": "plan",
                    "icon": "I",
                    "children": [
                        {"label": "排产明细", "key": "schedule"},
                        {"label": "主件配置", "key": "config"},
                    ],
                },
                {"label": "系统设置", "key": "settings"},
            ]),
            mode=MenuMode.INLINE,
        )
        assert len(m._items) == 2
        assert m._items[0].key == "plan"
        assert m._items[0].label == "计划管理"
        assert m._items[0].icon == "I"
        assert len(m._items[0].children) == 2
        assert m._items[0].children[0].key == "schedule"
        assert m._items[0].children[0].label == "排产明细"
        assert m._items[1].key == "settings"
        assert m._items[1].children is None

    def test_data_with_icon_component_text(self):
        icon = Icon(text="X")
        m = Menu(
            items=MenuItem.from_list([
                {"label": "测试", "key": "test", "icon": icon},
            ]),
            mode=MenuMode.INLINE,
        )
        item = m._items[0]
        assert hasattr(item.icon, "_text")
        assert item.icon._text == "X"

    def test_on_select_callback(self):
        selected_keys = []

        def on_select(info):
            selected_keys.append(info["key"])

        m = Menu(
            items=[MenuItem(key="home", label="首页")],
            mode=MenuMode.INLINE,
            on_select=on_select,
        )
        m._select_key("home")
        assert selected_keys == ["home"]

    def test_on_open_change_callback(self):
        events = []

        def on_open_change(keys):
            events.append((keys,))

        m = Menu(
            items=[
                MenuItem(
                    key="user",
                    label="用户管理",
                    children=[MenuItem(key="user-list", label="用户列表")],
                ),
            ],
            mode=MenuMode.INLINE,
            on_open_change=on_open_change,
        )
        m._toggle_open_key("user")
        assert events == [(["user"],)]

    def test_nested_deep(self):
        m = Menu(
            items=[
                MenuItem(
                    key="a",
                    label="A",
                    children=[
                        MenuItem(
                            key="a1",
                            label="A1",
                            children=[MenuItem(key="a1a", label="A1a")],
                        ),
                    ],
                ),
            ],
            mode=MenuMode.INLINE,
        )
        assert len(m._items) == 1
        assert m._items[0].children[0].children[0].key == "a1a"

        m.open_keys = ["a", "a1"]
        visible = m._flatten_visible_items()
        assert len(visible) == 3
        assert visible[0][1] == 0
        assert visible[1][1] == 1
        assert visible[2][1] == 2


class TestMenuIconComponent:
    """组件形态图标（Icon / Svg 组件实例）：布局到菜单槽位并绘制，颜色跟随项状态。"""

    def _make_window(self, headless_runner, icon, selected_keys):
        from tiny_gui.ui import Window

        menu = Menu(
            items=[MenuItem(key="/", label="首页", icon=icon)],
            mode=MenuMode.INLINE,
            selected_keys=selected_keys,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        assert runner.pump_frame() is not None
        return icon

    def test_active_item_icon_laid_out_and_tinted_primary(self, headless_runner):
        from tiny_gui.theme import theme_manager
        from tiny_gui.ui.display.icons import Home

        icon = self._make_window(headless_runner, Home(size=16), selected_keys=["/"])
        # 图标按菜单槽位内最大正方形布局（槽位高 = font_size_base）
        assert icon.width == icon.height > 0
        # 选中项：图标颜色由菜单状态接管（primary）
        assert icon.color == theme_manager.current_theme.primary

    def test_inactive_item_icon_color_is_text(self, headless_runner):
        from tiny_gui.theme import theme_manager
        from tiny_gui.ui.display.icons import Home

        icon = self._make_window(headless_runner, Home(size=16), selected_keys=[])
        assert icon.color == theme_manager.current_theme.text

    def test_disabled_item_icon_color_is_text_disabled(self, headless_runner):
        from tiny_gui.theme import theme_manager
        from tiny_gui.ui.display.icons import Home

        icon = Home(size=16)
        menu = Menu(
            items=[MenuItem(key="/disabled", label="禁用项", icon=icon, disabled=True)],
            mode=MenuMode.INLINE,
            selected_keys=[],
        )
        from tiny_gui.ui import Window

        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        assert runner.pump_frame() is not None
        assert icon.color == theme_manager.current_theme.text_disabled


class TestMenuDivider:
    """空标签 + divided 的项渲染为单根分割线（antd Menu.Divider 语义）。"""

    @staticmethod
    def _make_menu(**kwargs):
        return Menu(
            items=[
                MenuItem(key="edit", label="编辑"),
                MenuItem(key="divider", label="", divided=True),
                MenuItem(key="delete", label="删除"),
            ],
            **kwargs,
        )

    def test_divider_row_is_thin(self):
        menu = self._make_menu()
        item_h = menu._get_item_height()
        assert menu._get_total_height() == 2 * item_h + DIVIDER_HEIGHT

    def test_labeled_divided_item_keeps_full_row(self):
        menu = Menu(items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B", divided=True)])
        assert menu._get_total_height() == 2 * menu._get_item_height()

    def test_divider_row_not_hittable(self):
        menu = self._make_menu()
        item_h = menu._get_item_height()
        assert menu._find_item_at_y(item_h + DIVIDER_HEIGHT / 2) == (None, None)
        item, depth = menu._find_item_at_y(item_h + DIVIDER_HEIGHT + 1)
        assert item is not None and item.key == "delete" and depth == 0

    def test_divider_renders_single_line(self):
        menu = self._make_menu()
        menu.layout(BoxConstraints(0, 300, 0, 300))
        ctx = SpyContext()
        menu.render(ctx)

        item_h = menu._get_item_height()
        lines = [c["rect"] for c in ctx.calls if c["method"] == "draw_rectangle" and c["rect"].height == 1]
        assert len(lines) == 1
        assert lines[0].x == 8
        assert lines[0].y == item_h + (DIVIDER_HEIGHT - 1) / 2
        assert lines[0].width == menu.width - 16
        # 分割项只画线，不画文字
        assert ctx.texts() == ["编辑", "删除"]

    def test_click_divider_does_not_select(self, headless_runner):
        selected = []
        menu = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        window = Window(title="T", width=300, height=200, child=menu)
        runner = headless_runner(window)
        runner.pump_frame()

        mx, my = menu.get_absolute_position()
        item_h = menu._get_item_height()
        runner.click(int(mx + 20), int(my + item_h + DIVIDER_HEIGHT / 2))

        assert menu.active_key == ""
        assert selected == []

    def test_popup_panel_divider_is_thin(self, headless_runner):
        menu = Menu(
            items=[
                MenuItem(
                    key="products",
                    label="产品",
                    children=[
                        MenuItem(key="p1", label="产品一"),
                        MenuItem(key="divider", label="", divided=True),
                        MenuItem(key="p2", label="产品二"),
                    ],
                ),
            ],
            mode=MenuMode.HORIZONTAL,
        )
        window = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()

        panel = menu._overlay.root_panel
        item_h = menu._get_item_height()
        # 上下留白 + 行间距（n + 1 段）与内容行一起决定面板高度
        assert panel.height == 2 * item_h + DIVIDER_HEIGHT + 4 * ITEM_MARGIN_Y

        ax, ay = panel.get_absolute_position()
        divider_y = panel.row_top(1) + 1
        assert panel.index_at(ax + 1, ay + divider_y) == 1
        assert panel._item_at_local(1, divider_y) == (None, -1)

        # 分割线下方叶子仍可点击选中（行偏移按细线行累计）
        runner.click(
            int(ax + panel.width / 2),
            int(ay + panel.row_top(2) + item_h / 2),
        )
        assert menu.active_key == "p2"


class TestMenuPopupItemInsets:
    """弹层行与面板边框的四边留白一致（回归：首行贴顶 + hover 背景上 1px / 左右 4px）。"""

    def test_row_margins_match_hover_inset(self, headless_runner):
        menu = Menu(
            items=[
                MenuItem(
                    key="products",
                    label="产品",
                    children=[
                        MenuItem(key="p1", label="项目一"),
                        MenuItem(key="p2", label="项目二"),
                    ],
                )
            ],
            mode=MenuMode.HORIZONTAL,
        )
        window = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel

        margin_y = menu_metrics()["item_margin_y"]
        inset_x = menu_metrics()["hover_inset"]
        item_h = panel.item_height
        assert margin_y == inset_x  # antd itemMarginBlock == itemMarginInline
        # 首行到顶边 / 末行到底边的距离 = hover 背景到左右边框的距离
        assert panel.row_top(0) == pytest.approx(margin_y)
        assert panel.content_height - (panel.row_top(1) + item_h) == pytest.approx(margin_y)
        assert panel.height == panel.content_height
        # 相邻行之间同样是这个间距（antd 相邻 margin 合并）
        assert panel.row_top(1) - (panel.row_top(0) + item_h) == pytest.approx(margin_y)

        # hover 首行：背景矩形上 / 左 / 右到面板边框的距离一致
        ax, ay = panel.get_absolute_position()
        runner.move_mouse(
            int(ax + panel.width / 2),
            int(ay + panel.row_top(0) + item_h / 2),
        )
        ctx = runner.pump_frame()
        backgrounds = [
            call["rect"]
            for call in ctx.find_calls("draw_rectangle")
            if call["rect"].x == pytest.approx(inset_x)
            and call["rect"].width == pytest.approx(panel.width - 2 * inset_x)
            and call["rect"].height == pytest.approx(item_h)
        ]
        assert backgrounds, "hover 行背景应左右内缩 hover_inset、高度为整行"
        background = backgrounds[0]
        assert background.y == pytest.approx(margin_y)
        assert background.x == pytest.approx(inset_x)
        assert background.width == pytest.approx(panel.width - 2 * inset_x)
        assert panel.width - (background.x + background.width) == pytest.approx(inset_x)


class TestMenuHorizontal:
    """水平模式：顶级项横排，子菜单以浮层（窗口内容栈）弹出"""

    def _make_menu(self, **kwargs) -> Menu:
        items = [
            MenuItem(key="home", label="首页"),
            MenuItem(
                key="products",
                label="产品",
                children=[
                    MenuItem(key="p-web", label="Web 应用"),
                    MenuItem(
                        key="p-mobile",
                        label="移动端",
                        children=[MenuItem(key="p-ios", label="iOS")],
                    ),
                    MenuItem(key="p-disabled", label="禁用项", disabled=True),
                    MenuItem(key="p-divided", label="分割项", divided=True),
                ],
            ),
            MenuItem(key="about", label="关于"),
        ]
        return Menu(items=items, mode=MenuMode.HORIZONTAL, **kwargs)

    def test_mode_horizontal(self):
        m = Menu(mode="horizontal")
        assert m.mode == MenuMode.HORIZONTAL

    def test_preferred_size(self):
        m = self._make_menu()
        w, h = m.get_preferred_size()
        assert w > 0
        # 水平栏高 = antd horizontalLineHeight（controlHeightLG × 1.15 = 46）
        assert h == m._get_bar_height()
        assert h > m._get_item_height()

    def test_bar_layout_covers_items(self):
        m = self._make_menu()
        layout = m._get_bar_layout()
        assert len(layout) == 3
        # 项依次向右排列，无重叠
        for (_i1, x1, w1), (_i2, x2, _w2) in zip(layout, layout[1:]):
            assert x2 >= x1 + w1
        # 宽度含内边距与 CJK 全角文字估算宽度
        assert layout[0][2] >= 12 * 2 + m._label_width("首页")
        # 含子菜单的项为箭头预留独立空间（不被文字挤压）
        assert layout[1][2] >= 12 * 2 + m._label_width("产品") + 12 + 4

    def test_bar_item_hit(self):
        m = self._make_menu()
        layout = m._get_bar_layout()
        item, x, w = layout[1]
        assert m._bar_item_at_local(x + w / 2) is item
        assert m._bar_item_at_local(-10) is None

    # ==================== 挂载 / 事件驱动（锚定浮层协议） ====================

    @staticmethod
    def _mount(headless_runner, menu, *, width=400, height=300, children=None):
        if children is None:
            window = Window(title="T", width=width, height=height, child=menu)
        else:
            window = Window(title="T", width=width, height=height, children=children)
        runner = headless_runner(window)
        runner.pump_frame()
        return window, runner

    def _open(self, headless_runner, menu, **kwargs):
        window, runner = self._mount(headless_runner, menu, **kwargs)
        menu._open_popup(menu._items[1])
        runner.pump_frame()
        return window, runner

    @staticmethod
    def _row_center(panel, row):
        """面板第 row 行的窗口中心坐标。"""
        ax, ay = panel.get_absolute_position()
        return int(ax + panel.width / 2), int(ay + panel.row_top(row) + panel.item_height / 2)

    def test_open_popup_on_leaf_noop(self):
        m = self._make_menu()
        m._open_popup(m._items[0])
        assert m.popup_open is False

    def test_close_popup(self):
        m = self._make_menu()
        m._open_popup(m._items[1])
        m._close_popup()
        assert m.popup_open is False
        assert m._overlay._panels == []

    def test_close_popup_plays_exit_animation(self, headless_runner):
        """关闭菜单先播退场动画：交互立即失效，动画结束后才从浮层宿主出层。"""
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        px, py = panel.get_absolute_position()

        menu._close_popup()

        assert menu.popup_open is False
        assert panel.is_closing is True
        # 收起动画期间不可交互（命中路由到下层）
        assert window.find_component_at(int(px + 5), int(py + 5)) is not panel

        for _ in range(30):
            # 确定性推进动画帧（pump_frame 的 delta 依赖墙钟，单帧不足以走完 0.1s 退场）
            window.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
            if not window.overlay_host.contains(panel):
                break
        assert window.overlay_host.contains(panel) is False

    def test_select_leaf(self):
        selected = []
        m = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        m._select_leaf("p-web")
        assert m.active_key == "p-web"
        assert selected == ["p-web"]
        assert m.popup_open is False

    def test_ancestor_highlight(self):
        m = self._make_menu()
        m._select_leaf("p-web")
        # 顶级项"产品"应视为激活（子孙被选中）
        assert m._is_ancestor_of_active(m._items[1]) is True

    def test_open_change_callback(self):
        events = []
        m = self._make_menu(on_open_change=events.append)
        m._open_popup(m._items[1])
        m._close_popup()
        assert events == [["products"], []]

    def test_popup_width_respects_show_icon(self):
        m = self._make_menu()
        # 追加长标签项，使宽度超过 120 下限，能体现图标列宽度差异
        m._items[1].children.append(MenuItem(key="p-long", label="超长菜单项标签用于测试宽度估算", icon="X"))
        w_with = m._get_popup_width(m._items[1].children)
        m.show_icon = False
        w_without = m._get_popup_width(m._items[1].children)
        assert w_without < w_with

    def test_root_panel_anchored_below_bar(self, headless_runner):
        """根面板锚定菜单栏顶级项：位置 = 项 x / 菜单栏下方，尺寸由内容决定。"""
        menu = self._make_menu()
        window, _runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel

        mx, my = menu.get_absolute_position()
        px, py = panel.get_absolute_position()
        assert panel.parent_item is menu._items[1]
        assert [it.key for it in panel.items] == ["p-web", "p-mobile", "p-disabled", "p-divided"]
        assert px == mx + menu._get_popup_anchor_offset(menu._items[1])
        assert py == my + menu.height + _POPUP_GAP
        assert panel.width == menu._get_popup_width(menu._items[1].children)
        assert panel.height == panel.content_height
        assert panel.height == 4 * menu._get_item_height() + 5 * ITEM_MARGIN_Y
        assert panel.width < window.width

    def test_root_panel_is_not_fullscreen_hit_area(self, headless_runner):
        """面板只占自身矩形：层贴合窗口，但窗口空白区不属于浮层命中范围。"""
        menu = self._make_menu()
        window, _runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        layer = window.overlay_host.layer_for(panel)

        assert layer is not None
        assert (layer.width, layer.height) == (window.width, window.height)
        assert panel.hit_test(399, 299) is False
        assert window.find_component_at(399, 299) is window
        entry = window.overlay_host._get_entry(panel)
        assert entry is not None and entry.barrier is False

    def test_resize_reclamps_panel_inside_window(self, headless_runner):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        assert panel.height == panel.content_height
        assert panel.height == 4 * menu._get_item_height() + 5 * ITEM_MARGIN_Y

        runner.resize(400, 120)
        runner.pump_frame()

        px, py = panel.get_absolute_position()
        _mx, my = menu.get_absolute_position()
        # 高度上限 = 菜单栏下方可用空间（不盖住菜单栏），内容溢出改为面板内滚动
        assert panel.height == 120 - (my + menu.height) - _POPUP_GAP - _WINDOW_MARGIN
        assert panel.can_scroll() is True
        assert py == my + menu.height + _POPUP_GAP
        assert py + panel.height <= 120 - _WINDOW_MARGIN
        assert px + panel.width <= 400 - _WINDOW_MARGIN

    def test_flip_above_when_no_space_below(self, headless_runner):
        menu = self._make_menu()
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Column(children=[SizedBox(height=200), menu])],
        )
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[1])
        runner.pump_frame()

        panel = menu._overlay.root_panel
        _mx, my = menu.get_absolute_position()
        _px, py = panel.get_absolute_position()
        # 下方空间不足 → 翻转到菜单栏上方（offset 正值表示远离锚点）
        assert py + panel.height == my - _POPUP_GAP
        assert py >= _WINDOW_MARGIN

    def test_subpanel_anchored_to_hovered_row(self, headless_runner):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        root_panel = menu._overlay.root_panel
        rx, ry = root_panel.get_absolute_position()

        runner.move_mouse(*self._row_center(root_panel, 1))
        runner.pump_frame()

        panels = menu._overlay._panels
        assert len(panels) == 2
        sub = panels[1]
        assert sub.parent_item.key == "p-mobile"
        sx, sy = sub.get_absolute_position()
        assert sx == rx + root_panel.width + _POPUP_GAP
        assert sy == ry + root_panel.row_top(1)

        # hover 回无子菜单的行 → 收起更深层
        runner.move_mouse(*self._row_center(root_panel, 0))
        runner.pump_frame()
        assert len(menu._overlay._panels) == 1

    def test_subpanel_flips_left_near_right_edge(self, headless_runner):
        menu = self._make_menu()
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Padding(padding=(200, 0, 0, 0), child=menu)],
        )
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[1])
        runner.pump_frame()

        root_panel = menu._overlay.root_panel
        rx, ry = root_panel.get_absolute_position()
        # 右侧空间不足（面板右缘贴近窗口右边），级联面板翻转到左侧
        assert rx + root_panel.width + _POPUP_GAP + 120 > window.width

        runner.move_mouse(*self._row_center(root_panel, 1))
        runner.pump_frame()

        sub = menu._overlay._panels[1]
        sx, sy = sub.get_absolute_position()
        assert sx == rx - sub.width - _POPUP_GAP
        assert sy == ry + root_panel.row_top(1)
        assert sx >= _WINDOW_MARGIN

    def test_panel_index_at(self, headless_runner):
        menu = self._make_menu()
        _window, _runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        assert panel.index_at(ax + 1, ay + panel.row_top(1) + 1) == 1
        assert panel.index_at(ax + 1, ay - 5) == -1

    def test_panel_click_selects_leaf(self, headless_runner):
        selected = []
        menu = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        _window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel

        runner.click(*self._row_center(panel, 0))

        assert menu.active_key == "p-web"
        assert selected == ["p-web"]
        assert menu.popup_open is False
        assert menu._overlay._panels == []

    def test_subpanel_click_selects_leaf(self, headless_runner):
        selected = []
        menu = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        _window, runner = self._open(headless_runner, menu)
        root_panel = menu._overlay.root_panel

        runner.move_mouse(*self._row_center(root_panel, 1))
        runner.pump_frame()
        sub = menu._overlay._panels[1]
        runner.click(*self._row_center(sub, 0))

        assert menu.active_key == "p-ios"
        assert selected == ["p-ios"]
        assert menu.popup_open is False

    def test_outside_click_closes_and_passes_to_underlying(self, headless_runner):
        clicks = []
        button = Button(text="B", on_click=lambda e=None: clicks.append(1))
        menu = self._make_menu()
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Row(children=[menu, SizedBox(width=100), button])],
        )
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[1])
        runner.pump_frame()
        assert menu.popup_open is True

        bx, by = button.get_absolute_position()
        runner.click(int(bx + button.width / 2), int(by + button.height / 2))

        # 默认放行（Flutter consumeOutsideTap=false）：同一击关闭面板并触发下层按钮
        assert menu.popup_open is False
        assert clicks == [1]

    def test_bar_leaf_click_while_popup_open(self, headless_runner):
        selected = []
        menu = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        _window, runner = self._open(headless_runner, menu)
        _item, bx, bw = menu._get_bar_layout()[0]

        runner.click(int(bx + bw / 2), int(menu.height / 2))

        assert menu.active_key == "home"
        assert selected == ["home"]
        assert menu.popup_open is False

    def test_hover_bar_parent_opens_popup(self, headless_runner):
        menu = self._make_menu()
        window, runner = self._mount(headless_runner, menu)
        _item, bx, bw = menu._get_bar_layout()[1]

        runner.move_mouse(int(bx + bw / 2), int(menu.height / 2))
        runner.pump_frame()

        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item.key == "products"

    def test_hover_bar_leaf_closes_popup(self, headless_runner):
        menu = self._make_menu()
        _window, runner = self._open(headless_runner, menu)
        _item, bx, bw = menu._get_bar_layout()[0]

        runner.move_mouse(int(bx + bw / 2), int(menu.height / 2))

        assert menu.popup_open is False

    def test_hover_other_parent_switches_panel(self, headless_runner):
        events = []
        items = [
            MenuItem(key="home", label="首页"),
            MenuItem(key="products", label="产品", children=[MenuItem(key="p-web", label="Web")]),
            MenuItem(key="services", label="服务", children=[MenuItem(key="s-api", label="API")]),
        ]
        menu = Menu(
            items=items,
            mode=MenuMode.HORIZONTAL,
            on_open_change=events.append,
        )
        _window, runner = self._open(headless_runner, menu)
        assert events == [["products"]]

        _item, bx, bw = menu._get_bar_layout()[2]
        runner.move_mouse(int(bx + bw / 2), int(menu.height / 2))
        runner.pump_frame()

        assert menu._overlay.root_panel.parent_item.key == "services"
        assert events == [
            ["products"],
            [],
            ["services"],
        ]

    def test_wheel_closes_popup_from_content(self, headless_runner):
        """弹出期间滚轮在任意组件上（含下层内容）都收起面板。"""
        button = Button(text="B")
        menu = self._make_menu()
        window = Window(
            title="T",
            width=400,
            height=300,
            children=[Row(children=[menu, SizedBox(width=100), button])],
        )
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[1])
        runner.pump_frame()

        bx, by = button.get_absolute_position()
        runner.move_mouse(int(bx + button.width / 2), int(by + button.height / 2))
        runner.dispatch_mouse(
            EventType.MOUSE_WHEEL,
            int(bx + button.width / 2),
            int(by + button.height / 2),
            wheel_delta=-120,
        )

        assert menu.popup_open is False

    def test_mouse_leave_window_closes_popup(self, headless_runner):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        runner.move_mouse(*self._row_center(panel, 0))

        window.handle_mouse_leave()

        assert menu.popup_open is False

    def test_auto_close_timer_fires_after_leaving_panels(self, headless_runner, monkeypatch):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        runner.move_mouse(*self._row_center(panel, 0))

        scheduled = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            scheduled["callback"] = callback
            scheduled["interval"] = interval_ms
            return 999

        monkeypatch.setattr(window.timer_manager, "set_timer", fake_set_timer)
        # 移到面板与菜单栏之外的空白区域 → 调度延迟关闭
        runner.move_mouse(350, 250)

        assert menu.popup_open is True
        assert scheduled["interval"] == _AUTO_CLOSE_DELAY_MS
        assert menu._overlay._auto_close_timer_id == 999

        scheduled["callback"]()
        assert menu.popup_open is False
        assert menu._overlay._panels == []

    def test_auto_close_cancelled_when_reentering_panel(self, headless_runner, monkeypatch):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        runner.move_mouse(*self._row_center(panel, 0))

        monkeypatch.setattr(
            window.timer_manager,
            "set_timer",
            lambda callback, interval_ms, priority=None: 999,
        )
        runner.move_mouse(350, 250)
        assert menu._overlay._auto_close_timer_id == 999

        runner.move_mouse(*self._row_center(panel, 0))

        assert menu._overlay._auto_close_timer_id is None
        assert menu.popup_open is True

    def test_panel_hover_ignores_bubbled_move_from_panel(self, headless_runner):
        """面板 MOUSE_MOVE 冒泡回 Menu 不应被当作菜单栏悬停（同 x 落在其他顶级项）。"""
        menu = self._make_menu()
        _window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel
        px, py = panel.get_absolute_position()
        # 面板右缘的窗口 x 落在菜单栏"关于"区间内：面板内移动不应关闭/切换根面板
        runner.move_mouse(int(px + panel.width - 2), int(py + 0.5 * panel.item_height))
        runner.pump_frame()

        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item.key == "products"
        assert menu._overlay._auto_close_timer_id is None

    def test_subpanel_hover_keeps_popup_open_across_gap(self, headless_runner, monkeypatch):
        """穿过父/子面板间隙进入级联面板后，自动关闭计时器应被取消。"""
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        monkeypatch.setattr(
            window.timer_manager,
            "set_timer",
            lambda callback, interval_ms, priority=None: 999,
        )
        monkeypatch.setattr(window.timer_manager, "kill_timer", lambda timer_id: None)

        root_panel = menu._overlay.root_panel
        runner.move_mouse(*self._row_center(root_panel, 1))
        runner.pump_frame()
        sub = menu._overlay._panels[1]

        rx, ry = root_panel.get_absolute_position()
        runner.move_mouse(int(rx + root_panel.width + 1), int(ry + 1.5 * root_panel.item_height))
        runner.pump_frame()
        assert menu._overlay._auto_close_timer_id == 999

        runner.move_mouse(*self._row_center(sub, 0))
        runner.pump_frame()

        assert menu._overlay._auto_close_timer_id is None
        assert menu.popup_open is True
        assert len(menu._overlay._panels) == 2

    def test_panel_scroll_follows_anchor(self, headless_runner):
        menu = self._make_menu()
        list_view = ListView(children=[SizedBox(height=100), menu, SizedBox(height=800)])
        window = Window(title="T", width=400, height=400, children=[list_view])
        runner = headless_runner(window)
        runner.pump_frame()
        menu._open_popup(menu._items[1])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        _px, before_y = panel.get_absolute_position()

        list_view.scroll_offset = 50
        list_view.request_layout()
        runner.pump_frame()

        _mx, my = menu.get_absolute_position()
        _px, after_y = panel.get_absolute_position()
        assert my == 100 - 50
        assert after_y == before_y - 50
        assert after_y == my + menu.height + _POPUP_GAP

    def test_unmount_disposes_panels(self, headless_runner):
        menu = self._make_menu()
        window, runner = self._open(headless_runner, menu)
        controller = menu._overlay
        assert len(controller._panels) == 1

        window.remove_child(menu)

        assert controller._panels == []
        assert window.overlay_host._entries == []

    # ==================== 键盘导航 ====================

    def test_keyboard_moves_and_skips_disabled(self, headless_runner):
        menu = self._make_menu()
        _window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel

        runner.press_key(40)  # ArrowDown -> p-web
        assert panel.hovered_index == 0
        runner.press_key(40)  # p-mobile
        assert panel.hovered_index == 1
        runner.press_key(40)  # 跳过 disabled，落到 p-divided（带分割线的普通项）
        assert panel.hovered_index == 3
        runner.press_key(40)  # 回绕到 p-web
        assert panel.hovered_index == 0
        runner.press_key(38)  # ArrowUp -> 回绕到 p-divided
        assert panel.hovered_index == 3

    def test_keyboard_submenu_and_select(self, headless_runner):
        selected = []
        menu = self._make_menu(on_select=lambda info: selected.append(info["key"]))
        _window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel

        runner.press_key(40)
        runner.press_key(40)
        assert panel.hovered_index == 1
        runner.press_key(39)  # ArrowRight -> 展开 p-mobile 子菜单
        sub = menu._overlay.deepest_panel
        assert sub is not panel
        assert sub.hovered_index == 0
        assert len(menu._overlay.panels) == 2

        runner.press_key(13)  # Enter -> 选中子项 p-ios
        assert selected == ["p-ios"]
        assert menu.popup_open is False
        assert menu._overlay.panels == ()

    def test_keyboard_escape_and_close_deepest(self, headless_runner):
        menu = self._make_menu()
        _window, runner = self._open(headless_runner, menu)
        panel = menu._overlay.root_panel

        runner.press_key(40)
        runner.press_key(40)
        runner.press_key(13)  # Enter -> 展开父项子菜单
        assert len(menu._overlay.panels) == 2

        runner.press_key(37)  # ArrowLeft -> 收起子菜单，保留根面板
        assert len(menu._overlay.panels) == 1
        assert menu._overlay.deepest_panel is panel

        runner.press_key(27)  # Escape -> 关闭全部
        assert menu.popup_open is False
        assert menu._overlay.panels == ()


class TestMenuLongPopupList:
    """弹层内容超过窗口高度：面板内部滚动（antd max-height + overflow-y 语义）。"""

    N = 20

    def _make(self, headless_runner, *, window=(400, 300), n=None):
        n = n or self.N
        children = [MenuItem(key=f"item{i}", label=f"子项{i}") for i in range(n)]
        menu = Menu(
            items=[MenuItem(key="products", label="产品", children=children)],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=window[0], height=window[1], child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        return menu, win, runner, menu._overlay.root_panel

    def test_panel_capped_below_bar_and_scrollable(self, headless_runner):
        menu, win, _runner, panel = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        _mx, my = menu.get_absolute_position()
        _px, py = panel.get_absolute_position()

        assert panel.height == win.height - (my + menu.height) - _POPUP_GAP - _WINDOW_MARGIN
        assert panel.height < self.N * item_h
        assert py == my + menu.height + _POPUP_GAP
        assert py + panel.height <= win.height - _WINDOW_MARGIN
        assert panel.can_scroll() is True
        assert panel.content_height == self.N * item_h + (self.N + 1) * ITEM_MARGIN_Y

    def test_rows_beyond_fold_unhittable_without_scroll(self, headless_runner):
        menu, _win, _runner, panel = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        ax, ay = panel.get_absolute_position()
        visible_rows = int(panel.height // item_h)
        assert panel.index_at(ax + 4, ay + visible_rows * item_h - 2) == visible_rows - 1
        assert panel.index_at(ax + 4, ay + panel.height + 2) == -1

    def test_wheel_scrolls_panel_and_keeps_popup_open(self, headless_runner):
        menu, _win, runner, panel = self._make(headless_runner)
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))
        runner.dispatch_mouse(
            EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
        )
        runner.pump_frame()

        assert panel.scroll_offset == 40
        assert menu.popup_open is True

    def test_last_item_reachable_after_scroll(self, headless_runner):
        menu, _win, runner, panel = self._make(headless_runner)
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))
        for _ in range(40):
            runner.dispatch_mouse(
                EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
            )
        runner.pump_frame()
        assert panel.scroll_offset == panel.max_scroll

        item_h = menu_metrics()["item_height"]
        last_y = int(py + panel.height - item_h / 2)
        runner.click(int(px + 20), last_y)

        assert menu.active_key == f"item{self.N - 1}"
        assert menu.popup_open is False

    def test_keyboard_reveals_offscreen_row(self, headless_runner):
        menu, _win, runner, panel = self._make(headless_runner)
        for _ in range(12):
            runner.press_key(40)  # ArrowDown
        runner.pump_frame()

        assert panel.hovered_index == 11
        assert panel.scroll_offset > 0
        row_top = panel.row_top(panel.hovered_index) - panel.scroll_offset
        assert 0 <= row_top < panel.height

    def test_panel_scrollbar_indicator_drawn(self, headless_runner):
        _menu, _win, runner, panel = self._make(headless_runner)
        ctx = runner.pump_frame()
        scrollbar = panel.scrollbar
        thumbs = [
            c
            for c in ctx.calls
            if c["method"] == "draw_rectangle"
            and abs(c["rect"].width - scrollbar.fixed_size) < 0.01
            and abs(c.get("radius", 0) - scrollbar.radius) < 0.01
            and c.get("fill") == scrollbar._get_thumb_color()
        ]
        assert thumbs, "内容溢出时由真实 Scrollbar 子组件绘制滑块"
        assert scrollbar.fixed_size == scrollbar_metrics()["size"] == 8
        assert scrollbar.radius == 4
        assert scrollbar._get_thumb_color() == resolve_component_tokens("Scrollbar")["thumb"]
        thumb_y = scrollbar.offset_y + thumbs[0]["rect"].y
        assert 0 <= thumb_y < panel.height
        assert panel.scrollbar.parent is panel
        assert panel.scrollbar in panel.children

    def test_long_panel_uses_elevated_surface_with_shadow(self, headless_runner):
        """弹层改用次级软阴影 + bg_elevated + 表面圆角表达层级（不再用 1px 描边）。"""
        from tiny_gui.theme import theme_manager

        menu, _win, runner, panel = self._make(headless_runner)
        ctx = runner.pump_frame()
        theme = theme_manager.current_theme

        # 次级阴影成组：多层圆角矩形向外扩张（x/y 为负、尺寸大于面板矩形）
        shadow_layers = [
            c
            for c in ctx.calls
            if c["method"] == "draw_rectangle"
            and c.get("fill") is not None
            and c["rect"].x < 0
            and c["rect"].y < 0
            and c["rect"].width > panel.width
            and c["rect"].height > panel.height
            and c["radius"] > theme.border_radius_lg
        ]
        assert shadow_layers, "浮层应绘制次级软阴影（多层外扩圆角矩形）"

        surfaces = [
            c
            for c in ctx.calls
            if c["method"] == "draw_rectangle"
            and c["rect"].width == panel.width
            and c["rect"].height == panel.height
        ]
        assert surfaces
        surface = surfaces[0]
        assert surface["fill"] == theme.bg_elevated
        assert surface["border"] is None
        assert surface["border_width"] == 0
        assert surface["radius"] == theme.border_radius_lg


class TestMenuSubmenuAlignment:
    """级联子面板垂直对齐（antd rightTop / rightBottom）：长列表贴住触发项。"""

    def test_long_submenu_bottom_aligned_to_row(self, headless_runner):
        children = [MenuItem(key=f"c{i}", label=f"子项{i}") for i in range(20)]
        root_children = [MenuItem(key=f"r{i}", label=f"行{i}") for i in range(8)]
        root_children[5] = MenuItem(key="deep", label="深层", children=children)
        menu = Menu(
            items=[MenuItem(key="products", label="产品", children=root_children)],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=500, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()

        root = menu._overlay.root_panel
        item_h = menu_metrics()["item_height"]
        ax, ay = root.get_absolute_position()
        row_y = root.row_top(5)
        runner.move_mouse(int(ax + root.width / 2), int(ay + row_y + item_h / 2))
        runner.pump_frame()

        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not root
        _sx, sy = sub.get_absolute_position()
        row_bottom = ay + row_y + item_h
        assert sy + sub.height == row_bottom
        assert sub.can_scroll() is True
        assert sy >= _WINDOW_MARGIN

    def test_subpanel_follows_parent_panel_scroll(self, headless_runner):
        children = [
            MenuItem(
                key=f"c{i}",
                label=f"子项{i}",
                children=[MenuItem(key=f"c{i}-1", label="子级")] if i == 15 else None,
            )
            for i in range(20)
        ]
        menu = Menu(
            items=[MenuItem(key="products", label="产品", children=children)],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel

        panel.scroll_by(panel.max_scroll)
        panel.request_repaint()
        runner.pump_frame()

        item_h = menu_metrics()["item_height"]
        ax, ay = panel.get_absolute_position()
        local_y = panel.row_top(15) - panel.scroll_offset + item_h / 2
        runner.move_mouse(int(ax + panel.width / 2), int(ay + local_y))
        runner.pump_frame()

        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not panel
        _sx, sy = sub.get_absolute_position()
        row_abs_top = ay + panel.row_top(15) - panel.scroll_offset
        assert sy == row_abs_top


class TestMenuLabelEllipsis:
    """长标签省略号（antd text-overflow: ellipsis）与快捷键列不重叠。"""

    def test_popup_long_label_ellipsized_and_no_shortcut_overlap(self, headless_runner):
        long_label = "超长菜单项标签" * 10
        menu = Menu(
            items=[
                MenuItem(
                    key="products",
                    label="产品",
                    children=[
                        MenuItem(key="c1", label=long_label, shortcut="Ctrl+K"),
                    ],
                )
            ],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=300, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        ctx = runner.pump_frame()

        panel = menu._overlay.root_panel
        label_calls = [
            c for c in ctx.calls if c["method"] == "draw_text" and c["text"].endswith("…")
        ]
        assert label_calls, "长标签应省略"
        label_rect = label_calls[0]["rect"]
        assert label_rect.x >= 0
        assert label_rect.x + label_rect.width <= panel.width

        shortcut_calls = [
            c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "Ctrl+K"
        ]
        assert shortcut_calls
        shortcut_rect = shortcut_calls[0]["rect"]
        assert label_rect.x + label_rect.width <= shortcut_rect.x

    def test_inline_long_label_ellipsized(self, headless_runner):
        long_label = "超长标签" * 20
        menu = Menu(
            items=[MenuItem(key="a", label="A"), MenuItem(key="long", label=long_label)],
            mode=MenuMode.INLINE,
        )
        win = Window(title="T", width=200, height=300, child=menu)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        texts = [c["text"] for c in ctx.calls if c["method"] == "draw_text"]
        assert any(text.endswith("…") for text in texts)
        for c in ctx.calls:
            if c["method"] == "draw_text" and c["text"].endswith("…"):
                assert c["rect"].x + c["rect"].width <= menu.width

    def test_popup_width_capped_and_long_label_ellipsized(self, headless_runner):
        """弹层宽度上限 popup_max_width：宽窗口下超长标签也应省略（不再无限加宽）。"""
        long_label = "这是一个非常非常长的菜单项标签，用于演示省略号截断效果"
        menu = Menu(
            items=[
                MenuItem(
                    key="p",
                    label="父项",
                    children=[MenuItem(key="c", label=long_label, icon="X")],
                )
            ],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=800, height=400, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        ctx = runner.pump_frame()

        panel = menu._overlay.root_panel
        assert panel.width == menu_metrics()["popup_max_width"]
        labels = [
            c for c in ctx.calls if c["method"] == "draw_text" and c["text"].endswith("…")
        ]
        assert labels, "超过弹层宽度上限的长标签应省略"
        assert labels[0]["rect"].x + labels[0]["rect"].width <= panel.width

    def test_full_width_punctuation_counted_as_full_width(self):
        """全角标点（，。！等）按整字号计宽，避免弹层宽度不足导致末尾被裁。"""
        from tiny_gui.ui.navigation._menu_items import menu_text_width

        font = 14.0
        assert menu_text_width("，", font) == font
        assert menu_text_width("菜单，项", font) == 4 * font
        # 旧估算（仅 CJK 统一表意文字按全角）会低估到 3*font + 0.6*font
        assert menu_text_width("菜单，项", font) > 3 * font + font * 0.6


class TestMenuBarOverflow:
    """水平菜单栏溢出折叠（antd overflowedIndicator：放不下的项收进"…"子菜单）。"""

    def _make(self, headless_runner, *, width=300, n=8):
        items = [MenuItem(key=str(i), label=f"菜单项{i}") for i in range(n)]
        menu = Menu(items=items, mode=MenuMode.HORIZONTAL)
        win = Window(title="T", width=width, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    def test_narrow_bar_collapses_items_into_overflow(self, headless_runner):
        menu, _win, _runner = self._make(headless_runner)
        layout = menu._bar_layout_current()

        assert menu._overflow_item is not None
        assert len(layout) < 8
        assert layout[-1][0] is menu._overflow_item
        assert layout[-1][0].key == _OVERFLOW_KEY
        assert all(0 <= x and x + w <= menu.width + 0.01 for _it, x, w in layout)
        visible_keys = [it.key for it, _x, _w in layout[:-1]]
        overflow_keys = [it.key for it in menu._overflow_item.children]
        assert visible_keys + overflow_keys == [str(i) for i in range(8)]

    def test_overflow_submenu_opens_and_selects(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        _it, x, w = menu._bar_layout_current()[-1]
        runner.click(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()

        assert menu.popup_open is True
        panel = menu._overlay.root_panel
        assert [it.key for it in panel.items] == [it.key for it in menu._overflow_item.children]
        # 内部溢出 key 不暴露给 open_keys / on_open_change
        assert menu.open_keys == []

        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        # 溢出起始索引随 item_pad_x / bar 宽度变化，取面板首项而不是硬编码 key
        first_key = menu._overflow_item.children[0].key  # type: ignore[union-attr]
        runner.click(int(ax + 20), int(ay + item_h / 2))
        assert menu.active_key == first_key
        assert menu.popup_open is False

    def test_wide_bar_keeps_all_items(self, headless_runner):
        menu, _win, _runner = self._make(headless_runner, width=800, n=3)
        layout = menu._bar_layout_current()
        assert [it.key for it, _x, _w in layout] == ["0", "1", "2"]
        assert menu._overflow_item is None

    def test_narrow_bar_hover_overflow_opens(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        _it, x, w = menu._bar_layout_current()[-1]
        runner.move_mouse(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()
        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item is menu._overflow_item


class TestMenuCollapsedPopup:
    """inline_collapsed：子菜单改为右侧浮层（antd vertical 语义），不再内联展开。"""

    def _make(self, headless_runner, *, window=(300, 300), children=None):
        children = children or [
            MenuItem(key="u1", label="用户列表"),
            MenuItem(key="u2", label="角色管理"),
        ]
        menu = Menu(
            items=[
                MenuItem(key="home", label="首页", icon="H"),
                MenuItem(key="user", label="用户管理", icon="U", children=children),
            ],
            mode=MenuMode.INLINE,
            inline_collapsed=True,
        )
        win = Window(title="T", width=window[0], height=window[1], child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    @staticmethod
    def _row_center(menu) -> tuple:
        mx, my = menu.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        return int(mx + menu.width / 2), int(my + 1.5 * item_h)

    def test_hover_opens_popup_instead_of_inline_expand(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        assert menu.height == 2 * item_h

        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()

        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item.key == "user"
        assert menu.open_keys == ["user"]
        # 不再内联展开
        assert [(it.key, depth) for it, depth in menu._flatten_visible_items()] == [
            ("home", 0),
            ("user", 0),
        ]
        assert menu.height == 2 * item_h
        _px, py = menu._overlay.root_panel.get_absolute_position()
        _mx, my = menu.get_absolute_position()
        assert py == my + item_h

    def test_click_toggles_popup(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        x, y = self._row_center(menu)

        runner.click(x, y)
        runner.pump_frame()
        assert menu.popup_open is True

        runner.click(x, y)
        runner.pump_frame()
        assert menu.popup_open is False
        assert menu.open_keys == []

    def test_select_child_from_popup(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()

        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        runner.click(int(ax + 20), int(ay + 1.5 * item_h))

        assert menu.active_key == "u2"
        assert menu.popup_open is False

    def test_collapsed_long_children_scroll(self, headless_runner):
        children = [MenuItem(key=f"c{i}", label=f"子项{i}") for i in range(20)]
        menu, win, runner = self._make(headless_runner, window=(300, 300), children=children)

        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()
        panel = menu._overlay.root_panel
        assert panel.can_scroll() is True
        assert panel.height <= win.height - 2 * _WINDOW_MARGIN

        px, py = panel.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
        )
        runner.pump_frame()
        assert panel.scroll_offset == 40
        assert menu.popup_open is True


class TestMenuItemDanger:
    """danger 字段（显式字段 + 旧 extra 兼容）与三处渲染路径。"""

    def test_explicit_danger_field(self):
        item = MenuItem(key="delete", label="删除", danger=True)
        assert item.danger is True
        assert MenuItem(key="copy", label="复制").danger is False

    def test_from_dict_and_command(self):
        from tiny_gui.ui.command import Command

        item = MenuItem.from_dict({"key": "d", "label": "删除", "danger": True})
        assert item.danger is True
        assert "danger" not in item.extra

        cmd = Command(key="d", label="删除", execute=lambda: None, danger=True)
        assert MenuItem.from_command(cmd).danger is True

    def test_legacy_extra_danger_still_renders(self, headless_runner):
        from tiny_gui.theme import theme_manager

        items = [
            MenuItem(key="a", label="普通"),
            MenuItem(key="d", label="危险", **{"danger": True}),
        ]
        menu = Menu(items=items, mode=MenuMode.INLINE)
        win = Window(title="T", width=200, height=200, child=menu)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        colors = {
            c["text"]: c["color"]
            for c in ctx.calls
            if c["method"] == "draw_text" and c["text"] in ("普通", "危险")
        }
        assert colors["危险"] == theme_manager.current_theme.error

    def test_popup_panel_danger_color(self, headless_runner):
        from tiny_gui.theme import theme_manager

        menu = Menu(
            items=[
                MenuItem(
                    key="products",
                    label="产品",
                    children=[MenuItem(key="delete", label="删除", danger=True)],
                )
            ],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        ctx = runner.pump_frame()
        labels = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "删除"]
        assert labels and labels[0]["color"] == theme_manager.current_theme.error

    def test_horizontal_bar_danger_color(self, headless_runner):
        from tiny_gui.theme import theme_manager

        menu = Menu(
            items=[MenuItem(key="d", label="删除", danger=True)],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        labels = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "删除"]
        assert labels and labels[0]["color"] == theme_manager.current_theme.error


class TestMenuDisabled:
    """Menu 级 disabled：交互全禁用 + 禁用配色；打开中禁用会收起面板。"""

    def test_click_and_hover_are_ignored(self, headless_runner):
        selected = []
        menu = Menu(
            items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")],
            mode=MenuMode.INLINE,
            on_select=selected.append,
        )
        win = Window(title="T", width=300, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu.disabled = True
        mx, my = menu.get_absolute_position()
        item_h = menu_metrics()["item_height"]

        runner.move_mouse(int(mx + 10), int(my + item_h / 2))
        runner.click(int(mx + 10), int(my + item_h / 2))
        runner.pump_frame()

        assert menu.active_key == ""
        assert selected == []
        assert menu._hovered_key is None

    def test_horizontal_hover_does_not_open_popup(self, headless_runner):
        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu.disabled = True
        _it, x, w = menu._bar_layout_current()[0]

        runner.move_mouse(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()

        assert menu.popup_open is False

    def test_disabling_open_menu_closes_popup(self, headless_runner):
        events = []
        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.HORIZONTAL,
            on_open_change=events.append,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        assert menu.popup_open is True

        menu.disabled = True
        runner.pump_frame()

        assert menu.popup_open is False
        assert menu.open_keys == []
        assert events == [["p"], []]

    def test_render_uses_disabled_color(self, headless_runner):
        from tiny_gui.theme import theme_manager

        menu = Menu(items=[MenuItem(key="a", label="A")], mode=MenuMode.INLINE)
        win = Window(title="T", width=200, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu.disabled = True
        ctx = runner.pump_frame()

        labels = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "A"]
        assert labels and labels[0]["color"] == theme_manager.current_theme.text_disabled


class TestMenuOpenKeysHierarchy:
    """open_keys / on_open_change 覆盖整棵已展开子菜单链（antd openKeys 语义）。"""

    def _make(self, headless_runner):
        events = []
        menu = Menu(
            items=[
                MenuItem(
                    key="products",
                    label="产品",
                    children=[
                        MenuItem(key="web", label="Web"),
                        MenuItem(
                            key="mobile",
                            label="移动端",
                            children=[MenuItem(key="ios", label="iOS")],
                        ),
                    ],
                )
            ],
            mode=MenuMode.HORIZONTAL,
            on_open_change=events.append,
        )
        win = Window(title="T", width=400, height=400, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, runner, events

    def test_nested_submenu_keys_are_tracked(self, headless_runner):
        menu, runner, events = self._make(headless_runner)
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        assert menu.open_keys == ["products"]

        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        runner.move_mouse(int(ax + panel.width / 2), int(ay + 1.5 * item_h))
        runner.pump_frame()

        assert menu.open_keys == ["products", "mobile"]
        assert events[-1] == ["products", "mobile"]

    def test_closing_nested_submenu_removes_key(self, headless_runner):
        menu, runner, _events = self._make(headless_runner)
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]

        runner.move_mouse(int(ax + panel.width / 2), int(ay + 1.5 * item_h))
        runner.pump_frame()
        assert "mobile" in menu.open_keys

        runner.move_mouse(int(ax + panel.width / 2), int(ay + 0.5 * item_h))
        runner.pump_frame()
        assert menu.open_keys == ["products"]

        menu._close_popup()
        assert menu.open_keys == []

    def test_switching_root_clears_previous_keys(self, headless_runner):
        events = []
        menu = Menu(
            items=[
                MenuItem(
                    key="p1",
                    label="P1",
                    children=[
                        MenuItem(
                            key="p1a",
                            label="P1A",
                            children=[MenuItem(key="leaf", label="Leaf")],
                        )
                    ],
                ),
                MenuItem(key="p2", label="P2", children=[MenuItem(key="p2a", label="P2A")]),
            ],
            mode=MenuMode.HORIZONTAL,
            on_open_change=events.append,
        )
        win = Window(title="T", width=400, height=400, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()

        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        runner.move_mouse(int(ax + panel.width / 2), int(ay + item_h / 2))
        runner.pump_frame()
        assert menu.open_keys == ["p1", "p1a"]

        menu._open_popup(menu._items[1])
        runner.pump_frame()
        assert menu.open_keys == ["p2"]


class TestMenuKeyboardScope:
    """键盘导航只在菜单作用域内响应（焦点在输入框时不劫持方向键）。"""

    def test_focused_input_keeps_arrow_keys(self, headless_runner):
        from tiny_gui.ui import Input

        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.HORIZONTAL,
        )
        field = Input(placeholder="编辑")
        win = Window(title="T", width=400, height=300, children=[Row(children=[menu, field])])
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        win.focus_manager.request_focus(field)

        panel = menu._overlay.root_panel
        runner.press_key(40)  # ArrowDown

        assert panel.hovered_index == -1

    def test_without_focus_arrow_keys_still_work(self, headless_runner):
        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.HORIZONTAL,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel

        runner.press_key(40)
        assert panel.hovered_index == 0


class TestMenuSelectionCallbacks:
    """on_select / on_deselect 载荷与 antd 单选语义。"""

    def test_select_info_contains_item_and_dom_event(self, headless_runner):
        selected = []
        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.HORIZONTAL,
            on_select=selected.append,
        )
        win = Window(title="T", width=400, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        menu._open_popup(menu._items[0])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        runner.click(int(ax + 10), int(ay + menu_metrics()["item_height"] / 2))

        assert selected
        info = selected[0]
        assert info["item"] is menu._items[0].children[0]
        assert info["domEvent"] is info["event"]
        assert info["key_path"] == ["p", "c"]

    def test_deselect_fires_on_already_selected_item(self):
        selects = []
        deselects = []
        menu = Menu(
            items=[MenuItem(key="a", label="A")],
            on_select=selects.append,
            on_deselect=deselects.append,
        )
        menu._select_key("a")
        menu._select_key("a")

        assert len(selects) == 1
        assert len(deselects) == 1
        assert deselects[0]["key"] == "a"
        assert deselects[0]["item"] is menu._items[0]
        assert menu.active_key == "a"


class TestMenuSelectableMultiple:
    """antd selectable / multiple / default* 语义。"""

    def _make(self, headless_runner, **kwargs):
        menu = Menu(
            items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")],
            mode=MenuMode.INLINE,
            **kwargs,
        )
        win = Window(title="T", width=200, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, runner

    @staticmethod
    def _click_row(menu, runner, row: int):
        mx, my = menu.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        runner.click(int(mx + 10), int(my + (row + 0.5) * item_h))

    def test_selectable_false_does_not_change_selection(self, headless_runner):
        selects = []
        clicks = []
        menu, runner = self._make(
            headless_runner,
            selectable=False,
            on_select=selects.append,
            on_click=clicks.append,
        )
        self._click_row(menu, runner, 0)
        runner.pump_frame()

        assert menu.selected_keys == []
        assert selects == []
        assert clicks and clicks[0]["key"] == "a"

    def test_multiple_toggles_selection(self, headless_runner):
        selects = []
        deselects = []
        menu, runner = self._make(
            headless_runner,
            multiple=True,
            on_select=selects.append,
            on_deselect=deselects.append,
        )
        self._click_row(menu, runner, 0)
        self._click_row(menu, runner, 1)
        runner.pump_frame()

        assert menu.selected_keys == ["a", "b"]
        assert [info["key"] for info in selects] == ["a", "b"]
        assert selects[1]["selected_keys"] == ["a", "b"]

        self._click_row(menu, runner, 0)
        runner.pump_frame()
        assert menu.selected_keys == ["b"]
        assert deselects and deselects[0]["selected_keys"] == ["b"]

    def test_multiple_allows_multiple_selected_keys(self):
        menu = Menu(
            items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")],
            multiple=True,
            selected_keys=["a", "b"],
        )
        assert menu.selected_keys == ["a", "b"]
        assert menu.active_key == "a"

    def test_single_mode_rejects_multiple_selected_keys(self):
        with pytest.raises(ValueError, match="multiple"):
            Menu(
                items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")],
                selected_keys=["a", "b"],
            )

    def test_default_keys_used_when_not_controlled(self):
        menu = Menu(
            items=[
                MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")]),
                MenuItem(key="x", label="X"),
            ],
            default_selected_keys=["c"],
            default_open_keys=["p"],
        )
        assert menu.selected_keys == ["c"]
        assert menu.open_keys == ["p"]
        assert [it.key for it, _depth in menu._flatten_visible_items()] == ["p", "c", "x"]

    def test_controlled_keys_override_defaults(self):
        menu = Menu(
            items=[MenuItem(key="a", label="A"), MenuItem(key="b", label="B")],
            selected_keys=["a"],
            default_selected_keys=["b"],
        )
        assert menu.selected_keys == ["a"]


class TestMenuTriggerAction:
    """trigger_submenu_action / submenu_open_delay / submenu_close_delay。"""

    def _make(self, headless_runner, **kwargs):
        menu = Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(key="p1", label="P1", children=[MenuItem(key="c1", label="C1")]),
                MenuItem(key="p2", label="P2", children=[MenuItem(key="c2", label="C2")]),
            ],
            mode=MenuMode.HORIZONTAL,
            **kwargs,
        )
        win = Window(title="T", width=500, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    @staticmethod
    def _bar_center(menu, runner, row: int):
        _item, x, w = menu._bar_layout_current()[row]
        runner.move_mouse(int(x + w / 2), int(menu.height / 2))

    def test_click_action_ignores_hover_and_toggles_on_click(self, headless_runner):
        menu, _win, runner = self._make(headless_runner, trigger_submenu_action="click")
        self._bar_center(menu, runner, 1)
        runner.pump_frame()
        assert menu.popup_open is False

        _item, x, w = menu._bar_layout_current()[1]
        runner.click(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()
        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item.key == "p1"

        runner.click(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()
        assert menu.popup_open is False

    def test_click_action_hover_does_not_switch_parent(self, headless_runner):
        menu, _win, runner = self._make(headless_runner, trigger_submenu_action="click")
        _item, x, w = menu._bar_layout_current()[1]
        runner.click(int(x + w / 2), int(menu.height / 2))
        runner.pump_frame()

        self._bar_center(menu, runner, 2)
        runner.pump_frame()
        assert menu._overlay.root_panel.parent_item.key == "p1"

        _item2, x2, w2 = menu._bar_layout_current()[2]
        runner.click(int(x2 + w2 / 2), int(menu.height / 2))
        runner.pump_frame()
        assert menu._overlay.root_panel.parent_item.key == "p2"

    def test_open_delay_schedules_timer(self, headless_runner, monkeypatch):
        scheduled = {}
        menu, win, runner = self._make(headless_runner, submenu_open_delay=0.12)
        monkeypatch.setattr(
            win.timer_manager,
            "set_timer",
            lambda cb, interval_ms, priority=None: scheduled.update(
                callback=cb, interval=interval_ms
            )
            or 77,
        )
        self._bar_center(menu, runner, 1)
        runner.pump_frame()

        assert menu.popup_open is False
        assert scheduled["interval"] == 120
        assert menu._overlay is None or menu._overlay.root_panel is None

        scheduled["callback"]()
        runner.pump_frame()
        assert menu.popup_open is True

    def test_open_delay_cancelled_when_leaving(self, headless_runner, monkeypatch):
        killed = []
        menu, win, runner = self._make(headless_runner, submenu_open_delay=0.12)
        monkeypatch.setattr(
            win.timer_manager, "set_timer", lambda cb, interval_ms, priority=None: 88
        )
        monkeypatch.setattr(win.timer_manager, "kill_timer", killed.append)
        self._bar_center(menu, runner, 1)
        runner.pump_frame()
        assert menu._pending_open_timer_id == 88

        self._bar_center(menu, runner, 0)  # 移到叶子项
        runner.pump_frame()
        assert killed == [88]
        assert menu._pending_open_timer_id is None
        assert menu.popup_open is False

    def test_close_delay_uses_configured_interval(self, headless_runner, monkeypatch):
        menu, win, runner = self._make(headless_runner, submenu_close_delay=0.06)
        menu._open_popup(menu._items[1])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))

        scheduled = {}
        monkeypatch.setattr(
            win.timer_manager,
            "set_timer",
            lambda cb, interval_ms, priority=None: scheduled.update(
                callback=cb, interval=interval_ms
            )
            or 99,
        )
        runner.move_mouse(450, 250)  # 移出菜单栏与面板
        assert scheduled["interval"] == 60

    def test_zero_close_delay_closes_immediately(self, headless_runner, monkeypatch):
        menu, win, runner = self._make(headless_runner, submenu_close_delay=0.0)
        menu._open_popup(menu._items[1])
        runner.pump_frame()
        panel = menu._overlay.root_panel
        px, py = panel.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))

        calls = []
        monkeypatch.setattr(
            win.timer_manager,
            "set_timer",
            lambda cb, interval_ms, priority=None: calls.append(interval_ms) or 99,
        )
        runner.move_mouse(450, 250)
        assert calls == []
        assert menu.popup_open is False


class TestMenuCallbacksAndIndent:
    """on_click / on_title_click / inline_indent。"""

    def test_on_click_fires_for_leaf(self, headless_runner):
        clicks = []
        menu = Menu(
            items=[MenuItem(key="a", label="A")],
            mode=MenuMode.INLINE,
            on_click=clicks.append,
        )
        win = Window(title="T", width=200, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        mx, my = menu.get_absolute_position()

        runner.click(int(mx + 10), int(my + menu_metrics()["item_height"] / 2))
        runner.pump_frame()

        assert len(clicks) == 1
        assert isinstance(clicks[0], dict)
        assert clicks[0]["key"] == "a"
        assert clicks[0]["item"] is menu._items[0]
        assert clicks[0]["domEvent"] is clicks[0]["event"]

    def test_on_title_click_fires_for_parent(self, headless_runner):
        title_clicks = []
        menu = Menu(
            items=[MenuItem(key="p", label="P", children=[MenuItem(key="c", label="C")])],
            mode=MenuMode.INLINE,
            on_title_click=title_clicks.append,
        )
        win = Window(title="T", width=200, height=200, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        mx, my = menu.get_absolute_position()

        runner.click(int(mx + 10), int(my + menu_metrics()["item_height"] / 2))
        runner.pump_frame()

        assert title_clicks and title_clicks[0]["key"] == "p"
        assert menu.open_keys == ["p"]

    def test_on_title_click_fires_for_nested_popup_parent(self, headless_runner):
        title_clicks = []
        menu = Menu(
            items=[
                MenuItem(
                    key="p",
                    label="P",
                    children=[
                        MenuItem(key="c", label="C"),
                        MenuItem(key="n", label="N", children=[MenuItem(key="d", label="D")]),
                    ],
                )
            ],
            mode=MenuMode.VERTICAL,
            on_title_click=title_clicks.append,
        )
        win = Window(title="T", width=500, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        mx, my = menu.get_absolute_position()
        item_h = menu_metrics()["item_height"]

        runner.click(int(mx + 10), int(my + item_h / 2))
        runner.pump_frame()
        assert [info["key"] for info in title_clicks] == ["p"]

        root = menu._overlay.root_panel
        rx, ry = root.get_absolute_position()
        # 级联根面板第二行「N」：margin(4) + 首行(40) + margin(4) → 行中心 y≈68
        runner.click(int(rx + 10), int(ry + 68))
        runner.pump_frame()
        assert [info["key"] for info in title_clicks] == ["p", "n"]
        assert title_clicks[1]["key_path"] == ["p", "n"]
        assert title_clicks[1]["event"] is not None

    def test_inline_indent_overrides_per_level_indent(self, headless_runner):
        def child_label_x(menu, runner):
            ctx = runner.pump_frame()
            calls = [
                c
                for c in ctx.calls
                if c["method"] == "draw_text" and c["text"] == "子项"
            ]
            assert calls
            return calls[0]["rect"].x

        default_menu = Menu(
            items=[
                MenuItem(key="p", label="父项", children=[MenuItem(key="c", label="子项")])
            ],
            mode=MenuMode.INLINE,
            open_keys=["p"],
        )
        default_win = Window(title="T", width=240, height=200, child=default_menu)
        default_runner = headless_runner(default_win)
        default_x = child_label_x(default_menu, default_runner)

        custom_menu = Menu(
            items=[
                MenuItem(key="p", label="父项", children=[MenuItem(key="c", label="子项")])
            ],
            mode=MenuMode.INLINE,
            open_keys=["p"],
            inline_indent=40,
        )
        custom_win = Window(title="T", width=240, height=200, child=custom_menu)
        custom_runner = headless_runner(custom_win)
        custom_x = child_label_x(custom_menu, custom_runner)

        # 默认每级 indent=24；inline_indent=40 时子项相对默认右移 16px
        assert custom_x - default_x == pytest.approx(40 - menu_metrics()["indent"])


class TestMenuVerticalMode:
    """vertical 模式：纵向列表 + 子菜单右侧浮层（antd vertical 默认模式）。"""

    def _make(self, headless_runner, **kwargs):
        children = [MenuItem(key=f"c{i}", label=f"子项{i}") for i in range(20)]
        menu = Menu(
            items=[
                MenuItem(key="home", label="首页", icon="H"),
                MenuItem(key="p", label="父项", icon="P", children=children),
            ],
            mode=MenuMode.VERTICAL,
            **kwargs,
        )
        win = Window(title="T", width=560, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    @staticmethod
    def _row_center(menu) -> tuple:
        mx, my = menu.get_absolute_position()
        item_h = menu_metrics()["item_height"]
        return int(mx + 20), int(my + 1.5 * item_h)

    def test_vertical_lists_top_level_and_opens_right_popup(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        assert menu.width == 240
        assert menu.height == 2 * item_h
        assert [(it.key, depth) for it, depth in menu._flatten_visible_items()] == [
            ("home", 0),
            ("p", 0),
        ]

        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()

        assert menu.popup_open is True
        panel = menu._overlay.root_panel
        assert panel.parent_item.key == "p"
        px, _py = panel.get_absolute_position()
        mx, my = menu.get_absolute_position()
        assert px == mx + menu.width + _POPUP_GAP
        _px2, py = panel.get_absolute_position()
        assert py == my + item_h  # 与触发行顶对齐（rightTop）
        assert panel.can_scroll() is True
        assert menu.open_keys == ["p"]

    def test_vertical_select_leaf_closes_popup(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()
        panel = menu._overlay.root_panel
        ax, ay = panel.get_absolute_position()
        item_h = menu_metrics()["item_height"]

        runner.click(int(ax + 10), int(ay + item_h / 2))
        runner.pump_frame()

        assert menu.active_key == "c0"
        assert menu.popup_open is False

    def test_vertical_click_trigger(self, headless_runner):
        menu, _win, runner = self._make(
            headless_runner, trigger_submenu_action="click"
        )
        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()
        assert menu.popup_open is False

        runner.click(*self._row_center(menu))
        runner.pump_frame()
        assert menu.popup_open is True
        assert menu._overlay.root_panel.parent_item.key == "p"

    def test_vertical_follows_large_child_list(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        runner.move_mouse(*self._row_center(menu))
        runner.pump_frame()
        panel = menu._overlay.root_panel
        assert panel.content_height == 20 * menu_metrics()["item_height"] + 21 * ITEM_MARGIN_Y
        assert panel.height < panel.content_height

        px, py = panel.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
        )
        runner.pump_frame()
        assert panel.scroll_offset == 40
        assert menu.popup_open is True


class TestMenuInlineMotion:
    """inline 展开/收起动画（antd motion-collapse：高度裁剪 + 透明度）。"""

    def _make(self, headless_runner):
        menu = Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(
                    key="p",
                    label="父项",
                    children=[
                        MenuItem(key="c1", label="子1"),
                        MenuItem(key="c2", label="子2"),
                    ],
                ),
            ],
            mode=MenuMode.INLINE,
        )
        win = Window(title="T", width=300, height=300, child=menu)
        runner = headless_runner(win)
        runner.pump_frame()
        return menu, win, runner

    @staticmethod
    def _advance(runner, frames=8, sleep=0.08):
        import time

        for _ in range(frames):
            time.sleep(sleep)
            runner.pump_frame()

    def test_open_animates_height_and_rows_visible_immediately(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        base_h = 2 * item_h
        assert menu.height == base_h

        menu._toggle_open_key("p")
        # open_keys 立即更新、子行立即进入可见行（动画从高度 0 开始）
        assert menu.open_keys == ["p"]
        assert [it.key for it, _d in menu._flatten_visible_items()] == ["home", "p", "c1", "c2"]
        assert "p" in menu._inline_motions
        assert menu._inline_progress("p") < 1.0

        self._advance(runner)
        assert menu._inline_motions == {}
        assert menu.height == base_h + 2 * item_h

    def test_close_keeps_rows_during_motion_then_removes(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        base_h = 2 * item_h

        menu._toggle_open_key("p")
        self._advance(runner)
        assert menu.height == base_h + 2 * item_h

        menu._toggle_open_key("p")
        # 收起动画期间子行仍可见（由 closing 集合维持），open_keys 已移除
        assert menu.open_keys == []
        assert "p" in menu._inline_closing
        assert [it.key for it, _d in menu._flatten_visible_items()][-2:] == ["c1", "c2"]

        self._advance(runner)
        assert menu._inline_motions == {}
        assert menu._inline_closing == set()
        assert menu.height == base_h
        assert [it.key for it, _d in menu._flatten_visible_items()] == ["home", "p"]

    def test_motion_block_clips_and_fades(self, headless_runner):
        import types

        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        menu._toggle_open_key("p")
        # 用固定进度替换真实 tween，断言绘制期裁剪 + 透明度
        fake = types.SimpleNamespace(value=0.5)
        ctrl, _tween, listener = menu._inline_motions["p"]
        menu._inline_motions["p"] = (ctrl, fake, listener)  # type: ignore[assignment]
        menu.request_layout()
        ctx = runner.pump_frame()

        clip_calls = [c for c in ctx.calls if c["method"] == "clip_rect"]
        opacity_calls = [c for c in ctx.calls if c["method"] == "set_opacity"]
        assert clip_calls and opacity_calls
        assert opacity_calls[-1]["opacity"] == 0.5
        assert clip_calls[-1]["h"] == 2 * item_h * 0.5

        menu._cancel_inline_motions()

    def test_programmatic_open_keys_snaps_without_motion(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        item_h = menu_metrics()["item_height"]
        menu.open_keys = ["p"]
        runner.pump_frame()

        assert menu._inline_motions == {}
        assert menu.height == 2 * item_h + 2 * item_h

    def test_reverse_mid_flight(self, headless_runner):
        menu, _win, runner = self._make(headless_runner)
        menu._toggle_open_key("p")
        assert "p" in menu._inline_motions
        menu._toggle_open_key("p")  # 展开中立刻收起 → 反向
        assert "p" in menu._inline_closing
        assert menu.open_keys == []
        self._advance(runner)
        assert menu._inline_motions == {}
        assert menu._inline_closing == set()

    def test_unmount_cancels_motion(self, headless_runner):
        menu, win, runner = self._make(headless_runner)
        menu._toggle_open_key("p")
        assert "p" in menu._inline_motions

        win.remove_child(menu)

        assert menu._inline_motions == {}
        assert menu._inline_closing == set()
