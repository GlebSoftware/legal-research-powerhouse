"""Optional Vaquill AI tools: off without a key, on with one, parsing and saving on mocked HTTP (no network, no real key)."""

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "servers" / "uslaw-mcp" / "src"))

from uslaw_mcp import vaquill  # noqa: E402

SEARCH = {"results": [{"actId": "STATE_NM_C37_A1_S37-1-22", "citation": "N.M. Stat. § 37-1-22",
                       "title": "Title in fee simple by adverse possession", "sectionTitle": "Adverse possession",
                       "excerpt": "...ten years...", "sourceUrl": None, "htmlUrl": None, "relevanceScore": 0.8}]}
BODY = {"actId": "STATE_NM_C37_A1_S37-1-22", "html": "<p>In all cases</p>", "plain": "In all cases where any person"}
CASES = {"results": [{"citation": None, "title": "Mathes v. 99 Hermitage, LLC", "url": "https://example.test/op.pdf", "id": "x",
                      "passages": [{"opinionId": "USOP_1", "text": "possession", "start": 0, "end": 10}]}]}
OPINION = {"opinionId": "USOP_1", "caseName": "Mathes v. 99 Hermitage, LLC", "format": "html", "body": "<p>Opinion text &amp; more.</p>"}


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self, fn):
        self.tools[fn.__name__] = fn
        return fn


@pytest.fixture
def tools(monkeypatch, tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if path.endswith("/statutes/search"):
            return httpx.Response(200, json=SEARCH)
        if path.endswith("/body"):
            return httpx.Response(200, json=BODY)
        if path.endswith("/cases/search"):
            return httpx.Response(200, json=CASES)
        if "/opinions/" in path:
            return httpx.Response(200, json=OPINION)
        return httpx.Response(404)

    monkeypatch.setenv("VAQUILL_API_KEY", "test-key")
    monkeypatch.setenv("ALR_MATTER", str(tmp_path / "matter"))
    monkeypatch.setattr(vaquill, "_client", lambda: httpx.AsyncClient(
        base_url=vaquill.API, headers=vaquill._headers(), transport=httpx.MockTransport(handler)))
    mcp = FakeMCP()
    vaquill.register(mcp)
    mcp.seen = seen
    return mcp


def test_off_without_key(monkeypatch, tmp_path):
    monkeypatch.delenv("VAQUILL_API_KEY", raising=False)
    monkeypatch.setenv("ALR_REPO", str(tmp_path))  # no .env here
    assert vaquill.enabled() is False


def test_on_with_key(monkeypatch):
    monkeypatch.setenv("VAQUILL_API_KEY", "test-key")
    assert vaquill.enabled() is True


def test_statute_search_sends_bearer_and_keeps_listed_fields(tools):
    out = asyncio.run(tools.tools["vaquill_statute_search"]("adverse possession", limit=3))
    req = tools.seen[0]
    assert req.headers["authorization"] == "Bearer test-key"
    assert json.loads(req.content) == {"query": "adverse possession", "limit": 3, "excerptChars": 300}
    [hit] = out["results"]
    assert hit["actId"] == "STATE_NM_C37_A1_S37-1-22" and hit["citation"] == "N.M. Stat. § 37-1-22"
    assert "relevanceScore" not in hit


def test_statute_section_saves_text_and_hints_ledger(tools, tmp_path):
    out = asyncio.run(tools.tools["vaquill_statute_section"]("STATE_NM_C37_A1_S37-1-22", citation="N.M. Stat. § 37-1-22",
                                                             title="Adverse possession"))
    assert out["text"].startswith("N.M. Stat. § 37-1-22. Adverse possession\n\nIn all cases")
    assert out["ledger_hint"]["type"] == "statute" and out["ledger_hint"]["citation"]["cite_as"] == "N.M. Stat. § 37-1-22"
    saved = tmp_path / "matter" / out["local_path"]
    assert saved.read_text(encoding="utf-8") == out["text"] and len(out["sha256"]) == 64


def test_statute_text_falls_back_to_content_then_html():
    assert vaquill.statute_text({"content": "from content"}) == "from content"
    assert vaquill.statute_text({"html": "<p>from html</p>"}) == "from html"


def test_case_search_and_opinion(tools, tmp_path):
    found = asyncio.run(tools.tools["vaquill_case_search"]("adverse possession"))
    assert json.loads(tools.seen[0].content) == {"query": "adverse possession", "limit": 10, "passages": 2}
    assert found["results"][0]["passages"] == [{"opinionId": "USOP_1", "text": "possession"}]
    out = asyncio.run(tools.tools["vaquill_opinion"]("USOP_1"))
    assert "Opinion text & more." in out["text"] and out["ledger_hint"]["type"] == "case"
    assert (tmp_path / "matter" / out["local_path"]).is_file()


def test_empty_body_raises(tools, monkeypatch):
    monkeypatch.setitem(BODY, "plain", "")
    monkeypatch.setitem(BODY, "html", "")
    with pytest.raises(ValueError, match="no text"):
        asyncio.run(tools.tools["vaquill_statute_section"]("X"))


def test_server_registers_tools_only_with_key(monkeypatch):
    import importlib
    from uslaw_mcp import server

    monkeypatch.delenv("VAQUILL_API_KEY", raising=False)
    monkeypatch.setenv("ALR_REPO", str(ROOT / "nonexistent"))
    importlib.reload(server)
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "ecfr_section" in names and "vaquill_statute_search" not in names
    monkeypatch.setenv("VAQUILL_API_KEY", "test-key")
    importlib.reload(server)
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"vaquill_statute_search", "vaquill_statute_section", "vaquill_case_search", "vaquill_opinion"} <= names
