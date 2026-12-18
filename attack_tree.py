"""attack_tree.py: the v0.3 model (docs/design/claims-v0.3.md), used by ledger.py.

Goal      surface x primitive x attacker tier            computed, no file
Vector    one catalog entry (catalog.yaml) for a goal     vectors/V-L001-*.md
Candidate one concrete case found by enumerating a vector inside the vector file
Check     reach / control / effect, all must hold         inside the candidate
Fact      something true or false about the target        assumptions/A-L001-*.md

Two kinds of condition hang off a check, and they fail in opposite directions:
  guards:   facts that make a check FAIL ("blocked if")     wrong -> false closure
  requires: facts a check needs to HOLD ("works if")         wrong -> false finding
  needs:    what the ATTACKER must already have: a tier, or another goal / candidate on
            the map. Never free text, so "assume creds" cannot hide in a sentence.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

CHECKS = ["reach", "control", "effect"]
CHECK_RESULTS = ["holds", "fails", "untested", "disputed"]
EVIDENCE_LEVELS = ["observed", "code", "documented", "inferred", "asserted"]   # strongest first
WEAK_EVIDENCE = {"inferred", "asserted"}
FACT_SCOPES = ["host", "program", "call-site", "build"]
CONTROLLED_BY = ["vendor", "build", "os-default", "product-config", "customer-config"]
APPLIES = ["yes", "no", "unknown"]
CAND_STATUSES = ["works", "works-if", "disputed", "unproven", "untested", "blocked-if", "blocked"]
STATUSES = ["found", "found-if", "disputed", "open", "closed-if", "closed", "n/a"]   # precedence order
GOAL_REF = re.compile(r"^(S-[LWMAIX]\d{2,3}):([a-z-]+)@([\w-]+)$")
CAND_REF = re.compile(r"^(V-[LWMAIX]\d{3})#(c\d+)$")
TIER_REF = re.compile(r"^tier:([\w-]+)$")


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def prog_key(name) -> str:
    """Compare program names loosely: oneagentos-be4a37, oneagentos.exe and OneAgentOS match."""
    s = str(name or "").strip().lower()
    s = re.sub(r"\.exe$", "", s)
    s = re.sub(r"\.exe-[0-9a-f]{6}$", "", s)
    s = re.sub(r"-[0-9a-f]{6}$", "", s)
    return re.sub(r"\.exe$", "", s)


def load_catalog(here: Path, cfg: dict) -> dict:
    cat = yaml.safe_load((here / "catalog.yaml").read_text(encoding="utf-8")) or {}
    version = cat.pop("version", 0)
    for prim, add in (cfg.get("catalog_add") or {}).items():
        for key, entry in (add or {}).items():
            cat.setdefault(prim, {})
            if key in cat[prim]:
                continue                     # adding can't redefine; removing isn't possible
            cat[prim][key] = dict(entry or {}, added_by="engagement")
    return {"version": version, "vectors": cat}


def worst(levels):
    levels = [l for l in levels if l in EVIDENCE_LEVELS]
    return max(levels, key=EVIDENCE_LEVELS.index) if levels else None


# ---------------------------------------------------------------- normalising
def norm_check(raw):
    if raw is None:
        raw = {"result": "untested"}
    elif isinstance(raw, str):
        raw = {"result": raw}
    c = dict(raw)
    c.setdefault("result", "untested")
    c["guards"] = [g if isinstance(g, dict) else {"fact": g, "applies": "unknown"} for g in as_list(c.get("guards"))]
    for g in c["guards"]:
        g.setdefault("applies", "unknown")
        g["applies"] = str(g["applies"]).lower() if not isinstance(g["applies"], bool) else ("yes" if g["applies"] else "no")
    c["requires"] = as_list(c.get("requires"))
    c["needs"] = [str(n) for n in as_list(c.get("needs"))]
    return c


def vector_program(v, records):
    if v.get("program"):
        return v["program"]
    s = records.get(v.get("surface")) or {}
    return s.get("program") or s.get("consumer")


# ---------------------------------------------------------------- validation
def validate(records, cfg, catalog):
    errors, warnings = [], []
    tiers = cfg.get("tiers") or []
    for rid, r in records.items():
        t = r.get("type")
        if t == "assumption":
            if not r.get("scope"):
                warnings.append(f"{rid}: no scope (host | program | call-site | build); treated as host-wide")
            elif r["scope"] not in FACT_SCOPES:
                errors.append(f"{rid}: scope '{r['scope']}' not in {FACT_SCOPES}")
            if r.get("scope") in ("program", "call-site") and not r.get("program"):
                errors.append(f"{rid}: scope {r['scope']} needs program:")
            if r.get("scope") == "call-site" and not r.get("function"):
                warnings.append(f"{rid}: call-site fact without function:")
            el = r.get("evidence_level")
            if el is None:
                warnings.append(f"{rid}: no evidence_level; treated as asserted")
            elif el not in EVIDENCE_LEVELS:
                errors.append(f"{rid}: evidence_level '{el}' not in {EVIDENCE_LEVELS}")
            cb = r.get("controlled_by")
            if cb is None:
                warnings.append(f"{rid}: no controlled_by")
            elif cb not in CONTROLLED_BY:
                errors.append(f"{rid}: controlled_by '{cb}' not in {CONTROLLED_BY}")
            if r.get("currently") not in (None, True, False, "unknown"):
                errors.append(f"{rid}: currently must be true, false or unknown")
        for where, holder in [(rid, r)] + [(f"{rid}#{c.get('id')}", c) for c in as_list(r.get("candidates"))
                                            if isinstance(c, dict)]:
            for i, f in enumerate(as_list(holder.get("followups"))):
                if not isinstance(f, dict) or not str(f.get("text", "")).strip():
                    errors.append(f"{where}: followups[{i}] needs text")
                    continue
                for k in ("next", "done"):
                    if k in f and not isinstance(f[k], bool):
                        errors.append(f"{where}: followups[{i}].{k} must be true or false")
        if t != "vector":
            continue
        prim = r.get("primitive")
        if prim not in catalog["vectors"]:
            errors.append(f"{rid}: primitive '{prim}' has no catalog")
        elif r.get("vector") not in catalog["vectors"][prim]:
            errors.append(f"{rid}: vector '{r.get('vector')}' is not in the {prim} catalog "
                          f"({', '.join(catalog['vectors'][prim])}); add it under catalog_add in ledger.yaml")
        if r.get("attacker") not in tiers:
            errors.append(f"{rid}: attacker '{r.get('attacker')}' not in tiers {tiers}")
        if r.get("surface") not in records or records[r["surface"]].get("type") != "surface":
            errors.append(f"{rid}: surface {r.get('surface')} does not exist")
        if r.get("applicable") is False:
            if not r.get("reason"):
                errors.append(f"{rid}: applicable: false needs a reason")
            continue
        prog = prog_key(vector_program(r, records))
        seen = set()
        for c in as_list(r.get("candidates")):
            cid = c.get("id")
            where = f"{rid}#{cid}"
            if not cid or not re.match(r"^c\d+$", str(cid)):
                errors.append(f"{rid}: candidate id '{cid}' should be c1, c2, ...")
            if cid in seen:
                errors.append(f"{where}: duplicate candidate id")
            seen.add(cid)
            for name, raw in (c.get("checks") or {}).items():
                if name not in CHECKS:
                    errors.append(f"{where}: unknown check '{name}' (use {CHECKS})")
                    continue
                ch = norm_check(raw)
                if ch["result"] not in CHECK_RESULTS:
                    errors.append(f"{where}.{name}: result '{ch['result']}' not in {CHECK_RESULTS}")
                if ch.get("evidence_level") and ch["evidence_level"] not in EVIDENCE_LEVELS:
                    errors.append(f"{where}.{name}: evidence_level '{ch['evidence_level']}' not in {EVIDENCE_LEVELS}")
                for g in ch["guards"]:
                    f = records.get(g["fact"])
                    if not f or f.get("type") != "assumption":
                        errors.append(f"{where}.{name}: guard {g['fact']} is not a fact (assumptions/)")
                        continue
                    if g["applies"] not in APPLIES:
                        errors.append(f"{where}.{name}: guard {g['fact']} applies '{g['applies']}' not in {APPLIES}")
                    if f.get("scope") in ("program", "call-site") and prog_key(f.get("program")) != prog:
                        errors.append(f"{where}.{name}: guard {g['fact']} is scoped to {f.get('program')}; "
                                      f"it cannot protect {vector_program(r, records)}. Record the guard for this "
                                      "program separately, or cite nothing.")
                    if f.get("applies_when") and g["applies"] == "unknown":
                        warnings.append(f"{where}.{name}: guard {g['fact']} only protects when "
                                        f"'{f['applies_when']}'; say whether it applies here (applies: yes|no + why)")
                    if g["applies"] == "no" and not g.get("why"):
                        errors.append(f"{where}.{name}: guard {g['fact']} applies: no needs a why")
                    if f.get("platform") not in (r.get("platform"), "any", "both"):
                        errors.append(f"{where}.{name}: guard {g['fact']} is for {f.get('platform')}")
                for q in ch["requires"]:
                    f = records.get(q)
                    if not f or f.get("type") != "assumption":
                        errors.append(f"{where}.{name}: requires {q} is not a fact")
                    elif f.get("scope") in ("program", "call-site") and prog_key(f.get("program")) != prog:
                        errors.append(f"{where}.{name}: requires {q}, scoped to {f.get('program')}, not this program")
                for n in ch["needs"]:
                    m = TIER_REF.match(n)
                    if m:
                        if m.group(1) not in tiers:
                            errors.append(f"{where}.{name}: needs {n}: tier not in {tiers}")
                        continue
                    m = GOAL_REF.match(n)
                    if m:
                        if m.group(1) not in records:
                            errors.append(f"{where}.{name}: needs {n}: surface {m.group(1)} does not exist")
                        if m.group(3) not in tiers:
                            errors.append(f"{where}.{name}: needs {n}: tier {m.group(3)} not in {tiers}")
                        continue
                    m = CAND_REF.match(n)
                    if m:
                        if m.group(1) not in records:
                            errors.append(f"{where}.{name}: needs {n}: vector {m.group(1)} does not exist")
                        continue
                    errors.append(f"{where}.{name}: needs '{n}' must be tier:<tier>, <S-id>:<primitive>@<tier> "
                                  "or <V-id>#<cN>. Free text is not allowed: link the precondition to the map.")
    return errors, warnings


# ---------------------------------------------------------------- roll-up
class Model:
    def __init__(self, records, cfg, catalog, override=None):
        self.records, self.cfg, self.catalog = records, cfg, catalog
        self.tiers = cfg.get("tiers") or []
        self.override = override or {}          # fact id -> False for what-if
        self.vectors = {k: v for k, v in records.items() if v.get("type") == "vector"}
        self.cand_status = {}                   # "V-L001#c1" -> (status, reasons, extra)
        self.goal_status = {}

    def fact_ok(self, fid):
        """Is the fact true? Unknown counts as true (that's what citing it asserts)."""
        if fid in self.override:
            return self.override[fid]
        cur = (self.records.get(fid) or {}).get("currently")
        return cur is not False

    def eval_candidate(self, v, c):
        reasons, weak, conds = [], [], []
        rank = self.tiers.index(v["attacker"]) if v.get("attacker") in self.tiers else 0
        results = {}
        for name in CHECKS:
            ch = norm_check((c.get("checks") or {}).get(name))
            res = ch["result"]
            ev = ch.get("evidence_level")
            if res in ("holds", "fails") and ev == "asserted":
                reasons.append(f"{name}: {res} is asserted with no evidence, not counted")
                res = "untested"
            applying = []
            for g in ch["guards"]:
                f = self.records.get(g["fact"]) or {}
                if g["applies"] == "no":
                    continue
                if f.get("scope") in ("program", "call-site") and prog_key(f.get("program")) != prog_key(vector_program(v, self.records)):
                    continue
                if not self.fact_ok(g["fact"]):
                    reasons.append(f"{name}: guard {g['fact']} is false here")
                    continue
                applying.append(g)
            if res == "fails" and ch["guards"] and not applying and not ch.get("unconditional"):
                # every cited guard is off, out of scope or does not apply: the failure is unexplained
                reasons.append(f"{name}: fails only because of guards that do not apply")
                res = "untested"
            if res == "holds":
                for q in ch["requires"]:
                    conds.append(q)
                    if self.override.get(q) is False:
                        res = "fails"
                        reasons.append(f"{name}: requires {q} (what-if: false)")
                    elif not self.fact_ok(q):
                        # found on the build where the fact held; keep it as a finding, say it's stale
                        reasons.append(f"{name}: requires {q}, which is false on the current build")
                for n in ch["needs"]:
                    m = TIER_REF.match(n)
                    if m:
                        if m.group(1) in self.tiers and self.tiers.index(m.group(1)) > rank:
                            results["_tier"] = m.group(1)
                        continue
                    st = self.resolve(n)
                    if st in ("found", "works"):
                        continue
                    if st in ("found-if", "works-if"):
                        conds.append(n)
                        continue
                    results.setdefault("_chain", []).append((n, st))
            if res == "fails":
                if applying:
                    conds += [g["fact"] for g in applying]
                    for g in applying:
                        f = self.records.get(g["fact"]) or {}
                        weak.append(f.get("evidence_level", "asserted"))
                        if g["applies"] == "unknown":
                            weak.append("asserted")
                            reasons.append(f"{name}: not shown that {g['fact']} applies here")
                    res = "fails-if"
                elif ev in WEAK_EVIDENCE:
                    weak.append(ev)
                    reasons.append(f"{name}: failure is {ev}")
                    res = "fails-if"
            results[name] = res
        r = [results[n] for n in CHECKS]
        if "disputed" in r:
            st = "disputed"
        elif "_tier" in results:
            st = "blocked"
            reasons.insert(0, f"needs {results['_tier']}, goal tier is {v['attacker']}")
        elif "fails" in r:
            st = "blocked"
        elif "fails-if" in r:
            st = "blocked-if"
        elif "untested" in r:
            st = "untested"
        elif results.get("_chain"):
            st = "unproven"
            reasons += [f"chain link {n} is {s or 'missing'}" for n, s in results["_chain"]]
        elif conds:
            st = "works-if"
        else:
            st = "works"
        return st, reasons, {"weakest": worst(weak), "conditions": sorted(set(conds)), "checks": results}

    def resolve(self, ref):
        m = CAND_REF.match(ref)
        if m:
            return (self.cand_status.get(ref) or ("missing",))[0]
        m = GOAL_REF.match(ref)
        if m:
            return self.goal_status.get((m.group(1), m.group(2), m.group(3)), "missing")
        return "missing"

    def vector_status(self, v):
        if v.get("applicable") is False:
            return "n/a", [v.get("reason", "")]
        sts = [self.cand_status[f"{v['id']}#{c.get('id')}"][0] for c in as_list(v.get("candidates"))]
        enum = v.get("enumeration") or {}
        reasons = []
        if "works" in sts:
            return "found", reasons
        if "works-if" in sts:
            return "found-if", reasons
        if "disputed" in sts:
            return "disputed", reasons
        if "untested" in sts or "unproven" in sts:
            return "open", [f"{sts.count('untested') + sts.count('unproven')} candidate(s) not decided"]
        if not enum.get("complete"):
            return "open", ["enumeration not recorded as complete: blocked candidates don't close a vector"]
        if "blocked-if" in sts:
            return "closed-if", reasons
        return "closed", reasons

    def run(self):
        # candidates can need other goals, so iterate to a fixed point
        for _ in range(6):
            before = (dict(self.cand_status), dict(self.goal_status))
            for vid, v in self.vectors.items():
                for c in as_list(v.get("candidates")):
                    self.cand_status[f"{vid}#{c.get('id')}"] = self.eval_candidate(v, c)
            self.compute_goals()
            if (self.cand_status, self.goal_status) == before:
                break
        return self

    def compute_goals(self):
        groups = defaultdict(list)
        for v in self.vectors.values():
            groups[(v.get("surface"), v.get("primitive"), v.get("attacker"))].append(v)
        self.goals = {}
        for key, vs in groups.items():
            cat = self.catalog["vectors"].get(key[1], {})
            rows = []
            for vk, entry in cat.items():
                recs = [v for v in vs if v.get("vector") == vk]
                if not recs:
                    rows.append({"key": vk, "status": "not-started", "records": []})
                    continue
                sts = [self.vector_status(v)[0] for v in recs]
                rows.append({"key": vk, "status": best(sts), "records": [v["id"] for v in recs]})
            eff = [("open" if r["status"] == "not-started" else r["status"]) for r in rows]
            eff = [s for s in eff if s != "n/a"]
            st = best(eff) if eff else "n/a"
            self.goal_status[key] = st
            self.goals[key] = {"status": st, "vectors": rows}


def best(statuses):
    statuses = [s for s in statuses if s in STATUSES]
    return min(statuses, key=STATUSES.index) if statuses else "open"


# ---------------------------------------------------------------- export
def export(records, cfg, catalog, errors, warnings):
    m = Model(records, cfg, catalog).run()
    facts = {k: r for k, r in records.items() if r.get("type") == "assumption"}
    cited = {f: {"guards": [], "not_applying": [], "requires": []} for f in facts}
    for vid, v in m.vectors.items():
        for c in as_list(v.get("candidates")):
            ref = f"{vid}#{c.get('id')}"
            for name, raw in (c.get("checks") or {}).items():
                ch = norm_check(raw)
                for g in ch["guards"]:
                    if g["fact"] in cited:
                        bucket = "not_applying" if g["applies"] == "no" else "guards"
                        cited[g["fact"]][bucket].append({"ref": ref, "check": name, "applies": g["applies"],
                                                         "why": g.get("why", "")})
                for q in ch["requires"]:
                    if q in cited:
                        cited[q]["requires"].append({"ref": ref, "check": name})
    flips = {}
    for f in facts:
        alt = Model(records, cfg, catalog, {f: not m.fact_ok(f)}).run()
        changed = {}
        for key, st in m.goal_status.items():
            if alt.goal_status.get(key) != st:
                changed["|".join(key)] = [st, alt.goal_status.get(key)]
        cands = {ref: [s[0], alt.cand_status[ref][0]] for ref, s in m.cand_status.items()
                 if alt.cand_status[ref][0] != s[0]}
        vecs = {}
        for vid, v in m.vectors.items():
            a_, b_ = m.vector_status(v)[0], alt.vector_status(v)[0]
            if a_ != b_:
                vecs[vid] = [a_, b_]
        flips[f] = {"goals": changed, "vectors": vecs, "candidates": cands}

    def clean(r):
        return {k: v for k, v in r.items() if not k.startswith("_")} | {"body": r.get("_body", ""),
                                                                       "file": r.get("_path")}

    vectors = {}
    for vid, v in m.vectors.items():
        st, why = m.vector_status(v)
        cands = []
        for c in as_list(v.get("candidates")):
            ref = f"{vid}#{c.get('id')}"
            cs, reasons, extra = m.cand_status[ref]
            cands.append(dict(c, ref=ref, status=cs, reasons=reasons, weakest=extra["weakest"],
                              conditions=extra["conditions"],
                              checks={n: dict(norm_check((c.get("checks") or {}).get(n)), outcome=extra["checks"][n])
                                      for n in CHECKS}))
        vectors[vid] = clean(v) | {"status": st, "reasons": why, "candidates": cands,
                                    "program": vector_program(v, records)}
    goals = []
    for (s, p, t), g in m.goals.items():
        goals.append({"key": f"{s}:{p}@{t}", "surface": s, "primitive": p, "attacker": t,
                      "status": g["status"], "vectors": g["vectors"]})
    programs = defaultdict(lambda: {"platform": None, "surfaces": []})
    for sid, s in records.items():
        if s.get("type") != "surface":
            continue
        name = s.get("program") or s.get("consumer") or "unknown"
        programs[name]["platform"] = s.get("platform")
        programs[name]["surfaces"].append(sid)
    return {
        "todo": todo(records, m),
        "schema": "0.3", "engagement": cfg.get("engagement"), "tiers": cfg.get("tiers"),
        "catalog": catalog, "statuses": STATUSES, "candidate_statuses": CAND_STATUSES,
        "programs": programs,
        "surfaces": {k: clean(r) for k, r in records.items() if r.get("type") == "surface"},
        "facts": {k: clean(r) | {"cited": cited[k], "flips": flips[k]} for k, r in facts.items()},
        "vectors": vectors, "goals": goals,
        "claims": {k: clean(r) for k, r in records.items() if r.get("type") == "claim"},
        "errors": errors, "warnings": warnings,
    }


def todo(records, m):
    """Every follow-up flag in the ledger, newest-flagged 'next' items first."""
    items = []
    for rid, r in records.items():
        kind = r.get("type")
        if kind not in ("vector", "assumption", "surface"):
            continue
        holders = [(rid, r, kind)]
        if kind == "vector":
            holders += [(f"{rid}#{c.get('id')}", c, "candidate") for c in as_list(r.get("candidates"))
                        if isinstance(c, dict)]
        for target, h, k in holders:
            if k == "candidate":
                st = (m.cand_status.get(target) or ("?",))[0]
            elif k == "vector":
                st = m.vector_status(r)[0]
            else:
                st = None
            for i, f in enumerate(as_list(h.get("followups"))):
                if not isinstance(f, dict):
                    continue
                items.append({"target": target, "index": i, "kind": k, "record": rid,
                              "label": h.get("title", ""), "text": f.get("text", ""),
                              "next": bool(f.get("next")), "done": bool(f.get("done")),
                              "by": f.get("by", ""), "added": str(f.get("added", "")),
                              "status": st, "file": r.get("_path")})
    items.sort(key=lambda x: (x["done"], not x["next"], x["added"], x["target"]))
    return items


def todo_md(data) -> str:
    out = [f"# To-do: {data.get('engagement') or 'ledger'}", "",
           "Generated by `ledger.py build` from the `followups:` flags in the ledger. Edit the flags, not this file.", ""]
    groups = [("Next", lambda x: x["next"] and not x["done"]), ("Later", lambda x: not x["next"] and not x["done"]),
              ("Done", lambda x: x["done"])]
    for name, pred in groups:
        xs = [x for x in data["todo"] if pred(x)]
        if not xs:
            continue
        out += [f"## {name}", ""]
        for x in xs:
            st = f" ({x['status']})" if x["status"] else ""
            out.append(f"- [{'x' if x['done'] else ' '}] **{x['target']}**{st} {x['label']}: {x['text']}"
                       + (f" _({x['by']}, {x['added']})_" if x["by"] or x["added"] else ""))
        out.append("")
    if len(out) == 4:
        out.append("Nothing flagged.")
    return "\n".join(out) + "\n"


def review_section(data) -> list[str]:
    """REVIEW.md lines for the v0.3 records."""
    if not data["vectors"]:
        return []
    out = ["## Goals (v0.3)", "",
           "| goal | status | vectors (found / open / closed / not started) |", "|---|---|---|"]
    for g in sorted(data["goals"], key=lambda g: (STATUSES.index(g["status"]), g["key"])):
        c = defaultdict(int)
        for r in g["vectors"]:
            c[r["status"]] += 1
        out.append(f"| {g['key']} | **{g['status']}** | {c['found'] + c['found-if']} / "
                   f"{c['open'] + c['disputed']} / {c['closed'] + c['closed-if']} / {c['not-started']} |")
    out += ["", "## Preconditions not shown on the map", "",
            "Candidates that hold only if the attacker already has something the map doesn't show.", ""]
    n = 0
    for v in data["vectors"].values():
        for c in v["candidates"]:
            if c["status"] == "unproven":
                n += 1
                out.append(f"- {c['ref']} {c.get('title', '')}: " + "; ".join(c["reasons"]))
    out += (["- none"] if not n else []) + ["", "## Closures resting on weak facts", "",
            "Closed only because of a fact that is inferred, asserted, or someone else's setting.", ""]
    n = 0
    for fid, f in sorted(data["facts"].items()):
        weak = f.get("evidence_level", "asserted") in WEAK_EVIDENCE or f.get("controlled_by") in ("customer-config", "product-config")
        if f["cited"]["guards"] and weak:
            n += 1
            refs = ", ".join(x["ref"] for x in f["cited"]["guards"])
            out.append(f"- **{fid}** {f.get('title')} ({f.get('evidence_level', 'asserted')}, "
                       f"{f.get('controlled_by', '?')}): {refs}")
    out += (["- none"] if not n else []) + ["", "## Guards cited where they don't apply", ""]
    n = 0
    for fid, f in sorted(data["facts"].items()):
        for x in f["cited"]["not_applying"]:
            n += 1
            out.append(f"- {fid} on {x['ref']} ({x['check']}): {x['why']}")
    out += (["- none"] if not n else []) + ["", "## What flips if a fact is wrong", ""]
    out.append("Each fact is set to the opposite of what the ledger says, one at a time.")
    out.append("")
    for fid, f in sorted(data["facts"].items()):
        g, c = f["flips"]["goals"], f["flips"]["candidates"]
        if not (g or c):
            continue
        parts = [f"goal {k.replace('|', ':', 1).replace('|', '@')} {a}→{b}" for k, (a, b) in g.items()]
        parts += [f"{k} {a}→{b}" for k, (a, b) in c.items()]
        out.append(f"- **{fid}** {f.get('title')}: " + ", ".join(parts))
    return out + [""]
