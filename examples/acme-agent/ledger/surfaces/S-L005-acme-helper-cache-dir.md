---
id: S-L005
type: surface
title: /var/lib/acme/cache (0775 root:acme), written by acme-helper as root
platform: linux
class: writable-dir
sweep_class: world-writable-in-tree
consumer: acme-helper
consumer_priv: root
access: drwxrwxr-x root:acme
discovered_by: SW-L001
---
Group-writable, not sticky: the acme group (svc-user tier) can plant links here.
