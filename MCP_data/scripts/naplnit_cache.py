#!/usr/bin/env python3
"""
Prvotní naplnění cache historií z Gity (jednorázově).

Projde databáze měsíc po měsíci a sesype předpočítaná data do gita_cache.db.
Běží lokálně na tvém počítači (na VPN), takže není omezený časovým limitem MCP.
Je bezpečné ho spustit i opakovaně — už hotové měsíce jen přepíše.

Spuštění: dvojklik na naplnit_cache.bat, nebo `python naplnit_cache.py`
"""

import os
import sys

try:
    import pymysql
    from dotenv import load_dotenv
except ImportError:
    print("Chybí knihovny. Spusť nejdřív setup.bat nebo: pip install -r requirements.txt")
    input("\nEnter pro konec...")
    sys.exit(1)

import gita_cache as gcache

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

DATABASES = [("gita3", "GITA3"), ("gita4", "GITA4")]


def connect(prefix: str):
    return pymysql.connect(
        host=os.getenv(f"{prefix}_HOST"), port=int(os.getenv(f"{prefix}_PORT", "3306")),
        user=os.getenv(f"{prefix}_USER"), password=os.getenv(f"{prefix}_PASSWORD"),
        database=os.getenv(f"{prefix}_DATABASE"), charset="utf8mb4",
        connect_timeout=10, read_timeout=300,
    )


def db_month_range(conn):
    """Zjistí první a poslední měsíc s daty v databázi."""
    with conn.cursor() as cur:
        cur.execute("SELECT DATE_FORMAT(MIN(created_at),'%Y-%m'), "
                    "DATE_FORMAT(MAX(created_at),'%Y-%m') FROM request")
        lo, hi = cur.fetchone()
    return lo, hi


def main():
    print("=" * 60)
    print("  PRVOTNÍ NAPLNĚNÍ CACHE HISTORIÍ GITY")
    print("=" * 60)

    cache = gcache.open_cache()

    for database, prefix in DATABASES:
        if not os.getenv(f"{prefix}_PASSWORD"):
            print(f"\n[{database}] přeskakuji – v .env není heslo.")
            continue
        print(f"\n[{database}] připojuji se...")
        try:
            conn = connect(prefix)
        except Exception as e:  # noqa: BLE001
            print(f"[{database}] PŘESKAKUJI – nedá se připojit: {e}")
            print("           (např. Gita 4 zatím čeká na povolení firewallu)")
            continue

        try:
            lo, hi = db_month_range(conn)
            if not lo:
                print(f"[{database}] žádná data.")
                continue
            months = gcache.months_range(lo, hi)
            print(f"[{database}] data {lo} – {hi} ({len(months)} měsíců). Počítám...")
            for i, mo in enumerate(months, 1):
                r = gcache.sync_month(cache, conn, database, mo)
                print(f"   [{i:>2}/{len(months)}] {mo}: "
                      f"{r['users']:>4} uživatelů, {r['tools']:>2} nástrojů")
            print(f"[{database}] HOTOVO.")
        finally:
            conn.close()

    cache.close()
    print("\n" + "=" * 60)
    print("  Naplnění dokončeno. Cache je připravená.")
    print("=" * 60)
    if sys.stdin and sys.stdin.isatty():
        input("\nEnter pro konec...")


if __name__ == "__main__":
    main()
