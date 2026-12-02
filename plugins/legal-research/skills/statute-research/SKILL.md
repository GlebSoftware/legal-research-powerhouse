---
name: statute-research
description: "Trigger: a question that turns on statutory, constitutional, or regulatory text; quoting or paraphrasing an O.C.G.A. section, the Georgia Constitution, a U.S. Code section, or a C.F.R. section; checking a section's currency or amendments; verifying a quotation from a code section; /find-statute. Do NOT load for: case law (use case-law-research); Restatements, treatises, or other secondary sources (use secondary-source-request); bills that never became law unless the question asks about pending legislation; citation formatting (use citation-format)."
allowed-tools: Read, Grep, Glob
---

# Statute and regulation research

Follow `research-protocol` throughout. Statutes come before cases: they define the elements the cases interpret.

## Georgia: Georgia Commons

Georgia Commons covers the O.C.G.A., the Georgia and U.S. constitutions, General Assembly bills, and Supreme Court of Georgia opinions, CC0. No key; 120 requests per minute. Its tools are `search`, `fetch`, `verify_quote`, `get_coverage`, `get_changes`, and `describe_site`. Ids are typed: `code:51-1-40` (a Code section), `code:t51/c1` (a chapter), `ga-const:art-i-sec-i-para-i` and `us-const:amend-xiv` (constitution provisions), `bill:2025-2026/hb136` (a bill); `describe_site` lists the full id grammar.

1. **Find the section.** `search` restricted to the Code: `{"query": "<concept>", "filters": {"collection": ["state_code"]}}`, adding `"parent": "code:t51"` or `"code:t51/c1"` to search inside one title or chapter, and `"match": "phrase"` for exact statutory words. To walk a title or chapter, `fetch` the hierarchy node (`code:t51/c1`), which returns its children. Read the chapter's definitions section first, since definitions control the operative sections.
2. **Retrieve.** `fetch` with the section id, for example `{"id": "code:51-1-40", "max_chars": 200000}` (any written form also works, such as `O.C.G.A. § 51-1-40`). Fetch each section separately. Read the whole section in one window: the ledger hook records a fetch only when the window holds the entire document, and then saves the text and records `cite_as`, `current_through`, `corpus_version`, and `in_force`. If the result ends with a "More of this document" pointer, fetch again with a larger `max_chars`. Constitution provisions use the same call with a `ga-const:` or `us-const:` id.
3. **Verify quotations.** Before a draft quotes the section, run `verify_quote` with the typed id (for example `code:51-1-40`) and the exact quoted text. The hook records the result in the entry's `quote_checks`.
4. **Currency.** Report the `current_through` line (for example "Including Acts of the 2025 Regular Session of the General Assembly"). For anything newer, find amending bills with `search` restricted to bills (`{"query": "51-1-40", "filters": {"collection": ["bills"], "session": "2025-2026"}}`) or with `search` and `"linked_to": "code:51-1-40"`, read a bill with `fetch` and its bill id (`bill:2025-2026/hb136`), and check LegiScan for pending legislation.
5. **Interpreting cases.** Search CourtListener for the section string in quotes (for example `"51-1-40"`) with the Georgia court filter, then follow `case-law-research`.

Cite the section as `O.C.G.A. § 51-1-40(b)`; the gate matches subsections to the section's ledger entry.

## Federal: the plugin's `uslaw` MCP server

Search tools return snippets for triage only; read the document with its document tool before quoting or characterizing it. The document tools (`uscode_section`, `ecfr_section`, `fr_document`, `govinfo_package`, `jm_section`) save the text to the matter's `sources/`, return its sha256, and the ledger hook records the entry as verified.

1. **U.S. Code.** `uscode_search` (SQLite FTS5 syntax over the local release-point mirror, `data/uscode/uscode.db`) to find the section; `uscode_section` with `title` and `section` (for example `{"title": "42", "section": "1983"}`) to read it. Report the release point it carries (Pub. L. <congress>-<law>). If the mirror lacks the title, use `govinfo_search` and `govinfo_package` for the annual edition and say which edition you cited.
2. **Regulations.** `ecfr_search` to find the section; `ecfr_section` with `title`, `section`, and optional `date` (YYYY-MM-DD) for point-in-time text, recording `up_to_date_as_of`; `ecfr_versions` for the amendment dates of a part or section. Check the Federal Register for vacatur notices, since eCFR keeps vacated text until the agency publishes a change.
3. **Federal Register.** `fr_search`, then `fr_document` with the document number.
4. **Congress and agencies.** `congress_bill`, `congress_law`, and `crs_report` for bills, public laws, and CRS reports; `regs_search` and `regs_docket` for Regulations.gov dockets; `govinfo_search` and `govinfo_package` for Statutes at Large, public laws, and CFR annual editions. `conan_overruled_decisions` and `conan_unconstitutional_laws` search the Constitution Annotated tables; `jm_section` reads a Justice Manual section.
5. **Fallback.** If a `uslaw` tool errors or lacks the source, fetch the official publisher's page (uscode.house.gov, ecfr.gov, govinfo.gov), save it to `sources/`, and record it with `ledger.py upsert`, setting `source.system`, `citation.code` (`U.S.C.` or `C.F.R.`), `citation.title`, `citation.section`, and `verification.existence: "verified"` only after the text is saved.

The gate denies federal statute and regulation citations in drafts until a verified ledger entry exists.
