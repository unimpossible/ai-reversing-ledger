---
id: C-L001
type: claim
title: Any local user drives acmed control commands over the 0666 socket
surface: S-L001
primitive: control
platform: linux
attacker: unpriv
reach: root daemon control plane
verdict: reachable
depends_on: []
build: {agent: "acmed 2.4.1", binaries: [acmed-1a2b3c]}
checked: []
gaps: []
evidence:
  docs: [notes/ipc/2026-12-01_control-socket.md]
  scripts: [staging/sock_probe.sh]
  functions: ["acmed-1a2b3c:FUN_00401a30"]
author: agent-a
verified_by: agent-b
status: verified
---
# C-L001
agent-b re-ran sock_probe.sh on 2.4.1 and saw the log-level change.
