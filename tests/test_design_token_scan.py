"""设计令牌纪律扫描（审计 docs/AUDIT_design_2026-11-30.md §十一「建议新增测试基线」）。

把「不可协商」的视觉令牌纪律固化为回归测试，防止后续改动重新引入：

- **字重纪律**（GUIDE_design §2.2 / 审计 §4.2）：产品 UI 内部强调只允许 400/600；
  780 / 700 只保留给**用户显式粗体**（``Text(bold=True)`` / Console ``line.bold``）。
- **颜色纪律**（AGENTS §6 / §16）：禁止 ``Color.from_rgb*`` 与渲染期硬编码
  ``#RRGGBB``（仅允许 token 定义层与 docstring 白名单）。
"""

import re
from pathlib import Path
from typing import List

UI_ROOT = Path(__file__).resolve().parents[1] / "src" / "lyncui" / "ui"

#: 允许出现 ``weight=700`` 的文件（仅用户显式粗体出口）
WEIGHT_700_WHITELIST = {
    "display/text.py",  # Text.bold=True
    "feedback/console.py",  # 日志行 line.bold（用户数据）
}

#: 允许出现 ``#RRGGBB`` 的文件（令牌定义 / docstring 示例）
HEX_COLOR_WHITELIST = {
    "_component_tokens.py",
    "_semantic_colors.py",
    "_metrics.py",
    "display/svg.py",
}


def _iter_py_files() -> List[Path]:
    return sorted(UI_ROOT.rglob("*.py"))


def _rel(path: Path) -> str:
    return path.relative_to(UI_ROOT).as_posix()


def test_no_internal_weight_700():
    """组件内部不得再出现 700 强调（只允许用户显式粗体出口）。"""
    offenders = []
    for path in _iter_py_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if re.search(r"weight\s*=\s*700", line) and _rel(path) not in WEIGHT_700_WHITELIST:
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert offenders == [], "内部 700 字重越权（应 600）:\n" + "\n".join(offenders)


def test_no_weight_500():
    """产品 UI 不再使用 500 档字重（GUIDE_design §2.2 只允许 400/600）。"""
    offenders = []
    for path in _iter_py_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if re.search(r"weight\s*=\s*500", line):
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert offenders == [], "出现 500 字重:\n" + "\n".join(offenders)


def test_no_color_from_rgb():
    """颜色一律经主题 token / resolver，禁止 Color.from_rgb* 构造（AGENTS §16）。"""
    offenders = []
    for path in _iter_py_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "Color.from_rgb" in line:
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert offenders == [], "禁止 Color.from_rgb*:\n" + "\n".join(offenders)


def test_no_hardcoded_hex_colors_outside_token_layer():
    """渲染期不得硬编码 #RRGGBB（token 定义层与 docstring 白名单除外）。"""
    offenders = []
    for path in _iter_py_files():
        if _rel(path) in HEX_COLOR_WHITELIST:
            continue
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if re.search(r"#[0-9a-fA-F]{6}", line):
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert offenders == [], "渲染期硬编码颜色:\n" + "\n".join(offenders)
