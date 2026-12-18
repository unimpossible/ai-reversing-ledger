---
id: V-L001
type: vector
title: Control socket accepts commands with no authentication
platform: linux
surface: S-L001
primitive: control
vector: missing-auth
attacker: unpriv
enumeration: {complete: true, method: "dispatch switch 0x01-0x09 enumerated (FUN_00401a30)"}
candidates:
  - id: c1
    title: Log-level and status commands from any local user
    where: acmed-1a2b3c:FUN_00401a30
    checks:
      reach: {result: holds, evidence_level: observed, note: sock_probe.sh changed the log level}
      control: {result: holds, evidence_level: observed}
      effect: {result: holds, evidence_level: observed}
  - id: c2
    title: Admin commands (reload, set-plugin-dir)
    where: acmed-1a2b3c:FUN_00401c80
    checks:
      reach: {result: holds, evidence_level: observed}
      control:
        result: fails
        evidence_level: code
        guards: [{fact: A-L002, applies: "yes", why: "both admin opcodes go through FUN_00401c80"}]
evidence: {scripts: [staging/sock_probe.sh], functions: ["acmed-1a2b3c:FUN_00401a30"]}
author: agent-a
verified_by: agent-b
status: verified
---
