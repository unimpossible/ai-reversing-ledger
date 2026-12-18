---
id: A-L001
type: assumption
title: fs.protected_symlinks = 1
kind: host-config
platform: linux
observed: "1 on example VM (2026-12-01, sysctl)"
breaks_if: "host sets it to 0"
---
