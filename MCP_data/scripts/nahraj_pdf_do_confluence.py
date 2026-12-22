#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nahraje 12 PDF příruček jako přílohy ke stránkám v Confluence.
Spusť jako: python nahraj_pdf_do_confluence.py
Výsledky uloží do upload_results.json ve stejné složce.
"""
import requests
from requests.auth import HTTPBasicAuth
import os
import json
from pathlib import Path

# Načtení přihlašovacích údajů z .env
script_dir = Path(__file__).parent.resolve()
env_file = script_dir / ".env"

config = {}
with open(env_file, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            config[k.strip()] = v.strip()

EMAIL = config["ATLASSIAN_EMAIL"]
TOKEN = config["ATLASSIAN_API_TOKEN"]
PROXY = config.get("ATLASSIAN_PROXY", "")
BASE  = config.get("CONFLUENCE_BASE_URL", "https://vlm-confluence-online.atlassian.net")

auth    = HTTPBasicAuth(EMAIL, TOKEN)
proxies = {"http": PROXY, "https": PROXY} if PROXY else {}

print(f"Email: {EMAIL}")
print(f"Proxy: {PROXY or '(žádný)'}")
print(f"Confluence: {BASE}")
print()

# Mapování: (page_id, soubor_pdf, název_stránky)
PAGES = [
    (2132410378, "_GITA4_PREKLADAC_PDF.pdf",  "GITA – Překladač"),
    (2132148232, "GITA4_AUDIO_PDF.pdf",        "GITA – Audio do textu"),
    (2131918877, "GITA4_FOTOBANKY_PDF.pdf",    "GITA – Fotobanky"),
    (2132705286, "GITA4_KONTEXT_PDF.pdf",       "GITA – Kontext & doplnění"),
    (2132672523, "GITA4_KVIZY_PDF.pdf",         "GITA – Kvízy"),
    (2131099669, "GITA4_MONITORING_PDF.pdf",    "GITA – Monitoring"),
    (2132541449, "GITA4_PAYWALL_PDF.pdf",       "GITA – Shrnutí před paywall"),
    (2131623945, "GITA4_PEREX_PDF.pdf",         "GITA – Perex"),
    (2132082714, "GITA4_SOCKY_PDF.pdf",         "GITA – AiO sociální sítě"),
    (2131263504, "GITA4_SUMMARY_PDF.pdf",       "GITA – Shrnutí článku"),
    (2132082736, "GITA4_TITULKY_2_PDF.pdf",     "GITA – Titulky 2.0"),
    (2132934659, "GITA4_TITULKY_PDF.pdf",       "GITA – Generování titulků"),
]

results = []

for page_id, pdf_file, page_name in PAGES:
    pdf_path = script_dir / pdf_file
    if not pdf_path.exists():
        print(f"[CHYBI] {pdf_file}")
        results.append({"page_id": page_id, "name": page_name, "file": pdf_file,
                         "status": "chybi", "url": None})
        continue

    print(f"Nahrávám {pdf_file} → {page_name} ...", end=" ", flush=True)
    url     = f"{BASE}/wiki/rest/api/content/{page_id}/child/attachment"
    headers = {"X-Atlassian-Token": "no-check"}

    try:
        with open(pdf_path, "rb") as fh:
            resp = requests.post(url, auth=auth, headers=headers,
                                  files={"file": (pdf_file, fh, "application/pdf")},
                                  proxies=proxies, timeout=90)

        if resp.status_code in (200, 201):
            rl = resp.json().get("results", [])
            if rl:
                att = rl[0]
                dl  = f"{BASE}/wiki{att['_links']['download']}"
                print(f"OK  → {dl}")
                results.append({"page_id": page_id, "name": page_name,
                                  "file": pdf_file, "status": "ok",
                                  "url": dl, "att_id": att["id"]})
            else:
                print("OK (bez odkazu)")
                results.append({"page_id": page_id, "name": page_name,
                                  "file": pdf_file, "status": "ok", "url": None})
        else:
            print(f"CHYBA {resp.status_code}: {resp.text[:200]}")
            results.append({"page_id": page_id, "name": page_name,
                              "file": pdf_file,
                              "status": f"error_{resp.status_code}", "url": None})

    except Exception as exc:
        print(f"VÝJIMKA: {exc}")
        results.append({"page_id": page_id, "name": page_name,
                          "file": pdf_file, "status": "vyjimka", "url": str(exc)})

out = script_dir / "upload_results.json"
with open(out, "w", encoding="utf-8") as fh:
    json.dump(results, fh, ensure_ascii=False, indent=2)

print()
print("=== SOUHRN ===")
ok  = sum(1 for r in results if r["status"] == "ok")
err = len(results) - ok
print(f"Úspěch: {ok}/12   Chyby: {err}/12")
print(f"Výsledky uloženy → {out}")
input("\nStiskni Enter pro ukončení…")
