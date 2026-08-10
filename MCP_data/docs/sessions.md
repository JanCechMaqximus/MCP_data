# Deník sezení (session handover)

Zápis toho, co jsme v jednotlivých sezeních udělali, kde jsme skončili a čím navázat příště.
Nejnovější nahoře.

---

## 2026-08-09 — cache + živý CEO artifact hotové

**Hotovo:**
- Cache (bod 1) postavena, historie Gity 3 naplněna (33 měsíců, 12/23–8/26), commity na GitHubu.
- Server rozšířen o `gita_cache_status`, `gita_cache_refresh`, `gita_cache_query`.
- **Živý artifact „gita-ceo-statistiky"** (bod 2) FUNGUJE: tabulky Deník/Magazíny,
  uživatelé a requesty po měsících, sloupce Gita 3/4/celkem, čte z cache.
- Vyřešené záludnosti artifactu: kódování → přidat `<meta charset="utf-8">`;
  nástroj vrací data jako `{"result":"<json>"}` → v JS parsovat přes helper `toArray`.
- Definice D/M: podle **domény** (@vlp.cz / @astrosat.cz). Pozor: Honzovy staré CEO
  slajdy byly ručně „učesané", takže se od syrových čísel z DB liší (to je OK).

**Bod 3 (skill) HOTOVO:** skill `gita-statistiky` uložený a aktivní (definice + SQL
postupy pro cache i živou DB, workflow „nejdřív cache"). Ověřen recept na nové uživatele.
Kopie v repu: `MCP_data/skill/gita-statistiky/SKILL.md`.

**Všechny 3 body hotové.** Zbývá jen občasná údržba:
- Poslední commit (`192fb0c`) poslat na GitHub: `git push`.
- Gita 4: po povolení firewallu spustit `naplnit_cache.bat` → G4 sloupce v artifactu naskočí.
- Běžná aktualizace: „aktualizuj data" → `gita_cache_refresh`, pak v artifactu Reload.
- Zrušit starý GitHub token z chatu (přihlášení jede přes gh CLI).

---

## 2026-08-07 (večer) — kde navázat příště

**Stav:** Server `gita` běží v Claude Desktopu a odpovídá (ověřeno: lehký dotaz OK,
těžký dotaz s DISTINCT+doména přes celou tabulku → timeout — proto dává smysl cache).

**Domluvený plán (postavit po krocích):**
1. **Cache** `gita_cache.db` (SQLite) s předpočítanými tabulkami: měsíční uživatelé a
   requesty za Gitu 3 / Gitu 4 / dohromady (unikátní lidi napříč oběma = DISTINCT email),
   rozpad Deník `@vlp.cz` / Magazíny `@astrosat.cz`, měsíční počty nástrojů, tabulka
   uživatelů s „poprvé viděn". Server rozšířit o nástroje: číst z cache + aktualizovat cache
   (jen nové/aktuální měsíce, uzavřené se nemění).
2. **Živý artifact pro CEO** — dvě tabulky (Deník, Magazíny) jako ve slajdech
   `VLM_AI_28.7.26`: uživatelé a requesty po měsících, Gita 3+4. Čte z cache (rychlé),
   ukazuje datum poslední aktualizace + tlačítko obnovit.
3. **Skill** — příručka: definice (doména = Deník/Magazíny, nový/aktivní uživatel, seznam
   nástrojů) + postup (nejdřív cache, na zbytek živě do DB).

**Otevřená otázka na příště:** synchronizace cache ručně, nebo automaticky (naplánovaná
úloha, např. každé ráno)?

**Důležité vstupy od Honzy (uloženo i v lessons):**
- CEO tabulka „Celkem" u uživatelů = UNIKÁTNÍ lidé napříč Gita 3+4 (ne součet!).
- Deník = `@vlp.cz`, Magazíny = `@astrosat.cz`.
- Podklady: `output_data.xlsx` (historické tabulky Gita 3), slajdy `VLM_AI_28.7.26*.pdf`.

**Drobnost:** commit s opravou (mcp<2) je zatím jen lokálně — až bude čas, `git push`.

## 2026-08-07 — Založení projektu + první MCP server

**Co se udělalo:**
- Vytvořena struktura `MCP_data/` se složkami `scripts/` a `docs/`
- Založeny základní dokumenty: README, sessions, lessons, changelog, progress
- **Postaven první MCP server** (`scripts/gita_mcp_server.py`) — read-only přístup
  ke dvěma MariaDB databázím (Gita 3, Gita 4)
- Nástroje: `gita_list_databases`, `gita_list_tables`, `gita_describe_table`, `gita_run_query`
- Bezpečnostní pojistka „jen čtení" otestována (blokuje INSERT/UPDATE/DELETE/DROP
  i pokusy schované přes komentář nebo středník)
- Přidán `.env.example`, `.gitignore` (chrání hesla), `requirements.txt`, `docs/navod.md`

**Odpoledne — upřesnění směru + balíček:**
- Ověřeno připojení: **Gita 3 funguje** (846 522 requestů). **Gita 4 blokuje firewall**
  — z VPN (10.3.128.133) není route na mariadb-02 (10.3.2.101:3306). Čeká na správce sítě.
- Honza upřesnil vizi: **NE „kalkulačka"** s pevnými výpočty, ale flexibilní přístup k datům —
  Claude si sám poskládá dotaz na míru a udělá jednorázovou analýzu. Proto odstraněn
  nástroj `gita_month_stats` i skript `mesicni_statistika.py`. Server zůstává na 4 obecných
  read-only nástrojích.
- Rozhodnuto: **zůstat lokálně** (desktop, stdio). Vzdálený přístup z mobilu/webu by
  vyžadoval trvale běžící stroj uvnitř sítě (Cloudflare Tunnel), což Honza teď nemá.
- Z projektu udělán **přenositelný balíček**: `setup.bat` (instalace), `vypis_config.py`
  (config pro Claude), README přepsán jako návod ke stažení na jiný počítač.

**Kde jsme skončili / co dál:**
- Honza zapojí server do Claude Desktopu (`setup.bat` → doplnit heslo → config → restart)
  a vyzkouší reálný dotaz (např. statistika nástroje „titulky", překryv uživatelů G3/G4).
- Až povolí firewall, Gita 4 poběží automaticky.
- Pushnout do GitHubu (`git push` u Honzy).
