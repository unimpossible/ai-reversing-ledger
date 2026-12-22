# Visualization outline (December 2026, superseded)

**Superseded by [viz/](../../viz/README.md).** Written before the attack-tree model, when records
were claims with one verdict each and the only view was a static grid; kept for the ideas not
built yet (reach map, host profiles, code-path drill-down, history). Read "claim" as vector,
"verdict" as computed status and "assumption" as fact.

What the ledger's views should show, how they fit together, what each needs from the schema,
and an order to build them in. Today `ledger.py build` renders one view: the surface × primitive
grid. This outline was written after the [conversion test](2026-12-conversion-test.md),
which shaped several choices below.

## Principles

- **Files stay the source of truth.** Views are generated read-only from the ledger (and,
  where stated, git and decompiler exports). Editing happens in the markdown, through `ledger.py`
  or an agent, and goes through review like any other change.
- **One static HTML file, offline.** It must open from disk on an air-gapped analysis box. Any
  layout library is vendored into the template; no CDN, no server. (An optional local `serve` mode
  for live reload can come later.)
- **Show the denominator.** Every view makes "not looked at" as visible as "found". An empty cell
  is information, and it must look different from "looked at, nothing there".
- **Same visual vocabulary everywhere,** so a claim looks the same in every view.

## Visual vocabulary

| Encodes | Channel | Values |
|---|---|---|
| Verdict | hue | reachable (red) · conditional (amber) · contested (purple) · open (blue outline) · unreachable (gray) |
| Evidence strength *(needs v0.3 `evidence_level`)* | fill | solid = saved output · light = observed, not saved · hatched = static only · outline = asserted |
| Review status | border | dashed = draft/proposed · solid = verified · double = reopened |
| Tier | badge | `U`, `S` (service user), `A` (admin), `Cl` (cluster), and so on; `↑S` = reachable from a higher tier |
| Not applicable | cell | gray diagonal *(needs `not_applicable` on surfaces)* |
| Sweep blind spot | row badge | amber "blind spot" |

Splitting evidence strength from verdict matters. In the test, half of one grid came out `open`
because outputs were never saved, which made real gaps impossible to see.

## Layout

One page. A top bar holds the engagement, build selector, host profile selector and search.
Views are tabs below it, and a detail panel sits on the right. Selecting anything (claim, surface,
assumption, function) opens it in the panel with its evidence and links. Every record has a
permalink (`grid.html#C-L014`) so agents and humans can cite a view in chat or a report.

## The six views

### 1. Coverage grid: what exists, and what has been said about each piece *(exists; extend)*
Rows are surfaces, columns are primitives, and each cell holds claim chips.
- Group rows by **consumer process** (with its privilege) as well as by platform, so everything
  one privileged process consumes reads as a block.
- **Tier selector:** "view as unpriv / service-user / …" recolors cells by the claims made from that tier.
- **Not-applicable cells** stop the grid from looking emptier than it is.
- Column and row totals for each verdict; sort rows by "most unresolved".

### 2. Reach map: how an attacker gets from where they start to what they want *(new)*
A left-to-right layered graph: **attacker tier → surface → consumer (process, privilege) →
outcome tier** (service user, root/SYSTEM, tenant). Each claim is an edge, colored by verdict.
- **Chains:** with `builds_on` and `reach_tier`, a path such as `unpriv →(C-L013) service-user
  →(C-L020) root` is drawn as one highlighted route. A "first-line only" filter hides any route that
  needs a higher starting tier.
- **Collapse by class** (all writable dirs as one node) to keep large engagements readable.
  Expanding a node shows its surfaces.
- This is the "map out the surface" view. It answers "which routes to root exist, and which
  are blocked only by an assumption?"
- Layout: layered (Sugiyama). Vendor a small engine (dagre, about 100 KB) rather than hand-placing.

### 3. Assumption lens: which conclusions hold on this host, build or config *(control on every view)*
- Toggle any assumption to false. Every claim that `depends_on` it shows as reopened, in every view.
- **Host profiles** in `ledger.yaml` set many at once:
  ```yaml
  profiles:
    ubuntu24-default: {A-L001: true, A-L003: true}
    rhel9:            {A-L001: true, A-L003: false}   # no AppArmor userns restriction
    container-node:   {A-L001: false}
  ```
  Then "which findings hold on RHEL?" is one dropdown, and the report-writing question "where is
  this exploitable?" gets a direct answer.
- Diff mode: two profiles side by side, highlighting only the claims that change.

### 4. Denominator: what was never enumerated *(new; ledger only)*
A matrix: **surface classes** (rows, from `docs/sweep-classes.md`) × **sweeps** (columns).
Cells are covered / partial / missing / truncated, plus how many surfaces each class has. Rows
where surfaces exist but no sweep covered the class are flagged: someone found them by hand, so
the next one in that class will be missed too. One click shows the command from
`sweep-classes.md` that would close the gap.

### 5. Code-path drill-down: did the closure account for every way in, for one sink? *(new; needs decompiler data)*
This is the code-path level that subsystem notes never reach. For a claim with sink functions:
- A call-graph neighborhood (callers to depth N, data refs, vtable/table refs, exports), drawn from
  a decompiler export. Each node is colored by whether the claim's `checked` list accounts for
  it: accounted, not accounted (an implicit gap), or an entry point reachable from the claim's tier.
- Unresolved indirect calls appear as explicit dashed edges to "?", so incompleteness is visible.
- Needs: `ledger.py xrefs` to pull callers/refs for cited functions through pyghidra-mcp into
  `ledger/xrefs/<program>.json`, and `checked` items that can carry a ref
  (`{ref: acmed-1a2b3c:FUN_00401a30, kind: xref, result: "no write sink"}`).
- Complements Cartographer rather than replacing it. The same function sets export as EZCOV for
  in-Ghidra highlighting; this view shows them in the browser next to the claim.

### 6. History and review: what changed, and who checked it *(new; needs git)*
- **Timeline per claim** from `git log` on its file: verdict and status changes, author and
  verifier, commit message.
- **Build matrix:** claims × builds, showing where a result was shown, re-checked or never re-run on
  the current build.
- **Review board:** draft → proposed → verified columns, so reviewers pull from "proposed by
  someone else".

## What each view needs from the schema

| Need | Exists | Proposed (v0.3) | Views |
|---|---|---|---|
| verdict, primitive, attacker, surface | yes | | all |
| `depends_on` (assumptions) | yes | | 3 |
| sweep `classes_covered` / `classes_missing` | yes | `classes_partial`, `method` | 4 |
| `evidence_level` | | yes | all |
| `not_applicable` on surfaces | | yes | 1 |
| `consumer` as a stable process name | free text | normalized names, or process records | 1, 2 |
| `reach_tier`, `builds_on` | `builds_on` yes | `reach_tier` | 2 |
| `profiles` in ledger.yaml | | yes | 3 |
| structured `checked` refs + xref export | | yes | 5 |
| `build` as a list | | yes | 6 |

## Build order

1. **Grid upgrades + assumption lens + denominator matrix.** Ledger data only, mostly template work.
   Adds `evidence_level`, `not_applicable` and `profiles`.
2. **Reach map with chains.** Adds `reach_tier`, normalized consumers, and a vendored layout engine.
3. **Code-path drill-down.** `ledger.py xrefs` through pyghidra-mcp, plus structured `checked`. The
   most work, and the most new capability.
4. **History.** Reads git; no schema change beyond `build` as a list.

## Open questions

- Should consumers become their own record type (`P-` process: binary, uid, caps, program name)?
  That makes the reach map and the grid grouping exact, at the cost of one more thing to maintain.
- How deep should the drill-down go by default? Depth 2 callers plus all data refs is a guess; the
  first real use will tell.
- Is a read-only view enough, or do reviewers want to mark `verified` from the page? (Leaning no:
  verification should stay a commit by a named reviewer.)
