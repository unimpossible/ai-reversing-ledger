"""migrate.py: convert a v0.2 ledger (claims/) to v0.3 (vectors/) in a new folder.

    python ledger.py migrate old-ledger/ new-ledger/ --map migrate-map.yaml

The source is never changed. Without --map every claim becomes a vector of key
`unclassified` and the build reports it; the map is where a person (or agent) records the
judgement calls a script can't make. See docs/migrate.md for the map format.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import yaml

from attack_tree import as_list

PAD = re.compile(r"^(S|SW|C)-([LWMAIX])(\d{1,2})$")
VERDICT_TO_RESULT = {"reachable": "holds", "unreachable": "fails", "open": "untested",
                     "contested": "disputed", "conditional": "holds"}


def pad(rid: str) -> str:
    m = PAD.match(str(rid))
    return f"{m.group(1)}-{m.group(2)}{int(m.group(3)):03d}" if m else str(rid)


def read(path: Path):
    t = path.read_text(encoding="utf-8")
    end = t.find("\n---", 3)
    return yaml.safe_load(t[3:end]) or {}, t[end + 4:].lstrip("\n")


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    if len(s) <= n:
        return s
    cut = s[:n + 1]
    return (cut[:cut.rfind("-")] if "-" in cut else s[:n]).rstrip("-")


def dump(path: Path, fm: dict, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=110)
    path.write_text(f"---\n{text}---\n\n{body.strip()}\n", encoding="utf-8")


def default_level(c):
    ev = c.get("evidence") or {}
    if as_list(ev.get("outputs")) or as_list(ev.get("scripts")):
        return "observed"
    if as_list(ev.get("functions")):
        return "code"
    if as_list(ev.get("docs")):
        return "observed"          # extracted from test write-ups; the reviewer should confirm
    return "asserted"


def default_candidate(c, fact_ids, fact_roles):
    """One candidate from a v0.2 claim, used when the map gives none."""
    lvl = default_level(c)
    v = c.get("verdict")
    checks = {}
    for part, check in (("trigger", "reach"), ("effect", "effect")):
        pv = c.get(part)
        if isinstance(pv, dict) and pv.get("verdict"):
            checks[check] = {"result": VERDICT_TO_RESULT.get(pv["verdict"], "untested"),
                             "evidence_level": lvl, "note": pv.get("note", "")}
    if not checks:
        res = VERDICT_TO_RESULT.get(v, "untested")
        where = "effect" if v in ("unreachable",) else "reach"
        checks[where] = {"result": res, "evidence_level": lvl,
                         "note": "; ".join(map(str, as_list(c.get("checked"))))[:400]}
        if v == "reachable":
            for k in ("reach", "control", "effect"):
                checks.setdefault(k, {"result": "holds", "evidence_level": lvl})
    deps = [fact_ids.get(a, a) for a in as_list(c.get("depends_on"))]
    for d in deps:
        role = fact_roles.get(d, "guard")
        if role == "requires":
            checks.setdefault("reach", {"result": "holds", "evidence_level": lvl})
            checks["reach"].setdefault("requires", []).append(d)
        else:
            e = checks.setdefault("effect", {"result": "fails", "evidence_level": lvl})
            e["result"] = "fails"
            e.setdefault("guards", []).append({"fact": d, "applies": "unknown"})
    return [{"id": "c1", "title": c.get("title"), "where": (as_list((c.get("evidence") or {}).get("functions")) or [None])[0],
             "checks": checks}]


def run(src: Path, dst: Path, map_path: Path | None) -> int:
    src, dst = src.resolve(), dst.resolve()
    if dst.exists() and any(dst.iterdir()):
        raise SystemExit(f"{dst} exists and is not empty")
    mp = yaml.safe_load(map_path.read_text(encoding="utf-8")) if map_path else {}
    fmap, cmap = mp.get("facts") or {}, mp.get("claims") or {}
    progs = mp.get("programs") or {}

    cfg = yaml.safe_load((src / "ledger.yaml").read_text(encoding="utf-8")) or {}
    cfg["schema"] = "0.3"
    cfg["naming"] = "strict"
    if mp.get("tiers"):
        cfg["tiers"] = mp["tiers"]
    for k in ("docs", "staging"):
        p = (cfg.get("paths") or {}).get(k)
        if p:   # keep pointing at the same folders from the new location
            cfg["paths"][k] = os.path.relpath((src / p).resolve(), dst).replace("\\", "/")
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "ledger.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    report = []

    # facts
    fact_ids, fact_roles = {}, {}
    for p in sorted((src / "assumptions").glob("*.md")):
        fm, body = read(p)
        m = fmap.get(fm["id"], {})
        if m.get("drop"):
            report.append(f"{fm['id']}: dropped as a fact: {m['drop']}")
            continue
        new = dict(fm)
        new["legacy_id"] = fm["id"]
        new.update({k: v for k, v in m.items() if k not in ("role",)})
        if new.get("platform") == "both":
            new["platform"] = "any"
        fact_ids[fm["id"]] = new["id"]
        fact_roles[new["id"]] = m.get("role", "guard")
        dump(dst / "assumptions" / f"{new['id']}-{slug(new['title'])}.md", new, body)

    # surfaces, sweeps
    for folder in ("surfaces", "sweeps"):
        for p in sorted((src / folder).glob("*.md")):
            fm, body = read(p)
            new = dict(fm, id=pad(fm["id"]), legacy_id=fm["id"])
            if "discovered_by" in new:
                new["discovered_by"] = pad(new["discovered_by"])
            if new["id"] in progs or fm["id"] in progs:
                new["program"] = progs.get(new["id"]) or progs.get(fm["id"])
            dump(dst / folder / f"{new['id']}-{slug(new['title'])}.md", new, body)

    # claims -> vectors
    counters = {}
    def next_id(platform):
        letter = {"linux": "L", "windows": "W", "macos": "M", "android": "A", "ios": "I"}.get(platform, "X")
        counters[letter] = counters.get(letter, 0) + 1
        return f"V-{letter}{counters[letter]:03d}"

    for p in sorted((src / "claims").glob("*.md")):
        c, body = read(p)
        m = cmap.get(c["id"], {})
        entries = (m.get("vectors") or [m]) if m else [{}]
        for e in entries:
            vid = next_id(c.get("platform"))
            cands = e.get("candidates") or default_candidate(c, fact_ids, fact_roles)
            for cand in cands:
                for name, ch in (cand.get("checks") or {}).items():
                    if isinstance(ch, dict):
                        ch["guards"] = [dict(g, fact=fact_ids.get(g["fact"], g["fact"])) if isinstance(g, dict)
                                        else fact_ids.get(g, g) for g in as_list(ch.get("guards"))] or None
                        ch["requires"] = [fact_ids.get(q, q) for q in as_list(ch.get("requires"))] or None
                        ch["needs"] = [pad_ref(n) for n in as_list(ch.get("needs"))] or None
                        for k in [k for k, v in ch.items() if v is None]:
                            del ch[k]
            enum = e.get("enumeration") or {"complete": False,
                                             "note": "migrated from a v0.2 claim; no enumeration was recorded"}
            gaps = as_list(c.get("gaps"))
            if gaps and "gaps" not in enum:
                enum["gaps"] = gaps
            v = {
                "id": vid, "type": "vector",
                "title": e.get("title") or c["title"],
                "platform": c.get("platform"),
                "surface": pad(c["surface"]),
                "primitive": e.get("primitive") or c.get("primitive"),
                "vector": e.get("vector", "unclassified"),
                "attacker": e.get("attacker") or c.get("attacker"),
            }
            if e.get("program"):
                v["program"] = e["program"]
            if e.get("applicable") is False:
                v["applicable"], v["reason"] = False, e.get("reason")
            v["enumeration"] = enum
            v["candidates"] = cands
            v["evidence"] = c.get("evidence")
            v["from_claims"] = [c["id"]]
            for k in ("author", "verified_by", "status", "build"):
                if c.get(k) is not None:
                    v[k] = c[k]
            note = e.get("note", "")
            dump(dst / "vectors" / f"{vid}-{slug(v['title'])}.md", v,
                 f"# {vid} {v['title']}\n\nMigrated from {c['id']} ({c.get('verdict')}).\n\n{note}\n\n{body}")
            report.append(f"{c['id']} -> {vid} {v['primitive']}/{v['vector']}")
    for d in ("evidence",):
        if (src / d).is_dir():
            shutil.copytree(src / d, dst / d, dirs_exist_ok=True)
    (dst / "MIGRATION.md").write_text("# Migration report\n\n" + "\n".join(f"- {r}" for r in report) + "\n",
                                      encoding="utf-8")
    print(f"wrote {dst}: {len(report)} entries (see MIGRATION.md). Next: python ledger.py build --root {dst}")
    return 0


def pad_ref(ref: str) -> str:
    m = re.match(r"^(S-[LWMAIX]\d{1,2})(:.*)$", str(ref))
    return pad(m.group(1)) + m.group(2) if m else str(ref)
