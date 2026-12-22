# Working on ai-reversing-ledger

This repo is the **tool**, not an engagement. If you were sent here to do reverse-engineering work,
you want the `AGENTS.md` in the engagement folder instead (created by `ledger.py init`).

## Layout

- `ledger.py`: the command line (PyYAML + jsonschema). `build` validates a ledger and writes
  REVIEW.md, TODO.md and ledger.json; `init` scaffolds an engagement; `new`, `check`, `schema`, `add`.
- `schema.yaml` + `schema.py`: the record definitions and the validator, docs generator and
  agent-facing summary built on them.
- `templates/`: what `init` copies into an engagement (`AGENTS.md` handoff, `ledger.yaml`).
  Placeholders are `{{NAME}}`, `{{TOOL}}`, `{{TIERS}}`, `{{DOCS}}`, `{{STAGING}}` (relative to ledger/) and `{{DOCS_AT_ROOT}}`, `{{STAGING_AT_ROOT}}` (relative to the engagement root).
- `docs/`: schema, naming, sweep classes, closure checklists; `docs/design/` holds dated design notes.
  Engagement handoffs link here, so keep file names stable.
- `attack_tree.py`: the model (cross-record rules, status roll-up, what-if flips, `ledger.json`).
  `catalog.yaml`: the vector catalog; bump `version` when it changes.
- `add_records.py`: `ledger.py add`, which creates many records from a decisions YAML (create only, never edits).
- `skills/backfill-ledger/`: agent skill for backfilling a ledger from notes (`SKILL.md`, `scripts/scan_notes.py`,
  `references/`). If you change the catalog, check `references/vector-signals.yaml` still has a key for every vector.
- `viz/`: Node viewer and editor over `build/ledger.json` (`server.js` + `public/`). Listens on
  127.0.0.1 only and refuses cross-origin writes; keep it so. Edits go through an allowlist of
  fields in `server.js` (`ALLOWED`). Use the existing dependencies (marked, DOMPurify, highlight.js,
  EasyMDE, yaml) before writing UI by hand.
- `scripts/run_evidence.{sh,ps1}`: save a command's output as citable evidence.
- `tools/ExportFunctionRanges.py`: Ghidra (PyGhidra) script feeding `--ranges` / EZCOV.
- `examples/acme-agent/`: a small **fictional** engagement that exercises every status. Use it
  to test changes.

## Rules

- Never commit real engagement data here: vectors, facts, surfaces, evidence, `ledger.json`,
  decisions files or notes from a real target. `.gitignore` excludes `build/` and `engagements/`, but don't rely on it.
- `schema.yaml` is the only place record types, fields and allowed values are defined. Code reads
  values from it (`schema.values(...)`), the viewer gets them through `ledger.json` `enums`, and the
  reference in `docs/schema.md` is generated: after changing `schema.yaml`, run
  `python ledger.py schema --write-docs`. `python ledger.py schema --check-docs` must pass. Don't
  write value lists into code, prose or templates; point at `ledger.py schema` instead.
- After any change: `python ledger.py build --root examples/acme-agent/ledger` must report
  0 errors and the counts in the README example. Run `cd viz && npm start`, toggle a fact and make
  one edit.
- No backward compatibility while the format is moving: when the schema changes, change the example
  and templates in the same commit rather than adding a compatibility path.
