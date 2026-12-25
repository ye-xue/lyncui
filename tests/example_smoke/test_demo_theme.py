"""E10c：demo_theme 的主题注册、overrides/components、校验与 compact 切换。"""

from examples.core import demo_theme
from lyncui.core import Color
from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import generate_palette, theme_manager
from lyncui.ui import Button, Text


def _click(window, runner, text):
    stack = [window]
    while stack:
        node = stack.pop()
        if isinstance(node, Button) and node.text == text:
            node.on_click(None)
            runner.pump_frame()
            return
        stack.extend(getattr(node, "_children", []))
    raise AssertionError(f"button {text!r} not found")


def _collect_text(window):
    labels = []
    stack = [window]
    while stack:
        node = stack.pop()
        if isinstance(node, Text):
            labels.append(node.text)
        stack.extend(getattr(node, "_children", []))
    return labels


def _open_demo():
    window = demo_theme.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _close(window, runner):
    window.overlay_host.clear()
    window.unmount()
    runner.teardown()


def test_custom_theme_applies_full_seeds_and_component_overrides():
    window, runner = _open_demo()
    try:
        _click(window, runner, "自定义海洋主题（全量种子）")

        theme = theme_manager.current_theme
        assert theme.name == demo_theme.CUSTOM_THEME_NAME
        assert theme.primary == Color.from_hex("#0EA5E9")
        assert theme.primary_bg == generate_palette("#0EA5E9")[1]
        # overrides：派生后的最终覆盖
        assert theme.border_radius == 10
        assert theme.border_radius_sm == 8
        assert theme.bg_container == Color.from_hex("#F1F5F9")
        assert theme.text_secondary == Color.from_hex("#475569")
        # 尺寸 / 排版 / 间距种子
        assert theme.font_size_base == 16
        assert theme.height_small == 28
        assert theme.height_default == 36
        assert theme.height_large == 44
        assert theme.spacing_xxs == 6
        # components 组件级覆盖
        assert theme.components["Button"]["height"] == 38
        assert theme.components["Button"]["padding_x"] == 18
        assert theme.components["Tag"]["height"] == 24
        assert theme.components["Tag"]["close_size"] == 12
        assert theme.components["Alert"]["bg"] == "#F5F3FF"

        labels = _collect_text(window)
        assert any(demo_theme.CUSTOM_THEME_NAME in label for label in labels)

        _click(window, runner, "内置 light")
        assert theme_manager.current_theme.name == "light"
    finally:
        _close(window, runner)


def test_custom_dark_theme_derives_dark_variants():
    window, runner = _open_demo()
    try:
        _click(window, runner, "自定义暗色主题（is_dark）")

        theme = theme_manager.current_theme
        assert theme.name == demo_theme.CUSTOM_DARK_THEME_NAME
        assert theme.is_dark
        assert theme.bg_container == Color.from_hex("#111C2E")
        assert theme.text_secondary == Color.from_hex("#94A3B8")
        # darkAlgorithm：primary_bg 使用 primaryBorder 系列
        assert theme.primary_bg == generate_palette("#0EA5E9", is_dark=True)[3]
        assert theme.components["Alert"]["title"] == "#C4B5FD"
        assert any(demo_theme.CUSTOM_DARK_THEME_NAME in label for label in _collect_text(window))
    finally:
        _close(window, runner)


def test_overrides_do_not_recompute_derived_tokens():
    window, runner = _open_demo()
    try:
        _click(window, runner, "overrides 陷阱（primary 不重算）")

        theme = theme_manager.current_theme
        assert theme.name == demo_theme.OVERRIDE_THEME_NAME
        assert theme.primary == Color.from_hex("#7C3AED")
        assert theme.primary_bg == generate_palette("#0EA5E9")[1]
        assert theme.primary_bg != generate_palette("#7C3AED")[1]
    finally:
        _close(window, runner)


def test_invalid_component_override_reports_value_error():
    window, runner = _open_demo()
    try:
        _click(window, runner, "内置 light")
        _click(window, runner, "非法覆盖 → ValueError")

        labels = _collect_text(window)
        assert any("ValueError" in label and "bogus" in label for label in labels)
        assert theme_manager.current_theme.name == "light"
    finally:
        _close(window, runner)


def test_compact_light_and_dark_switch_applies_density():
    window, runner = _open_demo()
    try:
        _click(window, runner, "紧凑 light")
        theme = theme_manager.current_theme
        assert theme.name == "light-compact"
        assert theme.compact and not theme.is_dark
        assert theme.font_size_base == 12
        assert (theme.height_small, theme.height_default, theme.height_large) == (21, 28, 35)
        assert any("light-compact" in label for label in _collect_text(window))

        _click(window, runner, "紧凑 dark")
        theme = theme_manager.current_theme
        assert theme.name == "dark-compact"
        assert theme.is_dark and theme.compact
        assert theme.bg_container == Color.from_hex("#141414")
        assert theme.bg_elevated == Color.from_hex("#1F1F1F")
        assert any("dark-compact" in label for label in _collect_text(window))

        _click(window, runner, "内置 light")
        assert theme_manager.current_theme.name == "light"
        assert theme_manager.current_theme.bg_container == Color.from_hex("#FFFFFF")
    finally:
        _close(window, runner)
