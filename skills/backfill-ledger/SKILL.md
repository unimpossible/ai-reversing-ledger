---
name: backfill-ledger
description: Turn an RE engagement's existing notes, test scripts and findings into an ai-reversing-ledger tree, or fill in the "not started" catalog vectors of an existing ledger from those notes. Use whenever someone wants to backfill, import, convert, migrate or "ledger-ize" a messy engagement folder (markdown write-ups, staging scripts, PoCs), turn notes into vectors/surfaces/facts, or asks what the notes already say about a goal. Also use when handing a half-documented engagement to a new agent.
---

# Backfill a ledger from notes

You're turning what an engagement already knows into ledger records, without inventing anything.
The notes were written by people and agents who tested things, gave up on things, contradicted
each other, and wrote plans that never ran. Your job is to record what was *shown*, mark what was
only *planned*, and leave silence as silence.

The ledger tool lives in a repo (`ai-reversing-ledger`; ask where if you don't know). Every command
below assumes `TOOL` points at it and `ENG` at the engagement folder. Run `python TOOL/ledger.py schema vector`
(and `fact`, `surface`) once before writing records: it lists every field and allowed value,
and `TOOL/docs/schema.md` explains the model; [references/judgement.md](references/judgement.md) has the rules for
turning a passage into a decision. Read it before your first decision, not after.

## Pick the starting point

| what's there | start at |
|---|---|
| notes and scripts, no `ledger/` | **A. From scratch** |
| a ledger with "not started" rows | **B. Fill the catalog** |

## A. From scratch

1. **Inventory.** It lists every note's sections, dates, verdict lines, functions and paths, and every
   script's header. This is your map of the mess; read it top to bottom.
   ```
   python scripts/scan_notes.py inventory --notes ENG/<notes> --scripts ENG/<scripts...> --base ENG --out ENG/backfill/inventory.md
   ```
2. **Scaffold.** `python TOOL/ledger.py init ENG --name <engagement> --tiers <lowest first>`, each as
   `name=foothold` unless it's a default name. Then list **every** folder of notes, scripts, reports and
   PoCs under `paths:` in `ledger.yaml`. A folder left out is never checked, and submitted reports and
   PoC packages often hold the final, corrected result. Pick tiers
   from how the notes talk about attackers (unpriv, container user, the service account, admin, cluster).
3. **Surfaces first.** One per thing an attacker can touch: listening sockets and pipes, world-writable
   dirs, setuid/cap binaries, shared memory, parsed inputs, crash handlers. Take them from the notes'
   sweeps and recon, not just from findings, because closed surfaces matter as much. Give each
   `program:` (the binary that consumes it) and a `sweep_class`.
4. **Facts.** Every sysctl, default, guard in the code, or build difference a check leans on.
   Give each one `scope` (host / program / call-site / build), `applies_when`, `evidence_level` and
   `controlled_by`, and `on_default_install` for anything the product doesn't decide. Attacker abilities ("in the docker group", "has dtuser creds") are **not** facts:
   they're tiers or `needs:`.
5. **Vectors for documented work.** For each finding, dead end or open lead in the notes, one vector
   (catalog key from `TOOL/catalog.yaml`) with candidates and checks. Write them into a decisions file
   (format below) and apply with `ledger.py add`. Use `@ref` names to point vectors at the surfaces
   and facts created in the same file.
6. Build, then do **B** for everything the documented work didn't cover.

## B. Fill the catalog

1. **Build** so `build/ledger.json` is current: `python TOOL/ledger.py build --root ENG/ledger`.
2. **Curate search terms.** The automatic ones are too broad (program names match everything).
   ```
   python scripts/scan_notes.py terms --ledger ENG/ledger > ENG/backfill/surface-terms.yaml
   ```
   Edit it: keep the specific names (`supportalertstore`, `archiveRequest`, `0x1c3`, a pipe name, a
   port), drop generic ones (`root:root`, `1777`, `oneagentos`). 2–5 terms per surface.
3. **Worklist.** It lists the notes' passages that mention both the surface and the vector's signal words.
   ```
   python scripts/scan_notes.py worklist --ledger ENG/ledger --notes ENG/<notes> --scripts ENG/<scripts...> \
       --terms ENG/backfill/surface-terms.yaml --per-row 2 --chars 260 --min-score 4 --out ENG/backfill/worklist.md
   ```
   Expect most hits to be noise. In the first real run, about one row in five became a record.
   If the worklist is huge, raise `--min-score`; if rows you know are covered show "No passages",
   add terms or signal words (`references/vector-signals.yaml`) rather than reading everything.
4. **Decide each row**, reading the cited passage *and its surroundings* in the file. The options are:
   - a vector with candidates (what was tried, per check, at what evidence level);
   - `applicable: false` with a cited reason why the route can't exist here;
   - an update to an **existing** vector, usually its `enumeration`, when the notes show the enumeration
     was done. Edit that file directly, stamp `by` / `date`, and run `python TOOL/ledger.py check <file>`;
   - nothing, when the notes are silent or the passage is about something else. Most rows end here.

   [references/judgement.md](references/judgement.md) covers evidence levels, plans versus results,
   fuzz negatives, contradictions, cross-platform notes and secrets.
5. **Write the decisions file**, `ENG/backfill/decisions-<date>.yaml`, and dry-run it. The dry run
   checks every record against the schema and writes nothing if any fails, so fix what it reports
   (misspelt values, unknown fields, free-text `needs`) rather than working around it:
   ```
   python TOOL/ledger.py add ENG/backfill/decisions-<date>.yaml --root ENG/ledger --author <you> --dry-run
   ```
6. **Apply, build, check citations.**
   ```
   python TOOL/ledger.py add ENG/backfill/decisions-<date>.yaml --root ENG/ledger --author <you>
   python TOOL/ledger.py build --root ENG/ledger
   python scripts/scan_notes.py cite-check --ledger ENG/ledger
   ```
   Fix every cite-check problem: a citation that doesn't resolve is evidence nobody can follow.
   It also catches paraphrased anchors in records written before you.
7. **Go back the other way: from each file to the map.** The worklist only searches for goals the ledger
   already has. It can't find work on a surface, primitive or attacker position nobody recorded, and
   it won't notice that a later report overturned a status. `build` lists the notes and scripts no record
   accounts for. For each one, ask what it was trying to do and find that on the map:
   - it's there: add the file to the record's evidence, or map it in `ENG/ledger/sources.yaml`
     (`{records: [V-L014]}`; globs are fine for a run of iterations);
   - it isn't: add the surface, tier or vector. A script with no saved output is `untested`, whatever its
     comments expect;
   - it's a helper, cleanup or an empty file: `{note: why}` in `sources.yaml`.

   Read reports, amendments and "correction" sections last and let them win over earlier notes. Then look at
   "Starting positions" in REVIEW.md. A position the notes worked but the table calls "not asked" is a missed
   record, and "not first-line" in the notes usually marks one. For positions the notes never mention, list the
   interfaces that a binary, config file or vendor doc shows exist, as `untested`, and tell the user.

## Decisions file

```yaml
facts:                                   # optional; ref names are local to this file
  - ref: guard1
    title: fs.protected_symlinks = 1
    platform: linux
    scope: host
    applies_when: the link sits in a sticky world-writable dir, and ...
    evidence_level: observed
    controlled_by: os-default
    on_default_install: true
vectors:
  - goal: "S-L005:file-write@unpriv"      # surface:primitive@tier (or "@s1:..." for a new surface)
    vector: write-sinks                   # catalog key
    enumeration: {complete: true, method: "full %file strace per crash, 31,556 lines"}
    candidates:
      - id: c1
        title: Per-crash report files
        checks:
          reach:  {result: holds, evidence_level: observed, requires: [F-L005]}
          effect: {result: holds, evidence_level: observed, note: "O_CREAT, no O_NOFOLLOW/O_EXCL"}
    followups: [{text: "Record the final mode of summary.txt", next: true}]
    evidence: {docs: ["notes/corepattern.md#Complete file-op enumeration"], scripts: ["staging/x.sh"]}
  - goal: "S-L021:file-write@unpriv"
    vector: link-following
    applicable: false
    reason: "writes run in-process as the target's own uid (notes/injection.md#nginx path CLOSED)"
```

`ledger.py add` assigns IDs and file names, fills in `author`, `status: draft` and the follow-up
stamps, and refuses the whole file if any entry is malformed. It never edits existing records.

## Report back

Tell the user, briefly:
- how many notes and scripts are accounted for, and anything the reverse pass (step 7) added or overturned;
- rows before and after (not started, open, closed, found), and how many decisions of each kind you made;
- which goals moved, and that a goal stays open while any catalog row is unstarted (a backfill rarely closes goals);
- the follow-ups flagged `next`; they're the cheapest real progress;
- anything you found wrong in existing records (cite-check problems, wrong-platform evidence, paraphrased anchors);
- where the worklist, terms and decisions files are, so the backfill can be reviewed and redone.

## Large engagements

The worklist splits cleanly by surface. If you can run sub-agents, give each one a set of surfaces,
this skill, and its own decisions file (`decisions-<date>-<surfaces>.yaml`). Merge with `ledger.py add`
one file at a time; the IDs come out right because each add reads the ledger first. Have a different
agent review a sample of the decisions against the cited passages before applying.
