---
id: F-L001
type: fact
title: fs.protected_symlinks = 1
platform: linux
scope: host
applies_when: the link sits in a sticky world-writable directory, and the follower's fsuid and the directory owner both differ from the link owner
evidence_level: observed
controlled_by: os-default
on_default_install: true
currently: true
observed: "1 on example VM (2026-12-01, sysctl)"
breaks_if: "host sets it to 0"
---
A host setting, not a property of any binary. It only covers links in sticky world-writable
directories, so every candidate that cites it must say whether its directory is one.
