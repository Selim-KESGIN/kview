#!/usr/bin/env python3
"""R4 regression: 26 commands x 2 projects smoke + R4-1/R4-8 verification.

Author: Selim Keskin
"""

from __future__ import annotations

import json
import subprocess
import sys

PY = "/home/gm/_python_venv/bin/python"
KVIEW = "/home/gm/_krag-v3/tools/kview.py"
PROJELER = [
    "/home/gm/_test_only",
    "/home/gm/_rag_system_pro",
]

# (command, arguments) — safe arguments that work in every project
CALLS: list[tuple[str, list[str]]] = [
    ("summary", []),
    ("files", []),
    ("toc", []),  # path zorunluysa hata — dogrulanacak
    ("class", ["RAGEngine"]),
    ("func", ["main"]),
    ("context", ["main"]),
    ("search", ["index"]),
    ("grep", ["def "]),
    ("deps", ["cli"]),
    ("imported-by", ["config"]),
    ("callers", ["main"]),
    ("callees", ["main"]),
    ("call-tree", ["main"]),
    ("cycle", []),
    ("api", []),
    ("db-schema", []),
    ("entrypoints", []),
    ("types", []),
    ("todo", []),
    ("dead-code", []),
    ("about", []),
    ("config", []),
    ("head", []),
    ("tail", []),
    ("lines", []),
]

# commands requiring a path: pick a real file based on project size
PATH_KOMUTLAR = {"toc", "file", "head", "tail", "lines"}


def _bir_dosya(proj: str) -> str:
    p = subprocess.run(
        [PY, KVIEW, "--project", proj, "files", "--limit", "1"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    data = json.loads(p.stdout)
    return data["files"][0]["dosya"]


def main() -> int:
    basari = 0
    hata = []
    for proj in PROJELER:
        dosya = _bir_dosya(proj)
        print(f"=== {proj} (sample file: {dosya}) ===")
        for komut, args in CALLS:
            if komut in PATH_KOMUTLAR:
                args = [dosya]
            cmd = [PY, KVIEW, "--project", proj, komut, *args]
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            # contract: exit 0 + JSON  OR  exit 1 + {"hata": ...} (when the symbol is missing)
            ok = False
            if p.returncode == 0:
                try:
                    json.loads(p.stdout)
                    ok = True
                except json.JSONDecodeError:
                    pass
            elif p.returncode == 1:
                try:
                    if "hata" in json.loads(p.stderr):
                        ok = True
                except json.JSONDecodeError:
                    pass
            if not ok:
                hata.append(f"{proj} {komut}: exit={p.returncode} {p.stderr[:150]}")
                continue
            basari += 1
            print(f"  OK {komut}")
    print(f"\nSMOKE: {basari}/{len(CALLS) * len(PROJELER)} commands succeeded")

    # R4-8: grep --limit 0 is unlimited (96 'def cmd_' in test_only)
    cmd = [
        PY,
        KVIEW,
        "--project",
        PROJELER[0],
        "grep",
        "def cmd_",
        "--limit",
        "0",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    out = json.loads(p.stdout)
    print(
        f"R4-8: grep 'def cmd_' --limit 0 -> bulunan={out['bulunan']} "
        f"limit_doldu={out['limit_doldu']} (beklenen: 96, False)"
    )

    # R4-1: file cikti anahtarlari
    dosya = _bir_dosya(PROJELER[0])
    cmd = [PY, KVIEW, "--project", PROJELER[0], "file", dosya]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    out = json.loads(p.stdout)
    anahtarlar = sorted(out.keys())
    print(f"R4-1: file anahtarlari ({len(anahtarlar)}): {anahtarlar}")
    beklenen = {
        "dosya",
        "satir",
        "docstring",
        "imports_ic",
        "imports_dis",
        "import_detay",
        "sabitler",
        "env",
        "siniflar",
        "ic_siniflar",
        "fonksiyonlar",
        "ic_fonk",
        "metotlar",
        "tum_adlar",
        "global_atamalar",
        "hatalar",
        "main_blok",
    }
    if set(anahtarlar) == beklenen:
        print("R4-1: file keys match _SCHEMA exactly")
    else:
        hata.append(
            f"R4-1: file key mismatch "
            f"eksik={sorted(beklenen - set(anahtarlar))} "
            f"fazla={sorted(set(anahtarlar) - beklenen)}"
        )

    if hata:
        print("\nHATALAR:")
        for h in hata:
            print(f"  X {h}")
        return 1
    print("\nREGRESSION CLEAN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
