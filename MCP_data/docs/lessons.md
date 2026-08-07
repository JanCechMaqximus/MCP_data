# Poučení (lessons learned)

Věci, na které jsme narazili, a co si z nich pamatovat do příště.
Krátké body: *problém → řešení / ponaučení.*

---

## Struktura dat Gity (z existujících skriptů python_sql.pyw + dokumentace)

- **Gita 3** = DB `gita_prod` na `mariadb-01.vlp.cz`; **Gita 4** = `gita4_prod` na `mariadb-02.vlp.cz`. Uživatel `cechj`, stejné heslo pro obě (read-only SELECT).
- Hlavní tabulka: `request` (sloupce mj. `user_id`, `medium_id`, `created_at`).
- Typ requestu se zjišťuje `LEFT JOIN` na dílčí tabulky a `CASE` (open_ai__request, anthropic__request, sonix__request, researcher__request, photo_banks_request, banner_generator__request, file_text_extractor_request, translator_request, complete_article__request, playground_language_model_request). Když nic nesedí → `UnknownRequest`.
- Název nástroje: `request → language_model__request (lmr) → language_model__prompt (lmp) → tool (t.name)`.
- Uživatel: `request.user_id → security__user.email`.
- Měsíce se značí formátem `M_MM_YY` (např. `M_03_26`).
- Výstupy: kumulativní tabulka po měsících, SUMA_MONTH (nástroj × měsíc), TOP50 uživatelů, noví uživatelé, a rozdělení Deník/Magazíny podle seznamu emailů.

## Nápady na zlepšení oproti dnešku
- Dnešní skript stahuje VŠECHNY řádky a agreguje v pandas → pomalé. Agregaci (počty po měsících a nástrojích) lze udělat rovnou v SQL (`GROUP BY`), takže se přenáší jen malý výsledek → mnohem rychlejší. Tohle je hlavní přínos MCP verze.

## Technické záludnosti (řešeno)
- `mcp 2.0.0` přejmenovalo vnitřní moduly (zrušen `mcp.server.fastmcp`, místo toho
  `mcp.server.mcpserver.MCPServer`). Náš server je psaný na FastMCP z řady 1.x →
  v requirements držíme `mcp>=1.29.0,<2`. Projev chyby: v Claude „gita — failed,
  Server disconnected".
- `from __future__ import annotations` v souboru serveru rozbíjí generování schémat
  nástrojů (pydantic neumí resolvovat typy jako `DatabaseName`). NEPOUŽÍVAT v tomto
  souboru.

## Bezpečnost
- Ve stávajícím `python_sql.pyw` je **DB heslo natvrdo v kódu** (plain text). Pokud se ty skripty někdy commitnou do GitHubu, heslo unikne. V MCP verzi držíme heslo jen v `.env` (gitignored). Doporučení: heslo po čase změnit, protože už bylo v běžných souborech.
