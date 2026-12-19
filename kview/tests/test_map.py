"""kview map command tests — output contract + transitive dependency fix.

The v16 prototype computed transitive_dependencies once, with the loop's last
r/p — so only the final module got an entry. These tests pin the fix.

Run:
    python -m pytest kview/tests/test_map.py -q

Author: Selim Keskin
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KVIEW = ROOT / "kview.py"
PY = sys.executable
FIXTURE = HERE / "fixture_proj"


def _run_map(out_dir: Path):
    proc = subprocess.run(
        [PY, str(KVIEW), "--project", str(FIXTURE), "map", "--out", str(out_dir)],
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert proc.returncode == 0, proc.stderr[:300]
    return json.loads(proc.stdout)


def test_map_yazilari(tmp_path: Path) -> None:
    out = _run_map(tmp_path)
    assert out["scanned"] >= 1
    assert any(f.endswith("agent_interface_map.json") for f in out["files_written"])
    # msgpack/.mpk was removed: JSON only
    assert not any(f.endswith(".mpk") for f in out["files_written"])


def test_transitive_her_modul_icin(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT))
    from kview.mapgen import MapGenerator

    gen = MapGenerator(FIXTURE, tmp_path)
    gen.scan_project(verbose=False)
    graph = gen.generate_dependency_graph()
    # the old bug: only the last module had a transitive entry
    assert set(graph["transitive_dependencies"]) == set(gen.python_payloads)
