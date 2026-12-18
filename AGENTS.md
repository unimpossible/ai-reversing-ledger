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
- `scripts/run_evidence.{sh,ps1}`: save a command's output as citable evidence.
- `tools/ExportFunctionRanges.py`: Ghidra (PyGhidra) script feeding `--ranges` / EZCOV.
- `examples/acme-agent/`: a small **fictional** engagement that exercises every verdict. Use it
  to test changes.

## Rules

- Never commit real engagement data here: claims, evidence, `grid.html` or notes from a real
  target. `.gitignore` excludes `build/` and `engagements/`, but don't rely on it.
- Keep the five verdicts, eight primitives and four record types in step across `ledger.py`,
  `docs/schema.md`, `templates/AGENTS.md` and `grid_template.html`.
- After any change: `python ledger.py build --root examples/acme-agent/ledger` must report
  0 errors and the counts in the README example. Open the generated `grid.html` and click a chip.
- Schema changes need a version bump in `docs/schema.md` and a line in the README "Status" section.
