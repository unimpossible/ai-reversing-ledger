# Ledger schema (v0.2)

Field reference for engagement ledgers. `ledger.py build` enforces the rules at the bottom.

An engagement ledger is a folder of small markdown files. Each file starts with YAML frontmatter that
`ledger.py` reads. Everything below the frontmatter is free text for people and agents.

There are four record types, each in its own folder:

IDs, file names, program names, function references and script names follow
[`naming.md`](naming.md); `ledger.py new` creates records with the right names.

| Folder | Prefix | What it is |
|---|---|---|
| `sweeps/` | `SW-` | One run of a surface-enumeration script, with the classes it covered and the ones it did **not** |
| `surfaces/` | `S-` | One entry point an attacker might touch: a socket, pipe, port, writable dir, shm segment, exec-able binary, parsed file |
| `claims/` | `C-` | One statement about a **surface × primitive** pair from a stated attacker tier: reachable, unreachable, conditional, open or contested |
| `assumptions/` | `A-` | One condition a claim leans on: a host sysctl, a guard in the code, a build fact, a config default |

A claim is the unit of work. A finding is a claim with `verdict: reachable`; a closure is a claim with
`verdict: unreachable` or `conditional`.

## Enums

### `verdict` (claims)
- `reachable`: a path from `attacker` tier to the primitive was demonstrated (live or static+live).
- `unreachable`: shown not to exist from `attacker` tier. Must list what was enumerated in `checked`.
- `conditional`: blocked **only** by one or more `depends_on` assumptions. If any assumption flips, the claim reopens.
- `open`: not resolved. Default for anything started and not finished.
- `contested`: two sources disagree. Must name both in `evidence.docs`.

`reachable_from` (optional) records a higher tier that *can* reach it, e.g. a first-line closure that is
still a service-user→root tail.

### `primitive` (claims), the grid columns
`file-write` · `file-read` · `perm-change` (chmod/chown/ACL) · `code-exec` · `mem-safety` ·
`integrity` (forged data accepted by a trusted consumer) · `control` (unauth reach to a privileged
control op / auth bypass) · `dos`

### `tier` (claim `attacker`, `reachable_from`)
Set per engagement in `ledger.yaml` → `tiers`, lowest privilege first. Default:
`unpriv` · `container-user` · `service-user` · `admin` · `cluster`. Rename `service-user` to the
product's service account if that reads better (e.g. `svc-user`); define what `unpriv` means for the
engagement in its `AGENTS.md`.

### `status` (claims), the review state, separate from the verdict
- `draft`: extracted or written, nobody has checked it.
- `proposed`: the author stands behind it and asks for review.
- `verified`: a **different** reviewer (`verified_by` ≠ `author`) checked the evidence and the `checked` list.
- `reopened`: was verified, then an assumption flipped, a build changed or new evidence arrived.
- `superseded`: replaced by another claim (`superseded_by`).

## Claim fields

```yaml
id: C-L003
type: claim
title: spool/<pid>.tmp symlink → root-owned file write
surface: S-L002
primitive: file-write
platform: linux
attacker: unpriv
reach: root                  # what the attacker ends up with / acting as
verdict: conditional
reachable_from: null
trigger: {verdict: reachable, note: "any user can make acmed spool a job"}
effect:  {verdict: conditional, note: "O_CREAT without O_NOFOLLOW; kernel refuses the follow"}
depends_on: [A-L001]         # assumption ids only
builds_on: []                # claim ids this one chains from (e.g. a foothold claim)
build: {agent: "acmed 2.4.1", binaries: [acmed-1a2b3c]}
checked:                     # for unreachable/conditional: what was enumerated (callers, flags, paths)
  - "writer FUN_00403c10 opens spool/<pid>.tmp O_CREAT|O_WRONLY, no O_NOFOLLOW"
gaps:                        # what is NOT covered; reviewers start here
  - "other writers of spool/ not traced"
evidence:
  docs: [notes/spool/2026-12-02_writer.md#open flags]   # engagement-root relative; anchor = heading text
  scripts: [staging/spool_poc.sh]
  functions: ["acmed-1a2b3c:FUN_00403c10"]   # <program>:<address>
  outputs: [ledger/evidence/C-L003/20261202T101500Z_spool_poc.sh.txt]   # from run_evidence.sh
  sweep: SW-L001
author: agent-a
verified_by: null
status: draft
```

`trigger` and `effect` are both optional. They exist because the notes already reason this way
("dead on both trigger AND primitive"). Closing either is enough to close the claim, but recording
both stops someone re-opening the half that was never checked.

## Surface fields

```yaml
id: S-L004
type: surface
title: /var/lib/acme/spool (1777 root:root)
platform: linux              # linux | windows | macos | android | ios | any
class: writable-dir          # socket | pipe | port | shm | writable-dir | writable-file | exec-binary | parsed-input | kernel-device | registry | service | crash-handler | mount
sweep_class: world-writable-in-tree   # the sweep vocabulary class (docs/sweep-classes.md)
consumer: acmed              # process that reads/acts on it
consumer_priv: root
access: "drwxrwxrwt root:root"
discovered_by: SW-L001       # a sweep id, or "manual: <doc>"
```

## Assumption fields

```yaml
id: A-L001
type: assumption
title: fs.protected_symlinks = 1
kind: host-config            # host-config | code-guard | build | default-config | environment
platform: linux
observed: "1 on ubuntu24 test VM (live_recon 2026-05-30)"
breaks_if: "distro/kernel/admin sets 0"
```

`ledger.py` lists every claim that depends on an assumption, so "what reopens if this is false?" is
one lookup.

## Sweep fields

```yaml
id: SW-L001
type: sweep
title: Linux install-tree sweep (sweep.sh)
platform: linux
script: staging/surface_sweep.sh
date: 2026-08-17
build: 1.343.57
classes_covered: [file-caps, setuid, world-writable-in-tree, ...]
classes_missing: [sysv-ipc, posix-shm, ...]
truncated: true              # any `| head` on enumeration output
output_saved: false
```

A sweep defines the denominator. Each surface carries a `sweep_class` from the same vocabulary.
`ledger.py` lists every surface whose class no sweep on that platform covers. Those are the
sweep's blind spots: the analyst found them by hand, and the next one in that class will be missed
too. When a blind spot turns up, add the class to the sweep script and re-run it, and re-check
every closure that cited the sweep as complete.

## Rules `ledger.py` enforces
1. Every `surface`, `depends_on` and `superseded_by` reference must resolve.
2. `conditional` needs at least one `depends_on`.
3. `unreachable` needs a non-empty `checked` list.
4. `contested` needs at least two `evidence.docs`.
5. `verified` needs `verified_by` set and different from `author`.
6. A `verified` claim whose build differs from `current_builds` in `ledger.yaml` is flagged for re-check.
7. `depends_on` lists assumptions only; `builds_on` lists claims; `evidence.sweep` must be a sweep.
8. `trigger.verdict` / `effect.verdict` use the same five verdicts.
