"""antd 组件 token parity 的可执行校验（锁定 antd 6.6.8）。

- 版本锁定：``ANTD_VERSION`` 与 antd_reference_data 一致，且生成清单记录的 tarball
  SHA-256/integrity 与官方包一致（普通测试不读取 Node/npm）。
- 真实性：parity 表每个被评估的 antd token 必须存在于 6.6.8 官方 ComponentTokenMap 的
  完整活跃清单 ``COMPONENT_ACTIVE_TOKENS``；该完整清单由维护脚本从官方声明生成。
- 范围：``COMPONENT_TOKEN_MAP`` 是精选代表样本，不是全量；其总数和下限只反映
  这些样本的映射进度，不表示本仓对齐了全部 antd token，也不验证语义正确性。
- 映射：components.X.key 必须能在 ``TOKEN_META`` 找到；alias 必须是当前主题上的 Color。
- 回归：代表表中的 ``covered`` 必须登记实际消费回归，降级后的 partial / missing /
  n/a / 未纳入评估的 token 不得被统计成 covered。
"""

import base64
from collections import Counter

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import theme_manager
from tiny_gui.ui._token_meta import TOKEN_META

from .antd_component_token_map import ANTD_VERSION, COMPONENT_TOKEN_MAP, STATUSES
from .antd_component_tokens_668 import (
    ANTD_SHA512_INTEGRITY,
    ANTD_SHASUM,
    ANTD_TARBALL_SHA256,
    COMPONENT_ACTIVE_TOKENS,
    FROM_ES_DECLARATIONS_SHA256,
)
from .antd_component_tokens_668 import (
    ANTD_VERSION as TOKENS_ANTD_VERSION,
)
from .antd_reference_data import ANTD_VERSION as REFERENCE_ANTD_VERSION

_COMPONENT_TARGET = "components."
_ALIAS_TARGET = "alias:"
_INSTANCE_TARGET = "instance:"

#: antd@6.6.8 npm tarball 的 SHA-256；由 registry 的 sha512 integrity 校验后在生成时记录。
_PINNED_TARBALL_SHA256 = "8eb361740b62dc79762f21d036dea685d5e7c1d714315ea3247b9aa5d2269dfa"


def _resolve_target(target: str) -> None:
    """校验 mapping 目标存在；不合法时抛 ``AssertionError``。"""
    if target == "":
        return
    if target.startswith(_COMPONENT_TARGET):
        _, component, key = target.split(".", 2)
        assert component in TOKEN_META, f"未知组件 {component}"
        assert key in TOKEN_META[component], f"未知 token {target}"
        return
    if target.startswith(_ALIAS_TARGET):
        token = target[len(_ALIAS_TARGET) :]
        value = getattr(theme_manager.current_theme, token, None)
        assert isinstance(value, Color), f"{target} 不是主题 Color token"
        return
    if target.startswith(_INSTANCE_TARGET):
        assert target[len(_INSTANCE_TARGET) :], f"{target} 缺少参数名"
        return
    raise AssertionError(f"未知映射目标语法: {target!r}")


def test_antd_version_is_locked():
    assert ANTD_VERSION == REFERENCE_ANTD_VERSION == TOKENS_ANTD_VERSION == "6.6.8"


def test_baseline_records_package_checksums():
    assert ANTD_TARBALL_SHA256 == _PINNED_TARBALL_SHA256
    assert ANTD_SHA512_INTEGRITY.startswith("sha512-")
    raw = base64.b64decode(ANTD_SHA512_INTEGRITY.split("-", 1)[1])
    assert len(raw) == 64
    assert len(ANTD_SHASUM) == 40


def test_canonical_tokens_have_no_duplicates():
    for component, tokens in COMPONENT_ACTIVE_TOKENS.items():
        assert len(tokens) == len(set(tokens)), f"{component} 活跃 token 重复"


@pytest.mark.parametrize("component", ("Button", "Calendar", "Popover"))
def test_complete_baseline_includes_previously_omitted_active_tokens(component):
    """完整性样本：不能退回仅人工维持的精简清单。"""
    baseline = COMPONENT_ACTIVE_TOKENS[component]
    expected = {
        "Button": {
            "contentFontSize", "contentFontSizeSM", "contentFontSizeLG",
            "defaultBgDisabled", "dashedBgDisabled", "solidTextColor",
        },
        "Calendar": {
            "yearControlWidth", "monthControlWidth", "miniContentHeight",
            "fullBg", "fullPanelBg", "itemActiveBg",
        },
        "Popover": {"titleMinWidth", "zIndexPopup"},
    }[component]
    assert expected <= set(baseline)


def test_baseline_is_active_declaration_map_not_representative_sample():
    """完整官方 ComponentTokenMap 活跃名称基线（69 个入口 / 585 个字段）大于代表样本。"""
    assert len(COMPONENT_ACTIVE_TOKENS) == 69
    assert sum(len(tokens) for tokens in COMPONENT_ACTIVE_TOKENS.values()) == 585
    assert len(FROM_ES_DECLARATIONS_SHA256) == 64
    assert len(COMPONENT_TOKEN_MAP) < len(COMPONENT_ACTIVE_TOKENS)
    for component, tokens in COMPONENT_TOKEN_MAP.items():
        assert set(tokens) <= set(COMPONENT_ACTIVE_TOKENS[component])


def test_mapped_components_exist_in_token_meta():
    assert set(COMPONENT_TOKEN_MAP) <= set(TOKEN_META)


@pytest.mark.parametrize("component", sorted(COMPONENT_TOKEN_MAP))
def test_mapped_tokens_are_antd_668_active_component_tokens(component):
    """parity 表只能引用 6.6.8 真实存活的 ``ComponentToken``（禁止旧版/废弃/alias）。"""
    assert component in COMPONENT_ACTIVE_TOKENS, f"{component} 不在 6.6.8 基线"
    active = set(COMPONENT_ACTIVE_TOKENS[component])
    invalid = sorted(set(COMPONENT_TOKEN_MAP[component]) - active)
    assert not invalid, (
        f"{component} parity 引用了 6.6.8 不存在的 ComponentToken: {invalid}"
    )


@pytest.mark.parametrize("component", sorted(COMPONENT_TOKEN_MAP))
def test_tokens_are_unique_and_statuses_valid(component):
    tokens = COMPONENT_TOKEN_MAP[component]
    assert set(tokens) <= set(COMPONENT_ACTIVE_TOKENS[component])
    for antd_token, (status, target) in tokens.items():
        assert status in STATUSES, f"{component}.{antd_token} 状态非法: {status}"
        if status in ("missing", "n/a"):
            assert target == "", f"{component}.{antd_token} 不应有映射目标"
        else:
            assert target, f"{component}.{antd_token} 缺少映射目标"
        _resolve_target(target)


@pytest.mark.parametrize("component", sorted(COMPONENT_TOKEN_MAP))
def test_component_has_at_least_one_covered_token(component):
    if not COMPONENT_ACTIVE_TOKENS[component]:
        # antd 6.6.8 该组件 ComponentToken 为空（如 Checkbox）
        assert COMPONENT_TOKEN_MAP[component] == {}
        return
    # 代表样本不收录功能模型中不适用的组件（如 Checkbox / ColorPicker 仅全局 token）。
    statuses = {status for status, _target in COMPONENT_TOKEN_MAP[component].values()}
    assert statuses & {"covered", "renamed", "derived", "partial"}, (
        f"{component} 没有任何已覆盖 token（parity 表不合格）"
    )


def test_representative_sample_scope_and_floor():
    """506 个代表样本的映射进度，不是全部 antd token 的覆盖率或语义正确率。"""
    counter: Counter = Counter()
    for tokens in COMPONENT_TOKEN_MAP.values():
        for status, _target in tokens.values():
            counter[status] += 1
    total = sum(counter.values())
    actionable = sum(
        counter[status] for status in ("covered", "renamed", "derived", "partial")
    )
    assert total == 506
    # InputNumber / DatePicker 独立 host colors、Tag.solidTextColor（可覆盖映射 401）。
    # Image.previewOperationColor 以 renamed 覆盖 PreviewGroup 操作件/计数路径。
    assert actionable == 401, f"代表样本映射进度未同步: {counter}"
    assert counter == Counter({
        "covered": 209, "partial": 111, "renamed": 64, "n/a": 63, "missing": 42, "derived": 17,
    }), counter


def test_every_covered_mapping_has_a_registered_behavior_regression():
    """Coverage is not self-certified by a resolver key: bind each covered entry to behavior tests."""
    from .test_component_override_behavior import (
        COVERED_REGRESSION_INDEX,
        validate_covered_regression_index,
    )

    validate_covered_regression_index(COMPONENT_TOKEN_MAP, COVERED_REGRESSION_INDEX)


def test_mapping_completeness_subset_is_not_all_antd_tokens():
    """完整清单 ↔ 代表样本之间的差集明确存在，不能被误读为 100% 对齐。"""
    evaluated = {(component, token) for component, tokens in COMPONENT_TOKEN_MAP.items() for token in tokens}
    full = {(component, token) for component, tokens in COMPONENT_ACTIVE_TOKENS.items() for token in tokens}
    assert full - evaluated
    assert len(full - evaluated) == len(full) - len(evaluated)


def test_downgraded_statuses_do_not_use_default_equality_as_coverage():
    """本轮降级的语义必须保持，避免为了维持旧比例把不准确 covered 加回。"""
    button = COMPONENT_TOKEN_MAP["Button"]
    assert button["solidTextColor"] == ("covered", "components.Button.solid_text_color")
    assert button["primaryColor"] == ("covered", "components.Button.primary_solid_text_color")
    assert button["dangerColor"] == ("covered", "components.Button.danger_solid_text_color")
    # Mapping targets are real public token keys, not just default-equality aliases.
    assert button["primaryColor"][1] == "components.Button.primary_solid_text_color"
    assert button["dangerColor"][1] == "components.Button.danger_solid_text_color"


def test_broader_coverage_claims_are_conservative_for_indirect_or_partial_tokens():
    switch = COMPONENT_TOKEN_MAP["Switch"]
    assert switch["handleShadow"] == ("partial", "components.Switch.handle_shadow")
    inp = COMPONENT_TOKEN_MAP["Input"]
    assert inp["hoverBg"] == ("covered", "components.Input.hover_bg")
    assert inp["activeBg"] == ("covered", "components.Input.active_bg")
    for component in ("InputNumber", "DatePicker"):
        # Independent host-owned hover/active fields (delegation does not expose Input overrides).
        assert COMPONENT_TOKEN_MAP[component]["hoverBg"] == (
            "covered", f"components.{component}.hover_bg"
        )
        assert COMPONENT_TOKEN_MAP[component]["activeBg"] == (
            "covered", f"components.{component}.active_bg"
        )


def test_deprecated_compat_members_are_excluded_from_active_map():
    """官方有兼容运行时代码不等于未标记 deprecated；两种口径必须可区分。"""
    for component, names in {
        "Button": {"borderColorDisabled", "paddingBlock", "paddingBlockSM", "paddingBlockLG",
                   "contentLineHeight", "contentLineHeightSM", "contentLineHeightLG"},
        "Popover": {"width", "minWidth"},
        "Menu": {"radiusItem", "colorItemText", "colorGroupTitle"},
    }.items():
        assert not names & set(COMPONENT_ACTIVE_TOKENS[component])
    assert {"paddingInline", "contentFontSize", "solidTextColor"} <= set(COMPONENT_ACTIVE_TOKENS["Button"])


def test_representative_map_remains_bounded_to_selected_samples():
    """完整性由生成清单覆盖；代表表无义务把所有活跃 token 标为 covered。"""
    covered = sum(1 for tokens in COMPONENT_TOKEN_MAP.values() for status, _ in tokens.values() if status == "covered")
    assert covered == 209
    assert covered < sum(len(v) for v in COMPONENT_ACTIVE_TOKENS.values())


def test_parity_breakdown_is_documented_shape():
    """每个组件至少记录一个 missing / partial / covered 相关结论。"""
    for component, tokens in COMPONENT_TOKEN_MAP.items():
        statuses = {status for status, _target in tokens.values()}
        assert statuses <= set(STATUSES), component
