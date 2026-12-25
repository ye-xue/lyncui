"""§10.5 新增 P3 低优项回归测试（2026-11-25 第二批）。

- Descriptions.get_preferred_size：内容驱动、不依赖上一次 layout
- Descriptions：label_gap / label_min_width / label_reserve 进入 _metrics
- Descriptions：label_style / content_style / items 变化保留用户内容组件
- Shortcuts / Actions：shortcuts / actions 映射在 setter 期校验
"""

import pytest

from lyncui.ui import (
    Actions,
    BoxConstraints,
    Button,
    ComponentSize,
    Descriptions,
    DescriptionsItem,
    Shortcut,
    Shortcuts,
)
from lyncui.ui._metrics import descriptions_metrics


class TestDescriptionsPreferredSize:
    def test_content_based_and_layout_independent(self):
        desc = Descriptions(items=[DescriptionsItem("a", "标签", "内容")])

        width, height = desc.get_preferred_size()
        assert 0 < width < 600, "首选宽度按内容测量，不得回退到魔法 600"
        assert height > 0

        desc.layout(BoxConstraints.tight(400, 300))
        assert desc.get_preferred_size() == (width, height), "首选尺寸不得读取上一帧 height"

    def test_empty_descriptions_preferred_is_zero(self):
        desc = Descriptions()
        assert desc.get_preferred_size() == (0, 0)

    def test_metrics_include_spacing_tokens(self):
        metrics = descriptions_metrics(ComponentSize.MEDIUM)
        for key in ("label_gap", "label_min_width", "label_reserve"):
            assert key in metrics

    def test_unbounded_layout_uses_intrinsic_width(self):
        desc = Descriptions(items=[DescriptionsItem("a", "标签", "内容")])
        preferred, _height = desc.get_preferred_size()

        width, _height = desc.layout(BoxConstraints(0, float("inf"), 0, float("inf")))

        assert width == pytest.approx(max(preferred, 1.0))
        assert width < 600


class TestDescriptionsUserContentPreserved:
    def test_style_setters_keep_user_content_mounted(self):
        content = Button(text="编辑")
        desc = Descriptions(items=[DescriptionsItem("a", "标签", content)])
        desc.mount()

        desc.label_style = {"font_size": 12}
        assert content._is_mounted is True
        desc.content_style = {"font_size": 12}
        assert content._is_mounted is True
        assert desc.children.count(content) == 1

    def test_items_update_reuses_same_component_instance(self):
        content = Button(text="编辑")
        desc = Descriptions(items=[DescriptionsItem("a", "标签", content)])
        desc.mount()

        desc.items = [DescriptionsItem("a", "新标签", content)]

        assert content._is_mounted is True
        assert desc.children.count(content) == 1
        assert desc._cells[0]["label"].text == "新标签:"

    def test_removed_item_unmounts_user_content(self):
        removed = Button(text="旧")
        kept = Button(text="留")
        desc = Descriptions(
            items=[
                DescriptionsItem("old", "旧", removed),
                DescriptionsItem("keep", "留", kept),
            ]
        )
        desc.mount()

        desc.items = [DescriptionsItem("keep", "留", kept)]

        assert removed._is_mounted is False
        assert kept._is_mounted is True


class TestShortcutsMappingValidation:
    def test_shortcuts_rejects_non_shortcut_key(self):
        with pytest.raises(ValueError):
            Shortcuts(shortcuts={"ctrl+s": "save"})  # type: ignore[dict-item]

    def test_shortcuts_rejects_empty_action_name(self):
        with pytest.raises(ValueError):
            Shortcuts(shortcuts={Shortcut(key="S"): ""})

    def test_shortcuts_runtime_assignment_validated(self):
        shortcuts = Shortcuts()
        with pytest.raises(ValueError):
            shortcuts.shortcuts = {Shortcut(key="S"): None}  # type: ignore[dict-item]
        shortcuts.shortcuts = {Shortcut(key="S"): "save"}
        assert Shortcut(key="S") in shortcuts.shortcuts

    def test_actions_rejects_non_callable(self):
        with pytest.raises(ValueError):
            Actions(actions={"save": 1})  # type: ignore[dict-item]

    def test_actions_rejects_non_str_name(self):
        with pytest.raises(ValueError):
            Actions(actions={1: lambda: None})  # type: ignore[dict-item]

    def test_actions_runtime_assignment_validated(self):
        actions = Actions(actions={"save": lambda: None})
        with pytest.raises(ValueError):
            actions.actions = {"save": "not-callable"}  # type: ignore[dict-item]
        actions.actions = {"save": lambda: None}
        assert "save" in actions.actions
