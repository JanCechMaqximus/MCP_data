#!/usr/bin/env python3
"""
Vypíše přesný blok, který se vkládá do konfigurace Claude Desktopu,
se správnou cestou pro TENTO počítač. Zkopíruj výstup do souboru
claude_desktop_config.json (cestu k němu skript taky vypíše).

Spuštění:  python vypis_config.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "gita_mcp_server.py")

config = {
    "mcpServers": {
        "gita": {
            # Přesná cesta k tomuto Pythonu — funguje bez ladění PATH.
            "command": sys.executable,
            "args": [SERVER],
        }
    }
}

print("=" * 70)
print("KONFIGURACE PRO CLAUDE DESKTOP")
print("=" * 70)
print("\n1) Vlož tento blok do souboru claude_desktop_config.json:\n")
print(json.dumps(config, indent=2, ensure_ascii=False))

cfg_dir = os.path.join(os.environ.get("APPDATA", ""), "Claude")
cfg_path = os.path.join(cfg_dir, "claude_desktop_config.json")
print("\n2) Soubor najdeš (nebo vytvoř) zde:")
print("   " + cfg_path)
print("\n   Pokud už v něm nějaké 'mcpServers' jsou, přidej do nich jen část \"gita\".")
print("\n3) Zavři a znovu otevři Claude Desktop. Server 'gita' se objeví mezi nástroji.")
print("=" * 70)

if sys.stdin and sys.stdin.isatty():
    input("\nStiskni Enter pro ukončení...")
