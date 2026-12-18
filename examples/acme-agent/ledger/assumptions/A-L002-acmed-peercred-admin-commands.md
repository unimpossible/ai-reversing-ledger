---
id: A-L002
type: assumption
title: acmed checks SO_PEERCRED uid 0 before admin commands
kind: code-guard
platform: linux
scope: call-site
program: acmed
function: acmed-1a2b3c:FUN_00401c80
evidence_level: code
controlled_by: vendor
observed: "uid check read in FUN_00401c80; non-root reload refused on 2.4.1"
breaks_if: "a second path into the admin handlers that skips FUN_00401c80"
---
Scoped to one call site in acmed. It says nothing about acme-helper or any other binary.
