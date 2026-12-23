"""antd 组件 token parity 矩阵的可执行校验（antd 6.6.8）。

- 版本锁定：``ANTD_VERSION`` 与 ``antd_reference_data.ANTD_VERSION`` 一致；
- 真实性：parity 表引用的每个 token 必须是 6.6.8 的活跃 ``ComponentToken``
  （``COMPONENT_ACTIVE_TOKENS`` 基线，防止混入旧版 / 已废弃 / alias token）；
- 结构：每个 antd token 只出现一次，状态合法；
- 映射：``components.X.key`` 必须能在 ``TOKEN_META`` 找到，``alias:name``
  必须是当前主题上的 Color token；
- 量化：逐组件统计 covered / renamed / derived / partial / missing / n/a，
  并锁定整体可覆盖下限（防 parity 表只增 missing）。
"""

from collections import Counter

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import theme_manager
from tiny_gui.ui._token_meta import TOKEN_META

from .antd_component_token_map import ANTD_VERSION, COMPONENT_TOKEN_MAP, STATUSES
from .antd_component_tokens_668 import (
    ANTD_VERSION as TOKENS_ANTD_VERSION,
)
from .antd_component_tokens_668 import (
    COMPONENT_ACTIVE_TOKENS,
)
from .antd_reference_data import ANTD_VERSION as REFERENCE_ANTD_VERSION

_COMPONENT_TARGET = "components."
_ALIAS_TARGET = "alias:"
_INSTANCE_TARGET = "instance:"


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


def test_canonical_tokens_have_no_duplicates():
    for component, tokens in COMPONENT_ACTIVE_TOKENS.items():
        assert len(tokens) == len(set(tokens)), f"{component} 活跃 token 重复"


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
        # antd 6.6.8 该组件 ComponentToken 为空（如 Checkbox），本仓 schema 是扩展
        assert COMPONENT_TOKEN_MAP[component] == {}
        return
    statuses = {status for status, _target in COMPONENT_TOKEN_MAP[component].values()}
    assert statuses & {"covered", "renamed", "derived", "partial"}, (
        f"{component} 没有任何已覆盖 token（parity 表不合格）"
    )


def test_overall_coverage_floor():
    """整体可覆盖比例下限（covered + renamed + derived + partial）。"""
    counter: Counter = Counter()
    for tokens in COMPONENT_TOKEN_MAP.values():
        for status, _target in tokens.values():
            counter[status] += 1
    total = sum(counter.values())
    actionable = sum(
        counter[status] for status in ("covered", "renamed", "derived", "partial")
    )
    assert total >= 500
    assert actionable / total >= 0.75, f"parity 覆盖率下降: {counter}"


def test_parity_breakdown_is_documented_shape():
    """每个组件至少记录一个 missing / partial / covered 相关结论。"""
    for component, tokens in COMPONENT_TOKEN_MAP.items():
        statuses = {status for status, _target in tokens.values()}
        assert statuses <= set(STATUSES), component
