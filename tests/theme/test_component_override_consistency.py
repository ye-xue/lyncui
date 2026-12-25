"""Phase 0：ComponentToken 正确性收口回归。

对应 ``docs/PLAN_component_token_system.md`` Phase 0：

- 0.1 多 schema 组件的校验 / 消费映射（Button / Segmented / TreeSelect / Console /
  Skeleton）；InputNumber / RangePicker 的别名行为有明确错误提示；
- 0.2 17 个公开组件名：能覆盖或给出明确父名 / 待补入口（不静默失效）；
- 0.3 ``notification.padding_right`` 废弃为 ``group_right`` 别名（无死 key）；
- 0.4 构造期快照修复：Button / Calendar 面板 / TimePanel 存活实例随主题刷新。
"""

import itertools
from datetime import date, time

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    BoxConstraints,
    Button,
    Calendar,
    Console,
    Segmented,
    SkeletonButton,
    SkeletonInput,
    TimePanel,
    TreeSelect,
    Window,
)
from lyncui.ui._component_overrides import validate_component_overrides
from lyncui.ui._metrics import (
    COMPONENT_METRICS_ALIASES,
    COMPONENT_METRICS_PENDING,
    COMPONENT_METRICS_SCHEMA,
    button_metrics,
    notification_metrics,
)

_seq = itertools.count()

#: 审计列出的 17 个“不被 components 接受”的公开组件名（Phase 0.2 收口范围）
_AUDIT_NAMES = {
    "CheckboxGroup",
    "RadioButton",
    "RadioGroup",
    "RangePicker",
    "Form",
    "FormItem",
    "FormList",
    "StatisticCountdown",
    "Image",
    "PreviewGroup",
    "CheckableTag",
    "Svg",
    "Spin",
    "SimpleLoading",
    "DotLoading",
    "ModalMask",
    "Fullscreen",
}


@pytest.fixture
def theme_factory():
    """注册并切换唯一命名的主题；退出时恢复原主题名。"""
    original = theme_manager.current_theme.name

    def _make(components=None, **seed_kwargs):
        name = f"_phase0_{next(_seq)}"
        theme_manager.register(
            Theme(SeedTokens(name=name, components=components, **seed_kwargs))
        )
        theme_manager.set_theme(name)
        return name

    yield _make
    theme_manager.set_theme(original)


def _mount(headless_runner, *children, width=800, height=600):
    window = Window(title="phase0", width=width, height=height, children=list(children))
    return headless_runner(window)


# ==================== 0.1 多 schema 校验 / 消费 ====================


class TestMultiSchemaConsumption:
    def test_button_accepts_button_schema_keys_and_applies_them(self, theme_factory):
        theme_factory(
            {"Button": {"loading_gap": 9, "loading_icon_size": 13, "icon_gap": 7}}
        )
        metrics = button_metrics()
        assert metrics["loading_gap"] == 9
        assert metrics["loading_icon_size"] == 13
        assert metrics["icon_gap"] == 7

        button = Button(text="x", loading=True)
        button.layout(BoxConstraints(0, 500, 0, 500))
        assert button._loading_icon is not None
        assert button._loading_icon.width == 13
        # loading 槽位宽度 = 图标 13 + 间距 9（+ 文本宽度 + 内边距）
        expected = 200 + 13 + 9 + 2 * button.effective_padding_x
        assert button._preferred_from_text_width(200)[0] == expected

    def test_segmented_reads_its_own_control_font_size(self, theme_factory):
        theme_factory({"Segmented": {"font_size": 15, "height": 36}})
        segmented = Segmented(options=["a", "b"])
        assert segmented._items[0]["label"].font_size == 15
        assert segmented.get_preferred_size()[1] == 36

    def test_tree_select_reads_its_own_control_metrics(self, theme_factory):
        theme_factory(
            {"TreeSelect": {"height": 40, "font_size": 16, "padding_x": 20}}
        )
        tree_select = TreeSelect()
        assert tree_select.get_preferred_size()[1] == 40
        assert tree_select._value_text is not None
        assert tree_select._value_text.font_size == 16
        tree_select.layout(BoxConstraints(0, 300, 0, 100))
        assert tree_select._value_text.offset_x == 20

    def test_console_jump_button_reads_console_control_metrics(self, theme_factory):
        theme_factory({"Console": {"height": 28, "padding_x": 16}})
        console = Console()
        assert console._jump_button.get_preferred_size() == (32.0, 28.0)

    def test_skeleton_parts_read_skeleton_control_metrics(self, theme_factory):
        theme_factory({"Skeleton": {"height": 40}})
        assert SkeletonButton().get_preferred_size() == (80.0, 40.0)
        assert SkeletonInput().get_preferred_size() == (160.0, 40.0)

    def test_input_number_control_keys_hint_internal_input(self):
        # InputNumber 自己的 schema 只有 stepper_width；控件几何由内部 Input 提供。
        with pytest.raises(ValueError, match="internal Input"):
            validate_component_overrides({"InputNumber": {"height": 40}})

    def test_range_picker_points_to_date_picker_schema(self):
        with pytest.raises(ValueError, match="DatePicker"):
            validate_component_overrides({"RangePicker": {"height": 40}})


# ==================== 0.2 组件名：接受或明确别名 ====================


def test_audit_component_names_are_all_explicitly_resolved():
    # Phase 2.4 补齐 Form / FormItem / FormList / Image / PreviewGroup / Fullscreen
    # 的组件级 schema；Phase 3 补齐 Svg / Spin / SimpleLoading / DotLoading /
    # ModalMask。审计的 17 个名字现在要么有真实 schema，要么给出明确父名。
    phase2_supported = {"Form", "FormItem", "FormList", "Image", "PreviewGroup", "Fullscreen"}
    phase3_supported = {"Svg", "Spin", "SimpleLoading", "DotLoading", "ModalMask"}
    resolved = set(COMPONENT_METRICS_ALIASES) | set(COMPONENT_METRICS_PENDING)
    assert resolved == _AUDIT_NAMES - phase2_supported - phase3_supported


def test_no_pending_component_names_left():
    """Phase 3 收口：所有公开组件都有组件级 schema（不再有 PENDING 名单）。"""
    assert COMPONENT_METRICS_PENDING == {}


@pytest.mark.parametrize(
    "component", sorted({"Svg", "Spin", "SimpleLoading", "DotLoading", "ModalMask"})
)
def test_phase3_component_names_accept_overrides(component):
    validate_component_overrides({component: {}})


@pytest.mark.parametrize(("alias", "parent"), sorted(COMPONENT_METRICS_ALIASES.items()))
def test_alias_component_names_name_their_parent(alias, parent):
    # 父名必须是真实可覆盖的组件名，否则错误提示会把用户引向另一个无效入口
    assert parent in COMPONENT_METRICS_SCHEMA
    with pytest.raises(ValueError, match=f"'{parent}'"):
        validate_component_overrides({alias: {"height": 1}})


@pytest.mark.parametrize("component", sorted(COMPONENT_METRICS_PENDING))
def test_pending_component_names_give_actionable_error(component):
    with pytest.raises(ValueError, match="no component-level token schema"):
        validate_component_overrides({component: {"height": 1}})


def test_unknown_component_still_rejected():
    with pytest.raises(ValueError, match="Unknown component 'Nope'"):
        validate_component_overrides({"Nope": {"height": 1}})


# ==================== 0.3 notification.padding_right ====================


def test_notification_padding_right_is_deprecated_alias(theme_factory):
    theme_factory({"Notification": {"padding_right": 40}})
    metrics = notification_metrics()
    assert metrics["group_right"] == 40
    assert "padding_right" not in metrics


def test_notification_group_right_wins_over_deprecated_alias(theme_factory):
    # 规范 key 与废弃别名同时出现时以规范 key 为准（与 dict 顺序无关）
    theme_factory({"Notification": {"padding_right": 40, "group_right": 50}})
    assert notification_metrics()["group_right"] == 50
    theme_factory({"Notification": {"group_right": 50, "padding_right": 40}})
    assert notification_metrics()["group_right"] == 50


def test_notification_padding_right_validates_as_size():
    with pytest.raises(ValueError, match="must be int/float"):
        validate_component_overrides({"Notification": {"padding_right": "40"}})


# ==================== 0.4 构造期快照修复 ====================


class TestThemeSnapshotRefresh:
    def test_button_loading_geometry_follows_theme(self, headless_runner, theme_factory):
        button = Button(text="x", loading=True)
        runner = _mount(headless_runner, button)
        runner.pump_frame()
        assert button._loading_icon is not None
        assert button._loading_icon.width == 12

        theme_factory({"Button": {"loading_icon_size": 20, "loading_gap": 10}})
        runner.pump_frame()
        assert button._loading_icon is not None
        assert button._loading_icon.width == 20

    def test_calendar_panel_geometry_follows_theme(
        self, headless_runner, theme_factory
    ):
        calendar = Calendar(value=date(2024, 6, 15))
        runner = _mount(headless_runner, calendar)
        runner.pump_frame()
        assert calendar._width == 288
        assert calendar._cell_size == 24
        assert calendar._nav_size == 28

        theme_factory(
            {
                "Calendar": {
                    "width": 320,
                    "cell_size": 28,
                    "nav_size": 32,
                    "nav_icon_size": 14,
                    "title_gap": 10,
                    "title_padding_x": 8,
                }
            }
        )
        runner.pump_frame()
        assert calendar._width == 320
        assert calendar.get_preferred_size()[0] == 320
        assert calendar._cells[0].preferred_width == 28
        assert calendar._cells[0].border_radius == calendar._cell_radius
        assert calendar._nav_prev.preferred_width == 32
        assert calendar._nav_super_prev_icon.size == 14
        assert calendar._title_date.spacing == 10
        assert calendar._title_year_button.padding == (8, 0, 8, 0)

    def test_time_panel_geometry_follows_theme(self, headless_runner, theme_factory):
        panel = TimePanel(value=time(8, 0))
        runner = _mount(headless_runner, panel)
        runner.pump_frame()
        assert panel._item_height == 28
        assert panel._column_width == 56
        assert panel._viewport_height == 224.0

        theme_factory(
            {
                "TimePanel": {
                    "item_height": 32,
                    "column_width": 64,
                    "column_height": 256,
                    "font_size": 15,
                }
            }
        )
        runner.pump_frame()
        assert panel._item_height == 32
        assert panel._column_width == 64
        assert panel._viewport_height == 256.0
        assert panel._font_size == 15
        assert panel._inner.columns[0]._item_height == 32
        assert panel._inner.columns[0]._column_width == 64

    def test_time_panel_explicit_geometry_survives_theme_change(self, theme_factory):
        panel = TimePanel(
            value=time(8, 0),
            item_height=30,
            column_width=60,
            viewport_height=200,
            font_size=20,
        )
        theme_factory(
            {
                "TimePanel": {
                    "item_height": 32,
                    "column_width": 64,
                    "column_height": 256,
                    "font_size": 15,
                }
            }
        )
        panel._on_theme_changed(theme_manager.current_theme.name)
        assert panel._item_height == 30
        assert panel._column_width == 60
        assert panel._viewport_height == 200.0
        assert panel._font_size == 20

    def test_calendar_font_follows_compact_theme(self, theme_factory):
        calendar = Calendar(value=date(2024, 6, 15))
        theme_factory(compact=True)
        calendar._on_theme_changed(theme_manager.current_theme.name)
        assert calendar._font_size == theme_manager.current_theme.font_size_base
