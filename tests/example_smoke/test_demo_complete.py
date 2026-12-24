"""demo_complete 回归：能力全景、自绘标题栏与窗口内 FloatingWindow 日志浮窗。

覆盖：
1. 首页能力地图一眼可见：九个能力域卡片全部在首屏内、无需滚动；
2. 九个能力域路由全部可渲染且无警告；
3. 主窗口为无边框窗口，DragArea 自绘标题栏占满顶部并支持双击最大化；
4. App 运行时：单主窗口 + 窗口内 FloatingWindow 日志浮窗，标题栏「日志」按钮切换显隐；
5. 隐藏期间日志继续收集，浮窗自带标题栏可拖动 / 缩放，清空 / 关闭不销毁日志缓冲；
   日志按消息类型使用 ConsoleType 语义色，并在亮 / 暗主题下按当前令牌绘制；
6. 标题栏主题按钮实时切换亮 / 暗主题并联动窗口控件；
7. 表单页、响应式页、主题动效页的关键交互回归。
8. 标题栏日志图标为内置文档图标；外框直角，最大化 / 还原图标跟随窗口实际状态；
9. 日志浮窗标题栏 / 边缘具有对应光标，松手 / 离开后恢复标准箭头。
"""

import logging
import time

import pytest

from examples import demo_complete
from tiny_gui.core.events import EventType
from tiny_gui.platform.headless import HeadlessMessageLoop, HeadlessRunner
from tiny_gui.platform.window import CursorType
from tiny_gui.theme import theme_manager
from tiny_gui.ui import (
    App,
    Button,
    Card,
    Console,
    ConsoleType,
    DragArea,
    FloatingWindow,
    Icon,
    ListView,
    Menu,
    RouterView,
    RouteTransition,
    Text,
    motion_tier,
    set_motion_tier,
)
from tiny_gui.ui.display.icons import Block, Border, ConsoleSql, FileText

PAGES = [
    ("/", demo_complete.OverviewPage),
    ("/layout", demo_complete.LayoutPage),
    ("/display", demo_complete.DisplayPage),
    ("/form", demo_complete.FormPage),
    ("/navigation", demo_complete.NavigationPage),
    ("/feedback", demo_complete.FeedbackPage),
    ("/chart", demo_complete.ChartPage),
    ("/theme", demo_complete.ThemePage),
    ("/core", demo_complete.CorePage),
    ("/window", demo_complete.WindowPage),
]


def _walk(root):
    yield root
    for child in getattr(root, "all_children", []):
        yield from _walk(child)


def _find(root, cls):
    result = []
    seen = set()
    for component in _walk(root):
        if isinstance(component, cls) and id(component) not in seen:
            seen.add(id(component))
            result.append(component)
    return result


def _find_button(root, text):
    for button in _find(root, Button):
        if button.text == text:
            return button
    raise AssertionError(f"未找到按钮 {text!r}")


def _click(runner, component):
    x, y = component.get_absolute_position()
    runner.click(int(x + component.width / 2), int(y + component.height / 2))


def _scroll_to_bottom(page, runner):
    lists = _find(page, ListView)
    assert lists, "页面应使用 ListView 承载可滚动内容"
    scroll = lists[0]
    scroll.scroll_offset = scroll.max_scroll
    scroll.request_layout()
    runner.pump_frame()
    return scroll


def _warnings(caplog):
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.WARNING and "[BACKGROUND]" not in record.getMessage()
    ]


def _log_texts(window):
    return [line.text for line in window.demo_state.console._lines]


@pytest.fixture
def demo():
    previous_motion = motion_tier()
    window = demo_complete.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    router_view = _find(window, RouterView)[0]

    def navigate(path):
        window.demo_state.router.push(path)
        window.event_loop.process_events()
        runner.pump_frame()
        # 路由切换带动画：推进到落位后，页面才回到最终绘制位置供后续交互。
        _settle(window, runner)
        page = router_view.current_component
        assert page is not None, f"路由 {path} 未渲染页面"
        return page

    yield window, runner, navigate

    if motion_tier() is not previous_motion:
        set_motion_tier(previous_motion.value)
    runner.teardown()
    window.overlay_host.clear()
    window.unmount()


@pytest.fixture
def runtime_env():
    """完整运行时 headless 版：App + 主窗口（日志为窗口内 FloatingWindow）。"""
    previous_theme = theme_manager.current_theme.name
    previous_motion = motion_tier()
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    runtime = demo_complete.create_demo_runtime(app)
    main_runner = HeadlessRunner(runtime.main_window)
    main_runner.setup()
    app.attach_window(runtime.main_window)
    main_runner.pump_frame()
    try:
        yield runtime, app, main_runner
    finally:
        if runtime.main_window._platform_window is not None:
            try:
                main_runner.teardown()
            except Exception:
                pass
        if not app.is_shutdown:
            app.shutdown()
        if theme_manager.current_theme.name != previous_theme:
            theme_manager.set_theme(previous_theme)
        if motion_tier() is not previous_motion:
            set_motion_tier(previous_motion.value)


def _titlebar_buttons(window):
    titlebar = _find(window, DragArea)[0]
    return _find(titlebar, Button)


def _settle(app, *runners, frames: int = 16):
    """处理事件并推进若干帧，让路由及浮窗动效收尾。"""
    app.event_loop.process_events()
    for _ in range(frames):
        for runner in runners:
            runner.pump_frame()
        for runner in runners:
            window = getattr(runner, "window", None)
            manager = getattr(window, "animation_manager", None)
            if manager is not None:
                manager._process_frame(1.0 / 60.0)
    for runner in runners:
        runner.pump_frame()


# ============================================================================
# 能力地图 / 路由
# ============================================================================


def test_capability_map_and_routes_are_in_sync():
    assert len(demo_complete.CAPABILITIES) == 9
    assert set(demo_complete.PAGE_CLASSES) == {path for path, _ in PAGES}
    assert [cap["path"] for cap in demo_complete.CAPABILITIES] == [path for path, _ in PAGES[1:]]
    for cap in demo_complete.CAPABILITIES:
        for field in ("key", "path", "title", "tagline", "tone", "icon", "desc", "items"):
            assert cap[field], f"{cap.get('key')} 缺少 {field}"
        assert cap["path"] == "/" + cap["key"]


def test_overview_shows_all_nine_domains_without_scrolling(demo):
    window, _, _ = demo
    page = _find(window, demo_complete.OverviewPage)[0]

    cards = _find(page, Card)
    assert len(cards) == len(demo_complete.CAPABILITIES) == 9
    for card in cards:
        x, y = card.get_absolute_position()
        assert card.width > 0 and card.height > 0
        assert 0 <= x and x + card.width <= window.width + 0.5, "能力卡片不得横向溢出"
        assert 0 <= y and y + card.height <= window.height + 0.5, "能力卡片应全部位于首屏内"

    scroll = _find(page, ListView)[0]
    assert scroll.max_scroll == 0, "能力地图应一屏呈现，无需滚动才能看全"

    texts = [component.text for component in _find(page, Text) if isinstance(component.text, str)]
    assert "Tiny GUI 能力全景" in texts
    for cap in demo_complete.CAPABILITIES:
        assert cap["title"] in texts
        assert cap["tagline"] in texts


def test_sidebar_menu_lists_overview_and_every_capability(demo):
    window, _, _ = demo
    menu = _find(window, Menu)[0]
    expected_keys = ["/"] + [cap["path"] for cap in demo_complete.CAPABILITIES]
    expected_labels = ["功能总览"] + [cap["title"] for cap in demo_complete.CAPABILITIES]
    assert [item.key for item in menu.items] == expected_keys
    assert [item.label for item in menu.items] == expected_labels


@pytest.mark.parametrize("path,page_type", PAGES)
def test_every_route_renders_page(path, page_type, demo, caplog):
    _, _, navigate = demo
    caplog.clear()

    page = navigate(path)

    assert isinstance(page, page_type)
    assert page.width > 0 and page.height > 0
    assert _warnings(caplog) == []


def test_clicking_capability_card_navigates_to_its_page(demo):
    window, runner, _ = demo
    page = _find(window, demo_complete.OverviewPage)[0]
    first_card = _find(page, Card)[0]

    _click(runner, first_card)
    window.event_loop.process_events()
    runner.pump_frame()
    _settle(window, runner)

    router_view = _find(window, RouterView)[0]
    assert isinstance(router_view.current_component, demo_complete.LayoutPage)
    assert any("[路由] 切换 → /layout" in line for line in _log_texts(window))


# ============================================================================
# 路由切换动画
# ============================================================================


def test_demo_route_view_enables_builtin_slide_transition(demo):
    window, _, _ = demo
    router_view = _find(window, RouterView)[0]
    assert router_view.transition is RouteTransition.SLIDE_LEFT
    # 首屏不播过渡：初始路由已静止落位，没有遗留动画。
    assert isinstance(router_view.current_component, demo_complete.OverviewPage)
    assert router_view._transition_state is None
    assert window.animation_manager.get_active_count() == 0


def test_demo_route_switch_slides_pages_then_unmounts_old_page(demo):
    """真实导航：旧页向左退场、新页从右侧滑入；逐帧只重绘，收尾后只保留新页。"""
    window, runner, _ = demo
    router_view = _find(window, RouterView)[0]
    old = router_view.current_component
    assert isinstance(old, demo_complete.OverviewPage)
    old_layout_calls = []
    original_old_layout = old.layout

    def counting_old_layout(constraints):
        old_layout_calls.append(constraints)
        return original_old_layout(constraints)

    old.layout = counting_old_layout  # type: ignore[method-assign]

    window.demo_state.router.push("/layout")
    window.event_loop.process_events()
    runner.pump_frame()

    new = router_view.current_component
    assert isinstance(new, demo_complete.LayoutPage)
    state = router_view._transition_state
    assert state is not None and state.started
    assert state.old_component is old and state.new_component is new
    assert old._is_mounted and old._inert and old in router_view._children
    assert new._is_mounted and not new._inert
    assert window.animation_manager.get_active_count() == 2
    # 起点：旧页尚在静止位，新页位于视图右侧之外。
    assert state.old_presence.pose.dx == pytest.approx(0.0)
    assert state.new_presence.pose.dx == pytest.approx(router_view.width)
    new_layout_calls = []
    original_new_layout = new.layout

    def counting_new_layout(constraints):
        new_layout_calls.append(constraints)
        return original_new_layout(constraints)

    new.layout = counting_new_layout  # type: ignore[method-assign]

    for _ in range(3):
        window.animation_manager._process_frame(1.0 / 60.0)
        runner.pump_frame()
        state = router_view._transition_state
        assert state is not None, "三帧后过渡应仍在进行"
        old_dx = state.old_presence.pose.dx
        new_dx = state.new_presence.pose.dx
        assert -router_view.width < old_dx < 0.0, "旧页应向左退出"
        assert 0.0 < new_dx < router_view.width, "新页应从右侧向静止位靠近"
        # 动画帧只改绘制期位移：两端页面不重新布局。
        assert old_layout_calls == [] and new_layout_calls == []

    _settle(window, runner)
    assert router_view._transition_state is None
    assert router_view._children == [new]
    assert isinstance(router_view.current_component, demo_complete.LayoutPage)
    assert not old._is_mounted and new._is_mounted and not new._inert
    assert window.animation_manager.get_active_count() == 0
    assert old_layout_calls == [] and new_layout_calls == []
    assert not window._needs_layout


@pytest.mark.parametrize("tier", ["reduced", "off"])
def test_demo_route_switch_without_motion_replaces_page_immediately(demo, tier):
    """动效档位 reduced / off：不注册动画帧，直接替换到终态。"""
    window, runner, _ = demo
    router_view = _find(window, RouterView)[0]
    old = router_view.current_component
    set_motion_tier(tier)

    window.demo_state.router.push("/layout")
    window.event_loop.process_events()
    runner.pump_frame()

    new = router_view.current_component
    assert isinstance(new, demo_complete.LayoutPage)
    assert router_view._transition_state is None
    assert router_view._children == [new]
    assert not old._is_mounted and new._is_mounted
    assert window.animation_manager.get_active_count() == 0
    assert new.width > 0 and new.height > 0


# ============================================================================
# 无边框主窗口 + 自绘标题栏
# ============================================================================


def test_main_window_is_frameless_with_custom_drawn_titlebar(demo):
    window, _, _ = demo
    assert window.title_bar is False, "主窗口应隐藏系统标题栏"
    assert window.frame is True, "保留系统缩放 / 贴边分屏"
    assert window.corner_radius == 0.0, "演示外框应为直角"

    areas = _find(window, DragArea)
    assert len(areas) == 1
    titlebar = areas[0]
    x, y = titlebar.get_absolute_position()
    assert (x, y) == (0.0, 0.0)
    assert titlebar.width == window.width
    assert titlebar.height == 48

    buttons = _find(titlebar, Button)
    assert len(buttons) == 5
    # 主题图标按钮 + 「日志」按钮 + 最小化 / 最大化 / 关闭 三个图标按钮
    assert [button.text for button in buttons] == ["", "日志", "", "", ""]
    assert all(button.icon is not None and button.width > 0 and button.height > 0 for button in buttons)
    texts = [component.text for component in _find(titlebar, Text)]
    assert "Tiny GUI" in texts
    assert demo_complete.WINDOW_TITLE.split(" · ")[0] in " ".join(texts)
    assert window.demo_state._log_button is buttons[1]
    assert window.demo_state._theme_button is buttons[0]


def test_titlebar_log_button_uses_document_icon(demo):
    """标题栏日志入口用文档 / 文本图标，不再使用语义不符的 SQL 控制台图标。"""
    window, _, _ = demo
    icon = window.demo_state._log_button.icon
    assert isinstance(icon, Icon)
    assert icon.svg == FileText(size=15).svg
    assert icon.svg != ConsoleSql(size=15).svg


def test_demo_outer_frame_and_shell_surfaces_are_square(demo):
    """外框直角：窗口圆角为 0，包住整个窗口的外壳表面也不沿用主题圆角。"""
    window, _, _ = demo
    root = window.children[0]
    assert isinstance(root, demo_complete._ThemedSurface)
    assert root.border_radius == 0
    assert root.effective_border_radius == 0.0

    titlebar = _find(window, DragArea)[0]
    header_surface = titlebar._children[0]
    assert isinstance(header_surface, demo_complete._ThemedSurface)
    assert header_surface.effective_border_radius == 0.0

    # 仅外壳改直角；卡片、图标底等内嵌装饰表面仍显式使用圆角。
    hero = next(
        surface
        for surface in _find(window, demo_complete._ThemedSurface)
        if surface._gradient_tokens is not None and surface.width > 100
    )
    assert hero.effective_border_radius > 0


def test_double_clicking_titlebar_toggles_maximize(demo):
    window, runner, _ = demo
    assert window.is_maximized() is False

    runner.double_click(420, 24)
    window.event_loop.process_events()
    runner.pump_frame()
    assert window.is_maximized() is True

    time.sleep(0.55)  # 超过双击合成窗口，避免被识别为连续多击
    runner.double_click(420, 24)
    window.event_loop.process_events()
    runner.pump_frame()
    assert window.is_maximized() is False


def test_titlebar_can_be_dragged_but_buttons_stay_clickable(demo):
    window, runner, _ = demo
    state = window.demo_state
    initial_theme = theme_manager.current_theme.name

    # 标题栏空白处：DragArea 接管拖动，不应触发主题切换。
    _click(runner, state._theme_button)
    window.event_loop.process_events()
    runner.pump_frame()
    assert theme_manager.current_theme.name != initial_theme
    assert state.dark_mode() == theme_manager.current_theme.is_dark

    # 单击空白处不会切换主题或关闭窗口。
    runner.click(420, 24)
    window.event_loop.process_events()
    runner.pump_frame()
    assert theme_manager.current_theme.name != initial_theme
    assert state.main_window is window


# ============================================================================
# 单窗口运行时 + 窗口内日志浮窗（FloatingWindow）
# ============================================================================


def _log_window(runtime):
    return runtime.state.log_window


def _log_button(window, log_window):
    return next(
        button
        for button in _find(window, Button)
        if button.text == "清空" and button.logical_parent is log_window.extra
    )


def test_runtime_builds_single_frameless_window_with_floating_log(runtime_env):
    runtime, app, main_runner = runtime_env

    assert len(app.windows) == 1
    assert runtime.main_window.title == demo_complete.WINDOW_TITLE
    assert runtime.main_window.title_bar is False
    assert runtime.main_window.frame is True
    assert runtime.main_window.corner_radius == 0.0
    # 日志 Console 位于主窗口内的 FloatingWindow 中，而不是停靠在主窗口底部或第二个窗口。
    consoles = _find(runtime.main_window, Console)
    assert consoles == [runtime.state.console]
    log_window = _log_window(runtime)
    assert isinstance(log_window, FloatingWindow)
    # 首次显示前，声明式浮窗位于主窗口内容层，尚未进入浮层。
    assert log_window.parent is _find(runtime.main_window, type(log_window.parent))[0]
    assert log_window.parent not in runtime.main_window.overlay_host.layers
    assert log_window.title == "运行日志"
    assert log_window.child is not None and _find(log_window.child, Console) == [runtime.state.console]

    # 浮窗初始隐藏（尚未 adopt），但日志缓冲已记录启动日志。
    assert runtime.state.log_visible() is False
    assert log_window.visible is False
    assert not runtime.main_window.overlay_host.contains(log_window)
    assert runtime.state.log_count() >= 4
    assert any("能力全景演示已启动" in line for line in _log_texts(runtime.main_window))

    # 浮窗头部：标题 + 记录计数 + 清空操作，由 FloatingWindow 渲染关闭按钮。
    state = runtime.state
    state.show_log()
    _settle(app, main_runner)
    assert runtime.main_window.overlay_host.contains(log_window)
    assert runtime.main_window.overlays[-1] is log_window
    assert log_window.width == 480.0 and log_window.height == 320.0
    assert log_window.effective_padding == 12.0
    assert log_window.child is not None
    assert (log_window.child.offset_x, log_window.child.offset_y) == (12.0, 44.0)
    assert (state.console.offset_x, state.console.offset_y) == (0.0, 0.0)
    assert state.console.get_absolute_position() == (log_window.geometry[0] + 12.0, log_window.geometry[1] + 44.0)
    assert state.console.width == log_window.width - 24.0
    assert state.console.height == log_window.height - log_window.effective_header_height - 12.0
    assert log_window.geometry[:2] == (runtime.main_window.width - 480.0 - 24.0, 48.0 + 8.0)
    assert log_window.maximizable is False and log_window._maximize_button is None
    assert [button.text for button in _find(log_window, Button)] == ["清空"]
    texts = main_runner.pump_frame().texts()
    assert "运行日志" in texts and f"{state.log_count()} 条" in texts
    entry = runtime.main_window.overlay_host._get_entry(log_window)
    assert not entry.barrier and not entry.focus_trap and not entry.dismiss_on_outside_click

    # 日志按消息类型着色：启动 / 路由等框架事件用 primary，其余启动说明用 info；
    # 颜色交给 Console 按 type 解析（不写死 Color 快照），亮 / 暗主题切换后仍生效。
    intro = [line for line in state.console._lines if "Tiny GUI 能力全景演示已启动" in line.text]
    assert len(intro) == 1 and intro[0].type is ConsoleType.PRIMARY and intro[0].bold is True
    startup_notes = [line for line in state.console._lines if line.text.startswith("[") and "  " in line.text]
    assert len(startup_notes) == 2
    assert all(line.type is ConsoleType.INFO for line in startup_notes)
    assert any(line.type is ConsoleType.INFO and "日志浮层已显示" in line.text for line in state.console._lines)
    assert all(line.color is None for line in state.console._lines)


def test_log_window_toggle_preserves_logs_and_geometry(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    log_button = state._log_button
    assert log_button.text == "日志"
    assert getattr(log_button.type, "value", log_button.type) == "default"

    # 标题栏「日志」按钮 → 打开主窗口内的非模态日志浮窗；日志立即入缓冲。
    _click(main_runner, log_button)
    _settle(app, main_runner)
    assert runtime.main_window.overlay_host.contains(log_window)
    assert log_window.visible is True
    assert state.log_visible() is True
    assert getattr(log_button.type, "value", log_button.type) == "primary"
    assert any("日志浮层已显示" in line for line in _log_texts(runtime.main_window))
    assert len(app.windows) == 1

    # 再次点击：只隐藏浮窗，保留在层内、Console 缓冲与几何。
    geometry = log_window.geometry
    count_before = state.log_count()
    _click(main_runner, log_button)
    _settle(app, main_runner)
    assert runtime.main_window.overlay_host.contains(log_window)
    assert log_window.visible is False and log_window.geometry == geometry
    assert state.log_visible() is False
    assert getattr(log_button.type, "value", log_button.type) == "default"
    assert state.log_count() == count_before + 1
    assert len(app.windows) == 1

    # 隐藏期间日志继续写入同一 Console 缓冲。
    state.log("[测试] 浮层隐藏期间写入的日志")
    assert state.log_count() == count_before + 2
    assert state.console._lines[-1].text.endswith("[测试] 浮层隐藏期间写入的日志")

    # 第三次点击重新显示，历史日志与隐藏期间的日志仍在。
    _click(main_runner, log_button)
    _settle(app, main_runner)
    assert runtime.main_window.overlay_host.contains(log_window)
    assert log_window.visible is True and log_window.geometry == geometry
    assert any("浮层隐藏期间写入的日志" in line for line in _log_texts(runtime.main_window))

    # ESC 同样只隐藏、回写标题栏状态；再次显示复用同一浮窗并保留几何。
    lines_before = len(state.console.lines)
    state.console.request_focus()
    _settle(app, main_runner)
    assert state.console.is_focused
    main_runner.dispatch_key(EventType.KEY_DOWN, 27)
    _settle(app, main_runner)
    assert log_window.visible is False
    assert runtime.main_window.overlay_host.contains(log_window)
    assert state.log_visible() is False
    assert getattr(log_button.type, "value", log_button.type) == "default"
    assert len(state.console.lines) == lines_before + 1
    assert state.console.lines[-1].type is ConsoleType.INFO
    assert state.console.lines[-1].text.endswith("日志浮层已隐藏")
    state.show_log()
    _settle(app, main_runner)
    assert log_window.visible and log_window is _log_window(runtime)
    assert log_window.geometry == geometry


def test_log_window_header_clear(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    state.show_log()
    _settle(app, main_runner)
    assert log_window.visible
    for index in range(3):
        state.log(f"历史日志 {index}")
    assert log_window.visible
    clear_button = _log_button(runtime.main_window, log_window)

    # 点击 FloatingWindow 标题区的操作：历史行清空后只保留一条清空提示，计数同步。
    _click(main_runner, clear_button)
    main_runner.pump_frame()
    assert state.log_count() == 1
    assert len(state.console._lines) == 1
    assert state.console.lines[-1].text.endswith("[日志] 已清空历史记录")
    assert "1 条" in main_runner.pump_frame().texts()


def test_log_window_page_button_toggle(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    state.show_log()
    assert log_window.visible

    # 页面中的日志按钮与标题栏共享同一控制器。
    assert isinstance(_find(runtime.main_window, RouterView)[0].current_component, demo_complete.OverviewPage)
    state.router.push("/feedback")
    _settle(app, main_runner)
    page = _find(runtime.main_window, demo_complete.FeedbackPage)[0]
    feedback_toggle = _find_button(page, "显示 / 隐藏日志浮层")
    _scroll_to_bottom(page, main_runner)
    count_before = state.log_count()
    # 页面控件不在浮窗矩形内时可直接点击，验证下层主界面照常响应。
    assert feedback_toggle.x + feedback_toggle.width <= log_window.geometry[0]
    _click(main_runner, feedback_toggle)
    _settle(app, main_runner)
    assert state.log_count() == count_before + 1
    assert log_window.visible is False and log_window._motion.pose.opacity == 0.0
    assert state.log_visible() is False
    _click(main_runner, feedback_toggle)
    _settle(app, main_runner)
    assert log_window.visible is True
    assert state.log_visible() is True
    assert log_window is _log_window(runtime) and len(app.windows) == 1


def test_titlebar_theme_button_switches_live_theme(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    theme_button = state._theme_button
    was_dark = theme_manager.current_theme.is_dark
    log_before = state.log_count()

    _click(main_runner, theme_button)
    _settle(app, main_runner)

    assert theme_manager.current_theme.is_dark is not was_dark
    assert state.dark_mode() == theme_manager.current_theme.is_dark
    assert theme_button.icon is not None
    assert state.log_count() == log_before + 1
    assert "[主题]" in state.console._lines[-1].text

    # 再点一次恢复原主题。
    _click(main_runner, theme_button)
    _settle(app, main_runner)
    assert theme_manager.current_theme.is_dark is was_dark
    assert state.dark_mode() is was_dark


def test_titlebar_window_controls_maximize_and_minimize(runtime_env):
    runtime, app, main_runner = runtime_env
    buttons = _titlebar_buttons(runtime.main_window)
    maximize_button = buttons[3]
    minimize_button = buttons[2]
    assert runtime.main_window.is_maximized() is False

    _click(main_runner, maximize_button)
    _settle(app, main_runner)
    assert runtime.main_window.is_maximized() is True

    _click(main_runner, maximize_button)
    _settle(app, main_runner)
    assert runtime.main_window.is_maximized() is False

    _click(main_runner, minimize_button)
    _settle(app, main_runner)
    assert runtime.main_window.is_minimized() is True


def test_titlebar_close_button_exits_app_with_log_window_open(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    state.show_log()
    _settle(app, main_runner)
    assert runtime.main_window.overlay_host.contains(log_window)
    assert len(app.windows) == 1

    close_button = _titlebar_buttons(runtime.main_window)[4]
    _click(main_runner, close_button)

    assert app.is_shutdown is True
    assert len(app.windows) == 0
    assert runtime.main_window.is_open is False


def test_log_window_is_non_modal_draggable_and_resizable(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    state.show_log()
    assert runtime.main_window.overlay_host.contains(log_window)
    _settle(app, main_runner)
    start = log_window.geometry
    assert start[0] + start[2] <= runtime.main_window.width
    assert start[1] >= _titlebar_buttons(runtime.main_window)[0].height + 24
    count_before = state.log_count()

    # 点击浮窗外部（侧栏）：浮窗不关闭，下层照常响应。
    main_runner.click(30, 122)
    _settle(app, main_runner)
    assert log_window.visible and state.log_visible()
    assert not state.console.lines[-1].text.endswith("[日志] 日志浮层已隐藏")
    assert state.log_count() == count_before
    assert state.router.get_current_route().path == "/"

    # 按住标题栏空白处移动：位置跟随并夹在窗口内，不移动底层窗口。
    start_x, start_y = int(start[0] + 32), int(start[1] + 22)
    main_runner.dispatch_mouse(EventType.MOUSE_DOWN, start_x, start_y)
    main_runner.pump_frame()
    assert runtime.main_window.focus_manager.get_mouse_capture() is log_window
    main_runner.dispatch_mouse(EventType.MOUSE_MOVE, start_x - 80, start_y + 40)
    main_runner.pump_frame()
    main_runner.dispatch_mouse(EventType.MOUSE_UP, start_x - 80, start_y + 40)
    main_runner.pump_frame()
    moved = log_window.geometry
    assert moved == (start[0] - 80, start[1] + 40, *start[2:])
    assert 0 <= moved[0] <= runtime.main_window.width - moved[2]
    assert 0 <= moved[1] <= runtime.main_window.height - moved[3]
    assert len(app.windows) == 1 and runtime.main_window.is_open

    # 拖右下角缩放，Console 随新内容视口重排。
    edge_x, edge_y = int(moved[0] + moved[2] - 2), int(moved[1] + moved[3] - 2)
    main_runner.dispatch_mouse(EventType.MOUSE_DOWN, edge_x, edge_y)
    main_runner.pump_frame()
    assert log_window.is_resizing
    main_runner.dispatch_mouse(EventType.MOUSE_MOVE, edge_x + 50, edge_y + 30)
    main_runner.dispatch_mouse(EventType.MOUSE_UP, edge_x + 50, edge_y + 30)
    main_runner.pump_frame()
    resized = log_window.geometry
    assert resized == (moved[0], moved[1], moved[2] + 50, moved[3] + 30)
    assert state.console.width == resized[2] - 24.0
    assert state.console.height == resized[3] - log_window.effective_header_height - 12.0

    # 隐藏后日志继续收集；重新打开保留用户调整的几何和同一 Console。
    state.hide_log()
    _settle(app, main_runner)
    state.log("[测试] 调整浮窗后隐藏时的日志")
    state.show_log()
    _settle(app, main_runner)
    assert log_window.geometry == resized
    assert any(line.text.endswith("[测试] 调整浮窗后隐藏时的日志") for line in state.console.lines)
    assert any("调整浮窗后隐藏时的日志" in text for text in main_runner.pump_frame().texts())


def test_log_window_close_button_and_rapid_toggle(runtime_env):
    runtime, app, main_runner = runtime_env
    state = runtime.state
    log_window = _log_window(runtime)
    state.show_log()
    _settle(app, main_runner)
    _click(main_runner, log_window._button)
    _settle(app, main_runner)
    assert log_window.visible is False and state.log_visible() is False
    assert runtime.main_window.overlay_host.contains(log_window)
    assert state.console.lines[-1].text.endswith("日志浮层已隐藏")

    # 退场未完成时再次打开：同一实例应恢复可见，而不是停在淡出状态。
    state.console.request_focus()
    _settle(app, main_runner)
    main_runner.dispatch_key(EventType.KEY_DOWN, 27)
    assert state.log_visible() is False
    state.show_log()
    _settle(app, main_runner)
    assert log_window.visible and state.log_visible()
    assert log_window._motion.pose.opacity == 1.0
    assert not log_window._motion.is_animating


def test_log_window_title_and_resize_cursors_recover(runtime_env):
    """标题栏与边角各自提供对应光标；拖动 / 缩放结束或离开后恢复标准箭头。"""
    runtime, app, main_runner = runtime_env
    state = runtime.state
    window = runtime.main_window
    log_window = _log_window(runtime)
    state.show_log()
    assert isinstance(log_window, FloatingWindow) and log_window.visible
    main_runner.pump_frame()  # 首次显示先完成布局，再使用浮窗提交后的几何。
    gx, gy, gw, gh = log_window.geometry

    def current_cursor():
        return main_runner.headless_window.cursor

    start_x, start_y = int(gx + 32), int(gy + 22)
    away_x, away_y = int(gx - 24), start_y

    # 空白标题区显示 MOVE；移出浮窗恢复标准箭头。
    main_runner.move_mouse(start_x, start_y)
    main_runner.pump_frame()
    assert current_cursor() == CursorType.MOVE
    main_runner.move_mouse(away_x, away_y)
    main_runner.pump_frame()
    assert current_cursor() == CursorType.ARROW

    # 按住标题栏拖动：浮窗位置跟随，过程中保持 MOVE。
    main_runner.move_mouse(start_x, start_y)
    main_runner.dispatch_mouse(EventType.MOUSE_DOWN, start_x, start_y)
    main_runner.pump_frame()
    assert log_window.is_moving
    assert current_cursor() == CursorType.MOVE
    main_runner.dispatch_mouse(EventType.MOUSE_MOVE, start_x - 80, start_y + 40)
    main_runner.pump_frame()
    assert log_window.geometry[:2] != (gx, gy)
    assert current_cursor() == CursorType.MOVE

    # 松手：即使指针仍在标题栏上，也恢复标准箭头并释放捕获。
    main_runner.dispatch_mouse(EventType.MOUSE_UP, start_x - 80, start_y + 40)
    main_runner.pump_frame()
    assert current_cursor() == CursorType.ARROW
    assert not log_window.is_moving
    assert window.focus_manager.get_mouse_capture() is None

    # 再次在标题区移动恢复 MOVE；移出恢复箭头，位置不漂移。
    moved = log_window.geometry
    main_runner.move_mouse(int(moved[0] + 32), int(moved[1] + 22))
    main_runner.pump_frame()
    assert current_cursor() == CursorType.MOVE
    main_runner.move_mouse(away_x, away_y)
    main_runner.pump_frame()
    assert current_cursor() == CursorType.ARROW
    assert log_window.geometry == moved

    # 边角有各自的缩放手势光标，松手后同样恢复。
    for edge, offset, cursor in (
        ("right", (moved[2] - 2, 22), CursorType.SIZE_WE),
        ("bottom_right", (moved[2] - 2, moved[3] - 2), CursorType.SIZE_NWSE),
    ):
        x, y = int(moved[0] + offset[0]), int(moved[1] + offset[1])
        main_runner.move_mouse(x, y)
        main_runner.pump_frame()
        assert current_cursor() is cursor, edge
        main_runner.move_mouse(away_x, away_y)
        main_runner.pump_frame()
        assert current_cursor() is CursorType.ARROW


def _drawn_text_colors(runner):
    """当前帧所有 draw_text 的 (文本, 颜色) 列表（headless 上下文按调用参数记录）。"""
    ctx = runner.pump_frame()
    return [(call["text"], call["color"]) for call in ctx.calls if call["method"] == "draw_text"]


def test_log_messages_use_type_semantic_colors_and_follow_theme(runtime_env):
    """日志按消息类型着色：语义色随当前主题解析，切换亮 / 暗后重新取值。"""
    runtime, app, main_runner = runtime_env
    state = runtime.state
    console = state.console
    state.show_log()
    _settle(app, main_runner)

    # 触发代表性操作：主题切换（primary）、计数（info）、重置与清空（warning）、
    # 列表新增与表单保存（success）、危险删除确认（danger）。
    state.set_dark(not theme_manager.current_theme.is_dark)
    state.router.push("/form")
    _settle(app, main_runner)
    page = _find(runtime.main_window, demo_complete.FormPage)[0]
    page._on_username("演示用户")
    page._save_form()
    state.router.push("/feedback")
    _settle(app, main_runner)
    feedback = _find(runtime.main_window, demo_complete.FeedbackPage)[0]
    feedback._on_modal_cancel()
    feedback._on_popconfirm()
    state.router.push("/core")
    _settle(app, main_runner)
    core = _find(runtime.main_window, demo_complete.CorePage)[0]
    core._inc_count()
    core._reset_count()
    core._clear_items()
    state.log("[测试] 普通信息记录", type="info")
    _settle(app, main_runner)

    expected_types = {
        "[主题]": ConsoleType.PRIMARY,
        "[路由]": ConsoleType.PRIMARY,
        "能力全景演示已启动": ConsoleType.PRIMARY,
        "无边框窗口": ConsoleType.INFO,
        "[表单] 保存成功": ConsoleType.SUCCESS,
        "[反馈] Modal 已取消": ConsoleType.WARNING,
        "Popconfirm 已确认删除": ConsoleType.DANGER,
        "[响应式] count 已重置": ConsoleType.WARNING,
        "[响应式] count →": ConsoleType.INFO,
        "[控制流] 列表已清空": ConsoleType.WARNING,
        "[测试] 普通信息记录": ConsoleType.INFO,
    }
    for marker, expected in expected_types.items():
        matching = [line for line in console.lines if marker in line.text]
        assert matching, f"未找到日志 {marker!r}"
        assert all(line.type is expected for line in matching)
        # type 交给 Console 按主题解析，不在写入时固化颜色快照。
        assert all(line.color is None for line in matching)

    # 普通表单字段回显保持默认前景色（刻意不着语义色）。
    echo = next(line for line in console.lines if "[表单] 用户名" in line.text)
    assert echo.type is ConsoleType.INFO
    detail_lines = [line for line in console.lines if line.text.startswith("    用户名:")]
    assert detail_lines and all(line.type is ConsoleType.DEFAULT for line in detail_lines)

    # 实际绘制验证：清空后写入各类型代表消息（数量控制在浮层可见行数内）。
    state.clear_log()
    samples = [
        ("primary", "primary", "[演示] 主题 / 路由事件"),
        ("info", "info", "[演示] 普通操作记录"),
        ("success", "success", "[演示] 操作成功"),
        ("warning", "warning", "[演示] 注意或取消"),
        ("danger", "error", "[演示] 危险操作"),
    ]
    for kind, _token, text in samples:
        state.log(text, type=kind)
    _settle(app, main_runner)
    assert state.log_count() == len(console.lines) == 1 + len(samples)

    def assert_theme_colors(token_by_kind):
        theme = theme_manager.current_theme
        drawn = _drawn_text_colors(main_runner)
        for kind, token, text in samples:
            matching = [color for rendered, color in drawn if text in rendered]
            assert len(matching) == 1, f"{text!r} 应在当前帧绘制一次"
            assert matching[0] == getattr(theme, token), f"{kind} 应使用主题 {token} 色绘制"
            token_by_kind[kind] = matching[0]
        plain = [color for rendered, color in drawn if "已清空历史记录" in rendered]
        assert plain == [theme.info], "清空提示（info）也应由 Console 着色"
        # AntD 语义中 info 与 primary 同色；success / warning / danger(error) / 默认前景各不相混。
        assert token_by_kind["info"] == token_by_kind["primary"]
        distinct = {
            token_by_kind["primary"],
            token_by_kind["success"],
            token_by_kind["warning"],
            token_by_kind["danger"],
            theme.text_light_solid,
        }
        assert len(distinct) == 5

    # 当前主题与切换后的另一套主题下都实际绘制；同一行日志随令牌换成另一组颜色。
    first_theme = theme_manager.current_theme.name
    light_colors = {}
    assert_theme_colors(light_colors)
    state.set_dark(not theme_manager.current_theme.is_dark)
    _settle(app, main_runner)
    assert theme_manager.current_theme.name != first_theme
    dark_colors = {}
    assert_theme_colors(dark_colors)
    for kind, _token, _text in samples:
        assert dark_colors[kind] != light_colors[kind], f"{kind} 的语义色应随主题切换"


def test_titlebar_maximize_icon_follows_window_state(runtime_env):
    """最大化按钮用项目内置图标：常规态 Border 单框，最大化态 Block 叠框，恢复后还原。"""
    runtime, app, main_runner = runtime_env
    window = runtime.main_window
    maximize_button = _titlebar_buttons(window)[3]
    assert isinstance(maximize_button.icon, Icon)
    assert maximize_button.icon.svg == Border(size=14).svg
    assert maximize_button.icon.svg != Block(size=14).svg

    _click(main_runner, maximize_button)
    _settle(app, main_runner)
    assert window.is_maximized() is True
    assert maximize_button.icon is not None
    assert maximize_button.icon.svg == Block(size=14).svg
    assert maximize_button.width > 0 and maximize_button.height > 0

    _click(main_runner, maximize_button)
    _settle(app, main_runner)
    assert window.is_maximized() is False
    assert maximize_button.icon.svg == Border(size=14).svg


def test_native_window_state_event_updates_demo_maximize_icon(runtime_env):
    """非按钮触发的系统状态变化（贴边 / 快捷键）也同步标题栏图标。"""
    from tiny_gui.core.events import WindowEvent, WindowInputEvent

    runtime, app, main_runner = runtime_env
    window = runtime.main_window
    maximize_button = _titlebar_buttons(window)[3]

    # 模拟系统已完成最大化后才派发的原生状态事件。
    main_runner.headless_window.maximize()
    window.handle_event(WindowInputEvent(EventType.WINDOW_MAXIMIZE, WindowEvent(), source=window.hwnd))
    _settle(app, main_runner)
    assert maximize_button.icon.svg == Block(size=14).svg

    main_runner.headless_window.restore()
    window.handle_event(WindowInputEvent(EventType.WINDOW_RESIZE, WindowEvent(), source=window.hwnd))
    _settle(app, main_runner)
    assert maximize_button.icon.svg == Border(size=14).svg


# ============================================================================
# 页面交互回归
# ============================================================================


def test_form_page_callbacks_and_reset(demo, caplog):
    _, runner, navigate = demo
    page = navigate("/form")

    page._username_input.value = "临时用户"
    page._city_select._select_option(page._city_select.options[1])
    assert page._form_data["city"] == "上海"
    _scroll_to_bottom(page, runner)

    caplog.clear()
    _click(runner, _find_button(page, "保存表单"))
    page.get_root_window().event_loop.process_events()
    runner.pump_frame()
    assert _warnings(caplog) == []
    assert any("保存成功" in line for line in _log_texts(page.get_root_window()))

    _click(runner, _find_button(page, "重置表单"))
    page.get_root_window().event_loop.process_events()
    runner.pump_frame()
    assert _warnings(caplog) == []
    assert page._form_data["username"] == ""
    assert page._form_data["city"] is None
    assert page._form_data["hobbies"] == []
    assert page._form_data["notify"] is True
    assert page._form_data["volume"] == 60
    assert page._form_data["score"] == 3
    assert page._form_data["permissions"] == ["read"]
    assert page._username_input.value == ""
    assert page._city_select.value is None


def test_core_page_signal_memo_and_control_flow(demo):
    _, _, navigate = demo
    page = navigate("/core")
    assert "count = 0" in page._summary()

    page._inc_count()
    page._inc_count()
    assert page._count() == 2
    assert "double = count × 2 = 4" in page._summary()

    page._dec_count()
    assert page._count() == 1
    page._reset_count()
    assert page._count() == 0

    assert len(page._items()) == 3
    assert page._empty() is False
    page._add_item()
    assert len(page._items()) == 4
    page._clear_items()
    assert page._items() == []
    assert page._empty() is True


def test_theme_page_motion_tier_updates_global_policy(demo):
    window, _, navigate = demo
    previous = motion_tier()
    page = navigate("/theme")
    try:
        page._on_motion_change("reduced")
        assert motion_tier().value == "reduced"
        assert page._motion() == "reduced"
        assert any("[动效]" in line for line in _log_texts(window))
    finally:
        page._on_motion_change(previous.value)
        assert motion_tier() is previous
        assert page._motion() == previous.value
