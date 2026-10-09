#!/usr/bin/env python3
"""
Lehká místní cache dat Gity (SQLite) + synchronizace z databází.

Myšlenka: místo opakovaného stahování statisíců řádků držíme historii „nalehko"
předpočítanou po měsících. Dvě hlavní tabulky:

  monthly_user(database, month, email, requests)
      – jeden řádek na uživatele/měsíc/databázi s počtem jeho requestů.
      Z toho se dá spočítat: aktivní uživatelé po měsících (i unikátní napříč
      Gita 3+4), noví uživatelé (první výskyt), rozpad Deník/Magazíny podle domény.

  monthly_tool(database, month, tool, segment, requests, users)
      – počty requestů a unikátních uživatelů podle nástroje, měsíce a segmentu
      (denik/magaziny/jine). Součet requestů přes segmenty = celkové využití
      nástroje za měsíc (tvůj SUMA_MONTH). Pozor: 'users' přes segmenty NELZE
      sčítat ani SUMovat přes měsíce (stejný člověk se počítá víckrát).

Uzavřené (minulé) měsíce se nemění, takže se počítají jen jednou. Aktuální měsíc
se přepočítá při každé aktualizaci.

Tento modul NEZÁVISÍ na knihovně mcp, aby se dal snadno testovat i spouštět zvlášť.
"""

import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Výchozí umístění cache: MCP_data/data/gita_cache.db
DEFAULT_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "data", "gita_cache.db"
)

# --- SQL logika pro odvození nástroje (stejná jako v původním python_sql.pyw) ---
_REQUEST_TYPE_CASE = """CASE
    WHEN oar.id IS NOT NULL THEN 'OpenAiRequest'
    WHEN ar.id IS NOT NULL THEN 'AnthropicRequest'
    WHEN sr.id IS NOT NULL THEN 'SonixRequest'
    WHEN rr.id IS NOT NULL THEN 'ResearcherRequest'
    WHEN pbr.id IS NOT NULL THEN 'PhotoBanksRequest'
    WHEN bgr.id IS NOT NULL THEN 'BannerGeneratorRequest'
    WHEN ftr.id IS NOT NULL THEN 'FileTextExtractorRequest'
    WHEN tr.id IS NOT NULL THEN 'TranslatorRequest'
    WHEN car.id IS NOT NULL THEN 'CompleteArticleRequest'
    WHEN plmr.id IS NOT NULL THEN 'PlaygroundLanguageModelRequest'
    ELSE 'UnknownRequest'
END"""

_REQUEST_JOINS = """
FROM request r
LEFT JOIN open_ai__request oar ON r.id = oar.id
LEFT JOIN anthropic__request ar ON r.id = ar.id
LEFT JOIN sonix__request sr ON r.id = sr.id
LEFT JOIN researcher__request rr ON r.id = rr.id
LEFT JOIN photo_banks_request pbr ON r.id = pbr.id
LEFT JOIN banner_generator__request bgr ON r.id = bgr.id
LEFT JOIN file_text_extractor_request ftr ON r.id = ftr.id
LEFT JOIN translator_request tr ON r.id = tr.id
LEFT JOIN complete_article__request car ON r.id = car.id
LEFT JOIN playground_language_model_request plmr ON r.id = plmr.id
LEFT JOIN language_model__request lmr ON r.id = lmr.id
LEFT JOIN language_model__prompt lmp ON lmr.prompt_id = lmp.id
LEFT JOIN tool t ON lmp.tool_id = t.id
"""
_TOOL_LABEL = f"COALESCE(t.name, {_REQUEST_TYPE_CASE})"

# Odvození segmentu z domény e-mailu (u = tabulka uživatelů, alias `u`).
# Pozor: tyto CASE se dosazují do dotazů s parametry %s, takže literální '%'
# v LIKE musí být zdvojené ('%%'), jinak to pymysql bere jako formátovací znak.
_SEG_CASE = ("CASE WHEN LOWER(u.email) LIKE '%%@vlp.cz' THEN 'denik' "
             "WHEN LOWER(u.email) LIKE '%%@astrosat.cz' THEN 'magaziny' "
             "ELSE 'jine' END")

# --- Gita 4 má jinou strukturu: jedna tabulka na nástroj -------------------
# Mapování tabulka -> název nástroje (názvy sladěné s Gitou 3, kde to jde).
GITA4_TOOL_TABLES = {
    "title_generation_requests": "Titulky ke článku",
    "titles_clickbait_generation_requests": "Titulky clickbait",
    "perex_generation_requests": "Perex ke článku",
    "summary_generation_requests": "Sumarizace ke článku",
    "quiz_generation_requests": "Kvízy k článkům",
    "paywall_generation_requests": "Text k paywall",
    "translation_requests": "Překlad",
    "context_completion_requests": "Kontext & Doplnění",
    "aio_socials_generation_requests": "AiO Socials",
    "monitoring_summary_requests": "Monitoring souhrn",
    "stock_image_search_requests": "PhotoBanks",
    "canva_generation_requests": "Canva",
    "canva_video_generation_requests": "Canva video",
    "video_generation_requests": "Video",
    "audio_transcriptions": "Z audio do textu",
    "clickbait_check_requests": "Kontrola clickbait",
}

# Některé tabulky Gity 4 nemají 'created_at' — mají vlastní sloupec s datem.
GITA4_DATE_COL = {
    "audio_transcriptions": "uploaded_at",
}


def _g4_date(tbl: str) -> str:
    """Vrátí název sloupce s datem pro danou tabulku Gity 4 (default 'created_at')."""
    return GITA4_DATE_COL.get(tbl, "created_at")


# --- Schéma cache -----------------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS monthly_user (
    database TEXT NOT NULL,     -- 'gita3' | 'gita4'
    month    TEXT NOT NULL,     -- 'YYYY-MM'
    email    TEXT NOT NULL,     -- malými písmeny
    requests INTEGER NOT NULL,
    PRIMARY KEY (database, month, email)
);
CREATE TABLE IF NOT EXISTS monthly_tool (
    database TEXT NOT NULL,
    month    TEXT NOT NULL,
    tool     TEXT NOT NULL,
    segment  TEXT NOT NULL DEFAULT 'jine',   -- denik | magaziny | jine
    requests INTEGER NOT NULL,
    users    INTEGER NOT NULL DEFAULT 0,     -- unikátních uživatelů (distinct)
    PRIMARY KEY (database, month, tool, segment)
);
CREATE TABLE IF NOT EXISTS sync_meta (
    database  TEXT NOT NULL,
    month     TEXT NOT NULL,
    synced_at TEXT NOT NULL,    -- ISO čas poslední synchronizace daného měsíce
    PRIMARY KEY (database, month)
);
-- Pohled s odvozeným segmentem podle domény e-mailu.
CREATE VIEW IF NOT EXISTS v_user_month AS
SELECT database, month, email, requests,
    CASE
        WHEN email LIKE '%@vlp.cz'      THEN 'denik'
        WHEN email LIKE '%@astrosat.cz' THEN 'magaziny'
        ELSE 'jine'
    END AS segment
FROM monthly_user;
"""


def open_cache(path: str = DEFAULT_CACHE_PATH) -> sqlite3.Connection:
    """Otevře (a případně založí) cache databázi včetně schématu."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    # Migrace: starší cache měla monthly_tool bez sloupce 'segment'.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(monthly_tool)").fetchall()]
    if cols and ("segment" not in cols or "users" not in cols):
        conn.execute("DROP TABLE monthly_tool")
        conn.commit()
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn


# --- Pomůcky pro měsíce -----------------------------------------------------

def month_bounds(month: str) -> Tuple[str, str]:
    """Z 'YYYY-MM' udělá (začátek, začátek dalšího měsíce) jako 'YYYY-MM-DD HH:MM:SS'."""
    y, m = map(int, month.split("-"))
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01 00:00:00", f"{ny:04d}-{nm:02d}-01 00:00:00"


def months_range(start: str, end: str) -> List[str]:
    """Seznam měsíců 'YYYY-MM' od start do end včetně."""
    sy, sm = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def current_month() -> str:
    return datetime.now().strftime("%Y-%m")


# --- Synchronizace jednoho měsíce z DB -> cache -----------------------------

def sync_month(cache: sqlite3.Connection, db_conn, database: str, month: str) -> Dict[str, int]:
    """Dosype (přepíše) data jednoho měsíce dané databáze do cache.

    db_conn je otevřené pymysql spojení k příslušné DB. Podle 'database' zvolí
    správné schéma (Gita 3 = jedna tabulka request; Gita 4 = tabulka na nástroj).
    Vrací počty zapsaných řádků {'users': .., 'tools': ..}.
    """
    start, end = month_bounds(month)
    if database == "gita4":
        user_rows, tool_rows = _read_gita4_month(db_conn, start, end)
    else:
        user_rows, tool_rows = _read_gita3_month(db_conn, start, end)
    _write_month(cache, database, month, user_rows, tool_rows)
    return {"users": len(user_rows), "tools": len(tool_rows)}


def _read_gita3_month(db_conn, start, end):
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT LOWER(u.email) AS email, COUNT(*) AS requests "
            "FROM request r JOIN security__user u ON r.user_id = u.id "
            "WHERE r.created_at >= %s AND r.created_at < %s "
            "GROUP BY LOWER(u.email)",
            (start, end),
        )
        user_rows = [(r["email"], int(r["requests"])) for r in cur.fetchall() if r["email"]]
    with db_conn.cursor() as cur:
        cur.execute(
            f"SELECT {_TOOL_LABEL} AS tool, {_SEG_CASE} AS segment, "
            f"COUNT(*) AS requests, COUNT(DISTINCT r.user_id) AS users "
            f"{_REQUEST_JOINS} "
            f"JOIN security__user u ON r.user_id = u.id "
            f"WHERE r.created_at >= %s AND r.created_at < %s "
            f"GROUP BY tool, segment",
            (start, end),
        )
        tool_rows = [(str(r["tool"]), str(r["segment"]), int(r["requests"]), int(r["users"]))
                     for r in cur.fetchall()]
    return user_rows, tool_rows


def _read_gita4_month(db_conn, start, end):
    """Gita 4: posbírá requesty ze všech tabulek nástrojů a spojí je na users.email."""
    # union všech tabulek nástrojů (user_id, created_at), filtr na měsíc uvnitř
    uparts, uargs = [], []
    for tbl in GITA4_TOOL_TABLES:
        dc = _g4_date(tbl)
        uparts.append(f"SELECT user_id FROM {tbl} "
                      f"WHERE {dc} >= %s AND {dc} < %s")
        uargs += [start, end]
    union = " UNION ALL ".join(uparts)

    with db_conn.cursor() as cur:
        cur.execute(
            f"SELECT LOWER(u.email) AS email, COUNT(*) AS requests "
            f"FROM ({union}) x JOIN users u ON x.user_id = u.id "
            f"GROUP BY LOWER(u.email)",
            uargs,
        )
        user_rows = [(r["email"], int(r["requests"])) for r in cur.fetchall() if r["email"]]

    # nástroje: počet za měsíc pro každou tabulku zvlášť
    tparts, targs = [], []
    for tbl, label in GITA4_TOOL_TABLES.items():
        dc = _g4_date(tbl)
        tparts.append(f"SELECT %s AS tool, {_SEG_CASE} AS segment, "
                      f"COUNT(*) AS requests, COUNT(DISTINCT x.user_id) AS users "
                      f"FROM {tbl} x JOIN users u ON x.user_id = u.id "
                      f"WHERE x.{dc} >= %s AND x.{dc} < %s GROUP BY segment")
        targs += [label, start, end]
    with db_conn.cursor() as cur:
        cur.execute(" UNION ALL ".join(tparts), targs)
        tool_rows = [(str(r["tool"]), str(r["segment"]), int(r["requests"]), int(r["users"]))
                     for r in cur.fetchall() if int(r["requests"]) > 0]
    return user_rows, tool_rows


def _write_month(cache, database, month, user_rows, tool_rows):
    """Zapíše (idempotentně) data měsíce do cache."""
    cache.execute("DELETE FROM monthly_user WHERE database=? AND month=?", (database, month))
    cache.executemany(
        "INSERT INTO monthly_user(database, month, email, requests) VALUES (?,?,?,?)",
        [(database, month, e, c) for e, c in user_rows],
    )
    cache.execute("DELETE FROM monthly_tool WHERE database=? AND month=?", (database, month))
    cache.executemany(
        "INSERT INTO monthly_tool(database, month, tool, segment, requests, users) VALUES (?,?,?,?,?,?)",
        [(database, month, t, s, c, u) for t, s, c, u in tool_rows],
    )
    cache.execute(
        "INSERT OR REPLACE INTO sync_meta(database, month, synced_at) VALUES (?,?,?)",
        (database, month, datetime.now().isoformat(timespec="seconds")),
    )
    cache.commit()


def db_month_range(db_conn, database: str):
    """Zjistí první a poslední měsíc s daty v databázi (podle schématu)."""
    if database == "gita4":
        parts = [f"SELECT {_g4_date(t)} AS created_at FROM {t}" for t in GITA4_TOOL_TABLES]
        sql = ("SELECT DATE_FORMAT(MIN(created_at),'%Y-%m') AS mn, "
               "DATE_FORMAT(MAX(created_at),'%Y-%m') AS mx FROM ("
               + " UNION ALL ".join(parts) + ") x")
    else:
        sql = ("SELECT DATE_FORMAT(MIN(created_at),'%Y-%m') AS mn, "
               "DATE_FORMAT(MAX(created_at),'%Y-%m') AS mx FROM request")
    with db_conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
        return (row["mn"], row["mx"])


# --- Čtení z cache ----------------------------------------------------------

def cached_months(cache: sqlite3.Connection, database: str) -> List[str]:
    rows = cache.execute(
        "SELECT month FROM sync_meta WHERE database=? ORDER BY month", (database,)
    ).fetchall()
    return [r[0] for r in rows]


def status(cache: sqlite3.Connection) -> Dict[str, Dict[str, Optional[str]]]:
    """Přehled: pro každou DB rozsah nacachovaných měsíců a čas poslední synchronizace."""
    out: Dict[str, Dict[str, Optional[str]]] = {}
    for db in ("gita3", "gita4"):
        months = cached_months(cache, db)
        last = cache.execute(
            "SELECT MAX(synced_at) FROM sync_meta WHERE database=?", (db,)
        ).fetchone()[0]
        out[db] = {
            "od": months[0] if months else None,
            "do": months[-1] if months else None,
            "pocet_mesicu": len(months),
            "posledni_synchronizace": last,
        }
    return out


def run_read_only(cache: sqlite3.Connection, sql: str) -> List[Dict]:
    """Spustí čtecí SELECT nad cache a vrátí seznam slovníků."""
    s = sql.strip().rstrip(";").strip()
    if not s.lower().startswith(("select", "with")):
        raise ValueError("Nad cache jsou povoleny jen čtecí dotazy (SELECT/WITH).")
    if ";" in s:
        raise ValueError("Jen jeden dotaz, bez středníků uvnitř.")
    rows = cache.execute(s).fetchall()
    return [dict(r) for r in rows]
