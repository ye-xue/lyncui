"""组件级覆盖（``SeedTokens(components=...)``）的校验与兜底。

校验分两处执行：

- ``theme_manager.register()`` 时由 ``ui/__init__.py`` 注册的 validator 调用；
- 直接构造 ``Theme``（未经 manager）时，resolver / metrics 首次解析兜底调用。

规则（ADR 0006）：
- 未知组件 / 未知 key / 类型错误抛 ``ValueError``，错误信息列出可用项；
- 没有独立 schema 的公开组件名给出明确别名（``RangePicker`` → ``DatePicker``）
  或“暂不支持”的替代入口，不静默接受无效覆盖；
- 多 schema 组件（``Button`` / ``Segmented`` / ``TreeSelect`` / ``Console`` /
  ``Skeleton``）按实际消费的 schema 并集放行 key；
- 颜色接受 ``Color`` 或 ``"#RRGGBB"``；显式 ``None`` 表示恢复该 key 的派生默认；
- 尺寸接受 ``int`` / ``float``（非 bool、有限、>= 0）。
"""

import difflib
import math
import re
from typing import Any, Dict, Mapping, Set, Tuple

from ..core import Color

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

#: InputNumber 委托给内部 Input 的控件 key（自身 schema 只有 ``stepper_width``）。
_INPUT_NUMBER_DELEGATED_KEYS = {
    "height",
    "font_size",
    "padding_x",
    "padding_y",
    "icon_gap",
    "addon_pad_x",
    "resize_handle_size",
}


def _available_components() -> Set[str]:
    from ._component_tokens import COLOR_SCHEMAS
    from ._metrics import COMPONENT_METRICS_SCHEMA, COMPONENT_METRICS_SCHEMAS

    return set(COLOR_SCHEMAS) | set(COMPONENT_METRICS_SCHEMA) | set(COMPONENT_METRICS_SCHEMAS)


def _schemas(component: str) -> Tuple[Set[str], Set[str]]:
    """返回 (颜色 key, 尺寸 key)；多 schema 组件取并集。"""
    from ._component_tokens import COLOR_SCHEMAS
    from ._metrics import component_metric_keys

    color_keys = set(COLOR_SCHEMAS.get(component, {}))
    return color_keys, component_metric_keys(component)


def _unknown_key_hint(component: str, key: str) -> str:
    """未知 key 的替代入口提示（空字符串表示无额外提示）。"""
    if component == "InputNumber" and key in _INPUT_NUMBER_DELEGATED_KEYS:
        return (
            " InputNumber's control geometry comes from its internal Input; "
            "write components={'Input': {...}} instead."
        )
    return ""


def _validate_color(component: str, key: str, value: Any) -> None:
    # 颜色覆盖允许 None：默认派生值保留，apply 阶段跳过 None 即恢复默认。
    # 不用「可选扩展字段」做特例，所有颜色 key 契约一致。
    if value is None:
        return
    if isinstance(value, Color):
        return
    if isinstance(value, str) and _HEX_COLOR.match(value):
        return
    raise ValueError(
        f"Component override '{component}.{key}' must be Color or '#RRGGBB', "
        f"got {type(value).__name__}: {value!r}"
    )


def _validate_size(component: str, key: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Component override '{component}.{key}' must be int/float, "
            f"got {type(value).__name__}: {value!r}"
        )
    if not math.isfinite(value) or value < 0:
        raise ValueError(
            f"Component override '{component}.{key}' must be finite and >= 0, got {value!r}"
        )


def validate_component_overrides(components: Mapping[str, Mapping[str, Any]]) -> None:
    """校验 ``SeedTokens.components``；非法输入抛 ``ValueError``。"""
    from ._metrics import (
        COMPONENT_METRICS_ALIASES,
        COMPONENT_METRICS_PENDING,
        COMPONENT_OVERRIDE_ALIASES,
    )

    available_components = _available_components()
    for component, values in components.items():
        if component in COMPONENT_METRICS_ALIASES:
            parent = COMPONENT_METRICS_ALIASES[component]
            raise ValueError(
                f"Component '{component}' reuses the '{parent}' schema; "
                f"write components={{'{parent}': {{...}}}} instead. "
                f"Available components: {sorted(available_components)}"
            )
        if component in COMPONENT_METRICS_PENDING:
            hint = COMPONENT_METRICS_PENDING[component]
            raise ValueError(
                f"Component '{component}' has no component-level token schema yet; "
                f"{hint}. Available components: {sorted(available_components)}"
            )
        if component not in available_components:
            suggestions = difflib.get_close_matches(
                component, sorted(available_components), n=3
            )
            hint = f" Did you mean: {suggestions}?" if suggestions else ""
            raise ValueError(
                f"Unknown component '{component}' in components override.{hint} "
                f"Available components: {sorted(available_components)}"
            )
        if not isinstance(values, Mapping):
            raise ValueError(
                f"Component override '{component}' must be a mapping of token -> value, "
                f"got {type(values).__name__}"
            )

        color_keys, metric_keys = _schemas(component)
        available_keys = color_keys | metric_keys
        key_aliases: Dict[str, str] = COMPONENT_OVERRIDE_ALIASES.get(component, {})
        for key, value in values.items():
            canonical = key_aliases.get(key, key)
            if canonical not in available_keys:
                hint = _unknown_key_hint(component, key)
                raise ValueError(
                    f"Unknown token '{component}.{key}' in components override. "
                    f"Available tokens: {sorted(available_keys)}{hint}"
                )
            if canonical in color_keys:
                _validate_color(component, key, value)
            else:
                _validate_size(component, key, value)


def ensure_component_overrides_valid(theme: Any) -> None:
    """resolver / metrics 的兜底校验（每个 Theme 实例只执行一次）。"""
    if getattr(theme, "_component_overrides_validated", False):
        return
    components = theme.components
    if components:
        validate_component_overrides(components)
    setattr(theme, "_component_overrides_validated", True)


__all__ = ["validate_component_overrides", "ensure_component_overrides_valid"]
