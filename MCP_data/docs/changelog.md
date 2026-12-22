# Changelog (verzování)

Přehled změn po verzích. Nejnovější nahoře.
Formát verzí: `MAJOR.MINOR.PATCH` (velká změna . nová funkce . oprava).

---

## [0.5.0] — 2026-11-30
- `naplnit_cache.bat` nově dělá rychlou aktualizaci: přepočítá jen poslední 3 měsíce
  (aktuální neúplný + 2 předchozí celé). Starší uzavřené měsíce v cache zůstávají.
  - Když cache dlouho neběžela, dopočítá i všechny měsíce od poslední aktualizace
    (žádná díra v datech). Prázdná cache → automaticky plná historie.
- Nový `naplnit_cache_cela_historie.bat` = přepočet celé historie (původní chování).
  Použít jen při prvním naplnění nebo po změně výpočtu v `gita_cache.py`.
- `naplnit_cache.py` má volby `--vse` (celá historie) a `--mesice N` (počet měsíců).
- Záloha původního skriptu: `naplnit_cache_puvodni.py`.

## [0.4.0] — 2026-10-09
- `monthly_tool` má nově sloupec `users` (počet unikátních uživatelů na nástroj,
  měsíc a segment) — umožňuje „kolik lidí používá nástroj X" i offline z cache,
  bez VPN. Pozor: `users` se nedá sčítat přes segmenty ani měsíce.
  - `_read_gita3_month` i `_read_gita4_month` doplňují `COUNT(DISTINCT user)`.
  - Migrace v `open_cache` zahodí starou `monthly_tool` i kvůli chybějícímu
    sloupci `users` (naplní se při přepočtu).
- Vyžaduje restart serveru + přepočet cache (`naplnit_cache.bat`).

## [0.3.0] — 2026-09-07
- `monthly_tool` má nově sloupec `segment` (denik/magaziny/jine) — umožňuje
  rozpad využití nástrojů po segmentech, ne jen dohromady.
  - Nový PK `(database, month, tool, segment)`; v `open_cache` migrace, která
    starou tabulku bez segmentu jednorázově zahodí (doplní se při syncu).
  - `_read_gita3_month` a `_read_gita4_month` u nástrojů joinují na uživatele
    a odvozují segment z domény e-mailu (`_SEG_CASE`).
- `naplnit_cache.py` nově připojuje přes `DictCursor` (stejně jako server) —
  jinak čtecí funkce padaly na „tuple indices must be integers or slices".
- Vyžaduje restart serveru + přepočet cache (`naplnit_cache.bat` pro plnou
  historii, nebo `gita_cache_refresh` pro poslední měsíce).

## [0.2.2] — 2026-09-07
- Cache Gity 4 nově zahrnuje i `audio_transcriptions` („Z audio do textu") a
  `clickbait_check_requests` („Kontrola clickbait") — dřív chyběly, takže Gita 4
  byla v CEO tabulkách podhodnocená o audio přepis (jeden z nejpoužívanějších
  nástrojů).
- `audio_transcriptions` má datum ve sloupci `uploaded_at`, ne `created_at`.
  Přidána mapa `GITA4_DATE_COL` + helper `_g4_date()`; `_read_gita4_month`
  i `db_month_range` teď používají správný datový sloupec per tabulka.
- Nutný restart MCP serveru + přepočet cache Gity 4 (`gita_cache_refresh`,
  příp. plný `naplnit_cache.bat`), aby se historie doplnila.

## [0.2.1] — 2026-09-07
- Oprava `gita_cache_refresh` (padalo na `KeyError: 0`): spojení používá
  `DictCursor`, takže řádky jsou slovníky, ale refresh na ně sahal přes číselný
  index `r[0]`/`r[1]`.
  - `gita_cache.py`: `_read_gita3_month` a `_read_gita4_month` čtou po názvech
    sloupců (`r["email"]`, `r["requests"]`, `r["tool"]`).
  - `db_month_range`: přidány aliasy `mn`/`mx`, vrací `(row["mn"], row["mx"])`
    místo slovníku (opravuje i rozbalení `lo, hi` v `naplnit_cache.py`).
- Nutný restart MCP serveru (Claude Desktop), aby se oprava projevila.

## [0.2.0] — 2026-08-07
- Z projektu udělán přenositelný balíček: `setup.bat` (instalace na novém PC),
  `vypis_config.py` (vypíše config pro Claude Desktop se správnou cestou)
- README přepsán jako návod ke stažení a zprovoznění na jiném počítači
- Ověřeno připojení: Gita 3 OK; Gita 4 čeká na povolení firewallu
- Odstraněn nástroj `gita_month_stats` a skript `mesicni_statistika.py`
  (server má zůstat flexibilní, ne „kalkulačka")

## [0.1.0] — 2026-08-07
- Založena struktura projektu a základní dokumentace
- Přidán MCP server `gita_mcp_server.py` (read-only, MariaDB Gita 3 + Gita 4)
- Nástroje: seznam databází/tabulek, popis tabulky, čtecí SQL dotaz
- Přidán návod (`docs/navod.md`), `.env.example`, `.gitignore`, `requirements.txt`
