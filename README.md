# ai-reversing-ledger

A ledger for reverse-engineering and bug-bounty engagements worked by teams of AI agents and
humans. It records **what was enumerated, what was tried against each surface, from which
privilege, on which build, and what each conclusion leans on**, so "closed" means the same thing
to the next agent as it did to the last.

It's a folder of small markdown files with YAML frontmatter, one script (`ledger.py`) that checks
them, and an `AGENTS.md` handoff that tells a new agent how to read and write the ledger.

## Why

Free-form notes pile up by subsystem, but they can't answer:
- **What wasn't looked at?** Each goal (surface × primitive × attacker tier) is checked against a
  catalog of routes ([catalog.yaml](catalog.yaml)). A route nobody recorded shows as "not started",
  and a goal is closed only when every route is closed or ruled out with a reason. Sweeps record the
  surface classes they enumerated *and the ones they skipped*, so surfaces in unswept classes show
  up as blind spots.
- **Closed how, and for whom?** Each concrete case has three checks (reach, control, effect), each
  with a result and an evidence level. The tool computes the status, so "closed" can't be typed by
  someone who gave up, and `asserted` evidence never decides anything.
- **What would reopen it?** A case blocked only by a sysctl, a guard in the code or a file that
  happens to exist cites that fact. Switch the fact off in the map and see everything that reopens.
- **What does it really need?** Attacker preconditions must point at a tier or at another goal on
  the map, never at a sentence like "assuming creds".
- **Did we think of every place to start?** There's a fixed list of starting positions on the host, on the
  network and in the cloud. An engagement gives each one an attacker tier or a reason it's out, and the map
  shows which have been tried, by what the attacker gets.
- **Is that how it ships?** Facts say who decides them (product, OS default, admin) and whether they
  hold on a default install.
- **Did the notes make it onto the map?** `build` lists every note and script that no record accounts for.
- **Did anyone else check?** `status: verified` requires a `verified_by` different from the author.

## Records

| Record | Folder | Is |
|---|---|---|
| surface `S-*` | `surfaces/` | one entry point (socket, pipe, port, writable dir, shm, exec-able binary, parsed input) |
| sweep `SW-*` | `sweeps/` | one enumeration run: classes covered, classes missing, output saved? |
| vector `V-*` | `vectors/` | one catalog route worked for one goal: the enumeration, and its candidates with their checks |
| fact `F-*` | `facts/` | something true or false about the target that checks rest on (host setting, code guard, build fact) |

[`schema.yaml`](schema.yaml) defines every field and allowed value; `ledger.py` enforces it, and
[`docs/schema.md`](docs/schema.md) explains the model and holds the generated reference. Ask the tool
rather than guessing: `python ledger.py schema vector` lists the fields and values, and
`python ledger.py check <file>` validates a record as you write it.

Names are standardized ([`docs/naming.md`](docs/naming.md)): record IDs like `V-L014` / `S-W003` /
`F-X002` with the platform in the ID; files `<ID>-<slug>.md`; programs `<file>-<sha1[:6]>` as
pyghidra-mcp names them; functions `<program>:<address>`; scripts `<area>_<verb>.<ext>` with an
`evidence-for:` header. `ledger.py new` creates records with correct names; anything else is a
schema error.

## Quick start

```
pip install -r requirements.txt

# try the fictional example
python ledger.py build --root examples/acme-agent/ledger
#   8 vectors, 5 surfaces; 0 errors, 0 warnings
#   sources: 5 notes and scripts, 1 not accounted for
cd viz && npm install && npm start        # the map, http://127.0.0.1:8077

# start a real engagement (keep it OUTSIDE this repo)
python ledger.py init E:\Projects\hackerone\acme --name acme --docs ../notes --staging ../staging
python ledger.py new surface --root E:\Projects\hackerone\acme\ledger --platform linux --title "/run/acme.sock (0666 root)"
python ledger.py build --root E:\Projects\hackerone\acme\ledger
```

`init` creates `<engagement>/ledger/` with the record folders, `evidence/` and `ledger.yaml`, plus
`<engagement>/AGENTS.md` (and a `CLAUDE.md` that imports it). If an `AGENTS.md` already exists, it
writes `AGENTS.ledger.md` instead for you to merge. Fill in the "Engagement" section of the handoff
before the first agent starts.

`build` writes, under `<ledger>/build/`:
- `REVIEW.md`: the reviewer queue: schema errors, goals, preconditions not on the map, closures
  resting on weak facts, what flips if a fact is wrong, sweep blind spots, scripts nothing cites.
- `TODO.md`: every follow-up, Next / Later / Done.
- `ledger.json`: everything the map needs, with computed statuses. It holds engagement detail, so
  keep it local.
- `schema.json`: the JSON Schema resolved for this engagement (its tiers and vector keys).

## Agents

The handoff is `AGENTS.md` in the engagement folder, generated from
[`templates/AGENTS.md`](templates/AGENTS.md). Codex reads `AGENTS.md` natively; Claude Code reads
`CLAUDE.md`, which `init` writes as `@AGENTS.md`; point other agents at it in their own config. The
handoff is kept short because it loads every session. The detail it links to lives here:

- [`docs/sweep-classes.md`](docs/sweep-classes.md): surface classes per platform and the commands that enumerate each completely
- [`docs/closure-checklists.md`](docs/closure-checklists.md): what closing a vector must have checked, per primitive
- [`docs/naming.md`](docs/naming.md): IDs, file names, program and function references, scripts, notes

Design notes, in [`docs/design/`](docs/design/): [`model.md`](docs/design/model.md) (why the
ledger is an attack tree), [`2026-12-conversion-test.md`](docs/design/2026-12-conversion-test.md)
(four fresh agents converting real notes with only the handoff and these docs) and
[`2026-12-visualization-outline.md`](docs/design/2026-12-visualization-outline.md) (view ideas not
built yet).

`scripts/run_evidence.sh` (or `.ps1`) runs a command and saves its full output with a sha256
under `<ledger>/evidence/<id>/`, so records cite output, not memory.

## Review workflow

1. Agents create vectors as `draft` or `proposed`.
2. A different agent or a human re-runs the evidence, builds their own list of ways in before
   reading the author's enumeration, and sets `verified` + `verified_by`.
3. When a build changes or a fact flips, dependent vectors become `reopened`.

If the engagement ledger is its own (private) git repo, step 2 can be a pull request with branch
protection: the author proposes, someone else approves.

## Cartographer

`tools/ExportFunctionRanges.py` (run in Ghidra) writes function address ranges to a CSV;
`ledger.py build --ranges <csv>` turns the functions vectors cite (evidence and candidates' `where`)
into EZCOV files per program and vector status (`build/ezcov/<program>.<status>.ezcov`, plus
`.all`) for NCC Group's Cartographer. Load them
next to real coverage and use its set operations. Use `--ezcov-relative` if highlights land offset
by the image base. The export script hasn't been run against a real Ghidra project yet.

## The map

[viz/](viz/README.md) draws the drill-down map (program → surface → goal → vector → candidate),
where you can triage, flag follow-ups and read the cited evidence. Edits write back into the
records and are checked against the schema before they're saved.

The reasoning behind the model is in [docs/design/model.md](docs/design/model.md).

## Backfilling from notes

[skills/backfill-ledger](skills/backfill-ledger/SKILL.md) is an agent skill for turning an
engagement's existing notes and scripts into ledger records. It works from scratch, or it fills in the
"not started" catalog rows of an existing ledger. `scan_notes.py` finds the passages that bear on each
row. The agent decides, and writes its decisions to one reviewable YAML file. `ledger.py add` turns
that file into records, and `scan_notes.py cite-check` confirms every citation resolves.
`backfill-ledger.skill` is the same folder packaged for installing as a skill.

## Status

December 2026, ledger format v0.3. The format is still moving and nothing reads older ledgers:
change records when the schema changes. Untested: `tools/ExportFunctionRanges.py`, `scripts/run_evidence.ps1`.
