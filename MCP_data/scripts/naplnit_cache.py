#!/usr/bin/env python3
"""
Aktualizace cache Gity (gita_cache.db).

Výchozí režim (rychlý): přepočítá jen poslední 3 měsíce – aktuální neúplný
a dva předchozí celé. Starší uzavřené měsíce už v cache jsou a nemění se.
Když cache delší dobu neběžela, dopočítá i všechny měsíce od poslední
aktualizace, aby nevznikla díra.

Plná historie (pomalé): `python naplnit_cache.py --vse`
  – použij jen při prvním naplnění nebo když se změní výpočet v gita_cache.py
    (pak je potřeba přepočítat i staré měsíce).
Jiný počet měsíců: `python naplnit_cache.py --mesice 6`

Spuštění: dvojklik na naplnit_cache.bat (rychlá aktualizace),
nebo naplnit_cache_cela_historie.bat (plná historie). Musíš být na VPN.
"""

import argparse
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
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=10, read_timeout=300,
    )


def shift_month(month: str, delta: int) -> str:
    """Posune 'YYYY-MM' o delta měsíců (může být záporné)."""
    y, m = map(int, month.split("-"))
    idx = y * 12 + (m - 1) + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def months_to_sync(cache, conn, database: str, full: bool, months_back: int):
    """Vrátí (seznam měsíců, popis režimu)."""
    cached = gcache.cached_months(cache, database)
    if full or not cached:
        lo, hi = gcache.db_month_range(conn, database)
        if not lo:
            return [], "žádná data"
        why = "plná historie" if full else "cache je prázdná → plná historie"
        return gcache.months_range(lo, hi), why
    cur = gcache.current_month()
    start = shift_month(cur, -(months_back - 1))
    last = cached[-1]
    if last < start:          # cache dlouho neběžela → doplň i mezeru
        start = last
    return gcache.months_range(start, cur), f"posledních {months_back} měsíců"


def main():
    ap = argparse.ArgumentParser(description="Aktualizace cache Gity")
    ap.add_argument("--vse", action="store_true", help="přepočítat celou historii (pomalé)")
    ap.add_argument("--mesice", type=int, default=3,
                    help="kolik posledních měsíců přepočítat (včetně aktuálního), výchozí 3")
    args = ap.parse_args()
    if args.mesice < 1:
        ap.error("--mesice musí být alespoň 1")

    print("=" * 60)
    print("  AKTUALIZACE CACHE GITY" + ("  (CELÁ HISTORIE)" if args.vse else ""))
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
            continue

        try:
            months, why = months_to_sync(cache, conn, database, args.vse, args.mesice)
            if not months:
                print(f"[{database}] {why}.")
                continue
            print(f"[{database}] {why}: {months[0]} – {months[-1]} ({len(months)} měs.). Počítám...")
            for i, mo in enumerate(months, 1):
                r = gcache.sync_month(cache, conn, database, mo)
                print(f"   [{i:>2}/{len(months)}] {mo}: "
                      f"{r['users']:>4} uživatelů, {r['tools']:>2} nástrojů")
            print(f"[{database}] HOTOVO.")
        except Exception as e:  # noqa: BLE001
            print(f"[{database}] CHYBA (přeskakuji): {e}")
        finally:
            conn.close()

    cache.close()
    print("\n" + "=" * 60)
    print("  Hotovo. Cache je aktuální.")
    print("=" * 60)
    if sys.stdin and sys.stdin.isatty():
        input("\nEnter pro konec...")


if __name__ == "__main__":
    main()
