# Návod: spuštění a zapojení Gita MCP serveru

Tenhle návod tě krok za krokem provede tím, jak server rozběhnout a připojit
k Claude (přes MCP). Psáno laicky.

---

## 1. Co budeš potřebovat

- Nainstalovaný **Python 3.10+** (ověříš v příkazové řádce: `python --version`)
- Přístupové údaje ke dvěma databázím (host, port, uživatel, heslo, název databáze)
  pro Gitu 3 a Gitu 4

> **Tip k bezpečnosti:** ideální je vytvořit si v MariaDB uživatele, který má
> **jen právo čtení (SELECT)**. Pak nemůže nic pokazit ani teoreticky. Server je
> sice sám o sobě read-only, ale read-only uživatel je druhá pojistka.

## 2. Instalace (nejjednodušší cesta)

Ve složce `scripts` spusť **`setup.bat`** (stačí dvojklik). Udělá za tebe vše:
nainstaluje knihovny, založí `.env` a vypíše konfiguraci pro Claude. Pak pokračuj
krokem 3 (doplnění hesla).

> Ruční varianta (kdyby `setup.bat` nešel): v příkazové řádce ve složce `scripts`
> spusť `pip install -r requirements.txt`.

## 3. Vyplnění přihlašovacích údajů

1. Ve složce `scripts` zkopíruj soubor `.env.example` a pojmenuj kopii `.env`
2. Otevři `.env` v poznámkovém bloku a vyplň hodnoty pro obě databáze:

```
GITA3_HOST=adresa-serveru
GITA3_PORT=3306
GITA3_USER=tvuj_uzivatel
GITA3_PASSWORD=tvoje_heslo
GITA3_DATABASE=nazev_databaze_gita3

GITA4_HOST=adresa-serveru
GITA4_PORT=3306
GITA4_USER=tvuj_uzivatel
GITA4_PASSWORD=tvoje_heslo
GITA4_DATABASE=nazev_databaze_gita4
```

> Soubor `.env` je v `.gitignore`, takže se **nikdy nenahraje do GitHubu**. Hesla
> zůstanou jen u tebe.

## 4. Zapojení do Claude (MCP klient)

Nejjednodušší je nechat si vypsat hotovou konfiguraci se správnou cestou pro tvůj
počítač. Ve složce `scripts` spusť:

```
python vypis_config.py
```

(`setup.bat` ji vypíše taky, na konci.) Skript ti ukáže přesně, co zkopírovat, a
kam — do souboru:

```
%APPDATA%\Claude\claude_desktop_config.json
```

Pokud v něm už nějaké `mcpServers` jsou, přidej do nich jen část `"gita"`. Pak Claude
Desktop **zavři a znovu otevři**. Server „gita" se objeví mezi nástroji.

## 5. Vyzkoušení

V Claude můžeš napsat třeba:

- „Vypiš databáze přes gita." → měl by použít `gita_list_databases`
- „Ukaž tabulky v Gitě 3." → `gita_list_tables`
- „Popiš tabulku requesty v Gitě 4." → `gita_describe_table`
- „Vytáhni z Gity 3 requesty za poslední měsíc." → `gita_run_query`

---

## Řešení potíží

- **„Databáze 'gita3' není nakonfigurovaná"** → chybí údaje v `.env` (krok 3).
- **„Chyba připojení k databázi"** → špatný host/port/heslo, nebo databáze není
  dostupná ze sítě. Ověř, že se k ní dostaneš i jinak.
- **Server se v Claude neobjeví** → zkontroluj cestu k `gita_mcp_server.py`
  v configu a že `python` funguje v příkazové řádce. Po změně configu vždy Claude
  restartuj.
