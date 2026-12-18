---
id: S-L004
type: surface
title: SysV shm ring shared with plugins (0666)
platform: linux
class: shm
sweep_class: sysv-ipc
consumer: acmed
consumer_priv: root
access: shm perms 0666
discovered_by: "manual: notes/ipc/2026-12-01_control-socket.md"
---
Found by hand after the sweep. sysv-ipc is in SW-L001's classes_missing, so REVIEW.md lists this as a blind spot.
