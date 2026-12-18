# Working on ai-reversing-ledger

This repo is the **tool**, not an engagement. If you were sent here to do reverse-engineering work,
you want the `AGENTS.md` in the engagement folder instead (created by `ledger.py init`).

## Layout

- `ledger.py`: one file, stdlib + PyYAML. `build` validates a ledger and renders views; `init`
  scaffolds an engagement.
- `grid_template.html`: the grid view; `ledger.py` replaces `/*__DATA__*/null` with the records as
  JSON. No external scripts or fonts, so it opens offline.
- `templates/`: what `init` copies into an engagement (`AGENTS.md` handoff, `ledger.yaml`).
  Placeholders are `{{NAME}}`, `{{TOOL}}`, `{{TIERS}}`, `{{DOCS}}`, `{{STAGING}}` (relative to ledger/) and `{{DOCS_AT_ROOT}}`, `{{STAGING_AT_ROOT}}` (relative to the engagement root).
- `docs/`: schema, naming, sweep classes, closure checklists, record templates. Engagement handoffs link
  here, so keep file names stable.
- `attack_tree.py`: the v0.3 model (validation, status roll-up, what-if flips, `ledger.json`).
  `migrate.py`: v0.2 → v0.3. `catalog.yaml`: the vector catalog; bump `version` when it changes.
- `add_records.py`: `ledger.py add`, which creates many records from a decisions YAML (create only, never edits).
- `skills/backfill-ledger/`: agent skill for backfilling a ledger from notes (`SKILL.md`, `scripts/scan_notes.py`,
  `references/`). If you change the catalog, check `references/vector-signals.yaml` still has a key for every vector.
- `viz/`: Node viewer and editor over `build/ledger.json` (`server.js` + `public/`). Listens on
  127.0.0.1 only and refuses cross-origin writes; keep it so. Edits go through an allowlist of
  fields in `server.js` (`ALLOWED`). Use the existing dependencies (marked, DOMPurify, highlight.js,
  EasyMDE, yaml) before writing UI by hand.
- `scripts/run_evidence.{sh,ps1}`: save a command's output as citable evidence.
- `tools/ExportFunctionRanges.py`: Ghidra (PyGhidra) script feeding `--ranges` / EZCOV.
- `examples/acme-agent/`: a small **fictional** engagement that exercises every verdict. Use it
  to test changes.

## Rules

- Never commit real engagement data here: claims, vectors, evidence, `grid.html`, `ledger.json`,
  migration maps or notes from a real target. `.gitignore` excludes `build/` and `engagements/`, but don't rely on it.
- Keep the five verdicts, eight primitives and four record types in step across `ledger.py`,
  `docs/schema.md`, `templates/AGENTS.md` and `grid_template.html`.
- Keep the v0.3 enums (check results, evidence levels, scopes, controlled_by, statuses) in step
  across `attack_tree.py`, `docs/schema-v0.3.md`, `templates/AGENTS.md` and `viz/public/app.js`.
- After any change: `python ledger.py build --root examples/acme-agent/ledger` must report
  0 errors and the counts in the README example. Open the generated `grid.html` and click a chip,
  and run `cd viz && npm start` and toggle a fact.
- Schema changes need a version bump in `docs/schema.md` and a line in the README "Status" section.
