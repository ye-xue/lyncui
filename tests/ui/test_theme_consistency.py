# -*- coding: utf-8 -*-
"""主题一致性回归测试

覆盖 Ant Design 化改造的关键修复：
1. Window 注册 theme_manager 监听，set_theme 后强制重绘（主题切换响应）
2. Table 单元格渲染不再崩溃（border_secondaryer 拼写修复）
3. Modal ERROR 图标颜色 = error（类型 token 映射修复）
4. 组件默认色随主题切换动态解析（effective_xxx）
"""

from lyncui.theme import theme_manager
from lyncui.ui import Button, Text, Window
from lyncui.ui.display import Tag
from lyncui.ui.enums import ButtonType
from lyncui.ui.feedback.dialog import ModalType
from lyncui.ui.form import Checkbox, Rate, Slider, Switch


class TestThemeSwitchReactivity:
    """Window 注册主题监听：set_theme 后重绘 + 清缓存"""

    def test_window_registers_listener(self):
        win = Window(title="Test", width=400, height=300)
        try:
            assert win._on_theme_changed in theme_manager._listeners
        finally:
            theme_manager.remove_listener(win._on_theme_changed)

    def test_window_theme_switch_yields_new_bg_color(self):
        win = Window(title="Test", width=400, height=300)
        original_theme = theme_manager.current_theme
        try:
            light_bg = win._get_bg_color()
            win.request_repaint = lambda: setattr(win, "_repaint_called", True)
            theme_manager.set_theme("dark")
            assert win._needs_layout is True
            assert getattr(win, "_repaint_called", False) is True
            assert win._get_bg_color() == theme_manager.current_theme.bg_container
            assert win._get_bg_color() != light_bg
        finally:
            theme_manager.set_theme(original_theme.name)
            theme_manager.remove_listener(win._on_theme_changed)

    def test_window_removes_listener_on_close(self):
        win = Window(title="Test", width=400, height=300)
        assert win._on_theme_changed in theme_manager._listeners
        win._platform_window = object()  # close() 需要 platform_window 非 None
        try:
            win.close()
        except Exception:
            # close() 依赖平台资源，若中途失败仍验证监听移除
            pass
        assert win._on_theme_changed not in theme_manager._listeners


class TestEffectiveColorDynamic:
    """默认色随主题切换动态解析（不再冻结在 import 时）"""

    def test_button_effective_color_follows_theme(self):
        btn = Button(text="x", type=ButtonType.PRIMARY)
        assert btn.effective_color == theme_manager.current_theme.primary

    def test_text_default_color_is_text_token(self):
        t = Text(text="hello")
        # AntD 语义：Text 默认色 = colorText
        assert t.effective_color == theme_manager.current_theme.text

    def test_tag_preset_uses_antd_map_tokens(self):
        tag = Tag(text="x", color="primary")
        colors = tag._get_colors()
        # antd filled Tag：bg = colorPrimaryBg、border = transparent、text = colorPrimary
        assert colors["border"].a == 0
        assert colors["bg"] == theme_manager.current_theme.primary_bg
        assert colors["text"] == theme_manager.current_theme.primary

    def test_checkbox_effective_color_follows_theme(self):
        cb = Checkbox(text="x")
        assert cb.color is None
        assert cb.effective_color == theme_manager.current_theme.primary

    def test_rate_default_is_yellow6(self):
        r = Rate()
        # antd Rate starColor = yellow6；starBg = colorFillSecondary
        assert r.effective_color == theme_manager.current_theme.yellow
        assert r.effective_void_color == theme_manager.current_theme.fill_secondary

    def test_slider_effective_color_follows_theme(self):
        s = Slider()
        assert s.effective_color == theme_manager.current_theme.primary

    def test_switch_inactive_default_is_text_quaternary(self):
        sw = Switch()
        assert sw.effective_active_color == theme_manager.current_theme.primary
        assert sw.effective_inactive_color == theme_manager.current_theme.text_quaternary

    def test_icon_default_color_is_text(self):
        from lyncui.ui.display.icons import Home

        icon = Home()
        assert icon.effective_color == theme_manager.current_theme.text


class TestModalErrorIcon:
    """回归：ERROR 对话框图标颜色 = error（共享类型 → 语义色解析）"""

    def test_error_type_maps_to_error_token(self):
        from lyncui.ui._semantic_colors import resolve_type_color

        theme = theme_manager.current_theme
        assert resolve_type_color(ModalType.ERROR, default_token="info") == theme.error
        assert resolve_type_color(ModalType.SUCCESS, default_token="info") == theme.success
        assert resolve_type_color(ModalType.WARNING, default_token="info") == theme.warning
        assert resolve_type_color(ModalType.INFO, default_token="info") == theme.info
        # CONFIRM 使用 warning 语义色（Modal 确认类交互）
        assert resolve_type_color(ModalType.CONFIRM, default_token="info") == theme.warning


class TestTableCellRender:
    """回归：cells_mixin border_secondaryer 拼写（渲染 checkbox/radio 单元格不再 AttributeError）"""

    def test_checkbox_cell_render_no_crash(self, headless_runner):
        from lyncui.ui import Window
        from lyncui.ui.display.virtual_table import Table, TableColumn

        win = Window(
            width=400,
            height=300,
            child=Table(
                columns=[TableColumn(data_index="check", title="勾选", cell_type="checkbox")],
                data_source=[{"check": True}, {"check": False}],
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert ctx is not None

    def test_radio_cell_render_no_crash(self, headless_runner):
        from lyncui.ui import Window
        from lyncui.ui.display.virtual_table import Table, TableColumn

        win = Window(
            width=400,
            height=300,
            child=Table(
                columns=[TableColumn(data_index="radio", title="单选", cell_type="radio")],
                data_source=[{"radio": "a"}, {"radio": "b"}],
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert ctx is not None
