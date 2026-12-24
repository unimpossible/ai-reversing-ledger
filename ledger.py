#!/usr/bin/env python3
"""ledger.py: validate an RE engagement ledger and build its views.

    python ledger.py init <engagement-dir> --name acme-agent   # scaffold ledger/ + AGENTS.md there
    python ledger.py new vector --platform linux --surface S-L002 --primitive file-write \
        --vector link-following --title "symlink at spool/<pid>.tmp"   # next id, standard name
    python ledger.py build --root <engagement-dir>/ledger       # validate, write build/REVIEW.md, TODO.md, ledger.json
    python ledger.py build --root ... --ranges ranges.csv       # also build/ezcov/*.ezcov for Cartographer
    python ledger.py schema vector                              # fields and allowed values
    python ledger.py check <record.md>                          # validate one record as you write it
    python ledger.py add decisions.yaml --root <ledger>         # many records at once (backfills)

`build` is the default, and --root defaults to ./ledger (or . if that has a ledger.yaml).
Paths to the analysis notes and scripts folders come from `paths:` in ledger.yaml, or
--docs / --staging. Needs PyYAML and jsonschema (pip install -r requirements.txt). Exit code 1 on
any schema error.
"""
from __future__ import annotations

import argparse
import copy
import csv
import fnmatch
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schema  # noqa: E402
import attack_tree  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("ledger.py needs PyYAML: pip install pyyaml")

FOLDERS = {"sweep": "sweeps", "surface": "surfaces", "fact": "facts", "vector": "vectors"}
PRIMITIVES = schema.values("primitive")
DEFAULT_TIERS = attack_tree.DEFAULT_TIERS
STATUSES = schema.values("record_status")

# ---- naming (docs/naming.md)
KIND_PREFIX = {"surface": "S", "fact": "F", "sweep": "SW", "vector": "V"}
PLATFORM_LETTER = {"linux": "L", "windows": "W", "macos": "M", "android": "A", "ios": "I", "any": "X"}
ID_RE = re.compile(r"^(S|F|SW|V)-([LWMAIX])(\d{3})$")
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
    if kind not in KIND_PREFIX:
        return probs          # the schema already reports the unknown type
    m = ID_RE.match(rid)
    if not m:
        probs.append(f"{rid}: id must look like {KIND_PREFIX.get(kind, 'V')}-L001 (<KIND>-<platform letter><3 digits>)")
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
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if d.name not in FOLDERS.values() and d.name not in ("build", "evidence") and any(d.glob("*.md")):
            errors.append(f"{d.name}/: not a ledger folder, its records are not read "
                          f"(record folders are {', '.join(FOLDERS.values())})")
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
    """Schema, naming and function/program name checks; cross-record rules are in attack_tree."""
    errors, warnings = [], []
    TIERS = cfg.get("tiers") or DEFAULT_TIERS
    checker = schema.Validator(schema.resolved(dict(cfg, tiers=TIERS), attack_tree.load_catalog(HERE, cfg)))
    for rid, r in records.items():
        errors += checker.errors(r)          # every field shape and value, from schema.yaml
        errors += check_naming(r)
        if r.get("type") != "vector":
            continue
        for ref in vector_functions(r):
            if not FUNC_RE.match(str(ref)):
                warnings.append(f"{rid}: function ref '{ref}' should be <program>:<FUN_addr|0xaddr|Symbol>")
        for prog in [r.get("program")] + as_list((r.get("build") or {}).get("binaries")):
            if prog and not PROGRAM_RE.match(str(prog)):
                warnings.append(f"{rid}: program name '{prog}' should be <file>-<6 hex of sha1> (pyghidra-mcp style)")
        cur = (cfg.get("current_builds") or {}).get(r.get("platform"))
        built = str((r.get("build") or {}).get("agent", ""))
        if r.get("status") == "verified" and cur and built and str(cur) not in built:
            warnings.append(f"{rid}: verified on build '{built}', current is '{cur}': re-check")
    return errors, warnings


def vector_functions(v):
    """Every function a vector cites: its evidence, and each candidate's `where` and evidence."""
    refs = list(as_list((v.get("evidence") or {}).get("functions")))
    for c in as_list(v.get("candidates")):
        if isinstance(c, dict):
            refs += [w for w in as_list(c.get("where")) if w]
            refs += as_list((c.get("evidence") or {}).get("functions"))
    return list(dict.fromkeys(str(x) for x in refs))


# ---------------------------------------------------------------- analysis
def analyse(records, staging: list[Path]):
    surfaces = [r for r in records.values() if r["type"] == "surface"]
    sweeps = [r for r in records.values() if r["type"] == "sweep"]
    covered = defaultdict(set)
    for sw in sweeps:
        covered[sw.get("platform")].update(as_list(sw.get("classes_covered")))
    blind = [s for s in surfaces if s.get("sweep_class") and s["sweep_class"] not in covered[s["platform"]]]
    untagged = [s for s in surfaces if not s.get("sweep_class")]

    script_issues, total = [], 0
    for f in sorted(p for d in staging if d.is_dir() for p in d.iterdir() if p.is_file()):
        total += 1
        issues = []
        if not SCRIPT_RE.match(f.name):
            issues.append("name not <area>_<verb>[_detail].<ext>")
        if ITER_RE.search(f.name):
            issues.append("iteration suffix")
        try:
            with f.open(encoding="utf-8", errors="replace") as fh:
                head = "".join(line for line, _ in zip(fh, range(10)))
        except OSError:
            head = ""
        if "evidence-for:" not in head:
            issues.append("no '# evidence-for:' header")
        if issues:
            script_issues.append((f.name, issues))
    return dict(blind=blind, untagged=untagged, scripts=total, script_issues=script_issues)


def account_sources(root: Path, records, docs, staging):
    """Every note and script in the engagement, and which records it ended up in.

    A file is accounted for if a record names it, if its `evidence-for:` header names a record, or if
    ledger/sources.yaml does (records: [...] or note: why nothing came of it). What's left over is work
    somebody did that the map doesn't show."""
    errors, warnings, eng = [], [], root.parent
    path = root / "sources.yaml"
    entries = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    s = copy.deepcopy(schema.load())
    checker = schema.Validator(s).js.Draft7Validator({**s["definitions"]["source_entry"], "definitions": s["definitions"]})
    good = {}
    for pat, e in entries.items():
        probs = [x.message for x in checker.iter_errors(e)]
        probs += [f"{r} does not exist" for r in as_list((e or {}).get("records") if isinstance(e, dict) else None)
                  if r not in records]
        errors += [f"sources.yaml: {pat}: {p}" for p in probs]
        if not probs:
            good[pat] = e
    named = defaultdict(set)
    for rid, r in records.items():
        for tok in set(re.findall(r"[\w.\-]+\.\w+", json.dumps(r, default=str))):
            named[tok].add(rid)
    out, used = [], set()
    for kind, dirs in (("note", docs), ("script", staging)):
        for d in dirs:
            if not d.is_dir():
                warnings.append(f"ledger.yaml: paths: {d} is not a folder")
                continue
            for f in sorted(p for p in d.rglob("*") if p.is_file()):
                rel = f.relative_to(eng).as_posix() if f.is_relative_to(eng) else f.as_posix()
                recs, notes = set(named.get(f.name, ())), []
                for pat, e in good.items():
                    if fnmatch.fnmatchcase(rel, pat):
                        used.add(pat)
                        recs |= set(e.get("records") or [])
                        notes += [e["note"]] if e.get("note") else []
                if f.suffix in (".sh", ".py", ".ps1", ".c", ".cs", ".js"):
                    with f.open(encoding="utf-8", errors="replace") as fh:
                        for line, _ in zip(fh, range(10)):
                            if "evidence-for:" in line:
                                recs |= {x for x in re.findall(r"\b(?:V|F|S|SW)-[LWMAIX]\d{3}\b", line) if x in records}
                                notes += ["scratch"] if "scratch" in line else []
                out.append({"path": rel, "kind": kind, "records": sorted(recs), "note": "; ".join(notes)})
    warnings += [f"sources.yaml: {p} matches no file" for p in good if p not in used]
    return out, errors, warnings


# ---------------------------------------------------------------- REVIEW.md
def review_md(records, errors, warnings, an, tree_lines=(), sources=()):
    vectors = [r for r in records.values() if r["type"] == "vector"]
    out = ["# Ledger review", "",
           "Generated by `ledger.py`. Start at the top; each section is a reviewer work queue.", ""]
    st = defaultdict(int)
    for v in vectors:
        st[v.get("status", "draft")] += 1
    out += ["**Review status of vectors:** "
            + (", ".join(f"{st[s]} {s}" for s in STATUSES if st[s]) or "none") + ".", ""]

    def sec(title, items, fmt):
        out.append(f"## {title} ({len(items)})")
        out.append("")
        out.extend(fmt(i) for i in items) if items else out.append("_none_")
        out.append("")

    sec("Schema errors", errors, lambda e: f"- {e}")
    sec("Warnings", warnings, lambda e: f"- {e}")
    out.extend(tree_lines)

    surf = sorted((r for r in records.values() if r["type"] == "surface"), key=lambda r: r["id"])
    worked = {v.get("surface") for v in vectors}
    sec("Surfaces nobody has worked", [s for s in surf if s["id"] not in worked],
        lambda s: f"- **{s['id']}** {s['title']}")
    n_vec = defaultdict(int)
    for v in vectors:
        n_vec[v.get("surface")] += 1
    def blind_line(s):
        return f"- **{s['id']}** {s['title']}: class `{s['sweep_class']}` ({n_vec[s['id']]} vectors)"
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

    if sources:
        loose = [x for x in sources if not x["records"] and not x["note"]]
        sec("Notes and scripts not accounted for", loose, lambda x: f"- `{x['path']}` ({x['kind']})")
        out += [f"{len(sources) - len(loose)} of {len(sources)} files are cited by a record or explained in "
                "`sources.yaml`.", ""]
    if an["scripts"]:
        si = an["script_issues"]
        tally = defaultdict(int)
        for _, iss in si:
            for i in iss:
                tally[i] += 1
        out.append("")
        out.append("## Naming")
        out.append("")
        out.append(f"Scripts (docs/naming.md): {len(si)} of {an['scripts']} scripts have issues: "
                   + ", ".join(f"{n} {k}" for k, n in sorted(tally.items())) + ".")
        out.append("")
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- EZCOV
def write_ezcov(records, ranges_csv: Path, outdir: Path, relative: bool = False, statuses=None):
    """One EZCOV file per program and vector status, from the functions vectors cite.
    ranges.csv columns: program,function,entry,start,size[,imagebase]  (hex addresses ok).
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
    for v in (r for r in records.values() if r["type"] == "vector"):
        status = (statuses or {}).get(v["id"], "open")
        for ref in vector_functions(v):
            prog, _, fn = str(ref).partition(":")
            m = re.fullmatch(r"(?:FUN_)?(?:0x)?([0-9a-fA-F]+)", fn)
            rngs = by_name.get((prog, fn)) or (by_entry.get((prog, int(m.group(1), 16))) if m else None)
            if not rngs:
                missing.append(f"{v['id']}: {ref}")
                continue
            for rng in rngs:
                buckets[(prog, status)].add(rng)
                buckets[(prog, "all")].add(rng)
    outdir.mkdir(parents=True, exist_ok=True)
    for (prog, status), rngs in buckets.items():
        lines = ["EZCOV VERSION: 1", f"# ledger vectors, status={status}, program={prog}"]
        lines += [f"0x{s:08x}, {n:8d}, [  ]" for s, n in sorted(rngs)]
        (outdir / f"{prog}.{status}.ezcov").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(buckets), missing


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
    cfg.setdefault("tiers", DEFAULT_TIERS)
    paths = cfg.get("paths") or {}
    docs = a.docs or [(root / p).resolve() for p in as_list(paths.get("docs"))]
    staging = a.staging or [(root / p).resolve() for p in as_list(paths.get("staging"))]
    out = a.out or root / "build"
    out.mkdir(parents=True, exist_ok=True)

    records, errors = load(root)
    verrs, warnings = validate(records, cfg)
    errors += verrs
    catalog = attack_tree.load_catalog(HERE, cfg)
    terrs, twarns = attack_tree.validate(records, cfg, catalog)
    errors += terrs
    warnings += twarns
    an = analyse(records, staging)
    sources, serrs, swarns = account_sources(root, records, docs, staging)
    errors += serrs
    warnings += swarns
    data = attack_tree.export(records, cfg, catalog, errors, warnings)
    data["enums"] = schema.enums()
    # the viewer refuses a build made with another schema, since it reads values from it
    data["schema"] = hashlib.sha256((HERE / "schema.yaml").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
    (out / "ledger.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (out / "schema.json").write_text(json.dumps(schema.resolved(cfg, catalog), indent=1), encoding="utf-8")

    review = review_md(records, errors, warnings, an, attack_tree.review_section(data), sources)
    (out / "REVIEW.md").write_text(review, encoding="utf-8")
    (out / "TODO.md").write_text(attack_tree.todo_md(data), encoding="utf-8")
    msg = [f"{sum(r['type'] == 'vector' for r in records.values())} vectors, "
           f"{sum(r['type'] == 'surface' for r in records.values())} surfaces; "
           f"{len(errors)} errors, {len(warnings)} warnings", f"wrote {out / 'REVIEW.md'}",
           f"wrote {out / 'ledger.json'} (open it with viz/: npm start -- {out / 'ledger.json'})"]
    loose = [s for s in sources if not s["records"] and not s["note"]]
    if sources:
        msg.insert(1, f"sources: {len(sources)} notes and scripts, {len(loose)} not accounted for")
    if not docs or not staging:
        msg.append("note: list every notes and scripts folder under paths.docs / paths.staging in ledger.yaml")
    if a.ranges:
        n, missing = write_ezcov(records, a.ranges, out / "ezcov", a.ezcov_relative,
                                 {k: v["status"] for k, v in data.get("vectors", {}).items()})
        msg.append(f"wrote {n} EZCOV files to {out / 'ezcov'}; {len(missing)} function refs not in ranges")
    print("\n".join(msg))
    for e in errors:
        print("ERROR", e, file=sys.stderr)
    return 1 if errors else 0


def _cfg_for(root: Path | None) -> dict:
    if root and (root / "ledger.yaml").exists():
        return yaml.safe_load((root / "ledger.yaml").read_text(encoding="utf-8")) or {}
    return {}


def cmd_schema(a) -> int:
    cfg = _cfg_for(a.root.resolve() if a.root else None)
    cfg.setdefault("tiers", DEFAULT_TIERS)
    catalog = attack_tree.load_catalog(HERE, cfg)
    if a.write_docs or a.check_docs:
        doc = HERE / "docs" / "schema.md"
        current = schema.write_docs(doc, attack_tree.load_catalog(HERE, {}), check_only=a.check_docs)
        problems = schema.lint_against_docs(HERE / "docs" / "sweep-classes.md")
        for p in problems:
            print("ERROR", p)
        if a.check_docs:
            print("docs/schema.md is current" if current else "docs/schema.md is out of date: run ledger.py schema --write-docs")
            return 0 if current and not problems else 1
        print("docs/schema.md " + ("already current" if current else "updated"))
        return 1 if problems else 0
    if a.json:
        print(json.dumps(schema.resolved(cfg, catalog), indent=1))
        return 0
    print(schema.summary(a.type, cfg, catalog))
    return 0


def cmd_check(a) -> int:
    """Schema + naming for individual files, so an agent can check a record as it writes it."""
    bad = 0
    for f in a.files:
        f = f.resolve()
        root = a.root.resolve() if a.root else next((p for p in f.parents if (p / "ledger.yaml").exists()), None)
        cfg = _cfg_for(root)
        cfg.setdefault("tiers", DEFAULT_TIERS)
        checker = schema.Validator(schema.resolved(cfg, attack_tree.load_catalog(HERE, cfg)))
        try:
            raw, _ = split_frontmatter(f.read_text(encoding="utf-8"))
            fm = yaml.safe_load(raw) if raw is not None else None
            if not isinstance(fm, dict):
                raise ValueError("no YAML frontmatter between --- lines")
        except Exception as e:  # noqa: BLE001
            print(f"ERROR {f.name}: can't read frontmatter: {e}")
            bad += 1
            continue
        fm["_path"] = f.relative_to(root).as_posix() if root else f.name
        probs = checker.errors(fm) + check_naming(fm)
        for p in probs:
            print(f"ERROR {p}")
        bad += bool(probs)
        if not probs:
            print(f"ok    {f.name}")
    if bad:
        print(f"{bad} file(s) with problems. Cross-record rules (references, scopes) run in `ledger.py build`.")
    return 1 if bad else 0


def cmd_init(a) -> int:
    eng = a.engagement.resolve()
    eng.mkdir(parents=True, exist_ok=True)
    led = eng / "ledger"
    for folder in list(FOLDERS.values()) + ["evidence"]:
        (led / folder).mkdir(parents=True, exist_ok=True)
        keep = led / folder / ".gitkeep"
        if not any((led / folder).iterdir()):
            keep.write_text("", encoding="utf-8")
    tiers = {}
    for t in a.tiers:
        name, _, foothold = t.partition("=")
        tiers[name] = foothold or DEFAULT_TIERS.get(name)
        if tiers[name] not in attack_tree.FOOTHOLDS:
            sys.exit(f"tier {name}: say where it starts, e.g. {name}=local-user (one of {', '.join(attack_tree.FOOTHOLDS)})")
    subs = {
        "{{NAME}}": a.name, "{{TOOL}}": str(HERE), "{{TIERS}}": ", ".join(tiers),
        "{{TIERS_YAML}}": "\n".join(f"  {k}: {v}" for k, v in tiers.items()),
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
    "surface": lambda a: {"platform": a.platform, "class": "", "sweep_class": "", "consumer": "",
                          "consumer_priv": "", "access": "", "discovered_by": ""},
    "fact": lambda a: {"platform": a.platform, "scope": "host", "program": None,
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


def _with_value_hints(kind: str, text: str) -> str:
    """Append '# one of: ...' to top-level fields whose values schema.yaml fixes."""
    props = schema.load()["definitions"][kind].get("properties", {})
    defs = schema.load()["definitions"]
    out = []
    for line in text.splitlines():
        m = re.match(r"^([a-z_]+):", line)
        ref = (props.get(m.group(1), {}).get("$ref", "") if m else "").split("/")[-1]
        vals = defs.get(ref, {}).get("enum")
        if vals and m.group(1) not in ("type", "platform"):
            shown = [str(v).lower() if isinstance(v, bool) else str(v) for v in vals]
            hint = " | ".join(shown) if len(vals) <= 16 else f"see `python ledger.py schema {kind}`"
            line += f"   # one of: {hint}"
        out.append(line)
    return "\n".join(out) + "\n"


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
    req = set(schema.required(a.kind))
    fm = {k: v for k, v in fm.items() if k in req or v not in ("", None)}
    slug = slugify(a.slug or a.title)
    path = root / FOLDERS[a.kind] / f"{rid}-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "---\n" + _with_value_hints(a.kind, yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=110)) + "---\n\n"
    text += f"# {rid} {a.title}\n\n"
    path.write_text(text, encoding="utf-8")
    print(rid)
    print(path)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("build", "init", "new", "add", "schema", "check", "-h", "--help"):
        argv.insert(0, "build")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="validate the ledger and write build/REVIEW.md, TODO.md, ledger.json")
    b.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    b.add_argument("--out", type=Path, default=None, help="default: <root>/build")
    b.add_argument("--staging", type=Path, nargs="+", help="scripts folders (override paths.staging)")
    b.add_argument("--docs", type=Path, nargs="+", help="analysis notes folders (override paths.docs)")
    b.add_argument("--ranges", type=Path, help="function ranges CSV (tools/ExportFunctionRanges.py) → EZCOV")
    b.add_argument("--ezcov-relative", action="store_true", help="EZCOV offsets relative to image base")

    i = sub.add_parser("init", help="scaffold ledger/, ledger.yaml and an AGENTS.md handoff in an engagement folder")
    i.add_argument("engagement", type=Path)
    i.add_argument("--name", required=True, help="engagement name, e.g. acme-agent")
    i.add_argument("--tiers", nargs="+", default=list(DEFAULT_TIERS), metavar="NAME[=FOOTHOLD]",
                   help="attacker tiers, lowest first (default: one or more for every starting position). Names other "
                        f"than {', '.join(DEFAULT_TIERS)} need a foothold, one of {', '.join(attack_tree.FOOTHOLDS)}")
    i.add_argument("--docs", default="../notes", help="notes folder, relative to ledger/ (default ../notes)")
    i.add_argument("--staging", default="../staging", help="scripts folder, relative to ledger/")

    n = sub.add_parser("new", help="create a record with the next free id and a standard file name")
    n.add_argument("kind", choices=list(KIND_PREFIX))
    n.add_argument("--title", required=True)
    n.add_argument("--platform", required=True, help=f"one of {list(PLATFORM_LETTER)}")
    n.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    n.add_argument("--slug", help="short name for the file (default: from the title)")
    n.add_argument("--surface", help="vectors: surface id")
    n.add_argument("--primitive", choices=PRIMITIVES, help="vectors: primitive")
    n.add_argument("--attacker", help="vectors: attacker tier")
    n.add_argument("--vector", help="vectors: catalog key, e.g. link-following (see catalog.yaml)")
    n.add_argument("--author", default=os.environ.get("LEDGER_AUTHOR", ""), help="vectors: author (or $LEDGER_AUTHOR)")

    sc = sub.add_parser("schema", help="show the record types, fields and allowed values (from schema.yaml)")
    sc.add_argument("type", nargs="?", choices=schema.load()["records"], help="one record type")
    sc.add_argument("--root", type=Path, default=None, help="ledger, for its tiers and catalog_add")
    sc.add_argument("--json", action="store_true", help="print the resolved JSON Schema instead")
    sc.add_argument("--write-docs", action="store_true", help="regenerate the reference block in docs/schema.md")
    sc.add_argument("--check-docs", action="store_true", help="exit 1 if docs/schema.md is out of date")

    ck = sub.add_parser("check", help="validate record files against the schema (fast; no cross-record rules)")
    ck.add_argument("files", nargs="+", type=Path)
    ck.add_argument("--root", type=Path, default=None, help="ledger, for its tiers and catalog (default: found from the file)")

    ad = sub.add_parser("add", help="create many records from a YAML decisions file (backfills)")
    ad.add_argument("decisions", type=Path)
    ad.add_argument("--root", type=Path, default=None, help="ledger folder (default ./ledger)")
    ad.add_argument("--author", default=os.environ.get("LEDGER_AUTHOR", ""), help="author for new vectors")
    ad.add_argument("--dry-run", action="store_true", help="check and list, write nothing")

    a = ap.parse_args(argv)
    if a.cmd == "schema":
        return cmd_schema(a)
    if a.cmd == "check":
        return cmd_check(a)
    if a.cmd == "add":
        import add_records
        root = (a.root or default_root()).resolve()
        cfg = yaml.safe_load((root / "ledger.yaml").read_text(encoding="utf-8")) if (root / "ledger.yaml").exists() else {}
        records, errs = load(root)
        if errs:
            sys.exit("fix these first:\n" + "\n".join(errs))
        return add_records.run(root, a.decisions, attack_tree.load_catalog(HERE, cfg), records, a.author, a.dry_run, cfg)
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "new":
        return cmd_new(a)
    a.root = a.root or default_root()
    return cmd_build(a)


if __name__ == "__main__":
    sys.exit(main())
