"""小型状态补齐：Badge.status / Spin.tip·delay / Switch.loading / Alert.banner·action /
Tag CheckableTag / Progress.status / Collapse.expand_icon。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import (
    Alert,
    Badge,
    Button,
    CheckableTag,
    Collapse,
    CollapseItem,
    Progress,
    Spin,
    Switch,
    Text,
    Window,
)
from lyncui.ui.enums import BadgeStatus, ProgressStatus


def _mount(root, width=520, height=320):
    win = Window(title="t", width=width, height=height, children=[root])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestBadgeStatus:
    def test_status_renders_dot_and_text(self):
        badge = Badge(status="success", text="运行中")
        _, runner = _mount(badge)
        try:
            ctx = runner.pump_frame()
            assert "运行中" in ctx.texts()
            assert badge.status is BadgeStatus.SUCCESS
            assert badge.width > 6
        finally:
            runner.teardown()

    def test_status_setter(self):
        badge = Badge()
        badge.status = "error"
        assert badge.status is BadgeStatus.ERROR
        badge.status = None
        assert badge.status is None


class TestSpinTipDelay:
    def test_tip_rendered(self):
        spin = Spin(tip="加载中")
        _, runner = _mount(spin)
        try:
            ctx = runner.pump_frame()
            assert "加载中" in ctx.texts()
            assert spin.get_preferred_size()[0] > spin.effective_size
        finally:
            runner.teardown()

    def test_delay_schedules_show(self):
        spin = Spin(delay=10.0)
        _, runner = _mount(spin)
        try:
            assert spin._delay_pending is True
            assert spin._delay_timer_id is not None
            spin.spinning = False
        finally:
            runner.teardown()


class TestSwitchLoading:
    def test_loading_blocks_toggle(self):
        switch = Switch(checked=False, loading=True)
        _, runner = _mount(switch)
        try:
            x, y = switch.get_absolute_position()
            runner.click(int(x + switch.effective_width / 2), int(y + switch.effective_height / 2))
            assert switch.checked is False
            assert switch._is_interaction_blocked() is True
            switch.loading = False
            runner.click(int(x + switch.effective_width / 2), int(y + switch.effective_height / 2))
            assert switch.checked is True
        finally:
            runner.teardown()


class TestAlertBannerAction:
    def test_action_rendered(self):
        action = Button(text="查看详情")
        alert = Alert(title="提示", description="内容", action=action)
        _, runner = _mount(alert)
        try:
            assert action.parent is not None
            ctx = runner.pump_frame()
            assert "查看详情" in ctx.texts()
        finally:
            runner.teardown()

    def test_banner_mode(self):
        alert = Alert(title="横幅", banner=True)
        _, runner = _mount(alert)
        try:
            assert alert._banner is True
            ctx = runner.pump_frame()
            assert "横幅" in ctx.texts()
        finally:
            runner.teardown()


class TestCheckableTag:
    def test_click_toggles(self):
        changes = []
        tag = CheckableTag(text="标签", checked=False, on_change=changes.append)
        _, runner = _mount(tag)
        try:
            runner.click(int(tag.width / 2), int(tag.height / 2))
            assert tag.checked is True
            assert changes == [True]
            runner.click(int(tag.width / 2), int(tag.height / 2))
            assert tag.checked is False
        finally:
            runner.teardown()

    def test_normal_tag_not_checkable(self):
        tag = CheckableTag(text="x")
        tag.checkable = False
        tag._handle_check_click(None)
        assert tag.checked is False


class TestProgressStatus:
    def test_success_and_exception_colors(self):
        success = Progress(percent=100, status="success")
        assert success.effective_color == theme_manager.current_theme.success
        error = Progress(percent=50, status="exception")
        assert error.effective_color == theme_manager.current_theme.error

    def test_custom_stroke_wins(self):
        from lyncui.core import Color

        custom = Color.from_hex("#123456")
        progress = Progress(percent=50, status="success", stroke_color=custom)
        assert progress.effective_color == custom

    def test_status_enum(self):
        progress = Progress(status="exception")
        assert progress.status is ProgressStatus.EXCEPTION


class TestCollapseExpandIcon:
    def test_custom_icon_rendered(self):
        collapse = Collapse(
            items=[CollapseItem(key="a", label="面板", children=Text("内容"))],
            active_key=["a"],
            expand_icon=lambda expanded: Text("-" if expanded else "+"),
        )
        _, runner = _mount(collapse)
        try:
            ctx = runner.pump_frame()
            assert "-" in ctx.texts()
            assert len(collapse._expand_icon_cache) == 1
        finally:
            runner.teardown()
