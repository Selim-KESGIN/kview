"""kview.scan — sicak tarama (MP Pool; <=20 dosya tek iseli).

Author: Selim Keskin
"""

from __future__ import annotations

from dataclasses import asdict
from multiprocessing import Pool, cpu_count
from pathlib import Path
from typing import Any, Dict

from .models import ClassInfo, FileMap, Symbol
from .parser import _local_tops, _parse_file

_EXCLUDED_PARTS = (
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "build",
    "dist",
)


def _is_excluded(rel: str, extra: tuple[str, ...] = ()) -> str | None:
    """Dosya yolumu hariç mi? Hariçse anahtarı (part/önek) döndür, değilse None.

    extra önekleri düz metin öneki olarak eşlenir: '--exclude data/backup'
    hem data/backup/ hem data/backup_temp/ altındakileri yakalar."""
    for part in rel.split("/"):
        if part in _EXCLUDED_PARTS or part.endswith(".egg-info"):
            return part
    for pref in extra:
        if rel.startswith(pref):
            return pref
    return None


def _discover(
    root: Path, extra: tuple[str, ...] = ()
) -> tuple[list[Path], Dict[str, int]]:
    """Dosya keşfi: (tutulan dosyalar, hariç tutulan sayılar anahtar-bazlı)."""
    kept: list[Path] = []
    excluded: Dict[str, int] = {}
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        key = _is_excluded(rel, extra)
        if key:
            excluded[key] = excluded.get(key, 0) + 1
        else:
            kept.append(p)
    return kept, excluded


def _worker(arg: tuple[str, str, list]) -> Dict[str, Any]:
    path, root, tops = arg
    fm = _parse_file(Path(path), Path(root), set(tops))
    return asdict(fm)


def _load_all(root: Path, extra_excludes: tuple[str, ...] = ()) -> Dict[str, FileMap]:
    """Tüm .py dosyalarını parse et (MP ile). Sıcak tarama.

    Varsayılan hariçler: .git/node_modules/__pycache__/.venv/venv/build/dist/
    *.egg-info (üretilmiş artifact'lar). Proje-özel hariçler için extra_excludes
    (önek listesi, örn. ('data/backup',))."""
    files, _excluded = _discover(root, extra_excludes)
    if not files:
        return {}
    tops = _local_tops(root)  # bir kez hesapla
    use_mp = len(files) > 20 and cpu_count() > 1
    if use_mp:
        args = [(str(p), str(root), sorted(tops)) for p in files]
        n = max(1, min(cpu_count(), len(files)))
        with Pool(n) as pool:
            results = pool.map(_worker, args)
    else:
        results = [asdict(_parse_file(p, root, tops)) for p in files]
    out: Dict[str, FileMap] = {}
    for r in results:
        # dataclass'a geri çevir (asdict dict verdi)
        fm = _dict_to_filemap(r)
        out[fm.path] = fm
    return out


def _dict_to_filemap(r: Dict[str, Any]) -> FileMap:
    classes = [ClassInfo(**c) for c in r.get("classes", [])]
    functions = [Symbol(**f) for f in r.get("functions", [])]
    method_symbols = [Symbol(**f) for f in r.get("method_symbols", [])]
    nested_symbols = [Symbol(**f) for f in r.get("nested_symbols", [])]
    nested_classes = [ClassInfo(**c) for c in r.get("nested_classes", [])]
    return FileMap(
        r["path"],
        r["lines"],
        r["docstring"],
        r.get("imports", []),
        r.get("imports_internal", []),
        r.get("imports_external", []),
        r.get("globals", []),
        classes,
        functions,
        r.get("errors"),
        constants=r.get("constants", []),
        env_vars=r.get("env_vars", []),
        method_symbols=method_symbols,
        nested_symbols=nested_symbols,
        nested_classes=nested_classes,
        all_names=r.get("all_names", []),
        main_block=r.get("main_block"),
    )
