"""P1-A 补齐回归：Cascader / TreeSelect 清空命中 + Transfer 焦点 / 禁用。

对应审计 F-SEL-04 / F-PK-03（清空件视觉 12 → 命中 ≥24×24，视觉 / 布局不变，
disabled 不响应）与 F-TR-02 / F-TR-03 基础项（两侧列表项可聚焦 + 焦点环 +
Space 切换勾选；左右穿梭按钮命中 ≥24；组件级 disabled 只禁交互）。

约定：``expand_hit_rect`` 以视觉矩形中心外扩，视觉 12 → 命中 24（单侧 slack 6）；
测试点击点取视觉矩形外 3–5px，落在命中区内但仍远离视觉矩形。
"""

from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Cascader, Padding, Transfer, TreeSelect, Window
from lyncui.ui._component_tokens import surface_colors
from lyncui.ui._hit_area import HIT_MIN_SIZE
from lyncui.ui.display.tree import TreeNode
from lyncui.ui.form.transfer import TransferItem
from tests.ui._focus_ring_helpers import ring_calls

_SPACE = 32
_LEFT = 37
_RIGHT = 39
_DOWN = 40

_OPTIONS = [
    {"value": "zj", "label": "浙江"},
    {"value": "js", "label": "江苏"},
]

_TREE_DATA = [
    TreeNode(title="根", key="root", children=[TreeNode(title="子A", key="a")]),
    TreeNode(title="独立", key="solo"),
]


# ==================== 通用辅助 ====================


def _mount(headless_runner, component, *, width=500, height=300, x=20, y=20):
    holder = Padding(padding=(x, y, 0, 0), child=component)
    window = Window(title="T", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _center(widget):
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height / 2)


def _hover_trigger(runner, component):
    """把鼠标移入触发器：清空件仅在悬停（且有值 / allow_clear / 未禁用）时可见。"""
    runner.move_mouse(*_center(component))
    runner.pump_frame()


def _outside_right(widget, slack):
    """视觉矩形右侧外 ``slack`` px 的窗口坐标（垂直居中）。"""
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width + slack), int(ay + widget.height / 2)


def _below(widget, slack):
    """视觉矩形下方外 ``slack`` px 的窗口坐标（水平居中）。"""
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height + slack)


def _items(*keys):
    return [TransferItem(key=key, title=f"选项{key}") for key in keys]


def _mount_transfer(headless_runner, data_source=None, **kwargs):
    calls = []
    transfer = Transfer(
        data_source=_items("1", "2") if data_source is None else data_source,
        on_change=lambda keys, direction, moved: calls.append((keys, direction, moved)),
        **kwargs,
    )
    window, runner = _mount(headless_runner, transfer)
    return window, runner, transfer, calls


def _row_point(transfer, side, index):
    """某侧第 ``index`` 行中心（窗口坐标；行使用 data_source 顺序索引）。"""
    geo = transfer._panel_geometry()
    ax, ay = transfer.get_absolute_position()
    x = geo.panel_w / 2 if side == "left" else geo.panel_w + geo.gap_w + geo.panel_w / 2
    y = geo.header_h + index * geo.item_h + geo.item_h / 2
    return int(ax + x), int(ay + y)


def _button_point(transfer, index=0, dx=0.0):
    """穿梭按钮中心（窗口坐标）；``dx`` 为相对按钮区中线的横向偏移。"""
    geo = transfer._panel_geometry()
    ax, ay = transfer.get_absolute_position()
    gap_center = geo.panel_w + geo.gap_w / 2
    y = transfer.height / 2 - 32 + index * 36 + 14
    return int(ax + gap_center + dx), int(ay + y)


def _ring_rectangles(ctx):
    """本帧统一焦点环的描边调用（2px / 10% primary，alpha == FOCUS_RING_ALPHA）。"""
    return ring_calls(ctx.calls)


# ==================== Cascader 清空命中 ====================


class TestCascaderClearHit:
    def test_clear_hit_rect_expands_to_min_size(self):
        c = Cascader(options=_OPTIONS, value=["zj"], allow_clear=True)
        c._hovered = True
        c._sync_clear_visibility()
        c.layout(BoxConstraints(0, 300, 0, 300))
        icon = c._clear_icon
        x, y, w, h = c._clear_hit_rect()

        assert (w, h) == (HIT_MIN_SIZE, HIT_MIN_SIZE)
        assert (x, y) == (icon.offset_x - (HIT_MIN_SIZE - icon.width) / 2,
                          icon.offset_y - (HIT_MIN_SIZE - icon.height) / 2)

    def test_click_outside_visual_still_clears(self, headless_runner):
        changes = []
        c = Cascader(
            options=_OPTIONS,
            value=["zj"],
            allow_clear=True,
            on_change=lambda value, options: changes.append(value),
        )
        _window, runner = _mount(headless_runner, c)
        _hover_trigger(runner, c)
        icon = c._clear_icon
        assert icon.visible is True
        layout_size = (c.width, c.height)

        # 视觉 12 → 命中 24：右侧外 4px 仍命中
        runner.click(*_outside_right(icon, 4))
        runner.pump_frame()

        assert c.value is None
        assert changes == [None]
        assert (c.width, c.height) == layout_size

    def test_far_click_does_not_clear(self, headless_runner):
        c = Cascader(options=_OPTIONS, value=["zj"], allow_clear=True)
        _window, runner = _mount(headless_runner, c)
        _hover_trigger(runner, c)
        icon = c._clear_icon
        assert icon.visible is True
        ax, ay = icon.get_absolute_position()

        # 远端（触发器内、清空件命中区外）不触发清空
        runner.click(int(ax) - 80, int(ay + icon.height / 2))
        runner.pump_frame()

        assert c.value == ["zj"]

    def test_click_below_visual_still_clears(self, headless_runner):
        """命中矩形以视觉中心外扩：垂直方向外 4px 同样命中。"""
        c = Cascader(options=_OPTIONS, value=["zj"], allow_clear=True)
        _window, runner = _mount(headless_runner, c)
        _hover_trigger(runner, c)
        icon = c._clear_icon
        assert icon.visible is True

        runner.click(*_below(icon, 4))
        runner.pump_frame()

        assert c.value is None

    def test_disabled_does_not_clear(self, headless_runner):
        changes = []
        c = Cascader(
            options=_OPTIONS,
            value=["zj"],
            allow_clear=True,
            disabled=True,
            on_change=lambda value, options: changes.append(value),
        )
        _window, runner = _mount(headless_runner, c)
        _hover_trigger(runner, c)
        assert c._clear_icon.visible is False

        # 禁用时清空件不显示、命中测试直接返回 None
        runner.click(c.width - 40, int(c.height / 2))
        runner.pump_frame()

        assert c.value == ["zj"]
        assert changes == []


# ==================== TreeSelect 清空命中 ====================


class TestTreeSelectClearHit:
    def test_clear_hit_rect_expands_to_min_size(self):
        ts = TreeSelect(tree_data=_TREE_DATA, value="a", allow_clear=True)
        ts._hovered = True
        ts._sync_clear_visibility()
        ts.layout(BoxConstraints(0, 300, 0, 300))
        icon = ts._clear_icon
        x, y, w, h = ts._clear_hit_rect()

        assert (w, h) == (HIT_MIN_SIZE, HIT_MIN_SIZE)
        assert (x, y) == (icon.offset_x - (HIT_MIN_SIZE - icon.width) / 2,
                          icon.offset_y - (HIT_MIN_SIZE - icon.height) / 2)

    def test_click_outside_visual_still_clears(self, headless_runner):
        changes = []
        ts = TreeSelect(
            tree_data=_TREE_DATA,
            value="a",
            allow_clear=True,
            on_change=lambda value, nodes: changes.append(value),
        )
        _window, runner = _mount(headless_runner, ts)
        _hover_trigger(runner, ts)
        icon = ts._clear_icon
        assert icon.visible is True
        layout_size = (ts.width, ts.height)

        runner.click(*_outside_right(icon, 4))
        runner.pump_frame()

        assert ts.value is None
        assert changes == [None]
        assert (ts.width, ts.height) == layout_size

    def test_far_click_does_not_clear(self, headless_runner):
        ts = TreeSelect(tree_data=_TREE_DATA, value="a", allow_clear=True)
        _window, runner = _mount(headless_runner, ts)
        _hover_trigger(runner, ts)
        icon = ts._clear_icon
        assert icon.visible is True
        ax, ay = icon.get_absolute_position()

        runner.click(int(ax) - 80, int(ay + icon.height / 2))
        runner.pump_frame()

        assert ts.value == "a"

    def test_click_below_visual_still_clears(self, headless_runner):
        """命中矩形以视觉中心外扩：垂直方向外 4px 同样命中。"""
        ts = TreeSelect(tree_data=_TREE_DATA, value="a", allow_clear=True)
        _window, runner = _mount(headless_runner, ts)
        _hover_trigger(runner, ts)
        icon = ts._clear_icon
        assert icon.visible is True

        runner.click(*_below(icon, 4))
        runner.pump_frame()

        assert ts.value is None

    def test_disabled_does_not_clear(self, headless_runner):
        changes = []
        ts = TreeSelect(
            tree_data=_TREE_DATA,
            value="a",
            allow_clear=True,
            disabled=True,
            on_change=lambda value, nodes: changes.append(value),
        )
        _window, runner = _mount(headless_runner, ts)
        _hover_trigger(runner, ts)
        assert ts._clear_icon.visible is False

        runner.click(ts.width - 40, int(ts.height / 2))
        runner.pump_frame()

        assert ts.value == "a"
        assert changes == []


# ==================== Transfer 焦点 / 键盘 ====================


class TestTransferFocus:
    def test_registers_and_unregisters_focus(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner)
        assert transfer in window.focus_manager._focusable_components

        transfer.parent.remove_child(transfer)
        runner.pump_frame()
        assert transfer not in window.focus_manager._focusable_components

    def test_focus_ring_only_when_focused(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner)
        assert _ring_rectangles(runner.pump_frame()) == []

        window.focus_manager.request_focus(transfer)
        assert len(_ring_rectangles(runner.pump_frame())) == 1

        window.focus_manager.clear_focus()
        assert _ring_rectangles(runner.pump_frame()) == []

    def test_no_focus_ring_without_items(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner, data_source=[])
        window.focus_manager.request_focus(transfer)
        assert _ring_rectangles(runner.pump_frame()) == []

    def test_click_item_requests_focus_and_toggles(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner)
        runner.click(*_row_point(transfer, "left", 0))
        runner.pump_frame()

        assert window.focus_manager.get_focused_component() is transfer
        assert transfer._left_checked == {"1"}
        # 鼠标点击同步 roving 焦点；focus-visible 语义下指针模态不画焦点环
        assert transfer._focus_side == "left"
        assert transfer._focus_index == 0
        assert _ring_rectangles(runner.pump_frame()) == []

        # 任一键盘输入切回键盘模态后，焦点环恢复
        runner.press_key(_SPACE)
        assert len(_ring_rectangles(runner.pump_frame())) == 1

    def test_click_right_item_focuses_right_side(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner, target_keys=["1"])
        # 右侧仅「选项1」：两侧列表都可聚焦 / 勾选
        runner.click(*_row_point(transfer, "right", 0))
        runner.pump_frame()

        assert window.focus_manager.get_focused_component() is transfer
        assert transfer._focus_side == "right"
        assert transfer._right_checked == {"1"}


class TestTransferKeyboard:
    def test_space_toggles_checked(self, headless_runner):
        window, runner, transfer, calls = _mount_transfer(headless_runner)
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()

        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == {"1"}

        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == set()
        # 勾选变化不是穿梭：on_change 语义不变（仅移动时回调）
        assert calls == []

    def test_space_then_shuttle_button_emits_on_change(self, headless_runner):
        window, runner, transfer, calls = _mount_transfer(headless_runner)
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()

        runner.press_key(_SPACE)
        runner.pump_frame()
        runner.click(*_button_point(transfer))
        runner.pump_frame()

        assert calls == [(["1"], "right", ["1"])]
        assert transfer.target_keys == ["1"]

    def test_arrow_keys_move_roving_focus(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(
            headless_runner, data_source=_items("1", "2"), target_keys=["1"]
        )
        # 左侧仅「选项2」，右侧仅「选项1」：←→ 切换侧，↑↓ 在侧内移动
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()
        assert transfer._focus_side == "left"
        assert transfer._focus_index == 0

        runner.press_key(_RIGHT)
        runner.pump_frame()
        assert transfer._focus_side == "right"

        runner.press_key(_LEFT)
        runner.pump_frame()
        assert transfer._focus_side == "left"

    def test_space_skips_disabled_item(self, headless_runner):
        data = [
            TransferItem(key="1", title="禁用项", disabled=True),
            TransferItem(key="2", title="可用项"),
        ]
        window, runner, transfer, _calls = _mount_transfer(headless_runner, data_source=data)
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()

        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == set()

        runner.press_key(_DOWN)
        runner.pump_frame()
        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == {"2"}


# ==================== Transfer 穿梭按钮命中 ====================


class TestTransferButtonHit:
    def test_shuttle_button_hit_extends_beyond_visual(self, headless_runner):
        _window, runner, transfer, calls = _mount_transfer(headless_runner)
        transfer._left_checked = {"1"}
        runner.pump_frame()

        # 视觉按钮 28（半宽 14）；命中半宽 20：视觉右侧外 4px 仍命中
        runner.click(*_button_point(transfer, dx=16))
        runner.pump_frame()

        assert calls == [(["1"], "right", ["1"])]
        assert transfer.target_keys == ["1"]

    def test_shuttle_button_far_point_does_not_move(self, headless_runner):
        _window, runner, transfer, calls = _mount_transfer(headless_runner)
        transfer._left_checked = {"1"}
        runner.pump_frame()

        # 命中区外（按钮中线右侧 30px）不触发穿梭
        runner.click(*_button_point(transfer, dx=30))
        runner.pump_frame()

        assert calls == []
        assert transfer.target_keys == []


# ==================== Transfer disabled ====================


class TestTransferDisabled:
    def test_disabled_ignores_item_and_button(self, headless_runner):
        _window, runner, transfer, calls = _mount_transfer(headless_runner)
        transfer._left_checked = {"1"}
        runner.move_mouse(*_row_point(transfer, "left", 1))
        runner.pump_frame()
        assert runner.headless_window.cursor == CursorType.HAND

        transfer.disabled = True
        runner.pump_frame()
        # 光标复位：禁用后不再保持手型
        assert runner.headless_window.cursor == CursorType.ARROW

        # 列表项点击不响应（保持禁用前的勾选）
        runner.click(*_row_point(transfer, "left", 1))
        runner.pump_frame()
        assert transfer._left_checked == {"1"}

        # 穿梭按钮不响应
        runner.click(*_button_point(transfer))
        runner.pump_frame()
        assert calls == []
        assert transfer.target_keys == []

    def test_disabled_component_not_focusable(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner, disabled=True)
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()

        assert window.focus_manager.get_focused_component() is not transfer
        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == set()

    def test_disabled_does_not_respond_to_space_after_losing_interaction(self, headless_runner):
        window, runner, transfer, _calls = _mount_transfer(headless_runner)
        window.focus_manager.request_focus(transfer)
        runner.pump_frame()

        transfer.disabled = True
        runner.press_key(_SPACE)
        runner.pump_frame()
        assert transfer._left_checked == set()

    def test_disabled_keeps_selected_semantic_colors(self, headless_runner):
        _window, runner, transfer, _calls = _mount_transfer(headless_runner)
        transfer._left_checked = {"1"}
        theme = theme_manager.current_theme
        selected_bg = surface_colors(theme).bg

        ctx = runner.pump_frame()
        # antd：选中语义只由底色表达，文字色仍为 colorText
        assert any(
            call["method"] == "draw_rectangle" and call["fill"] == selected_bg for call in ctx.calls
        )
        assert any(
            call["method"] == "draw_text" and call["text"] == "选项1" and call["color"] == theme.text
            for call in ctx.calls
        )

        # disabled 只禁交互，不覆盖选中语义色（AGENTS §6 / §10）
        transfer.disabled = True
        ctx = runner.pump_frame()
        assert any(
            call["method"] == "draw_rectangle" and call["fill"] == selected_bg for call in ctx.calls
        )
        assert any(
            call["method"] == "draw_text" and call["text"] == "选项1" and call["color"] == theme.text
            for call in ctx.calls
        )

