# Ledger schema

Ledger format **v0.3**. The definitive list of record types, fields and allowed values is
[`schema.yaml`](../schema.yaml) at the repo root. `ledger.py` validates every record against it, the
viewer takes its dropdowns from it, and the reference at the bottom of this page is generated from it.
To add a field or a value, change `schema.yaml` and run `python ledger.py schema --write-docs`.

For agents:
- `python ledger.py schema [vector|fact|surface|sweep]` prints what a record may contain,
  with every allowed value and this engagement's tiers and vector keys (add `--root <ledger>`).
- `python ledger.py check <file>...` validates files as you write them.
- `python ledger.py build` adds the rules that span records.

The reasons behind the model are in [design/model.md](design/model.md). IDs and file
names follow [naming.md](naming.md).

## The model

An engagement ledger is a folder of small markdown files. Each starts with YAML frontmatter that the
tool reads; the body below it is free text (markdown) for people and agents.

```
Program            the binary or service that owns a surface      surface `program:` or `consumer:`
└ Surface          S-L001   surfaces/
  └ Goal           surface × primitive × attacker tier                computed, no file
    └ Vector       one entry of catalog.yaml for that goal            vectors/V-L001-*.md
      └ Candidate  one concrete case found by enumerating it          inside the vector file
        └ Check    reach / control / effect, all three must hold      inside the candidate
Fact               F-L001   something true or false about the target  facts/
Sweep              SW-L001  one enumeration run and what it covered   sweeps/
```

You write surfaces, sweeps, vectors (with their candidates and checks) and facts. `ledger.py build`
computes every status above the checks, so nobody types "closed".

**Tiers** are per engagement: `tiers:` in `ledger.yaml` maps each name to a **foothold** (where that
attacker starts), lowest privilege first:

```yaml
tiers:
  network: network-peer
  app-visitor: app-visitor
  agent-token: credential-holder
  unpriv: local-user
  container-root: container
  svc: service-account
positions_out:
  vendor: out of the programme's scope
```

The footholds are the full list of starting positions, on the host, on the network and in the cloud. Every
engagement accounts for all of them: a tier, or a reason under `positions_out`. `build` warns about any that
has neither, and REVIEW.md's "Starting positions" table (the viewer's **Positions**) shows what's been found,
tried and only listed from each one. This is the check that a whole direction wasn't forgotten, which
enumerating surfaces on one machine can't tell you.

Order matters: a `needs: tier:X` above the vector's `attacker` blocks the candidate at that tier. Keep
positions apart when they can do different things. "In a container" hides whether the attacker is root
there, which decides most container questions.

**What the attacker gets** (`gain`) follows from the primitive, so nobody types it: code-exec,
file-write, perm-change and mem-safety are `escalate`; file-read is `disclose`; integrity is `forge`;
control is `unauth-access`; dos is `crash`. Privilege escalation and "unauthenticated" are answers to
different questions: the second can mean an attacker with no account (footholds `network-peer`, `app-visitor`, `on-path`,
`internet`) or an interface that doesn't check its caller (gain `unauth-access`). **Vector keys** come
from [`catalog.yaml`](../catalog.yaml), plus any `catalog_add:` in `ledger.yaml`. Everything else is
fixed by `schema.yaml`.

Strictness is deliberate: unknown fields, misspelt values and free-text preconditions are errors, so
records written by different agents mean the same thing.

## Example vector

```yaml
---
id: V-L003
type: vector
title: Symlink at spool/<pid>.tmp
platform: linux
surface: S-L002
primitive: file-write
vector: link-following
attacker: unpriv
enumeration:
  complete: true
  method: "xrefs to O_CREAT opens with a spool/ path"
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
          - {fact: F-L001, applies: "yes", why: "spool/ is 1777 root-owned, link is attacker-owned"}
evidence: {docs: ["notes/spool.md#Writer"], scripts: ["staging/spool_probe.sh"]}
author: agent-a
status: draft
---
```

Set `applicable: false` with a `reason` instead of candidates when a catalog vector can't apply
here at all. That's how a vector is skipped: visibly.

## Conditions on a check

| key | meaning | if it's wrong |
|---|---|---|
| `guards: [{fact, applies, why}]` | the check **fails because of** this fact ("blocked if") | a real bug is closed |
| `requires: [A-…]` | the check **holds only if** this fact is true ("works if") | an impossible chain is reported |
| `needs: [...]` | what the **attacker** must already have | the "assume creds" problem |

Guards listed on one check are alternatives: any one that applies blocks it. If two guards each stop
a *different* variant (a symlink versus a pre-planted hardlink), those are two candidates.

`needs` accepts only `tier:<tier>`, a goal (`S-L005:file-write@unpriv`) or a candidate (`V-L010#c1`).
A capability nobody has shown can't hide in a sentence: it either points at something on the map, or
the candidate can't be a finding.

Facts are about the **target**, never the attacker. "Attacker is in the docker group" is a tier.
A `program` or `call-site` fact can only be cited by a vector of that program. A `host` fact with
`applies_when` must be cited with `applies: "yes"` or `"no"` and a `why`: a host setting isn't a
property of a binary, and it only covers the cases its `applies_when` describes.

`controlled_by` says who can change a fact, and the build groups that into who **decides** it: `product`
(vendor, build), `os` (os-default) or `admin` (product-config, customer-config). For anything the
product doesn't decide, `on_default_install` says which way it is before anyone changes it. "An admin
could turn it off" and "it's off out of the box" are different findings. From these the build works out,
per candidate, what the status depends on and whether it would be the same on a default install.

## Follow-ups and review stamps

Any vector, candidate, fact or surface can carry `followups`. `build` collects them into
`build/TODO.md`, and the viewer lists them under To-do. A check changed by a person carries `by:`
and `date:`. `unconditional: true` on a failing check means it fails on its own account even though
guards are also cited.

## How statuses are computed

Candidate, first match wins:
1. any check `disputed` → `disputed`
2. `needs: tier:X` above the vector's tier → `blocked` ("needs X")
3. any check `fails` with no applying guard, with `observed`, `code` or `documented` evidence → `blocked`
4. any check `fails` because of an applying guard, or with `inferred` evidence → `blocked-if`
5. any check `untested` or missing → `untested`
6. all hold, but a `needs` goal or candidate isn't found → `unproven`
7. all hold with `requires`, or a `needs` that is only `found-if` → `works-if`
8. otherwise `works`

`asserted` evidence decides nothing: an asserted `holds` or `fails` counts as `untested`. A `fails`
whose cited guards are all `applies: no`, out of scope or false counts as `untested`, unless the
check sets `unconditional: true`.

Vector: any `works` → `found`; any `works-if` → `found-if`; any `disputed` → `disputed`; any
`untested` or `unproven` → `open`; enumeration not `complete` → `open`; any `blocked-if` →
`closed-if`; otherwise `closed`.

Goal: every catalog vector for its primitive is a row; a row with no record is **not started** and
counts as `open`. The goal takes the most attacker-favourable row (found > found-if > disputed >
open > closed-if > closed); `n/a` rows are skipped.

`build` also flips each fact, one at a time, and records which candidates, vectors and goals change.
That's the "what if" in REVIEW.md and in the viewer.

## Rules that span records

Checked by `ledger.py build`, on top of the field checks:
1. A vector's `surface`, and every guard, `requires` and `needs` reference, must exist; guards and
   `requires` must point at facts.
2. A `program` or `call-site` fact can't be cited by a vector of another program; a fact for one
   platform can't guard another's.
3. A guard citing a fact that has `applies_when` should say `applies: "yes"` or `"no"` (warning).
4. `needs` tiers must be in `tiers:`; goal references must name an existing surface.
5. Candidate ids are unique within a vector.
6. `status: verified` needs `verified_by`, different from `author`.
7. IDs, folders and file names follow naming.md.
8. A fact the product doesn't decide should say `on_default_install` (warning).
9. A verified vector whose `build.agent` doesn't mention `current_builds` for its platform is
   flagged for re-check (warning).

## Accounting for notes and scripts

`paths.docs` and `paths.staging` in `ledger.yaml` list **every** folder with notes or scripts, reports
and PoC packages included. `build` lists each file in them that no record names and no
`evidence-for:` header ties to a record. Settle those in `ledger/sources.yaml`:

```yaml
staging/shm_*: {records: [S-L008]}                 # globs from the engagement folder
staging/find_va.sh: {note: maps strings to addresses for the decompiler}
```

This shows that somebody placed each file, not that every idea in it was recorded. A script with no saved
output is an `untested` candidate, whatever its comments expect.

## Build outputs

- `REVIEW.md`: the reviewer queue (goals, preconditions not on the map, closures resting on weak
  facts, guards cited where they don't apply, what flips if a fact is wrong, naming).
- `TODO.md`: every follow-up, Next / Later / Done.
- `ledger.json`: everything the viewer needs, with computed statuses. It holds undisclosed findings,
  so keep it local.
- `schema.json`: the JSON Schema resolved for this engagement (its tiers and vector keys), for
  editors and tools.
- `ezcov/` (with `--ranges`): functions cited by vectors, per program and status, for Cartographer.

## Reference

<!-- generated from schema.yaml by `python ledger.py schema --write-docs`; edit schema.yaml, not this block -->

### Values

#### `platform`

Where the target runs. `any` for both or neither.

`linux` · `windows` · `macos` · `android` · `ios` · `any`

#### `primitive`

What the attacker gets. A goal is surface × primitive × attacker tier.

`file-write` · `file-read` · `perm-change` · `code-exec` · `mem-safety` · `integrity` · `control` · `dos`

#### `gain`

Kind of finding, computed from the goal's primitive. The map filters on it.

| value | meaning |
|---|---|
| `escalate` | privilege escalation: run code, write, or corrupt memory as something more privileged |
| `disclose` | read what the attacker shouldn't |
| `forge` | feed false data into something that trusts it |
| `unauth-access` | use an interface that should have checked who is calling |
| `crash` | stop or exhaust a component |

#### `foothold`

Every position an attacker can start from. Each tier in ledger.yaml maps to one. A position with no tier and no reason under `positions_out` is reported, so none is skipped silently.

| value | meaning |
|---|---|
| `local-user` | an ordinary account on the host |
| `container` | code already running inside a container on the host |
| `service-account` | the product's own service account on the host |
| `admin` | root, Administrator, or equivalent on the host |
| `network-peer` | another machine that can send packets to the host; no account |
| `app-visitor` | someone using an app the product instruments, so their requests pass through its hooks; no account on the host |
| `on-path` | someone between the product and its cloud (network, proxy, DNS) |
| `internet` | anyone, against the cloud's public endpoints; no account |
| `credential-holder` | someone who has the product's own token or key, but no host |
| `tenant-user` | an ordinary login in the customer's cloud tenant |
| `tenant-admin` | someone who configures the customer's cloud tenant |
| `other-tenant` | a customer of the same cloud, from a different tenant |
| `vendor` | the vendor's cloud, update service or relay, acting maliciously or compromised |

#### `record_status`

Review state of a record (who has looked at it), separate from what it shows.

`draft` · `proposed` · `verified` · `reopened` · `superseded`

#### `check_result`

What a check found. The candidate's status is computed from its three checks.

| value | meaning |
|---|---|
| `holds` | this step works for the attacker |
| `fails` | this step doesn't work (say why; cite a guard if a fact is the reason) |
| `untested` | nobody has shown either way |
| `disputed` | two records or people disagree; cite both |

#### `evidence_level`

How the result or fact is known, strongest first. `asserted` never decides a check.

| value | meaning |
|---|---|
| `observed` | seen on the target, output saved |
| `code` | read in this binary (decompiled, disassembled) |
| `documented` | vendor docs, man pages or shipped defaults |
| `inferred` | from another build or platform, or an indirect signal |
| `asserted` | judgement with no evidence; counts as untested |

#### `scope`

How far a fact reaches. Program and call-site facts can't protect another program.

| value | meaning |
|---|---|
| `host` | a setting of the whole machine (sysctl, OS default); say per candidate whether it applies |
| `program` | true of one binary |
| `call-site` | true of one place in one binary (give function) |
| `build` | true of some builds only (use `currently`) |

#### `controlled_by`

Who can change the fact. Anything not `vendor` or `build` may differ on a customer's machine.

| value | meaning |
|---|---|
| `vendor` | fixed in the product's code or signing |
| `build` | differs between builds of the product |
| `os-default` | the operating system's default; an admin rarely changes it |
| `product-config` | a product setting an admin can change |
| `customer-config` | the customer's own choice (container runtime, hardening, layout) |

#### `decided_by`

Who decides whether a fact holds, computed from controlled_by.

| value | meaning |
|---|---|
| `product` | built into the product, so the same on every install of that build |
| `os` | the operating system's default, so it varies by distribution or version |
| `admin` | a setting someone on site can change |

#### `on_default_install`

Is the fact true on a default install, before anyone changes a setting?

`True` · `False` · `unknown`

#### `applies`

Whether a cited guard covers this candidate.

`yes` · `no` · `unknown`

#### `currently`

Is the fact true on the current build / host? `false` marks a stale finding or a removed guard.

`True` · `False` · `unknown`

#### `surface_class`

Kind of thing the attacker touches.

`socket` · `port` · `pipe` · `shm` · `writable-dir` · `writable-file` · `exec-binary` · `parsed-input` · `crash-handler` · `kernel-device` · `mount` · `registry` · `service` · `ipc-other` · `outbound-channel` (a connection the product opens, such as agent to cloud) · `update-channel` (how new versions or content reach the host) · `pushed-config` (settings, commands or code the cloud sends down to the host) · `cloud-endpoint` (an API or console in the cloud, or a relay in front of it)

#### `sweep_class`

The enumeration that finds surfaces of this kind (commands in docs/sweep-classes.md).

`file-caps` · `setuid-setgid` · `process-caps` · `world-writable-in-tree` · `paths-outside-tree` · `files-read-by-privileged-procs` · `tmp-files` · `unix-sockets-in-tree` · `unix-listeners-by-name` · `abstract-unix-sockets` · `tcp-udp-listeners-by-name` · `sysv-ipc` · `posix-shm` · `mqueue` · `watchdog-pipes` · `dbus` · `netlink` · `core-pattern` · `ld-so-preload` · `init-systemd-cron` · `ebpf-progs` · `container-injection-mounts` · `exec-classification-inputs` · `config-dir-perms` · `sdk-endpoint` · `fs-acl-programdata` · `fs-acl-programfiles` · `service-config` · `named-pipes-by-name` · `tcp-udp-listeners` · `alpc-ports` · `named-sections-object-manager` · `device-objects` · `registry-acl` · `scheduled-tasks` · `com-servers` · `dll-search-order` · `wer-crash-handlers` · `captured-traffic` · `tailed-log-files` · `plugin-interpreters` · `outbound-connections` · `pushed-commands` · `in-process-request-hooks` · `cloud-endpoints`

#### `vector` keys (catalog.yaml)

Allowed `vector:` values per primitive. Engagements can add with `catalog_add:` in ledger.yaml.

- **file-write**: `write-sinks` · `path-traversal` · `link-following` · `toctou` · `temp-file` · `create-permissions` · `indirect-config` · `delegated-write`
- **file-read**: `read-sinks` · `path-traversal` · `link-following` · `toctou` · `output-leak`
- **perm-change**: `chmod-chown-sinks` · `link-following` · `toctou` · `default-permissions`
- **code-exec**: `command-injection` · `search-path` · `config-exec` · `privileged-helper` · `handler-dispatch`
- **mem-safety**: `parser-input` · `integer-arithmetic` · `bounds` · `lifetime`
- **integrity**: `unauth-ingest` · `identity-spoof` · `shared-state` · `transport-trust` · `signature-check`
- **control**: `missing-auth` · `weak-acl` · `exposed-dispatch` · `pushed-command` · `credential-scope` · `redirect`
- **dos**: `crash` · `resource-exhaustion` · `state-poisoning`

### Records

#### Vector (`type: vector`)

One catalog entry worked for one goal (surface × primitive × attacker). Holds the enumeration and its candidates. File: vectors/V-<P>NNN-<slug>.md

| field | type | | description |
|---|---|---|---|
| `id` | string | required |  |
| `type` | `vector` | required |  |
| `title` | string | required |  |
| `platform` | [platform](#platform) | required |  |
| `surface` | `surface_id` | required |  |
| `primitive` | [primitive](#primitive) | required |  |
| `vector` | string | required | a key from catalog.yaml for this primitive |
| `attacker` | `tier` | required | Attacker tier: a name from `tiers:` in ledger.yaml, lowest privilege first. Each name maps to a foothold there. |
| `program` | string |  | the binary this vector is about; defaults to the surface's program |
| `applicable` | boolean |  | false = this catalog vector can't apply here (give reason) |
| `reason` | string |  |  |
| `enumeration` | [enumeration](#enumeration) |  |  |
| `candidates` | list of [candidate](#candidate) |  |  |
| `evidence` | [evidence](#evidence) |  |  |
| `followups` | list of [followup](#followup) |  |  |
| `author` | `name` |  | Who did it (agent or person). |
| `verified_by` | `name` or null |  |  |
| `status` | [record_status](#record_status) |  |  |
| `added` | `date` |  | ISO date, YYYY-MM-DD. |
| `build` | object |  | the build the work was done on; a verified vector on another build than ledger.yaml current_builds is flagged |

#### Fact (`type: fact`)

Something true or false about the target that checks rest on (never about the attacker). File: facts/F-<P>NNN-<slug>.md

| field | type | | description |
|---|---|---|---|
| `id` | `fact_id` | required |  |
| `type` | `fact` | required |  |
| `title` | string | required |  |
| `platform` | [platform](#platform) | required |  |
| `scope` | [scope](#scope) |  |  |
| `program` | string |  |  |
| `function` | string |  |  |
| `applies_when` | string |  | the cases it covers; candidates citing it must say yes or no |
| `evidence_level` | [evidence_level](#evidence_level) |  |  |
| `controlled_by` | [controlled_by](#controlled_by) |  |  |
| `currently` | [currently](#currently) |  |  |
| `on_default_install` | [on_default_install](#on_default_install) |  |  |
| `observed` | string |  | where and when it was seen |
| `breaks_if` | string |  | what would make it false |
| `note` | string |  |  |
| `followups` | list of [followup](#followup) |  |  |

#### Surface (`type: surface`)

Something an attacker can touch. File: surfaces/S-<P>NNN-<slug>.md

| field | type | | description |
|---|---|---|---|
| `id` | `surface_id` | required |  |
| `type` | `surface` | required |  |
| `title` | string | required |  |
| `platform` | [platform](#platform) | required |  |
| `class` | [surface_class](#surface_class) | required |  |
| `sweep_class` | [sweep_class](#sweep_class) | required |  |
| `program` | string |  | the program that owns or consumes it (the map's top level) |
| `consumer` | string |  |  |
| `consumer_priv` | string |  |  |
| `access` | string |  | who can reach it, e.g. srwxrwxrwx dtuser:dtuser |
| `discovered_by` | `sweep_id` or string |  |  |
| `note` | string |  |  |
| `followups` | list of [followup](#followup) |  |  |

#### Sweep (`type: sweep`)

One enumeration run and what it covered. File: sweeps/SW-<P>NNN-<slug>.md

| field | type | | description |
|---|---|---|---|
| `id` | `sweep_id` | required |  |
| `type` | `sweep` | required |  |
| `title` | string | required |  |
| `platform` | [platform](#platform) | required |  |
| `date` | `date` |  | ISO date, YYYY-MM-DD. |
| `build` | any |  |  |
| `script` | string |  |  |
| `classes_covered` | list of [sweep_class](#sweep_class) |  |  |
| `classes_missing` | list of [sweep_class](#sweep_class) |  |  |
| `truncated` | boolean |  |  |
| `output_saved` | boolean or string |  |  |
| `note` | string |  |  |
| `followups` | list of [followup](#followup) |  |  |

### Parts

#### `source_entry`

Accounts for a note or script that no record cites by name. Keys in ledger/sources.yaml are paths from the engagement folder (globs allowed). Say which records cover it, or why nothing does.

| field | type | | description |
|---|---|---|---|
| `records` | list of string |  |  |
| `note` | string |  |  |

#### `followup`

Work left for the next person. `build/TODO.md` collects them.

| field | type | | description |
|---|---|---|---|
| `text` | string | required | what needs doing (markdown) |
| `next` | boolean |  | put it at the top of the to-do list |
| `done` | boolean |  |  |
| `by` | `name` |  | Who did it (agent or person). |
| `added` | `date` |  | ISO date, YYYY-MM-DD. |
| `done_on` | `date` |  | ISO date, YYYY-MM-DD. |

#### `evidence`

What backs the record. Files are relative to the engagement folder.

| field | type | | description |
|---|---|---|---|
| `docs` | list of `doc_ref` |  |  |
| `scripts` | list of `doc_ref` |  |  |
| `outputs` | list of `doc_ref` |  |  |
| `functions` | list of `function_ref` |  |  |
| `sweep` | `sweep_id` |  |  |

#### `guard`

A fact that makes a check fail ("blocked if"). Guards on one check are alternatives.

| field | type | | description |
|---|---|---|---|
| `fact` | `fact_id` | required |  |
| `applies` | [applies](#applies) | required |  |
| `why` | string |  | why it does or doesn't cover this case (required when applies is no) |

#### `check`

One of reach / control / effect. All three must hold for a candidate to work.

| field | type | | description |
|---|---|---|---|
| `result` | [check_result](#check_result) | required |  |
| `evidence_level` | [evidence_level](#evidence_level) |  |  |
| `note` | string |  | what was done and seen (markdown) |
| `guards` | list of [guard](#guard) |  |  |
| `requires` | list of `fact_id` |  | Facts this check needs to hold ("works if"). |
| `needs` | list of `needs_ref` |  | What the attacker must already have. |
| `unconditional` | boolean |  | fails on its own account even though guards are also cited |
| `by` | `name` |  | set when a person reviewed or changed this check |
| `date` | `date` |  | ISO date, YYYY-MM-DD. |

#### `candidate`

One concrete case found by enumerating the vector.

| field | type | | description |
|---|---|---|---|
| `id` | string | required |  |
| `title` | string |  |  |
| `where` | `function_ref` or null |  |  |
| `checks` | object | required |  |
| `followups` | list of [followup](#followup) |  |  |

#### `enumeration`

How the candidates were found. Blocked candidates close a vector only when complete is true.

| field | type | | description |
|---|---|---|---|
| `complete` | boolean |  | true only if the method covers every case |
| `method` | string |  | e.g. xrefs to open/fopen/ofstream from the handler; full strace of the operation |
| `gaps` | list of string |  |  |
| `sinks` | list of `function_ref` |  |  |
| `docs` | list of `doc_ref` |  |  |
| `note` | string |  |  |
| `by` | `name` |  | Who did it (agent or person). |
| `date` | `date` |  | ISO date, YYYY-MM-DD. |

### Forms

| name | form |
|---|---|
| `tier` | Attacker tier: a name from `tiers:` in ledger.yaml, lowest privilege first. Each name maps to a foothold there. `^[a-z][a-z0-9-]*$` |
| `date` | ISO date, YYYY-MM-DD. `^\d{4}-\d{2}-\d{2}` |
| `fact_id` |  `^F-[LWMAIX]\d{3}$` |
| `surface_id` |  `^S-[LWMAIX]\d{3}$` |
| `sweep_id` |  `^SW-[LWMAIX]\d{3}$` |
| `function_ref` | <program>:<FUN_addr \| 0xaddr \| Symbol>, program named as in pyghidra-mcp (<file>-<6 hex of sha1>). `^[^\s:]+:(FUN_[0-9a-fA-F]+\|0x[0-9a-fA-F]+\|[A-Za-z_][\w:~<>]*)$` |
| `doc_ref` | A file relative to the engagement folder, optionally `#Heading` (copied exactly) or `: 'exact phrase'`. `^[^#\s][^#]*?\.[A-Za-z0-9]+(#.+\|: .+)?$` |
| `needs_ref` | An attacker precondition: tier:<tier>, a goal <S-id>:<primitive>@<tier>, or a candidate <V-id>#c<N>. Never free text. `^(tier:[a-z][a-z0-9-]*\|S-[LWMAIX]\d{3}:[a-z-]+@[a-z][a-z0-9-]*\|V-[LWMAIX]\d{3}#c\d+)$` |

<!-- end generated -->
