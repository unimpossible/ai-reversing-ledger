# ai-reversing-ledger

A ledger for reverse-engineering and bug-bounty engagements worked by teams of AI agents and
humans. It records **what was enumerated, what was claimed about each surface, from which
privilege, on which build, and what each conclusion leans on**, so "closed" means the same thing
to the next agent as it did to the last.

It's a folder of small markdown files with YAML frontmatter, one script (`ledger.py`) that checks
them, and an `AGENTS.md` handoff that tells a new agent how to read and write the ledger.

## Why

Free-form notes pile up by subsystem, but they can't answer:
- **What wasn't looked at?** Notes record what someone examined, not what exists. A sweep record
  lists the surface classes it enumerated *and the ones it skipped*, and every surface says which
  class it belongs to. `ledger.py` flags surfaces found in classes no sweep covers: the blind spots.
- **Closed how, and for whom?** "Dead", "not first-line", "mitigated" and "exhausted" mean
  different things. Claims use five verdicts (`reachable`, `unreachable`, `conditional`, `open`,
  `contested`), each from a stated attacker tier, with `reachable_from` for higher tiers.
- **What would reopen it?** A closure that holds only because of a sysctl, a guard in the code or
  a file that happens to exist is `conditional` and points at an assumption record. Flip the
  assumption in the grid and see every claim that reopens.
- **Did anyone else check?** `status: verified` requires a `verified_by` different from the author.

## Concepts

| Record | Folder | Is |
|---|---|---|
| sweep `SW-*` | `sweeps/` | one enumeration run: classes covered, classes missing, output saved? |
| surface `S-*` | `surfaces/` | one entry point (socket, pipe, port, writable dir, shm, exec-able binary, parsed input) |
| claim `C-*` | `claims/` | one surface × primitive statement from a tier, with verdict, evidence, `checked`, `gaps` |
| assumption `A-*` | `assumptions/` | a condition claims depend on (host config, code guard, build fact, default) |

Primitives (the grid columns): file-write, file-read, perm-change, code-exec, mem-safety,
integrity, control, dos. Full field reference: [`docs/schema.md`](docs/schema.md).

Names are standardized ([`docs/naming.md`](docs/naming.md)): record IDs like `C-L014` / `S-W003` /
`A-X002` with the platform in the ID; files `<ID>-<slug>.md`; programs `<file>-<sha1[:6]>` as
pyghidra-mcp names them; functions `<program>:<address>`; scripts `<area>_<verb>.<ext>` with an
`evidence-for:` header. `build` errors on bad record names and warns on the rest. `ledger.py new`
creates records with correct names. Set `naming: legacy` in `ledger.yaml` to downgrade record-name
errors to warnings for a ledger made before the standard.

## Quick start

```
pip install -r requirements.txt

# try the fictional example
python ledger.py build --root examples/acme-agent/ledger
#   8 vectors, 5 claims, 5 surfaces; 0 errors, 0 warnings
# open examples/acme-agent/ledger/build/grid.html (v0.2 claims)
# or the v0.3 drill-down map (Node 18+, no npm install needed):
cd viz && npm install && npm start        # http://127.0.0.1:8077

# start a real engagement (keep it OUTSIDE this repo)
python ledger.py init E:\Projects\hackerone\acme --name acme --tiers unpriv svc-user admin cluster --docs ../notes --staging ../staging
python ledger.py new surface --root E:\Projects\hackerone\acme\ledger --platform linux --title "/run/acme.sock (0666 root)"
python ledger.py build --root E:\Projects\hackerone\acme\ledger
```

`init` creates `<engagement>/ledger/` with the record folders (sweeps, surfaces, claims, assumptions, vectors), `evidence/` and `ledger.yaml`,
plus `<engagement>/AGENTS.md` (and a `CLAUDE.md` that imports it). If an `AGENTS.md` already exists,
it writes `AGENTS.ledger.md` instead for you to merge. Fill in the "Engagement" section of the
handoff before the first agent starts.

`build` writes, under `<ledger>/build/`:
- `grid.html`: surface × primitive grid, claim details, what-if assumption toggles. It contains
  engagement detail, so keep it local.
- `ledger.json`: the v0.3 model with computed statuses, for `viz/`. Keep it local too.
- `REVIEW.md`: the reviewer queue: schema errors, contested, open, what each assumption would
  reopen, closures with known holes, weak closures, sweep blind spots, build mix, and scripts no
  claim cites.

## Agents

The handoff is `AGENTS.md` in the engagement folder, generated from
[`templates/AGENTS.md`](templates/AGENTS.md). Codex reads `AGENTS.md` natively; Claude Code reads
`CLAUDE.md`, which `init` writes as `@AGENTS.md`; point other agents at it in their own config. The
handoff is kept short because it loads every session. The detail it links to lives here:

- [`docs/sweep-classes.md`](docs/sweep-classes.md): surface classes per platform and the commands that enumerate each completely
- [`docs/closure-checklists.md`](docs/closure-checklists.md): what an `unreachable` claim must have checked, per primitive
- [`docs/templates.md`](docs/templates.md): copy-paste record templates and the script header
- [`docs/naming.md`](docs/naming.md): IDs, file names, program and function references, scripts, notes

Design notes: [`docs/visualization.md`](docs/visualization.md) (where the views are going) and
[`docs/design/2026-12-conversion-test.md`](docs/design/2026-12-conversion-test.md) (four fresh agents
converting real notes with only the handoff and these docs: results and the v0.3 proposals).

`scripts/run_evidence.sh` (or `.ps1`) runs a command and saves its full output with a sha256
under `<ledger>/evidence/<id>/`, so claims cite output, not memory.

## Review workflow

1. Agents create claims as `draft` or `proposed`.
2. A different agent or a human re-runs the evidence, builds their own list of ways in before
   reading the author's `checked`, and sets `verified` + `verified_by`.
3. When a build changes or an assumption flips, dependent claims become `reopened`.

If the engagement ledger is its own (private) git repo, step 2 can be a pull request with branch
protection: the author proposes, someone else approves.

## Cartographer

`tools/ExportFunctionRanges.py` (run in Ghidra) writes function address ranges to a CSV;
`ledger.py build --ranges <csv>` turns the functions cited by claims into EZCOV files per program
and verdict (`build/ezcov/<program>.<verdict>.ezcov`) for NCC Group's Cartographer. Load them
next to real coverage and use its set operations. Use `--ezcov-relative` if highlights land offset
by the image base. The export script hasn't been run against a real Ghidra project yet.

## v0.3: vectors and the map

v0.3 breaks a claim into **goal → vector → candidate → check** ([docs/schema-v0.3.md](docs/schema-v0.3.md),
reasoning in [docs/design/claims-v0.3.md](docs/design/claims-v0.3.md)). The vector catalog
([catalog.yaml](catalog.yaml)) sets what "closed" has to cover. Facts carry scope, evidence level and
who controls them. Attacker preconditions must link to something on the map. `ledger.py migrate`
converts a v0.2 ledger ([docs/migrate.md](docs/migrate.md)), and [viz/](viz/README.md) draws the
drill-down map, where you can triage, flag follow-ups and read the cited evidence.

## Backfilling from notes

[skills/backfill-ledger](skills/backfill-ledger/SKILL.md) is an agent skill for turning an
engagement's existing notes and scripts into ledger records. It works from scratch, or it fills in the
"not started" catalog rows of an existing ledger. `scan_notes.py` finds the passages that bear on each
row. The agent decides, and writes its decisions to one reviewable YAML file. `ledger.py add` turns
that file into records, and `scan_notes.py cite-check` confirms every citation resolves.
`backfill-ledger.skill` is the same folder packaged for installing as a skill.

## Status

v0.3.2 (December 2026): `ledger.py add` (bulk records from a decisions file), backfill-ledger
skill. v0.3.1: editable map (not feasible, n/a, notes, facts), follow-ups and
`build/TODO.md`, evidence docs rendered in the viewer. v0.3.0: vectors, candidates and checks with computed statuses; scoped facts;
`needs` links; vector catalog; `migrate`; `ledger.json`; `viz/` map. v0.2.1: stricter reference checks, `builds_on`, `new --slug`, fixes from the conversion test. v0.2: naming standard, `ledger.py new`. v0.1: first schema, extracted from one
engagement's notes. Expect the schema to move.
Untested: `tools/ExportFunctionRanges.py`, `scripts/run_evidence.ps1`.
