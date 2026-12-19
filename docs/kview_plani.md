# kview — Başlangıç Planı

Oluşturma: 2026-10-22 | Durum: **v1.10** (26 komut; R6 state korlugu: about.veri_izleri; pytest 3/3; regresyon 50/50; lint 4 adım temiz)
Konum: `/home/gm/_krag-v3/tools/` (paket `kview/`, giriş `kview.py` wrapper + PATH: `~/.local/bin/kview`) | Olay: **28** (Araç Kataloğu)

## ✅ v1.10 (2026-10-22) — R6: STATE KORLUGU (kullanici: "kview yetersizliklerini gider, basla")
Tetik: _test_only'da 4130 chunk dolu index (data/ 41.5M) + LLM + GUI hazir haldeydi; kview
kod mercegi oldugu icin bu "hal" katmanini goremiyordu, ben de "index kur" onerdim (gereksiz).
Tanı (3 katman): (1) arac korlugu = state veri katmaninda; (2) strateji = nokta sorgular,
bütün harita yok; (3) cerceve = "ne kirik?" yerine "ne hazir?" sorulmali.
**R6-1 — `about.veri_izleri` (yeni alan):** kod-disi urunler: `data_dizini` (boyut+dosya sayisi),
`hazirlik_izleri` (*.faiss/*.pkl/*.idx/*.npz/*.db/*.sqlite + lock dosyalari; .git/build/venv/
mypy-pytest-ruff cache derinliginde bile filtrelendi — 1. versiyonda .mypy_cache 15/20 koltugu
isgal ediyordu, derinlik kontrolu ile duzeltildi), `git` (bool). Canli kanit (_test_only):
`{"data_dizini": "41.5M (16 dosya)", "hazirlik_izleri": ["data/code_index.faiss (16.1M)",
"data/lessons_learned.db (1.8M)", "data/query_history.db (56.0K)"], "git": true}`.
Yeni yardimci: `commands/project._human_size(n)` (B/K/M/G/T).
mypy notu: `with open(...) as f` baglamindan kalma `f` adini R6 donguleriyle calistirmadim
(degisken adi `dosya`); `_human_size` icin int/float ayristirmasi. mypy 16 dosya 0 hata.
- **Dogrulama:** pytest 3/3 (lint SONRASI yeniden); regresyon 50/50; lint 4 adım temiz;
  canli `about` = 3 hazirlik izi + 41.5M + git:true. `__version__` = 1.10.0.
- **Davranis kurali (agent):** bilinmeyen proje → (1) about+README → (2) HAL kontrolu
  (veri_izleri / projenin status komutu / .git) → (3) kod haritası → (4) nokta sorgu.
  Ilk soru "ne hazir?" degil "ne kirik?".

## ✅ v1.9 (2026-10-22) — R5: "GÖZE SOK" TASARIMI (kullanici emri: "kview sonuclari senin gozune sokmali; gozune girmeyen gozulmez")
Tetik: _test_only analizi sirasinda `scripts/scan_target.py` (dunun fullscan sarmalayicisi) gozden kacti.
Kanit: dosya ZATEN `summary.entrypoint` icindeydi (11 maddeye 7. sirada) + `about.yapi`'da
"scripts: 1" olarak gorunuyordu — sinyalin gucu yetmiyordu, takibi ben yapmadim.
Tasarim kurali (kullanici ilkesi): onemli ogeyi gorunur kilma sorumlulugu PYPROBE'a aittir;
tuketiciye "bunu fark et" yukunu birakma.
1. **R5-1 — entrypoint'lere `doc`:** `summary.entrypoint` maddelerine modul docstring basi
   (80 k) eklendi → `scan_target.py` artik "Dis dosya fullscan — Code-RAG Pro analizorleriyle
   hedef dosyayi tara." olarak gorunuyor; takibin anlami cikti.
2. **R5-2 — `about.entrypoint`:** "proje nedir?" komutu artik nasil calistirildigini da
   cevaplariyor (ayni tespit + doc).
3. **R5-3 — `summary.dikkat` (yeni alan, CIKTININ EN BASINDA):** kview'in hesapladigi
   "dikkat" maddeleri: `__main__` blogu OLAN ama hicbir yerden import edilmeyen SERBEST
   SCRIPT'LER (test dizinleri disinda). _test_only sonucu: `__main__.py`, `repl.py`,
   `scripts/scan_target.py` — projenin gizli araclari tam 3'u da yakalandi.
   Not: onceki turda mypy'nin 2 hata verdigini gorup yuzeyde biraktim (ayni gozden-kacirma
   tipinin 2. ornegi) → bu turda duzeltildi (`_doc_of` yardimcisi, queries.py; mypy 16 dosya 0).
- **Dogrulama:** pytest 3/3 (lint SONRASI yeniden); regresyon 50/50; lint 4 adım temiz
  (isort 2 fix, ruff, black, mypy 16 dosya 0 hata); canli `dikkat` = 3 serbest script.
- `queries._doc_of(files, dosya, n=80)` yeni paylasimli yardimci.

## ✅ v1.8 (2026-10-22) — 4. TUR: SİSTEMATİK ŞEMA DENETİMİ (26 komut canlı ölçüm → 8 uyuşmazlık → 9 düzeltme + kayma önleme)
Denetim yöntemi: `tmp/audit_schema.py` — her komutun GERÇEK çıktı anahtarı, `_SCHEMA`
tablosuyla diff edildi (26/26 komut × _test_only). **Sonuç: 8 komut uyuşmuyordu.**
1. **R4-1 (KRİTİK) — `file` şema-uygulama kayması:** `cmd_file` dataclass'ı `asdict` ile
   dump ediyordu → çıktı İngilizce anahtarlar (`path,lines,classes,functions,...`) + 4
   şemada olmayan alan; şema tablosu ayrı yazılmış, **hiç uzlaştırılmamıştı**. Bugün 3 tool
   call bu yüzden boş yandı (KeyError → boş alan → şema kontrolü). Düzeltme: çıktı Türkçe
   anahtara uyarlandı (`dosya, satir, imports_ic, imports_dis, import_detay, sabitler, env,
   siniflar, ic_siniflar, fonksiyonlar, ic_fonk, metotlar, tum_adlar, global_atamalar,
   hatalar, main_blok`); symbol NESNE İÇİ anahtarlar (`name,line,signature`) korundu —
   func/class/context/dead-code'da oturmuş sözleşme. Gerekçe: 25/26 komut Türkçe anahtar
   kullanıyor; tüketici (agent) her oturumda `schema`'dan başlıyor → kırılma maliyeti ~0.
2. **R4-2..R4-7 (düşük/orta) — şema tablosu ölçüme göre düzeltildi** (uygulama daha iyi/kesin
   olduğunda şema uyarlanır): `callees` (→`dosya,satir,neyi_cagiriyor`), `cycle`
   (→`donguler`), `dead-code` (→`kullanimaz_fonk`), `grep` (→`regex`), `head`
   (→`modul_docstring`), `about` (+`proje,+dis_paketler`; readme `baş`; `yapi` tipi),
   `context` (`sınıf`→`class` koşullu; `ayni_dosyadaki` dict).
3. **R4-8 (orta) — sessiz limit kesimi:** `--limit` varsayılan 50; 96 sonuç sessizce 50'de
   kesiliyordu (canlı: `grep "def cmd_"` → ilk okuma 50). Düzeltme: **`--limit 0` =
   sınırsız** — `output._cap(seq, limit)` yardımcı fonksiyonu + 23 kullanım noktası
   (grep/search'deki erken-kesim ve `limit_doldu` hesapları limit<=0 için korumalı).
   Kanıt: `--limit 0` → **96/96**, `limit_doldu=False`.
4. **Kayma önleme (kalıcı garanti):** `tests/test_schema.py` (pytest) + `tests/fixture_proj/`
   (core.py + pyproject.toml + README.md) — 26 komutun gerçek çıktı anahtarı `_SCHEMA`'ya
   karşı birebir denetlenir; `file` Türkçe anahtar + `--limit 0` testleri ayrı. Şema bir daha
   kayarsa test KIRMIZI olur (R4-1 yapısal olarak tekrar edemez).
- **Doğrulama:** pytest **3/3** (lint SONRASI yeniden çalıştırıldı); regresyon **50/50**
  smoke (26 komut × _test_only + _rag_system_pro; hata sözleşmesi `{"hata":...}`+exit=1
  de geçer sayıldı); `grep --limit 0` 96/96; `file` 17/17 anahtar şemayla birebir;
  lint 4 adım temiz (isort 3 dosya, ruff 2 fix, black, **mypy 16 dosya 0 hata**).
- Bilinen sınırlar (bu turda kapsam dışı): `calls` isim-tabanlı çözümleme (import-alias
  takibi yok); `cycle` package-approx (`from X import Y`); `db-schema` `__tablename__`=0
  (projeler ham psycopg2).

## ✅ v1.7 (2026-10-22) — 3. TUR (code-rag-pro analiziyle bulunan 5 eksiklik → 5 düzeltme)
1. **R3-1 (önemli) — api multi-line decorator:** `cmd_api` satır-bazlı regex kullanıyordu
   (`splitlines` + satır-bazı `search` → satır-kırığı asla görülmüyordu). Kanıt: _test_only
   server.py **62/62 endpoint multi-line** (`@app.get(` + path sonraki satırda) → **0/62**
   bulunuyordu; DİŞ DOĞRULAMA: server.py docstring API tablosu (health/search/ask/xref/...)
   + config PUBLIC_PATHS/ENDPOINT_RATE_LIMITS. Düzeltme: bütün-kaynak `re.finditer`
   (parantez ile path arasına boşluk/yorum/satır-kırığı serbest: `(?:\s|#[^\n]*)*`),
   satır numarası offset'ten. Kanıt: **0/62 → 62/62** (toplam 66 endpoint).
2. **R3-2 (önemli) — artifact/backup hariç tutma:** Varsayılan hariçler eklendi:
   `.git/node_modules/__pycache__/.venv/venv/build/dist/*.egg-info` (`_discover` +
   `_is_excluded`, scan.py). Yeni `--exclude ÖNEK` parametresi (tekrarlanabilir; düz metin
   öneki: `--exclude data/backup` → data/backup_temp/ de yakalanır). `summary.hariç_tutanlar`
   saydam rapor. Kanıt: _test_only 324→194 dosya (build: 130 hariç); _code_rag_pro
   `--exclude data/backup` → 309→49 (260 backup hariç; en_buyuk_dosya artık gerçek cli.py).
3. **R3-3 (düşük) — search schema tutarlılığı:** `dosya-docstring` hitlerinde `satir`
   alanı yoktu (9/9). Düzeltme: `satir: 1` eklendi (class/metot/yorum hitleriyle uyumlu).
4. **R3-4 (orta) — schema discoverability:** Yeni `schema [--komut X]` komutu — 26 komutun
   çıktı alanları + tip notları. Gerekçe: bu oturumda JSON anahtarları 4 kez tahminle
   yanıldı (bulunan/cagiran, endpoint int/list...); agent kullanımında şema keşfedilebilir
   olmalı (Araç Kataloğu için de şema kaynağı).
5. **R3-5 (orta) — serbest satır aralığı:** Yeni `lines <path> --baslangic N [--n M]`
   komutu (sed -n karşılığı). Gerekçe: fonk gövdesini okumak için tahmine dayalı grep
   kullanmak zorunda kalındı (context gövde alanı yok; head/tail yalnız baş/son).
   Dogfooding kanıtı: R3-1 regex'i `lines` komutuyla okundu.
- Regresyon: **26/26 komut OK × 2 proje** (_rag_system_pro 339 dosya + _test_only 194);
  lint 4 adım temiz (mypy 14 dosya 0 hata); `config --limit` zaten çalışıyordu (eksik yok).
- code-rag-pro analizi (ikinci tool) durumu: _test_only (code-rag-pro v9.1.0, EN YENİ) —
  194 dosya (build hariç), 66 kök modül; çekirdek: server.py (FastAPI, 62 endpoint) →
  retriever.py (CodeRetriever) → hybrid_searcher.py (HybridSearcher: BM25+FAISS RRF) →
  bm25_index.py + vector_store.py; kurallar: standards_checker.py/bug_scanner.py;
  CLI: cli/commands/ (60+ alt komut). Eski sürümler: _code_rag_pro (61K satır),
  _code_rag_pro_test (72K, monolitik cli.py 2915 satır); _docs dizinleri .py içermiyor.

## ✅ v1.6.1 (2026-10-22) — MODÜLER YAPI (kullanıcı emri: "kview klasörüne taşı, modüler yapının geç")
Tek dosya (1790 satır) → `kview/` paketi (14 kaynak dosya):
```
kview/
├── __init__.py        paket kimliği + __version__ = "1.6.0"
├── __main__.py        python -m kview girişi
├── models.py          Symbol, ClassInfo, FileMap (dataclass)
├── parser.py          AST parser (rekursif scope; 484 satır)
├── scan.py            MP Pool sıcak tarama (<=20 dosya tek işeli)
├── queries.py         sembol/call-graph yardımcıları
├── output.py          _out/_err/_print_human/_norm_rel
├── cli.py             build_parser + _COMMANDS (24) + main
└── commands/
    ├── navigate.py    summary, files, toc, file, head, tail
    ├── inspect.py     class, func, context, search, grep
    ├── graph.py       deps, imported-by, callers, callees, call-tree, cycle
    ├── analyze.py     api, db-schema, types, todo, dead-code
    └── project.py     about, config
```
- **Yöntem:** `_modularize.py` ile deterministik dilimleme — 58 symbol AST ile satır
  doğrulandı (fail-safe: uymazsa ABORT); dilimler orijinal satırlardan birebir.
- **İthal yolu tek yönlü (halka yok):** models ← parser ← scan ← queries ← commands/* ← cli;
  output her yere. F821/F401 = 0 (ruff ile tek geçişte yakalandı: _local_tops, warnings,
  asdict, _PROG, _COMMANDS, freeze_support + 12 eksik import; 11 gereksiz import).
- **Giriş:** eski `kview.py` 15 satırlık WRAPPER (kullanım değişmedi: `python kview.py
  --project <p> <komut>`); ayrıca `python -m kview` (cwd=tools). Her cwd'den çalışır.
- **Doğrulama:** (1) 24/24 komut OK × 2 proje (wrapper üzerinden); (2) **22 komut yedek↔yeni
  BYTE-BİREBİR** (diff=0); (3) lint 4 adım: isort/ruff/black temiz, mypy 14 dosyada 0 hata
  (wrapper mypy'den muaf: "Duplicate module named kview" — mypy kısıtı, not: wrapper 15 satır);
  (4) hata yolu: `{"hata": ...}` + exit=1 korunuyor.
- Yedek: `kview.py.bak.2026-10-22T19:36:06+0300` (orijinal tek dosya).
- Geçiçi test script'leri (temizlik onayı bekliyor): `_modularize.py` (üretici),
  `_scan_test.py`, `_nested_test.py`.

## ✅ v1.6 (2026-10-22) — 2. TUR ÖZ-DENETİM (19 kontrol → 7 eksiklik → 7 düzeltme)
2. turda test edilen alanlar (1. turda hiç dokunulmamış): MP/tek-işelli tutarlılık, index
roundtrip, sınır durumlar (boş/yorum/tek satır/CRLF/syntax hatası), ölü bayraklar,
performans, package çözümleme, Unicode, negatif limit.
1. **R2-1 (önemli) — İndeks kaldırıldı:** `_load_index` tanımlıydı ama ASLA çağrılmıyordu;
   `scan` 1.6MB ölü dosya yazıyordu; `--no-cache` bayrağı ölüydü (kodda 0 referans).
   Karar (kullanıcı onaylı, öneri b): sıcak tarama zaten 0.65 sn → indeks gereksiz.
   Silindi: `scan` komutu, `_save_index`/`_load_index`/`_index_path`/`_IDX_NAME`,
   `--no-cache` bayrağı. Komut sayısı 25 → **24**.
   NOT: /home/gm/_rag_system_pro/.kview.idx (1.6MB) artık yetim — silme onayı bekliyor.
2. **R2-2 (önemli) — Nested class kapsamı:** `class`/`search`/`context`/`types` yalnızca
   top-level `fm.classes`'ı tarıyordu. Kanıt: `class MockChunkar` → conftest'teki nested'ı
   değil, başka dosyadaki aynı adlı top-level sınıfı buluyordu. Düzeltme: `_find_class` +
   `cmd_search` + `cmd_types` → `nested_classes`'ı da tarıyor; search çıktısında
   `nested-class` etiketi. Kanıt: `class MockChunkar` → 2 (conftest.py:57 nested + test dosyası).
3. **R2-3 (orta) — Negatif limit:** `--limit -1` → `[: -1]` = 338 (sessizce yanlış dilim).
   Düzeltme: `main()`'de clamp (limit≥0, top≥1, min_lines≥0, lines≥1, derinlik≥1;
   getattr ile — her alt komutta yok). Kanıt: `--limit -1` → 0 (0 ile tutarlı).
4. **R2-4 (orta) — deps package çözümleme:** `deps api`/`agents`/`feedback` → "bulunamadı"
   (çünkü `api/__init__.py` → `"api.__init__"` modül adı oluyordu). Düzeltme: eşleştirmeye
   `pkg/__init__.py` + noktalı-modül→path haritası eklendi. Kanıt: `deps api` →
   api/__init__.py; `deps agents.researcher` → agents/researcher.py. NOT: namespace package
   (`agents/`, `lib/` — __init__.py YOK) için "bulunamadı" DOĞRU (dosya haritası yok).
5. **R2-5 (düşük) — stdlib ayrımı:** `dis_paketler`'e 28 stdlib modülü karışıyordu.
   Düzeltme: `sys.stdlib_module_names` ile `dis_paketler` (üçüncü taraf) +
   `stdlib_paketler` ayrımı. Kanıt: karışıklık=0 (assert).
6. **R2-6 (düşük) — summary nested sayıları:** `sinif: 401` yalnızca top-level'ı sayıyordu
   (yanıltıcı). Düzeltme: `nested_sinif` (10) + `nested_fonk` (49) alanları eklendi
   (toplam alanlar mevcut anlamlarını korudu — artımsal).
7. **R2-7 (bilgi) — search kapsam notu:** string literal'ler search kapsamı dışı
   (grep'in alanı) — `search "özet"`=0 doğru; 5 eşleşme de Legal_TERMS string değerlerinde.
   Help metnine kapsam notu eklendi.
Geçen kontroller: MP=tek-işelli aynı sonuç (hybrid_search.py: 3/5/38/2431), sınır durumlar
(boş/yorum/tek satır/CRLF/syntax hatası — graceful, hatali_dosya raporu), performans tüm
komutlarda <0.7 sn (339 dosya), about fallback (pyproject/README yok → temiz None),
`func`/`call-tree` metot adıyla (dotname ağacı), `--limit 0` tutarlı.
- Regresyon: **24/24 komut OK × 2 proje** (339 + 76 dosya); lint 4 adım temiz.

## ✅ v1.5 (2026-10-22) — ORTA/DÜŞÜK 6 (öz-denetim envanteri tamamı)
1. **calls tam ad (dotname):** `_call_target` — Name→'f', Attribute(Name koklu)→tam zincir
   'self.reranker.rerank', diger→son attr; `_call_matches` (bare + '.name' sonu) ile uyum.
   Kanıt: `_search_internal` callees 50 cagri, 36 dotname (QueryExpansion.detect_legal_domain,
   concurrent.futures.ThreadPoolExecutor...); `callers _search_internal` → self. cagrisini
   yakaliyor (HybridSearchEngine.search:1070). call-tree cozumleme son segmentten.
2. **dead-code FP filtresi:** __all__ isimleri, CLI dekoratori (argparse/click/typer),
   test_* (pytest dinamik), main elenir; metot+nested dahil tam symbol seti. Kanıt: main/test_
   FP=0; 568 aday (metotlar dahil; once 413 modullu-fonk).
3. **kwonly default imzada:** `_sig_from_node` yeniden yazildi — positional defaults (son N
   hizali) + vararg/kwarg annotation + kwonly kw_defaults (None destekli). Kanıt:
   `__init__(..., debug: bool | None = None) -> None`.
4. **hatali_dosya ozeti:** `summary`'de zaten mevcut (dogrulandi; hata yoksa {}).
5. **grep --sadece-symbol:** yalnizca symbol TANIM satirlari (def/async def/class).
   Kanit: hybrid_search.py 'search' → 12 def satiri.
6. **context limit:** her alt liste zaten --limit ile bolumleniyordu (degisiklik gerekmedi).
- Regresyon: 24/24 komut OK (2 proje); lint 4 adim temiz; OZ-DENETIM ENVANTERI (17 madde) TAMAM.

## ✅ v1.4 (2026-10-22) — ÖNEMLİ 6 (öz-denetim envanterinden)
Parser yeniden yapılandı (rekursif scope yürüyüşü):
1. **Nested fonk/sınıf görünür:** `FileMap.nested_symbols` + `nested_classes`; `_walk_func_inner`
   + `_walk_control` (If/Try/For/While/With/ExceptHandler/Match) ile tam scope; toc'ta
   `nested-class`/`nested-func` tipinde. Kanıt: tests/conftest.py → 6 nested-class
   (MockEmbedder, MockChunk, MockChunker, MockQdrantManager).
2. **Koşullu import görünür:** tüm import'lar tree'de yakalanır; `imports[]` detayına
   `satir` + `kosullu` bayrağı eklendi (TYPE_CHECKING/fonk içi/try-except).
   Kanıt: rag_chain.py → 18 import, 12'si koşullu (L155 from hybrid_search import detect_query_type).
3. **entrypoints `__main__` AST:** parser'da `if __name__ == "__main__"` Compare tespiti →
   `FileMap.main_block` {satir, cagrilar}; `entrypoints` birincil olarak bunu kullanır,
   `tail` de AST'den okur (satır taraması kalktı). Kanıt: 17 → **92/92** giris noktasi
   (grep ile bulunan 92 dosyayla birebir).
4. **api mock FP:** dekorator regex'inde framework on eki (app./router./api./blueprint./bp./
   view.) zorunlu → unittest.mock `@patch` elenir. Kanıt: 47 (gürültülü) → **9 gerçek endpoint**;
   sanity: proje genelinde diger on ekli endpoint deseni 0 (hiçbir sey kacirilmadi).
5. **cycle tam modul cozumleme:** `_import_targets` (dot→path, relative level çözümleme,
   package approx yalnizca cozulmeyende); implicit pkg/__init__ kenari cikarildi
   (package calisma artifact'i → dongu gurusu). Kanıt: 242 → **0**; DOGRULAMA: projenin kendi
   testi tests/test_circular_imports.py import grafinin DAG oldugunu (dongu yok) assert ediyor
   → kview 0 sozu dogru.
6. **`__all__` yakalandi:** `FileMap.all_names`. Kanıt: kok __init__.py → 12+ isim
   (HybridSearchEngine, BGE3Embedder, SemanticChunker...).
- Regresyon: 24/24 komut OK (2 proje); lint 4 adim temiz; indeks 1.6MB; krag-v3 entrypoint 35.
- Kalan envanter (orta/dusuk): calls tam ad (dotname), dead-code FP filtresi, kwonly default,
  hatali_dosya ozet raporu, grep --sadece-symbol, context limit bolumleme (id=12516).

## ✅ v1.3 (2026-10-22) — KRİTİK 3 (öz-denetim envanterinden)
1. **db-schema düzeltildi:** regex nesne grubu tek karakterden tam kimliğe; Python `from`
   import ve `raise X from e` false-positive'leri ayrıştırıldı; satır no + dedupe + anahtar
   kelime filtresi. → 1563 anlamsız "nesne" (tek harfler) → **72 gerçek nesne**
   (kanunlar, yonetmelikler, embedding_outbox, rate_limit_state + INSERT/UPDATE/CREATE).
2. **Metot-seviyeli call graph:** `FileMap.method_symbols` (tam Symbol: satır/imza/params/
   returns/calls/docstring/class_name); `_make_symbol` paylaşımlı; `callers`/`context`/
   `call-tree`/`_symbol_at` metotları tarıyor. Kanıt: `callers detect_query_type` **0 → 2**
   (HybridSearchEngine._search_internal:1666, RAGChain.run:117); `context _search_internal`
   tam 360° (52 call, caller: HybridSearchEngine.search); grep sembol etiketi artık doğru metot.
3. **search kapsamı genişledi:** metot docstring + yorum satırları eklendi. Kanıt:
   `search "session 6"` → 12 sonuç (yalnız yorum/docstring'de olan kavram);
   `search reciprocal` → method HybridSearchEngine._reciprocal_rank_fusion dahil 4 sonuç.
- Regresyon: 24/24 komut OK (2 proje); lint 4 adım temiz; indeks 1.5MB (method_symbols dahil).
- Kalan envanter (önemli/orta): nested parse, koşullu import, entrypoints __main__ AST,
  api mock FP, cycle tam modül çözümleme, __all__, calls tam ad, dead-code filtre,
  kwonly default, hatali_dosya raporu (özellik id=12516).

## ✅ v1.2 (2026-10-22) — "ham dosya okuma" boşluklari kapatildi
- Kullanici uyarisi: inceleme sirasinda `sed`/`tail` ile ham dosyaya dusuldu → kview
  eksigi kapatildi, inceleme artik %100 kview ile yapilabilir:
- **`tail <path> [--lines N]`** (yeni): son N kod satiri (satir numarali) +
  `__main__` bloğu tespiti (satir + blok icindeki cagrilar). → hybrid_search.py:
  main_blok satir 2426, cagrilar [basicConfig, test_hybrid_search].
- **`grep --file <path>`** (yeni): tarama tek dosyaya kilitlenir; limit baska
  dosyalarla tukenmez. + `limit_doldu` bayragi (sayi asil toplam mi belli).
- Regresyon: 24/24 komut OK (tail + scan dahil); lint 4 adim temiz.

## ✅ v1.1 TAMAM (2026-10-22) — "proje nedir?" sorusu artık kview'la cevaplanıyor
- Kullanıcı geri bildirimi: "proje nedir?" sorusuna cevap verirken ham dosyaya (head/grep .md)
  düşüldü → **kview yetmiyor demektir**. Proje seviyesi anlama komutları eklendi:
- **`about`** (yeni): proje kimliği (pyproject.toml → setup.cfg fallback: name/version/
  description/requires-python/dependencies) + README ilk N satır + üst-seviye yapı
  (dizin → .py sayısı) + dış paketler + ana dosya docstring'leri (cli.py/main.py/app.py/...).
  → `_rag_system_pro` çıktısı: name="rag-pipeline-pro", desc="Hukuki dokümanlar için
  Hybrid Retrieval-Augmented Generation Pipeline", 15 dizin, 23 bağımlılık.
- **`config`** (yeni): tüm dosyalarda üst-seviye sabitler (ad=deger, AST unparse) +
  ortam değişkeni kullanımları (os.getenv / os.environ.get / os.environ["X"]).
  → `_rag_system_pro`: 181 sabit, 164 env (REDIS_HOST, PG_HOST, BGE_MULTI_GPU, ...).
- **`head <path> [--lines N]`** (yeni): dosya başı yapılandırılmış görünüm — modul
  docstring (ayrı alan) + docstring bölgesi atlanarak ilk N gerçek kod satırı.
  → hybrid_search.py: docstring 2-14 satır atlandı, 26. satırdan (importlar) başladı.
- Parser genişletme: `FileMap.constants` (name/deger/satir) + `FileMap.env_vars`
  (env/satir) alanları; `_unparse_safe` + `_env_name_from_node` yardımcıları.
- Regresyon: 23 komutun tamamı geçerli JSON (iki test projesi); lint 4 adım temiz.

## ✅ v1 TAMAM (2026-10-22)
- **Dosya:** `/home/gm/_krag-v3/tools/kview.py` (tek dosya, self-contained)
- **20 komut** çalışır (summary/files/toc/file/class/func/context/search/grep/deps/imported-by/callers/callees/call-tree/cycle/api/db-schema/entrypoints/types/todo/dead-code/scan)
- **Lint 4 adım temiz** (isort/ruff/black/mypy)
- **Test:** /home/gm/_rag_system_pro (339 dosya, 70853 satır) + /home/gm/_krag-v3 (76 dosya) — tüm komut geçerli JSON; stderr temiz; hata exit=1
- **Düzeltilen hatalar:** iç/dış sınıflandırma (local_tops), argparse (ortak opsiyonlar alt komutta), `Path(a.project)/path`, `m.group(-1)`→`m.group(2)`, SyntaxWarning bastırma, mypy tip notları
- **İndeks:** `scan` → tek `.kview.idx` (msgpack); varsayılan sıcak tarama (cache yok)

## 1. Amaç
Yüzlerce `.py` dosyalı bir projede **agent'ın (benin) kod tabanını anlık, sıcak veriyle**
taraması ve **sadece ihtiyacı olan bilgiyi** alması. Büyük dosya okumadan → **soru sor →
anında JSON cevap → kararıma göre dosyanın kendisini açar okurum.**

**Agent iş akışı (hedef):**
1. `kview summary` → proje iskeleti (modüller, boyutlar)
2. `kview search <konsept>` / `toc <dosya>` → hedef daralt
3. `kview context <symbol>` / `file <path>` → detay + "okuyayım mı?" kararı
4. **Dosyanın kendisini `read` ile aç** (satır aralıklı) → gerçek kodu oku
5. Gerekirse `callers/callees/deps` → ilişki takibi

## 2. Temel kararlar (onaylı)
| Konu | Karar |
|---|---|
| Konum | `/home/gm/_krag-v3/tools/kview.py` (tek dosya, self-contained) |
| İsim | **kview** |
| Çıktı | Varsayılan **JSON** (stdout); `--human` okunur; `--format msgpack` |
| Paralellik | **MP koru** (multiprocessing Pool; b06: tüm çekirdek) |
| İndeks | **İsteğe bağlı tek dosya** `.kview.idx` (msgpack) — YOKSA sorgu **o an sıcak tarama** yapar. Harita dump'ı YOK (disk çöplük olmasın) |
| Çalışma | Her sorgu **bağımsız + anlık** (headless); `scan` yalnızca hız (cache) |
| Dil | Türkçe (açıklamalar/docstring); kimlikler/kod orijinal |
| Lint | e01: isort → ruff --fix → black → mypy (her değişiklikten sonra) |
| Test | e02: her komut smoke test (kendi dizininde + örnek projede) |

## 3. Komut seti (20 komut)
### Navigasyon
| Komut | İşlev |
|---|---|
| `summary` | Proje özeti: dosya/satır/modül sayısı, en büyükler, iç-dış bağımlılık özet, entrypoint'ler |
| `files` | Tüm .py (yol, satır, sınıf/fonk sayısı, docstring başlığı) |
| `toc <path>` | **Dosya iskeleti** (sınıf/fonk + satır aralıkları) — büyük dosyayı okumadan navigasyon |
| `file <path>` | Tek dosya tam haritası (sınıflar, fonklar, importlar, globals) |

### Hedefli sorgu
| Komut | İşlev |
|---|---|
| `class <ad>` | Sınıf detayı (yöntemler, imza, docstring, satır, kalıtım) |
| `func <ad>` | Fonksiyon detayı (imza, parametreler, docstring, satır, callees) |
| `context <symbol>` | **360°**: docstring + dosya + satır + kimler çağırıyor + neyi çağırıyor + ilişkili symbol'lar (TEK en değerli komut) |
| `search <metin>` | Symbol adı/docstring/tanımda metin arama |
| `grep <regex>` | Dosya **içeriğinde** regex (satır + symbol bağlamı; dosyayı okumadan) |

### İlişki
| Komut | İşlev |
|---|---|
| `deps <modül>` | Modül importları (iç/dış ayrımı) |
| `imported-by <modül>` | Kim bunu import ediyor |
| `callers <fonk>` | Bu fonksiyonu kim çağırıyor |
| `callees <fonk>` | Bu fonksiyon neyi çağırıyor |
| `call-tree <fonk>` | Çağrı ağacı (aşağı doğru; `--derinlik N`) |
| `cycle` | Döngüsel import tespiti |

### Analiz (v16 güçleri, talep üzerine)
| Komut | İşlev |
|---|---|
| `api` | API endpoint haritası (FastAPI/Flask) |
| `db-schema` | Veritabanı şeması (SQLAlchemy/SQL string'leri) |
| `entrypoints` | Giriş noktaları (`if __name__`, CLI parser, app tanımı) |
| `types` | Veri modelleri (dataclass/pydantic/NamedTuple) |
| `todo` | TODO/FIXME/XXX/HACK/BUG yorumları (dosya+satır) |
| `dead-code` | Kullanılmayan symbol/import (ghost entity dahil) |

### Altyapı
| Komut / Bayrak | İşlev |
|---|---|
| `scan [proje]` | İndeks önbelleği oluştur/güncelle (yalnızca hız; sorgu için zorunlu değil) |
| `--json` (vars.) / `--human` / `--format msgpack` | Çıktı formatı |
| `--project <path>` | Global: proje kökü (varsayılan CWD) |
| `--top N` / `--limit N` | Sonuç sınırı |
| `--context N` | Satır bağlamı (grep/toc) |
| `--min-lines N` | Filtre (küçük dosyaları at) |
| `--no-cache` | İndeks kullanma, her sorgu taze tara |
| Hata | `{"hata": "...", "kod": "..."}` + exit≠0 |

## 4. Mimari
```
kview <komut> [arg] [--bayraklar]
      │
      ▼
 PyProbe çekirdeği (tek dosya)
 ├── Parser: AST visitor (sınıf, fonk, metot, import, çağrı, docstring, tip, satır)
 │     └── MP Pool (tüm çekirdek; b06) — dosya başına worker
 ├── İndeks: isteğe bağlı .kview.idx (msgpack; mtime/hash delta)
 │     └── YOKSA → sıcak tarama (o sorgu için anlık parse)
 ├── Sorgu motoru: komut → hedefli JSON cevap
 └── Çıktı: JSON (stdout) | --human
```

**Kritik prensipler:**
- **Sorgu bağımsız:** `kview file src/x.py` → o dosyayı o an parse eder (sıcak). İndeks gerekmez.
- **`scan` = cache:** yalnızca tekrarlayan sorgularda hız; ilk `summary` bile cache'siz çalışır.
- **Disk:** en fazla **1** indeks dosyası (`.kview.idx`); harita dump'ı YOK.
- **Anlık:** her komut < sn (küçük/orta proje); MP ile büyük projede de hızlı.

## 5. Yöntem (adım adım)
| # | Adım | İş | Test |
|---|---|---|---|
| 0 | Olay | olay 28 açık (kayıtlar bağlanır) | — |
| 1 | İskelet | `kview.py`: argparse + komut iskeleti + çıktı katmanı (JSON/human) | `--help`, sahte komut |
| 2 | Parser | AST visitor (sınıf/fonk/import/çağrı/docstring/tip/satır) + dosya işçi | örnek .py parse |
| 3 | MP + sıcak tarama | Pool + sıcak tarama yolu (cache yok) | 10 dosyalı örnek |
| 4 | Navigasyon | summary/files/toc/file | smoke |
| 5 | Hedefli | class/func/context/search/grep | smoke (her biri) |
| 6 | İlişki | deps/imported-by/callers/callees/call-tree/cycle | smoke |
| 7 | Analiz | api/db-schema/entrypoints/types/todo/dead-code | smoke |
| 8 | İndeks | `.kview.idx` + delta + `scan` | cache'li/siz karşılaştırma |
| 9 | Lint + test | e01 (4 adım) + e02 (tüm komutlar, örnek projede) | regresyon |
| 10 | Kaydet | plan güncelle + bellek (f09) + olay 28 notu | — |

## 6. Kalite kriteri (bitişte)
- [ ] Tüm 20 komut **smoke test** (e02) — çalışmaz komut yok
- [ ] Varsayılan çıktı **geçerli JSON** (stdout; log stdout'a karışmaz → stderr)
- [ ] `toc` + `context` + `search` **anlık** (sıcak, cache'siz < 2 sn / 100 dosya)
- [ ] MP doğrulandı (çekirdek sayısı; büyük örnek)
- [ ] Disk: en fazla **1** indeks dosyası; harita dump'ı yok
- [ ] Lint 4 adım temiz (e01)
- [ ] Kendi dizininde (`/home/gm/_krag-v3`) + örnek projede test edildi
- [ ] Bellek kaydı + plan güncellendi + olay 28'e bağlandı

## 7. Risk / Geri dönüş
- **Yeni dosya** (mevcut kod değişmez) → düşük risk; silinirse plandan yeniden üretilir.
- AST parse hatası (bozuk .py) → fail-safe: dosya atlanır + `{"uyari": ...}` (çalışma durmaz).
- MP + büyük proje → RAM; `--worker N` bayrağı (sınırlama) hazır.
- İndeks bayat (dosya değişti) → mtime/hash delta; `--no-cache` garantisi.

## 8. Açık sorular → DENEY İLE CEVAPLANDI (2026-10-22, /home/gm/_rag_system_pro)
**Ölçüm:** 339 .py dosya, 70853 satır, 2415 fonk, 413 sınıf → **tam AST parse = 0.34 sn (tek thread)**.
1. **İndeks varsayılanı:** Tarama zaten <0.5 sn → **sıcak tarama varsayılan; indeks YALNIZCA explicit `scan`** (disk çöplük olmasın). ✅
2. **`context` sınırı:** varsayılan **10** (callers/callees); `--limit N` ile değişsin. ✅
3. **`grep` varsayılanı:** **içerik grep** (tüm dosyalar); `--sadece-symbol` ile symbol/docstring'e daralt. ✅

**Not:** MP, heredoc'ta forkserver hatası verdi (test yöntemi yan ürünü); gerçek `.py` dosyada `freeze_support`+`__main__` guard ile çalışır (v16 deseni). Parse tek threadde zaten hızlı (0.34 sn); MP yalnızca çok büyük projeler için hız.
