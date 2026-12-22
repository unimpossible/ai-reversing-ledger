"""add_records.py: create many ledger records at once from a YAML decisions file.

    python ledger.py add decisions.yaml --root <ledger> [--dry-run] [--author name]

Used by backfills: an agent reads notes, writes its decisions into one reviewable YAML file,
and this command turns them into records with the next free IDs and standard file names.
It only creates records; it never edits or deletes existing ones.

    facts:                       # -> facts/F-<P>NNN-*.md
      - ref: f1                  # optional local name, cite it below as "@f1"
        title: fs.protected_symlinks = 1
        platform: linux
        scope: host
        ...any fact fields...
        body: "markdown"
    surfaces:                    # -> surfaces/S-<P>NNN-*.md
      - ref: s1
        title: /var/lib/acme/spool (1777)
        platform: linux
        class: writable-dir
        ...
    vectors:                     # -> vectors/V-<P>NNN-*.md
      - goal: "S-L004:file-write@unpriv"     # or "@s1:file-write@unpriv"
        vector: toctou                        # catalog key
        title: ...
        applicable: false                     # with reason, or candidates
        reason: ...
        enumeration: {...}
        candidates: [...]                     # guards may cite "@f1"
        evidence: {docs: [...], scripts: [...], functions: [...]}
        followups: [...]
        body: "markdown"
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

import yaml

from attack_tree import GOAL_REF, as_list

LETTER = {"linux": "L", "windows": "W", "macos": "M", "android": "A", "ios": "I", "any": "X"}
FOLDER = {"F": "facts", "S": "surfaces", "V": "vectors"}
TYPE = {"F": "fact", "S": "surface", "V": "vector"}


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    if len(s) <= n:
        return s or "record"
    cut = s[:n + 1]
    return (cut[:cut.rfind("-")] if "-" in cut else s[:n]).rstrip("-")


def run(root: Path, decisions: Path, catalog: dict, records: dict, author: str = "", dry_run: bool = False,
        cfg: dict | None = None) -> int:
    root = root.resolve()
    d = yaml.safe_load(decisions.read_text(encoding="utf-8")) or {}
    used = {}
    for rid in records:
        m = re.match(r"^(F|S|V)-([LWMAIX])(\d{3})$", rid)
        if m:
            k = (m.group(1), m.group(2))
            used[k] = max(used.get(k, 0), int(m.group(3)))
    refs, errors, created = {}, [], []

    def next_id(kind, platform):
        letter = LETTER.get(str(platform).lower())
        if not letter:
            raise ValueError(f"platform '{platform}' not in {list(LETTER)}")
        used[(kind, letter)] = used.get((kind, letter), 0) + 1
        return f"{kind}-{letter}{used[(kind, letter)]:03d}"

    def resolve(v):
        """Replace @ref with the id it was given, anywhere inside v."""
        if isinstance(v, str):
            return re.sub(r"@([A-Za-z][\w-]*)", lambda m: refs.get(m.group(1), m.group(0)), v)
        if isinstance(v, list):
            return [resolve(x) for x in v]
        if isinstance(v, dict):
            return {k: resolve(x) for k, x in v.items()}
        return v

    plans = []
    for kind, key in (("F", "facts"), ("S", "surfaces")):
        for i, e in enumerate(as_list(d.get(key))):
            e = dict(e)
            plat = e.get("platform")
            if not e.get("title") or plat not in LETTER:
                errors.append(f"{key}[{i}]: needs a title and a platform (one of {', '.join(LETTER)})")
                continue
            rid = next_id(kind, plat)
            if e.get("ref"):
                refs[e.pop("ref")] = rid
            e["platform"] = plat
            plans.append((kind, rid, e))

    surfaces = {k: r for k, r in records.items() if r.get("type") == "surface"}
    surfaces.update({rid: e for kind, rid, e in plans if kind == "S"})
    for i, e in enumerate(as_list(d.get("vectors"))):
        e = resolve(dict(e))
        m = GOAL_REF.match(str(e.pop("goal", "")))
        if m:
            e.setdefault("surface", m.group(1))
            e.setdefault("primitive", m.group(2))
            e.setdefault("attacker", m.group(3))
        s = surfaces.get(e.get("surface"))
        where = f"vectors[{i}] ({e.get('surface')}:{e.get('primitive')}@{e.get('attacker')} {e.get('vector')})"
        if not s:
            errors.append(f"{where}: surface {e.get('surface')} does not exist")
            continue
        if e.get("vector") not in catalog["vectors"].get(e.get("primitive"), {}):
            errors.append(f"{where}: '{e.get('vector')}' is not a {e.get('primitive')} catalog vector")
            continue
        if e.get("applicable") is False and not e.get("reason"):
            errors.append(f"{where}: applicable: false needs a reason")
            continue
        if e.get("applicable") is not False and not e.get("candidates"):
            errors.append(f"{where}: needs candidates, or applicable: false with a reason")
            continue
        e.setdefault("platform", s.get("platform"))
        if e["platform"] not in LETTER:
            errors.append(f"{where}: platform '{e['platform']}' is not one of {', '.join(LETTER)}")
            continue
        if not e.get("title"):
            e["title"] = f"{catalog['vectors'][e['primitive']][e['vector']].get('title', e['vector'])}: {s.get('title', '')}"[:90]
        plans.append(("V", next_id("V", e["platform"]), e))

    if errors:
        for x in errors:
            print("ERROR", x)
        print(f"nothing written ({len(errors)} errors)")
        return 1

    import schema
    checker = schema.Validator(schema.resolved(dict(cfg or {}, tiers=(cfg or {}).get("tiers") or
                                                      ["unpriv", "container-user", "service-user", "admin", "cluster"]),
                                               catalog))
    today = datetime.date.today().isoformat()
    order = {"F": ["id", "type", "title", "platform", "scope", "program", "function", "applies_when",
                   "evidence_level", "controlled_by", "currently", "observed", "breaks_if"],
             "S": ["id", "type", "title", "platform", "class", "sweep_class", "program", "consumer",
                   "consumer_priv", "access", "discovered_by"],
             "V": ["id", "type", "title", "platform", "surface", "primitive", "vector", "attacker", "program",
                   "applicable", "reason", "enumeration", "candidates", "evidence", "followups"]}
    for kind, rid, e in plans:
        e = resolve(e)
        body = str(e.pop("body", "") or "").strip()
        fm = {"id": rid, "type": TYPE[kind]}
        for k in order[kind]:
            if k in e and k not in fm:
                fm[k] = e.pop(k)
        fm.update(e)
        for holder in [fm] + [c for c in as_list(fm.get("candidates")) if isinstance(c, dict)]:
            for f in as_list(holder.get("followups")):
                if isinstance(f, dict):
                    f.setdefault("next", False)
                    f.setdefault("done", False)
                    f.setdefault("by", author or "backfill")
                    f.setdefault("added", today)
        if kind == "V":
            fm.setdefault("author", author or "backfill")
            fm.setdefault("status", "draft")
            fm.setdefault("added", today)
        path = root / FOLDER[kind] / f"{rid}-{slug(fm['title'])}.md"
        bad = checker.errors(fm)
        if bad:
            errors.extend(bad)
            continue
        created.append((rid, path, fm, body))
    if errors:   # schema problems: write nothing, so a decisions file applies whole or not at all
        for x in errors:
            print("ERROR", x)
        print(f"nothing written ({len(errors)} schema errors; see `python ledger.py schema vector`)")
        return 1
    for rid, path, fm, body in created:
        if dry_run:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=110) + "---\n\n"
        text += f"# {rid} {fm['title']}\n\n{body}\n" if body else f"# {rid} {fm['title']}\n"
        path.write_text(text, encoding="utf-8")
    for rid, path, _fm, _body in created:
        print(f"{'would write' if dry_run else 'wrote'} {rid}  {path.relative_to(root)}")
    if refs:
        print("refs: " + ", ".join(f"@{k}={v}" for k, v in refs.items()))
    print(f"{len(created)} records {'planned' if dry_run else 'written'}. Next: python ledger.py build --root {root}")
    return 0
