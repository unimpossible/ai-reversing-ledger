# {{NAME}}: agent handoff

You are joining a reverse-engineering engagement that other agents and humans have already
worked. This file tells you where things are, what state they're in, and the rules for writing
results down, so the next agent can trust your conclusions without redoing your work.

## Engagement

<!-- Fill in. Keep it to facts an agent needs on day one; no secrets in this file. -->
- **Target:** <product, components, builds under test>
- **Boundary that counts:** <e.g. unprivileged local user → root / SYSTEM>; attacker tiers: {{TIERS}}
- **Test hosts and accounts:** <VMs, which account is the attacker tier, how to get a shell>
- **Out of scope:** <program rules, things not to touch>
- **Tooling:** <decompiler / MCP servers, where binaries are loaded and under which program names>

## Where things are

| Path | What |
|---|---|
| `ledger/` | **Source of truth for conclusions.** Surfaces, sweeps, vectors and facts as small markdown files with YAML frontmatter |
| `ledger/build/REVIEW.md`, `TODO.md` | Generated work queue and follow-up list |
| `ledger/evidence/<id>/` | Saved command output cited by records |
| `{{DOCS_AT_ROOT}}/` | Long-form analysis notes. Detail lives here; results live in the ledger |
| `{{STAGING_AT_ROOT}}/` | Test scripts |
| `{{TOOL}}` | The ledger tool: `ledger.py`, `schema.yaml`, `catalog.yaml`, `docs/`, `viz/` (the map), `skills/` |

## The record format

`{{TOOL}}/schema.yaml` defines every record type, field and allowed value; `{{TOOL}}/docs/schema.md`
explains the model. Don't guess field names or values; ask the tool:

```
python {{TOOL}}/ledger.py schema vector --root ledger     # fields, values, tiers, vector keys
python {{TOOL}}/ledger.py new vector --root ledger --platform linux --surface S-L001 \
    --primitive file-write --vector link-following --attacker unpriv --title "..."
python {{TOOL}}/ledger.py check ledger/vectors/V-L001-*.md # after every edit
```

`check` rejects unknown fields, misspelt values and free-text preconditions. Fix what it reports;
don't work around it. `build` adds the rules that span records.

## Start of every session

1. `python {{TOOL}}/ledger.py build --root ledger` and read `ledger/build/REVIEW.md` top to bottom,
   then `TODO.md`'s **Next** items.
2. Find the goals for the surfaces your task touches. Extend open or disputed vectors; don't redo
   closed ones unless the build changed.
3. Note the build you're testing and the decompiler program names (and hashes) you're reading.
   A different build is a different target until shown otherwise.
4. If the engagement has notes but few records, or many "not started" rows the notes may already
   cover, run the backfill skill first: `{{TOOL}}/skills/backfill-ledger/SKILL.md`.

## Turning a task into ledger work

A human task such as *"enumerate the listening servers, then see if any reach a file write"* is a
query over goals (surface × primitive × attacker tier):

1. **Sweep the class completely.** Use the commands in `{{TOOL}}/docs/sweep-classes.md`. Don't
   filter by vendor name or known ports, and don't use `| head`. Save the raw output with
   `{{TOOL}}/scripts/run_evidence.sh SW-L001 -- <cmd>`. Write a sweep record with
   `classes_covered` **and** `classes_missing`.
2. **One surface per item found**, including the ones you think are irrelevant.
3. **Work each goal vector by vector** from `{{TOOL}}/catalog.yaml`. A vector you don't record stays
   "not started" and keeps the goal open. To rule one out, record it with `applicable: false` and a
   reason.
4. **Report back** with the vectors you created or changed, the facts you added, and what's still open.

## Rules

- **Enumerate, then list candidates.** Record how in `enumeration.method` (e.g. xrefs to
  open/fopen/ofstream from the handler; a full strace of the operation). Set `complete: true` only
  if the method covers every case: direct xrefs, pointer tables, vtables, every dispatch case
  including the default and runtime-registered handlers.
- **Three checks per candidate:** reach, control, effect, each with a result and an
  `evidence_level`. You never write a status; the build computes it.
- **Accepted is not delivered.** A socket accept, pipe connect or queue mint doesn't show the
  handler ran. Reach holds only when the handler ran.
- **A guard is a fact about the target that makes a check fail.** Record the fact (scope,
  `applies_when`, evidence, who controls it) and cite it with `applies: "yes"` or `"no"` and a why.
  A host setting isn't a property of a binary: `fs.protected_symlinks` only covers links in sticky
  world-writable dirs, so check the directory every time.
- **A guard scoped to one program can't close a candidate in another.** Record it for each.
- **Say where the attacker starts, precisely.** Tiers map to footholds in `ledger.yaml`. Root in a
  container, another user in it, and an account on the host are different attackers. If a position is
  missing, add a tier. Don't stretch one that's there.
- **Work through every starting position**, not only the machine in front of you: the network, visitors of
  apps the product hooks, the path to its cloud, a stolen product token, tenant users and admins, the vendor.
  "Starting positions" in REVIEW.md shows the ones nobody has tried. "Not first-line" is a priority, not a
  reason to leave one off the map.
- **For a setting, record `on_default_install`** as well as who controls it.
- **Attacker preconditions go in `needs:`** as `tier:X`, a goal (`S-L005:file-write@unpriv`) or a
  candidate (`V-L010#c1`). Never assume credentials, group membership or another bug in prose. If
  it isn't on the map, add it as a goal and work it.
- **Inference across builds or platforms is `evidence_level: inferred`**, not evidence.
- **`asserted` decides nothing.** An asserted holds or fails counts as untested.
- **A fuzz run with no crash is `untested`.**
- **Cite evidence someone can re-run:** script path, saved output under `ledger/evidence/`,
  `program:function` address, `notes.md#Exact heading`. "Confirmed live" with no saved output is a
  note, not evidence.
- **Leave work for the next person as a follow-up** on the record it's about. Don't bury next
  steps in prose; `build/TODO.md` collects them. Humans triage the same list in the map.
- **A check stamped `by:` a human reviewer** is a review decision. Don't overwrite it; add a
  follow-up or a candidate that disputes it.
- **Retract by editing the check** and saying why in its note, not by appending a correction to a doc.

## Disagreements and review

- **Never set `status: verified` on a record you authored.** `ledger.py` rejects it.
- If your result contradicts an existing check, set it to `disputed`, cite both pieces of evidence,
  and add a follow-up with the one test that would settle it. Then tell the human.
- When **reviewing**: write your own list of ways in (from the catalog and the closure checklist)
  *before* reading the author's enumeration, re-run at least one piece of evidence on the current
  build, and confirm each cited fact was observed on the target. Then set `verified` +
  `verified_by`, or add a follow-up and leave it `proposed`.

## Scripts and notes

- Name scripts `<area>_<verb>[_<detail>].<ext>` (verbs: recon, sweep, probe, poc, fuzz, trace,
  capture, forge, harness, util). No `2.sh` / `_v3` / `_final`: edit and rely on git, or name the
  new one differently with `# supersedes: <old>`.
- Header in every script: `# evidence-for: V-L001` (or `scratch`), `# run as: <tier/host/build>`,
  `# success looks like: <…>`.
- Name notes `<area>/<YYYY-MM-DD>_<topic>.md`, with `Records: <ids>` on the first lines.

## End of every session

Run `ledger.py build` again and fix every error. If it says a note or script is not accounted for, cite it
in a record or place it in `ledger/sources.yaml`. Then tell the human: the vectors you created or
changed, the facts you added, and the follow-ups you left.
