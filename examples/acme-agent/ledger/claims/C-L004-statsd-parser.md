---
id: C-L004
type: claim
title: statsd line parser memory safety
surface: S-L003
primitive: mem-safety
platform: linux
attacker: unpriv
reach: svc-user
verdict: open
depends_on: []
checked: ["10 min random fuzz, no crash"]
gaps: ["fuzz-only negative; no bounds review of the tag parser"]
evidence: {}
author: agent-c
verified_by: null
status: draft
---
