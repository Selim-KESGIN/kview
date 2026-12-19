"""kview tests — SKEMA KAYMASI onleme (R4).

Her komutun GERCEK ust-cekirdek cikti anahtarlari `_SCHEMA` tablosuyla birebir
karsilastirilir. Bir komutun cikti sekli degisir ve _SCHEMA guncellenmezse (ya da
tersi) bu test kirmizilir. R4-1 (file) kaymasinin yapisal olarak tekrarini engeller.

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

# (komut, argumanlar) — fixture'daki bilinir symbol'ler.
# Not: her komut SONUC bulunsa da bulunmasa da sabit ust-anahtar setini basar.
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
    """26 komutun her biri: gercek ust-anahtar seti == _SCHEMA anahtar seti."""
    schema = _schema_table()
    hata: List[str] = []
    for komut, args in CALLS:
        out = _run(komut, args)
        gercek = set(out.keys())
        beklenen = set(schema[komut].keys())
        if komut == "context":
            # kosullu anahtarlar (symbol turune gore class/fonksiyon degisir)
            assert {"symbol"} <= gercek, "context: 'symbol' anahtari yok"
            if not (gercek <= beklenen):
                hata.append(
                    f"context: schemada olmayan anahtar {sorted(gercek - beklenen)}"
                )
            continue
        if gercek != beklenen:
            eksik = sorted(beklenen - gercek)
            fazla = sorted(gercek - beklenen)
            hata.append(f"{komut}: eksik={eksik} fazla={fazla}")
    assert not hata, "SKEMA KAYMASI:\n" + "\n".join(hata)


def test_file_cikti_turkce_anahtar() -> None:
    """R4-1: file cikti anahtarlari Turkce (asdict Ingilizce degil)."""
    out = _run("file", ["core.py"])
    for zorunlu in ("dosya", "satir", "siniflar", "fonksiyonlar", "metotlar"):
        assert zorunlu in out, f"file: '{zorunlu}' anahtari eksik"
    for eski in ("path", "lines", "classes", "functions"):
        assert eski not in out, f"file: eski Ingilizce anahtar '{eski}' henuz var"


def test_limit_0_sinirsiz() -> None:
    """R4-8: --limit 0 sinirsiz sonuc doner (50'de kesilmez)."""
    # fixture core.py'de 'def ' 8 kez geciyor; limit 0 icinde hepsi gelmeli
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
    ), f"limit=0: bulunan={out['bulunan']} ama dosyada {n_def} 'def ' var"
    assert out["limit_doldu"] is False
