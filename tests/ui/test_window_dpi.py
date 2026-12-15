"""DPI 变化的 UI 层回归：回调可覆盖建议尺寸且仅影响最终一帧。"""

from tiny_gui.core.events import DpiChangedEvent, DpiChangedInputEvent, EventType
from tiny_gui.ui import Text, Window


def test_dpi_changed_callback_can_override_suggested_size(headless_runner):
    calls = []
    sizes = []
    win = Window(
        title="T",
        width=400,
        height=300,
        child=Text("hi"),
        on_dpi_changed=lambda old, new, scale: calls.append((old, new, scale)),
        on_resize=lambda nw, nh, ow, oh: sizes.append((nw, nh, ow, oh)),
    )
    runner = headless_runner(win, dpi_scale=1.0)
    runner.pump_frame()

    def change_dpi(old, new, scale):
        win.resize(640, 480)

    win.on_dpi_changed = change_dpi

    # 直接以 DPI_CHANGED 驱动（等价 Windows 平台合并后的单事件路径）
    event = DpiChangedInputEvent(
        EventType.DPI_CHANGED,
        DpiChangedEvent(old_dpi=96, new_dpi=192, scale=2.0, width=800, height=600),
        source=win.hwnd,
    )
    win.handle_event(event)
    runner.pump_frame()

    assert (win.width, win.height) == (640, 480)
    assert sizes and sizes[-1][:2] == (640, 480)
