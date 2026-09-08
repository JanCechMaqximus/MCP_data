# MCP_data — Gita MCP server

> MCP server, který umožní AI (Claude) sáhnout přímo do dat requestů z **Gity 3**
> a **Gity 4**, vytáhnout konkrétní záznamy a rovnou nad nimi udělat analýzu na míru —
> místo ručního stahování a spojování excelů.
>
> Není to „kalkulačka" s pevnými výpočty. Je to flexibilní přístup k datům: řekneš
> Claudovi, co potřebuješ, a on si přes tento server sám vytáhne data a připraví výsledek.

## Přenositelný balíček

Celá tahle složka je balíček. Na jakémkoli počítači s VPN (a přístupem k databázím)
ho stáhneš z GitHubu, spustíš instalaci, doplníš heslo a zapojíš do Claude Desktopu.
Hesla nikdy nejsou součástí balíčku — na každém počítači je jednou zadáš do `.env`,
který zůstává mimo git.

## Rychlá instalace na novém počítači

1. **Stáhni** tuhle složku (`git clone` repozitáře, nebo stažení ZIP z GitHubu).
2. Ve složce `scripts` spusť **`setup.bat`** (dvojklik). Skript:
   - najde Python (a když chybí, řekne, odkud ho stáhnout),
   - nainstaluje potřebné knihovny,
   - vytvoří soubor `.env` ze šablony,
   - vypíše přesný text konfigurace pro Claude Desktop.
3. Otevři `scripts\.env` a doplň **hesla** (a údaje k databázím). *(viz `docs/navod.md`)*
4. Zkopíruj vypsaný blok do `claude_desktop_config.json` a **restartuj Claude Desktop**.
5. Hotovo — v Claude můžeš začít pracovat s daty Gity.

> Potřebuješ Python 3.10+. Když ho nemáš, `setup.bat` ti napíše odkaz ke stažení.

## Co server umí (nástroje)

- `gita_list_databases` — které databáze jsou nastavené a zda mají vyplněné údaje
- `gita_list_tables` — seznam tabulek v Gitě 3 nebo Gitě 4
- `gita_describe_table` — struktura tabulky (sloupce, typy, klíče)
- `gita_run_query` — spustí **čtecí** SQL dotaz (jen SELECT/SHOW/DESCRIBE/EXPLAIN/WITH)

> **Bezpečnost:** server je pouze pro čtení.

### Atlassian (Jira + Confluence)

Kromě databází umí server sáhnout i na Jiru a Confluence — a to i na **dva různé**
Atlassian weby najednou (např. Jira na jednom, Confluence na druhém). Autentizace
je přes jeden **Atlassian API token** (viz `scripts/.env`, klíče `ATLASSIAN_*`,
`JIRA_BASE_URL`, `CONFLUENCE_BASE_URL`). Tahle část umí **čtení i zápis**:

- `jira_search` — hledání issue přes JQL
- `jira_get_issue` — detail issue včetně popisu a komentářů
- `jira_create_issue` — založení nového issue
- `jira_update_issue` — úprava polí issue (název, popis, štítky…)
- `jira_add_comment` — přidání komentáře
- `jira_transition_issue` — změna stavu (např. na „Hotovo“)
- `confluence_search` — hledání stránek přes CQL
- `confluence_get_page` — přečtení stránky podle ID
- `confluence_create_page` — založení nové stránky
- `confluence_update_page` — úprava stránky (verze se zvýší sama)
 Jakýkoli pokus o zápis nebo mazání
> (INSERT, UPDATE, DELETE, DROP…) je odmítnut.

## Obsah balíčku

```
MCP_data/
├── README.md              ← tenhle návod
├── .gitignore             ← chrání hesla (.env) před nahráním do GitHubu
├── scripts/
│   ├── gita_mcp_server.py ← samotný MCP server
│   ├── setup.bat          ← instalace na novém počítači (Windows)
│   ├── vypis_config.py    ← vypíše config pro Claude Desktop
│   ├── test_pripojeni.py  ← rychlý test připojení k databázím
│   ├── requirements.txt   ← seznam knihoven
│   └── .env.example       ← šablona pro přihlašovací údaje
└── docs/
    ├── navod.md           ← podrobný návod krok za krokem
    ├── sessions.md        ← deník práce
    ├── lessons.md         ← poznatky (mj. struktura dat Gity)
    ├── changelog.md       ← verzování
    └── progress.md        ← stav a plán
```

## Poznámky

- **Gita 3** = databáze `gita_prod` na `mariadb-01.vlp.cz`.
- **Gita 4** = `gita4_prod` na `mariadb-02.vlp.cz` (přístup zatím čeká na povolení firewallu).
- Databáze jsou dostupné jen z firemní sítě / přes VPN. Server proto poběží lokálně
  na počítači, který je na VPN. (Vzdálený přístup z mobilu/webu by vyžadoval trvale
  běžící stroj uvnitř sítě — viz `docs/lessons.md`.)

## Přihlašovací údaje

Reálné údaje (hesla, tokeny) patří **jen** do `scripts/.env` (viz `scripts/.env.example`),
který je v `.gitignore` a do gitu se nikdy nenahraje. Do README ani jiných
verzovaných souborů se hesla nepíší.
