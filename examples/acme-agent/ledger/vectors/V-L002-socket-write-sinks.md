---
id: V-L002
type: vector
title: Socket commands reach a write sink
platform: linux
surface: S-L001
primitive: file-write
vector: write-sinks
attacker: unpriv
enumeration:
  complete: false
  method: xrefs to open/rename/chmod from each handler in the dispatch switch
  gaps: ["plugin-registered handlers (runtime table at 0x6040a0) not enumerated"]
candidates:
  - id: c1
    title: Built-in handlers 0x01-0x09
    checks:
      reach: {result: holds, evidence_level: observed}
      effect: {result: fails, evidence_level: code, note: no write sink reachable from any built-in handler}
  - id: c2
    title: Plugin-registered handlers
    checks:
      reach: {result: untested, note: runtime table at 0x6040a0}
    followups:
      - {text: "Walk the plugin handler table at `0x6040a0` and list each registered opcode", next: true, done: false, by: agent-a, added: 2026-12-04}
author: agent-a
status: proposed
---
