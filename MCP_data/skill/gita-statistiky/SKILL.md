---
name: gita-statistiky
description: Příručka pro statistiky využívání interního AI nástroje Gita (verze Gita 3 a Gita 4). Použij vždy, když se uživatel ptá na počty uživatelů nebo requestů, nové či aktivní uživatele, využití konkrétního nástroje, měsíční statistiky (SUMA_MONTH), nebo rozdělení Deník/Magazíny. Definuje pojmy a nabízí hotové SQL postupy a workflow (cache vs. živá databáze).
---

# Statistiky Gita — příručka

Slouží k odpovídání na dotazy o používání interního AI nástroje **Gita**. Data jsou
ve dvou databázích a přistupuje se k nim přes MCP server `gita`.

## Zdroje dat a nástroje

- **Gita 3** = databáze `gita_prod` (server `mariadb-01`). Historie od 12/2023.
- **Gita 4** = `gita4_prod` (server `mariadb-02`). Přístup může být blokovaný firewallem;
  pokud dotaz na `gita4` selže na timeout, není to chyba — jen ještě není povolený.
- **Cache** = lehká místní SQLite databáze s předpočítanou historií po měsících.

Nástroje serveru `gita`:
- `gita_cache_query` — **rychlé** čtení z cache (SQLite). Sem miř většinu dotazů.
- `gita_cache_status` — co je v cache a kdy se naposledy aktualizovala.
- `gita_cache_refresh` — dotáhne z databáze do cache posledních N měsíců (ruční aktualizace).
- `gita_run_query` — **živý** čtecí SQL dotaz do databáze (jen na to, co není v cache).
- `gita_list_tables`, `gita_describe_table` — průzkum struktury databáze.

## Workflow (důležité)

1. **Nejdřív cache** (`gita_cache_query`) — měsíční počty uživatelů, requestů, nástrojů,
   noví/aktivní uživatelé. Je to okamžité a nepotřebuje VPN.
2. Když jsou data zastaralá nebo se uživatel ptá na aktuální/dnešní čísla, navrhni
   nebo proveď `gita_cache_refresh` (poslední měsíce) a pak čti znovu z cache.
3. **Živě do databáze** (`gita_run_query`) jen na to, co v cache není — hlavně vazba
   uživatel↔nástroj (kdo konkrétně používal daný nástroj). Živé dotazy drž krátké
   (jeden až pár měsíců), jinak hrozí timeout.

## Klíčové definice

- **Segment (Deník/Magazíny)** podle domény e-mailu: `@vlp.cz` = **Deník**,
  `@astrosat.cz` = **Magazíny**, ostatní = `jine`.
- **Aktivní uživatel (za měsíc)** = e-mail s alespoň 1 requestem v daném měsíci
  (`COUNT(DISTINCT email)`).
- **Uživatelé celkem za Gita 3+4** = `COUNT(DISTINCT email)` **napříč oběma** databázemi
  (NE součet — stejný člověk může být v Gitě 3 i 4 a počítá se jednou).
- **Nový uživatel** = e-mail, jehož **první výskyt** (nejstarší měsíc) padne do
  sledovaného období — předtím v Gitě nikdy nebyl.
- **Nástroj** = navázaný nástroj (`tool.name`), a když chybí, typ requestu
  (SonixRequest, BannerGeneratorRequest, …, jinak UnknownRequest).
- Čísla jsou **syrová z databáze**. Do prezentací pro CEO si je uživatel může ručně
  učesat — neupravuj je sám, pokud o to výslovně nepožádá.

## Struktura cache (pro `gita_cache_query`, dialekt SQLite)

- `monthly_user(database, month, email, requests)` — uživatel × měsíc × databáze.
- `monthly_tool(database, month, tool, requests)` — nástroj × měsíc × databáze.
- `v_user_month` = `monthly_user` + sloupec `segment` (denik/magaziny/jine).
- `month` je text `YYYY-MM`.

## Hotové SQL postupy — CACHE (`gita_cache_query`)

### CEO tabulka: uživatelé a requesty po měsících (jeden segment)
```sql
SELECT month,
  COUNT(DISTINCT CASE WHEN database='gita3' THEN email END) AS uziv_g3,
  COUNT(DISTINCT CASE WHEN database='gita4' THEN email END) AS uziv_g4,
  COUNT(DISTINCT email)                                     AS uziv_celkem,
  COALESCE(SUM(CASE WHEN database='gita3' THEN requests END),0) AS req_g3,
  COALESCE(SUM(CASE WHEN database='gita4' THEN requests END),0) AS req_g4,
  SUM(requests)                                            AS req_celkem
FROM v_user_month
WHERE segment = 'denik'      -- nebo 'magaziny'
GROUP BY month ORDER BY month;
```

### Měsíční statistika nástrojů (SUMA_MONTH)
```sql
SELECT month, tool, SUM(requests) AS requests
FROM monthly_tool
WHERE database='gita3'        -- vynech pro součet Gita 3+4
GROUP BY month, tool ORDER BY month, requests DESC;
```

### Aktivní uživatelé po měsících (kolik lidí se dívalo)
```sql
SELECT month, COUNT(DISTINCT email) AS aktivnich
FROM v_user_month            -- volitelně WHERE segment='denik'
GROUP BY month ORDER BY month;
```

### Noví uživatelé (počet nových za měsíc, napříč Gita 3+4)
```sql
WITH first_seen AS (
  SELECT email, MIN(month) AS prvni_mesic FROM monthly_user GROUP BY email
)
SELECT prvni_mesic, COUNT(*) AS novych
FROM first_seen GROUP BY prvni_mesic ORDER BY prvni_mesic;
```

### Seznam nových uživatelů v konkrétním měsíci
```sql
WITH first_seen AS (
  SELECT email, MIN(month) AS fm FROM monthly_user GROUP BY email
)
SELECT email FROM first_seen WHERE fm = '2026-07' ORDER BY email;
```

### Celkový počet unikátních uživatelů (za celou historii)
```sql
SELECT COUNT(DISTINCT email) AS unikatnich_celkem FROM monthly_user;
```

## Hotové SQL postupy — ŽIVĚ (`gita_run_query`, dialekt MariaDB)

Použij jen na to, co není v cache — hlavně **kdo (kolik lidí) používal konkrétní
nástroj**. Odvození nástroje vyžaduje tento strom JOINů a `CASE`:

```sql
SELECT COUNT(DISTINCT u.email) AS lidi, COUNT(*) AS requestu
FROM request r
JOIN security__user u ON r.user_id = u.id
LEFT JOIN language_model__request lmr ON r.id = lmr.id
LEFT JOIN language_model__prompt  lmp ON lmr.prompt_id = lmp.id
LEFT JOIN tool t ON lmp.tool_id = t.id
WHERE t.name = 'Titulky ke článku'          -- název nástroje
  AND r.created_at >= '2026-05-01' AND r.created_at < '2026-08-01';
```

Pozn.: nástroje typu SonixRequest/BannerGeneratorRequest apod. nemají `tool.name` —
identifikují se podle přítomnosti záznamu v příslušné pod-tabulce (open_ai__request,
sonix__request, banner_generator__request, …). Pro seznam distinct názvů nástrojů:
`SELECT DISTINCT name FROM tool ORDER BY name;`

## Po povolení Gity 4

Až bude `gita4` dostupná, spustí se jednorázově plnicí skript (`naplnit_cache.bat`),
který doplní historii Gity 4. Poté se sloupce `*_g4` a „celkem" v CEO tabulce naplní
automaticky — postupy výše se nemění.
