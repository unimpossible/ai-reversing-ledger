---
id: V-L005
type: vector
title: Spool write → /etc/ld.so.preload → root code exec
platform: linux
surface: S-L002
primitive: code-exec
vector: search-path
attacker: unpriv
candidates:
  - id: c1
    title: Use the spool write to create /etc/ld.so.preload
    checks:
      reach: {result: holds, evidence_level: code, needs: ["S-L002:file-write@unpriv"]}
      control: {result: holds, evidence_level: code}
      effect: {result: holds, evidence_level: code, note: any preloaded library runs in the next root process}
author: agent-d
status: draft
---
Holds on paper, but only if the attacker already has a spool write. That goal is not found, so
the build marks this candidate `unproven` instead of reporting a code-exec finding.
