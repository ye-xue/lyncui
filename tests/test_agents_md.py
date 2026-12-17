"""AGENTS.md 契约门禁：分层预算、链接有效性、引用解析与规则归属。

契约分三层（方案 B）：
  - 根契约 ``AGENTS.md``：通用底线 + 门禁 + 路由 + 红线，只对全部任务注入一次；
  - 目录级契约 ``src/**/AGENTS.md``：按路径在工具触达后注入，是该子树规则的唯一展开处；
  - docs 教程：细则 / 示例 / 验收。

因此本测试锁定「分层不塌陷 + 规则不丢失 + 规则在负责它的契约里」，
而不是把领域细则重新钉回根文件。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "AGENTS.md"
CHECKLIST = ROOT / "docs" / "CHECKLIST_component.md"

#: 注入预算是按原始字节计；单条指令链的预算上限（dsh-agent-instructions maxBytes）。
BUDGET = 65536
#: 根契约上限：只留通用底线与索引。第二轮去重后约 22KiB，留少量余量防止细则回涨。
AGENTS_LIMIT = 26000
#: 下限只为「明显内容丢失」兜底，不用于维持篇幅。
AGENTS_FLOOR = 12000
CHECKLIST_LIMIT = 24000

#: 目录级契约：路径 → 该文件必须承接的关键词（防止下沉丢失、被删空或改写成空壳）
NESTED_CONTRACTS = {
    "src/tiny_gui/ui/AGENTS.md": (
        "set_bounds_internal",
        "paint_bounds",
        "effective_xxx",
        "capture=False",
        "尺寸先测内容",
        "构造期依赖",
        "AnimatedProps",
        "should_animate_status",
        "topRight",
        "ComponentType",
        "update_absolute_position(force=True)",
    ),
    "src/tiny_gui/ui/form/AGENTS.md": ("value", "IME", "_hit_rect"),
    "src/tiny_gui/ui/overlay/AGENTS.md": (
        "to_front",
        "sync_focus_trap",
        "dispose",
        "dismiss_on_outside_click",
        "event.target is not self",
    ),
    "src/tiny_gui/ui/window/AGENTS.md": (
        "logical_parent",
        "bubble=False",
        "event.local_x",
        "off(type, callback)",
        "App.create_window()",
    ),
    "src/tiny_gui/core/AGENTS.md": (
        "is_reactive",
        "on_animation_frame",
        "request_repaint",
        "_MAX_DELTA",
        "暂停协议白名单",
        "ErrorBoundary",
        "set_scheduler()",
        "Context 的 `value`",
        "callable()",
        "不可哈希抛",
    ),
    "src/tiny_gui/theme/AGENTS.md": (
        "resolve_component_tokens",
        "effective_xxx",
        "ThemeScope",
    ),
    "src/tiny_gui/platform/AGENTS.md": (
        "TYPE_CHECKING",
        "window_handle",
        "get_backend_capabilities",
    ),
    "src/tiny_gui/ui/layouts/AGENTS.md": (
        "set_bounds_internal",
        "constraints.constrain",
        "get_preferred_size",
    ),
    "src/tiny_gui/ui/effects/AGENTS.md": (
        "_SingleChildEffectBase",
        "paint_bounds",
        "_allows_subtree_culling",
    ),
}
#: 单个目录级契约上限：超过说明把根契约复制回来了，失去按路径注入的意义。
NESTED_LIMIT = 12000

#: 根契约必须保留的不变量（编号是跨文档引用 ABI，正文已下沉但编号不动）
REQUIRED_NUMBERS = [str(i) for i in range(1, 25)]
REQUIRED_SUBSECTIONS = [
    "8.1", "8.2", "8.3", "8.4", "8.5", "8.6", "8.7",
    "9.1", "9.2", "9.3", "9.4",
]

#: 根契约必须保留的通用底线（领域细则改由目录级契约承接，见上表）
ROOT_MUST_HAVE_RULES = {
    "三条门禁": "mypy src",
    "回归用例": "回归 bug",
    "停手条款": "先问",
    "布局出口": "constraints.constrain(w, h)",
    "子组件边界": "set_bounds_internal(x, y, w, h)",
    "paint_bounds": "paint_bounds()",
    "命中矩形分离": "_hit_rect()",
    "无效坐标截断": "int()",
    "透明代理布局": "布局透明代理",
    "disabled 只禁交互": "只禁交互",
    "event.target 守卫": "event.target is not self",
    "on_click Event": "接收原生 `Event`",
    "动画逐帧失效": "每帧 `request_repaint()`",
}


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _anchor_slug(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff \-]", "", s)
    return s.replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    return {
        _anchor_slug(line.lstrip("#").strip())
        for line in _text(path).splitlines()
        if line.startswith("#")
    }


def _section_numbers(text: str) -> set[str]:
    numbers: set[str] = set()
    for line in text.splitlines():
        m = re.match(r"^#{2,4} (\d+)(?:\.(\d+))?[. ]", line)
        if m:
            numbers.add(m.group(1) + (f".{m.group(2)}" if m.group(2) else ""))
    return numbers


def test_root_contract_within_budget() -> None:
    """根契约必须明显低于注入预算（超了尾部规则对模型不可见）。"""
    raw = AGENTS.read_bytes()
    size = len(raw.replace(b"\r\n", b"\n"))
    assert len(raw) < BUDGET, (
        f"AGENTS.md 原始 {len(raw)}B 已达 workspace 预算 {BUDGET}B，注入时会被截断。"
    )
    assert size <= AGENTS_LIMIT, (
        f"AGENTS.md {size}B 超过 {AGENTS_LIMIT}B 门禁。"
        "新增规则前先判断它属于哪个目录：该目录特有的细节放 src/**/AGENTS.md。"
    )
    assert size > AGENTS_FLOOR, f"AGENTS.md 仅 {size}B，疑似内容丢失"


def test_checklist_exists_and_bounded() -> None:
    text = _text(CHECKLIST)
    assert len(text.encode("utf-8")) <= CHECKLIST_LIMIT
    for keyword in ("开发规范检查清单", "常见陷阱速查", "新建组件交付协议", "历史事故回归清单"):
        assert keyword in text, f"CHECKLIST 缺少小节：{keyword}"
    rows = [x for x in text.splitlines() if x.strip().startswith("|")]
    assert len(rows) >= 45, f"CHECKLIST 表格行仅 {len(rows)}，疑似清单被删减"


def test_all_links_and_anchors_resolve() -> None:
    """根契约与所有目录级契约的相对链接都必须可达。"""
    bad: list[str] = []
    docs = [AGENTS, CHECKLIST] + [ROOT / rel for rel in NESTED_CONTRACTS]
    for doc in docs:
        text = _text(doc)
        for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", text):
            target = m.group(2).strip()
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            path_part, _, anchor = target.partition("#")
            if not path_part:
                continue
            resolved = (doc.parent / path_part).resolve()
            if not resolved.exists():
                bad.append(f"{doc.relative_to(ROOT).as_posix()}: missing file: {target}")
            elif anchor and anchor not in _anchors(resolved):
                bad.append(f"{doc.relative_to(ROOT).as_posix()}: missing anchor: {target}")
    assert not bad, "存在断链：\n" + "\n".join(bad)


def test_nested_contracts_exist_and_stay_small() -> None:
    """目录级契约必须存在、非空、带齐关键规则，且不得把根契约整段复制。"""
    problems: list[str] = []
    for rel, keywords in NESTED_CONTRACTS.items():
        path = ROOT / rel
        if not path.exists():
            problems.append(f"{rel}: 文件缺失")
            continue
        text = _text(path)
        size = len(text.encode("utf-8"))
        if size > NESTED_LIMIT:
            problems.append(f"{rel}: {size}B 超过 {NESTED_LIMIT}B，应只保留该目录特有规则")
        missing = [kw for kw in keywords if kw not in text]
        if missing:
            problems.append(f"{rel}: 缺少关键规则 {missing}")
        if not text.startswith("# "):
            problems.append(f"{rel}: 缺少一级标题")
    assert not problems, "目录级契约不合规：\n" + "\n".join(problems)


def test_root_indexes_every_nested_contract() -> None:
    """根契约的任务路由 / 目录入口必须索引每个已存在的目录级契约。"""
    text = _text(AGENTS)
    missing = [
        rel for rel in NESTED_CONTRACTS
        if (ROOT / rel).exists() and rel not in text
    ]
    assert not missing, f"根 AGENTS.md 未索引这些目录级契约：{missing}"


def test_root_keeps_section_numbers_and_universal_rules() -> None:
    """编号是跨文档引用 ABI；根契约只保留通用底线与红线，不再钉领域细则。"""
    text = _text(AGENTS)
    numbers = _section_numbers(text)
    missing = [f"§{n}" for n in REQUIRED_NUMBERS if n not in numbers]
    missing += [f"§{s}" for s in REQUIRED_SUBSECTIONS if s not in numbers]
    assert not missing, f"根契约缺少编号（跨文档引用会失效）：{missing}"

    absent = [name for name, kw in ROOT_MUST_HAVE_RULES.items() if kw not in text]
    assert not absent, f"根契约缺少关键规则：{absent}"


def test_cross_references_from_docs_resolve() -> None:
    """docs / README / benchmarks 中的 `AGENTS §N` 必须指向根契约存在的编号。"""
    agents_numbers = _section_numbers(_text(AGENTS))
    ref_re = re.compile(r"AGENTS(?:\.md)?\s*§\s*(\d+(?:\.\d+)?)")
    broken: list[str] = []
    candidates = [ROOT / "README.md"]
    candidates += list((ROOT / "docs").rglob("*.md"))
    candidates += list((ROOT / "benchmarks").rglob("*.md"))
    for path in candidates:
        if not path.exists():
            continue
        for m in ref_re.finditer(_text(path)):
            if m.group(1) not in agents_numbers:
                rel = path.relative_to(ROOT).as_posix()
                broken.append(f"{rel}: §{m.group(1)}")
    assert not broken, "跨文档引用失效：\n" + "\n".join(broken)


def test_total_instruction_budget() -> None:
    """根契约 + 一个目录级契约同时注入时，不得逼近 64KiB 预算。"""
    nested = [ROOT / rel for rel in NESTED_CONTRACTS if (ROOT / rel).exists()]
    worst = max((len(_text(p).encode("utf-8")) for p in nested), default=0)
    root = len(_text(AGENTS).encode("utf-8"))
    combined = root + worst
    assert combined < BUDGET, (
        f"根契约 {root}B + 最大目录契约 {worst}B = {combined}B 超过单链预算 {BUDGET}B"
    )
