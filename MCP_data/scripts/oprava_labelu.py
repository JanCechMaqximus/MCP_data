#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Jednorázová oprava názvu nástroje v cache:
Gita 4 'Texty na soc. sítě' -> 'AiO Socials'.

Label je už opravený i v kódu (GITA4_TOOL_TABLES), tohle jen srovná
existující řádky v cache, ať se nemusí přepočítávat celá historie.

Spuštění:  python oprava_labelu.py   (nebo dvojklik, když máš .py svázané s Pythonem)
Po opravě lze soubor smazat.
"""
import os
import sqlite3

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "gita_cache.db")

def main():
    db = sqlite3.connect(DB)
    try:
        n = db.execute(
            "UPDATE monthly_tool SET tool='AiO Socials' "
            "WHERE database='gita4' AND tool='Texty na soc. sítě'"
        ).rowcount
        db.commit()
        print(f"Přejmenováno řádků: {n}")
        zbytek = db.execute(
            "SELECT COUNT(*) FROM monthly_tool "
            "WHERE database='gita4' AND tool='Texty na soc. sítě'"
        ).fetchone()[0]
        print(f"Zbývá starý název v Gitě 4: {zbytek}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
    try:
        input("\nHotovo. Enter pro konec...")
    except EOFError:
        pass
