---
id: V-L006
type: vector
title: Symlink in acme-helper's cache dir
platform: linux
surface: S-L005
primitive: file-write
vector: link-following
attacker: svc-user
enumeration: {complete: true, method: "xrefs to open() in acme-helper with a cache/ path: 1"}
candidates:
  - id: c1
    title: Plant cache/index → /etc/passwd before acme-helper rewrites it
    where: acme-helper-4d5e6f:FUN_00402210
    checks:
      reach: {result: holds, evidence_level: observed, note: helper rewrites cache/index every 60 s}
      control: {result: holds, evidence_level: observed}
      effect:
        result: holds
        evidence_level: observed
        guards: [{fact: A-L001, applies: "no", why: "cache/ is 0775 root:acme, not sticky world-writable, so the kernel follows the link"}]
author: agent-b
status: draft
---
Same host, same sysctl, different binary: protected_symlinks does not protect this directory.
