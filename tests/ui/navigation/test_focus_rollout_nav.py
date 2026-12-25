"""P1-A 导航组件焦点 / 键盘 / 命中接入回归（审计 F-NAV-05/06/12）。

覆盖：
- 注册 / 注销 FocusManager（挂载后进入集合、卸载后移除）；
- focus-visible 统一焦点环（外侧 2px 描边，绘制期属性）；
- 键盘行为：方向键移动焦点，Enter / Space 激活（Tab / Pagination / Steps /
  Breadcrumb / Menu），禁用不触发；
- 命中外扩：Tabs 关闭按钮 12→24、Breadcrumb 链接命中 ≥24 高，且布局尺寸不变。
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessRunner
from lyncui.platform.window import CursorType
from lyncui.ui import BoxConstraints, Breadcrumb, Menu, Pagination, Steps, Tabs, Window
from lyncui.ui._focus_ring import FOCUS_RING_SPREAD
from lyncui.ui._hit_area import HIT_MIN_SIZE
from lyncui.ui._metrics import resolve_component_tokens
from lyncui.ui.navigation.breadcrumb import BreadcrumbItem
from lyncui.ui.navigation.menu import MenuItem
from lyncui.ui.navigation.steps import StepItem
from lyncui.ui.navigation.tabs import TabItem
from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect

_KEY_CODES = {
    "ArrowLeft": 37,
    "ArrowUp": 38,
    "ArrowRight": 39,
    "ArrowDown": 40,
    "Enter": 13,
    "Space": 32,
}


def _mount(*children, width=640, height=320):
    window = Window(title="T", width=width, height=height, children=list(children))
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _ring_calls(ctx):
    """取出焦点环外环绘制调用（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


def _press(runner, name: str):
    runner.press_key(_KEY_CODES[name])


def _click_local(runner, component, x: float, y: float):
    """按组件局部坐标点击（换算为窗口客户区坐标）。"""
    abs_x, abs_y = component.get_absolute_position()
    runner.click(int(abs_x + x), int(abs_y + y))


class TestTabsFocus:
    def _tabs(self, **kwargs):
        return Tabs(
            items=[
                TabItem("a", "a"),
                TabItem("b", "b"),
                TabItem("c", "c"),
            ],
            **kwargs,
        )

    def test_registers_unregisters_and_paints_ring(self):
        tabs = self._tabs()
        window, runner = _mount(tabs)
        try:
            assert tabs in window.focus_manager._focusable_components
            assert tabs in window.focus_manager.focus_order()

            ctx = runner.pump_frame()
            assert _ring_calls(ctx) == []

            window.focus_manager.request_focus(tabs)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            x, y, w, h = tabs._title_rects[tabs._focus_index]
            assert rect.x == x - FOCUS_RING_SPREAD
            assert rect.y == y - FOCUS_RING_SPREAD
            assert rect.width == w + FOCUS_RING_SPREAD * 2
            assert rect.height == h + FOCUS_RING_SPREAD * 2
        finally:
            runner.teardown()
        assert tabs not in window.focus_manager._focusable_components

    def test_arrow_switches_active_and_enter_space_activate(self):
        changes = []
        tabs = self._tabs(on_change=changes.append)
        window, runner = _mount(tabs)
        try:
            window.focus_manager.request_focus(tabs)
            # 初始焦点对齐当前激活项
            assert tabs._focus_index == 0
            assert tabs.active_key == "a"

            # 方向键：移动焦点并自动激活（WAI-ARIA tabs 自动激活）
            _press(runner, "ArrowRight")
            assert tabs._focus_index == 1
            assert tabs.active_key == "b"
            assert changes == ["b"]

            _press(runner, "ArrowRight")
            assert tabs.active_key == "c"
            assert changes == ["b", "c"]

            # Enter / Space 激活当前焦点标题（已激活时幂等，不重复回调）
            _press(runner, "Enter")
            _press(runner, "Space")
            assert tabs.active_key == "c"
            assert changes == ["b", "c"]

            # 程序化改激活项后，Enter 可把焦点标题重新激活（手动激活语义）
            tabs.active_key = "a"
            _press(runner, "Enter")
            assert tabs.active_key == "c"
            assert changes == ["b", "c", "c"]
        finally:
            runner.teardown()

    def test_arrow_skips_disabled_tabs(self):
        tabs = Tabs(
            items=[
                TabItem("a", "a"),
                TabItem("b", "b", disabled=True),
                TabItem("c", "c"),
            ]
        )
        window, runner = _mount(tabs)
        try:
            window.focus_manager.request_focus(tabs)
            _press(runner, "ArrowRight")
            assert tabs._focus_index == 2
            assert tabs.active_key == "c"
        finally:
            runner.teardown()

    def test_disabled_tabs_do_not_focus_or_activate(self):
        changes = []
        tabs = self._tabs(disabled=True, on_change=changes.append)
        window, runner = _mount(tabs)
        try:
            window.focus_manager.request_focus(tabs)
            assert window.focus_manager.get_focused() is None
            _press(runner, "ArrowRight")
            _press(runner, "Enter")
            assert tabs.active_key == "a"
            assert changes == []
        finally:
            runner.teardown()

    def test_close_hit_zone_expands_to_24_without_layout_change(self):
        edits = []
        tabs = Tabs(
            items=[TabItem("a", "a"), TabItem("b", "b")],
            type="editable-card",
            on_edit=lambda key, action: edits.append((key, action)),
        )
        window, runner = _mount(tabs, width=420, height=160)
        try:
            title = tabs._tab_titles[0]
            icon = title._close_icon_rect()
            assert icon is not None
            ix, iy, iw, ih = icon
            width_before, height_before = tabs.width, tabs.height

            # 视觉图标下方 4px（视觉外，仍在 24 命中区内）→ 命中关闭
            _click_local(runner, title, ix + iw / 2, iy + ih + 4)
            assert edits == [("a", "remove")]
            assert (tabs.width, tabs.height) == (width_before, height_before)

            # 视觉图标下方 8px（24 命中区外）→ 不关闭；点击命中标题本身不应误关
            runner.pump_frame()
            _click_local(runner, title, ix + iw / 2, iy + ih + 8)
            assert edits == [("a", "remove")]
        finally:
            runner.teardown()


class TestPaginationFocus:
    def _pagination(self, **kwargs):
        return Pagination(total=100, page_size=10, **kwargs)

    def test_registers_unregisters_and_paints_ring(self):
        pagination = self._pagination()
        window, runner = _mount(pagination, width=700, height=120)
        try:
            assert pagination in window.focus_manager._focusable_components
            window.focus_manager.request_focus(pagination)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            rects = pagination._get_pager_rects()
            key, rx, ry, rw, rh = rects[pagination._focus_pager_index]
            assert key == pagination.current
            offset_x = pagination._get_offset_x()
            assert rect.x == offset_x + rx - FOCUS_RING_SPREAD
            assert rect.y == ry - FOCUS_RING_SPREAD
            assert rect.width == rw + FOCUS_RING_SPREAD * 2
        finally:
            runner.teardown()
        assert pagination not in window.focus_manager._focusable_components

    def test_arrow_pages_and_enter_space_activate(self):
        changes = []
        pagination = self._pagination(on_change=lambda page, size: changes.append((page, size)))
        window, runner = _mount(pagination, width=700, height=120)
        try:
            window.focus_manager.request_focus(pagination)
            assert pagination.current == 1

            # 方向键：移动焦点并翻页（自动激活，与 Tabs / RadioGroup 一致）
            _press(runner, "ArrowRight")
            assert pagination.current == 2
            assert changes == [(2, 10)]
            _press(runner, "ArrowRight")
            assert pagination.current == 3
            assert changes == [(2, 10), (3, 10)]

            # Enter / Space 激活当前焦点按钮（已激活时幂等）
            _press(runner, "Enter")
            _press(runner, "Space")
            assert pagination.current == 3
            assert changes == [(2, 10), (3, 10)]

            # 程序化改页码后，Enter 把焦点页码重新激活（手动激活语义）
            pagination.current = 5
            _press(runner, "Enter")
            assert pagination.current == 3
            assert changes == [(2, 10), (3, 10), (3, 10)]

            pagination.current = 7
            focused_pager = pagination._get_pager_rects()[pagination._focus_pager_index][0]
            _press(runner, "Space")
            assert pagination.current == focused_pager
        finally:
            runner.teardown()

    def test_disabled_pagination_does_not_focus_or_page(self):
        changes = []
        pagination = self._pagination(disabled=True, on_change=lambda page, size: changes.append(page))
        window, runner = _mount(pagination, width=700, height=120)
        try:
            window.focus_manager.request_focus(pagination)
            assert window.focus_manager.get_focused() is None
            _press(runner, "ArrowRight")
            _press(runner, "Enter")
            assert pagination.current == 1
            assert changes == []
        finally:
            runner.teardown()


class TestStepsFocus:
    def _steps(self, **kwargs):
        return Steps(
            items=[StepItem("一"), StepItem("二"), StepItem("三")],
            **kwargs,
        )

    def test_registers_and_paints_ring_at_focused_step(self):
        steps = self._steps()
        window, runner = _mount(steps)
        try:
            assert steps in window.focus_manager._focusable_components
            window.focus_manager.request_focus(steps)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            cx, cy, cw, ch = steps._step_circle_rect(steps._focus_index)
            assert rect.x == cx - FOCUS_RING_SPREAD
            assert rect.y == cy - FOCUS_RING_SPREAD
            assert rect.width == cw + FOCUS_RING_SPREAD * 2
            assert rect.height == ch + FOCUS_RING_SPREAD * 2
        finally:
            runner.teardown()
        assert steps not in window.focus_manager._focusable_components

    def test_arrow_switches_step_and_enter_space_activate(self):
        changes = []
        steps = self._steps(on_change=changes.append)
        window, runner = _mount(steps)
        try:
            window.focus_manager.request_focus(steps)
            # 方向键：移动焦点并自动切换步骤
            _press(runner, "ArrowRight")
            assert steps._focus_index == 1
            assert steps.current == 1
            assert changes == [1]

            _press(runner, "ArrowLeft")
            assert steps.current == 0
            assert changes == [1, 0]

            # Enter / Space 激活当前焦点步骤（已激活时幂等）
            _press(runner, "Enter")
            _press(runner, "Space")
            assert steps.current == 0
            assert changes == [1, 0]

            # 程序化改 current 后，Enter 把焦点步骤重新激活（手动激活语义）
            steps.current = 2
            _press(runner, "Enter")
            assert steps.current == 0
            assert changes == [1, 0, 0]
        finally:
            runner.teardown()

    def test_disabled_steps_do_not_focus_or_switch(self):
        changes = []
        steps = self._steps(disabled=True, on_change=changes.append)
        window, runner = _mount(steps)
        try:
            window.focus_manager.request_focus(steps)
            assert window.focus_manager.get_focused() is None
            _press(runner, "ArrowRight")
            _press(runner, "Enter")
            assert steps.current == 0
            assert changes == []
        finally:
            runner.teardown()

    def test_step_dot_hit_area_already_at_least_24(self):
        """步骤圆点视觉 28px ≥ 24 命中下限（整步区域均可点击），无需额外外扩。"""
        steps = self._steps()
        steps.layout(BoxConstraints.tight(160, 60))
        rect = steps._step_circle_rect(0)
        assert rect is not None
        assert rect[2] >= HIT_MIN_SIZE
        assert rect[3] >= HIT_MIN_SIZE

    def test_mouse_down_ignores_negative_local_coordinates(self):
        """区域守卫：负局部坐标不得 int() 向零截断成步骤 0（AGENTS §18）。"""
        steps = self._steps(current=2)
        event = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(-3, -3))
        event.target = steps
        event.current_target = steps
        steps._handle_mouse_down(event)
        assert steps.current == 2


class TestBreadcrumbFocus:
    def _breadcrumb(self, clicks=None):
        return Breadcrumb(
            items=[
                BreadcrumbItem("首页", "/"),
                BreadcrumbItem("目录", "/dir"),
                BreadcrumbItem("详情"),
            ],
            on_click=lambda item, event: (clicks.append(item.title) if clicks is not None else None),
        )

    def test_links_register_focus_and_paint_ring(self):
        breadcrumb = self._breadcrumb()
        window, runner = _mount(breadcrumb)
        try:
            links = breadcrumb._links
            assert len(links) == 2
            assert all(link in window.focus_manager._focusable_components for link in links)
            assert all(link in window.focus_manager.focus_order() for link in links)

            first = links[0]
            window.focus_manager.request_focus(first)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            assert rect.x == -FOCUS_RING_SPREAD
            assert rect.y == -FOCUS_RING_SPREAD
            assert rect.width == first.width + FOCUS_RING_SPREAD * 2
            assert rect.height == first.height + FOCUS_RING_SPREAD * 2
        finally:
            runner.teardown()
        assert all(link not in window.focus_manager._focusable_components for link in breadcrumb._links)

    def test_enter_and_space_activate_link(self):
        clicks = []
        breadcrumb = self._breadcrumb(clicks)
        window, runner = _mount(breadcrumb)
        try:
            first = breadcrumb._links[0]
            window.focus_manager.request_focus(first)
            _press(runner, "Enter")
            _press(runner, "Space")
            assert clicks == ["首页", "首页"]
        finally:
            runner.teardown()

    def test_hover_changes_color_and_cursor(self):
        breadcrumb = self._breadcrumb()
        window, runner = _mount(breadcrumb)
        try:
            first = breadcrumb._links[0]
            abs_x, abs_y = first.get_absolute_position()
            runner.move_mouse(int(abs_x + first.width / 2), int(abs_y + first.height / 2))
            runner.pump_frame()
            assert first._hovered is True
            assert runner.headless_window.cursor == CursorType.HAND

            runner.move_mouse(int(abs_x + first.width / 2), int(abs_y + first.height + 40))
            runner.pump_frame()
            assert first._hovered is False
        finally:
            runner.teardown()

    def test_link_hit_height_expands_to_24_without_layout_change(self):
        clicks = []
        breadcrumb = self._breadcrumb(clicks)
        window, runner = _mount(breadcrumb)
        try:
            first = breadcrumb._links[0]
            width_before, height_before = breadcrumb.width, breadcrumb.height
            assert first.height < HIT_MIN_SIZE

            # 视觉下缘外 2px（仍在 24 命中区内）→ 命中链接
            _click_local(runner, first, first.width / 2, first.height + 2)
            assert clicks == ["首页"]
            assert (breadcrumb.width, breadcrumb.height) == (width_before, height_before)

            # 视觉下缘外 6px（24 命中区外）→ 不命中链接
            runner.pump_frame()
            _click_local(runner, first, first.width / 2, first.height + 6)
            assert clicks == ["首页"]
        finally:
            runner.teardown()


class TestMenuFocus:
    def _menu(self, **kwargs):
        return Menu(
            items=[
                MenuItem(key="home", label="首页"),
                MenuItem(key="docs", label="文档"),
            ],
            **kwargs,
        )

    def test_horizontal_menu_registers_and_paints_ring(self):
        menu = self._menu(mode="horizontal")
        window, runner = _mount(menu, width=480, height=240)
        try:
            assert menu in window.focus_manager._focusable_components
            assert menu in window.focus_manager.focus_order()
            window.focus_manager.request_focus(menu)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            entries = menu._nav_focus_entries()
            _item, bx, by, bw, bh = entries[0]
            # 环贴合条目视觉面（hover_inset 内缩）后的外边界 = 条目矩形
            assert rect.x == bx
            assert rect.y == by
            assert rect.width == bw
            assert rect.height == bh
        finally:
            runner.teardown()
        assert menu not in window.focus_manager._focusable_components

    def test_pointer_selection_suppresses_focus_ring(self):
        """focus-visible：鼠标点选只显示平铺选中底色，不叠加焦点环（antd 语义）。

        回归：指针点选后焦点环曾被绘制在选中行之上（10% primary 整面填充 +
        2px 外扩），选中底色被二次叠色成“内阴影”，与 antd 的平铺色块差异明显。
        现在由 ``FocusManager`` 的输入模态统一决定（鼠标 → 指针，键盘 → 可见）。
        """
        menu = self._menu(mode="inline")
        window, runner = _mount(menu, width=240, height=240)
        try:
            _click_local(runner, menu, 120, 60)
            ctx = runner.pump_frame()
            assert menu.selected_keys == ["docs"]
            assert window.focus_manager.is_focus_visible() is False
            assert _ring_calls(ctx) == []

            # 选中底色保持原 token（未被焦点环 10% primary 叠色）
            fills = [
                call["fill"]
                for call in ctx.calls
                if call.get("method") == "draw_rectangle" and call.get("fill") is not None
            ]
            selected_bg = resolve_component_tokens("Menu")["item_selected_bg"]
            assert selected_bg in fills

            # 键盘交互恢复键盘模态：方向键移动焦点时重新绘制焦点环
            _press(runner, "ArrowDown")
            ctx = runner.pump_frame()
            assert window.focus_manager.is_focus_visible() is True
            assert len(_ring_calls(ctx)) == 1
        finally:
            runner.teardown()

    def test_horizontal_arrows_and_enter_select(self):
        selected = []
        menu = self._menu(mode="horizontal", on_select=lambda info: selected.append(info["key"]))
        window, runner = _mount(menu, width=480, height=240)
        try:
            window.focus_manager.request_focus(menu)
            _press(runner, "ArrowRight")
            assert menu._focus_key == "docs"
            _press(runner, "Enter")
            assert selected == ["docs"]
            assert menu.selected_keys == ["docs"]
        finally:
            runner.teardown()

    def test_inline_arrows_expand_and_enter_select_child(self):
        opened = []
        selected = []
        menu = Menu(
            items=[
                MenuItem(key="p", label="父级", children=[MenuItem(key="c", label="子项")]),
                MenuItem(key="q", label="其它"),
            ],
            mode="inline",
            on_open_change=opened.append,
            on_select=lambda info: selected.append(info["key"]),
        )
        window, runner = _mount(menu, width=240, height=240)
        try:
            window.focus_manager.request_focus(menu)
            _press(runner, "ArrowRight")
            assert menu.open_keys == ["p"]
            assert opened and opened[-1] == ["p"]
            assert menu._focus_key == "c", "展开后焦点进入子项"
            _press(runner, "Enter")
            assert selected == ["c"]
            _press(runner, "ArrowLeft")
            assert menu._focus_key == "p"
            _press(runner, "ArrowLeft")
            assert menu.open_keys == []
        finally:
            runner.teardown()

    def test_disabled_menu_does_not_focus_or_select(self):
        selected = []
        menu = self._menu(mode="horizontal", disabled=True, on_select=lambda info: selected.append(info["key"]))
        window, runner = _mount(menu, width=480, height=240)
        try:
            window.focus_manager.request_focus(menu)
            assert window.focus_manager.get_focused() is None
            _press(runner, "ArrowRight")
            _press(runner, "Enter")
            assert selected == []
            assert menu.selected_keys == []
        finally:
            runner.teardown()


class TestFocusRingBounds:
    """焦点环绘制边界（paint_bounds）外扩，视觉外扩不扩大命中。"""

    def test_paint_bounds_expand_for_focus_components(self):
        tabs = Tabs(items=[TabItem("a", "a")])
        tabs.width, tabs.height = 120, 40
        assert tabs.paint_bounds() == (
            -FOCUS_RING_SPREAD,
            -FOCUS_RING_SPREAD,
            120 + FOCUS_RING_SPREAD * 2,
            40 + FOCUS_RING_SPREAD * 2,
        )

        pagination = Pagination(total=100)
        pagination.width, pagination.height = 320, 32
        assert pagination.paint_bounds()[0] == -FOCUS_RING_SPREAD

        steps = Steps(items=[StepItem("一")])
        steps.width, steps.height = 160, 60
        assert steps.paint_bounds()[0] == -FOCUS_RING_SPREAD

    def test_layout_not_affected_by_ring_bounds(self):
        from lyncui.ui.display import Text

        tabs = Tabs(items=[TabItem("a", "a", children=Text(text="内容"))])
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = tabs.layout(constraints)
        assert (w, h) == (tabs.width, tabs.height)
