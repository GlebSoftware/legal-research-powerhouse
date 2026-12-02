---
description: "Retrieve a statute or regulation section, save and ledger it, and verify any quotation"
argument-hint: "<citation, e.g. O.C.G.A. § 51-1-40> [\"quoted text to verify\"]"
---

Retrieve and ledger: $ARGUMENTS

Follow the `statute-research` skill.

1. If the matter's `question.md` sets `closed_universe: true` and the section is not in its `universe` list, refuse and say why.
2. Georgia (O.C.G.A. or Ga. Const.): call Georgia Commons `fetch` with the typed id and a window large enough for the whole section, for example `{"id": "code:51-1-40", "max_chars": 200000}` (a constitution provision: `ga-const:art-i-sec-i-para-i`). The ledger hook saves the section and records it only when the window holds the whole document.
3. If $ARGUMENTS includes quoted text, run `verify_quote` with the typed id (for example `code:51-1-40`) and that exact text, and report `verified` and `occurrences`.
4. Federal: `uscode_section` (U.S. Code) or `ecfr_section` (C.F.R.) from the plugin's `uslaw` server, as the federal section of `statute-research` describes. The ledger hook records the entry.
5. Report the section heading, the `cite_as` and `current_through` lines, the saved path, and the operative text of the subsection asked about, quoted from the saved file.
