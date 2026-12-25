"""
测试 Spin 子组件功能
"""

from lyncui.ui import Column, Window
from lyncui.ui.display.button import Button
from lyncui.ui.feedback.loading import Spin


def test_spinner_without_child():
    """测试独立使用 Spin（原有功能）"""
    spinner = Spin()
    assert spinner.child is None
    assert spinner.spinning is True


def test_spinner_with_child():
    """测试 Spin 包裹子组件"""
    button = Button(text="测试")
    spinner = Spin(child=button, spinning=False)

    assert spinner.child is not None
    assert spinner.child is button
    assert spinner.spinning is False
    assert button.parent is spinner


def test_spinner_loading_state():
    """测试 loading 状态切换"""
    button = Button(text="测试")
    spinner = Spin(child=button, spinning=False)

    assert spinner.spinning is False

    spinner.spinning = True
    assert spinner.spinning is True

    spinner.spinning = False
    assert spinner.spinning is False


def test_standalone_spinner_restarts_animation_after_hide(headless_runner):
    """回归：独立 Spin 复用（如 Button.loading 图标）隐藏后再显示必须重新注册动画。

    on_mount 只执行一次，若 spinning setter 不重启动画，第二次显示后角度会冻结。
    """
    spinner = Spin()
    win = Window(width=200, height=120, child=spinner)
    runner = headless_runner(win)
    runner.pump_frame()
    assert spinner.is_animation_active()

    spinner.spinning = False
    runner.pump_frame()
    assert not spinner.is_animation_active()
    frozen = spinner.animation_frame
    win.animation_manager._process_frame(1 / 60)
    assert spinner.animation_frame == frozen

    spinner.spinning = True
    runner.pump_frame()
    assert spinner.is_animation_active()
    win.animation_manager._process_frame(1 / 60)
    assert spinner.animation_frame != frozen


def test_standalone_spinner_stops_on_unmount_and_restarts_on_remount(headless_runner):
    spinner = Spin()
    column = Column(children=[spinner])
    win = Window(width=200, height=120, child=column)
    runner = headless_runner(win)
    runner.pump_frame()
    assert spinner.is_animation_active()

    column.remove_child(spinner)
    assert not spinner.is_animation_active()

    column.add_child(spinner)
    runner.pump_frame()
    assert spinner.is_animation_active()
    frozen = spinner.animation_frame
    win.animation_manager._process_frame(1 / 60)
    assert spinner.animation_frame != frozen


def test_spinner_overlay_opacity():
    """测试遮罩透明度设置"""
    button = Button(text="测试")
    spinner = Spin(child=button, spinning=True, overlay_opacity=0.7)

    assert spinner._overlay_opacity == 0.7


def test_spinner_preferred_size_with_child():
    """测试有子组件时的首选大小"""
    button = Button(text="测试按钮")
    spinner = Spin(child=button)

    size = spinner.get_preferred_size()
    button_size = button.get_preferred_size()
    assert size == button_size


def test_spinner_preferred_size_without_child():
    """测试无子组件时的首选大小"""
    spinner = Spin()

    size = spinner.get_preferred_size()
    expected = spinner.effective_size
    assert size == (expected, expected)


def test_spinner_hit_test_blocks_when_loading():
    """测试 loading 状态下 find_component_at 返回自身，阻止事件到达子组件"""
    button = Button(text="测试")
    button.set_bounds_internal(0, 0, 100, 30)
    spinner = Spin(child=button, spinning=True)
    spinner.set_bounds_internal(0, 0, 100, 30)

    result = spinner.find_component_at(50, 15)
    assert result is spinner


def test_spinner_hit_test_passes_when_not_loading():
    """测试非 loading 状态下 find_component_at 正常传递到子组件"""
    button = Button(text="测试")
    button.set_bounds_internal(0, 0, 100, 30)
    spinner = Spin(child=button, spinning=False)
    spinner.set_bounds_internal(0, 0, 100, 30)

    result = spinner.find_component_at(50, 15)
    assert result is button
