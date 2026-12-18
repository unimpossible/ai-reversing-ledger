# Breaking claims down (v0.3)

**Status:** implemented in v0.3.0 (December 2026). The field reference is
[../schema-v0.3.md](../schema-v0.3.md); this file keeps the reasoning. The sketches under
"Records" predate the implementation. Where they differ, the schema doc wins.

Replaces the single "claim + verdict" with a small attack tree per goal, where people and agents
record **leaf results** and the tool **computes** everything above them.

## Why

In v0.2 a claim (surface × primitive × tier) carries one verdict chosen by whoever wrote it. That
choice is where engagements went wrong before the ledger existed, and where four test agents
disagreed with each other (see [2026-12-conversion-test.md](2026-12-conversion-test.md)). One word
has to summarize many separate questions: which file operations exist, whether any is reachable,
whether the attacker controls its path, whether a link would be followed, whether a race exists.
"Closed" then means "the writer stopped thinking about it", not "every route was enumerated and
each was blocked".

The fix is to stop assigning verdicts to big statements. Break the statement down until each piece
is a narrow, checkable fact, record facts at the leaves, and **derive** the rest.

## The levels

```
Service        process that holds privilege          "agent daemon (svc user + caps)"
 └ Surface     entry point an attacker touches       "spool dir (1777 root:root)"
    └ Goal     surface × primitive × tier            "file write as root, from unpriv"
       └ Vector   one way the goal could be met      "link following (CWE-59)"
          └ Candidate  one enumerated concrete case  "fopen(spool/<pid>.tmp) @ acmed-1a2b3c:FUN_00403c10"
             └ Check    reach · control · effect     "effect: O_CREAT without O_NOFOLLOW; blocked if A-L001"
```

| Level | Is | Comes from | Who sets its status |
|---|---|---|---|
| Service | a privileged process (binary, uid, caps / token) | sweeps | — |
| Surface | an entry point | sweeps | — |
| **Goal** | what the attacker wants from this surface (was: claim) | one per surface × primitive in scope | **computed** |
| **Vector** | a technique family for that primitive, from a **catalog** | the catalog, instantiated per goal | **computed**, plus an enumeration record |
| **Candidate** | one concrete instance found by the vector's enumeration (a call site, path, message type, config key) | running the vector's enumeration | **computed** from its checks |
| **Check** | one of three questions about a candidate | the person or agent | **recorded**, with evidence |

The **vector catalog** is the new denominator at code level. A sweep answers "what surfaces
exist"; the catalog answers "in what ways could this surface give a file write", and each vector's
enumeration answers "which concrete places in the code could do it".

## The three checks (an AND)

A candidate works only if all three hold:

| Check | Question | Typical evidence |
|---|---|---|
| **reach** | Can the attacker tier make this code run, with their input, on demand or on a schedule? | trigger script + log line; caller path to the surface handler |
| **control** | Does attacker-influenced data decide the part that matters (path, name, target, content, length)? | decompiled data flow; planted-file test |
| **effect** | When it runs as the attacker set it up, does the privileged operation land (no guard, flag or kernel rule stops it)? | open flags, guards, kernel sysctls; PoC output |

These generalize v0.2's `trigger` / `effect` split. "Accepted is not delivered" becomes simply
"reach is not shown yet".

### Check results

| Result | Means |
|---|---|
| `holds` | shown to be true for the attacker |
| `fails` | shown to be false: this check blocks the candidate |
| `fails-if` | false only while named assumptions hold (`depends_on: [A-L001]`) |
| `untested` | not established either way |
| `disputed` | sources disagree; both are cited |

Each check also carries `evidence_level: saved | observed | static | asserted`.

## Computed statuses

**Candidate** (AND over checks):

| If… | Candidate is |
|---|---|
| any check `fails` | `blocked` |
| else any `fails-if` | `blocked-if` (union of their assumptions) |
| else any `disputed` | `disputed` |
| else all `holds` | `works` |
| else | `untested` |

One failing check is enough to block. A candidate can be `blocked` while its other checks are still
`untested`, and that is correct and cheap: most call sites die on **control** (the path is a fixed
root-owned constant) without anyone working out **reach**.

**Vector** (OR over candidates, plus completeness):

| If… | Vector is |
|---|---|
| any candidate `works` | `found` |
| else any `disputed` | `disputed` |
| else enumeration not done, or any candidate `untested` | `open` (says which) |
| else all candidates `blocked`, some `blocked-if` | `closed-if` (union of assumptions) |
| else all candidates `blocked` | `closed` |
| vector doesn't apply to this goal, with a reason | `n/a` |

**Goal** (OR over vectors): the same table one level up, with "enumeration done" meaning **every
catalog vector for the primitive is present** (instantiated or `n/a` with a reason).

So a goal is `closed` only when every vector was enumerated and every candidate failed a check
without relying on an assumption. That is the "fully proven and closed" property, and it is now
computed rather than asserted. Partial progress shows as counts: `open · 3/5 vectors closed, 2 of
37 write-sink candidates untested`.

### Old verdicts, mapped

| v0.2 verdict | v0.3 |
|---|---|
| reachable | goal `found` (some candidate `works`) |
| unreachable | goal `closed` |
| conditional | goal `closed-if` |
| open | goal `open`, now with the reason (which vector, which candidates) |
| contested | `disputed`, attached to the specific check |
| `reachable_from: <tier>` | the same goal at a higher tier is `found`. Goals per tier, or a tier list on the reach check |

## Vector catalog: file-write (draft)

Vectors carry CWE / CAPEC IDs so they have shared names outside this tool. Each one says what to
enumerate, which produces the candidates.

| Vector | IDs | Enumerate (candidates) | Usually decided by |
|---|---|---|---|
| **Write sinks with attacker-influenced path** | CWE-73 | every call site of a write-capable API in the consumer: `open/openat/openat2/creat/fopen/freopen`, C++ `ofstream`, `rename*`, `link*`, `symlink*`, `mkdir*`, `truncate`, `unlink*`; Windows `CreateFileW` (write access), `MoveFileExW`, `CopyFileW`, `ReplaceFileW`, `SetFileInformationByHandle` (rename / disposition), `CreateHardLinkW`, `CreateDirectoryW`, `DeleteFileW` | **control**: is the path built from attacker data? |
| **Path traversal in constructed paths** | CWE-22/23, CAPEC-126 | every site that joins a base dir with external data (IPC field, config value, archive member name: zip slip) before a file op | **control** + the containment check |
| **Link following on predictable paths** | CWE-59 (61 symlink, 62 hard link, 64/65 Windows), CAPEC-132 | every privileged create/open/chown/chmod under a directory the attacker can write (1777, Everyone:AD, …) | **effect**: O_NOFOLLOW / O_EXCL / reparse checks, `protected_*` sysctls |
| **Check-then-use race** | CWE-367, CAPEC-29 / 27 | stat/access/validate → open pairs on the same path; create-then-restrict-permissions sequences | **effect**: window size, whether the path is re-resolved |
| **Insecure temporary file** | CWE-377 / 379 | privileged temp-file creation (names, directory, flags) | **control** (predictable name) + **effect** |
| **Weak permissions on what it creates** | CWE-732 | modes / ACLs / umask on files and dirs the privileged process creates | **effect**: resulting mode vs attacker tier |
| **Indirect: attacker-set config or request names the target** | CWE-15 | config keys, request fields or planted files the privileged process reads that name a path or action | **reach** (can the attacker write that input?) + **control** |
| **Delegated write via privileged helper / IPC** | — | IPC message types and helper command-line flags that cause a write | **reach** + **control** |

Every goal of primitive `file-write` gets all eight vectors. A vector that can't apply (no
constructed paths at all) is `n/a` with a one-line reason, so the denominator stays honest.

Catalogs for the other primitives (`file-read`, `perm-change`, `code-exec`, `mem-safety`,
`integrity`, `control`, `dos`) follow the same shape; `docs/closure-checklists.md` already holds
most of their content and becomes the catalog source.

## How an agent works a goal

1. **Instantiate** the catalog vectors for the goal (`ledger.py vectors <goal-id>`, future).
2. **Enumerate** each vector. For write sinks this is mechanical with pyghidra-mcp: list the
   consumer's imports, filter to the catalog's sink names, take every xref to each. Each call site
   becomes a candidate, so a 37-site binary gets 37 candidates. Record the enumeration itself (tool,
   command, count, date) on the vector, so "enumeration done" is checkable.
3. **Triage cheapest check first.** Most sites fail **control** at a glance (constant root-owned
   path), which blocks them without ever working out reach.
4. **Work the survivors**: reach, then effect, with evidence on each check.
5. The tool computes candidate → vector → goal and shows what is left.

Steps 2–3 are exactly the high-volume, mechanical work agents are good at, and they produce the
code-path-level record that subsystem notes never had.

## Records (sketch)

Goals and vectors stay as files; candidates live inside their vector file, because there can be
dozens and they're small.

```yaml
# ledger/goals/G-L004-spool-dir-file-write.md
id: G-L004
type: goal
surface: S-L002
primitive: file-write
attacker: unpriv
reach_tier: root
# status computed by ledger.py; never written by hand
```

```yaml
# ledger/vectors/V-L011-g-l004-link-following.md
id: V-L011
type: vector
goal: G-L004
catalog: file-write/link-following      # CWE-59
enumeration:
  method: "pyghidra-mcp xrefs to open/openat/fopen/creat/chown/chmod; kept sites whose path is under spool/"
  program: acmed-1a2b3c
  count: 3
  date: 2026-12-02
  output: ledger/evidence/V-L011/20261202T101500Z_xrefs.txt
candidates:
  - id: V-L011.1
    site: "acmed-1a2b3c:FUN_00403c10"
    what: "fopen(spool/<pid>.tmp, \"w\")"
    checks:
      reach:   {result: holds, level: saved, evidence: [ledger/evidence/V-L011/…_spool_poc.sh.txt]}
      control: {result: holds, level: static, note: "pid predictable; dir 1777"}
      effect:  {result: fails-if, depends_on: [A-L001], level: observed,
                note: "no O_NOFOLLOW; kernel refused follow with protected_symlinks=1"}
  - id: V-L011.2
    site: "acmed-1a2b3c:FUN_00403d80"
    what: "rename(spool/<pid>.tmp → spool/<pid>.job)"
    checks:
      control: {result: fails, level: static, note: "both names built from own pid, renameat with dirfd"}
  - id: V-L011.3
    site: "acmed-1a2b3c:FUN_00404210"
    what: "unlink on cleanup"
    checks: {}
```

That vector computes to `open` (V-L011.3 untested). Once .3 is blocked it becomes `closed-if
A-L001`, and so does the goal if the other seven vectors close cleanly.

## What it does to the views

The "missing column" is the vector. The drill-down map becomes:
**service → surface → goal → vector → candidate**. Each level shows computed status plus counts,
and opens on click. Outcome tiers (root, SYSTEM, tenant) are labels on goals, so many-to-one
convergence happens only at the very end, if it's shown at all. See the sketch in the chat that
introduced this file; it will move into `docs/visualization.md` once agreed.

## Conditions: guards, requirements, preconditions (added in implementation)

The first sketch had one `depends_on` list for "if A-L001". That word did two jobs that fail in
opposite directions:

| | guard: "blocked if" | requirement: "works if" | precondition: `needs` |
|---|---|---|---|
| what | a fact about the target that makes a check fail | a fact about the target a check needs | something the attacker must already have |
| if wrong | false closure | false finding | false finding ("assume creds") |
| proven by | observing it **and** showing it applies here | observing it | a tier, or another goal on the map that is found |

So facts gained `scope`, `applies_when`, `evidence_level` and `controlled_by`, and `needs` only
accepts links (`tier:X`, a goal, a candidate). A fact scoped to one program can't close a candidate
in another. A host-wide fact like `fs.protected_symlinks` must say per candidate whether it applies:
the sysctl only covers links in sticky world-writable directories.

## Decisions taken (were open questions)

Provisional; revisit after the next real engagement.

1. **Names:** goal / vector / candidate / check, with CWE and CAPEC IDs on vectors. Facts stay in
   `assumptions/` with `type: assumption` so v0.2 ledgers keep loading.
2. **Tiers:** a goal per tier (`attacker:` on the vector). A dtuser→root tail is its own goal; at the
   unpriv goal, the candidate carries `needs: tier:dtuser` and shows as blocked there.
3. **Candidates live inside vector files.**
4. **Catalog:** `catalog.yaml` in this repo, versioned. Engagements add with `catalog_add:` in
   `ledger.yaml`. They can't remove: a vector that doesn't apply gets a record with
   `applicable: false` and a reason.
5. **`needs` is strict:** free text is a schema error.

## Background

The structure is standard attack-tree work. The completeness rule borrows from assurance cases.

- Schneier, "Attack Trees", Dr. Dobb's Journal, 1999: AND/OR decomposition, values at the leaves
  computed upward. He also notes the trees are only as complete as their author.
- Mauw & Oostdijk, "Foundations of Attack Trees", ICISC 2005: formal semantics. Our roll-up tables
  play that role.
- Kordy, Mauw, Radomirović & Schweitzer, attack–defense trees (FAST 2010; J. Logic & Computation
  2014): defence nodes at any level, here guards on checks. Their ADTool does bottom-up evaluation.
- Moore, Ellison & Linger, "Attack Modeling for Information Security and Survivability", SEI
  CMU/SEI-2001-TN-001: reusable attack patterns as subtrees, the idea behind the vector catalog.
  CAPEC's meta / standard / detailed patterns follow the same line.
- Templeton & Levitt, "A Requires/Provides Model for Computer Attacks", NSPW 2000, and Ou,
  Govindavajhala & Appel, "MulVAL", USENIX Security 2005: a step's preconditions must be satisfied
  by observed facts or by another step's results. That is the `needs` rule.
- Goodenough, Weinstock & Klein, eliminative argumentation (SEI, 2012/2015), and Bloomfield,
  Netkachova & Rushby, Assurance 2.0 defeaters: confidence comes from eliminating each way the claim
  could be false. That is "closed = every catalog vector enumerated and blocked".

Not taken from any of these, and so unvalidated:
- the three fixed checks;
- `fails-if` carried up the tree;
- "enumeration complete" as recorded tool output;
- the evidence-level rule that `asserted` never decides a check.

