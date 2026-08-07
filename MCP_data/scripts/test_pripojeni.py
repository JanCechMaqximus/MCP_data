#!/usr/bin/env python3
"""
Rychlý test připojení k databázím Gita 3 a Gita 4.

Nepotřebuje MCP ani Claude. Jen ověří, že údaje v .env fungují a že se dá číst.
Spuštění:  python test_pripojeni.py
"""

import os
import sys

try:
    import pymysql
    from dotenv import load_dotenv
except ImportError:
    print("Chybí knihovny. Spusť nejdřív:  pip install -r requirements.txt")
    sys.exit(1)

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

DBS = {
    "Gita 3": "GITA3",
    "Gita 4": "GITA4",
}


def test(name: str, prefix: str) -> bool:
    host = os.getenv(f"{prefix}_HOST", "")
    port = int(os.getenv(f"{prefix}_PORT", "3306"))
    user = os.getenv(f"{prefix}_USER", "")
    password = os.getenv(f"{prefix}_PASSWORD", "")
    database = os.getenv(f"{prefix}_DATABASE", "")

    print(f"\n=== {name} ({database} @ {host}) ===")
    if not password:
        print("  ⚠️  Není vyplněné heslo v .env — přeskakuji.")
        return False

    try:
        conn = pymysql.connect(
            host=host, port=port, user=user, password=password,
            database=database, connect_timeout=10, charset="utf8mb4",
        )
    except Exception as e:  # noqa: BLE001
        print(f"  ❌ Připojení selhalo: {e}")
        return False

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM request")
            pocet = cur.fetchone()[0]
        print(f"  ✅ Připojeno. Tabulka 'request' má {pocet:,} záznamů.".replace(",", " "))
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠️  Připojeno, ale dotaz selhal: {e}")
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    print("Test připojení k databázím Gity...")
    vysledky = [test(name, prefix) for name, prefix in DBS.items()]
    ok = sum(vysledky)
    print(f"\nHotovo: {ok} z {len(DBS)} databází v pořádku.")
    if sys.stdin and sys.stdin.isatty():
        input("\nStiskni Enter pro ukončení...")
