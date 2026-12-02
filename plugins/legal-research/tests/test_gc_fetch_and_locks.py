"""Georgia Commons `fetch` ingest (live JSON shape, 2026-12-02) and Windows-safe ledger writes."""

import json
import os
from pathlib import Path

import pytest

import alr_common
from conftest import run_script
from test_ledger import MATTER, create, ledger

TEXT = ("[Stored by Georgia Commons.]\n\n# O.C.G.A. § 51-1-40. Liability for acts of intoxicated persons.\n\n"
        "(a) The General Assembly finds and declares that the consumption of alcoholic beverages, rather than the "
        "sale or furnishing or serving of such beverages, is the proximate cause of any injury.\n")


def fetch_payload(window_end: int | None = None, tool_input: dict | None = None, server: str = "georgiacommons") -> dict:
    total = len(TEXT)
    data = {
        "id": "code:51-1-40",
        "title": "O.C.G.A. § 51-1-40. Liability for acts of intoxicated persons",
        "text": TEXT,
        "url": "https://georgiacommons.org/state/legislative/code/51-1-40",
        "metadata": {
            "doc_type": "code_section", "cite_as": "O.C.G.A. § 51-1-40", "date": None,
            "canonical_url": "https://georgiacommons.org/state/legislative/code/51-1-40",
            "version_shown": "code:51-1-40@2025-supplement-89aa39ab3c68",
            "window": {"start": 0, "end": window_end if window_end is not None else total, "total": total},
            "record": {"corpus_version": "2025-supplement", "in_force": True,
                       "current_through": "Including Acts of the 2025 Regular Session of the General Assembly"},
        },
    }
    return {"hook_event_name": "PostToolUse", "tool_name": f"mcp__{server}__fetch",
            "tool_input": tool_input or {"id": "code:51-1-40"},
            "tool_response": [{"type": "text", "text": json.dumps(data)}], "tool_use_id": "toolu_test_fetch"}


def test_fetch_full_window_is_ledgered_as_verified_statute(project):
    create(project)
    run_script("ledger.py", ["ingest"], fetch_payload(), project)
    [e] = ledger(project)["authorities"]
    assert e["id"] == "gc-code-51-1-40" and e["type"] == "statute" and e["status"] == "retrieved"
    assert e["citation"]["code"] == "O.C.G.A." and e["citation"]["section"] == "51-1-40"
    assert e["citation"]["heading"] == "Liability for acts of intoxicated persons"
    assert e["citation"]["in_force"] is True and "2025 Regular Session" in e["citation"]["current_through"]
    assert e["verification"]["existence"] == "verified" and e["verification"]["method"] == "georgiacommons:fetch"
    assert (project / MATTER / e["local_path"]).read_text(encoding="utf-8") == TEXT


def test_fetch_with_uuid_named_connector_is_still_recognized(project):
    create(project)
    run_script("ledger.py", ["ingest"], fetch_payload(server="0a1b2c3d-uuid"), project)
    assert [e["id"] for e in ledger(project)["authorities"]] == ["gc-code-51-1-40"]


@pytest.mark.parametrize("payload", [
    fetch_payload(window_end=40),                                    # partial window
    fetch_payload(tool_input={"id": "code:51-1-40", "part": "notes"}),  # not the document text
    fetch_payload(tool_input={"around": "v#1-20"}),                  # excerpt
])
def test_partial_or_non_document_fetch_records_nothing(project, payload):
    create(project)
    run_script("ledger.py", ["ingest"], payload, project)
    assert ledger(project)["authorities"] == []


def test_verify_quote_attaches_to_fetched_section(project):
    create(project)
    run_script("ledger.py", ["ingest"], fetch_payload(), project)
    vq = {"hook_event_name": "PostToolUse", "tool_name": "mcp__georgiacommons__verify_quote",
          "tool_input": {"id": "code:51-1-40", "quote": "rather than the sale"},
          "tool_response": [{"type": "text", "text": json.dumps({"id": "code:51-1-40", "verified": True,
                                                                 "occurrences": 1})}]}
    run_script("ledger.py", ["ingest"], vq, project)
    [e] = ledger(project)["authorities"]
    assert e["quote_checks"][0]["verified"] is True


def test_save_ledger_retries_a_transient_sharing_violation(tmp_path, monkeypatch):
    real_replace, calls = os.replace, {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError(13, "Access is denied")
        return real_replace(src, dst)

    monkeypatch.setattr(alr_common.os, "replace", flaky)
    monkeypatch.setattr(alr_common.time, "sleep", lambda s: None)
    alr_common.save_ledger(tmp_path, {"authorities": [1]})
    assert calls["n"] == 3
    assert json.loads((tmp_path / "authorities.json").read_text(encoding="utf-8")) == {"authorities": [1]}


def test_save_ledger_gives_up_on_a_lasting_permission_error(tmp_path, monkeypatch):
    def denied(src, dst):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(alr_common.os, "replace", denied)
    monkeypatch.setattr(alr_common.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        alr_common.save_ledger(tmp_path, {"authorities": []})


def test_lock_acquire_retries_permission_error(tmp_path, monkeypatch):
    real_open, calls = os.open, {"n": 0}

    def flaky_open(path, flags, *a):
        if str(path).endswith(".authorities.lock"):
            calls["n"] += 1
            if calls["n"] == 1:
                raise PermissionError(13, "Permission denied")
        return real_open(path, flags, *a)

    monkeypatch.setattr(alr_common.os, "open", flaky_open)
    with alr_common.ledger_lock(tmp_path):
        assert (tmp_path / ".authorities.lock").exists()
    assert calls["n"] == 2 and not (tmp_path / ".authorities.lock").exists()


def test_concurrent_ingests_all_land(project):
    """Several hooks at once (the 2026-10-29 burst) must each record their entry."""
    import subprocess
    import sys

    from conftest import SCRIPTS

    create(project)
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "PYTHONIOENCODING": "utf-8"}
    env.pop("ALR_MATTER", None)
    procs = []
    for n in range(6):
        p = fetch_payload()
        data = json.loads(p["tool_response"][0]["text"])
        data["id"] = f"code:51-1-{40 + n}"
        data["title"] = f"O.C.G.A. § 51-1-{40 + n}. Section {n}"
        p["tool_response"] = [{"type": "text", "text": json.dumps(data)}]
        procs.append(subprocess.Popen([sys.executable, str(SCRIPTS / "ledger.py"), "ingest"], stdin=subprocess.PIPE,
                                      env=env, cwd=project))
        procs[-1].stdin.write(json.dumps(p).encode("utf-8"))
        procs[-1].stdin.close()
    for p in procs:
        p.wait(timeout=120)
    ids = sorted(e["id"] for e in ledger(project)["authorities"])
    assert ids == sorted(f"gc-code-51-1-{40 + n}" for n in range(6))
    assert not (project / ".session" / "ingest-errors.log").exists()
