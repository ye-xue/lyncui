"""B4-4：每个 metrics schema key 的组件覆盖（``SeedTokens(components=...)``）生效。

逐个 schema / key 断言「覆盖值 → ``_table`` 解析结果」链路完整：保证新增的每个
key 都不会因为 schema 缺失 / 校验器拒绝 / 合并逻辑丢失而静默失效。

说明：
- 使用 ``_table(schema, alias)`` 直接验证覆盖合并层（与组件读取层解耦，组件级读取由
  ``test_theme_component_override_consumption.py``、``test_theme_metrics_b2a/b2c`` 等用例覆盖）；
- 多 schema 组件（Button / Segmented / TreeSelect / Console / Skeleton）按
  ``COMPONENT_METRICS_SCHEMAS`` 的并集选取别名：例如 ``button`` schema 的别名是
  ``Button``（``control`` + ``button`` 并集），不再是“无法覆盖”；
- 多档 schema 取 MEDIUM 档断言（覆盖会合并到所有档）。
"""

import itertools

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui._metrics import (
    _SCHEMA_KEYS,
    COMPONENT_METRICS_SCHEMA,
    COMPONENT_METRICS_SCHEMAS,
    METRICS_SCHEMAS,
    _table,
)
from lyncui.ui.enums import ComponentSize

_seq = itertools.count()
_SIZES = (ComponentSize.SMALL, ComponentSize.MEDIUM, ComponentSize.LARGE)

#: schema → 消费该 schema 的组件名（优先第一个；多 schema 组件按并集登记）
_ALIASES: dict = {}
for _component, _schemas in COMPONENT_METRICS_SCHEMAS.items():
    for _schema in _schemas:
        _ALIASES.setdefault(_schema, _component)


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


@pytest.mark.parametrize("schema", sorted(_SCHEMA_KEYS))
def test_every_schema_key_overridable(schema, restore_theme):
    alias = _ALIASES[schema]
    keys = _SCHEMA_KEYS[schema]
    values = {key: 1000 + index for index, key in enumerate(keys)}
    assert len(values) == len(keys)

    name = f"_b4_override_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, components={alias: values})))
    theme_manager.set_theme(name)

    table = _table(schema, alias)
    # 覆盖应合并到该 schema 构建出的所有档位
    metrics = table[ComponentSize.MEDIUM]
    for key, expected in values.items():
        assert metrics[key] == expected, f"{schema}.{key}"
        for size in table:
            if size in _SIZES:
                assert table[size][key] == expected, f"{schema}.{key}@{size.value}"


def test_component_alias_schema_parity():
    """每个内部 schema 都必须有公开组件别名，否则组件覆盖被校验器拒绝。"""
    missing = sorted(set(_SCHEMA_KEYS) - set(_ALIASES))
    assert not missing, missing
    for component, schema_name in COMPONENT_METRICS_SCHEMA.items():
        assert METRICS_SCHEMAS[component] is METRICS_SCHEMAS[schema_name]


def test_multi_schema_components_declare_their_extra_schemas():
    """多 schema 组件的并集必须覆盖组件实际读取的全部 schema（Phase 0.1）。"""
    expected_extra = {
        "Button": "button",
        "Segmented": "control",
        "TreeSelect": "control",
        "Console": "control",
        "Skeleton": "control",
    }
    for component, extra_schema in expected_extra.items():
        assert extra_schema in COMPONENT_METRICS_SCHEMAS[component], component
        for schema_name in COMPONENT_METRICS_SCHEMAS[component]:
            assert schema_name in _SCHEMA_KEYS, (component, schema_name)
