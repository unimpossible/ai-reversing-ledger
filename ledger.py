#!/usr/bin/env python3
"""ledger.py: validate an RE engagement ledger and build its views.

    python ledger.py init <engagement-dir> --name acme-agent   # scaffold ledger/ + AGENTS.md there
    python ledger.py new claim --platform linux --title "x → y" --surface S-L001   # next id, standard name
    python ledger.py build --root <engagement-dir>/ledger       # validate, write build/grid.html + REVIEW.md
    python ledger.py build --root ... --ranges ranges.csv       # also build/ezcov/*.ezcov for Cartographer
    python ledger.py new vector --platform linux --surface S-L002 --primitive file-write \
        --vector link-following --title "symlink at spool/<pid>.tmp"
    python ledger.py migrate old-ledger new-ledger --map map.yaml  # v0.2 claims -> v0.3 vectors
    python ledger.py add decisions.yaml --root <ledger>            # many records at once (backfills)

`build` is the default, and --root defaults to ./ledger (or . if that has a ledger.yaml).
Paths to the analysis notes and scripts folders come from `paths:` in ledger.yaml, or
--docs / --staging. Needs PyYAML (pip install pyyaml). Exit code 1 on any schema error.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attack_tree  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("ledger.py needs PyYAML: pip install pyyaml")

FOLDERS = {"sweep": "sweeps", "surface": "surfaces", "claim": "claims", "assumption": "assumptions",
           "vector": "vectors"}
VERDICTS = ["reachable", "conditional", "contested", "open", "unreachable"]
PRIMITIVES = ["file-write", "file-read", "perm-change", "code-exec", "mem-safety", "integrity", "control", "dos"]
DEFAULT_TIERS = ["unpriv", "container-user", "service-user", "admin", "cluster"]
STATUSES = ["draft", "proposed", "verified", "reopened", "superseded"]

# ---- naming (docs/naming.md)
KIND_PREFIX = {"claim": "C", "surface": "S", "assumption": "A", "sweep": "SW", "vector": "V"}
PLATFORM_LETTER = {"linux": "L", "windows": "W", "macos": "M", "android": "A", "ios": "I", "any": "X"}
ID_RE = re.compile(r"^(C|S|A|SW|V)-([LWMAIX])(\d{3})$")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FUNC_RE = re.compile(r"^[^\s:]+:(FUN_[0-9a-fA-F]+|0x[0-9a-fA-F]+|[A-Za-z_][\w:~<>]*)$")
PROGRAM_RE = re.compile(r"^.+-[0-9a-f]{6}$")
SCRIPT_VERBS = ["recon", "sweep", "probe", "poc", "fuzz", "trace", "capture", "forge", "harness", "util"]
SCRIPT_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*_(?:" + "|".join(SCRIPT_VERBS) + r")(?:_[a-z0-9]+)*\.[a-z0-9]+$")
ITER_RE = re.compile(r"(?:[a-z_]\d+|_v\d+|_new|_final|_old|_copy)\.[a-z0-9]+$")


def slugify(title: str, n: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if len(s) <= n:
        return s
    cut = s[:n + 1]
    return (cut[:cut.rfind("-")] if "-" in cut else s[:n]).rstrip("-")


def check_naming(r):
    """Return a list of naming problems for one record (docs/naming.md)."""
    probs = []
    rid, kind = str(r.get("id", "")), r.get("type")
    m = ID_RE.match(rid)
    if not m:
        probs.append(f"{rid}: id must look like {KIND_PREFIX.get(kind, 'C')}-L001 (<KIND>-<platform letter><3 digits>)")
    else:
        if m.group(1) != KIND_PREFIX.get(kind):
            probs.append(f"{rid}: a {kind} id must start with {KIND_PREFIX.get(kind)}-")
        want = PLATFORM_LETTER.get(str(r.get("platform", "")).lower())
        if want is None:
            probs.append(f"{rid}: platform '{r.get('platform')}' not in {list(PLATFORM_LETTER)}")
        elif m.group(2) != want:
            probs.append(f"{rid}: platform '{r.get('platform')}' needs letter {want}, id has {m.group(2)}")
    name = Path(r["_path"]).name
    if r["_path"].split("/")[0] != FOLDERS.get(kind):
        probs.append(f"{rid}: file is in {r['_path'].split('/')[0]}/, a {kind} belongs in {FOLDERS.get(kind)}/")
    if not name.startswith(rid + "-") or not SLUG_RE.match(name[len(rid) + 1:-3] or "x"):
        probs.append(f"{rid}: file name {name} should be {rid}-<kebab-slug>.md")
    return probs
REQUIRED = {
    "claim": ["id", "title", "surface", "primitive", "platform", "attacker", "verdict"],
    "surface": ["id", "title", "platform", "class"],
    "assumption": ["id", "title", "kind"],
    "sweep": ["id", "title", "platform"],
    "vector": ["id", "title", "platform", "surface", "primitive", "vector", "attacker"],
}


# ---------------------------------------------------------------- loading
def split_frontmatter(text: str):
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end < 0:
        return None, text
    return text[3:end], text[end + 4:].lstrip("\n")


def load(root: Path):
    records, errors = {}, []
    for rtype, folder in FOLDERS.items():
        for path in sorted((root / folder).glob("*.md")):
            fm, body = split_frontmatter(path.read_text(encoding="utf-8"))
            if fm is None:
                errors.append(f"{path}: no YAML frontmatter")
                continue
            try:
                data = yaml.safe_load(fm) or {}
            except yaml.YAMLError as e:
                errors.append(f"{path}: YAML error: {e}")
                continue
            data.setdefault("type", rtype)
            data["_path"] = str(path.relative_to(root)).replace(os.sep, "/")
            data["_body"] = body.strip()
            rid = data.get("id")
            if not rid:
                errors.append(f"{path}: missing id")
                continue
            if rid in records:
                errors.append(f"{path}: duplicate id {rid} (also {records[rid]['_path']})")
            records[rid] = data
    return records, errors


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


# ---------------------------------------------------------------- validation
def validate(records, cfg):
    errors, warnings = [], []
    TIERS = cfg.get("tiers") or DEFAULT_TIERS
    legacy = cfg.get("naming") == "legacy"
    for rid, r in records.items():
        t = r.get("type")
        for prob in check_naming(r):
            (warnings if legacy else errors).append(prob)
        if t == "claim":
            for ref in as_list((r.get("evidence") or {}).get("functions")):
                if not FUNC_RE.match(str(ref)):
                    warnings.append(f"{rid}: function ref '{ref}' should be <program>:<FUN_addr|0xaddr|Symbol>")
            for prog in as_list((r.get("build") or {}).get("binaries")):
                if not PROGRAM_RE.match(str(prog)):
                    warnings.append(f"{rid}: program name '{prog}' should be <file>-<6 hex of sha1> (pyghidra-mcp style)")
        for f in REQUIRED.get(t, []):
            if r.get(f) in (None, "", []):
                errors.append(f"{rid}: missing required field '{f}'")
        if t != "claim":
            continue
        v, p = r.get("verdict"), r.get("primitive")
        if v not in VERDICTS:
            errors.append(f"{rid}: verdict '{v}' not in {VERDICTS}")
        if p not in PRIMITIVES:
            errors.append(f"{rid}: primitive '{p}' not in {PRIMITIVES}")
        for tf in ("attacker", "reachable_from"):
            if r.get(tf) and r[tf] not in TIERS:
                errors.append(f"{rid}: {tf} '{r[tf]}' not in {TIERS}")
        r.setdefault("status", "draft")
        if r["status"] not in STATUSES:
            errors.append(f"{rid}: status '{r['status']}' not in {STATUSES}")
        if r.get("surface") not in records:
            errors.append(f"{rid}: surface {r.get('surface')} does not exist")
        for a in as_list(r.get("depends_on")):
            if a not in records:
                errors.append(f"{rid}: depends_on {a} does not exist")
            elif records[a]["type"] != "assumption":
                errors.append(f"{rid}: depends_on {a} is a {records[a]['type']}; depends_on lists assumptions "
                              "(use builds_on for claims)")
        for c in as_list(r.get("builds_on")):
            if c not in records or records[c]["type"] != "claim":
                errors.append(f"{rid}: builds_on {c} is not a claim")
        for part in ("trigger", "effect"):
            pv = (r.get(part) or {}).get("verdict") if isinstance(r.get(part), dict) else None
            if pv and pv not in VERDICTS:
                errors.append(f"{rid}: {part}.verdict '{pv}' not in {VERDICTS}")
        sb = r.get("superseded_by")
        if sb and sb not in records:
            errors.append(f"{rid}: superseded_by {sb} does not exist")
        sw = (r.get("evidence") or {}).get("sweep")
        if sw and (sw not in records or records[sw]["type"] != "sweep"):
            errors.append(f"{rid}: evidence.sweep {sw} is not a sweep")
        if v == "conditional" and not as_list(r.get("depends_on")):
            errors.append(f"{rid}: conditional verdict needs depends_on")
        if v == "unreachable" and not as_list(r.get("checked")):
            errors.append(f"{rid}: unreachable verdict needs a 'checked' list")
        if v == "contested" and len(as_list((r.get("evidence") or {}).get("docs"))) < 2:
            errors.append(f"{rid}: contested verdict needs >= 2 evidence.docs")
        if r["status"] == "verified":
            vb = r.get("verified_by")
            if not vb:
                errors.append(f"{rid}: verified without verified_by")
            elif vb == r.get("author"):
                errors.append(f"{rid}: verified_by == author ({vb}); needs a different reviewer")
            cur = (cfg.get("current_builds") or {}).get(r.get("platform"))
            built = str((r.get("build") or {}).get("agent", ""))
            if cur and built and cur not in built:
                warnings.append(f"{rid}: verified on build '{built}', current is '{cur}': re-check")
    return errors, warnings


# ---------------------------------------------------------------- analysis
def analyse(records, staging: Path | None, docs: Path | None):
    claims = [r for r in records.values() if r["type"] == "claim"]
    surfaces = [r for r in records.values() if r["type"] == "surface"]
    by_surface = defaultdict(list)
    for c in claims:
        by_surface[c["surface"]].append(c)
    dependents = defaultdict(list)
    for c in claims:
        for a in as_list(c.get("depends_on")):
            dependents[a].append(c["id"])

    weak = [c for c in claims if c["verdict"] == "unreachable"
            and not as_list((c.get("evidence") or {}).get("functions"))
            and not as_list((c.get("evidence") or {}).get("scripts"))]
    holes = [c for c in claims if c["verdict"] == "unreachable" and as_list(c.get("gaps"))]
    sweeps = [r for r in records.values() if r["type"] == "sweep"]
    covered = defaultdict(set)
    for sw in sweeps:
        covered[sw.get("platform")].update(as_list(sw.get("classes_covered")))
    blind = [s for s in surfaces if s.get("sweep_class") and s["sweep_class"] not in covered[s["platform"]]]
    untagged = [s for s in surfaces if not s.get("sweep_class")]

    builds = defaultdict(lambda: defaultdict(list))
    for c in claims:
        b = (c.get("build") or {}).get("agent") or "unstated"
        builds[c["platform"]][str(b)].append(c["id"])

    orphans = None
    if staging and staging.is_dir():
        referenced = set()
        for c in claims:
            for s in as_list((c.get("evidence") or {}).get("scripts")):
                referenced.add(Path(str(s)).name)
        doc_text = ""
        if docs and docs.is_dir():
            doc_text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in docs.rglob("*.md"))
        files = sorted(p.name for p in staging.iterdir() if p.is_file())
        script_issues = []
        for f in files:
            issues = []
            if not SCRIPT_RE.match(f):
                issues.append("name not <area>_<verb>[_detail].<ext>")
            if ITER_RE.search(f):
                issues.append("iteration suffix")
            try:
                head = "".join((staging / f).open(encoding="utf-8", errors="replace").readlines()[:10])
            except OSError:
                head = ""
            if "evidence-for:" not in head:
                issues.append("no '# evidence-for:' header")
            if issues:
                script_issues.append((f, issues))
        orphans = {
            "total": len(files),
            "script_issues": script_issues,
            "not_in_ledger": [f for f in files if f not in referenced],
            "not_in_ledger_or_docs": [f for f in files if f not in referenced
                                      and not re.search(r"(?<![\w.-])" + re.escape(f) + r"(?![\w.-])", doc_text)],
        }
    return dict(by_surface=by_surface, dependents=dependents, weak=weak, holes=holes,
                blind=blind, untagged=untagged, builds=builds, orphans=orphans)


# ---------------------------------------------------------------- REVIEW.md
def review_md(records, errors, warnings, an):
    claims = sorted((r for r in records.values() if r["type"] == "claim"), key=lambda r: r["id"])
    out = ["# Ledger review", "",
           "Generated by `ledger.py`. Start at the top; each section is a reviewer work queue.", ""]
    counts = defaultdict(int)
    for c in claims:
        counts[c["verdict"]] += 1
    st = defaultdict(int)
    for c in claims:
        st[c.get("status", "draft")] += 1
    out += [f"**{len(claims)} claims:** " + ", ".join(f"{counts[v]} {v}" for v in VERDICTS) + ".  ",
            "**Review status:** " + (", ".join(f"{st[s]} {s}" for s in STATUSES if st[s]) or "no claims yet") + ".", ""]

    def sec(title, items, fmt):
        out.append(f"## {title} ({len(items)})")
        out.append("")
        out.extend(fmt(i) for i in items) if items else out.append("_none_")
        out.append("")

    def line(c):
        return f"- **{c['id']}** {c['title']}  _(`{c['_path']}`)_"

    sec("Schema errors", errors, lambda e: f"- {e}")
    sec("Warnings", warnings, lambda e: f"- {e}")
    sec("Contested: sources disagree", [c for c in claims if c["verdict"] == "contested"],
        lambda c: line(c) + "".join(f"\n  - {g}" for g in as_list(c.get("gaps"))))
    sec("Open", [c for c in claims if c["verdict"] == "open"],
        lambda c: line(c) + "".join(f"\n  - {g}" for g in as_list(c.get("gaps"))))

    out.append(f"## Assumptions: what reopens if each is false")
    out.append("")
    for a in sorted((r for r in records.values() if r["type"] == "assumption"), key=lambda r: r["id"]):
        deps = an["dependents"].get(a["id"], [])
        out.append(f"- **{a['id']}** {a['title']} _({a.get('kind')})_. Observed: {a.get('observed', '?')}")
        out.append(f"  - reopens: {', '.join(deps) if deps else '_nothing yet_'}")
    out.append("")

    sec("Closed with known holes (unreachable + gaps listed)", an["holes"],
        lambda c: line(c) + "".join(f"\n  - {g}" for g in as_list(c.get("gaps"))))
    sec("Weak closures (unreachable, no function or script evidence)", an["weak"], line)

    surf = sorted((r for r in records.values() if r["type"] == "surface"), key=lambda r: r["id"])
    sec("Surfaces with no claims", [s for s in surf if not an["by_surface"].get(s["id"])],
        lambda s: f"- **{s['id']}** {s['title']}")
    def blind_line(s):
        cs = an["by_surface"].get(s["id"], [])
        tally = ", ".join(f"{sum(c['verdict'] == v for c in cs)} {v}" for v in VERDICTS if any(c["verdict"] == v for c in cs))
        return f"- **{s['id']}** {s['title']}: class `{s['sweep_class']}` ({tally or 'no claims'})"
    sec("Sweep blind spots: surfaces in a class no sweep enumerates", sorted(an["blind"], key=lambda s: s["id"]), blind_line)
    sec("Surfaces with no sweep_class (cannot check coverage)", sorted(an["untagged"], key=lambda s: s["id"]),
        lambda s: f"- **{s['id']}** {s['title']}")

    out.append("## Sweeps: classes not enumerated")
    out.append("")
    for s in sorted((r for r in records.values() if r["type"] == "sweep"), key=lambda r: r["id"]):
        flags = []
        if s.get("truncated"):
            flags.append("output truncated")
        if not s.get("output_saved"):
            flags.append("output not saved")
        out.append(f"- **{s['id']}** `{s.get('script')}` ({s.get('date')}, {s.get('build')})"
                   + (f": {', '.join(flags)}" if flags else ""))
        out.append(f"  - missing: {', '.join(as_list(s.get('classes_missing'))) or '_none listed_'}")
    out.append("")

    out.append("## Builds claims were made on")
    out.append("")
    for plat, bmap in sorted(an["builds"].items()):
        out.append(f"- **{plat}**")
        for b, ids in sorted(bmap.items()):
            out.append(f"  - {b}: {len(ids)} ({', '.join(ids)})")
    out.append("")

    if an["orphans"] is not None:
        o = an["orphans"]
        out.append(f"## Scripts in staging not cited as evidence")
        out.append("")
        out.append(f"Not cited by any claim: {len(o['not_in_ledger'])} of {o['total']} scripts. "
                   f"Not mentioned in any doc either: {len(o['not_in_ledger_or_docs'])}.")
        out.append("")
        si = o["script_issues"]
        tally = defaultdict(int)
        for _, iss in si:
            for i in iss:
                tally[i] += 1
        out.append("")
        out.append("## Naming")
        out.append("")
        out.append(f"Scripts (docs/naming.md): {len(si)} of {o['total']} scripts have issues: "
                   + ", ".join(f"{n} {k}" for k, n in sorted(tally.items())) + ".")
        out.append("")
        out.append("<details><summary>Not in ledger or docs</summary>\n")
        out.append(", ".join(f"`{f}`" for f in o["not_in_ledger_or_docs"]))
        out.append("\n</details>")
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- EZCOV
def write_ezcov(records, ranges_csv: Path, outdir: Path, relative: bool = False):
    """ranges.csv columns: program,function,entry,start,size[,imagebase]  (hex addresses ok).
    relative=True writes offsets from imagebase instead of absolute addresses."""
    by_entry, by_name = defaultdict(list), defaultdict(list)
    with ranges_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            prog = row["program"]
            base = int(row.get("imagebase") or "0", 0) if relative else 0
            rng = (int(row["start"], 0) - base, int(row["size"], 0))
            by_entry[(prog, int(row["entry"], 0))].append(rng)
            by_name[(prog, row["function"])].append(rng)
    buckets = defaultdict(set)
    missing = []
    for c in (r for r in records.values() if r["type"] == "claim"):
        for ref in as_list((c.get("evidence") or {}).get("functions")):
            prog, _, fn = str(ref).partition(":")
            m = re.fullmatch(r"(?:FUN_)?(?:0x)?([0-9a-fA-F]+)", fn)
            rngs = by_name.get((prog, fn)) or (by_entry.get((prog, int(m.group(1), 16))) if m else None)
            if not rngs:
                missing.append(f"{c['id']}: {ref}")
                continue
            for rng in rngs:
                buckets[(prog, c["verdict"])].add(rng)
                buckets[(prog, "all")].add(rng)
    outdir.mkdir(parents=True, exist_ok=True)
    for (prog, verdict), rngs in buckets.items():
        lines = ["EZCOV VERSION: 1", f"# ledger claims, verdict={verdict}, program={prog}"]
        lines += [f"0x{s:08x}, {n:8d}, [  ]" for s, n in sorted(rngs)]
        (outdir / f"{prog}.{verdict}.ezcov").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(buckets), missing


# ---------------------------------------------------------------- grid.html
def grid_html(records, an, template: Path):
    def clean(r):
        return {k: v for k, v in r.items() if k != "_body"} | {"body": r.get("_body", "")}
    data = {
        "verdicts": VERDICTS, "primitives": PRIMITIVES,
        "records": [clean(r) for r in sorted(records.values(), key=lambda r: r["id"])],
        "dependents": an["dependents"],
        "blind": [s["id"] for s in an["blind"]],
    }
    blob = json.dumps(data, default=str).replace("</", "<\\/")
    return template.read_text(encoding="utf-8").replace("/*__DATA__*/null", blob)


# ---------------------------------------------------------------- main
HERE = Path(__file__).resolve().parent


def default_root() -> Path:
    cwd = Path.cwd()
    if (cwd / "ledger.yaml").exists():
        return cwd
    return cwd / "ledger"


def cmd_build(a) -> int:
    root = a.root.resolve()
    if not root.is_dir():
        sys.exit(f"no ledger at {root} (use --root, or run `ledger.py init` first)")
    cfg_path = root / "ledger.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    paths = cfg.get("paths") or {}
    docs = a.docs or ((root / paths["docs"]).resolve() if paths.get("docs") else None)
    staging = a.staging or ((root / paths["staging"]).resolve() if paths.get("staging") else None)
    out = a.out or root / "build"
    out.mkdir(parents=True, exist_ok=True)

    records, errors = load(root)
    verrs, warnings = validate(records, cfg)
    errors += verrs
    catalog = attack_tree.load_catalog(HERE, cfg)
    terrs, twarns = attack_tree.validate(records, cfg, catalog)
    errors += terrs
    warnings += twarns
    an = analyse(records, staging, docs)
    data = attack_tree.export(records, cfg, catalog, errors, warnings)
    (out / "ledger.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")

    review = review_md(records, errors, warnings, an)
    review += "\n" + "\n".join(attack_tree.review_section(data))
    (out / "REVIEW.md").write_text(review, encoding="utf-8")
    (out / "TODO.md").write_text(attack_tree.todo_md(data), encoding="utf-8")
    (out / "grid.html").write_text(grid_html(records, an, HERE / "grid_template.html"), encoding="utf-8")
    msg = [f"{sum(r['type'] == 'vector' for r in records.values())} vectors, "
           f"{sum(r['type'] == 'claim' for r in records.values())} claims, "
           f"{sum(r['type'] == 'surface' for r in records.values())} surfaces; "
           f"{len(errors)} errors, {len(warnings)} warnings", f"wrote {out / 'grid.html'}", f"wrote {out / 'REVIEW.md'}",
           f"wrote {out / 'ledger.json'} (open it with viz/: npm start -- {out / 'ledger.json'})"]
    if docs is None or staging is None:
        msg.append("note: set paths.docs / paths.staging in ledger.yaml for the uncited-scripts report")
    if a.ranges:
        n, missing = write_ezcov(records, a.ranges, out / "ezcov", a.ezcov_relative)
        msg.append(f"wrote {n} EZCOV files to {out / 'ezcov'}; {len(missing)} function refs not in ranges")
    print("\n".join(msg))
    for e in errors:
        print("ERROR", e, file=sys.stderr)
    return 1 if errors else 0


def cmd_init(a) -> int:
    eng = a.engagement.resolve()
    eng.mkdir(parents=True, exist_ok=True)
    led = eng / "ledger"
    for folder in list(FOLDERS.values()) + ["evidence"]:
        (led / folder).mkdir(parents=True, exist_ok=True)
        keep = led / folder / ".gitkeep"
        if not any((led / folder).iterdir()):
            keep.write_text("", encoding="utf-8")
    subs = {
        "{{NAME}}": a.name, "{{TOOL}}": str(HERE), "{{TIERS}}": ", ".join(a.tiers),
        "{{DOCS}}": a.docs, "{{STAGING}}": a.staging,
        # same folders as seen from the engagement root, where AGENTS.md lives
        "{{DOCS_AT_ROOT}}": a.docs[3:] if a.docs.startswith("../") else f"ledger/{a.docs}",
        "{{STAGING_AT_ROOT}}": a.staging[3:] if a.staging.startswith("../") else f"ledger/{a.staging}",
    }

    def fill(text):
        for k, v in subs.items():
            text = text.replace(k, v)
        return text

    written = []
    cfg = led / "ledger.yaml"
    if not cfg.exists():
        cfg.write_text(fill((HERE / "templates" / "ledger.yaml").read_text(encoding="utf-8")), encoding="utf-8")
        written.append(cfg)
    agents = eng / "AGENTS.md"
    target = agents if not agents.exists() else eng / "AGENTS.ledger.md"
    if not target.exists():
        target.write_text(fill((HERE / "templates" / "AGENTS.md").read_text(encoding="utf-8")), encoding="utf-8")
        written.append(target)
    claude = eng / "CLAUDE.md"
    if not claude.exists():
        claude.write_text("@AGENTS.md\n", encoding="utf-8")
        written.append(claude)
    print("\n".join(f"wrote {p}" for p in written) or "nothing new to write")
    if target.name == "AGENTS.ledger.md":
        print(f"note: {agents} already exists; merge AGENTS.ledger.md into it (or reference it from there)")
    return 0


NEW_FIELDS = {
    "claim": lambda a: {"surface": a.surface or "S-?000", "primitive": a.primitive or "file-write",
                        "platform": a.platform, "attacker": a.attacker or "unpriv", "reach": "",
                        "verdict": "open", "reachable_from": None,
                        "trigger": {"verdict": "open", "note": ""}, "effect": {"verdict": "open", "note": ""},
                        "depends_on": [], "build": {"agent": "", "binaries": []}, "checked": [], "gaps": [],
                        "evidence": {"docs": [], "scripts": [], "functions": [], "outputs": [], "sweep": None},
                        "author": a.author, "verified_by": None, "status": "draft"},
    "surface": lambda a: {"platform": a.platform, "class": "", "sweep_class": "", "consumer": "",
                          "consumer_priv": "", "access": "", "discovered_by": ""},
    "assumption": lambda a: {"kind": "host-config", "platform": a.platform, "scope": "host", "program": None,
                             "applies_when": "", "evidence_level": "asserted", "controlled_by": "os-default",
                             "currently": True, "observed": "", "breaks_if": ""},
    "vector": lambda a: {"platform": a.platform, "surface": a.surface or "S-?000",
                         "primitive": a.primitive or "file-write", "vector": a.vector or "write-sinks",
                         "attacker": a.attacker or "unpriv",
                         "enumeration": {"complete": False, "method": "", "gaps": []},
                         "candidates": [{"id": "c1", "title": "", "where": None, "checks": {
                             "reach": {"result": "untested"}, "control": {"result": "untested"},
                             "effect": {"result": "untested"}}}],
                         "evidence": {"docs": [], "scripts": [], "functions": [], "outputs": []},
                         "author": a.author, "verified_by": None, "status": "draft"},
    "sweep": lambda a: {"platform": a.platform, "script": "", "date": "", "build": "", "classes_covered": [],
                        "classes_missing": [], "truncated": False, "output_saved": False},
}


def cmd_new(a) -> int:
    root = (a.root or default_root()).resolve()
    if not root.is_dir():
        sys.exit(f"no ledger at {root}")
    plat = a.platform.lower()
    if plat not in PLATFORM_LETTER:
        sys.exit(f"--platform must be one of {list(PLATFORM_LETTER)}")
    prefix = f"{KIND_PREFIX[a.kind]}-{PLATFORM_LETTER[plat]}"
    records, _ = load(root)
    used = [int(m.group(3)) for rid in records if (m := ID_RE.match(rid)) and rid.startswith(prefix)]
    rid = f"{prefix}{(max(used) + 1 if used else 1):03d}"
    a.platform = plat
    fm = {"id": rid, "type": a.kind, "title": a.title} | NEW_FIELDS[a.kind](a)
    slug = slugify(a.slug or a.title)
    path = root / FOLDERS[a.kind] / f"{rid}-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=110) + "---\n\n"
    text += f"# {rid} {a.title}\n\n"
    path.write_text(text, encoding="utf-8")
    print(rid)
    print(path)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("build", "init", "new", "migrate", "add", "-h", "--help"):
        argv.insert(0, "build")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="validate the ledger and write grid.html + REVIEW.md")
    b.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    b.add_argument("--out", type=Path, default=None, help="default: <root>/build")
    b.add_argument("--staging", type=Path, help="scripts folder (overrides paths.staging)")
    b.add_argument("--docs", type=Path, help="analysis notes folder (overrides paths.docs)")
    b.add_argument("--ranges", type=Path, help="function ranges CSV (tools/ExportFunctionRanges.py) → EZCOV")
    b.add_argument("--ezcov-relative", action="store_true", help="EZCOV offsets relative to image base")

    i = sub.add_parser("init", help="scaffold ledger/, ledger.yaml and an AGENTS.md handoff in an engagement folder")
    i.add_argument("engagement", type=Path)
    i.add_argument("--name", required=True, help="engagement name, e.g. acme-agent")
    i.add_argument("--tiers", nargs="+", default=DEFAULT_TIERS, help="attacker tiers, lowest first")
    i.add_argument("--docs", default="../notes", help="notes folder, relative to ledger/ (default ../notes)")
    i.add_argument("--staging", default="../staging", help="scripts folder, relative to ledger/")

    n = sub.add_parser("new", help="create a record with the next free id and a standard file name")
    n.add_argument("kind", choices=list(KIND_PREFIX))
    n.add_argument("--title", required=True)
    n.add_argument("--platform", required=True, help=f"one of {list(PLATFORM_LETTER)}")
    n.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    n.add_argument("--slug", help="short name for the file (default: from the title)")
    n.add_argument("--surface", help="claims/vectors: surface id")
    n.add_argument("--primitive", choices=PRIMITIVES, help="claims/vectors: primitive")
    n.add_argument("--attacker", help="claims/vectors: attacker tier")
    n.add_argument("--vector", help="vectors: catalog key, e.g. link-following (see catalog.yaml)")
    n.add_argument("--author", default=os.environ.get("LEDGER_AUTHOR", ""), help="claims: author (or $LEDGER_AUTHOR)")

    mg = sub.add_parser("migrate", help="convert a v0.2 ledger (claims/) into v0.3 vectors in a new folder")
    mg.add_argument("source", type=Path, help="v0.2 ledger folder")
    mg.add_argument("dest", type=Path, help="new ledger folder (must not exist)")
    mg.add_argument("--map", type=Path, help="YAML with per-claim and per-assumption decisions (docs/migrate.md)")

    ad = sub.add_parser("add", help="create many records from a YAML decisions file (backfills)")
    ad.add_argument("decisions", type=Path)
    ad.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    ad.add_argument("--author", default=os.environ.get("LEDGER_AUTHOR", ""), help="author for new vectors")
    ad.add_argument("--dry-run", action="store_true", help="check and list, write nothing")

    a = ap.parse_args(argv)
    if a.cmd == "add":
        import add_records
        root = (a.root or default_root()).resolve()
        cfg = yaml.safe_load((root / "ledger.yaml").read_text(encoding="utf-8")) if (root / "ledger.yaml").exists() else {}
        records, errs = load(root)
        if errs:
            sys.exit("fix these first:\n" + "\n".join(errs))
        return add_records.run(root, a.decisions, attack_tree.load_catalog(HERE, cfg), records, a.author, a.dry_run)
    if a.cmd == "migrate":
        import migrate
        return migrate.run(a.source, a.dest, a.map)
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "new":
        return cmd_new(a)
    a.root = a.root or default_root()
    return cmd_build(a)


if __name__ == "__main__":
    sys.exit(main())
