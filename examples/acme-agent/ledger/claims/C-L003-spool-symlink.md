---
id: C-L003
type: claim
title: Spool file symlink → root-owned file write
surface: S-L002
primitive: file-write
platform: linux
attacker: unpriv
reach: root
verdict: conditional
depends_on: [A-L001]
build: {agent: "acmed 2.4.1"}
checked: ["writer opens spool/<pid>.tmp with O_CREAT|O_WRONLY, no O_NOFOLLOW", "kernel refused follow on test VM"]
gaps: []
evidence: {functions: ["acmed-1a2b3c:FUN_00403c10"]}
author: agent-a
verified_by: null
status: draft
---
A real code defect that only host config blocks; it reopens on any host with protected_symlinks=0.
