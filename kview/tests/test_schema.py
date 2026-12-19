"""kview tests — SCHEMA DRIFT prevention (R4).

Every command's ACTUAL top-level output keys are compared one-to-one with the
`_SCHEMA` table. If a command's output shape changes without updating _SCHEMA
(or vice versa), this test turns red. Structurally prevents the R4-1 (file)
drift from ever recurring.

Calistirma:
    /home/gm/_python_venv/bin/python -m pytest \
        /home/gm/_krag-v3/tools/kview/tests/test_schema.py -q

Author: Selim Keskin
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent  # /home/gm/_krag-v3/tools
KVIEW = TOOLS / "kview.py"
PY = sys.executable  # pytest venv python'u ile
FIXTURE = HERE / "fixture_proj"

# (command, arguments) — known symbols in the fixture.
# Note: every command emits a stable top-level key set whether results exist or not.
CALLS: List[Tuple[str, List[str]]] = [
    ("summary", []),
    ("files", []),
    ("toc", ["core.py"]),
    ("file", ["core.py"]),
    ("class", ["Item"]),
    ("func", ["call_helper"]),
    ("context", ["call_other"]),
    ("search", ["Item"]),
    ("grep", ["def call"]),
    ("deps", ["core"]),
    ("imported-by", ["core"]),
    ("callers", ["call_helper"]),
    ("callees", ["call_other"]),
    ("call-tree", ["entrypoint"]),
    ("cycle", []),
    ("api", []),
    ("db-schema", []),
    ("entrypoints", []),
    ("types", []),
    ("todo", []),
    ("dead-code", []),
    ("about", []),
    ("config", []),
    ("head", ["core.py"]),
    ("tail", ["core.py"]),
    ("lines", ["core.py"]),
]


def _run(komut: str, args: List[str]) -> Dict[str, Any]:
    cmd = [PY, str(KVIEW), "--project", str(FIXTURE), komut, *args]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, f"{komut} exit={p.returncode}: {p.stderr[:300]}"
    return json.loads(p.stdout)


def _schema_table() -> Dict[str, Dict[str, str]]:
    sys.path.insert(0, str(TOOLS))
    from kview.commands.project import _SCHEMA

    return _SCHEMA


def test_tum_komutlar_schemayla_uyumlu() -> None:
    """Each of the 26 commands: actual top-level key set == _SCHEMA key set."""
    schema = _schema_table()
    hata: List[str] = []
    for komut, args in CALLS:
        out = _run(komut, args)
        gercek = set(out.keys())
        beklenen = set(schema[komut].keys())
        if komut == "context":
            # conditional keys (class/function presence depends on the symbol kind)
            assert {"symbol"} <= gercek, "context: missing 'symbol' key"
            if not (gercek <= beklenen):
                hata.append(
                    f"context: key not in schema {sorted(gercek - beklenen)}"
                )
            continue
        if gercek != beklenen:
            eksik = sorted(beklenen - gercek)
            fazla = sorted(gercek - beklenen)
            hata.append(f"{komut}: missing={eksik} extra={fazla}")
    assert not hata, "SCHEMA DRIFT:\n" + "\n".join(hata)


def test_file_cikti_turkce_anahtar() -> None:
    """R4-1: file output keys are Turkish (not asdict English)."""
    out = _run("file", ["core.py"])
    for required in ("dosya", "satir", "siniflar", "fonksiyonlar", "metotlar"):
        assert required in out, f"file: missing key '{required}'"
    for legacy in ("path", "lines", "classes", "functions"):
        assert legacy not in out, f"file: legacy English key '{legacy}' still present"


def test_limit_0_sinirsiz() -> None:
    """R4-8: --limit 0 returns unlimited results (not capped at 50)."""
    # 'def ' appears 8 times in fixture core.py; with limit 0 all must arrive
    cmd = [
        PY,
        str(KVIEW),
        "--project",
        str(FIXTURE),
        "grep",
        "def ",
        "--limit",
        "0",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, f"grep exit={p.returncode}: {p.stderr[:300]}"
    out = json.loads(p.stdout)
    n_def = sum(
        1 for ln in (FIXTURE / "core.py").read_text().splitlines() if "def " in ln
    )
    assert (
        out["bulunan"] == n_def
    ), f"limit=0: found={out['bulunan']} but the file has {n_def} 'def '"
    assert out["limit_doldu"] is False
