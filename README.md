# kview — Python Codebase Question Engine

**Version:** 0.10 · **Author:** Selim Keskin · **License:** MIT

**PyPI:** https://pypi.org/project/kview/ · **GitHub:** https://github.com/Selim-KESGIN/kview · **Issues:** https://github.com/Selim-KESGIN/kview/issues

> A stateless, headless, agent-first CLI that answers precise questions about a
> Python codebase — instantly, as JSON, with **no index, no daemon, no LLM and
> no configuration**. You point it at a project; it parses the code fresh every
> time and answers.

```bash
pip install kview

kview --project /path/to/proj about          # what IS this project?
kview callers run_pipeline                   # who calls this function?
kview file serve/handler.py                  # full map of one file
kview dead-code                              # what is probably unused?
```

---

## 1. What kview is — and what it is not

**kview is a magnifying glass.** It answers *one targeted question at a
time*, fast and machine-readably: "who calls X", "what is in this file",
"which functions are never used", "what does this project even do". It is
built to be driven by an **AI coding agent** (or a shell script) that must
navigate an unfamiliar repository without reading every file.

| | **kview** | **khunt** (full scanner) |
|---|---|---|
| Purpose | *Analysis / navigation*: point queries, code structure, call graph | *Finding*: bugs, OWASP classes, risk scoring, SARIF reports |
| State | **None** — re-parses on every query | Persistent index (BM25/FAISS), caches, baselines |
| Cost per query | Fresh AST parse of the project (parallel) | Index build once, then cached scans |
| Output | JSON (Turkish keys), `--human` for reading | Console, JSON, SARIF 2.1.0, HTML/PDF reports |
| Errors found? | No — it describes structure, not defects | Yes — 26 analyzers, CWE tags, risk scores |

**kview is not a linter, not a type checker, not a search engine for text
literals, and not a test runner.** It is a *structural* question engine:
everything it answers comes from the Python AST plus a few careful regex
passes over source text.

---

## 2. Design principles

1. **Hot scan, zero state.** There is no index to build and nothing to
   invalidate. Every command parses all `.py` files fresh (multiprocessing
   when the project is large enough), so results can never be stale.
2. **Machine-first output.** Default output is JSON on stdout with a stable
   top-level key set per command. Errors are `{"hata": "..."}` on stderr with
   exit code `1`. The key set is *contract-tested* (see §9).
3. **Self-describing.** The `schema` command (§7.27) exposes the output
   contract of every command, so an agent never has to guess field names.
4. **False-positive discipline.** Every heuristic command (dead-code, api,
   db-schema) ships with explicit guards against the known traps (framework
   magic, mock decorators, SQL keyword collisions).
5. **One-way layering.** `models → parser → scan → queries → commands/* →
   cli`. No cycles; each layer imports only from layers below.
6. **Stdlib only.** No third-party dependencies at runtime.

---

## 3. Requirements & installation

- **Python ≥ 3.11** (uses `tomllib`, `ast.unparse`, `sys.stdlib_module_names`)
- **No dependencies** — standard library only (`ast`, `re`, `json`,
  `multiprocessing`, `tomllib`, `dataclasses`, ...)
- Works on Linux/macOS/Windows; Windows-safe via `freeze_support()`

```bash
# from the tools directory (package form)
python -m kview --project /path/to/proj <command> [args]

# or the PATH launcher (this machine)
~/.local/bin/kview --project /path/to/proj <command> [args]
```

---

## 4. Global conventions

### 4.1 Global options (available on every subcommand)

| Flag | Default | Meaning |
|---|---|---|
| `--project PATH` | current dir | Project root to scan |
| `--limit N` | 50 | Cap on result lists; **`0` = unlimited** |
| `--top N` | 10 | Cap for `summary`'s `en_buyuk_dosya` |
| `--min-lines N` | 0 | Skip tiny files in `files` |
| `--exclude PREFIX` | see below | Repeatable extra exclusion prefix |
| `--human` | off | Human-readable text instead of JSON |

Built-in exclusions (generated artifacts, never scanned): `.git`,
`node_modules`, `__pycache__`, `.venv`, `venv`, `build`, `dist`,
`*.egg-info`. `summary.hariç_tutanlar` reports **how many files each
exclusion key removed** — scanning is transparent by default.

### 4.2 Output contract

- Success: JSON object on **stdout**, exit `0`.
- Failure: `{"hata": "message"}` on **stderr**, exit `1` (bad path, unknown
  symbol, syntax error in the requested file, etc.).
- Top-level keys are **Turkish** (`dosya`, `satir`, `fonksiyon`, `hata`, ...)
  — a deliberate, test-enforced convention so the schema never drifts into
  mixed language.
- Negative `--limit`/`--top` values are clamped (never silently reverse a
  slice).

---

## 5. What the parser extracts (per file)

`parser.py` turns every `.py` file into a `FileMap`. It is a full recursive
scope walker, not a top-level-only visitor:

| Extracted | Details |
|---|---|
| **Module docstring**, line count | File identity |
| **Imports** | `import` / `from` with line numbers, `level`, imported names, and a `kosullu` flag when the import is *inside* control flow (`if`/`try`) — conditional imports are visible |
| **Internal vs external split** | An import is *internal* if its top-level name matches a real module/package in the project (`_local_tops`), otherwise external; relative imports are internal |
| **Functions** | Module-level, methods, **nested functions**, and definitions inside `if/try/for/with/match` blocks; each with kind (`func`/`method`/`async`), full signature (positional-only, defaults aligned, `*args`, keyword-only with defaults, `**kwargs`, return annotation), decorators, docstring, line span |
| **Classes** | Top-level and nested; bases, methods, class attributes, decorators, docstring, line span |
| **Call targets** | Every `Call` node per enclosing symbol, as **full dotted names** where possible (`self.reranker.rerank`), falling back to the attribute name for non-name roots |
| **`__main__` block** | Detected from the AST (`if __name__ == "__main__":`) with the calls it makes |
| **`__all__`** | Exported names |
| **Constants** | UPPER_CASE module assignments with value preview (200 chars) |
| **Environment variables** | `os.getenv("X")`, `os.environ.get("X")`, `os.environ["X"]` with line numbers |
| **Errors** | Unreadable file or `SyntaxError` recorded per file — never aborts the scan |

---

## 6. Query engine semantics

- **Call matching** (`_call_matches`): a call site matches symbol `f` if the
  recorded target is exactly `f` (bare name) **or** ends with `.f` (dotted
  path). This intentionally merges same-named methods across classes — see
  §10.
- **Callers** (`_all_callers`): scans *all* symbols (module functions,
  methods, nested) — the call graph is not limited to top-level functions.
- **Import resolution** (`_import_targets`): resolves `from .sub import x`
  relative to the importing file's package; maps `a.b.c` to `a/b/c.py` or
  `a/b/c/__init__.py`; falls back to a package-wide approximation only for
  genuine package imports.
- **Entrypoint detection** (`_detect_entrypoints`): primary signal is the
  AST-detected `__main__` block (with its calls); secondary is a
  `main`/`run`/`cli`/`app` function or a CLI decorator
  (`argparse`/`click`/`typer`).
- **Symbol at line** (`_symbol_at`): returns the *innermost* enclosing
  symbol for a line — used by `grep` to annotate hits.

---

## 7. Command reference (26 commands + `schema`)

> All commands accept the global options from §4.1. `<>` = required argument.

### 7.1 Project overview

| Command | Answers | Key output fields |
|---|---|---|
| `summary` | "What is this project, at a glance?" | `dikkat` (⚠ free scripts: `__main__` present but never imported — shown **first**), `dosya_sayisi`, `hariç_tutanlar`, `toplam_satir`, `sinif`/`nested_sinif`/`fonksiyon`/`nested_fonk`/`metot`, `ic_bagimlilik`/`dis_bagimlilik`, `dis_paketler` (3rd-party) vs `stdlib_paketler`, `en_buyuk_dosya`, `entrypoint` (with docstring preview), `hatali_dosya` |
| `about` | "What IS this project? Is it already set up?" | `kimlik` (from `pyproject.toml` or `setup.cfg`), `readme` (first N lines), `yapi` (dirs with .py counts), `entrypoint`, **`veri_izleri`** (state evidence: `data/` size+count, ready artifacts `*.faiss/*.pkl/*.idx/*.npz/*.db/*.sqlite*` + lockfiles, `git`), `dis_paketler`, `ana_docstringler` |
| `files` | "List every .py file" | `sayi`, `files[{dosya,satir,sinif,fonk,metot,doc,hata}]` sorted by size |
| `config` | "What are the knobs?" | `sabitler` (UPPER_CASE constants with values+lines), `env` (environment variables used, with lines) |
| `entrypoints` | "How do I run it?" | `entrypoint[{dosya,tur,satir,cagrilar|fonk}]` |

### 7.2 File navigation

| Command | Answers | Key output fields |
|---|---|---|
| `toc <path>` | "What is in this file?" | `iskelet[{tip,ad,baslangic,bitis,imza?,doc?,metot?}]` — classes, functions, nested classes/functions, sorted by line |
| `file <path>` | "Full map of one file" | `docstring`, `imports_ic/dis`, `import_detay` (with `kosullu`), `sabitler`, `env`, `siniflar`/`ic_siniflar`, `fonksiyonlar`/`ic_fonk`/`metotlar` (full symbols), `tum_adlar` (`__all__`), `global_atamalar`, `main_blok`, `hatalar` |
| `head <path>` | "Start of the file" | `modul_docstring` (500 chars) + `ilk_satirlar` (first N code lines, docstring region skipped, `N: text` format) |
| `tail <path>` | "End of the file" | `toplam_satir`, `son_satirlar`, `main_blok` (AST-detected) |
| `lines <path>` | "Read lines N..N+M" | `baslangic`, `bitis`, `satirlar` (`sed -n 'N,+M p'` equivalent) |

### 7.3 Symbols

| Command | Answers | Key output fields |
|---|---|---|
| `class <name>` | "Show me this class everywhere" | `classlar[{name,file,line,end_line,docstring,bases,methods,attributes,decorators}]` |
| `func <name>` | "Show me this function/method everywhere" | `fonksiyonlar[Symbol]` (signature, params, returns, decorators, calls, docstring) |
| `context <name>` | "360° around this symbol" | `tür`, `class` or `fonksiyon` detail, `neyi_cagiriyor` (callees), `kime_cagrilan` (callers, self-call excluded), `ayni_dosyadaki` (neighbours) |

### 7.4 Search

| Command | Answers | Key output fields |
|---|---|---|
| `search <text>` | "Find this concept by name/doc/comment" | `sonuclar[{dosya,nerede,satir,yapı}]` — matches file/class/function/method **names and docstrings** plus `#` comments. **String literals are out of scope — use `grep` for content.** |
| `grep <pattern>` | "Regex over file content" | `sonuclar[{dosya,satir,symbol,satir_metni}]`, `limit_doldu`; options: `--file F` (single file), `--sadece-symbol` (only `def`/`class` definition lines); `symbol` = innermost enclosing symbol |

### 7.5 Dependency & call graph

| Command | Answers | Key output fields |
|---|---|---|
| `deps <module>` | "What does this module import?" | `modul` (resolved file), `ic_import`, `dis_import`, `import_detay` |
| `imported-by <module>` | "Who imports this module?" | `import_edilen_dosya`, `sonuclar[{dosya,import}]` |
| `callers <name>` | "Who calls this function/method?" | `cagiran`, `sonuclar[{dosya,fonk,satir}]` — matches bare name and dotted-tail names |
| `callees <name>` | "What does this function call?" | `neyi_cagiriyor` (recorded call targets) |
| `call-tree <name>` | "Expand the call tree downward" | `agac[{fonk,derinlik}]` via BFS; `--derinlik N` (default 3) |
| `cycle` | "Are there import cycles?" | `dongu`, `donguler` (module chains) — DFS over the resolved module graph |

### 7.6 Surface & hygiene

| Command | Answers | Key output fields |
|---|---|---|
| `api` | "List HTTP endpoints" | `endpoint`, `sonuclar[{dosya,satir,yol,dekorator}]` — regex over source; **requires a framework prefix** (`app.`/`router.`/`api.`/`blueprint.`/`bp.`/`view.`) so `unittest.mock`'s `@patch('/x')` cannot produce false endpoints; multi-line decorators supported |
| `db-schema` | "List DB objects referenced" | `sqlalchemy_tablo` (`__tablename__`), `sql_nesne` (objects in `CREATE TABLE`/`INSERT INTO`/`FROM`/`UPDATE`), `sonuclar` — guards: Python `from x import y` lines skipped; lowercase keywords accepted only inside string literals; SQL keyword blacklist applied |
| `types` | "List data models" | `veri_modeli`, `sonuclar[{dosya,sinif,kalitima,dek,attr}]` — `BaseModel`/`dataclass`/`NamedTuple`/pydantic-style classes |
| `todo` | "List TODO/FIXME/XXX/HACK/BUG comments" | `toplam`, `sonuclar[{dosya,satir,etiket,metin}]` |
| `dead-code` | "What is probably unused?" | `kullanimaz_fonk`, `sonuclar[{dosya,fonk,satir}]` — public functions/methods never called anywhere; **false-positive guards**: names in `__all__`, `main`, `test_*` (pytest dispatch), functions decorated with `argparse`/`click`/`typer`, private (`_`) names |

### 7.7 Self-description

| Command | Answers | Key output fields |
|---|---|---|
| `schema [--komut NAME]` | "What exactly does each command output?" | Without `--komut`: every command and its output keys. With it: the full key→type table for that command. The contract is the `_SCHEMA` table in `commands/project.py` |

---

## 8. Architecture

```
kview/
├── __init__.py        package doc + __version__ (1.10.0)
├── __main__.py        `python -m kview` entry
├── cli.py             argparse builder, command registry, main()
├── models.py          Symbol · ClassInfo · FileMap (dataclasses)
├── parser.py          AST → FileMap (recursive scopes, calls, env, __main__)
├── scan.py            discovery + parallel parse (hot scan, exclusions)
├── queries.py         symbol/call-graph/import resolution helpers
├── output.py          JSON/human output, error contract, --limit 0
├── commands/
│   ├── navigate.py    summary · files · toc · file · head · tail · lines
│   ├── inspect.py     class · func · context · search · grep
│   ├── graph.py       deps · imported-by · callers · callees · call-tree · cycle
│   ├── analyze.py     api · db-schema · types · todo · dead-code
│   └── project.py     about · config · schema (+ _SCHEMA contract)
└── tests/
    ├── test_schema.py     schema-drift guard (pytest)
    ├── regresyon.py       26 commands × 2 real projects smoke
    └── fixture_proj/      crafted fixture (nested, dead-code, call graph)
```

**Parallelism:** projects with more than 20 files and more than one CPU parse
in a `multiprocessing.Pool` (one task per core); smaller projects parse
serially to avoid process overhead. `freeze_support()` keeps Windows builds
safe.

---

## 9. Testing & contract stability

- **`test_schema.py`** runs all 26 commands against the fixture and asserts
  the *actual* top-level JSON key set equals `_SCHEMA` — any output change
  without a schema update turns the suite red (schema-drift prevention).
  It also enforces Turkish keys on `file` and the `--limit 0 = unlimited`
  contract.
- **`regresyon.py`** smoke-runs every command on two real, large projects
  and validates the output contract (exit 0 + JSON, or exit 1 + `{"hata"}`).
- The fixture (`fixture_proj/core.py`) deliberately contains a nested class,
  a nested function, a dead-code candidate, a call chain, constants and an
  env-var read.

---

## 10. Known limitations (honest list)

1. **Python only.** No other languages are parsed.
2. **Name-based call graph.** Calls are matched by bare name or dotted tail
   (`.f`); same-named functions/methods in different modules are merged.
   Dynamic dispatch (`getattr`, registries, monkey-patching, DI containers)
   is invisible.
3. **`search` ignores string literals** by design (names, docstrings,
   comments only); use `grep` for content.
4. **`api` needs the decorator prefix whitelist** (`app/router/api/blueprint/
   bp/view`); a router mounted under a custom name is missed.
5. **`db-schema` is regex-based**, not a SQL parser: dynamic SQL built at
   runtime and ORM query-builder usage are not captured.
6. **`dead-code` is a heuristic.** Framework magic (signals, hooks,
   plugin registries, `__init_subclass__` dispatch) can still produce false
   positives; the built-in guards cover the common CLI/web/test cases.
7. **`cycle` sees module-level imports only** (function-level imports are
   recorded but not graphed).
8. **Hot scan costs CPU per query.** Large monorepos re-parse on every
   command; that is the price of zero staleness (see §8 for the parallel
   path).
9. **No type inference** beyond annotations; `returns`/params are verbatim
   annotations, not resolved types.

---

## 11. Version history

| Version | Date | Highlights |
|---|---|---|
| v1.0–v1.9 | 2026-10-22 | Core 25 commands; metot-level call graph; nested scopes; conditional imports; `--limit 0`; Turkish output keys (R4-1); entrypoint docs + `dikkat` (R5) |
| **v1.10** | 2026-10-22 | **R6 state guard**: `about.veri_izleri` exposes non-code artifacts (ready index/DB/lock files, `data/` size, git) so the agent asks *"what is ready?"* before *"what is broken?"*; `_human_size` helper; cache-dir noise filtered by depth |

Lessons encoded into the tool (from real use): *tool blindness to project
state*, *"what is ready?" before "what is broken?"*, and free scripts with a
`__main__` block nobody imports are surfaced at the **top** of `summary`.

---

## 12. Lineage & purpose

`kview` is the **agent's eye** in this workspace's tool lineage:

```
_agent_map_generator (Sep 2026, batch map experiments)
        └─→ pyprobe (Oct 2026, point-query question engine)
                └─→ kview (Dec 2026, same tool, public name — this project)
                        · khunt (Dec 2026, sibling: deep scanner, bugs/OWASP/SARIF)
```

Born during the K-RAG project's "Tool Catalog" event (Olay 28) as the
exploration layer for an AI coding agent: fast, stateless, JSON-first, and
answer-shaped. `kview` answers *what is there*; `khunt` answers *what is
wrong*.

---

**Author:** Selim Keskin
