"""统一右键菜单（window.context_menu）行为测试。"""

from tiny_gui.core.events import EventType
from tiny_gui.theme import theme_manager
from tiny_gui.ui import Button, Column, ContextMenu, Window
from tiny_gui.ui._metrics import menu_metrics
from tiny_gui.ui.navigation._menu_items import POPUP_GAP
from tiny_gui.ui.navigation._menu_panel import _AUTO_CLOSE_DELAY_MS
from tiny_gui.ui.navigation.menu import MenuItem

ITEMS = [
    MenuItem("copy", "复制"),
    MenuItem("paste", "粘贴"),
    MenuItem("edit", "编辑"),
]


def _show(window, runner, *, x=40, y=50, items=None, on_select=None, owner=None, take_focus=True):
    callback = (lambda info: on_select(info["key"])) if on_select is not None else None
    handle = window.context_menu.show(
        items if items is not None else ITEMS,
        x=x,
        y=y,
        on_select=callback,
        owner=owner,
        take_focus=take_focus,
    )
    runner.pump_frame()
    return handle, handle.component


def _settle_close(window, runner, *, frames=80):
    """确定性推进动画帧直到退场完成（headless ``pump_frame`` 的 delta 依赖墙钟）。

    整体关闭先播 antd zoom-big-fast 退场（0.1s），动画收尾后才摘层 / 落可见性；
    测试用 ``AnimationManager._process_frame`` 固定步进，避免依赖真实耗时。
    """
    manager = window.animation_manager
    for _ in range(frames):
        manager._process_frame(1 / 60)
        runner.pump_frame()
        if not manager.has_active_animations():
            return
    raise AssertionError("退场动画未在预期帧数内收尾")


class TestContextMenuGeometry:
    def test_show_at_point_uses_metrics(self, headless_runner):
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)

        handle, menu = _show(window, runner, x=40, y=50)

        assert isinstance(menu, ContextMenu)
        assert menu.get_absolute_position() == (40, 50)
        assert menu.width >= 160
        # 3 行 32 + 上下留白与行间距（antd itemMarginBlock = 4，共 n + 1 段）
        assert menu.height == 3 * 32 + 4 * menu_metrics()["item_margin_y"]
        assert handle.is_open is True

    def test_flips_above_when_no_space_below(self, headless_runner):
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)

        _handle, menu = _show(window, runner, x=40, y=280)
        px, py = menu.get_absolute_position()

        assert px == 40
        assert py + menu.height == 280
        assert py >= 4

    def test_clamps_inside_right_edge(self, headless_runner):
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)

        _handle, menu = _show(window, runner, x=390, y=40)
        px, py = menu.get_absolute_position()

        assert py == 40
        assert px + menu.width == 400 - 4


class TestContextMenuPresentation:
    """antd 展示对齐：弹层样式 / 项状态配色 / 显隐过渡 / 级联定位。"""

    def test_panel_uses_elevated_surface_with_shadow(self, headless_runner):
        """面板 = colorBgElevated + 次级软阴影 + borderRadiusLG（不再用 1px 描边）。"""
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner)

        ctx = runner.pump_frame()
        theme = theme_manager.current_theme
        # 次级阴影成组：多层外扩圆角矩形（x/y 为负、尺寸大于面板矩形）
        shadow_layers = [
            c
            for c in ctx.calls
            if c["method"] == "draw_rectangle"
            and c.get("fill") is not None
            and c["rect"].x < 0
            and c["rect"].y < 0
            and c["rect"].width > menu.width
            and c["rect"].height > menu.height
            and c["radius"] > theme.border_radius_lg
        ]
        assert shadow_layers, "浮层应绘制次级软阴影（多层外扩圆角矩形）"
        assert not [c for c in ctx.calls if c["method"] == "draw_shadow"]
        panels = [
            c
            for c in ctx.calls
            if c["method"] == "draw_rectangle" and c["rect"].width == menu.width and c["rect"].height == menu.height
        ]
        assert panels
        surface = panels[0]
        assert surface["fill"] == theme.bg_elevated
        assert surface["border"] is None
        assert surface["border_width"] == 0
        assert surface["radius"] == theme.border_radius_lg

    def test_hover_keeps_label_color(self, headless_runner):
        """antd 语义：hover 只换背景，文字仍为 colorText（primary 仅用于选中项）。"""
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner)
        px, py = menu.get_absolute_position()

        runner.move_mouse(int(px + 10), int(py + 16))
        ctx = runner.pump_frame()

        labels = [c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "复制"]
        assert labels and labels[0]["color"] == theme_manager.current_theme.text

    def test_submenu_gap_and_row_alignment(self, headless_runner):
        """级联面板 4px 间距（antd popupOffset）并与父项行顶部对齐。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])
        px, py = menu.get_absolute_position()

        runner.move_mouse(int(px + 10), int(py + 16))
        runner.pump_frame()
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu

        sx, sy = sub.get_absolute_position()
        assert sx == px + menu.width + POPUP_GAP
        assert sy == py + menu.row_top(0)

    def test_submenu_fades_in_and_out(self, headless_runner):
        """子面板入场从 0 推进；收起先进入 closing，动画结束后才出层。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])
        px, py = menu.get_absolute_position()

        runner.move_mouse(int(px + 10), int(py + 16))
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu
        assert sub._anim_ctrl.is_animation_active() is True

        # 模拟入场结束（进度 1）
        sub._anim_ctrl._elapsed = sub._anim_ctrl._duration
        sub._anim_ctrl._completed = True
        sub._anim_ctrl._active = False
        sub._anim_ctrl._notify_listeners()
        assert sub._anim_tween.value == 1.0

        # 悬停另一个根项：子面板先进入收起动画，尚未出层
        runner.move_mouse(int(px + 10), int(py + 48))
        assert sub.is_closing is True
        assert getattr(sub, "_overlay_disposed", False) is False
        assert sub.find_component_at(0, 0) is None  # 收起期间不可交互

        # 收起动画结束 → 出层
        sub._anim_ctrl._elapsed = 0.0
        sub._anim_ctrl._completed = True
        sub._anim_ctrl._active = False
        sub._anim_ctrl._notify_listeners()
        assert getattr(sub, "_overlay_disposed", False) is True


class TestContextMenuInteraction:
    def test_click_item_invokes_and_closes(self, headless_runner):
        selected = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        handle, menu = _show(window, runner, on_select=selected.append)

        px, py = menu.get_absolute_position()
        runner.click(px + 10, py + 10)

        assert selected == ["copy"]
        # 整体关闭先播退场（antd zoom-big-fast），收尾后才摘层 / 落不可见
        assert menu.is_closing is True
        _settle_close(window, runner)
        assert menu.visible is False
        assert handle.is_open is False

    def test_disabled_item_does_not_select_or_close(self, headless_runner):
        selected = []
        items = [MenuItem("a", "A", disabled=True), MenuItem("b", "B")]
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=items, on_select=selected.append)

        px, py = menu.get_absolute_position()
        runner.click(px + 10, py + 10)

        assert selected == []
        assert menu.visible is True

    def test_outside_click_closes_and_is_consumed(self, headless_runner):
        clicks = []
        button = Button(text="B", on_click=lambda e=None: clicks.append(1))
        window = Window(title="T", width=400, height=300, child=button)
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show(window, runner, x=40, y=50)

        # 按钮在菜单矩形外
        runner.click(5, 5)

        assert clicks == []
        _settle_close(window, runner)
        assert menu.visible is False

    def test_wheel_closes(self, headless_runner):
        window = Window(title="T", width=400, height=300, child=Button(text="B"))
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show(window, runner)

        # 滚轮落在下层内容上（目标路径经过 OverlayHost 捕获阶段）
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 5, 5, wheel_delta=-120)

        _settle_close(window, runner)
        assert menu.visible is False

    def test_keyboard_navigation_and_enter(self, headless_runner):
        selected = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, on_select=selected.append)

        runner.press_key(40)  # ArrowDown -> 第一项
        assert menu.hovered_index == 0
        runner.press_key(40)  # ArrowDown -> 第二项
        assert menu.hovered_index == 1
        runner.press_key(38)  # ArrowUp -> 第一项
        assert menu.hovered_index == 0
        runner.press_key(13)  # Enter

        assert selected == ["copy"]
        _settle_close(window, runner)
        assert menu.visible is False

    def test_escape_closes(self, headless_runner):
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner)

        runner.press_key(27)  # Escape

        assert menu.is_closing is True
        _settle_close(window, runner)
        assert menu.visible is False

    def test_keyboard_without_focus_when_take_focus_false(self, headless_runner):
        """未聚焦的文本组件打开菜单时，键盘导航仍走宿主树遍历路径。"""
        from tiny_gui.ui import Text

        selected = []
        window = Window(title="T", width=400, height=300, child=Text(text="未聚焦文本"))
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show(window, runner, on_select=selected.append, take_focus=False)

        assert window.focus_manager.get_focused() is None
        runner.press_key(40)  # ArrowDown -> 第一项
        assert menu.hovered_index == 0
        runner.press_key(13)  # Enter

        assert selected == ["copy"]
        _settle_close(window, runner)
        assert menu.visible is False

    def test_right_button_does_not_activate_item(self, headless_runner):
        selected = []
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, on_select=selected.append)

        px, py = menu.get_absolute_position()
        runner.click(px + 10, py + 10, button="right")

        assert selected == []
        assert menu.visible is True

    def test_focus_loss_closes(self, headless_runner):
        button = Button(text="B")
        window = Window(title="T", width=400, height=300, child=button)
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show(window, runner)

        window.focus_manager.request_focus(button)

        _settle_close(window, runner)
        assert menu.visible is False

    def test_focus_restored_after_close(self, headless_runner):
        button = Button(text="B")
        window = Window(title="T", width=400, height=300, child=button)
        runner = headless_runner(window)
        runner.pump_frame()
        button.request_focus()
        assert window.focus_manager.get_focused() is button
        _handle, menu = _show(window, runner)
        assert window.focus_manager.get_focused() is menu

        runner.press_key(27)

        assert window.focus_manager.get_focused() is button


class TestContextMenuLifecycle:
    def test_show_replaces_existing_menu(self, headless_runner):
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _first_handle, first = _show(window, runner, x=10, y=10)

        _second_handle, second = _show(window, runner, x=200, y=10)

        assert first.visible is False
        assert second.visible is True

    def test_owner_unmount_disposes_menu(self, headless_runner):
        owner = Column()
        window = Window(title="T", width=400, height=300, child=owner)
        runner = headless_runner(window)
        runner.pump_frame()
        _handle, menu = _show(window, runner, owner=owner)

        window.remove_child(owner)

        assert menu.visible is False
        assert getattr(menu, "_overlay_disposed", False) is True

    def test_hover_parent_opens_submenu(self, headless_runner):
        selected = []
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        items = [parent, MenuItem("other", "Other")]
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=items, on_select=selected.append)

        px, py = menu.get_absolute_position()
        runner.move_mouse(px + 10, py + 16)
        runner.pump_frame()

        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu
        assert sub.parent_item is parent

        sx, sy = sub.get_absolute_position()
        runner.click(sx + 10, sy + 16)

        assert selected == ["child"]
        _settle_close(window, runner)
        assert menu.visible is False

    def test_hover_into_submenu_keeps_it_open(self, headless_runner):
        """子面板内的 MOUSE_MOVE 冒泡回父面板时不得收起子菜单。"""
        selected = []
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child"), MenuItem("child2", "Child2")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")], on_select=selected.append)

        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 16))
        runner.pump_frame()
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu

        sx, sy = sub.get_absolute_position()
        # 跨过面板间隙进入子菜单（冒泡路径触发点）
        runner.move_mouse(int(sx), int(sy + 16))
        runner.pump_frame()
        assert menu._overlay.deepest_panel is sub
        assert menu.hovered_index == 0

        # 子菜单内切换 hover 不收起自身
        runner.move_mouse(int(sx + 10), int(sy + 40))
        runner.pump_frame()
        assert menu._overlay.deepest_panel is sub
        assert sub.hovered_index == 1

        runner.click(int(sx + 10), int(sy + 40))

        assert selected == ["child2"]
        _settle_close(window, runner)
        assert menu.visible is False

    def test_hover_same_parent_item_keeps_submenu_instance(self, headless_runner):
        """同一父项内连续移动鼠标：子面板实例保持（antd 不重建、不重播入场动画）。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])

        px, py = menu.get_absolute_position()
        row_y = int(py + 16)
        runner.move_mouse(int(px + 10), row_y)
        runner.pump_frame()
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu
        progress = sub._anim_tween.value

        for dx in (12, 20, 30, 60, menu.width - 4):
            runner.move_mouse(int(px + dx), row_y)
            runner.pump_frame()
            assert menu._overlay.deepest_panel is sub
            assert sub.is_closing is False
            assert getattr(sub, "_overlay_disposed", False) is False

        assert sub._anim_tween.value >= progress

    def test_hover_other_parent_item_switches_submenu(self, headless_runner):
        """悬停另一个父项：直接切换为该父项的子面板（旧的进入收起动画）。"""
        first = MenuItem("first", "First", children=[MenuItem("a1", "A1")])
        second = MenuItem("second", "Second", children=[MenuItem("b1", "B1")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[first, second])

        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 16))
        sub_a = menu._overlay.deepest_panel
        assert sub_a is not None and sub_a.parent_item is first

        # 模拟第一个子面板入场结束，切换时才能观察到收起动画
        sub_a._anim_ctrl._elapsed = sub_a._anim_ctrl._duration
        sub_a._anim_ctrl._completed = True
        sub_a._anim_ctrl._active = False
        sub_a._anim_ctrl._notify_listeners()

        runner.move_mouse(int(px + 10), int(py + 48))
        sub_b = menu._overlay.deepest_panel

        assert sub_b is not sub_a and sub_b.parent_item is second
        assert sub_a.is_closing is True
        assert menu._overlay.panels == (menu, sub_b)

    def test_hover_other_root_item_closes_submenu(self, headless_runner):
        """回到根面板 hover 叶子项时，级联子菜单正常收起。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])

        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 16))
        runner.pump_frame()
        assert menu._overlay.deepest_panel is not menu

        runner.move_mouse(int(px + 10), int(py + 48))
        runner.pump_frame()

        assert menu._overlay.deepest_panel is menu
        assert menu.hovered_index == 1

    def test_leave_all_panels_clears_hover_and_schedules_close(self, headless_runner, monkeypatch):
        """移出全部面板：清高亮后延迟关闭整个菜单（对齐 Menu / antd）。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])

        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 16))
        runner.pump_frame()
        sub = menu._overlay.deepest_panel
        assert sub is not None and sub is not menu

        scheduled = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            scheduled["callback"] = callback
            scheduled["interval"] = interval_ms
            return 999

        monkeypatch.setattr(window.timer_manager, "set_timer", fake_set_timer)
        monkeypatch.setattr(window.timer_manager, "kill_timer", lambda timer_id: None)

        sx, sy = sub.get_absolute_position()
        runner.move_mouse(int(sx + 10), int(sy + 16))
        runner.pump_frame()
        # 从子面板移出到窗口空白（既不经过根面板，也不在子面板内）
        runner.move_mouse(390, 250)
        runner.pump_frame()

        assert menu.visible is True  # 延迟关闭前仍可见
        assert menu.hovered_index == -1  # 不残留父行高亮
        assert sub.hovered_index == -1
        assert scheduled["interval"] == _AUTO_CLOSE_DELAY_MS
        assert menu._overlay._auto_close_timer_id == 999

        scheduled["callback"]()

        assert menu._overlay.panels == ()
        assert menu.is_closing is True
        _settle_close(window, runner)
        assert menu.visible is False

    def test_reenter_panel_cancels_pending_close(self, headless_runner, monkeypatch):
        """移出后重新悬停面板：延迟关闭被取消（面板间隙穿越不闪烁）。"""
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(window, runner, items=[parent, MenuItem("other", "Other")])

        monkeypatch.setattr(window.timer_manager, "set_timer", lambda callback, interval_ms, priority=None: 999)
        killed = []
        monkeypatch.setattr(window.timer_manager, "kill_timer", killed.append)

        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 16))
        runner.pump_frame()
        sub = menu._overlay.deepest_panel

        # 穿过面板间隙：先离开面板（调度关闭），再进入子面板（取消失效）
        runner.move_mouse(int(px + menu.width + 1), int(py + 16))
        runner.pump_frame()
        assert menu._overlay._auto_close_timer_id == 999

        sx, sy = sub.get_absolute_position()
        runner.move_mouse(int(sx + 10), int(sy + 16))
        runner.pump_frame()

        assert menu._overlay._auto_close_timer_id is None
        assert killed == [999]
        assert menu._overlay.panels == (menu, sub)

    def test_keyboard_opens_submenu_and_selects(self, headless_runner):
        selected = []
        parent = MenuItem("parent", "Parent", children=[MenuItem("child", "Child")])
        window = Window(title="T", width=400, height=300)
        runner = headless_runner(window)
        _handle, menu = _show(
            window,
            runner,
            items=[parent, MenuItem("other", "Other")],
            on_select=selected.append,
        )

        runner.press_key(40)  # ArrowDown -> parent
        runner.press_key(39)  # ArrowRight -> 展开子菜单并聚焦首项
        assert menu._overlay.deepest_panel is not menu
        runner.press_key(13)  # Enter -> 选中子项

        assert selected == ["child"]
        _settle_close(window, runner)
        assert menu.visible is False


class TestContextMenuScroll:
    """Items 超过可用高度：面板内部滚动（与 Menu 共用 MenuPanel，antd 弹层语义）。"""

    def _make(self, headless_runner, *, window=(400, 300), n=20):
        window_w, window_h = window
        win = Window(title="T", width=window_w, height=window_h)
        runner = headless_runner(win)
        items = [MenuItem(f"item{i}", f"子项{i}") for i in range(n)]
        _handle, menu = _show(win, runner, x=20, y=20, items=items)
        return win, runner, menu, items

    def test_long_list_panel_capped_and_scrollable(self, headless_runner):
        win, _runner, menu, items = self._make(headless_runner)
        assert menu.height == win.height - 2 * menu.VIEWPORT_MARGIN
        assert menu.content_height == len(items) * menu.item_height + (len(items) + 1) * menu_metrics()["item_margin_y"]
        assert menu.can_scroll() is True

    def test_wheel_scrolls_and_keeps_menu_open(self, headless_runner):
        _win, runner, menu, _items = self._make(headless_runner)
        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))
        runner.dispatch_mouse(
            EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
        )
        runner.pump_frame()

        assert menu.scroll_offset == 40
        assert menu.visible is True

    def test_last_item_reachable_after_scroll(self, headless_runner):
        win, runner, menu, _items = self._make(headless_runner)
        px, py = menu.get_absolute_position()
        runner.move_mouse(int(px + 10), int(py + 10))
        for _ in range(40):
            runner.dispatch_mouse(
                EventType.MOUSE_WHEEL, int(px + 10), int(py + 10), wheel_delta=-120
            )
        runner.pump_frame()
        assert menu.scroll_offset == menu.max_scroll

        last_center = int(py + menu.height - menu.item_height / 2)
        runner.click(int(px + 20), last_center)
        _settle_close(win, runner)
        assert menu.visible is False
