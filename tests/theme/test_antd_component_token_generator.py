"""维护生成器的离线回归：真实包仅作可选交叉验证，不下载、不执行 npm 代码。"""

from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path
from typing import Dict

import pytest

from tests.theme.antd_component_tokens_668 import (
    ANTD_TARBALL_SHA256,
    COMPONENT_ACTIVE_TOKENS,
    FROM_ES_DECLARATIONS_SHA256,
)
from tools import gen_antd_component_tokens as gen

_OFFICIAL_TGZ = Path(__file__).resolve().parents[2] / "build" / "antd-6.6.8-source" / "antd-6.6.8.tgz"


def _archive(files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo("package/" + name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _fixture(**changes: str) -> Dict[str, str]:
    shared = """export interface Shared {
    inherited: number;
    /**
     * @deprecated use `fresh` instead
     * contains @deprecated in the rationale (must not leak to next field)
     */
    old: number;
    fresh: number;
}
"""
    comp = """import type { Shared } from '../../shared/token';
export interface ComponentToken extends Exclude<Shared, 'inherited'> {
    own: string;
}
"""
    base = {
        "es/shared/token.d.ts": shared,
        "es/alpha/style/token.d.ts": comp,
        "es/beta/style/token.d.ts": """export interface ComponentToken {
    /**
     * @deprecated old beta field
     */
    betaOld: number;
    /** @deprecated */
    betaAlsoOld: string;
    betaLive: number;
}
""",
        "es/gamma/style/index.d.ts": """import type { Shared } from '../../shared/token';
export interface ComponentToken extends Shared {
    ownGamma: string;
}
""",
        "es/theme/interface/components.d.ts": """import type { ComponentToken as AlphaToken } from '../../alpha/style/token';
import type { ComponentToken as BetaToken } from '../../beta/style/token';
import type { ComponentToken as GammaToken } from '../../gamma/style';
export interface ComponentTokenMap {
    Alpha?: AlphaToken;
    Beta?: BetaToken;
    Gamma?: GammaToken;
    /** @private */
    Wave?: GammaToken;
}
""",
    }
    base.update(changes)
    return base


def _main(monkeypatch: pytest.MonkeyPatch, data: bytes, *args: str) -> int:
    monkeypatch.setattr(gen, "verify_tarball", lambda _: hashlib.sha256(_).hexdigest())
    monkeypatch.setattr(gen, "ANTD_RELEASE_TARBALL_SHA256", hashlib.sha256(data).hexdigest())
    return gen.main(list(args))


def test_comment_prose_does_not_mark_or_hide_following_field():
    for prose in ("not @deprecated", "avoid @deprecated token here", "does not use @deprecated anymore"):
        stripped = gen._strip_comments(f"/** {prose} */\nkeep: number;\n")
        assert "@deprecated" not in stripped
        assert not gen._parse_fields(stripped)[0].deprecated
    hidden = gen._strip_comments("/** @deprecated legacy */\nhide: number;\nkeep: number;")
    fields = gen._parse_fields(hidden)
    assert [(f.name, f.deprecated) for f in fields] == [("hide", True), ("keep", False)]


def test_synthetic_archive_inheritance_exclusion_deprecated_and_private(tmp_path):
    data = _archive(_fixture())
    fs = gen.fs_from_tgz(data)
    assert gen.extract_component_tokens(fs) == {
        "Alpha": ("fresh", "own"),
        "Beta": ("betaLive",),
        "Gamma": ("inherited", "fresh", "ownGamma"),
    }
    assert gen.extract_component_tokens(fs, include_deprecated=True)["Beta"] == (
        "betaOld", "betaAlsoOld", "betaLive"
    )
    assert set(gen.extract_component_tokens(fs, include_private=True)) >= {"Wave"}


def test_official_integrity_rejects_tampered_or_invalid_bytes(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "antd.tgz"
    original = _OFFICIAL_TGZ.read_bytes() if _OFFICIAL_TGZ.exists() else b"not official bytes"
    bad.write_bytes(original + b"\0")
    assert gen.main(["--tgz", str(bad)]) == 1
    assert "integrity mismatch" in capsys.readouterr().err
    bad.write_bytes(b"not a tar archive")
    monkeypatch.setattr(gen, "verify_tarball", lambda _: "valid-synthetic-hash")
    assert gen.main(["--tgz", str(bad)]) == 1
    assert "cannot use antd" in capsys.readouterr().err


def test_check_drift_in_tokens_or_format_and_clean_regeneration(tmp_path, monkeypatch, capsys):
    data = _archive(_fixture())
    tgz = tmp_path / "a.tgz"
    tgz.write_bytes(data)
    out = tmp_path / "baseline.py"
    assert _main(monkeypatch, data, "--tgz", str(tgz), "--output", str(out)) == 0
    assert _main(monkeypatch, data, "--tgz", str(tgz), "--output", str(out), "--check") == 0
    original = out.read_text(encoding="utf-8")
    out.write_text(original.replace('"fresh"', '"tampered"'), encoding="utf-8")
    assert _main(monkeypatch, data, "--tgz", str(tgz), "--output", str(out), "--check") == 1
    out.write_text(original + "\n# drift\n", encoding="utf-8")
    assert _main(monkeypatch, data, "--tgz", str(tgz), "--output", str(out), "--check") == 1


def test_from_es_check_is_declaration_only_and_detects_tampering(tmp_path, monkeypatch, capsys):
    files = _fixture()
    data = _archive(files)
    fs = gen.fs_from_tgz(data)
    es = tmp_path / "package" / "es"
    for rel in fs._files:
        p = tmp_path / "package" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(fs.read_text(rel), encoding="utf-8")
    extracted = gen.PackageFS(root=tmp_path / "package")
    tgz = tmp_path / "a.tgz"
    tgz.write_bytes(data)
    out = tmp_path / "baseline.py"
    assert _main(monkeypatch, data, "--tgz", str(tgz), "--output", str(out)) == 0
    assert _main(monkeypatch, data, "--from-es", str(es), "--check", "--output", str(out)) == 0
    original = out.read_text(encoding="utf-8")
    # --from-es 不能靠旧输出中借来的 tarball 哈希冒充包完整性验证。
    out.write_text(original.replace(gen.ANTD_RELEASE_TARBALL_SHA256, "0" * 64), encoding="utf-8")
    assert _main(monkeypatch, data, "--from-es", str(es), "--check", "--output", str(out)) == 1
    out.write_text(original, encoding="utf-8")
    target = tmp_path / "package" / "es" / "beta" / "style" / "token.d.ts"
    target.write_text(target.read_text(encoding="utf-8").replace("betaLive", "betaChanged"), encoding="utf-8")
    assert _main(monkeypatch, data, "--from-es", str(es), "--check", "--output", str(out)) == 1
    assert _main(monkeypatch, data, "--from-es", str(es), "--output", str(out)) == 2
    # The on-disk path is a different layout; verify its digest is independently reproducible.
    import hashlib

    digest = hashlib.sha256()
    for p in sorted(es.rglob("*.d.ts")):
        name = p.relative_to(es).as_posix().encode("utf-8")
        data = p.read_bytes().replace(b"\r\n", b"\n")
        digest.update(len(name).to_bytes(8, "big") + name + len(data).to_bytes(8, "big") + data)
    assert gen.package_fingerprint(extracted) == digest.hexdigest()


@pytest.mark.skipif(not _OFFICIAL_TGZ.exists(), reason="维护用的忽略 build/ 解压源不存在")
def test_real_antd_package_matches_checked_in_baseline():
    data = _OFFICIAL_TGZ.read_bytes()
    assert gen.verify_tarball(data) == ANTD_TARBALL_SHA256
    tokens = gen.extract_component_tokens(gen.fs_from_tgz(data))
    assert tokens == COMPONENT_ACTIVE_TOKENS
    assert len(tokens) == 69 and sum(map(len, tokens.values())) == 585
    assert gen.package_fingerprint(gen.fs_from_tgz(data)) == FROM_ES_DECLARATIONS_SHA256
    assert "width" not in tokens["Popover"] and "minWidth" not in tokens["Popover"]
    assert {"titleMinWidth", "zIndexPopup"} == set(tokens["Popover"])
    assert not {"paddingBlock", "paddingBlockLG", "paddingBlockSM", "contentLineHeight", "contentLineHeightSM", "contentLineHeightLG"} & set(tokens["Button"])
    # Named inheritance/exclusions are actually expanded from official declarations.
    assert {"paddingInline", "hoverBg", "activeBg", "inputFontSizeSM", "inputFontSizeLG"} <= set(tokens["DatePicker"])
    assert "addonBg" not in tokens["DatePicker"]
    assert {"addonBg", "controlWidth", "handleWidth", "handleVisible", "inputFontSizeSM"} <= set(tokens["InputNumber"])
    assert {"yearControlWidth", "monthControlWidth", "miniContentHeight", "fullBg", "fullPanelBg", "itemActiveBg"} <= set(tokens["Calendar"])
