# kview v1.8 — 4. Denetim Turu Planı (22-10-2026)

**DURUM: TAMAM (22-10-2026 ~21:15) — onay: "başla". Uygulama + doğrulama aşağıda.**

## Kanıt: sistematik şema denetimi (26 komut × _test_only, canlı ölçüm)

`tmp/audit_schema.py` ile her komutun GERÇEK çıktı anahtarı, `_SCHEMA` tablosuyla diff edildi.
**Sonuç: 26 komutun 8'i uyuşmuyor.**

| # | Komut | Şema diyor | Gerçek çıktı | Değerlendirme |
|---|-------|-----------|--------------|---------------|
| R4-1 | `file` | `dosya,satir,imports,imports_ic,imports_dis,sabitler,env,siniflar,fonksiyonlar,method_symbols,nested_classes,nested_symbols` | `path,lines,docstring,imports,imports_internal,imports_external,globals,classes,functions,errors,constants,env_vars,method_symbols,nested_symbols,nested_classes,all_names,main_block` | **KRİTİK** — `cmd_file` dataclass'ı `asdict` ile dump ediyor; şema ayrı yazılmış, hiç uzlaştırılmamış. Bugün 3 tool call bu yüzden boş yandı |
| R4-2 | `callees` | `fonk,cagrilan,sonuclar` | `fonk,dosya,satir,neyi_cagiriyor` | Uygulama DAHA İYİ (konum bilgisi var) → şema düzeltilecek |
| R4-3 | `cycle` | `dongu,sonuclar` | `dongu,donguler` | Uygulama daha açıklayıcı → şema düzeltilecek |
| R4-4 | `dead-code` | `aday,sonuclar` | `kullanimaz_fonk` | Uygulama daha açıklayıcı → şema düzeltilecek |
| R4-5 | `grep` | `desen,...` | `regex,dosya,bulunan,limit_doldu,sonuclar` | `regex` doğru terim → şema düzeltilecek |
| R4-6 | `head` | `dosya,docstring,ilk_satirlar` | `dosya,modul_docstring,ilk_satirlar` | `modul_docstring` daha kesin → şema düzeltilecek |
| R4-7 | `about` | `kimlik,readme,yapi,ana_docstringler` | +`proje` +`dis_paketler` eksik; readme `bas` (şema `ornek` diyordu) | Şema tamamlanacak |
| R4-8 | `grep` | — | `--limit` varsayılan 50 → 96 sonuç sessizce 50'de kesildi (canlı: `def cmd_` sayısı 96, ilk okuma 50 verdi) | **ORTA** — `limit_doldu` var ama fark edilemiyor; `--limit 0` = sınırsız desteği eklenmeli (0 = kapalı) |
| R4-9 | `context` | `sınıf` alanı | Koşullu (sadece sınıf bulununca var) | Hata değil → şema notu ("koşullu") |

## Düzeltme stratejisi (seçim: hibrit, gerekçeli)

**Kural:** Top-seviye komut anahtarları TÜRKÇE (a01/a02; 25/26 komut zaten Türkçe).
Symbol/ClassInfo **nesne içi** anahtarları (`name,line,signature,...`) KALIYOR —
tüm symbol komutlarında (func/class/file/context/dead-code) oturmuş sözleşme.

1. **R4-1 → uygulama şemaya uyarlanır** (tek kırıcı değişiklik; gerekçe: `file`'ın İngilizce
   anahtarları aracın kendi tutarlılığını bozuyor; tüketici = agent, her oturumda `schema`/keşif
   ile başlıyor → kırılma maliyeti ~0, tutarlılık kazancı kalıcı).
   Yeni `file` çıktısı:
   `dosya, satir, docstring, imports_ic, imports_dis, import_detay, sabitler, env,
   siniflar, ic_siniflar, fonksiyonlar, ic_fonk, metotlar, tum_adlar, global_atamalar,
   hatalar, main_blok`
2. **R4-2..R4-7 → şema uygulamaya uyarlanır** (6 küçük giriş; uygulama daha iyi/kesin).
3. **R4-8 → `--limit 0` = sınırsız** (grep + tüm komutlar; `max(0, limit)` zaten mevcut,
   `hits >= limit` kıyası limit=0'da dikkatli ele alınacak).
4. **Kayma önleme (kalıcı garanti):** `audit_schema.py` proje içine `tests/test_schema.py`
   olarak alınır; her komutun gerçek çıktı anahtarı `_SCHEMA`'ya karşı pytest ile denetlenir.
   Bir daha şema kayarsa test kırmızı olur. (R4-1'in tekrarını yapısal olarak engeller.)

## Doğrulama planı (e02)

1. `tests/test_schema.py` → 26/26 komut (pytest, /home/gm/_python_venv/bin/pytest)
2. Regresyon: 26 komut × 2 proje (`_test_only`, `_rag_system_pro`) — R4-1 dışında anahtarlar
   byte-birebir aynı olmalı; `file` çıktısının yeni anahtarları şemayla birebir
3. `grep --limit 0` sınırı yok (96/96)
4. Lint: isort → ruff check --fix → black → mypy (4 adım temiz)

## Kapsam dışı (biliniyor, bu turda yok)

- `calls` çözümleme isim-tabanlı (import-alias takibi yok) — mimari, ayrı tur
- `db-schema` `__tablename__` = 0 (projeler ham psycopg2 kullanıyor) — veri durumu, kod hatası değil
- `cycle` package-approx (`from X import Y` genişletme) — bilinen sınır

## UYGULAMA + DOĞRULAMA SONUCU (TAMAM)

**Uygulanan değişiklikler:**
- `navigate.py` — `cmd_file` Türkçe anahtara uyarlandı (R4-1); `Optional` import; `_cap` import
- `project.py` — `_SCHEMA`: file (17 alan), callees, cycle, dead-code, grep, head, about,
  context girişleri düzeltildi; `_cap` import
- `output.py` — yeni `_cap(seq, limit)` yardımcı fonksiyonu (limit<=0 = sınırsız)
- `inspect.py` — 8 nokta `_cap` + grep/search erken-kesimi limit<=0 korumalı (R4-8)
- `analyze.py` — 5 nokta `_cap`
- `graph.py` — 6 nokta `_cap`
- `cli.py` — `--limit` help metni "(0=sinirsiz)"
- `__init__.py` — `__version__` 1.6.0 → **1.8.0**
- **YENİ** `tests/test_schema.py` (3 test) + `tests/fixture_proj/` (core.py, pyproject.toml,
  README.md) — kayma önleme (R4-4)

**Doğrulama (hepsi geçildi):**
| Kontrol | Sonuç |
|---|---|
| pytest `test_schema.py` (lint SONRASI yeniden) | **3/3 passed** |
| Regresyon smoke (26 komut × _test_only + _rag_system_pro) | **50/50 OK** |
| R4-8: `grep "def cmd_" --limit 0` | **96/96**, `limit_doldu=False` |
| R4-1: `file` çıktı anahtarı | **17/17** `_SCHEMA` ile birebir |
| Lint: isort / ruff / black / mypy | temiz / 2 fix / temiz / **16 dosya 0 hata** |
| PATH launcher (`~/.local/bin/kview`) | çalışıyor (194 dosya, 45172 satir) |
| Bellek kaydı | id=12582 (kalıcı) |

**Not:** Lint (isort/ruff/black) test SONRASINDA dosya değiştirdiği için pytest ve canlı
doğrulama yeniden çalıştırıldı (e02: her değişim sonrası test).
