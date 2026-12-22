#!/usr/bin/env python3
"""Upload PDFs as attachments to Confluence pages."""
import requests
from requests.auth import HTTPBasicAuth
import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Load credentials from .env
script_dir = Path(__file__).parent
load_dotenv(script_dir / ".env")

EMAIL = os.environ["ATLASSIAN_EMAIL"]
TOKEN = os.environ["ATLASSIAN_API_TOKEN"]
PROXY = os.environ.get("ATLASSIAN_PROXY", "")
BASE = os.environ.get("CONFLUENCE_BASE_URL", "https://vlm-confluence-online.atlassian.net")

auth = HTTPBasicAuth(EMAIL, TOKEN)
proxies = {"http": PROXY, "https": PROXY} if PROXY else {}

print(f"Using email: {EMAIL}")
print(f"Using proxy: {PROXY}")
print(f"Base URL: {BASE}")

# PDF directory - look for uploads in common locations
PDF_CANDIDATES = [
    Path(r"C:\Users\jj200\Downloads"),
    Path(r"C:\Users\jj200\Desktop"),
    Path.home() / "Downloads",
    Path.home() / "Desktop",
]

# Page ID -> PDF filename mapping
pages = [
    (2132410378, "_GITA4_PREKLADAC_PDF.pdf", "GITA – Překladač"),
    (2132148232, "GITA4_AUDIO_PDF.pdf", "GITA – Audio do textu"),
    (2131918877, "GITA4_FOTOBANKY_PDF.pdf", "GITA – Fotobanky"),
    (2132705286, "GITA4_KONTEXT_PDF.pdf", "GITA – Kontext & doplnění"),
    (2132672523, "GITA4_KVIZY_PDF.pdf", "GITA – Kvízy"),
    (2131099669, "GITA4_MONITORING_PDF.pdf", "GITA – Monitoring"),
    (2132541449, "GITA4_PAYWALL_PDF.pdf", "GITA – Shrnutí před paywall"),
    (2131623945, "GITA4_PEREX_PDF.pdf", "GITA – Perex"),
    (2132082714, "GITA4_SOCKY_PDF.pdf", "GITA – AiO sociální sítě"),
    (2131263504, "GITA4_SUMMARY_PDF.pdf", "GITA – Shrnutí článku"),
    (2132082736, "GITA4_TITULKY_2_PDF.pdf", "GITA – Titulky 2.0"),
    (2132934659, "GITA4_TITULKY_PDF.pdf", "GITA – Generování titulků"),
]

def find_pdf(filename):
    for folder in PDF_CANDIDATES:
        p = folder / filename
        if p.exists():
            return p
    return None

results = []

for page_id, pdf_file, page_name in pages:
    pdf_path = find_pdf(pdf_file)
    if not pdf_path:
        print(f"❌ MISSING: {pdf_file} (not found in Downloads/Desktop)")
        results.append({"page_id": page_id, "name": page_name, "file": pdf_file, "status": "missing", "url": None})
        continue

    print(f"Uploading {pdf_file} -> page {page_id} ({page_name})...")
    
    url = f"{BASE}/wiki/rest/api/content/{page_id}/child/attachment"
    headers = {"X-Atlassian-Token": "no-check"}
    
    try:
        with open(pdf_path, "rb") as f:
            files = {"file": (pdf_file, f, "application/pdf")}
            r = requests.post(url, auth=auth, headers=headers, files=files, proxies=proxies, timeout=60)
        
        if r.status_code in (200, 201):
            data = r.json()
            results_list = data.get("results", [])
            if results_list:
                att = results_list[0]
                download_url = f"{BASE}/wiki{att['_links']['download']}"
                print(f"  ✅ OK: {download_url}")
                results.append({"page_id": page_id, "name": page_name, "file": pdf_file, "status": "ok", "url": download_url, "att_id": att["id"]})
            else:
                print(f"  ✅ Uploaded (no download link in response)")
                results.append({"page_id": page_id, "name": page_name, "file": pdf_file, "status": "ok", "url": None})
        else:
            print(f"  ❌ HTTP {r.status_code}: {r.text[:300]}")
            results.append({"page_id": page_id, "name": page_name, "file": pdf_file, "status": f"error_{r.status_code}", "url": None})
    except Exception as e:
        print(f"  ❌ Exception: {e}")
        results.append({"page_id": page_id, "name": page_name, "file": pdf_file, "status": "exception", "url": str(e)})

# Save results
out_file = script_dir / "upload_results.json"
with open(out_file, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"\n=== SUMMARY saved to {out_file} ===")
for r in results:
    status = "✅" if r["status"] == "ok" else "❌"
    print(f"{status} {r['name']}: {r['status']} {r.get('url','')}")
