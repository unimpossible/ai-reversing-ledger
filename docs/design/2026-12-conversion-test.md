# Conversion test, December 2026

**Question:** can a fresh agent, given only an engagement `AGENTS.md` handoff and this repo's
docs, turn pre-ledger analysis notes into a correct ledger?

**Setup.** Four fresh agents, one per case, each with a scaffolded engagement (`ledger.py init`)
whose `notes/` held 1–3 real analysis notes from a completed engagement. No agent could see the
others or the reference extraction. They were told to record only what the notes support and to
report their judgement calls and every point of friction.

| Case | Notes given | What it tested |
|---|---|---|
| A | one note whose header and body disagree | internal contradiction, host-config closure |
| B | three notes; a later pair contradicts an earlier live result | `contested` across documents |
| C | one surface-sweep summary + the sweep script | sweep record, denominator, many small closures |
| D | an original finding + its re-validation on a newer build | build dependence, create-vs-overwrite |

## Results

All four ledgers validated with 0 errors and 0 warnings. Every record used a standard ID and
file name (via `ledger.py new`). No agent cited a function address that wasn't in its notes.

| | A | B | C | D | Reference (hand extraction) |
|---|---|---|---|---|---|
| records | 12 | 43 | 53 | 26 | — |
| claims | 3 | 17 | 25 | 7 | — |
| `open` share | 100% | 41% | 52% | 71% | 11% across the whole engagement |
| caught the planted contradiction | yes | yes, with the settling test | yes (two more found) | yes (one new) | — |

What went well:
- **Contradictions surfaced every time.** B marked the cross-document disagreement `contested` and
  wrote the one test that would settle it. A, C and D each found contradictions inside notes that
  the hand extraction had missed. In one case (D) a closure rested on an untested numeric
  coincidence between a uid and a gid: exactly the "closed to one agent" problem the ledger exists
  to expose.
- **Rules were followed literally.** "Accepted is not delivered", "no saved output is a note" and
  "a fuzz-only negative stays open" all changed verdicts.
- **Honest denominators.** C recorded the sweep as truncated, unsaved and covering one class
  fully. A declined to invent a sweep that never happened.

What didn't:
- **Verdicts diverged on the same kind of fact.** The same pattern (a code defect blocked by a guard
  in the shipped build, or by a file that happens to exist) came out `unreachable` in one place,
  `conditional` in another and `open` in a third. Naming is now mechanical. **Verdict semantics are
  the real standardization gap.**
- **`open` is overloaded.** It ends up meaning both "not looked at" and "looked at, probably fine,
  evidence not saved". In C half the grid is open, which hides where the real gaps are.
- **Three of four agents wrote their own generator script**, because `ledger.py new` only
  scaffolds an ID and file. Repeated work like that belongs in the tool.

## Friction, grouped (all four agents unless noted)

1. **No extraction mode.** The handoff assumes live work (sweep → surfaces → claims). Nothing says
   who the `author` is, what status backfilled records get, how to record a manual or unknown-method
   sweep, or whether pasted "confirmed live" output can support `reachable`.
2. **`unreachable` vs `conditional` vs `open` is underspecified** (A, B, C, D). Read literally,
   "every environmental dependency is an assumption" makes almost everything conditional, including
   build-intrinsic facts.
3. **Sweeps can't say "partial" or "manual"** (B, C, D).
4. **The validator checked too little:** `depends_on` accepted surface IDs (C), `trigger`/`effect`
   values went unchecked, vocabularies (`class`, `sweep_class`, `kind`) and paths weren't checked,
   and a `reachable` claim with no evidence passed.
5. **No claim-to-claim links** for chains like foothold → escalation (D).
6. **One build per claim**, with no way to say "unknown build" or "shown on two builds" (B, D).
7. **Citation base and anchor style undefined** (all four).
8. **`contested` needs two documents**, so one note contradicting itself, or two notes disagreeing
   on a fact rather than a verdict, has no home (A, D).
9. **Engagement-specific text in generic docs** (B, C, D): tier names and a real-looking example.
10. **Small issues:** slugs cut mid-word; long Windows paths make useless slugs; `python` vs `python3`;
    REVIEW.md's "Naming" section didn't exist although naming.md referred to it; string/data
    addresses accepted as function references.

## Fixed in v0.2.1 (this round)

- `depends_on` must point at assumptions; new `builds_on` for claim → claim chains;
  `evidence.sweep` must be a sweep.
- `trigger.verdict` / `effect.verdict` validated against the five verdicts.
- Slugs cut at a word boundary; `ledger.py new --slug`.
- REVIEW.md has a "Naming" section; the empty-ledger status line is fixed.
- Generic docs no longer carry engagement text; examples use the fictional `acme-agent`.

## Proposed for v0.3 (needs a decision)

1. **A verdict decision tree** in `schema.md` and the handoff:
   1. Path shown working from the tier → `reachable`.
   2. A defect exists (shown statically or dynamically) and is blocked only by something that varies
      between deployments of the *same build* (host sysctl, group membership, deployment config,
      files that may or may not exist) → `conditional`, with those as `depends_on`.
   3. Blocked by the build itself (file modes, code structure, a guard in the code) **and** every way
      in in the checklist is accounted for → `unreachable`. Guard-bypass ideas go in `gaps`; an
      untried way in means `open`.
   4. Two sources disagree on a verdict *or on a fact the verdict rests on* → `contested`.
   5. Anything else → `open`.
2. **Split confidence from verdict**: add `evidence_level: saved | observed | static | asserted`.
   "Looked at, conclusion recorded, output not saved" becomes `unreachable` + `observed`, not `open`,
   and the views can show weak evidence as hatching instead of hiding it in the open column.
3. **Extraction mode** in the handoff: `author` = the converting agent; new `source:
   {doc, original_author, date}`; status `draft`; sweeps get `method: script | manual | unknown`
   and `classes_partial`.
4. **`ledger.py import <file.yaml>`**: create many records from one YAML list with local
   references (`ref: spool-dir` → resolved to `S-L002`), which is what three agents built for
   themselves. Plus `ledger.py set <ID> key=value`.
5. **`build` as a list** (`[{agent, binaries, result}]`) so a claim can be shown on several builds.
6. **`reach_tier`** (a tier name) next to free-text `reach`, so chains compose: a claim reaching
   `service-user` plus a claim from `service-user` reaching `admin` is a first-line chain.
7. **`evidence.data`** for string and data addresses, separate from `functions`.
8. **Validator:** vocabularies, cited paths exist, `reachable` needs evidence.
