"""E6：demo_responsive 的 MediaQueryPanel 通过 MediaQuery.of() 同步尺寸与断点标签。"""

from examples.layouts import demo_responsive
from lyncui.platform.headless import HeadlessRunner


def _texts(root):
    stack = [root]
    while stack:
        node = stack.pop()
        text = getattr(node, "text", None)
        if isinstance(text, str):
            yield text
        stack.extend(getattr(node, "_children", []))


def test_media_query_panel_tracks_resize():
    window = demo_responsive.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()

    try:
        runner.pump_frame()
        texts = list(_texts(window))
        assert "900 × 900 px" in texts
        assert "Tablet" in texts  # 900px 落在 768~992 平板区间

        runner.resize(500, 700)
        runner.pump_frame()
        texts = list(_texts(window))
        assert "500 × 700 px" in texts
        assert "Mobile" in texts

        runner.resize(1300, 800)
        runner.pump_frame()
        texts = list(_texts(window))
        assert "1300 × 800 px" in texts
        assert "Large Desktop" in texts
    finally:
        window.overlay_host.clear()
        window.unmount()
        runner.teardown()
