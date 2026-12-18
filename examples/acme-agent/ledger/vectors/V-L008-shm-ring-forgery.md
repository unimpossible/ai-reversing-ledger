---
id: V-L008
type: vector
title: Forged shm ring records
platform: linux
surface: S-L004
primitive: integrity
vector: shared-state
attacker: unpriv
candidates:
  - id: c1
    title: Write a record with a fixed checksum into the 0666 ring
    checks:
      reach: {result: holds, evidence_level: observed}
      effect: {result: disputed, note: "agent-c saw records consumed; agent-d saw them dropped on 2.4.1"}
evidence:
  docs: ["notes/shm/2026-12-03_ring-consumed.md", "notes/shm/2026-12-04_ring-dropped.md"]
author: agent-c
status: draft
---
