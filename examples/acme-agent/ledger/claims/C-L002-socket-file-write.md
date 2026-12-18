---
id: C-L002
type: claim
title: Socket commands reach a file write
surface: S-L001
primitive: file-write
platform: linux
attacker: unpriv
reach: root
verdict: unreachable
depends_on: []
build: {agent: "acmed 2.4.1", binaries: [acmed-1a2b3c]}
checked:
  - "dispatch switch 0x01-0x09 enumerated; default case logs and drops"
  - "no open/rename/chmod reachable from handlers (xrefs from each handler)"
  - "trigger: reachable (C-L001); effect: no write sink in any handler"
gaps:
  - "plugin-registered handlers (runtime table at 0x6040a0) not enumerated"
evidence:
  docs: [notes/ipc/2026-12-01_control-socket.md]
  functions: ["acmed-1a2b3c:FUN_00401a30"]
author: agent-a
verified_by: null
status: proposed
---
