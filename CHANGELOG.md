# Changelog — kview

All notable changes to this project are documented here.

## [0.10] — 2026-12-19

İlk gerçek PyPI sürümü. TestPyPI'deki 0.1.x deneme turu bitti; `kview` artık
`pip install kview` ile kurulabilir.

- 26 nokta-sorgu komutu + `schema` + `map` (proje haritası demeti)
- Durum: `--version` → `kview 0.10`

## [0.1.2] — 2026-12-19

`map` komutu eklendi: `kview.mapgen` — agent_map_generator prototipi kview içine
gömüldü. msgpack/.mpk kaldırıldı (JSON only), `tomllib` kullanılıyor,
`generate_dependency_graph` artık her modül için transitif kapanışı hesaplıyor
(önceki: sadece son modül), `BUILTIN_TYPES` sadeleştirildi (stdlib/typing/builtins),
`CREATE TABLE` yalnız string literal argümanlardan okunuyor.

## [0.1.1] — 2026-12-19

`--version` bayragi eklendi (TestPyPI ayni surumu yeniden yuklemeye izin vermedi: 0.1.1).

## [0.1.0] — 2026-12-19

First public release under the name **kview**.

- Renamed from `pyprobe` (internal tool, 2026-10-22 → v1.10) to the public
  name `kview`; package, CLI program, launcher and docs renamed throughout.
- Standalone project layout with `pyproject.toml` (PEP 621), MIT license,
  `kview` console-script entry point, `requires-python >= 3.11`.
- Version single-sourced from package metadata (`importlib.metadata`).
- `Author: Selim Keskin` present in every module docstring.
- GitHub Actions trusted-publishing workflow (`release.yml`).

### Inherited feature set (from pyprobe v1.0–v1.10, 2026-10-22)

- 26 point-query commands + self-describing `schema` command:
  `summary · about · files · config · entrypoints · toc · file · head · tail ·
  lines · class · func · context · search · grep · deps · imported-by ·
  callers · callees · call-tree · cycle · api · db-schema · types · todo ·
  dead-code`
- Stateless hot scan (no index): recursive AST scope walking (nested defs,
  conditional definitions/imports, `__main__` block, `__all__`, constants,
  env-var reads), full dotted call targets, multiprocessing parse (>20 files).
- False-positive guards: dead-code (`__all__`, CLI decorators, `test_*`,
  `main`), api (framework decorator prefix required, multi-line aware),
  db-schema (Python `from` lines, SQL keyword blacklist, string-literal rule).
- Contract stability: `_SCHEMA` output contract + schema-drift pytest guard;
  `--limit 0 = unlimited`; Turkish top-level output keys (test-enforced).
- R5/R6 lessons: `dikkat` (free `__main__` scripts nobody imports) surfaced
  first in `summary`; `about.veri_izleri` (ready artifacts, `data/` size, git)
  answers "is this project already set up?" before any digging.

## [1.10.0] — 2026-10-22 (as `pyprobe`, internal)

- R6 state guard: `about.veri_izleri` (non-code state evidence),
  `_human_size`, cache-dir noise filtering by depth.

## [1.0.0–1.9.0] — 2026-10-22 (as `pyprobe`, internal)

- Core 25 commands; method-level call graph; nested scopes; conditional
  imports; `--limit 0`; Turkish output keys (R4-1); entrypoint docstrings and
  `dikkat` (R5); schema-drift test (R4).
