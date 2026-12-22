#!/usr/bin/env python3
"""
Atlassian nástroje pro MCP server (Jira + Confluence).

Přidává do stávajícího gita MCP serveru nástroje, kterými AI (přes MCP klienta)
sáhne na Jiru a Confluence — a to i na DVĚ RŮZNÉ Atlassian instance najednou
(např. Jira na jednom webu a Confluence na druhém). To řeší problém, že oficiální
OAuth přihlášení tě nutí vybrat jen jeden prostor.

Autentizace: jeden Atlassian API token (vytvoříš na https://id.atlassian.com/manage-profile/security/api-tokens)
+ tvůj e-mail. Token je vázaný na účet, ne na web, takže funguje proti oběma webům.
Posílá se jako HTTP Basic auth (email:token). Údaje se berou z .env, nikdy z kódu.

Na rozdíl od databázové části je tenhle modul ZÁMĚRNĚ pro ČTENÍ I ZÁPIS
(vytváření a úprava issue/stránek, komentáře, změna stavu).

Registrace: v hlavním serveru zavolej `import atlassian_mcp; atlassian_mcp.register(mcp)`.
"""

import json
import os
import re
from enum import Enum
from typing import Any, Dict, List, Optional

import requests
from pydantic import BaseModel, ConfigDict, Field
from requests.auth import HTTPBasicAuth


# --- Konfigurace -----------------------------------------------------------

def _cfg() -> Dict[str, str]:
    """Načte Atlassian konfiguraci z prostředí (.env)."""
    return {
        "email": os.getenv("ATLASSIAN_EMAIL", ""),
        "token": os.getenv("ATLASSIAN_API_TOKEN", ""),
        # Bez lomítka na konci.
        "jira_base": os.getenv("JIRA_BASE_URL", "").rstrip("/"),
        "confluence_base": os.getenv("CONFLUENCE_BASE_URL", "").rstrip("/"),
    }


def _auth() -> HTTPBasicAuth:
    c = _cfg()
    if not c["email"] or not c["token"]:
        raise ValueError(
            "Atlassian není nakonfigurován. Doplň v .env hodnoty ATLASSIAN_EMAIL "
            "a ATLASSIAN_API_TOKEN (token vytvoříš na id.atlassian.com)."
        )
    return HTTPBasicAuth(c["email"], c["token"])


def _norm_base(url: str) -> str:
    """Doplní https:// a odstraní koncové lomítko."""
    url = url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _base(service: str, override: Optional[str] = None) -> str:
    """Vrátí base URL služby. Když je zadaný override (celé URL nebo jen hostname),
    použije se místo výchozí hodnoty z .env — díky tomu jeden token obslouží víc webů."""
    if override:
        return _norm_base(override)
    c = _cfg()
    key = "jira_base" if service == "jira" else "confluence_base"
    if not c[key]:
        var = "JIRA_BASE_URL" if service == "jira" else "CONFLUENCE_BASE_URL"
        raise ValueError(f"Chybí {var} v .env (např. https://firma.atlassian.net).")
    return c[key]


_TIMEOUT = (10, 60)  # (connect, read)


def _proxies() -> Optional[Dict[str, str]]:
    """Vrátí proxy nastavení pro requests, pokud je v .env explicitně zadané.

    Když je vyplněná ATLASSIAN_HTTPS_PROXY (a/nebo ATLASSIAN_HTTP_PROXY), použije se.
    Jinak vrací None a requests si standardně přečte proxy z prostředí/registru Windows.
    """
    https = os.getenv("ATLASSIAN_HTTPS_PROXY") or os.getenv("ATLASSIAN_PROXY")
    http = os.getenv("ATLASSIAN_HTTP_PROXY") or os.getenv("ATLASSIAN_PROXY")
    if https or http:
        proxies = {}
        if http:
            proxies["http"] = http
        if https:
            proxies["https"] = https
        return proxies
    return None


def _request(method: str, url: str, **kwargs) -> Any:
    """Zavolá Atlassian REST API a vrátí JSON (nebo vyhodí srozumitelnou chybu)."""
    headers = {"Accept": "application/json"}
    if "json" in kwargs:
        headers["Content-Type"] = "application/json"
    headers.update(kwargs.pop("headers", {}))
    if os.getenv("ATLASSIAN_INSECURE_TLS", "").lower() in ("1", "true", "yes"):
        kwargs.setdefault("verify", False)
    proxies = _proxies()

    def _do(use_proxy: bool):
        kw = dict(kwargs)
        # use_proxy=False => vynutit přímé spojení (ignorovat i proxy z prostředí)
        kw["proxies"] = proxies if (use_proxy and proxies) else {"http": None, "https": None}
        return requests.request(
            method, url, auth=_auth(), headers=headers, timeout=_TIMEOUT, **kw
        )

    # Nejdřív zkus napřímo (funguje doma/bez firemní sítě). Když spojení selže
    # a máme nakonfigurovanou proxy, zkus to ještě přes ni (firma/VPN).
    try:
        resp = _do(use_proxy=False)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        if not proxies:
            raise
        resp = _do(use_proxy=True)
    if resp.status_code >= 400:
        # Zkus vytáhnout smysluplnou hlášku z těla odpovědi.
        detail = resp.text
        try:
            body = resp.json()
            if isinstance(body, dict):
                msgs = body.get("errorMessages") or []
                errs = body.get("errors") or {}
                parts = list(msgs) + [f"{k}: {v}" for k, v in errs.items()]
                if parts:
                    detail = "; ".join(parts)
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"HTTP {resp.status_code}: {detail[:500]}")
    if resp.status_code == 204 or not resp.content:
        return {}
    return resp.json()


def _err(e: Exception) -> str:
    if isinstance(e, ValueError):
        return f"Chyba konfigurace: {e}"
    if isinstance(e, requests.exceptions.SSLError):
        return ("Chyba TLS/SSL při spojení s Atlassianem (nejspíš firemní proxy s "
                f"vlastním certifikátem). Detail: {e}. "
                "Zkus v .env nastavit ATLASSIAN_INSECURE_TLS=1 nebo cestu k CA.")
    if isinstance(e, requests.exceptions.ProxyError):
        return f"Chyba proxy při spojení s Atlassianem. Detail: {e}"
    if isinstance(e, requests.exceptions.ConnectionError):
        return ("Nepodařilo se připojit k Atlassianu (síť/proxy). "
                f"Detail: {e}")
    if isinstance(e, requests.exceptions.Timeout):
        return "Vypršel časový limit spojení s Atlassianem."
    return f"Chyba: {type(e).__name__}: {e}"


# --- Převody formátů -------------------------------------------------------

_INLINE_RE = re.compile(
    r"(\[[^\]]+\]\([^)]+\)|\*\*.+?\*\*|`[^`]+`|https?://\S+)"
)
_MD_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)$")


def _link_node(text: str, href: str) -> Dict[str, Any]:
    return {"type": "text", "text": text,
            "marks": [{"type": "link", "attrs": {"href": href}}]}


def _inline_to_adf(text: str) -> List[Dict[str, Any]]:
    """Řádek textu -> seznam ADF text uzlů.

    Umí **tučně**, `kód`, [popisek](url) a holé https:// odkazy.
    """
    nodes: List[Dict[str, Any]] = []
    for part in _INLINE_RE.split(text):
        if not part:
            continue

        m = _MD_LINK_RE.match(part)
        if m:
            nodes.append(_link_node(m.group(1), m.group(2)))
            continue

        if part.startswith(("http://", "https://")):
            # Koncovou interpunkci nechat mimo odkaz.
            url = part.rstrip(".,;:!?")
            trailing = part[len(url):]
            nodes.append(_link_node(url, url))
            if trailing:
                nodes.append({"type": "text", "text": trailing})
            continue

        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            nodes.append({"type": "text", "text": part[2:-2],
                          "marks": [{"type": "strong"}]})
            continue

        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            nodes.append({"type": "text", "text": part[1:-1],
                          "marks": [{"type": "code"}]})
            continue

        nodes.append({"type": "text", "text": part})
    return nodes


def _text_to_adf(text: str) -> Dict[str, Any]:
    """Text s lehkým markdownem -> ADF dokument (Jira v3 chce popis/komentář v ADF).

    Podporuje:
      - '# ', '## ', '### ' na začátku řádku -> nadpis
      - '- ' nebo '* ' -> odrážkový seznam
      - '1. ' -> číslovaný seznam
      - **tučně** a `kód` uvnitř řádku
      - prázdný řádek ukončuje seznam / odděluje bloky
    """
    content: List[Dict[str, Any]] = []
    list_buffer: List[str] = []
    list_type: Optional[str] = None

    def flush_list() -> None:
        nonlocal list_buffer, list_type
        if not list_buffer or not list_type:
            list_buffer = []
            list_type = None
            return
        items = [{
            "type": "listItem",
            "content": [{"type": "paragraph", "content": _inline_to_adf(it)}],
        } for it in list_buffer]
        content.append({"type": list_type, "content": items})
        list_buffer = []
        list_type = None

    for raw in (text or "").split("\n"):
        stripped = raw.strip()

        if not stripped:
            flush_list()
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush_list()
            content.append({
                "type": "heading",
                "attrs": {"level": len(m.group(1))},
                "content": _inline_to_adf(m.group(2)),
            })
            continue

        m = re.match(r"^[-*]\s+(.*)$", stripped)
        if m:
            if list_type and list_type != "bulletList":
                flush_list()
            list_type = "bulletList"
            list_buffer.append(m.group(1))
            continue

        m = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if m:
            if list_type and list_type != "orderedList":
                flush_list()
            list_type = "orderedList"
            list_buffer.append(m.group(1))
            continue

        flush_list()
        content.append({"type": "paragraph", "content": _inline_to_adf(stripped)})

    flush_list()
    if not content:
        content = [{"type": "paragraph"}]
    return {"type": "doc", "version": 1, "content": content}


def _adf_to_text(node: Any) -> str:
    """ADF -> čitelný prostý text (na výpis do markdownu)."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_adf_to_text(n) for n in node)
    t = node.get("type")
    if t == "text":
        return node.get("text", "")
    if t == "hardBreak":
        return "\n"
    inner = _adf_to_text(node.get("content", []))
    if t in ("paragraph", "heading"):
        return inner + "\n"
    if t == "listItem":
        return "- " + inner
    return inner


_TAG_RE = re.compile(r"<[^>]+>")


def _html_to_text(html: str) -> str:
    """Confluence 'storage' (XHTML) -> zhruba čitelný text (na výpis)."""
    if not html:
        return ""
    txt = re.sub(r"(?i)<br\s*/?>", "\n", html)
    txt = re.sub(r"(?i)</p>", "\n", txt)
    txt = re.sub(r"(?i)</h[1-6]>", "\n", txt)
    txt = _TAG_RE.sub("", txt)
    txt = (txt.replace("&nbsp;", " ").replace("&amp;", "&")
              .replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"'))
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def _rows_to_markdown(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "_(nic nenalezeno)_"
    headers = list(rows[0].keys())
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for r in rows:
        cells = []
        for h in headers:
            v = r.get(h)
            cells.append("" if v is None else str(v).replace("\n", " ").replace("|", "\\|"))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# --- Vstupní modely --------------------------------------------------------

class ResponseFormat(str, Enum):
    MARKDOWN = "markdown"
    JSON = "json"


class JiraSearchInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    jql: str = Field(..., description="JQL dotaz, např. 'project = GITA AND status = Hotovo ORDER BY updated DESC'.", min_length=1)
    max_results: int = Field(default=25, description="Max. počet výsledků (1–100).", ge=1, le=100)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN)


class JiraGetInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    issue_key: str = Field(..., description="Klíč issue, např. 'UXUI-385'.", min_length=1)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN)


class JiraCreateMetaInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web.")
    project_key: str = Field(..., description="Klíč projektu, např. 'GITA'.", min_length=1)
    issue_type: str = Field(default="Úkol", description="Typ issue, např. 'Úkol', 'Task', 'Bug'.")


class JiraCreateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    project_key: str = Field(..., description="Klíč projektu, např. 'GITA' nebo 'UXUI'.", min_length=1)
    issue_type: str = Field(default="Task", description="Typ issue podle názvu, např. 'Task', 'Úkol', 'Bug', 'Sub-task'.")
    summary: str = Field(..., description="Název (shrnutí) issue.", min_length=1)
    description: Optional[str] = Field(default=None, description="Popis issue (prostý text; víc odstavců odděl novým řádkem).")
    extra_fields_json: Optional[str] = Field(default=None, description="Volitelně další pole jako JSON objekt, např. {\"labels\": [\"AI\"], \"priority\": {\"name\": \"Medium\"}, \"customfield_10071\": {\"value\": \"AI - produktová práce\"}}.")


class JiraUpdateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    issue_key: str = Field(..., description="Klíč issue, např. 'GITA-97'.", min_length=1)
    summary: Optional[str] = Field(default=None, description="Nový název (nepovinné).")
    description: Optional[str] = Field(default=None, description="Nový popis, prostý text (nepovinné).")
    fields_json: Optional[str] = Field(default=None, description="Volitelně další pole k úpravě jako JSON objekt, např. {\"labels\": [\"AI\", \"Aqua\"]}.")


class JiraCommentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    issue_key: str = Field(..., description="Klíč issue.", min_length=1)
    body: str = Field(..., description="Text komentáře (prostý text).", min_length=1)


class JiraTransitionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    issue_key: str = Field(..., description="Klíč issue.", min_length=1)
    to_status: str = Field(..., description="Cílový stav podle názvu, např. 'Hotovo', 'In Progress'. Když nesedí, nástroj vypíše dostupné přechody.", min_length=1)


class JiraLinkInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web.")
    inward_issue: str = Field(..., description="Klíč issue A, např. 'GITA-628'.", min_length=1)
    outward_issue: str = Field(..., description="Klíč issue B, např. 'GITA-625'.", min_length=1)
    link_type: str = Field(default="Relates", description="Typ odkazu: 'Relates', 'Blocks', 'Clones', 'Duplicate'. Výchozí 'Relates'.")


class ConfluenceSearchInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    cql: str = Field(..., description="CQL dotaz, např. 'text ~ \"Titulky\" AND type = page'.", min_length=1)
    limit: int = Field(default=25, description="Max. počet výsledků (1–100).", ge=1, le=100)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN)


class ConfluenceGetInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    page_id: str = Field(..., description="ID stránky (číslo z URL, např. 1318780929).", min_length=1)
    response_format: ResponseFormat = Field(default=ResponseFormat.MARKDOWN)


class ConfluenceCreateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    space_key: str = Field(..., description="Klíč prostoru, např. 'VLMNMH'.", min_length=1)
    title: str = Field(..., description="Název stránky.", min_length=1)
    body_html: str = Field(..., description="Obsah ve formátu Confluence 'storage' (XHTML), např. '<p>Ahoj</p>'.", min_length=1)
    parent_id: Optional[str] = Field(default=None, description="ID nadřazené stránky (nepovinné).")


class ConfluenceUpdateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname), když dotaz nemá jít na výchozí web z .env. Např. 'newsandmedia.atlassian.net'.")
    page_id: str = Field(..., description="ID stránky, kterou upravuješ.", min_length=1)
    title: Optional[str] = Field(default=None, description="Nový název (nepovinné; když prázdné, zůstane původní).")
    body_html: str = Field(..., description="Nový obsah ve formátu 'storage' (XHTML).", min_length=1)


class ConfluenceReplaceInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=False, extra="forbid")
    base_url: Optional[str] = Field(default=None, description="Volitelně jiný Atlassian web (celé URL nebo jen hostname).")
    page_id: str = Field(..., description="ID stránky.", min_length=1)
    find: str = Field(..., description="Přesný text, který se má najít (ve 'storage' XHTML podobě; české znaky bývají jako entity, např. v&yacute;pisu).", min_length=1)
    replace: str = Field(..., description="Text, kterým se nahradí (taky ve 'storage' podobě).")
    expected_count: Optional[int] = Field(default=None, description="Kolik výskytů se očekává. Když skutečný počet nesedí, nic se nezmění (pojistka proti přepsání víc míst).")


# --- Registrace nástrojů ---------------------------------------------------

def register(mcp) -> None:
    """Zaregistruje Atlassian nástroje do předaného FastMCP serveru."""

    @mcp.tool(
        name="atlassian_diag",
        annotations={"title": "Atlassian: diagnostika spojení", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def atlassian_diag() -> str:
        """Diagnostika: ověří konfiguraci a zkusí se spojit s Jirou i Confluence.
        Vypíše přesnou chybu a zjištěné proxy nastavení (na ladění připojení).

        Returns:
            str: Přehled konfigurace, proxy a výsledek testovacích spojení.
        """
        import urllib.request as _u
        c = _cfg()
        lines = ["# Atlassian diagnostika", ""]
        lines.append(f"- ATLASSIAN_EMAIL vyplněn: {'ano' if c['email'] else 'NE'}")
        lines.append(f"- ATLASSIAN_API_TOKEN vyplněn: {'ano' if c['token'] else 'NE'}")
        lines.append(f"- JIRA_BASE_URL: {c['jira_base'] or '(prázdné)'}")
        lines.append(f"- CONFLUENCE_BASE_URL: {c['confluence_base'] or '(prázdné)'}")
        lines.append("")
        # Proxy z prostředí / registru Windows, jak je vidí Python
        try:
            sys_proxies = _u.getproxies()
        except Exception as e:  # noqa: BLE001
            sys_proxies = {"chyba": str(e)}
        lines.append(f"- Proxy dle systému (getproxies): {sys_proxies or '(žádné)'}")
        lines.append(f"- HTTPS_PROXY (env): {os.getenv('HTTPS_PROXY') or '(nenastaveno)'}")
        lines.append(f"- ATLASSIAN_*_PROXY (env): {os.getenv('ATLASSIAN_HTTPS_PROXY') or os.getenv('ATLASSIAN_PROXY') or '(nenastaveno)'}")
        lines.append(f"- Explicitní proxy pro requests: {_proxies() or '(žádná – requests si řeší sám)'}")
        lines.append("")
        lines.append("## Testovací spojení")
        for name, base, path in (
            ("Jira", c["jira_base"], "/rest/api/3/myself"),
            ("Confluence", c["confluence_base"], "/wiki/rest/api/space?limit=1"),
        ):
            if not base:
                lines.append(f"- **{name}**: base URL není v .env")
                continue
            try:
                data = _request("GET", base + path)
                who = data.get("displayName") or data.get("emailAddress") or "OK"
                lines.append(f"- **{name}**: ✅ spojení OK ({who})")
            except Exception as e:  # noqa: BLE001
                lines.append(f"- **{name}**: ❌ {type(e).__name__}: {str(e)[:400]}")
        return "\n".join(lines)

    # ---------- JIRA (čtení) ----------

    @mcp.tool(
        name="jira_search",
        annotations={"title": "Jira: vyhledat issue (JQL)", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def jira_search(params: JiraSearchInput) -> str:
        """Vyhledá issue v Jiře pomocí JQL a vrátí přehled (klíč, název, stav, řešitel).

        Args:
            params (JiraSearchInput): jql, max_results, response_format

        Returns:
            str: Markdown tabulka nebo JSON s nalezenými issue.
        """
        try:
            url = f"{_base('jira')}/rest/api/3/search/jql"
            payload = {
                "jql": params.jql,
                "maxResults": params.max_results,
                "fields": ["summary", "status", "assignee", "issuetype", "updated"],
            }
            data = _request("POST", url, json=payload)
            issues = data.get("issues", [])
            rows = []
            for it in issues:
                f = it.get("fields", {})
                rows.append({
                    "klíč": it.get("key"),
                    "typ": (f.get("issuetype") or {}).get("name"),
                    "název": f.get("summary"),
                    "stav": (f.get("status") or {}).get("name"),
                    "řešitel": (f.get("assignee") or {}).get("displayName"),
                    "změněno": (f.get("updated") or "")[:10],
                })
            if params.response_format == ResponseFormat.JSON:
                return json.dumps(rows, indent=2, ensure_ascii=False)
            head = f"# Jira – nalezeno {len(rows)} issue\n\n"
            return head + _rows_to_markdown(rows)
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_get_issue",
        annotations={"title": "Jira: detail issue", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def jira_get_issue(params: JiraGetInput) -> str:
        """Vrátí detail jednoho issue včetně popisu a posledních komentářů.

        Args:
            params (JiraGetInput): issue_key, response_format

        Returns:
            str: Markdown/JSON s detailem issue.
        """
        try:
            url = f"{_base('jira')}/rest/api/3/issue/{params.issue_key}"
            data = _request("GET", url, params={
                "fields": "summary,status,issuetype,assignee,reporter,priority,labels,description,created,updated,comment,customfield_10020,customfield_10016",
            })
            f = data.get("fields", {})
            desc = _adf_to_text(f.get("description")).strip()
            comments = ((f.get("comment") or {}).get("comments") or [])[-5:]
            if params.response_format == ResponseFormat.JSON:
                return json.dumps(data, indent=2, ensure_ascii=False, default=str)
            base = _base("jira", params.base_url)
            lines = [
                f"# {data.get('key')} – {f.get('summary')}",
                "",
                f"- **Stav:** {(f.get('status') or {}).get('name')}",
                f"- **Typ:** {(f.get('issuetype') or {}).get('name')}",
                f"- **Řešitel:** {(f.get('assignee') or {}).get('displayName')}",
                f"- **Zadavatel:** {(f.get('reporter') or {}).get('displayName')}",
                f"- **Priorita:** {(f.get('priority') or {}).get('name')}",
                f"- **Štítky:** {', '.join(f.get('labels') or []) or '—'}",
                f"- **Story points:** {f.get('customfield_10016') or '—'}",
                f"- **Sprint:** {', '.join(s.get('name','?') for s in (f.get('customfield_10020') or [])) or '—'}",
                f"- **Odkaz:** {base}/browse/{data.get('key')}",
                "",
                "## Popis",
                desc or "_(bez popisu)_",
            ]
            if comments:
                lines += ["", "## Poslední komentáře"]
                for c in comments:
                    who = (c.get("author") or {}).get("displayName", "?")
                    when = (c.get("created") or "")[:10]
                    body = _adf_to_text(c.get("body")).strip()
                    lines.append(f"- **{who}** ({when}): {body}")
            return "\n".join(lines)
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_get_create_meta",
        annotations={"title": "Jira: zjistit povinná pole pro vytvoření issue", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def jira_get_create_meta(params: JiraCreateMetaInput) -> str:
        """Zjistí, jaká pole jsou povinná při vytváření issue v daném projektu a typu.
        Vrátí seznam polí včetně jejich ID, názvu, povinnosti a dostupných hodnot
        (pro select/radio pole jako je Controlling Category).

        Použij tento nástroj PŘED jira_create_issue, pokud nevíš jaká customfield_*
        pole projekt vyžaduje a jaké hodnoty přijímají.

        Args:
            params (JiraCreateMetaInput): project_key, issue_type

        Returns:
            str: Seznam polí s jejich ID, názvy, povinností a dostupnými hodnotami.
        """
        try:
            base = _base("jira", params.base_url)
            # Nejdřív zjistíme ID issue typu
            meta_url = f"{base}/rest/api/3/issue/createmeta"
            meta = _request("GET", meta_url, params={
                "projectKeys": params.project_key,
                "expand": "projects.issuetypes.fields",
            })
            projects = meta.get("projects", [])
            if not projects:
                return f"Projekt '{params.project_key}' nenalezen nebo nemáš přístup."

            project = projects[0]
            issue_types = project.get("issuetypes", [])
            matched_type = next(
                (it for it in issue_types
                 if it.get("name", "").lower() == params.issue_type.lower()),
                None
            )
            if not matched_type:
                available = ", ".join(it.get("name") for it in issue_types)
                return f"Typ issue '{params.issue_type}' nenalezen. Dostupné typy: {available}"

            fields = matched_type.get("fields", {})
            lines = [
                f"# Pole pro vytvoření issue: {params.project_key} / {matched_type.get('name')}",
                "",
                "Povinná pole (required: ✅) musíš vždy vyplnit přes extra_fields_json.",
                "",
            ]

            for field_id, field_info in fields.items():
                name = field_info.get("name", field_id)
                required = "✅ POVINNÉ" if field_info.get("required") else "nepovinné"
                schema = field_info.get("schema", {})
                field_type = schema.get("type", "?")
                custom = schema.get("custom", "")

                # Dostupné hodnoty pro select/option pole
                allowed = field_info.get("allowedValues", [])
                values_str = ""
                if allowed:
                    vals = []
                    for v in allowed[:20]:  # max 20 hodnot
                        val_name = v.get("value") or v.get("name") or v.get("id", "?")
                        vals.append(f'"{val_name}"')
                    values_str = f" → hodnoty: {', '.join(vals)}"
                    if len(allowed) > 20:
                        values_str += f" ... (+{len(allowed)-20} dalších)"

                lines.append(f"- **{name}** (`{field_id}`) [{required}] typ: {field_type}{' ('+custom+')' if custom else ''}{values_str}")

            lines += [
                "",
                "## Jak použít v jira_create_issue",
                "",
                "Povinná customfield pole přidej do extra_fields_json, např.:",
                '`{"assignee": {"accountId": "..."}, "customfield_10071": {"value": "AI - produktová práce"}, "labels": ["AI-produkt"], "priority": {"name": "Medium"}}`',
            ]
            return "\n".join(lines)
        except Exception as e:  # noqa: BLE001
            return _err(e)

    # ---------- JIRA (zápis) ----------

    @mcp.tool(
        name="jira_create_issue",
        annotations={"title": "Jira: vytvořit issue", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def jira_create_issue(params: JiraCreateInput) -> str:
        """Vytvoří nové issue v Jiře.

        Před použitím doporučuji zavolat jira_get_create_meta, abys věděl jaká
        povinná pole projekt vyžaduje (např. Controlling Category = customfield_10071).

        Pro projekt GITA je vždy nutné vyplnit v extra_fields_json:
          - assignee: {"accountId": "<id>"}
          - customfield_10071: {"value": "<hodnota Controlling Category>"}
            Např. "AI - produktová práce", "AI-vývoj" apod. — zjisti přes jira_get_create_meta.

        Args:
            params (JiraCreateInput): project_key, issue_type, summary, description, extra_fields_json

        Returns:
            str: Klíč a odkaz na vytvořené issue, nebo chyba.
        """
        try:
            fields: Dict[str, Any] = {
                "project": {"key": params.project_key},
                "issuetype": {"name": params.issue_type},
                "summary": params.summary,
            }
            if params.description:
                fields["description"] = _text_to_adf(params.description)
            if params.extra_fields_json:
                try:
                    fields.update(json.loads(params.extra_fields_json))
                except json.JSONDecodeError as je:
                    return f"Chyba: extra_fields_json není platný JSON ({je})."
            url = f"{_base('jira', params.base_url)}/rest/api/3/issue"
            data = _request("POST", url, json={"fields": fields})
            key = data.get("key")
            return f"✅ Vytvořeno issue **{key}**: {_base('jira', params.base_url)}/browse/{key}"
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_update_issue",
        annotations={"title": "Jira: upravit issue", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def jira_update_issue(params: JiraUpdateInput) -> str:
        """Upraví pole existujícího issue (název, popis, případně další pole).

        Args:
            params (JiraUpdateInput): issue_key, summary, description, fields_json

        Returns:
            str: Potvrzení nebo chyba.
        """
        try:
            fields: Dict[str, Any] = {}
            if params.summary is not None:
                fields["summary"] = params.summary
            if params.description is not None:
                fields["description"] = _text_to_adf(params.description)
            if params.fields_json:
                try:
                    fields.update(json.loads(params.fields_json))
                except json.JSONDecodeError as je:
                    return f"Chyba: fields_json není platný JSON ({je})."
            if not fields:
                return "Nezadal jsi žádnou změnu (summary, description ani fields_json)."
            url = f"{_base('jira', params.base_url)}/rest/api/3/issue/{params.issue_key}"
            _request("PUT", url, json={"fields": fields})
            return f"✅ Upraveno issue **{params.issue_key}** ({', '.join(fields.keys())})."
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_add_comment",
        annotations={"title": "Jira: přidat komentář", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def jira_add_comment(params: JiraCommentInput) -> str:
        """Přidá komentář k issue.

        Args:
            params (JiraCommentInput): issue_key, body

        Returns:
            str: Potvrzení nebo chyba.
        """
        try:
            url = f"{_base('jira', params.base_url)}/rest/api/3/issue/{params.issue_key}/comment"
            _request("POST", url, json={"body": _text_to_adf(params.body)})
            return f"✅ Komentář přidán k **{params.issue_key}**."
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_transition_issue",
        annotations={"title": "Jira: změnit stav", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def jira_transition_issue(params: JiraTransitionInput) -> str:
        """Posune issue do jiného stavu (podle názvu cílového stavu).

        Args:
            params (JiraTransitionInput): issue_key, to_status

        Returns:
            str: Potvrzení, nebo seznam dostupných přechodů, když název nesedí.
        """
        try:
            url = f"{_base('jira', params.base_url)}/rest/api/3/issue/{params.issue_key}/transitions"
            data = _request("GET", url)
            transitions = data.get("transitions", [])
            match = next(
                (t for t in transitions
                 if t.get("name", "").lower() == params.to_status.lower()
                 or (t.get("to") or {}).get("name", "").lower() == params.to_status.lower()),
                None,
            )
            if not match:
                available = ", ".join(t.get("name") for t in transitions) or "(žádné)"
                return (f"Stav '{params.to_status}' nejde nastavit. "
                        f"Dostupné přechody: {available}")
            _request("POST", url, json={"transition": {"id": match["id"]}})
            return f"✅ **{params.issue_key}** posunuto na '{match.get('name')}'."
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="jira_add_link",
        annotations={"title": "Jira: propojit issue", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def jira_add_link(params: JiraLinkInput) -> str:
        """Propojí dvě issue (issue link). Výchozí typ je 'Relates'.

        Args:
            params (JiraLinkInput): inward_issue, outward_issue, link_type

        Returns:
            str: Potvrzení nebo chyba.
        """
        try:
            url = f"{_base('jira', params.base_url)}/rest/api/3/issueLink"
            payload = {
                "type": {"name": params.link_type},
                "inwardIssue": {"key": params.inward_issue},
                "outwardIssue": {"key": params.outward_issue},
            }
            _request("POST", url, json=payload)
            return f"✅ Propojeno: **{params.inward_issue}** → {params.link_type} → **{params.outward_issue}**."
        except Exception as e:  # noqa: BLE001
            return _err(e)

    # ---------- CONFLUENCE (čtení) ----------

    @mcp.tool(
        name="confluence_search",
        annotations={"title": "Confluence: hledat (CQL)", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def confluence_search(params: ConfluenceSearchInput) -> str:
        """Vyhledá stránky v Confluence pomocí CQL.

        Args:
            params (ConfluenceSearchInput): cql, limit, response_format

        Returns:
            str: Markdown/JSON s nalezenými stránkami (název, ID, prostor, odkaz).
        """
        try:
            base = _base("confluence", params.base_url)
            url = f"{base}/wiki/rest/api/content/search"
            data = _request("GET", url, params={
                "cql": params.cql, "limit": params.limit, "expand": "space",
            })
            rows = []
            for it in data.get("results", []):
                pid = it.get("id")
                webui = (it.get("_links") or {}).get("webui", "")
                rows.append({
                    "ID": pid,
                    "typ": it.get("type"),
                    "název": it.get("title"),
                    "prostor": (it.get("space") or {}).get("key"),
                    "odkaz": f"{base}/wiki{webui}" if webui else "",
                })
            if params.response_format == ResponseFormat.JSON:
                return json.dumps(rows, indent=2, ensure_ascii=False)
            head = f"# Confluence – nalezeno {len(rows)}\n\n"
            return head + _rows_to_markdown(rows)
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="confluence_get_page",
        annotations={"title": "Confluence: přečíst stránku", "readOnlyHint": True,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def confluence_get_page(params: ConfluenceGetInput) -> str:
        """Přečte obsah Confluence stránky podle ID.

        Args:
            params (ConfluenceGetInput): page_id, response_format

        Returns:
            str: Markdown s názvem a textem stránky, nebo JSON.
        """
        try:
            base = _base("confluence", params.base_url)
            url = f"{base}/wiki/rest/api/content/{params.page_id}"
            data = _request("GET", url, params={"expand": "body.storage,space,version"})
            title = data.get("title")
            storage = ((data.get("body") or {}).get("storage") or {}).get("value", "")
            webui = (data.get("_links") or {}).get("webui", "")
            if params.response_format == ResponseFormat.JSON:
                return json.dumps(data, indent=2, ensure_ascii=False, default=str)
            lines = [
                f"# {title}",
                "",
                f"- **Prostor:** {(data.get('space') or {}).get('key')}",
                f"- **Verze:** {(data.get('version') or {}).get('number')}",
                f"- **Odkaz:** {base}/wiki{webui}" if webui else "",
                "",
                "## Obsah",
                _html_to_text(storage) or "_(prázdné)_",
            ]
            return "\n".join(lines)
        except Exception as e:  # noqa: BLE001
            return _err(e)

    # ---------- CONFLUENCE (zápis) ----------

    @mcp.tool(
        name="confluence_create_page",
        annotations={"title": "Confluence: vytvořit stránku", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def confluence_create_page(params: ConfluenceCreateInput) -> str:
        """Vytvoří novou Confluence stránku.

        Args:
            params (ConfluenceCreateInput): space_key, title, body_html, parent_id

        Returns:
            str: Odkaz na vytvořenou stránku, nebo chyba.
        """
        try:
            base = _base("confluence", params.base_url)
            url = f"{base}/wiki/rest/api/content"
            payload: Dict[str, Any] = {
                "type": "page",
                "title": params.title,
                "space": {"key": params.space_key},
                "body": {"storage": {"value": params.body_html, "representation": "storage"}},
            }
            if params.parent_id:
                payload["ancestors"] = [{"id": params.parent_id}]
            data = _request("POST", url, json=payload)
            webui = (data.get("_links") or {}).get("webui", "")
            return f"✅ Vytvořena stránka **{data.get('title')}** (ID {data.get('id')}): {base}/wiki{webui}"
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="confluence_update_page",
        annotations={"title": "Confluence: upravit stránku", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    )
    def confluence_update_page(params: ConfluenceUpdateInput) -> str:
        """Upraví obsah existující Confluence stránky (verze se zvýší automaticky).

        Args:
            params (ConfluenceUpdateInput): page_id, title, body_html

        Returns:
            str: Potvrzení s novým číslem verze, nebo chyba.
        """
        try:
            base = _base("confluence", params.base_url)
            get_url = f"{base}/wiki/rest/api/content/{params.page_id}"
            current = _request("GET", get_url, params={"expand": "version"})
            cur_ver = (current.get("version") or {}).get("number", 0)
            title = params.title or current.get("title")
            payload = {
                "id": params.page_id,
                "type": "page",
                "title": title,
                "version": {"number": cur_ver + 1},
                "body": {"storage": {"value": params.body_html, "representation": "storage"}},
            }
            data = _request("PUT", get_url, json=payload)
            new_ver = (data.get("version") or {}).get("number", cur_ver + 1)
            return f"✅ Upravena stránka **{title}** (ID {params.page_id}), nová verze {new_ver}."
        except Exception as e:  # noqa: BLE001
            return _err(e)

    @mcp.tool(
        name="confluence_replace_text",
        annotations={"title": "Confluence: najít a nahradit text", "readOnlyHint": False,
                     "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    )
    def confluence_replace_text(params: ConfluenceReplaceInput) -> str:
        """Najde a nahradí přesný text v obsahu Confluence stránky (bez nutnosti
        posílat celé tělo). Pracuje nad 'storage' formátem (XHTML), takže `find`
        i `replace` musí být ve stejné podobě (české znaky často jako entity).

        Args:
            params (ConfluenceReplaceInput): page_id, find, replace, expected_count, base_url

        Returns:
            str: Kolik výskytů se nahradilo a nové číslo verze, nebo hláška.
        """
        try:
            base = _base("confluence", params.base_url)
            get_url = f"{base}/wiki/rest/api/content/{params.page_id}"
            cur = _request("GET", get_url, params={"expand": "body.storage,version"})
            storage = ((cur.get("body") or {}).get("storage") or {}).get("value", "")
            cnt = storage.count(params.find)
            if cnt == 0:
                return ("Hledaný text nenalezen (0 výskytů) – nic nezměněno. "
                        "Zkontroluj přesný tvar (pozor na HTML entity ve storage).")
            if params.expected_count is not None and cnt != params.expected_count:
                return (f"Nalezeno {cnt} výskytů, ale očekáváno {params.expected_count} "
                        f"– nic nezměněno (pojistka).")
            new_storage = storage.replace(params.find, params.replace)
            cur_ver = (cur.get("version") or {}).get("number", 0)
            title = cur.get("title")
            payload = {
                "id": params.page_id,
                "type": "page",
                "title": title,
                "version": {"number": cur_ver + 1},
                "body": {"storage": {"value": new_storage, "representation": "storage"}},
            }
            data = _request("PUT", get_url, json=payload)
            new_ver = (data.get("version") or {}).get("number", cur_ver + 1)
            return (f"✅ Nahrazeno {cnt}× na stránce **{title}** (ID {params.page_id}), "
                    f"nová verze {new_ver}.")
        except Exception as e:  # noqa: BLE001
            return _err(e)
