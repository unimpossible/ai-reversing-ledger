---
id: SW-L001
type: sweep
title: Linux initial sweep (sweep.sh)
platform: linux
script: staging/sweep.sh
date: 2026-12-01
build: acmed 2.4.1
classes_covered: [file-caps, setuid-setgid, world-writable-in-tree, unix-listeners-by-name, tcp-udp-listeners-by-name]
classes_missing: [sysv-ipc, posix-shm, abstract-unix-sockets, core-pattern, paths-outside-tree]
truncated: false
output_saved: true
---
Raw output: `ledger/evidence/SW-L001/20261201T101500Z_sweep.sh.txt` (not included in the example).
