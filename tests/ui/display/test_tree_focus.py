"""Tree 焦点 / 键盘 / 命中接入回归（审计 F-DB-02）。

覆盖：
- 挂载时注册 FocusManager（此前 Tree 键盘不可达）、卸载注销；
- 聚焦行绘制统一焦点环（外侧 2px 描边）；
- 方向键上下移动、左右展开 / 收起、Enter / Space 选中（含多选切换）；
- 禁用节点跳过 / 禁用树不可聚焦；
- 箭头 / 勾选命中区外扩到 ≥24（视觉不变）且布局尺寸不变。
"""

from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect
from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import BoxConstraints, Tree, TreeNode, Window
from tiny_gui.ui._focus_ring import FOCUS_RING_SPREAD

_KEY_CODES = {
    "ArrowLeft": 37,
    "ArrowUp": 38,
    "ArrowRight": 39,
    "ArrowDown": 40,
    "Enter": 13,
    "Space": 32,
}


def _nodes():
    return [
        TreeNode("水果", "fruit", children=[TreeNode("苹果", "apple"), TreeNode("香蕉", "banana")]),
        TreeNode("蔬菜", "veg", children=[TreeNode("白菜", "cabbage")]),
    ]


def _mount(tree, width=420, height=320):
    window = Window(title="t", width=width, height=height, children=[tree])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _press(runner, name: str):
    runner.press_key(_KEY_CODES[name])


def _ring_calls(ctx):
    """本次绘制中的统一焦点环（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


def _row_center_y(tree, row_index: int) -> float:
    return tree._search_height + row_index * tree.effective_row_height + tree.effective_row_height / 2


class TestTreeFocusRegistration:
    def test_registers_on_mount_and_unregisters_on_teardown(self):
        tree = Tree(tree_data=_nodes())
        window, runner = _mount(tree)
        try:
            assert tree in window.focus_manager._focusable_components
            assert tree in window.focus_manager.focus_order()
            assert tree.paint_bounds() == (
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                tree.width + FOCUS_RING_SPREAD * 2,
                tree.height + FOCUS_RING_SPREAD * 2,
            )
        finally:
            runner.teardown()
        assert tree not in window.focus_manager._focusable_components

    def test_ring_only_when_focused(self):
        tree = Tree(tree_data=_nodes(), expanded_keys=["fruit"])
        window, runner = _mount(tree)
        try:
            ctx = runner.pump_frame()
            assert _ring_calls(ctx) == []

            window.focus_manager.request_focus(tree)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = ring_visual_rect(rings[0])
            # 首行：外边界 = 行矩形外扩 2px（旧版填充环几何不变）
            assert rect.x == 0
            assert rect.y == 1 - FOCUS_RING_SPREAD
            assert rect.width == tree.width
            assert rect.height == tree.effective_row_height - 2 + FOCUS_RING_SPREAD * 2

            window.focus_manager.clear_focus()
            ctx = runner.pump_frame()
            assert _ring_calls(ctx) == []
        finally:
            runner.teardown()

    def test_mouse_click_focuses_tree_and_keeps_keyboard_usable(self):
        tree = Tree(tree_data=_nodes(), expanded_keys=["fruit"])
        window, runner = _mount(tree)
        try:
            row_h = tree.effective_row_height
            runner.click(120, int(row_h * 0.5))
            assert window.focus_manager.get_focused() is tree
            assert tree.selected_keys == ["fruit"]

            _press(runner, "ArrowDown")
            assert tree._focus_key == "apple"
            _press(runner, "Enter")
            assert tree.selected_keys == ["apple"]
        finally:
            runner.teardown()


class TestTreeKeyboard:
    def test_vertical_moves_and_enter_space_select(self):
        tree = Tree(tree_data=_nodes(), expanded_keys=["fruit"])
        window, runner = _mount(tree)
        try:
            window.focus_manager.request_focus(tree)
            assert tree._focus_key == "fruit"

            _press(runner, "ArrowDown")
            assert tree._focus_key == "apple"
            assert tree.selected_keys == []
            _press(runner, "Enter")
            assert tree.selected_keys == ["apple"]

            _press(runner, "ArrowDown")
            assert tree._focus_key == "banana"
            _press(runner, "Space")
            assert tree.selected_keys == ["banana"]

            _press(runner, "ArrowUp")
            assert tree._focus_key == "apple"
            _press(runner, "ArrowUp")
            _press(runner, "ArrowUp")
            assert tree._focus_key == "veg", "↑ 从首行循环到末行"
        finally:
            runner.teardown()

    def test_left_right_expand_collapse(self):
        opened = []
        tree = Tree(tree_data=_nodes(), on_expand=lambda keys, info: opened.append(info["expanded"]))
        window, runner = _mount(tree)
        try:
            window.focus_manager.request_focus(tree)
            _press(runner, "ArrowRight")
            assert tree.expanded_keys == ["fruit"]
            assert opened == [True]

            _press(runner, "ArrowRight")
            assert tree._focus_key == "apple", "已展开时 → 进入首个子节点"

            _press(runner, "ArrowLeft")
            assert tree._focus_key == "fruit"
            _press(runner, "ArrowLeft")
            assert tree.expanded_keys == []
            assert opened == [True, False]
        finally:
            runner.teardown()

    def test_multiple_mode_space_toggles_selection(self):
        tree = Tree(tree_data=_nodes(), multiple=True, expanded_keys=["fruit"])
        window, runner = _mount(tree)
        try:
            window.focus_manager.request_focus(tree)
            _press(runner, "ArrowDown")
            _press(runner, "Enter")
            assert tree.selected_keys == ["apple"]
            _press(runner, "Space")
            assert tree.selected_keys == []
        finally:
            runner.teardown()

    def test_disabled_nodes_are_skipped(self):
        tree = Tree(
            tree_data=[
                TreeNode("A", "a"),
                TreeNode("B", "b", disabled=True),
                TreeNode("C", "c"),
            ]
        )
        window, runner = _mount(tree)
        try:
            window.focus_manager.request_focus(tree)
            assert tree._focus_key == "a"
            _press(runner, "ArrowDown")
            assert tree._focus_key == "c", "禁用节点不参与键盘焦点"
        finally:
            runner.teardown()

    def test_disabled_tree_cannot_be_focused(self):
        tree = Tree(tree_data=_nodes(), disabled=True, expanded_keys=["fruit"])
        window, runner = _mount(tree)
        try:
            window.focus_manager.request_focus(tree)
            assert window.focus_manager.get_focused() is None
            _press(runner, "ArrowDown")
            _press(runner, "Enter")
            assert tree.selected_keys == []
            assert tree._focus_key is None
        finally:
            runner.teardown()

    def test_keyboard_without_focus_is_noop(self):
        tree = Tree(tree_data=_nodes(), expanded_keys=["fruit"])
        _window, runner = _mount(tree)
        try:
            runner.press_key(_KEY_CODES["ArrowDown"])
            runner.press_key(_KEY_CODES["Enter"])
            assert tree._focus_key is None
            assert tree.selected_keys == []
        finally:
            runner.teardown()


class TestTreeHitArea:
    def _tree(self, **kwargs):
        return Tree(tree_data=_nodes(), **kwargs)

    def test_arrow_hit_zone_expands_and_layout_unchanged(self):
        tree = self._tree()
        _window, runner = _mount(tree)
        try:
            width_before, height_before = tree.width, tree.height
            # 视觉箭头右缘外 8px（24 命中区外）→ 不展开，落到整行选中（不改变布局）
            runner.click(24, int(_row_center_y(tree, 0)))
            assert tree.expanded_keys == []
            assert tree.selected_keys == ["fruit"]
            assert (tree.width, tree.height) == (width_before, height_before)

            runner.pump_frame()
            # 视觉箭头 4..16，左缘外 2px（仍在 24 命中区内）→ 展开
            runner.click(2, int(_row_center_y(tree, 0)))
            assert tree.expanded_keys == ["fruit"]
            assert tree.selected_keys == ["fruit"], "箭头按键不应改变整行选中"
        finally:
            runner.teardown()

    def test_checkbox_hit_zone_expands_and_layout_unchanged(self):
        tree = self._tree(checkable=True)
        _window, runner = _mount(tree)
        try:
            width_before, height_before = tree.width, tree.height
            # antd：switcher 槽 0..24 + marginInlineEnd 4 → 勾选框视觉 28..44，中心 36
            runner.click(36, int(_row_center_y(tree, 0)))
            assert set(tree.checked_keys) == {"fruit", "apple", "banana"}

            runner.pump_frame()
            # 外扩命中区 24..48 之外（x=49）→ 不切换勾选
            runner.click(49, int(_row_center_y(tree, 0)))
            assert set(tree.checked_keys) == {"fruit", "apple", "banana"}
            assert (tree.width, tree.height) == (width_before, height_before)
        finally:
            runner.teardown()

    def test_negative_local_x_is_not_truncated_to_arrow_zone(self):
        """负局部 x 先做区域守卫：不得 int() 向零截断后误算成箭头区（AGENTS §18）。"""
        tree = self._tree()
        tree.layout(BoxConstraints.tight(300, 200))
        event = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(-3, 12))
        event.target = tree
        event.current_target = tree
        tree._handle_mouse_down(event)
        assert tree.expanded_keys == []
        assert tree.selected_keys == []
