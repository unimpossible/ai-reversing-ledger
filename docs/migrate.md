# Migrating a v0.2 ledger to v0.3

```
python ledger.py migrate <old-ledger> <new-ledger> --map migrate-map.yaml
python ledger.py build --root <new-ledger>
```

The old folder is not changed. The new one gets 3-digit IDs (`S-L01` → `S-L001`, with
`legacy_id:` kept), `naming: strict`, `schema: '0.3'`, and a `MIGRATION.md` listing what became what.

Without a map, every claim becomes one vector with `vector: unclassified` and one candidate built from
its verdict, `trigger` and `effect`. That fails the build on purpose: picking the catalog vector is a
judgement call. Every migrated vector also starts with `enumeration.complete: false`, because v0.2 never
recorded an enumeration. So a v0.2 `unreachable` usually becomes a **blocked candidate in an open
vector**, which is what it was: closed by one person, not proven.

## Map format

Keep the map in the engagement folder, not in this repo.

```yaml
tiers: [unpriv, container-user, dtuser, admin, cluster]   # optional override

programs:                 # surface -> owning program, when `consumer:` isn't a clean name
  S-L09: oneagentwatchdog

facts:                    # old assumption id -> new fact fields
  A-01:
    id: A-L001
    scope: host
    applies_when: ...
    evidence_level: observed
    controlled_by: os-default
    role: guard           # guard (default) or requires: how depends_on is read for claims
  A-11:
    drop: "an attacker capability, not a fact; now needs: tier:admin on its vector"

claims:
  C-L007: {vector: path-traversal}            # just pick the catalog vector
  C-L010:                                     # or write the candidates out
    vector: link-following
    enumeration: {complete: false}
    candidates:
      - id: c1
        title: ...
        checks:
          reach: {result: holds, evidence_level: observed, requires: [A-10]}
          effect:
            result: holds
            guards: [{fact: A-01, applies: "no", why: "..."}]
  C-W007:                                     # one claim can become several vectors
    vectors:
      - {vector: link-following, candidates: [...]}
      - {vector: toctou, title: ..., candidates: [...]}
```

Map entries use the **old** IDs (`A-01`, `S-L05`); `migrate` rewrites them.

Quote YAML values that contain commas or colons when you write flow-style `{...}` maps. An
unquoted comma silently cuts the note short.
