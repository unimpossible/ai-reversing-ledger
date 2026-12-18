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
| `ledger/` | **Source of truth for conclusions.** Sweeps, surfaces, claims, assumptions as small markdown files with YAML frontmatter |
| `ledger/build/REVIEW.md`, `grid.html` | Generated work queue and surface × primitive grid. Keep `grid.html` local |
| `ledger/evidence/<id>/` | Saved command output cited by claims |
| `{{DOCS_AT_ROOT}}/` | Long-form analysis notes. Detail lives here; verdicts live in the ledger |
| `{{STAGING_AT_ROOT}}/` | Test scripts |
| `{{TOOL}}` | The ledger tool: `ledger.py`, `docs/` (schema, checklists, templates), `scripts/run_evidence.*` |

## Start of every session

1. `python {{TOOL}}/ledger.py build --root ledger` and read `ledger/build/REVIEW.md` top to bottom:
   contested, then open claims, then assumptions and closures with known holes.
2. Find the claims for the surfaces your task touches. Extend open, conditional or contested
   claims; don't redo verified ones unless the build changed.
3. Note the build you're testing and the decompiler program names (and hashes) you're reading.
   A different build is a different target until shown otherwise.

## Turning a task into ledger work

A human task such as *"enumerate the listening servers, then see if any reach a file write"* is
a query over the grid:

1. **Sweep the class completely.** Use the commands in `{{TOOL}}/docs/sweep-classes.md`. Don't
   filter by vendor name or known ports, and don't use `| head`. Save the raw output with
   `{{TOOL}}/scripts/run_evidence.sh SW-L001 -- <cmd>`. Write a `ledger/sweeps/SW-*.md` with
   `classes_covered` **and** `classes_missing`.
2. **One surface per item found**, including the ones you think are irrelevant; their claim says why.
3. **One claim per surface × primitive the task asks about**, from the lowest tier in scope,
   starting as `verdict: open`, `status: draft`.
4. **Work each claim to a verdict** with `{{TOOL}}/docs/closure-checklists.md`.
5. **Report back as claims:** which changed, which are still open, which assumptions you leaned on.

## Rules for claims (v0.2 ledgers)

Create every record with `python {{TOOL}}/ledger.py new <claim|surface|assumption|sweep> --root ledger
--platform <linux|windows|...> --title "<title>"`: it picks the next ID and the file name. Naming
rules (IDs, titles, program names, function refs, scripts, notes) are in `{{TOOL}}/docs/naming.md`;
fields are in `{{TOOL}}/docs/schema.md`.

- **Five verdicts, no synonyms.** `reachable`, `unreachable`, `conditional`, `open`, `contested`.
  "Not first-line" is `unreachable` + `reachable_from: <tier>`. "Blocked by a sysctl/guard" is
  `conditional` + `depends_on`. "Ran out of time or ideas" is `open` + `gaps`, never `unreachable`.
- **`unreachable` is a universal claim; list what you enumerated in `checked`:** direct xrefs,
  data refs and pointer tables, vtables, exports, every dispatch case including the default and
  runtime-registered handlers, callbacks, lookups by string, every process touching the path,
  and both the trigger and the effect.
- **Accepted is not delivered.** A socket accept, pipe connect or queue mint doesn't show the
  handler ran. Show the handler ran.
- **Every environmental dependency is an assumption** (`ledger/assumptions/A-*.md`): host sysctls,
  guards in the code, files that happen to exist, group memberships, config defaults. A defect
  blocked only by host config is `conditional`.
- **Inference across builds or platforms is an assumption** (`kind: build`), not evidence.
- **A fuzz-only negative on memory safety stays `open`.**
- **Cite evidence someone can re-run:** script path, saved output under `ledger/evidence/`,
  program:function address. "Confirmed live" with no saved output is a note, not evidence.
- **Retract by editing the claim's verdict** and saying why, not by appending a correction to a doc.

## Rules for vectors (v0.3 ledgers)

If this engagement has notes but few ledger records, or the map shows many "not started" rows that
the notes may already cover, use the backfill skill first: `{{TOOL}}/skills/backfill-ledger/SKILL.md`.

If `ledger.yaml` says `schema: '0.3'`, record work as vectors, not claims. Fields:
`{{TOOL}}/docs/schema-v0.3.md`. Create with `python {{TOOL}}/ledger.py new vector --root ledger
--platform linux --surface S-L001 --primitive file-write --vector link-following --title "..."`.

- **Work a goal vector by vector** from `{{TOOL}}/catalog.yaml`. A vector you skip stays "not
  started" and keeps the goal open; to rule one out, write it with `applicable: false` and a reason.
- **Enumerate, then list candidates.** Record how in `enumeration.method` (e.g. xrefs to
  open/fopen/ofstream from the handler). Set `complete: true` only if the method covers every case.
- **Three checks per candidate:** reach, control, effect, each `holds | fails | untested | disputed`
  with an `evidence_level`. You never write the candidate's status; the build computes it.
- **A guard is a fact about the target that makes a check fail.** Cite it with `applies: yes|no`
  and a `why`. A host setting is not a property of a binary: `fs.protected_symlinks` only covers
  links in sticky world-writable dirs, so check the directory every time.
- **A guard scoped to one program can't close a candidate in another.** Record a separate fact.
- **Attacker preconditions go in `needs:`** as `tier:X`, a goal (`S-L005:file-write@unpriv`) or a
  candidate (`V-L010#c1`). Never assume credentials, group membership or another bug in prose. If
  it isn't on the map, add it as a goal and work it.
- **`asserted` decides nothing.** An asserted holds or fails counts as untested.
- **Leave work for the next person as a follow-up**, on the record it's about:
  `followups: [{text: "...", next: true, done: false, by: <you>, added: <date>}]`. Don't bury
  next steps in prose; `build/TODO.md` collects them. Humans triage the same list in `viz/`.
- **A check stamped `by:` a human reviewer** is a review decision. Don't overwrite it; add a
  follow-up or a candidate that disputes it.

## Disagreements and review

- **Never set `status: verified` on a claim you authored.** `ledger.py` rejects it.
- If your result contradicts an existing claim, set it to `contested`, add your evidence beside
  the existing evidence, and write in `gaps` the one test that would settle it. Then tell the human.
- When **reviewing**: write your own list of ways in (from the closure checklist) *before* reading
  the author's `checked`, re-run at least one piece of evidence on the current build, and confirm
  each `depends_on` assumption was observed on the target. Then set `verified` + `verified_by`, or add
  `gaps` and leave it `proposed`.
- When a build changes or an assumption flips, set the dependent claims to `reopened` (REVIEW.md
  lists them).

## Scripts and notes

- Name scripts `<area>_<verb>[_<detail>].<ext>` (verbs: recon, sweep, probe, poc, fuzz, trace,
  capture, forge, harness, util). No `2.sh` / `_v3` / `_final`: edit and rely on git, or name the
  new one differently with `# supersedes: <old>`.
- Header in every script: `# evidence-for: C-L001` (or `scratch`), `# run as: <tier/host/build>`,
  `# success looks like: <…>`.
- Name notes `<area>/<YYYY-MM-DD>_<topic>.md`, with `Records: <ids>` on the first lines.

## End of every session

Run `ledger.py build` again and fix every error. Then tell the human: the claims you created or
changed (id, verdict), the assumptions you added, and what you left `open` with its first gap.
