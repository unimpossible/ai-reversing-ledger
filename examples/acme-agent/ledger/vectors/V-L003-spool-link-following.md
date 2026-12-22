---
id: V-L003
type: vector
title: Symlink at spool/<pid>.tmp
platform: linux
surface: S-L002
primitive: file-write
vector: link-following
attacker: unpriv
enumeration: {complete: true, method: "one writer: FUN_00403c10 (only O_CREAT xref with a spool/ path)"}
candidates:
  - id: c1
    title: Plant spool/<pid>.tmp → /etc/cron.d/x before acmed opens it
    where: acmed-1a2b3c:FUN_00403c10
    checks:
      reach: {result: holds, evidence_level: observed}
      control: {result: holds, evidence_level: code, note: pid is predictable}
      effect:
        result: fails
        evidence_level: observed
        note: O_CREAT|O_WRONLY, no O_NOFOLLOW; kernel refused the follow on the test VM
        guards: [{fact: F-L001, applies: "yes", why: "spool/ is 1777 root-owned and the link is attacker-owned"}]
author: agent-a
status: draft
---
A real code defect that only host config blocks. Toggle F-L001 off in the viewer to see it reopen.
