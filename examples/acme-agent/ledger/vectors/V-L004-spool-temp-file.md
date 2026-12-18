---
id: V-L004
type: vector
title: Predictable spool temp file without O_EXCL
platform: linux
surface: S-L002
primitive: file-write
vector: temp-file
attacker: unpriv
candidates:
  - id: c1
    title: Pre-create spool/<pid>.tmp as a regular file
    checks:
      reach: {result: holds, evidence_level: code}
      effect: {result: untested}
author: agent-c
status: draft
---
