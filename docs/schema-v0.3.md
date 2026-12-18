# Schema v0.3: vectors, candidates, checks, facts

Reference for the records `ledger.py` reads in a v0.3 ledger. The reasons behind it are in
[design/claims-v0.3.md](design/claims-v0.3.md). v0.2 claims still load and still build
`grid.html`; `ledger.py migrate` converts them (see [migrate.md](migrate.md)).

```
Program            the binary or service that owns a surface      surface `program:` or `consumer:`
└ Surface          S-L001   surfaces/                                 unchanged from v0.2
  └ Goal           surface × primitive × attacker tier                computed, no file
    └ Vector       one entry of catalog.yaml for that goal            vectors/V-L001-*.md
      └ Candidate  one concrete case found by enumerating it          inside the vector file
        └ Check    reach / control / effect, all three must hold      inside the candidate
Fact               A-L001   something true or false about the target  assumptions/
```

You write vectors, candidates, checks and facts. `ledger.py build` computes every status above the
checks, so nobody types "closed".

## Standard values

These are fixed by the tool. Rules depend on them, so engagements can't change them.

| field | values (strongest or most-attacker-favourable first) |
|---|---|
| check `result` | `holds` · `fails` · `untested` · `disputed` |
| `evidence_level` (checks and facts) | `observed` (seen on the target, output saved) · `code` (read in this binary) · `documented` (vendor docs or defaults) · `inferred` (from another build, platform or indirect signal) · `asserted` (no evidence) |
| fact `scope` | `host` · `program` · `call-site` · `build` |
| fact `controlled_by` | `vendor` · `build` · `os-default` · `product-config` · `customer-config` |
| guard `applies` | `yes` · `no` · `unknown` |
| candidate status (computed) | `works` · `works-if` · `disputed` · `unproven` · `untested` · `blocked-if` · `blocked` |
| vector / goal status (computed) | `found` · `found-if` · `disputed` · `open` · `closed-if` · `closed` · `n/a` |

**Tiers** are per engagement: `tiers:` in `ledger.yaml`, lowest privilege first. The default is
`unpriv, container-user, service-user, admin, cluster`. Order matters: a `needs: tier:X` above
the vector's `attacker` blocks the candidate at this tier.

## Vector record

```yaml
---
id: V-L003
type: vector
title: Symlink at spool/<pid>.tmp
platform: linux
surface: S-L002
primitive: file-write
vector: link-following          # a key from catalog.yaml for this primitive (or catalog_add)
attacker: unpriv                # tier; with surface + primitive this names the goal
program: acmed                  # optional; defaults to the surface's program/consumer
enumeration:
  complete: true                # false or missing: blocked candidates can't close the vector
  method: "xrefs to O_CREAT opens with a spool/ path"
  gaps: []
candidates:
  - id: c1
    title: Plant spool/<pid>.tmp → /etc/cron.d/x before acmed opens it
    where: acmed-1a2b3c:FUN_00403c10
    checks:
      reach:   {result: holds, evidence_level: observed}
      control: {result: holds, evidence_level: code, note: pid is predictable}
      effect:
        result: fails
        evidence_level: observed
        guards:
          - {fact: A-L001, applies: "yes", why: "spool/ is 1777 root-owned, link is attacker-owned"}
evidence: {docs: [], scripts: [], functions: [], outputs: []}
author: agent-a
status: draft                   # draft | proposed | verified | reopened | superseded
---
```

Set `applicable: false` with a `reason` instead of candidates when a catalog vector can't apply
(for example, no path is built from input at all). That's how a vector is skipped: visibly.

## Conditions on a check

| key | meaning | if it's wrong |
|---|---|---|
| `guards: [{fact, applies, why}]` | the check **fails because of** this fact ("blocked if") | a real bug is closed |
| `requires: [A-…]` | the check **holds only if** this fact is true ("works if") | an impossible chain is reported |
| `needs: [...]` | what the **attacker** must already have | the "assume creds" problem |

Guards listed on one check are alternatives: any one that applies blocks it. If two guards each
stop a *different* variant (a symlink versus a pre-planted hardlink), they are two candidates.

`needs` accepts only:
- `tier:<tier>`, e.g. `tier:admin`;
- a goal, `<S-id>:<primitive>@<tier>`, e.g. `S-L005:file-write@unpriv`;
- a candidate, `<V-id>#<cN>`.

Free text is a schema error. A capability nobody has shown can't hide in a sentence: it either
points at something on the map, or the candidate can't be a finding.

## Follow-ups and review stamps

Any vector, case, fact or surface can carry follow-ups. `build` collects them into `build/TODO.md`
(and `todo` in `ledger.json`):

```yaml
followups:
  - {text: "Walk the plugin table at 0x6040a0", next: true, done: false, by: jonathan, added: 2026-12-18}
```

`text` is required. `next` and `done` must be true or false. `done_on` is set when ticked.

A check edited by a person carries `by:` and `date:`. `unconditional: true` on a failing check
means it fails on its own account, even if guards are also cited (see rule 3 below).

## Fact record

```yaml
---
id: A-L001
type: assumption
title: fs.protected_symlinks = 1
platform: linux                  # or any
scope: host                      # host | program | call-site | build
program: acmed                   # required for program and call-site
function: acmed-1a2b3c:FUN_…     # call-site
applies_when: the link sits in a sticky world-writable directory, and …
evidence_level: observed
controlled_by: os-default
currently: true                  # true | false | unknown; false = not true on the current build/host
observed: "1 on test VM (2026-12-01, sysctl)"
breaks_if: "host sets it to 0"
---
```

Facts are about the **target**, never the attacker. "Attacker is in the docker group" is a tier,
not a fact.

**Scope is checked.** A `program` or `call-site` fact can only be cited by a vector of that program,
or the build fails. A `host` fact with `applies_when` must be cited with `applies: yes|no` and a
`why`; `unknown` is a warning and counts as asserted. A host setting isn't a property of a binary,
and it only covers the cases its `applies_when` describes. In the Dynatrace re-run, two of the four
Linux candidates that cite `fs.protected_symlinks` say `applies: no`.

## How statuses are computed

Candidate, first match wins:
1. any check `disputed` → `disputed`
2. `needs: tier:X` above the vector's tier → `blocked` ("needs X")
3. any check `fails` with no applying guard, and with `observed`, `code` or `documented` evidence → `blocked`
4. any check `fails` because of an applying guard, or with `inferred` evidence → `blocked-if`
5. any check `untested` or missing → `untested`
6. all hold, but a `needs` goal/candidate isn't found → `unproven`
7. all hold with `requires`, or a `needs` that is only `found-if` → `works-if`
8. otherwise `works`

`asserted` evidence is ignored in both directions: an asserted `holds` or `fails` counts as
`untested`. A `fails` whose cited guards are all `applies: no`, out of scope or false counts as
`untested`, unless the check sets `unconditional: true`.

Vector: any `works` → `found`; any `works-if` → `found-if`; any `disputed` → `disputed`; any
`untested`/`unproven` → `open`; enumeration not `complete` → `open`; any `blocked-if` → `closed-if`;
else `closed`.

Goal: every catalog vector for its primitive is a row; a row with no record is **not started** and
counts as `open`. The goal takes the most attacker-favourable row (found > found-if > disputed >
open > closed-if > closed); `n/a` rows are skipped.

`build` also flips each fact, one at a time, and records which candidates, vectors and goals change.
That's the "what if" in REVIEW.md and in the viewer.

## Build outputs (v0.3 additions)

- `build/ledger.json`: everything the viewer needs (programs, surfaces, goals, vectors with computed
  candidate statuses, facts with where they're cited and what flips). Holds engagement detail: keep
  it local.
- `TODO.md`: every follow-up flag, Next / Later / Done.
- `REVIEW.md` gains: Goals, Preconditions not shown on the map, Closures resting on weak facts,
  Guards cited where they don't apply, What flips if a fact is wrong.
