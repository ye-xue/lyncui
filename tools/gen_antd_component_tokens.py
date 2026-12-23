"""从锁定版本的 antd npm 包生成 ``tests/theme/antd_component_tokens_668.py``。

仅维护时运行；普通 pytest 不依赖 Node / npm / 网络。依赖只有 Python 标准库。

用法::

    python tools/gen_antd_component_tokens.py --tgz antd-6.6.8.tgz
    python tools/gen_antd_component_tokens.py --from-es path/to/package/es --check

输入是 antd 官方包（SHA-512 随 npm registry 的 integrity 锁定）：
``package/es/theme/interface/components.d.ts`` 的 ``ComponentTokenMap`` 决定公开的
ComponentToken 组件集合，``package/es/<component>/style`` 的 TypeScript 声明
决定每个组件实际可传入的字段（``interface ComponentToken``，递归解析 extends，
并移除 ``@deprecated`` 字段）。``_strip_comments`` 必须保留逐行的废弃标记；
否则接口解析器拿不到 JSDoc。解析不加载 Node 包，因此不会因为本机 Node 版本
不能运行 antd 而漂移。

本工具只产出“声明层面的活跃组件 token 名清单”；它是完整基线，不代表本仓已
实现/可覆盖，也不代表本仓与 antd 的运行时语义完全相同。语义归类见
``tests/theme/antd_component_token_map.py``（代表样本）。
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import io
import json
import re
import sys
import tarfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tests" / "theme" / "antd_component_tokens_668.py"
ANTD_VERSION = "6.6.8"
ANTD_TARBALL_URL = "https://registry.npmjs.org/antd/-/antd-6.6.8.tgz"
#: 来自 npm registry ``dist.integrity``（sha512）。不要从解压后内容反向计算后回填。
ANTD_SHA512_INTEGRITY = (
    "sha512-e+hDj/0myqbLBn8UGS0dYhPROAENruNscWe4gzyTnwx7yTip7D72wJUNxtsTplPXwRM1Mo4tXNSgaSb3UmV3RQ=="
)
#: npm registry ``dist.shasum``（sha1，仅辅助核对，主校验用 sha512）。
ANTD_SHASUM = "efdd0397de161b52b853a56554cdcfa980c58229"
ANTD_RELEASE_TARBALL_SHA256 = "8eb361740b62dc79762f21d036dea685d5e7c1d714315ea3247b9aa5d2269dfa"
GENERATED_AT = "2026-12-23"
#: 真正的废弃注释在此行留下标记；普通 JSDoc（含其中的 "@deprecated" 文字）不进入解析。
_DEPRECATED_MARK = "__tiny_gui_antd_deprecated_field__"
_DEPRECATED_BLOCK_TAG = re.compile(r"(?m)^[\t ]*(?:\*+|/\*+|//+)[\t ]*@deprecated\b")
_DEPRECATED_LINE_TAG = re.compile(r"^[\t ]*//+[\t ]*@deprecated\b")


class DeclarationError(ValueError):
    """声明解析失败；不生成部分结果，避免静默漏 token。"""


def _strip_comments(text: str) -> str:
    """去掉 TS 注释但保留字符串字面量（接口里可能给出 'auto' | true 等类型）。"""
    out: List[str] = []
    i = 0
    quote: Optional[str] = None
    while i < len(text):
        c = text[i]
        if quote is not None:
            out.append(c)
            if c == "\\" and i + 1 < len(text):
                i += 1
                out.append(text[i])
            elif c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"`":
            quote = c
            out.append(c)
            i += 1
            continue
        if text.startswith("//", i):
            nl = text.find("\n", i)
            end = len(text) if nl < 0 else nl
            if _DEPRECATED_LINE_TAG.match(text[i:end]):
                out.append(_DEPRECATED_MARK + "\n")
            if nl < 0:
                break
            out.append("\n")
            i = nl + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise DeclarationError("unterminated block comment")
            if _DEPRECATED_BLOCK_TAG.search(text[i : end + 2]):
                # 接口 regex 只接受声明行；只把语义标记交还解析器，不保留注释正文。
                out.append(_DEPRECATED_MARK + "\n")
            out.append("\n" * text[i : end + 2].count("\n"))
            i = end + 2
            continue
        out.append(c)
        i += 1
    if quote is not None:
        raise DeclarationError("unterminated string literal")
    return "".join(out)


def _strip_generics(text: str) -> str:
    """去掉类型表达式中的泛型实参，保留顶层逗号（用于拆继承列表）。"""
    out: List[str] = []
    depth = 0
    for c in text:
        if c == "<":
            depth += 1
            continue
        if c == ">":
            if depth == 0:
                raise DeclarationError("unbalanced angle brackets in extends")
            depth -= 1
            continue
        if depth == 0:
            out.append(c)
    if depth != 0:
        raise DeclarationError("unbalanced angle brackets in extends")
    return "".join(out)


def _find_matching_brace(text: str, open_index: int) -> int:
    depth = 0
    quote: Optional[str] = None
    i = open_index
    while i < len(text):
        c = text[i]
        if quote is not None:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"`":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise DeclarationError("unbalanced interface body")


@dataclass
class FieldInfo:
    name: str
    type: str
    docs: List[str] = field(default_factory=list)
    deprecated: bool = False


@dataclass
class InterfaceInfo:
    name: str
    bases: List[str]
    fields: List[FieldInfo]


class Declarations:
    """一组 ``.d.ts`` 文件里的接口/类型别名定义（路径用于追踪相对导入）。"""

    def __init__(self, fs: "PackageFS") -> None:
        self._fs = fs
        self._cache: Dict[str, Dict[str, InterfaceInfo]] = {}

    def load(self, dts_path: str) -> Dict[str, InterfaceInfo]:
        if dts_path in self._cache:
            return self._cache[dts_path]
        if not self._fs.exists(dts_path):
            raise DeclarationError(f"missing declaration {dts_path}")
        raw = _strip_comments(self._fs.read_text(dts_path))
        result: Dict[str, InterfaceInfo] = {}
        # Match both exported and local declarations (helper bases can be unexported).
        pat = re.compile(
            r"(?m)^\s*(?:export\s+)?interface\s+(\w+)(?:\s+extends\s+([^\{]+))?\s*\{"
        )
        for m in pat.finditer(raw):
            name = m.group(1)
            open_at = m.end() - 1
            close_at = _find_matching_brace(raw, open_at)
            body = raw[open_at + 1 : close_at]
            bases = _parse_bases(m.group(2) or "")
            fields = _parse_fields(body)
            if name in result:
                raise DeclarationError(f"duplicate interface {name} in {dts_path}")
            result[name] = InterfaceInfo(name, bases, fields)
        # Type aliases of object literal shape (e.g. type Foo = { ... }).
        alias_pat = re.compile(r"(?m)^\s*(?:export\s+)?type\s+(\w+)\s*=\s*\{")
        for m in alias_pat.finditer(raw):
            name = m.group(1)
            open_at = m.end() - 1
            close_at = _find_matching_brace(raw, open_at)
            if name not in result:
                result[name] = InterfaceInfo(name, [], _parse_fields(raw[open_at + 1 : close_at]))
        self._cache[dts_path] = result
        return result

    def resolve(self, dts_path: str, name: str, seen: Optional[Set[str]] = None) -> Dict[str, FieldInfo]:
        seen = seen or set()
        key = f"{dts_path}::{name}"
        if key in seen:
            raise DeclarationError(f"cyclic interface inheritance at {key}")
        if self._fs.exists(dts_path):
            raw_decl = _strip_comments(self._fs.read_text(dts_path))
            if re.search(rf"(?m)^\s*(?:export\s+)?type\s+{re.escape(name)}\s*=\s*object\s*;", raw_decl):
                return {}
        seen.add(key)
        decls = self.load(dts_path)
        if name in decls:
            info = decls[name]
            merged: Dict[str, FieldInfo] = {}
            for base in info.bases:
                merged.update(self._resolve_base(dts_path, base, seen))
            for field in info.fields:
                merged[field.name] = field
            return merged
        # Interface inherited from another module/package type.
        return self._resolve_base(dts_path, name, seen)

    def _resolve_base(self, dts_path: str, base: str, seen: Set[str]) -> Dict[str, FieldInfo]:
        # External AntD types that are global/full token bags, not ComponentToken parts.
        if base.startswith("FullToken"):
            return {}
        # Type aliases from string-literal exclusions (e.g. Exclude<SharedComponentToken, 'addonBg'>)
        if base.startswith("Exclude<"):
            excluded = re.search(r"Exclude<\s*(\w+)\s*,\s*'(\w+)'\s*>", base)
            if not excluded:
                raise DeclarationError(f"unsupported Exclude base {base!r} from {dts_path}")
            fields = self.resolve(dts_path, excluded.group(1), seen)
            fields.pop(excluded.group(2), None)
            return fields
        alias = re.match(r"([\w]+)", base)
        if not alias:
            raise DeclarationError(f"cannot resolve base {base!r} from {dts_path}")
        simple = alias.group(1)
        own = self.load(dts_path)
        if simple in own:
            return self.resolve(dts_path, simple, seen)
        for import_path, names in _imports(self._fs, dts_path).items():
            if simple in names:
                target = _resolve_module(dts_path, import_path)
                if not target:
                    raise DeclarationError(f"cannot resolve import {import_path!r} from {dts_path}")
                if self._fs.is_dir(target):
                    target = target.rstrip("/") + "/index.d.ts"
                elif not target.endswith(".d.ts") and self._fs.exists(target + ".d.ts"):
                    target += ".d.ts"
                return self.resolve(target, simple, seen)
        raise DeclarationError(f"unresolved inherited interface {simple!r} from {dts_path}")


def _parse_bases(raw: str) -> List[str]:
    if not raw.strip():
        return []
    # Commas inside generic arguments (Exclude<A, 'x'>) are not separators.
    pieces: List[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(raw):
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        elif char == "," and depth == 0:
            piece = raw[start:index].strip()
            if piece:
                pieces.append(piece)
            start = index + 1
    tail = raw[start:].strip()
    if tail:
        pieces.append(tail)
    return pieces


def _parse_fields(body: str) -> List[FieldInfo]:
    """提取 property signature；deprecated 由注释里的 @deprecated 标记。"""
    fields: List[FieldInfo] = []
    docs: List[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == _DEPRECATED_MARK:
            docs.append("@deprecated")
            continue
        if stripped.startswith("/**"):
            docs = []
            continue
        if stripped.startswith("*"):
            content = stripped[1:].strip()
            if content.startswith("@deprecated"):
                docs.append("@deprecated")
            elif content and not content.startswith(("@descEN", "@default", "@private")):
                docs.append(content)
            continue
        if stripped.startswith("*/"):
            continue
        # A field signature must start at property-name boundary, optional ?, colon, some type and ;
        m = re.match(r"^(\w+)(\?)?:\s*(.+?);\s*$", stripped)
        if not m:
            if stripped.startswith("[") and re.match(r"^\[[^\]]+\]\??:\s*.+;$", stripped):
                # Mapped type index signature is not a direct overridable key; skip.
                docs = []
                continue
            raise DeclarationError(f"unparsed ComponentToken member: {stripped[:140]!r}")
        fields.append(FieldInfo(m.group(1), m.group(3).strip(), list(docs), "@deprecated" in docs))
        docs = []
    return fields


def _imports(fs: "PackageFS", dts_path: str) -> Dict[str, List[str]]:
    """Import type module specifier → imported names from ``dts_path``."""
    raw = _strip_comments(fs.read_text(dts_path))
    imports: Dict[str, List[str]] = {}
    for m in re.finditer(r"import\s+type\s*\{([^}]+)\}\s*from\s*'([^']+)'\s*;", raw):
        names = []
        for item in m.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            names.append(item.split(" as ")[-1].strip())
        imports[m.group(2)] = names
    return imports


def _resolve_module(dts_path: str, spec: str) -> Optional[str]:
    if not spec.startswith("."):
        return None
    parts = dts_path.split("/")[:-1]
    for piece in spec.split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            if parts:
                parts.pop()
        else:
            parts.append(piece)
    return "/".join(parts)


class PackageFS:
    def __init__(self, root: Optional[Path] = None, es_dir: Optional[Path] = None) -> None:
        self._root = root
        self._es_dir = es_dir

    def read_text(self, rel: str) -> str:
        if self._root is not None:
            return (self._root / rel).read_text(encoding="utf-8")
        assert self._es_dir is not None
        return (self._es_dir / rel[len("es/") :]).read_text(encoding="utf-8")

    def read_bytes(self, rel: str) -> bytes:
        root, relative = (self._root, rel) if self._root is not None else (self._es_dir, rel[len("es/") :])
        assert root is not None
        return (root / relative).read_bytes()

    def exists(self, rel: str) -> bool:
        if self._root is not None:
            return (self._root / rel).exists()
        assert self._es_dir is not None
        return (self._es_dir / rel[len("es/") :]).exists()

    def is_dir(self, rel: str) -> bool:
        if self._root is not None:
            return (self._root / rel).is_dir()
        assert self._es_dir is not None
        return (self._es_dir / rel[len("es/") :]).is_dir()


def _component_exports(fs: PackageFS) -> List[Tuple[str, str]]:
    """官方公开 ComponentTokenMap 的 (component, declaration path) 列表。"""
    map_path = "es/theme/interface/components.d.ts"
    imports = _imports(fs, map_path)
    raw = _strip_comments(fs.read_text(map_path))
    # Resolve the named type alias imported for each map entry.
    type_to_target: Dict[str, str] = {}
    for target, names in imports.items():
        resolved = _resolve_module(map_path, target)
        if resolved is None:
            continue
        for name in names:
            type_to_target[name] = resolved
    m = re.search(r"export interface ComponentTokenMap\s*\{([^}]*)\}", raw, re.S)
    if not m:
        raise DeclarationError("ComponentTokenMap not found")
    rows: List[Tuple[str, str]] = []
    for name, type_name in re.findall(r"(\w+)\?\s*:\s*(\w+)\s*;", m.group(1)):
        target = type_to_target.get(type_name)
        if not target:
            raise DeclarationError(f"ComponentTokenMap.{name}: no import for {type_name}")
        # Strip optional /index.d.ts and let a directory resolve to its index declaration.
        if not fs.exists(target) and fs.is_dir(target):
            target = target.rstrip("/") + "/index.d.ts"
        elif not target.endswith(".d.ts") and fs.exists(target + ".d.ts"):
            target = target + ".d.ts"
        rows.append((name, target))
    return rows


def extract_component_tokens(
    fs: PackageFS, *, include_private: bool = False, include_deprecated: bool = False
) -> Dict[str, Tuple[str, ...]]:
    """返回 antd ComponentTokenMap 中所有组件的活跃 ComponentToken 字段名。"""
    original = fs.read_text("es/theme/interface/components.d.ts")
    private = set(re.findall(r"/\*\*\s*@private[^*]*\*/\s*(\w+)\?", original))
    decls = Declarations(fs)
    tokens: Dict[str, Tuple[str, ...]] = {}
    for component, path in _component_exports(fs):
        if component in private and not include_private:
            continue
        # A component directory may re-export ComponentToken from ./token.d.ts.
        if fs.is_dir(path):
            path = path.rstrip("/") + "/index.d.ts"
        decls_for_path = decls.load(path) if fs.exists(path) else {}
        if "ComponentToken" not in decls_for_path:
            # index.d.ts only re-exports type from ./token; follow that export.
            raw_index = _strip_comments(fs.read_text(path))
            m = re.search(r"export\s+type\s*\{([^}]+)\}\s*from\s*'(\./[^']+)'", raw_index)
            if m and "ComponentToken" in m.group(1):
                target = _resolve_module(path, m.group(2))
                assert target is not None
                path = target + ".d.ts" if not target.endswith(".d.ts") else target
        fields = decls.resolve(path, "ComponentToken")
        tokens[component] = tuple(
            f.name for f in fields.values() if include_deprecated or not f.deprecated
        )
    return tokens


def load_registry_metadata() -> Tuple[str, str]:
    """返回 (sha512 integrity, tarball sha256) 的发布元数据；仅离线刷新锁时用。"""
    import urllib.request

    with urllib.request.urlopen(f"https://registry.npmjs.org/antd/{ANTD_VERSION}", timeout=30) as r:
        data = json.load(r)
    return str(data["dist"]["integrity"]), str(data["dist"]["shasum"])


def verify_tarball(data: bytes) -> str:
    algo, encoded = ANTD_SHA512_INTEGRITY.split("-", 1)
    actual_integrity = algo + "-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
    if actual_integrity != ANTD_SHA512_INTEGRITY:
        raise ValueError(f"antd@{ANTD_VERSION} integrity mismatch: {actual_integrity}")
    if hashlib.sha1(data).hexdigest() != ANTD_SHASUM:
        raise ValueError("antd@6.6.8 npm dist.shasum mismatch")
    return hashlib.sha256(data).hexdigest()


def fs_from_tgz(data: bytes) -> PackageFS:
    """读取 tgz 至内存映射（不落盘解压、不执行包代码）。"""
    files: Dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for member in tf.getmembers():
            if member.isfile() and member.name.startswith("package/es/") and member.name.endswith(".d.ts"):
                f = tf.extractfile(member)
                if f is None:
                    continue
                files[member.name[len("package/") :]] = f.read()
    # Reuse PackageFS read interface through a small memory wrapper.
    class _MemoryFS(PackageFS):
        _files = files

        def read_text(self, rel: str) -> str:
            return files[rel].decode("utf-8")

        def read_bytes(self, rel: str) -> bytes:
            return files[rel]

        def exists(self, rel: str) -> bool:
            return rel in files or any(k.startswith(rel.rstrip("/") + "/") for k in files)

        def is_dir(self, rel: str) -> bool:
            return any(k.startswith(rel.rstrip("/") + "/") for k in files)

    return _MemoryFS()


def package_fingerprint(fs: PackageFS) -> str:
    """绑定 --from-es 的整个声明子树；这不是 npm tarball 哈希，也不认证来源。"""
    root = fs._root / "es" if fs._root is not None else fs._es_dir
    assert root is not None or hasattr(fs, "_files")
    digest = hashlib.sha256()
    if isinstance(fs, PackageFS) and hasattr(fs, "_files"):
        # tgz 的 _files 键为 es/...；与 --from-es 落盘路径去掉同一前缀后绑定。
        blobs = sorted((rel[3:], data) for rel, data in getattr(fs, "_files").items())
    else:
        assert root is not None
        paths = sorted(p.relative_to(root).as_posix() for p in root.rglob("*.d.ts"))
        blobs = [(rel, fs.read_bytes("es/" + rel)) for rel in paths]
    for rel, data in blobs:
        name = rel.encode("utf-8")
        # Git/Windows 可能把声明转成 CRLF；绑定的是逻辑声明文本，不是工作区换行风格。
        data = data.replace(b"\r\n", b"\n")
        digest.update(len(name).to_bytes(8, "big") + name + len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


def render_baseline_py(
    tokens: Dict[str, Tuple[str, ...]], *, tarball_sha256: str, fingerprint: str
) -> str:
    lines = [
        '"""Ant Design 6.6.8 官方 ComponentTokenMap 的活跃字段静态基线（自动生成）。',
        "",
        "来源：ant-design/ant-design ``antd@6.6.8`` npm tarball 的 `es/` 声明文件：",
        "`es/theme/interface/components.d.ts` 的 ComponentTokenMap + 各组件",
        "`style/index.d.ts` 或 `style/token.d.ts` 的 ComponentToken 接口（递归合并继承，",
        "剔除带 `@deprecated` 的字段；不包含标为 `@private` 的 Wave）。",
        "`@deprecated` 以官方声明注释为准；仍有兼容运行时逻辑的字段也不进入此基线。",
        "",
        "生成：`python tools/gen_antd_component_tokens.py --tgz <antd-6.6.8.tgz>`；",
        "校验：`python tools/gen_antd_component_tokens.py --from-es <package/es> --check`。",
        "--from-es 只核对声明集合，不验证 npm 来源；生成基线必须用 --tgz（校验 sha512/sha1）。",
        "普通测试不运行 Node / npm / 网络，只消费本静态清单。",
        "",
        "范围：这是“声明层面完整”的官方活跃 token 名基线，不是本仓的可覆盖能力清单；",
        "本仓实际覆盖与语义状态见 ``antd_component_token_map.py``（精选代表样本）。",
        '"""',
        "",
        "from typing import Dict, Tuple",
        "",
        f'ANTD_VERSION = "{ANTD_VERSION}"',
        f'ANTD_TARBALL_SHA256 = "{tarball_sha256}"',
        f'FROM_ES_DECLARATIONS_SHA256 = "{fingerprint}"',
        f'ANTD_SHA512_INTEGRITY = "{ANTD_SHA512_INTEGRITY}"',
        f'ANTD_SHASUM = "{ANTD_SHASUM}"',
        'GENERATED_BY = "tools/gen_antd_component_tokens.py"',
        f'GENERATED_AT = "{GENERATED_AT}"',
        "",
        "#: 组件 → antd 6.6.8 ComponentToken 活跃字段名（声明顺序）。",
        "COMPONENT_ACTIVE_TOKENS: Dict[str, Tuple[str, ...]] = {",
    ]
    for comp, names in tokens.items():
        if not names:
            lines.append(f'    "{comp}": (),')
            continue
        rendered = ", ".join(f'"{name}"' for name in names)
        # Wrap long tuples while keeping deterministic generated formatting.
        prefix = f'    "{comp}": ('
        if len(prefix) + len(rendered) + 2 <= 100:
            # A single-element tuple needs its trailing comma; multi-element already has one.
            lines.append(f"{prefix}{rendered})," if len(names) > 1 else f'{prefix}"{names[0]}",),')
        else:
            lines.append(prefix)
            row = "        "
            for name in names:
                piece = f'"{name}", '
                if len(row) + len(piece) > 100 and row.strip():
                    lines.append(row.rstrip())
                    row = "        " + piece
                else:
                    row += piece
            if row.strip():
                lines.append(row.rstrip())
            lines.append("    ),")
    lines.extend(
        [
            "}",
            "",
            '__all__ = ["ANTD_VERSION", "ANTD_TARBALL_SHA256", "COMPONENT_ACTIVE_TOKENS"]',
            "",
        ]
    )
    return "\n".join(lines)


def _existing_baseline_tokens(path: Path) -> Dict[str, Tuple[str, ...]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "COMPONENT_ACTIVE_TOKENS":
            assert node.value is not None
            value = ast.literal_eval(node.value)
            return {str(k): tuple(v) for k, v in value.items()}
    raise ValueError(f"COMPONENT_ACTIVE_TOKENS missing in {path}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--tgz", type=Path, help="官方 antd-6.6.8.tgz")
    source.add_argument("--from-es", type=Path, help="已解压包的 package/es 目录")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="不写文件，只比较输出与现有基线")
    parser.add_argument("--json", action="store_true", help="将提取结果以 JSON 输出到 stdout")
    args = parser.parse_args(argv)
    if args.tgz is not None:
        data = args.tgz.read_bytes()
        try:
            sha256 = verify_tarball(data)
            fs = fs_from_tgz(data)
        except (ValueError, tarfile.TarError, EOFError) as exc:
            print(f"cannot use antd@{ANTD_VERSION} archive: {exc}", file=sys.stderr)
            return 1
    else:
        if not (args.from_es / "theme" / "interface" / "components.d.ts").exists():
            parser.error("--from-es must point at antd's package/es directory")
        sha256 = ""
        fs = PackageFS(es_dir=args.from_es)
        if not args.check and not args.json:
            # 无法证明解压目录来源；写产物必须走 --tgz。
            print("use --tgz for generation so package integrity is verified", file=sys.stderr)
            return 2
    try:
        tokens = extract_component_tokens(fs)
    except DeclarationError as exc:
        print(f"invalid antd component declarations: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(tokens, ensure_ascii=False, indent=2))
        return 0
    fingerprint = package_fingerprint(fs)
    if args.check and args.tgz is None:
        if not args.output.exists():
            print(f"missing {args.output}", file=sys.stderr)
            return 1
        current = _existing_baseline_tokens(args.output)
        if current != tokens:
            missing = {k: sorted(set(v) - set(current.get(k, ()))) for k, v in tokens.items()}
            extra = {k: sorted(set(current.get(k, ())) - set(v)) for k, v in tokens.items()}
            print("token baseline drift:", file=sys.stderr)
            print(" missing:", {k: v for k, v in missing.items() if v}, file=sys.stderr)
            print(" extra:", {k: v for k, v in extra.items() if v}, file=sys.stderr)
            return 1
        baseline_text = args.output.read_text(encoding="utf-8")
        if f'ANTD_TARBALL_SHA256 = "{ANTD_RELEASE_TARBALL_SHA256}"' not in baseline_text:
            print("baseline tarball pin does not match the generator release", file=sys.stderr)
            return 1
        if f'FROM_ES_DECLARATIONS_SHA256 = "{fingerprint}"' not in baseline_text:
            print("source declarations differ from the bound --from-es fingerprint", file=sys.stderr)
            return 1
        print(
            f"OK (declarations only; npm source/integrity not verified): "
            f"{len(tokens)} components / {sum(len(v) for v in tokens.values())} active tokens; "
            f"declarations sha256 {fingerprint}"
        )
        return 0
    rendered = render_baseline_py(tokens, tarball_sha256=sha256, fingerprint=fingerprint)
    if args.check:
        if not args.output.exists():
            print(f"missing {args.output}", file=sys.stderr)
            return 1
        # `--check` 对照官方包；输出里的 tarball 哈希、声明指纹、自引用路径都不能决定结论。
        if f'ANTD_TARBALL_SHA256 = "{ANTD_RELEASE_TARBALL_SHA256}"' not in args.output.read_text(encoding="utf-8"):
            print("baseline tarball pin does not match the generator release", file=sys.stderr)
            return 1
        current = _existing_baseline_tokens(args.output)
        if current != tokens:
            missing = {k: sorted(set(v) - set(current.get(k, ()))) for k, v in tokens.items()}
            extra = {k: sorted(set(current.get(k, ())) - set(v)) for k, v in tokens.items()}
            print("token baseline drift:", file=sys.stderr)
            print(" missing:", {k: v for k, v in missing.items() if v}, file=sys.stderr)
            print(" extra:", {k: v for k, v in extra.items() if v}, file=sys.stderr)
            return 1
        if args.output.read_text(encoding="utf-8") != rendered:
            print("baseline content differs from generated output", file=sys.stderr)
            return 1
        print(f"OK: {len(tokens)} components / {sum(len(v) for v in tokens.values())} active tokens; declarations sha256 {fingerprint}")
        return 0
    args.output.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.output}: {len(tokens)} components / {sum(len(v) for v in tokens.values())} active tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
