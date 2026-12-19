"""kview.cli — parser kurulumu, registry, main.

Author: Selim Keskin
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import freeze_support
from pathlib import Path
from typing import Any, Dict, List, Optional

from .commands.analyze import cmd_api, cmd_db_schema, cmd_dead_code, cmd_todo, cmd_types
from .commands.graph import (
    cmd_call_tree,
    cmd_callees,
    cmd_callers,
    cmd_cycle,
    cmd_deps,
    cmd_imported_by,
)
from .commands.inspect import cmd_class, cmd_context, cmd_func, cmd_grep, cmd_search
from .commands.navigate import (
    cmd_file,
    cmd_files,
    cmd_head,
    cmd_lines,
    cmd_summary,
    cmd_tail,
    cmd_toc,
)
from .commands.project import cmd_about, cmd_config, cmd_schema
from .models import FileMap
from .output import _out
from .queries import _detect_entrypoints
from .scan import _load_all

_PROG = "kview"


def _add_common(p: argparse.ArgumentParser) -> None:
    """Ortak opsiyonlar (her alt komutta kullanilir: `<cmd> ... --limit N`)."""
    p.add_argument("--limit", type=int, default=50, help="sonuc siniri (0=sinirsiz)")
    p.add_argument(
        "--top", type=int, default=10, help="liste siniri (summary en_buyuk)"
    )
    p.add_argument("--min-lines", type=int, default=0, help="kucuk dosyalari at")
    p.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="ONFK",
        help="ek hariç önek (tekrarlanabilir; örn. --exclude data/backup). "
        "Varsayılan hariçler: build/dist/.venv/venv/__pycache__/.git/*.egg-info",
    )
    p.add_argument("--human", action="store_true", help="okunur cikti (JSON degil)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=_PROG, description="Python kod tabani soru motoru (headless, JSON)"
    )
    ap.add_argument("--project", default=".", help="proje koku (varsayilan CWD)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def mk(
        name: str,
        help: str,
        *pos: tuple[str, str],
        opts: Optional[List[tuple[str, Dict[str, Any]]]] = None,
    ):
        p = sub.add_parser(name, help=help)
        _add_common(p)
        for arg, h in pos:
            p.add_argument(arg, help=h)
        for k, v in opts or []:
            p.add_argument(k, **v)
        return p

    mk("summary", "proje ozeti")
    mk("files", "tum .py dosyalari")
    mk("toc", "dosya iskeleti", ("path", "dosya yolu"))
    mk("file", "tek dosya haritasi", ("path", "dosya yolu"))
    mk("class", "sinif detay", ("name", "sinif adi"))
    mk("func", "fonksiyon detay", ("name", "fonk adi"))
    mk("context", "360° symbol", ("name", "symbol adi"))
    mk(
        "search",
        "ad/docstring/yorum aramasi (string literal kapsam disi; icin grep kullan)",
        ("text", "arama metni"),
    )
    mk(
        "grep",
        "icerik regex",
        ("pattern", "regex"),
        opts=[
            ("--file", {"default": None}),
            ("--sadece-symbol", {"action": "store_true"}),
        ],
    )
    mk("deps", "modul importlari", ("module", "modul/dosya"))
    mk("imported-by", "kimi import ediyor", ("module", "modul adi"))
    mk("callers", "kimi cagiriyor", ("name", "fonk adi"))
    mk("callees", "neyi cagiriyor", ("name", "fonk adi"))
    mk(
        "call-tree",
        "cagri agaci",
        ("name", "fonk adi"),
        opts=[("--derinlik", {"type": int, "default": 3})],
    )
    mk("cycle", "dongusel import")
    mk("api", "API endpoint'leri")
    mk("db-schema", "veritabani semasi")
    mk("entrypoints", "giris noktasi")
    mk("types", "veri modelleri")
    mk("todo", "TODO/FIXME")
    mk("dead-code", "kullanimaz kod")
    mk(
        "about",
        "proje kimligi + README + yapi (proje nedir?)",
        opts=[("--lines", {"type": int, "default": 40})],
    )
    mk("config", "sabitler + ortam degiskenleri")
    mk(
        "head",
        "dosya basi (docstring + ilk N satir)",
        ("path", "dosya yolu"),
        opts=[("--lines", {"type": int, "default": 30})],
    )
    mk(
        "tail",
        "dosya sonu (son N satir + __main__ blogu)",
        ("path", "dosya yolu"),
        opts=[("--lines", {"type": int, "default": 25})],
    )
    mk(
        "lines",
        "serbest satir araligi (sed -n esdegeri; govde/ortala okuma)",
        ("path", "dosya yolu"),
        opts=[
            ("--baslangic", {"type": int, "default": 1}),
            ("--n", {"type": int, "default": 40}),
        ],
    )
    mk(
        "schema",
        "komutlarin cikti semasi + ornek (discoverability)",
        opts=[
            (
                "--komut",
                {
                    "default": None,
                    "help": "komut adi (verilmezse tum komutlarin anahtarlari)",
                },
            )
        ],
    )
    return ap


def _detect_entrypoints_cmd(a, files: Dict[str, FileMap]) -> int:
    return _out({"entrypoint": _detect_entrypoints(files)}, a)


_COMMANDS = {
    "summary": cmd_summary,
    "files": cmd_files,
    "toc": cmd_toc,
    "file": cmd_file,
    "class": cmd_class,
    "func": cmd_func,
    "context": cmd_context,
    "search": cmd_search,
    "grep": cmd_grep,
    "deps": cmd_deps,
    "imported-by": cmd_imported_by,
    "callers": cmd_callers,
    "callees": cmd_callees,
    "call-tree": cmd_call_tree,
    "cycle": cmd_cycle,
    "api": cmd_api,
    "db-schema": cmd_db_schema,
    "entrypoints": _detect_entrypoints_cmd,
    "types": cmd_types,
    "todo": cmd_todo,
    "dead-code": cmd_dead_code,
    "about": cmd_about,
    "config": cmd_config,
    "head": cmd_head,
    "tail": cmd_tail,
    "lines": cmd_lines,
    "schema": cmd_schema,
}


def main(argv: Optional[List[str]] = None) -> int:
    freeze_support()
    ap = build_parser()
    a = ap.parse_args(argv)
    # negatif limit/top sessizce yanlis dilim yapmasin ([::-1] gibi)
    a.limit = max(0, a.limit)
    a.top = max(1, a.top)
    a.min_lines = max(0, a.min_lines)
    if getattr(a, "lines", None) is not None:
        a.lines = max(1, a.lines)
    if getattr(a, "derinlik", None) is not None:
        a.derinlik = max(1, a.derinlik)
    root = Path(a.project).resolve()
    if not root.exists():
        print(
            json.dumps({"hata": f"proje yolu gecersiz: {root}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    # sicak tarama (indeks YOK): her sorgu taze parse; artifact hariçleri scan'de
    files = _load_all(root, tuple(a.exclude))
    if not files:
        print(
            json.dumps({"hata": f".py dosya bulunamadi: {root}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    handler = _COMMANDS[a.cmd]
    return handler(a, files)
