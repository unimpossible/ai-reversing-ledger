---
id: V-L007
type: vector
title: statsd line parser
platform: linux
surface: S-L003
primitive: mem-safety
vector: parser-input
attacker: unpriv
candidates:
  - id: c1
    title: Tag parser bounds
    checks:
      reach: {result: holds, evidence_level: observed}
      effect: {result: untested, note: "10 min random fuzz, no crash; no bounds review"}
author: agent-c
status: draft
---
