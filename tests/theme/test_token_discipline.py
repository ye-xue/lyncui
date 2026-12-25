"""主题 token 消费纪律测试（T8 + B4 扩展）。

把「组件不得直接读 Map / 不得硬编码 spacing」变成可执行规则：

- 组件目录（``src/lyncui/ui``）不得出现 EP ramp 读取
  （``_light3/5/7/8/9``、``_dark2``、``getattr(theme, f"..._light")``）；
- 选中面不得使用 ``primary_light9``，统一 ``primary_bg``；
- T5–T7 已迁移组件（Button / Tag / Alert）不得硬编码非零 padding/spacing；
- **B4 扩展（全量组件）**：不得出现正整数字面量的 ``radius`` / ``border_radius`` /
  ``padding*`` / ``spacing`` / ``gap`` / ``font_size``（0 重置与尺寸派生表达式豁免；
  字面量应走 ``current_theme`` / resolver / ``*_metrics()``）；
- **B4 死 key**：``ui/_metrics.py`` 的每个 schema key 必须至少被一个组件源码
  以 ``metrics["key"]`` 形式读取（防止 B0 新增 key 无人接线）。

允许模块：``_semantic_colors.py`` / ``_component_tokens.py`` / ``_metrics.py``
是 Map → Component 的唯一解析层（也是唯一允许出现令牌字面量的位置）。
"""

import ast
import re
from pathlib import Path

_UI_ROOT = Path(__file__).resolve().parents[2] / "src" / "lyncui" / "ui"
_EXCLUDED = {"_semantic_colors.py", "_component_tokens.py", "_metrics.py"}

_RAMP_PATTERNS = (
    re.compile(r"_light[35789]\b"),
    re.compile(r"_dark2\b"),
    re.compile(r"getattr\(\s*[^,]+,\s*f[\"'][^\"']*_light"),
)

_SELECTION_FILES = (
    "form/select.py",
    "navigation/menu.py",
    "form/_time_panel.py",
    "display/tree.py",
    "form/transfer.py",
    "display/virtual_table/render/render_mixin.py",
)

_MIGRATED_COMPONENTS = (
    "display/button.py",
    "display/tag.py",
    "feedback/alert.py",
)

_HARDCODED_SPACING = re.compile(r"\b(?:padding|spacing)\s*=\s*[1-9]\d*")


def _component_sources():
    for path in sorted(_UI_ROOT.rglob("*.py")):
        if path.name in _EXCLUDED:
            continue
        yield path


def _code_lines(path: Path):
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith("#"):
            continue
        yield lineno, line


def test_no_ep_ramp_reads_in_components():
    violations = []
    for path in _component_sources():
        for lineno, line in _code_lines(path):
            for pattern in _RAMP_PATTERNS:
                if pattern.search(line):
                    violations.append(f"{path.relative_to(_UI_ROOT)}:{lineno}: {line.strip()}")
    assert not violations, "组件不得直接读取 EP ramp / Map token:\n" + "\n".join(violations)


def test_selection_surface_uses_primary_bg():
    violations = []
    for path in _component_sources():
        for lineno, line in _code_lines(path):
            if "primary_light9" in line:
                violations.append(f"{path.relative_to(_UI_ROOT)}:{lineno}: {line.strip()}")
    assert not violations, "选中面必须使用 primary_bg:\n" + "\n".join(violations)


def test_selection_surface_consumers_use_surface_resolver():
    # Phase 1 起选中面可由三个入口解析：
    # - ``surface_colors``（跨组件状态面 resolver）
    # - 组件 token 解析器（``<component>_tokens()`` / ``_tokens()``，内部消费 surface_colors）
    # - Phase 2 ``resolve_component_tokens()``（静态颜色 token，默认值内部消费 surface_colors）
    markers = ("surface_colors", "select_tokens", "table_tokens", "_tokens()", "resolve_component_tokens")
    for relative in _SELECTION_FILES:
        source = (_UI_ROOT / relative).read_text(encoding="utf-8")
        assert any(marker in source for marker in markers), (
            f"{relative} 应通过 surface_colors / 组件 token 解析器消费选中面"
        )


def test_migrated_components_have_no_hardcoded_spacing():
    violations = []
    for relative in _MIGRATED_COMPONENTS:
        path = _UI_ROOT / relative
        for lineno, line in _code_lines(path):
            if _HARDCODED_SPACING.search(line):
                violations.append(f"{relative}:{lineno}: {line.strip()}")
    assert not violations, "已迁移组件不得硬编码非零 padding/spacing:\n" + "\n".join(violations)


# ==================== B4 扩展：全量组件的令牌字面量纪律 ====================

#: 字面量参数名 → 规则名（正整数常量即违规；0 重置 / 表达式派生不算）
_RADIUS_ARGS = {"radius", "border_radius"}
_SPACING_ARGS = {
    "padding",
    "padding_x",
    "padding_y",
    "padding_v",
    "padding_h",
    "spacing",
    "gap",
    "row_gap",
    "item_gap",
    "margin",
}
_FONT_ARGS = {"font_size", "size"}

#: 显式豁免：(相对路径, 参数名) → 原因。新增豁免必须写明为什么它不是主题令牌。
_LITERAL_ALLOWLIST: dict = {}


def _call_keyword_literals(path: Path, arg_names):
    """遍历文件 AST，产出 ``(lineno, arg, value)``：参数值为正整数常量。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg not in arg_names:
                continue
            value = keyword.value
            if not isinstance(value, ast.Constant):
                continue
            raw = value.value
            if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
                continue
            yield node.lineno, keyword.arg, raw


def _literal_violations(arg_names):
    violations = []
    for path in _component_sources():
        relative = str(path.relative_to(_UI_ROOT)).replace("\\", "/")
        for lineno, arg, value in _call_keyword_literals(path, arg_names):
            if (relative, arg) in _LITERAL_ALLOWLIST:
                continue
            violations.append(f"{relative}:{lineno}: {arg}={value}")
    return violations


def test_no_hardcoded_radius_literals():
    violations = _literal_violations(_RADIUS_ARGS)
    assert not violations, "组件不得硬编码正整数圆角（走 border_radius_* / metrics）:\n" + "\n".join(
        violations
    )


def test_no_hardcoded_spacing_literals():
    violations = _literal_violations(_SPACING_ARGS)
    assert not violations, "组件不得硬编码非零 padding/spacing/gap（走 theme.spacing_* / metrics）:\n" + "\n".join(
        violations
    )


def test_no_hardcoded_font_size_literals():
    """字号必须来自 font_size_* token 或 metrics；``Font(size=...)`` 同样适用。"""
    violations = []
    for path in _component_sources():
        relative = str(path.relative_to(_UI_ROOT)).replace("\\", "/")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg != "size":
                    continue
                value = keyword.value
                if not isinstance(value, ast.Constant):
                    continue
                raw = value.value
                if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
                    continue
                # 只约束字体构造（Font(size=N)）；其他组件的 size= 是档位/枚举，不在此列
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                if name == "Font":
                    violations.append(f"{relative}:{node.lineno}: Font(size={raw})")
            for keyword in node.keywords:
                if keyword.arg != "font_size":
                    continue
                value = keyword.value
                if not isinstance(value, ast.Constant):
                    continue
                raw = value.value
                if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
                    continue
                violations.append(f"{relative}:{node.lineno}: font_size={raw}")
    assert not violations, "组件不得硬编码字号（走 font_size_* / metrics）:\n" + "\n".join(violations)


def test_no_dead_metrics_keys():
    """``_SCHEMA_KEYS`` 的每个 key 必须被至少一个组件源码读取（防 B0 死 key）。"""
    from lyncui.ui._metrics import _SCHEMA_KEYS

    sources = [path.read_text(encoding="utf-8") for path in _component_sources()]
    dead = []
    for schema_name, keys in _SCHEMA_KEYS.items():
        for key in keys:
            needle = f'"{key}"'
            if not any(needle in source for source in sources):
                dead.append(f"{schema_name}.{key}")
    assert not dead, "metrics schema 存在无人读取的死 key:\n" + "\n".join(dead)


def test_control_metrics_calls_pass_own_component_name():
    """``control_metrics`` 调用必须传 ``component=``（Phase 0.1 回归）。

    未传时只消费 ``Control`` 覆盖，``components={"<组件>": {...}}`` 静默失效
    （历史问题：Segmented / TreeSelect / Console / Skeleton）。
    """
    violations = []
    for path in _component_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name != "control_metrics":
                continue
            if not any(keyword.arg == "component" for keyword in node.keywords):
                violations.append(f"{path.relative_to(_UI_ROOT)}:{node.lineno}")
    assert not violations, "control_metrics 未传 component（组件覆盖会失效）:\n" + "\n".join(
        violations
    )
