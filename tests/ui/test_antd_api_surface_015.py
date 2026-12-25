"""0.15 AntD 6 公共 API 面回归（T1–T11）。

只断言已实现的能力：新签名可用、枚举可转换、未知参数报错。
"""

import time

import pytest

import lyncui
import lyncui.ui as ui
from lyncui.theme import SeedTokens, Theme
from lyncui.ui import (
    BoxConstraints,
    Cascader,
    Descriptions,
    DescriptionsItem,
    FormItem,
    FormList,
    Input,
    Popconfirm,
    Result,
    Segmented,
    Skeleton,
    Statistic,
    StatisticCountdown,
    Table,
    TreeSelect,
)
from lyncui.ui.display.tree import TreeNode
from lyncui.ui.enums import (
    ButtonColor,
    CascaderExpandTrigger,
    DescriptionsLayout,
    ResultStatus,
)


class TestExports:
    def test_new_components_exported(self):
        for name in [
            "Skeleton",
            "SkeletonButton",
            "SkeletonAvatar",
            "SkeletonInput",
            "SkeletonImage",
            "SkeletonNode",
            "SkeletonTitleConfig",
            "SkeletonParagraphConfig",
            "SkeletonAvatarConfig",
            "Descriptions",
            "DescriptionsItem",
            "Statistic",
            "StatisticCountdown",
            "Result",
            "Segmented",
            "SegmentedOption",
            "Popconfirm",
            "Cascader",
            "CascaderOption",
            "TreeSelect",
            "FormList",
            "FormListField",
            "FormListFields",
            "FormListOperations",
        ]:
            assert hasattr(ui, name), name

    def test_new_enums_exported(self):
        assert hasattr(ui, "DescriptionsLayout")
        assert hasattr(ui, "ResultStatus")
        assert hasattr(ui, "CascaderExpandTrigger")

    def test_top_level_high_frequency(self):
        for name in ["Popconfirm", "FormList", "Segmented", "Result"]:
            assert hasattr(lyncui, name), name


class TestNewComponentSignatures:
    def test_skeleton(self):
        sk = Skeleton(active=True, loading=False, avatar={"size": 40}, paragraph={"rows": 2}, round=True)
        assert sk.active is True
        assert sk.paragraph.rows == 2
        with pytest.raises(ValueError):
            Skeleton(paragraph={"rows": -1})
        with pytest.raises(ValueError):
            Skeleton(on_bogus=lambda e: None)

    def test_descriptions(self):
        d = Descriptions(
            items=[DescriptionsItem(key="a", label="A", children="1", span=2)],
            bordered=True,
            column={"xs": 1, "md": 3},
            layout="vertical",
            size="small",
        )
        assert d.layout_mode == DescriptionsLayout.VERTICAL
        with pytest.raises(ValueError):
            DescriptionsItem(key="x", label_style={"className": "y"})
        with pytest.raises(ValueError):
            Descriptions(on_bogus=lambda e: None)

    def test_statistic(self):
        s = Statistic(title="t", value=1234.5, precision=2, prefix="¥", suffix="元")
        assert s.precision == 2
        cd = StatisticCountdown(deadline=time.time() + 60, format="HH:mm:ss")
        assert cd.format == "HH:mm:ss"
        with pytest.raises(ValueError):
            Statistic(precision=-1)
        with pytest.raises(ValueError):
            StatisticCountdown(deadline="bad")

    def test_result(self):
        r = Result(status="404", title="找不到", sub_title="确认地址", extra=None)
        assert r.status == ResultStatus.HTTP_404
        with pytest.raises(ValueError):
            Result(status="unknown")
        with pytest.raises(ValueError):
            Result(on_bogus=lambda e: None)

    def test_segmented(self):
        seg = Segmented(options=["A", {"label": "B", "value": "b"}], value="A", block=True, size="large")
        assert seg.value == "A"
        with pytest.raises(ValueError):
            Segmented(options=["a"], value="z")
        with pytest.raises(ValueError):
            Segmented(on_bogus=lambda e: None)

    def test_popconfirm(self):
        pc = Popconfirm(
            title="确认", ok_text="是", cancel_text="否", ok_type="danger", show_cancel=False, trigger=["hover"]
        )
        assert pc.ok_type == ButtonColor.DANGER
        assert pc.show_cancel is False
        with pytest.raises(ValueError):
            Popconfirm(on_bogus=lambda e: None)

    def test_cascader(self):
        c = Cascader(
            options=[{"value": "a", "label": "A", "children": [{"value": "b", "label": "B"}]}],
            value=["a", "b"],
            multiple=False,
            expand_trigger="hover",
            separator=" > ",
            field_names=None,
        )
        assert c.expand_trigger == CascaderExpandTrigger.HOVER
        assert c.separator == " > "
        with pytest.raises(ValueError):
            Cascader(options=[{"value": "x"}])
        with pytest.raises(ValueError):
            Cascader(on_bogus=lambda e: None)

    def test_tree_select(self):
        ts = TreeSelect(
            tree_data=[TreeNode(title="根", key="r", children=[TreeNode(title="子", key="c")])],
            multiple=True,
            show_search=True,
            max_tag_count=2,
        )
        assert ts.multiple is True
        with pytest.raises(ValueError):
            TreeSelect(tree_data=[], multiple=True, value="bad")
        with pytest.raises(ValueError):
            TreeSelect(on_bogus=lambda e: None)

    def test_form_list(self):
        fl = FormList(
            name="users",
            builder=lambda fields, ops: ui.Text(text=str(len(fields))),
            initial_value=[{"name": "A"}],
            rules=[{"min": 1}],
        )
        assert fl.name_path == ("users",)
        with pytest.raises(ValueError):
            FormList(name="", builder=lambda f, o: ui.Text(text=""))
        with pytest.raises(ValueError):
            FormItem(name=["users", True], child=Input())


class TestTableTreeSurface:
    def test_tree_parameters(self):
        t = Table(
            columns=[],
            data_source=[{"key": "a", "name": "A", "children": [{"key": "b", "name": "B"}]}],
            children_column_name="children",
            default_expand_all_rows=True,
            default_expanded_row_keys=["a"],
            tree_expanded_row_keys={"a"},
            on_tree_expand=lambda keys, record, expanded: None,
            indent_size=15,
            tree_expand_on_row_click=False,
        )
        assert t._tree_active is True
        assert t.children_column_name == "children"
        assert t.default_expand_all_rows is True
        assert t.indent_size == 15

    def test_row_selection_check_strictly(self):
        t = Table(
            columns=[],
            data_source=[{"key": "a", "children": [{"key": "b"}]}],
            row_selection={"type": "checkbox", "check_strictly": False},
        )
        assert t.row_selection.check_strictly is False

    def test_unknown_tree_param_fails(self):
        with pytest.raises((ValueError, TypeError)):
            Table(columns=[], data_source=[], on_bogus_tree=lambda e: None)


class TestCompactThemeSurface:
    def test_seed_flag_and_theme_property(self):
        seeds = SeedTokens(name="api-compact", compact=True)
        assert seeds.compact is True
        theme = Theme(seeds)
        assert theme.compact is True
        assert theme.height_default == 28

    def test_compact_protected_from_overrides(self):
        with pytest.raises(ValueError):
            Theme(SeedTokens(name="api-compact-2", compact=True, overrides={"compact": False}))

    def test_layout_helpers_available(self):
        # BoxConstraints 等基础 API 未变
        assert BoxConstraints(0, 10, 0, 10).constrain(20, 20) == (10, 10)
