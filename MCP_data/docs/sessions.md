# Deník sezení (session handover)

Zápis toho, co jsme v jednotlivých sezeních udělali, kde jsme skončili a čím navázat příště.
Nejnovější nahoře.

---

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
