"""Fullscreen 可见退出入口 + 焦点协议回归（P1-B 浮层键盘协议 B / F-LO-13 / F-LO-14）。

覆盖：

- **可见退出 affordance**（F-LO-13）：激活后右上角存在可点击 / 可聚焦的关闭件
  （Svg 图标绘制、主题 token 上色、命中区 ≥24×24、位置取主题间距 token）；
  未激活时不渲染 / 不可命中；
- **退出路径**：点击退出按钮 / ESC / Enter（焦点在退出按钮）均可退出；
- **焦点协议**（F-LO-14，对齐 Modal 协议）：打开时焦点进入退出按钮，退出
  fade 结束后归还打开前的组件；打开前无焦点则退出后清空。

均为 headless 测试（``HeadlessRunner``）。
"""

import pytest

from tiny_gui.core.events import EventType
from tiny_gui.theme import theme_manager
from tiny_gui.ui import Button, Fullscreen, Text, Window
from tiny_gui.ui._metrics import resolve_component_tokens

_ENTER, _ESCAPE = 13, 27


# ==================== 公共辅助 ====================


def _mount(headless_runner):
    trigger = Button(text="打开全屏")
    window = Window(title="fs", width=800, height=600, children=[trigger])
    runner = headless_runner(window)
    runner.pump_frame()
    fullscreen = Fullscreen(child=Text(text="全屏内容"))
    window.add_child(fullscreen)
    runner.pump_frame()
    return runner, window, trigger, fullscreen


def _advance(window, seconds: float) -> None:
    """按 60fps 手动推进窗口动画管理器（确定性帧驱动）。"""
    for _ in range(max(1, int(round(seconds * 60)))):
        window.animation_manager._process_frame(1.0 / 60.0)


def _close_center(fullscreen) -> tuple:
    button = fullscreen.close_button
    assert button is not None
    abs_x, abs_y = button.get_absolute_position()
    return (int(abs_x + button.width / 2), int(abs_y + button.height / 2))


def _show(runner, window, fullscreen) -> None:
    fullscreen.show()
    runner.pump_frame()


# ==================== 可见退出按钮 ====================


class TestFullscreenExitButton:
    def test_exit_button_visible_and_painted_when_active(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        button = fullscreen.close_button
        assert button is not None
        assert button.visible is False

        _show(runner, window, fullscreen)
        assert fullscreen.active is True
        assert button.visible is True
        assert button.width > 0 and button.height > 0
        # 可聚焦（Icon 可点击态：挂载即注册 FocusManager）
        assert button in window.focus_manager._focusable_components
        # 已绘制：关闭件 Svg 至少产生一次路径绘制
        ctx = runner.pump_frame()
        assert ctx.find_calls("draw_path")

    def test_exit_button_hit_area_at_least_24(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        button = fullscreen.close_button
        assert button is not None
        hit_x, hit_y, hit_w, hit_h = button._hit_rect()
        assert hit_w >= 24 and hit_h >= 24
        # 视觉尺寸不因命中扩展而改变（取 Fullscreen 自己的 close_size token）
        assert button.width == pytest.approx(
            float(resolve_component_tokens("Fullscreen")["close_size"])
        )

    def test_exit_button_placed_in_corner_with_theme_tokens(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        button = fullscreen.close_button
        assert button is not None
        margin = float(theme_manager.current_theme.spacing_md)
        assert fullscreen.width - button.offset_x - button.width == pytest.approx(margin)
        assert button.offset_y == pytest.approx(margin)

    def test_hidden_when_inactive(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        _show(runner, window, fullscreen)  # 幂等
        fullscreen.exit()
        button = fullscreen.close_button
        assert button is not None
        assert button.visible is False
        # 非激活态命中 / 渲染均不出现关闭件
        assert window.find_component_at(790, 10) is not button
        ctx = runner.pump_frame()
        assert ctx.find_calls("draw_path") == []

    def test_exit_button_hit_resolves_to_button(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        x, y = _close_center(fullscreen)
        assert window.find_component_at(x, y) is fullscreen.close_button


# ==================== 退出路径 ====================


class TestFullscreenExitPaths:
    def test_click_exit_button_exits(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        x, y = _close_center(fullscreen)

        runner.click(x, y)

        assert fullscreen.active is False

    def test_escape_exits(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        assert window.focus_manager.get_focused() is fullscreen.close_button

        runner.dispatch_key(EventType.KEY_DOWN, _ESCAPE)

        assert fullscreen.active is False

    def test_enter_on_focused_exit_button_exits(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        assert window.focus_manager.get_focused() is fullscreen.close_button

        runner.dispatch_key(EventType.KEY_DOWN, _ENTER)

        assert fullscreen.active is False

    def test_disabled_blocks_exit_button(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        _show(runner, window, fullscreen)
        fullscreen.disabled = True
        x, y = _close_center(fullscreen)

        runner.click(x, y)

        assert fullscreen.active is True


# ==================== 焦点协议 ====================


class TestFullscreenFocusProtocol:
    def test_focus_moves_into_exit_button_on_open(self, headless_runner):
        runner, window, trigger, fullscreen = _mount(headless_runner)
        window.focus_manager.request_focus(trigger)
        assert window.focus_manager.get_focused() is trigger

        _show(runner, window, fullscreen)

        assert window.focus_manager.get_focused() is fullscreen.close_button

    def test_focus_restored_to_previous_component_on_exit(self, headless_runner):
        runner, window, trigger, fullscreen = _mount(headless_runner)
        window.focus_manager.request_focus(trigger)
        _show(runner, window, fullscreen)
        # 焦点已进入全屏退出按钮
        assert window.focus_manager.get_focused() is fullscreen.close_button

        fullscreen.exit()
        _advance(window, 0.5)  # fade 结束（退场收尾才归还焦点）

        assert fullscreen.visible is False
        assert window.focus_manager.get_focused() is trigger

    def test_focus_cleared_when_no_previous_focus(self, headless_runner):
        runner, window, _trigger, fullscreen = _mount(headless_runner)
        assert window.focus_manager.get_focused() is None

        _show(runner, window, fullscreen)
        assert window.focus_manager.get_focused() is fullscreen.close_button

        fullscreen.exit()
        _advance(window, 0.5)

        assert window.focus_manager.get_focused() is None

    def test_focus_restored_also_on_reenter_cycle(self, headless_runner):
        runner, window, trigger, fullscreen = _mount(headless_runner)
        window.focus_manager.request_focus(trigger)

        _show(runner, window, fullscreen)
        fullscreen.exit()
        _advance(window, 0.5)
        assert window.focus_manager.get_focused() is trigger

        # 再次打开：焦点重新进入退出按钮；退出后仍归还同一触发器
        _show(runner, window, fullscreen)
        assert window.focus_manager.get_focused() is fullscreen.close_button
        fullscreen.exit()
        _advance(window, 0.5)
        assert window.focus_manager.get_focused() is trigger


    def test_declarative_active_focus_enters_after_layout(self, headless_runner):
        """构造期 active=True（声明式）：挂载 / 布局帧后补齐初始焦点进入。"""
        trigger = Button(text="触发")
        window = Window(title="fs-decl", width=800, height=600, children=[trigger])
        runner = headless_runner(window)
        runner.pump_frame()
        window.focus_manager.request_focus(trigger)

        fullscreen = Fullscreen(child=Text(text="全屏内容"), active=True)
        window.add_child(fullscreen)
        runner.pump_frame()

        assert fullscreen.active is True
        assert window.overlay_host.is_overlay_component(fullscreen)
        assert window.focus_manager.get_focused() is fullscreen.close_button

        fullscreen.exit()
        _advance(window, 0.5)
        assert window.focus_manager.get_focused() is trigger


class TestFullscreenInlineFocusFallback:
    """内联路径（挂到内容区后直接 ``enter()``）同样有焦点进入 / 归还。"""

    @staticmethod
    def _mount_inline(headless_runner):
        trigger = Button(text="进入全屏")
        window = Window(title="fs-inline", width=800, height=600, children=[trigger])
        runner = headless_runner(window)
        runner.pump_frame()
        fullscreen = Fullscreen(child=Text(text="全屏内容"))
        window.add_child(fullscreen)  # 内容区（未采用到 fullscreen 层）
        runner.pump_frame()
        return runner, window, trigger, fullscreen

    def test_enter_focuses_exit_button_and_exit_restores(self, headless_runner):
        runner, window, trigger, fullscreen = self._mount_inline(headless_runner)
        window.focus_manager.request_focus(trigger)
        assert window.focus_manager.get_focused() is trigger

        fullscreen.enter()
        runner.pump_frame()
        assert fullscreen.active is True
        assert window.focus_manager.get_focused() is fullscreen.close_button

        fullscreen.exit()
        _advance(window, 0.5)
        assert window.focus_manager.get_focused() is trigger
