"""B3 动态切换 / 快照修复测试（Lead 负责的独立组件 / 服务项）。

覆盖 fixplan §B3：
- B3-1 Dropdown 弹层表面跨主题不冻结（含关闭重开复用同一实例）；
- B3-9 Scrollbar 尺寸跨主题 / components 覆盖不冻结；
- B3-10 Loading 服务视图尺寸 / 文字色在 layout 时重读；
- B3-12 Shadow 默认模糊半径 / 偏移回退主题 token；
- B3-13 MediaQueryData.breakpoint 即时计算（不缓存构造期快照）；
- B3-5 Message 条目图标语义色随主题刷新；
- B3-11 Empty 图标尺寸 / Statistic 骨架屏 / Tag 关闭图标尺寸跟随主题覆盖。
"""

import pytest

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Button,
    Console,
    Dropdown,
    Empty,
    Form,
    FormItem,
    FormList,
    Input,
    MenuItem,
    Notification,
    Popconfirm,
    Scrollbar,
    Select,
    Statistic,
    Tag,
    Text,
    Upload,
    Window,
)
from tiny_gui.ui._metrics import loading_metrics, scrollbar_metrics, tag_metrics, upload_metrics
from tiny_gui.ui._semantic_colors import resolve_type_color
from tiny_gui.ui.effects.shadow import Shadow
from tiny_gui.ui.enums import MessageType, NotificationType
from tiny_gui.ui.feedback._items import MessageItem
from tiny_gui.ui.feedback.message import Message
from tiny_gui.ui.feedback.notification import NotificationItem
from tiny_gui.ui.media_query import MediaQueryData
from tiny_gui.ui.services.loading import _LoadingView


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


def _register(name, **seed_kwargs):
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    return name


def _mount(*children, width=420, height=320):
    win = Window(title="b3", width=width, height=height, children=list(children))
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestDropdownSurface:
    """B3-1：Dropdown 弹层表面（颜色 / 边框 / 圆角 / padding）必须每次 layout 重读主题。"""

    def test_surface_follows_theme_and_survives_reopen(self, restore_theme):
        dropdown = Dropdown(child=Button(text="open"), menu=[MenuItem("a", "A"), MenuItem("b", "B")])
        _, runner = _mount(dropdown)
        try:
            dropdown._request_open(True)
            runner.pump_frame()
            panel = dropdown._panel
            assert panel is not None and panel.visible
            light = theme_manager.current_theme
            assert panel.container.bg_color == light.bg_elevated
            assert panel.container.border_radius == light.border_radius_lg

            name = _register("_b3_dd_dark", is_dark=True)
            theme_manager.set_theme(name)
            runner.pump_frame()
            dark = theme_manager.current_theme
            assert panel.container.bg_color == dark.bg_elevated
            assert panel.container.border_width == 0
            assert panel.container.border_radius == dark.border_radius_lg

            # 关闭重开：复用同一 _DropdownPanel 实例，表面仍需为 dark（不自愈旧色）
            dropdown._request_open(False)
            runner.pump_frame()
            dropdown._request_open(True)
            runner.pump_frame()
            assert dropdown._panel is panel
            assert panel.container.bg_color == dark.bg_elevated
            assert panel.container.border_radius == dark.border_radius_lg
        finally:
            runner.teardown()


class TestScrollbarMetrics:
    """B3-9：Scrollbar 尺寸属性每次读 metrics，不经构造期快照。"""

    def test_fixed_size_reads_live_metrics(self, restore_theme):
        scrollbar = Scrollbar()
        assert scrollbar.fixed_size == float(scrollbar_metrics()["size"])
        assert scrollbar.min_thumb_size == float(scrollbar_metrics()["min_thumb_size"])

        name = _register(
            "_b3_sb",
            components={"Scrollbar": {"size": 12, "min_thumb_size": 30}},
        )
        theme_manager.set_theme(name)
        assert scrollbar.fixed_size == 12
        assert scrollbar.min_thumb_size == 30


class TestLoadingServiceView:
    """B3-10：Loading 服务视图 metrics / 标语色在 layout 时重读。"""

    def test_spinner_size_and_label_color_refresh(self, restore_theme):
        view = _LoadingView(text="loading")
        view.layout(BoxConstraints(0, 420, 0, 320))
        assert view._spinner.size == loading_metrics()["spinner_size"]

        name = _register(
            "_b3_loading",
            components={"Loading": {"spinner_size": 20}},
            overrides={"white": "#ABCDEF"},
        )
        theme_manager.set_theme(name)
        view.layout(BoxConstraints(0, 420, 0, 320))
        assert view._spinner.size == 20
        assert view._label.color == theme_manager.current_theme.text_light_solid


class TestShadowThemeFallback:
    """B3-12：Shadow 默认几何回退主题 shadow_light_blur / offset。"""

    def test_default_geometry_follows_theme(self, restore_theme):
        shadow = Shadow(child=Text(text="x"))
        theme = theme_manager.current_theme
        assert shadow.effective_blur_radius == float(theme.shadow_light_blur)
        assert shadow.effective_offset_y == float(theme.shadow_light_offset_y)

        name = _register(
            "_b3_shadow",
            overrides={"shadow_light_blur": 12, "shadow_light_offset_y": 5},
        )
        theme_manager.set_theme(name)
        assert shadow.effective_blur_radius == 12
        assert shadow.effective_offset_y == 5

        # 显式值优先于主题回退
        explicit = Shadow(child=Text(text="x"), blur_radius=3, offset_y=0)
        assert explicit.effective_blur_radius == 3
        assert explicit.effective_offset_y == 0


class TestMediaQueryBreakpoint:
    """B3-13：breakpoint 即时计算，不缓存构造期主题断点。"""

    def test_breakpoint_follows_theme_overrides(self, restore_theme):
        data = MediaQueryData(width=700)
        assert data.breakpoint == "xs"

        name = _register("_b3_mq", overrides={"breakpoint_sm": 600})
        theme_manager.set_theme(name)
        assert data.breakpoint == "sm"


class TestMessageIconTheme:
    """B3-5：Message 条目图标语义色在 layout 时重读主题。"""

    def test_icon_color_refreshes_in_layout(self, restore_theme):
        view = Message()
        item = MessageItem("hello", type=MessageType.INFO)
        view._create_message_parts(item)
        view._items.append(item)
        view._sync_parts_theme(item)
        icon = item.parts["icon"]
        assert icon.color == resolve_type_color(MessageType.INFO, default_token="info")

        name = _register("_b3_msg_dark", is_dark=True)
        theme_manager.set_theme(name)
        view._sync_parts_theme(item)
        assert icon.color == resolve_type_color(MessageType.INFO, default_token="info")
        assert icon.color == theme_manager.current_theme.info


class TestMetricsSnapshotComponents:
    """B3-11：Empty / Statistic / Tag / Upload 的构造期 metrics 快照改为随主题刷新。"""

    def test_upload_metrics_follow_theme_override(self, restore_theme):
        upload = Upload()
        assert upload._drop_height == upload_metrics()["drop_height"]
        assert upload._row_height == upload_metrics()["row_height"]

        name = _register(
            "_b3_upload",
            components={"Upload": {"drop_height": 120, "row_height": 36, "pad": 12}},
        )
        theme_manager.set_theme(name)
        assert upload._drop_height == 120
        assert upload._row_height == 36
        assert upload._pad == 12
    def test_empty_icon_size_follows_component_override(self, restore_theme):
        empty = Empty()
        _, runner = _mount(empty)
        try:
            name = _register("_b3_empty", components={"Empty": {"icon_size": 64}})
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert empty._image_widget is not None
            assert empty._image_widget.size == 64
        finally:
            runner.teardown()

    def test_statistic_loading_skeleton_rebuilt_on_theme_change(self, restore_theme):
        statistic = Statistic(title="对账金额", value=1234, loading=True)
        _, runner = _mount(statistic)
        try:
            old_skeleton = statistic._skeleton
            assert old_skeleton is not None

            name = _register("_b3_stat_compact", compact=True)
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert statistic._skeleton is not None
            assert statistic._skeleton is not old_skeleton
        finally:
            runner.teardown()

    def test_tag_close_icon_size_follows_component_override(self, restore_theme):
        tag = Tag(text="tag", closable=True)
        tag.layout(BoxConstraints(0, 200, 0, 100))
        assert tag._close_button is not None
        assert tag._close_button.size == tag_metrics(tag.size)["close_size"]

        name = _register("_b3_tag", components={"Tag": {"close_size": 14}})
        theme_manager.set_theme(name)
        tag.layout(BoxConstraints(0, 200, 0, 100))
        assert tag._close_button.size == 14


class TestSelectOpenTheme:
    """B3-2 / B3-7：Select 打开态切主题时面板与触发器圆角/表面即时更新。"""

    def test_trigger_and_open_panel_follow_theme(self, restore_theme):
        select = Select(options=[{"label": "a", "value": "a"}, {"label": "b", "value": "b"}], value="a")
        _, runner = _mount(select)
        try:
            select._open_dropdown()
            runner.pump_frame()
            light = theme_manager.current_theme
            panel = select._overlay._dropdown_panel
            assert panel is not None
            # 触发器是「控件」表面：圆角取 Alias borderRadius（6）
            assert select._trigger.border_radius == light.border_radius
            # 浮层表面：圆角取表面档 lg（视觉审计决策 ⑤/⑨：阴影表达抬升、无描边）
            assert panel.border_radius == light.border_radius_lg
            assert panel.border_width == 0
            assert panel.bg_color == light.bg_elevated

            name = _register("_b3_select", border_radius=14, is_dark=True)
            theme_manager.set_theme(name)
            runner.pump_frame()
            dark = theme_manager.current_theme
            assert select._trigger.border_radius == 14
            assert select._overlay._dropdown_panel.bg_color == dark.bg_elevated
            assert select._overlay._dropdown_panel.border_radius == dark.border_radius_lg
        finally:
            runner.teardown()


class TestFormSpacingTheme:
    """B3-6：Form / FormItem / FormList 的构造期 spacing 快照改为主题切换重读。"""

    def test_form_spacing_follows_theme(self, restore_theme):
        form = Form(
            children=[
                FormItem(name="a", label="A", child=Input()),
                FormItem(name="b", label="B", child=Input()),
            ]
        )
        _, runner = _mount(form)
        try:
            items = [child for child in form._children if isinstance(child, FormItem)]
            assert len(items) == 2
            original_y = [item.get_absolute_position()[1] for item in items]
            assert form.spacing == theme_manager.current_theme.spacing_lg

            name = _register("_b3_form", spacing_unit=10)
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert form.spacing == 60
            new_y = [item.get_absolute_position()[1] for item in items]
            assert new_y != original_y
        finally:
            runner.teardown()

    def test_form_list_spacing_follows_theme(self, restore_theme):
        form = Form(children=[FormList(name="items", builder=lambda fields, ops: Text(text="row"))])
        _, runner = _mount(form)
        try:
            form_list = next(child for child in form._children if isinstance(child, FormList))
            assert form_list.spacing == theme_manager.current_theme.spacing_xxs

            name = _register("_b3_form_list", spacing_unit=10)
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert form_list.spacing == 10
        finally:
            runner.teardown()


class TestConsoleWrittenLineFont:
    """B3-8：Console 已写行不得把写入瞬间的主题字号固化为显式值。"""

    def test_written_line_font_follows_theme(self, restore_theme):
        console = Console()
        console.write("hello")
        line = console._lines[-1]
        assert line.font_size is None
        assert line.effective_font_size == theme_manager.current_theme.font_size_sm

        name = _register("_b3_console_compact", compact=True)
        theme_manager.set_theme(name)
        assert line.effective_font_size == theme_manager.current_theme.font_size_sm
        assert line.effective_font_size == 10

        # 用户显式 font_size 仍然是显式值，不随主题变化
        console.write("explicit", font_size=15)
        explicit = console._lines[-1]
        assert explicit.font_size == 15
        assert explicit.effective_font_size == 15

        # 组件显式 font_size 作为默认值继承给行（显式语义）
        other = Console(font_size=16)
        other.write("inherit")
        assert other._lines[-1].font_size == 16



class TestNotificationIconTheme:
    """B3-4：Notification 条目图标语义色在每轮 layout 重读主题。"""

    def test_icon_color_refreshes_on_theme_switch(self, restore_theme):
        notification = Notification()
        _, runner = _mount(notification, width=800, height=600)
        try:
            item = NotificationItem("hello", type=NotificationType.INFO)
            notification.add_item(item)
            runner.pump_frame()
            assert item.icon is not None
            assert item.icon.color == resolve_type_color(NotificationType.INFO, default_token="info")

            name = _register("_b3_notice_dark", is_dark=True)
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert item.icon.color == resolve_type_color(NotificationType.INFO, default_token="info")
            assert item.icon.color == theme_manager.current_theme.info
        finally:
            runner.teardown()


class TestPopconfirmIconTheme:
    """B3-5：Popconfirm 气泡图标语义色在 layout 时重读（不再停留构造期快照）。"""

    def test_icon_color_refreshes_on_theme_switch(self, restore_theme):
        popconfirm = Popconfirm(title="确定删除？", child=Button(text="删除"), open=True)
        _, runner = _mount(popconfirm)
        try:
            runner.pump_frame()
            bubble = popconfirm._bubble
            assert bubble is not None and bubble._icon_widget is not None
            icon = bubble._icon_widget
            light_icon_color = icon.color
            assert light_icon_color == popconfirm._icon_color()

            name = _register("_b3_popconfirm_dark", is_dark=True)
            theme_manager.set_theme(name)
            runner.pump_frame()
            assert icon.color == popconfirm._icon_color()
            assert icon.color == theme_manager.current_theme.warning
            assert icon.color != light_icon_color
        finally:
            runner.teardown()
