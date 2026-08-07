# Changelog (verzování)

Přehled změn po verzích. Nejnovější nahoře.
Formát verzí: `MAJOR.MINOR.PATCH` (velká změna . nová funkce . oprava).

---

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
