"""Dropdown 测试。"""

import time

from tiny_gui import Window
from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Button, Column, Dropdown, Input, Menu, MenuItem, TriggerMode


def _settle_animation(win, runner, frames: int = 10):
    """确定性推进面板退场动画。

    headless 帧 delta 默认取墙钟（进程早期 ``perf_counter`` 可能小于 1，回拨 1s
    会变负）；这里直接把上一帧时间设为「当前 - 1/15」，保证 delta 取满
    ``AnimationManager._MAX_DELTA``。
    """
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _mount(dropdown, width=500, height=320):
    win = Window(title="t", width=width, height=height, children=[dropdown])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _click_trigger(runner, dropdown):
    x, y = dropdown.child.get_absolute_position()
    runner.click(int(x + dropdown.child.width / 2), int(y + dropdown.child.height / 2))


def _items():
    return [
        MenuItem("edit", "编辑"),
        MenuItem("copy", "复制"),
        MenuItem("delete", "删除", divided=True, danger=True),
        MenuItem("disabled", "不可用", disabled=True),
    ]


def _nested_items():
    return [
        MenuItem("new", "新建"),
        MenuItem(
            "more",
            "更多",
            children=[
                MenuItem("copy", "复制"),
                MenuItem("deep", "深层", children=[MenuItem("deep-1", "深层项")]),
            ],
        ),
        MenuItem("last", "最后"),
    ]


def _open_menu(win, runner, dropdown) -> Menu:
    """打开 Dropdown 并等入场动画结束（命中测试与绘制期 pose 同源）。"""
    _click_trigger(runner, dropdown)
    _settle_animation(win, runner)
    assert dropdown.open is True
    return dropdown._panel.menu


class TestDropdownClick:
    def test_open_and_close_by_trigger(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items())
        _, runner = _mount(dropdown)
        try:
            assert dropdown.open is False
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open is True
            assert dropdown._panel is not None and dropdown._panel.visible

            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_menu_select_emits_and_closes(self):
        selected = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_items(),
            on_select=lambda key, item: selected.append((key, item.label)),
        )
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            dropdown._on_menu_select({"key": "copy"})
            assert selected == [("copy", "复制")]
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_escape_closes(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items())
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open
            runner.dispatch_key(EventType.KEY_DOWN, 27)  # Esc
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_items_update_while_open(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items())
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            dropdown.menu = [MenuItem("new", "新项")]
            assert [item.key for item in dropdown._panel.menu.items] == ["new"]
        finally:
            runner.teardown()


class TestDropdownControlled:
    def test_controlled_open(self):
        changes = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_items(),
            open=True,
            on_open_change=changes.append,
        )
        _, runner = _mount(dropdown)
        try:
            runner.pump_frame()
            assert dropdown.open is True
            assert dropdown._panel is not None and dropdown._panel.visible

            _click_trigger(runner, dropdown)
            runner.pump_frame()
            # 受控模式：只发请求，不擅自改变 open
            assert changes == [False]
            assert dropdown.open is True
        finally:
            runner.teardown()

    def test_controlled_false_closes(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items(), open=True)
        win, runner = _mount(dropdown)
        try:
            dropdown.open = False
            assert dropdown.open is False
            # 面板先播 0.2s slide-down 退场，settled 后才隐藏 / 出层
            assert dropdown._panel is not None and dropdown._panel.visible
            _settle_animation(win, runner)
            assert dropdown._panel is not None and not dropdown._panel.visible
        finally:
            runner.teardown()


class TestDropdownHover:
    def test_hover_open_and_delayed_close(self):
        dropdown = Dropdown(child=Button(text="悬停"), menu=_items(), trigger="hover")
        _, runner = _mount(dropdown)
        try:
            x, y = dropdown.child.get_absolute_position()
            runner.move_mouse(int(x + 2), int(y + 2))
            runner.pump_frame()
            assert dropdown.open is True

            runner.move_mouse(480, 300)
            runner.pump_frame()
            assert dropdown._close_timer_id is not None
            dropdown._cancel_pending_close()
            assert dropdown._close_timer_id is None
            assert dropdown.open is True

            dropdown._close_after_delay()
            assert dropdown.open is False
        finally:
            runner.teardown()


class TestDropdownOptions:
    def test_danger_item_normalized(self):
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=[
                {"key": "delete", "label": "删除", "danger": True, "divided": True},
                {"key": "plain", "label": "普通"},
            ],
        )
        assert dropdown.menu[0].extra.get("danger") is True
        assert dropdown.menu[0].divided is True
        assert dropdown.menu[1].extra.get("danger") is None

    def test_invalid_placement_rejected(self):
        try:
            Dropdown(child=Button(text="操作"), menu=_items(), placement="left")
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 placement 应抛 ValueError")

    def test_placement_maps_to_overlay_side(self):
        from tiny_gui.ui.overlay.placement import OverlaySide

        dropdown = Dropdown(child=Button(text="操作"), menu=_items(), placement="topRight")
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            placement = dropdown._panel.overlay_placement
            assert placement.preferred_side == OverlaySide.TOP
        finally:
            runner.teardown()

    def test_items_property_returns_copy(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items())
        items = dropdown.menu
        items.clear()
        assert len(dropdown.menu) == 4

    def test_disabled_dropdown_does_not_open(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items(), disabled=True)
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()


class TestDropdownApiSurface:
    def test_menu_accepts_items_dict(self):
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu={"items": [{"key": "a", "label": "A"}]},
        )
        assert [item.key for item in dropdown.menu] == ["a"]

    def test_menu_dict_rejects_unknown_keys(self):
        try:
            Dropdown(child=Button(text="操作"), menu={"children": []})
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("未知 menu 键应抛 ValueError")

    def test_child_property_replaces_trigger(self):
        dropdown = Dropdown(child=Button(text="旧"), menu=_items())
        new_child = Button(text="新")
        dropdown.child = new_child
        assert dropdown.child is new_child
        assert new_child.parent is dropdown
        runner_win = Window(title="t", width=300, height=200, children=[dropdown])
        runner = HeadlessRunner(runner_win)
        runner.setup()
        try:
            runner.pump_frame()
            assert new_child.width > 0
        finally:
            runner.teardown()

    def test_trigger_accepts_multiple_modes(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items(), trigger=["click", "hover"])
        assert dropdown.trigger == frozenset({TriggerMode.CLICK, TriggerMode.HOVER})
        dropdown.trigger = "hover"
        assert dropdown.trigger == frozenset({TriggerMode.HOVER})
        try:
            dropdown.trigger = "focus"
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("Dropdown 不支持 focus 触发，应抛 ValueError")

    def test_old_params_removed(self):
        for kwargs in ({"items": []}, {"trigger_mode": "hover"}):
            try:
                Dropdown(child=Button(text="操作"), **kwargs)
            except ValueError:
                pass
            else:  # pragma: no cover
                raise AssertionError(f"旧参数 {sorted(kwargs)} 应抛 ValueError")


class TestDropdownMultiTrigger:
    def test_click_and_hover_combined(self):
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_items(),
            trigger=["click", "hover"],
        )
        _, runner = _mount(dropdown)
        try:
            x, y = dropdown.child.get_absolute_position()
            runner.move_mouse(int(x + 2), int(y + 2))
            runner.pump_frame()
            assert dropdown.open is True

            runner.move_mouse(480, 300)
            runner.pump_frame()
            assert dropdown._close_timer_id is not None
            dropdown._cancel_pending_close()

            # hover 打开后仍可点击关闭
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_hover_only_ignores_click(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items(), trigger="hover")
        _, runner = _mount(dropdown)
        try:
            _click_trigger(runner, dropdown)
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()


class TestDropdownSubmenu:
    """子菜单 = Menu vertical 模式的右侧级联浮层（antd Dropdown 语义）。"""

    def test_hover_opens_cascade_panel(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            runner.move_mouse(int(x + 10), int(y + 50))
            runner.pump_frame()

            assert menu.popup_open is True
            controller = menu.menu_controller()
            assert controller is not None
            assert len(controller.panels) == 1
            root = controller.root_panel
            assert root is not None and root.parent_item is not None
            assert root.parent_item.key == "more"
        finally:
            runner.teardown()

    def test_hover_opens_nested_cascade(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            runner.move_mouse(int(x + 10), int(y + 50))
            runner.pump_frame()

            controller = menu.menu_controller()
            root = controller.root_panel
            rx, ry = root.get_absolute_position()
            # 根面板第二行「深层」：margin(4) + 首行(40) + margin(4) → 行中心 y≈68
            runner.move_mouse(int(rx + 10), int(ry + 68))
            runner.pump_frame()
            assert len(controller.panels) == 2
            assert controller.panels[1].parent_item.key == "deep"
        finally:
            runner.teardown()

    def test_nested_select_fires_callback_and_closes(self):
        selected = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_select=lambda key, item: selected.append((key, item.label)),
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            menu.menu_select_leaf("deep")
            runner.pump_frame()

            assert selected == [("deep", "深层")]
            assert dropdown.open is False
            assert menu.popup_open is False
        finally:
            runner.teardown()

    def test_closing_dropdown_closes_cascade(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            runner.move_mouse(int(x + 10), int(y + 50))
            runner.pump_frame()
            assert menu.popup_open is True

            dropdown.open = False
            assert menu.popup_open is False
            assert menu.menu_controller().panels == ()
        finally:
            runner.teardown()

    def test_inside_panel_click_keeps_dropdown_open(self):
        """面板内点击会沿 logical_parent 冒泡：不得被触发器开合逻辑误判。"""
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            runner.move_mouse(int(x + 10), int(y + 50))
            runner.pump_frame()
            assert menu.popup_open is True

            panel = dropdown._panel
            px, py = panel.get_absolute_position()
            runner.click(int(px + 2), int(py + panel.height / 2))
            runner.pump_frame()

            assert dropdown.open is True
            assert menu.popup_open is False
        finally:
            runner.teardown()

    def test_outside_click_closes_dropdown_and_cascade(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            runner.move_mouse(int(x + 10), int(y + 50))
            runner.pump_frame()
            assert menu.popup_open is True

            runner.click(480, 300)
            runner.pump_frame()
            assert dropdown.open is False
            assert menu.popup_open is False
        finally:
            runner.teardown()


class TestDropdownTitleClick:
    """子菜单标题点击回调（antd onTitleClick）；载荷同 Menu 的 info 字典。"""

    @staticmethod
    def _click_parent_row(runner, menu) -> None:
        x, y = menu.get_absolute_position()
        # vertical 主菜单行紧凑堆叠：首行「new」0..40，「more」40..80
        runner.click(int(x + 10), int(y + 50))
        runner.pump_frame()

    def test_mouse_click_parent_fires_with_menu_info(self):
        clicks = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_title_click=clicks.append,
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            self._click_parent_row(runner, menu)

            assert len(clicks) == 1
            info = clicks[0]
            assert isinstance(info, dict)
            assert info["key"] == "more"
            assert info["item"] is dropdown.menu[1]
            assert info["key_path"] == ["more"]
            assert info["event"] is not None
            assert info["domEvent"] is info["event"]
            # 标题点击只展开子菜单，不关闭 Dropdown
            assert dropdown.open is True
            assert menu.popup_open is True
        finally:
            runner.teardown()

    def test_leaf_click_and_disabled_parent_do_not_fire(self):
        clicks = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=[
                MenuItem("new", "新建"),
                MenuItem("off", "禁用", disabled=True, children=[MenuItem("c", "子项")]),
            ],
            on_title_click=clicks.append,
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            x, y = menu.get_absolute_position()
            # 禁用父项：不触发回调
            runner.click(int(x + 10), int(y + 50))
            runner.pump_frame()
            assert clicks == []
            # 叶子项：走 on_select，不触发 on_title_click
            runner.click(int(x + 10), int(y + 20))
            runner.pump_frame()
            assert clicks == []
        finally:
            runner.teardown()

    def test_keyboard_expand_fires_with_event_none(self):
        clicks = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_title_click=clicks.append,
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown → more
            runner.dispatch_key(EventType.KEY_DOWN, 39)  # ArrowRight → 展开子菜单
            runner.pump_frame()

            assert len(clicks) == 1
            info = clicks[0]
            assert info["key"] == "more"
            assert info["key_path"] == ["more"]
            assert info["event"] is None
            assert info["domEvent"] is None
            assert menu.popup_open is True
        finally:
            runner.teardown()

    def test_nested_cascade_title_click_fires(self):
        clicks = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_title_click=clicks.append,
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            self._click_parent_row(runner, menu)  # 点击「更多」展开级联
            assert [info["key"] for info in clicks] == ["more"]

            controller = menu.menu_controller()
            root = controller.root_panel
            rx, ry = root.get_absolute_position()
            # 级联根面板第二行「深层」：margin(4) + 首行(40) + margin(4) → 行中心 y≈68
            runner.click(int(rx + 10), int(ry + 68))
            runner.pump_frame()

            assert [info["key"] for info in clicks] == ["more", "deep"]
            assert clicks[1]["key_path"] == ["more", "deep"]
            assert clicks[1]["item"].key == "deep"
            assert clicks[1]["event"] is not None
            assert len(controller.panels) == 2
            assert dropdown.open is True
        finally:
            runner.teardown()

    def test_nested_keyboard_expand_fires_with_event_none(self):
        clicks = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_title_click=clicks.append,
        )
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown → more
            runner.dispatch_key(EventType.KEY_DOWN, 39)  # ArrowRight → 展开 more
            runner.pump_frame()
            assert [info["key"] for info in clicks] == ["more"]

            runner.dispatch_key(EventType.KEY_DOWN, 40)  # 级联面板 → deep
            runner.dispatch_key(EventType.KEY_DOWN, 39)  # ArrowRight → 展开 deep
            runner.pump_frame()

            assert [info["key"] for info in clicks] == ["more", "deep"]
            assert clicks[1]["key_path"] == ["more", "deep"]
            assert clicks[1]["event"] is None
            assert len(menu.menu_controller().panels) == 2
        finally:
            runner.teardown()

    def test_callback_can_be_replaced_or_cleared_at_runtime(self):
        first = []
        second = []
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        assert dropdown.on_title_click is None
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            dropdown.on_title_click = first.append
            assert dropdown.on_title_click == first.append
            self._click_parent_row(runner, menu)
            assert [info["key"] for info in first] == ["more"]

            menu._close_popup(animate=False)
            dropdown.on_title_click = second.append
            self._click_parent_row(runner, menu)
            assert [info["key"] for info in second] == ["more"]
            assert len(first) == 1

            menu._close_popup(animate=False)
            dropdown.on_title_click = None
            self._click_parent_row(runner, menu)
            assert len(first) == 1 and len(second) == 1
        finally:
            runner.teardown()


class TestDropdownScroll:
    """长列表面板限高 + 内部滚动。"""

    def test_long_menu_scrolls_inside_panel(self):
        items = [MenuItem(f"i{index}", f"项 {index}") for index in range(30)]
        dropdown = Dropdown(child=Button(text="操作"), menu=items)
        win, runner = _mount(dropdown, height=320)
        try:
            menu = _open_menu(win, runner, dropdown)
            panel = dropdown._panel
            padding = panel.container.padding_top + panel.container.padding_bottom

            assert panel.height < 320
            assert panel.height == panel.scroll.height + padding
            assert menu.height > panel.scroll.height
            assert panel.scroll.max_scroll > 0

            x, y = menu.get_absolute_position()
            runner.dispatch_mouse(
                EventType.MOUSE_WHEEL, int(x + 10), int(y + 10), wheel_delta=-120
            )
            runner.pump_frame()
            assert panel.scroll.scroll_offset > 0
        finally:
            runner.teardown()

    def test_short_menu_keeps_content_height(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_items()[:3])
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            panel = dropdown._panel
            padding = panel.container.padding_top + panel.container.padding_bottom

            assert panel.height == menu.height + padding
            assert panel.scroll.max_scroll == 0
        finally:
            runner.teardown()


class TestDropdownKeyboard:
    """打开后焦点进入菜单，方向键 / Enter / Esc 复用 Menu 既有键盘设施。"""

    def test_open_moves_focus_into_menu(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            assert win.focus_manager.get_focused_component() is menu
            assert menu._focus_key == "new"
        finally:
            runner.teardown()

    def test_arrow_keys_move_focus_and_open_submenu(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown
            assert menu._focus_key == "more"

            runner.dispatch_key(EventType.KEY_DOWN, 39)  # ArrowRight
            runner.pump_frame()
            assert menu.popup_open is True
            assert menu.menu_controller().root_panel.hovered_index == 0

            runner.dispatch_key(EventType.KEY_DOWN, 40)  # 子面板内继续下移
            assert menu.menu_controller().root_panel.hovered_index == 1
        finally:
            runner.teardown()

    def test_enter_selects_focused_item(self):
        selected = []
        dropdown = Dropdown(
            child=Button(text="操作"),
            menu=_nested_items(),
            on_select=lambda key, item: selected.append(key),
        )
        win, runner = _mount(dropdown)
        try:
            _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 13)  # Enter
            assert selected == ["new"]
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_escape_closes_submenu_then_dropdown(self):
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(dropdown)
        try:
            menu = _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown → more
            runner.dispatch_key(EventType.KEY_DOWN, 39)  # ArrowRight → 级联面板
            runner.pump_frame()
            assert menu.popup_open is True

            runner.dispatch_key(EventType.KEY_DOWN, 27)  # Esc：只收级联
            runner.pump_frame()
            assert dropdown.open is True
            assert menu.popup_open is False

            runner.dispatch_key(EventType.KEY_DOWN, 27)  # Esc：关闭 Dropdown
            runner.pump_frame()
            assert dropdown.open is False
        finally:
            runner.teardown()

    def test_hover_close_restores_previous_focus(self):
        input_box = Input(placeholder="输入")
        dropdown = Dropdown(child=Button(text="悬停"), menu=_items(), trigger="hover")
        win = Window(
            title="t",
            width=500,
            height=320,
            children=[Column(children=[input_box, dropdown])],
        )
        runner = HeadlessRunner(win)
        runner.setup()
        runner.pump_frame()
        try:
            win.focus_manager.request_focus(input_box)
            assert win.focus_manager.get_focused_component() is input_box

            x, y = dropdown.child.get_absolute_position()
            runner.move_mouse(int(x + 5), int(y + 5))
            _settle_animation(win, runner)
            assert dropdown.open is True
            assert win.focus_manager.get_focused_component() is dropdown._panel.menu

            runner.move_mouse(480, 300)
            runner.pump_frame()
            assert dropdown._close_timer_id is not None
            dropdown._close_after_delay()
            runner.pump_frame()
            assert dropdown.open is False
            assert win.focus_manager.get_focused_component() is input_box
        finally:
            runner.teardown()

    def test_keyboard_focus_scrolls_long_list(self):
        items = [MenuItem(f"i{index}", f"项 {index}") for index in range(30)]
        dropdown = Dropdown(child=Button(text="操作"), menu=items)
        win, runner = _mount(dropdown, height=320)
        try:
            menu = _open_menu(win, runner, dropdown)
            for _ in range(12):
                runner.dispatch_key(EventType.KEY_DOWN, 40)  # ArrowDown
            runner.pump_frame()

            assert menu._focus_key == "i12"
            assert dropdown._panel.scroll.scroll_offset > 0
            entry = menu._focus_entry()
            assert entry is not None
            _item, _x, row_y, _w, row_h = entry
            offset = dropdown._panel.scroll.scroll_offset
            assert row_y >= offset
            assert row_y + row_h <= offset + dropdown._panel.scroll.height
        finally:
            runner.teardown()

    def test_programmatic_focus_transfer_closes(self):
        input_box = Input(placeholder="输入")
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(Column(children=[dropdown, input_box]), height=320)
        try:
            menu = _open_menu(win, runner, dropdown)
            win.focus_manager.request_focus(input_box)
            runner.pump_frame()

            assert dropdown.open is False
            assert win.focus_manager.get_focused_component() is input_box
            assert menu.popup_open is False
        finally:
            runner.teardown()

    def test_tab_focus_out_closes(self):
        input_box = Input(placeholder="输入")
        dropdown = Dropdown(child=Button(text="操作"), menu=_nested_items())
        win, runner = _mount(Column(children=[dropdown, input_box]), height=320)
        try:
            menu = _open_menu(win, runner, dropdown)
            runner.dispatch_key(EventType.KEY_DOWN, 9)  # Tab
            runner.pump_frame()

            assert dropdown.open is False
            assert win.focus_manager.get_focused_component() is not menu
        finally:
            runner.teardown()

