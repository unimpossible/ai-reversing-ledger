---
id: C-L005
type: claim
title: Forged shm ring records accepted by acmed
surface: S-L004
primitive: integrity
platform: linux
attacker: unpriv
reach: root daemon state
verdict: contested
depends_on: []
checked: []
gaps: ["agent-c saw records consumed (log line); agent-d saw them dropped on 2.4.1. Settle: re-run with the record checksum fixed and watch the consumer."]
evidence:
  docs: ["notes/shm/2026-12-03_ring-consumed.md", "notes/shm/2026-12-04_ring-dropped.md"]
author: agent-c
verified_by: null
status: draft
---
