# Templates

Prefer `ledger.py new <claim|surface|assumption|sweep> --platform <p> --title "<title>"`: it takes
the next free ID and writes the file with a standard name (see [`naming.md`](naming.md)). The
templates below are for reference and for filling in by hand.

## Claim

```markdown
---
id: C-L034
type: claim
title: <surface> → <primitive> (one line, what is claimed)
surface: S-L008
primitive: file-write        # file-write | file-read | perm-change | code-exec | mem-safety | integrity | control | dos
platform: linux
attacker: unpriv             # tier from ledger.yaml
reach: root-equivalent       # what the attacker ends up with or acts as
verdict: open                # reachable | unreachable | conditional | open | contested
reachable_from: null         # higher tier that can reach it, if unreachable from `attacker`
trigger: {verdict: open, note: ""}
effect:  {verdict: open, note: ""}
depends_on: []               # A-* ids
build: {agent: "2.4.1", binaries: [acmed-1a2b3c]}
checked: []                  # required for unreachable: each way in you accounted for
gaps: []                     # what you did not check; reviewers start here
evidence:
  docs: []                   # path#section
  scripts: []                # staging/... paths
  functions: []              # <ghidra-program>:<FUN_addr or 0xaddr>
  outputs: []                # ledger/evidence/<id>/... from run_evidence.sh
  sweep: null                # SW-* this surface came from
author: <agent or human name>
verified_by: null
status: draft                # draft | proposed | verified | reopened | superseded
---

# C-L034 <title>

What you did and why the verdict follows, in a few lines. Point at the evidence; don't paste it.
```

## Surface

```markdown
---
id: S-L022
type: surface
title: <what it is, with mode/ACL>
platform: linux
class: socket                # socket | pipe | port | shm | writable-dir | writable-file | exec-binary | parsed-input | kernel-device | registry | service | crash-handler | mount
sweep_class: abstract-unix-sockets   # from docs/sweep-classes.md
consumer: <process that reads/acts on it>
consumer_priv: <uid + caps / token>
access: <mode, owner, ACL as observed>
discovered_by: SW-L002       # or "manual: <doc>"
---
```

## Assumption

```markdown
---
id: A-L014
type: assumption
title: <the condition, stated so it can be checked>
kind: host-config            # host-config | code-guard | build | default-config | environment
platform: linux
observed: "<value> on <host/build> (<date>, <how>)"
breaks_if: "<where or how it would be different>"
---
```

## Sweep

```markdown
---
id: SW-L002
type: sweep
title: <what was swept, where>
platform: linux
script: staging/surface_sweep.sh
date: 2026-12-17
build: <agent build>
classes_covered: []
classes_missing: []
truncated: false
output_saved: true           # path in body
---
```

## Script header

Name scripts `<area>_<verb>[_<detail>].<ext>` (naming.md).

```bash
#!/bin/bash
# evidence-for: C-L034
# supersedes: shm_poll_probe.sh      (omit if none)
# run as: junkuser on ubuntu24 VM, agent <build>
# success looks like: <the output line or state that proves the claim>
```
