#!/usr/bin/env python3
"""
MCP server pro data Gity 3 a Gity 4.

Umožní AI (přes MCP klienta) sáhnout přímo do dvou MariaDB databází, prohlédnout si
jejich strukturu a číst z nich data. Server je ZÁMĚRNĚ POUZE PRO ČTENÍ (read-only) —
povoluje jen dotazy typu SELECT / SHOW / DESCRIBE / EXPLAIN / WITH, takže AI nemůže
v databázi nic změnit ani smazat.

Přihlašovací údaje se načítají ze souboru .env (viz .env.example), nikdy nejsou
napsané přímo v kódu.
"""

import json
import os
import re
from enum import Enum
from typing import Any, Dict, List, Optional

import pymysql
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, field_validator

import gita_cache as gcache  # lehká místní cache (SQLite)

# Načti .env ze stejné složky jako tento skript (i když se spustí odjinud)
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

mcp = FastMCP("gita_mcp")

# --- Konfigurace připojení -------------------------------------------------

# Logická jména databází, která používá AI: "gita3" a "gita4".
# Ke každému se z .env načtou konkrétní údaje.
DB_KEYS = ("gita3", "gita4")


def _db_config(key: str) -> Dict[str, Any]:
    """Sestaví parametry připojení pro danou databázi z proměnných prostředí."""
    prefix = key.upper()  # GITA3_ / GITA4_
    return {
        "host": os.getenv(f"{prefix}_HOST", "localhost"),
        "port": int(os.getenv(f"{prefix}_PORT", "3306")),
        "user": os.getenv(f"{prefix}_USER", ""),
        "password": os.getenv(f"{prefix}_PASSWORD", ""),
        "database": os.getenv(f"{prefix}_DATABASE", ""),
    }


# --- Bezpečnost: povolit jen čtení -----------------------------------------

# Povolená úvodní slova dotazu (jen čtení).
_ALLOWED_STARTS = ("select", "show", "describe", "desc", "explain", "with")

# Zakázaná slova kdekoli v dotazu (zápis / změny struktury).
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|replace|"
    r"grant|revoke|rename|lock|unlock|call|merge|set|into\s+outfile|load\s+data)\b",
    re.IGNORECASE,
)


def _strip_comments(sql: str) -> str:
    """Odstraní SQL komentáře, aby se přes ně nedaly propašovat zakázané příkazy."""
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)  # /* ... */
    sql = re.sub(r"--[^\n]*", " ", sql)                      # -- řádkový
    sql = re.sub(r"#[^\n]*", " ", sql)                       # # řádkový
    return sql


def _assert_read_only(sql: str) -> None:
    """Ověří, že jde o jediný čtecí dotaz. Jinak vyhodí ValueError."""
    cleaned = _strip_comments(sql).strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("Prázdný dotaz.")
    # Zákaz více příkazů najednou (středník uvnitř).
    if ";" in cleaned:
        raise ValueError("Povolen je jen jeden dotaz (bez středníků uvnitř).")
    first = cleaned.split(None, 1)[0].lower()
    if first not in _ALLOWED_STARTS:
        raise ValueError(
            f"Povoleny jsou jen čtecí dotazy ({', '.join(_ALLOWED_STARTS)}). "
            f"Tvůj dotaz začínal na '{first}'."
        )
    if _FORBIDDEN.search(cleaned):
        raise ValueError("Dotaz obsahuje zakázané slovo (zápis/změna dat není povolena).")


def _connect(key: str) -> pymysql.connections.Connection:
    """Otevře read-only spojení k databázi. Volající je zodpovědný za zavření."""
    cfg = _db_config(key)
    if not cfg["user"] or not cfg["database"]:
        raise ValueError(
            f"Databáze '{key}' není nakonfigurovaná. Vyplň v souboru .env hodnoty "
            f"{key.upper()}_USER, {key.upper()}_PASSWORD, {key.upper()}_DATABASE atd."
        )
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=10,
        read_timeout=60,
        charset="utf8mb4",
    )


def _handle_db_error(e: Exception) -> str:
    """Převede výjimku na srozumitelnou hlášku."""
    if isinstance(e, ValueError):
        return f"Chyba: {e}"
    if isinstance(e, pymysql.err.OperationalError):
        return (
            "Chyba připojení k databázi: "
            f"{getattr(e, 'args', ['?'])[0]}. Zkontroluj údaje v .env "
            "(host, port, uživatel, heslo) a že je databáze dostupná."
        )
    if isinstance(e, pymysql.err.ProgrammingError):
        return f"Chyba v SQL dotazu: {e}. Zkontroluj názvy tabulek a sloupců."
    return f"Neočekávaná chyba: {type(e).__name__}: {e}"


# --- Vstupní modely --------------------------------------------------------

class DatabaseName(str, Enum):
    """Kterou databázi použít."""
    gita3 = "gita3"
    gita4 = "gita4"


class ResponseFormat(str, Enum):
    MARKDOWN = "markdown"
    JSON = "json"


class ListTablesInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    database: DatabaseName = Field(..., description="Kterou databázi: 'gita3' nebo 'gita4'.")


class DescribeTableInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    database: DatabaseName = Field(..., description="Kterou databázi: 'gita3' nebo 'gita4'.")
    table: str = Field(..., description="Název tabulky, kterou chceš popsat.", min_length=1, max_length=128)

    @field_validator("table")
    @classmethod
    def _safe_table(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_$]+", v):
            raise ValueError("Neplatný název tabulky (povolena písmena, číslice a _).")
        return v


class RunQueryInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    database: DatabaseName = Field(..., description="Kterou databázi: 'gita3' nebo 'gita4'.")
    sql: str = Field(..., description="Čtecí SQL dotaz (SELECT/SHOW/DESCRIBE/EXPLAIN/WITH).", min_length=1)
    max_rows: Optional[int] = Field(default=200, description="Maximální počet vrácených řádků.", ge=1, le=5000)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN, description="Formát výstupu.")


class CacheRefreshInput(BaseModel):
    """Vstup pro ruční aktualizaci cache."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    database: DatabaseName = Field(..., description="Kterou databázi aktualizovat: 'gita3' nebo 'gita4'.")
    months_back: int = Field(
        default=2, description="Kolik posledních měsíců přepočítat (včetně aktuálního). Malé číslo = rychlé.",
        ge=1, le=6)


class CacheQueryInput(BaseModel):
    """Vstup pro čtení z cache (rychlé, nesahá do databáze)."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    sql: str = Field(..., description="Čtecí SELECT/WITH dotaz nad cache. Tabulky: monthly_user, monthly_tool, view v_user_month (se sloupcem segment: denik/magaziny/jine).", min_length=1)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN, description="Formát výstupu.")


# --- Pomocné formátování ---------------------------------------------------

def _rows_to_markdown(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "_(dotaz nevrátil žádné řádky)_"
    headers = list(rows[0].keys())
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(_cell(r.get(h)) for h in headers) + " |")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\n", " ").replace("|", "\\|")


# --- Nástroje (tools) ------------------------------------------------------

@mcp.tool(
    name="gita_list_databases",
    annotations={"title": "Seznam databází", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
)
def gita_list_databases() -> str:
    """Vrátí seznam databází, které jsou pro server nakonfigurované (gita3, gita4),
    a u každé napoví, jestli má vyplněné připojení v .env.

    Returns:
        str: Markdown seznam databází a jejich stavu.
    """
    lines = ["# Nakonfigurované databáze", ""]
    for key in DB_KEYS:
        cfg = _db_config(key)
        ready = bool(cfg["user"] and cfg["database"])
        stav = "✅ připraveno" if ready else "⚠️ chybí údaje v .env"
        cil = f"{cfg['host']}:{cfg['port']}/{cfg['database']}" if ready else "(nevyplněno)"
        lines.append(f"- **{key}** — {stav} — {cil}")
    return "\n".join(lines)


@mcp.tool(
    name="gita_list_tables",
    annotations={"title": "Seznam tabulek", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
)
def gita_list_tables(params: ListTablesInput) -> str:
    """Vypíše všechny tabulky ve zvolené databázi (gita3 nebo gita4).

    Args:
        params (ListTablesInput):
            - database (str): 'gita3' nebo 'gita4'

    Returns:
        str: Markdown seznam názvů tabulek.
    """
    conn = None
    try:
        conn = _connect(params.database.value)
        with conn.cursor() as cur:
            cur.execute("SHOW TABLES")
            rows = cur.fetchall()
        names = [list(r.values())[0] for r in rows]
        if not names:
            return f"Databáze '{params.database.value}' nemá žádné tabulky."
        head = f"# Tabulky v databázi '{params.database.value}' ({len(names)})\n"
        return head + "\n".join(f"- {n}" for n in names)
    except Exception as e:  # noqa: BLE001
        return _handle_db_error(e)
    finally:
        if conn:
            conn.close()


@mcp.tool(
    name="gita_describe_table",
    annotations={"title": "Popis tabulky", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
)
def gita_describe_table(params: DescribeTableInput) -> str:
    """Popíše strukturu tabulky — sloupce, jejich typy, klíče a null.

    Args:
        params (DescribeTableInput):
            - database (str): 'gita3' nebo 'gita4'
            - table (str): název tabulky

    Returns:
        str: Markdown tabulka se sloupci (Field, Type, Null, Key, Default).
    """
    conn = None
    try:
        conn = _connect(params.database.value)
        with conn.cursor() as cur:
            # Název tabulky je ověřený validátorem, proto lze vložit přímo.
            cur.execute(f"DESCRIBE `{params.table}`")
            rows = cur.fetchall()
        if not rows:
            return f"Tabulka '{params.table}' v '{params.database.value}' nemá žádné sloupce."
        return (f"# Struktura tabulky '{params.table}' ({params.database.value})\n\n"
                + _rows_to_markdown(rows))
    except Exception as e:  # noqa: BLE001
        return _handle_db_error(e)
    finally:
        if conn:
            conn.close()


@mcp.tool(
    name="gita_run_query",
    annotations={"title": "Spustit čtecí SQL dotaz", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
)
def gita_run_query(params: RunQueryInput) -> str:
    """Spustí čtecí SQL dotaz nad zvolenou databází a vrátí výsledek.

    POUZE PRO ČTENÍ: povoleny jsou jen dotazy začínající na SELECT, SHOW, DESCRIBE,
    EXPLAIN nebo WITH. Jakýkoli pokus o zápis/změnu (INSERT, UPDATE, DELETE, DROP…)
    je odmítnut. Výsledek je omezen na max_rows řádků.

    Args:
        params (RunQueryInput):
            - database (str): 'gita3' nebo 'gita4'
            - sql (str): čtecí SQL dotaz
            - max_rows (int): max. počet řádků (1–5000, výchozí 200)
            - response_format (str): 'markdown' nebo 'json'

    Returns:
        str: Výsledek dotazu (markdown tabulka nebo JSON), nebo hláška o chybě.
    """
    conn = None
    try:
        _assert_read_only(params.sql)
        conn = _connect(params.database.value)
        with conn.cursor() as cur:
            cur.execute(params.sql)
            rows = cur.fetchmany(params.max_rows) if cur.description else []
        rows = list(rows)
        if params.response_format == ResponseFormat.JSON:
            return json.dumps(
                {"database": params.database.value, "count": len(rows), "rows": rows},
                indent=2, ensure_ascii=False, default=str,
            )
        head = f"# Výsledek ({params.database.value}) — {len(rows)} řádků\n\n"
        return head + _rows_to_markdown(rows)
    except Exception as e:  # noqa: BLE001
        return _handle_db_error(e)
    finally:
        if conn:
            conn.close()


@mcp.tool(
    name="gita_cache_status",
    annotations={"title": "Stav cache", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
def gita_cache_status() -> str:
    """Ukáže, co je v místní cache: za které měsíce jsou data u Gity 3 a 4 a kdy
    proběhla poslední aktualizace.

    Returns:
        str: Markdown přehled stavu cache.
    """
    try:
        cache = gcache.open_cache()
        st = gcache.status(cache)
        cache.close()
        lines = ["# Stav místní cache", ""]
        for db, info in st.items():
            if info["pocet_mesicu"]:
                lines.append(
                    f"- **{db}**: {info['pocet_mesicu']} měsíců "
                    f"({info['od']} – {info['do']}), "
                    f"poslední aktualizace {info['posledni_synchronizace']}")
            else:
                lines.append(f"- **{db}**: zatím prázdné (data se ještě nestáhla)")
        return "\n".join(lines)
    except Exception as e:  # noqa: BLE001
        return _handle_db_error(e)


@mcp.tool(
    name="gita_cache_refresh",
    annotations={"title": "Aktualizovat cache z databáze", "readOnlyHint": False,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
)
def gita_cache_refresh(params: CacheRefreshInput) -> str:
    """Dotáhne z databáze do cache posledních N měsíců (ručně, na vyžádání).

    Přepočítá jen aktuální a několik posledních měsíců (uzavřené starší měsíce se
    nemění, ty už v cache jsou). Pro prvotní naplnění celé historie slouží samostatný
    postup, tenhle nástroj je na běžnou průběžnou aktualizaci.

    Args:
        params (CacheRefreshInput):
            - database (str): 'gita3' nebo 'gita4'
            - months_back (int): kolik posledních měsíců přepočítat (1–6, výchozí 2)

    Returns:
        str: Které měsíce se aktualizovaly a kolik uživatelů/nástrojů se uložilo.
    """
    conn = None
    try:
        cur_m = gcache.current_month()
        months = gcache.months_range(
            _shift_month(cur_m, -(params.months_back - 1)), cur_m)
        cache = gcache.open_cache()
        conn = _connect(params.database.value)
        results = []
        for mo in months:
            r = gcache.sync_month(cache, conn, params.database.value, mo)
            results.append((mo, r["users"], r["tools"]))
        cache.close()
        lines = [f"# Cache aktualizována ({params.database.value})", ""]
        for mo, u, t in results:
            lines.append(f"- {mo}: {u} uživatelů, {t} nástrojů")
        return "\n".join(lines)
    except Exception as e:  # noqa: BLE001
        return _handle_db_error(e)
    finally:
        if conn:
            conn.close()


@mcp.tool(
    name="gita_cache_query",
    annotations={"title": "Číst z cache (rychlé)", "readOnlyHint": True,
                 "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
def gita_cache_query(params: CacheQueryInput) -> str:
    """Spustí rychlý čtecí dotaz nad místní cache (nesahá do databáze).

    K dispozici jsou tabulky:
      - monthly_user(database, month, email, requests)
      - monthly_tool(database, month, tool, segment, requests, users)
      - v_user_month: jako monthly_user + sloupec 'segment' (denik/magaziny/jine)

    Args:
        params (CacheQueryInput):
            - sql (str): čtecí SELECT/WITH dotaz
            - response_format (str): 'markdown' nebo 'json'

    Returns:
        str: Výsledek dotazu (markdown tabulka nebo JSON).
    """
    try:
        cache = gcache.open_cache()
        rows = gcache.run_read_only(cache, params.sql)
        cache.close()
        if not rows:
            return "_(dotaz nevrátil žádné řádky)_"
        if params.response_format == ResponseFormat.JSON:
            return json.dumps(rows, indent=2, ensure_ascii=False, default=str)
        return _rows_to_markdown(rows)
    except Exception as e:  # noqa: BLE001
        return f"Chyba: {e}"


def _shift_month(month: str, delta: int) -> str:
    """Posune 'YYYY-MM' o delta měsíců (může být záporné)."""
    y, m = map(int, month.split("-"))
    idx = y * 12 + (m - 1) + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


# --- Atlassian nástroje (Jira + Confluence) --------------------------------
# Načteno z modulu atlassian_mcp.py. V try/except, aby chybějící závislost
# (requests) nebo špatná konfigurace nepoložila celý server.
try:
    import atlassian_mcp
    atlassian_mcp.register(mcp)
except Exception as _atl_e:  # noqa: BLE001
    import sys as _sys
    print(f"[gita_mcp] Atlassian nastroje se nenacetly: {_atl_e}", file=_sys.stderr)


if __name__ == "__main__":
    mcp.run()
