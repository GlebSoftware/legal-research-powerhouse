"""Optional Vaquill AI source: US statutes, regulations and case law. Off unless VAQUILL_API_KEY is set.

server.py calls register(mcp) at import time, which only reads the key and adds tools; no request is made until a
tool runs. Search tools return snippets for triage. The two document tools save the text to the active matter's
sources/ through the same envelope as ecfr_section, so the ledger hook records them.
"""

from __future__ import annotations

import httpx

from .common import USER_AGENT, env_value, envelope, html_to_text, slug

API = "https://api.vaquill.ai"


def enabled() -> bool:
    return bool(env_value("VAQUILL_API_KEY"))


def _headers() -> dict:
    key = env_value("VAQUILL_API_KEY")
    if not key:
        raise RuntimeError("VAQUILL_API_KEY is missing from the environment and the repository .env.")
    return {"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT}


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=API, timeout=60, headers=_headers())


def statute_hits(data: dict) -> list[dict]:
    keep = ("actId", "citation", "title", "sectionTitle", "excerpt", "sourceUrl", "htmlUrl")
    return [{k: r.get(k) for k in keep} for r in data.get("results", [])]


def case_hits(data: dict) -> list[dict]:
    hits = []
    for r in data.get("results", []):
        passages = [{"opinionId": p.get("opinionId"), "text": p.get("text")} for p in r.get("passages") or []]
        hits.append({"citation": r.get("citation"), "title": r.get("title"), "url": r.get("url"), "passages": passages})
    return hits


def statute_text(data: dict) -> str:
    """Section text from the body response: the plain field, else the content field, else the html field."""
    for key in ("plain", "content"):
        if data.get(key):
            return str(data[key]).strip()
    return html_to_text(data.get("html") or "")


def register(mcp) -> None:
    @mcp.tool
    async def vaquill_statute_search(query: str, limit: int = 10) -> dict:
        """Search US statutes and regulations on Vaquill AI. Snippets for triage; read hits with vaquill_statute_section.

        Each hit carries actId (pass it to vaquill_statute_section), citation, title, sectionTitle, excerpt and a
        source link when the publisher has one. Coverage is whatever Vaquill AI lists for the jurisdiction; a
        missing hit is not proof a section does not exist.
        """
        async with _client() as c:
            r = await c.post("/api/v1/us/statutes/search", json={"query": query, "limit": limit, "excerptChars": 300})
            r.raise_for_status()
        hits = statute_hits(r.json())
        return {"system": "vaquill", "query": query, "count": len(hits), "results": hits}

    @mcp.tool
    async def vaquill_statute_section(act_id: str, citation: str | None = None, title: str | None = None) -> dict:
        """Full text of one statute or regulation section from Vaquill AI, by the actId a search hit returned.

        Pass the hit's citation and title so the ledger entry carries them. Saves the text to sources/ and returns
        the sha256.
        """
        async with _client() as c:
            r = await c.get(f"/api/v1/us/statutes/section/{act_id}/body")
            r.raise_for_status()
        text = statute_text(r.json())
        if not text:
            raise ValueError(f"Vaquill AI returned no text for {act_id}.")
        cite = citation or act_id
        head = f"{cite}. {title}" if title else cite
        return envelope(
            entry_id=f"vaquill-{slug(act_id)}", text=f"{head}\n\n{text}", ext=".txt", system="vaquill",
            tool="vaquill_statute_section", source_url=f"{API}/api/v1/us/statutes/section/{act_id}/body",
            version_or_date=None,
            ledger_hint={"type": "statute", "citation": {"heading": title, "cite_as": cite, "act_id": act_id}},
            extra={"heading": title, "cite_as": cite},
        )

    @mcp.tool
    async def vaquill_case_search(query: str, limit: int = 10, passages: int = 2) -> dict:
        """Search US court opinions on Vaquill AI. Returns citation, title, url and matching passages for triage.

        Read the opinion with vaquill_opinion, using a passage's opinionId, before quoting or characterizing it.
        """
        async with _client() as c:
            r = await c.post("/api/v1/us/cases/search", json={"query": query, "limit": limit, "passages": passages})
            r.raise_for_status()
        hits = case_hits(r.json())
        return {"system": "vaquill", "query": query, "count": len(hits), "results": hits}

    @mcp.tool
    async def vaquill_opinion(opinion_id: str, citation: str | None = None, title: str | None = None) -> dict:
        """Full text of one court opinion from Vaquill AI, by opinionId. Saves the text to sources/ and returns the sha256.

        Pass the search hit's citation and title so the ledger entry carries them. This is retrieval only; it does
        not say whether the opinion is still good law, so run the KeyCite check the plugin lists.
        """
        async with _client() as c:
            r = await c.get(f"/api/v1/us/opinions/{opinion_id}")
            r.raise_for_status()
        data = r.json()
        text = html_to_text(data.get("body") or "")
        if not text:
            raise ValueError(f"Vaquill AI returned no opinion text for {opinion_id}.")
        name = title or data.get("caseName") or opinion_id
        cite = citation or name
        return envelope(
            entry_id=f"vaquill-{slug(opinion_id)}", text=f"{name}\n\n{text}", ext=".txt", system="vaquill",
            tool="vaquill_opinion", source_url=f"{API}/api/v1/us/opinions/{opinion_id}", version_or_date=None,
            ledger_hint={"type": "case", "citation": {"heading": name, "cite_as": cite, "opinion_id": opinion_id}},
            extra={"heading": name, "cite_as": cite},
        )
