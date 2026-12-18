#!/usr/bin/env python3
"""scan_notes.py: find what a messy engagement's notes already say, so an agent can backfill a ledger.

It retrieves; it never decides. Every verdict is the agent's, made from the passages listed here.

  inventory   one entry per note and script: headings, dates, verdict words, functions, paths.
              Use it to plan surfaces and vectors when there's no ledger yet.

      python scan_notes.py inventory --notes ai-analysis --scripts staging other-scripts --out inventory.md

  worklist    for each goal row in a v0.3 ledger build that has no record yet ("not started"),
              the paragraphs that mention both the surface and the vector's signal words.

      python <tool>/ledger.py build --root ledger
      python scan_notes.py worklist --ledger ledger --notes ai-analysis --scripts staging \\
          [--terms surface-terms.yaml] [--rows not-started|open|all] [--per-row 4] --out worklist.md

  cite-check  every evidence citation in the ledger points at a file that exists, and its #anchor is a
              heading or text in it. Run it after `ledger.py add`.

      python scan_notes.py cite-check --ledger ledger

  terms       print the search terms derived for each surface, to review and override with --terms.

      python scan_notes.py terms --ledger ledger > surface-terms.yaml

Needs PyYAML. Paths in the output are relative to the engagement folder (the ledger's parent), which
is how evidence citations are written in the ledger.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SIGNALS = HERE.parent / "references" / "vector-signals.yaml"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", ".claude", ".codex"}
TEXT_EXT = {".md", ".txt", ".markdown"}   # add .log with --logs; raw traces swamp the results
SCRIPT_EXT = {".sh", ".py", ".c", ".ps1", ".js", ".rb", ".pl", ".go", ".rs", ".cpp", ".h", ".bat"}
VERDICT_RE = re.compile(r"\b(CLOSED|DEAD|KILLED|PROVEN|CONFIRMED|BLOCKED|NOT\s+exploitable|exploitable|REACHABLE|"
                        r"UNREACHABLE|CORRECTION|RETRACT\w*|FINDING|VERDICT|NOT\s+first-line|reproduc\w+)\b|[✅❌★]")
FUNC_RE = re.compile(r"\b(FUN_[0-9a-fA-F]{5,}|0x[0-9a-fA-F]{5,})\b")
PATH_RE = re.compile(r"(?<![\w.])(/(?:opt|etc|var|tmp|run|proc|dev|usr|lib|home)/[\w./<>%*-]+|[A-Z]:\\[\w\\. <>-]+|\\\\\.\\pipe\\[\w<>-]+)")
DATE_RE = re.compile(r"20\d\d-\d\d-\d\d")
PLATFORM_HINTS = {"linux": ["linux", "_lin."], "windows": ["windows", "_win.", ".exe."]}
STOP = {"the", "and", "with", "from", "into", "via", "for", "dir", "file", "files", "root", "user", "users",
        "writable", "read", "write", "world", "owned", "agent", "only", "any", "all", "port", "socket", "pipe",
        "this", "that", "runs", "run", "as", "by", "of", "on", "in", "to", "a", "an", "or", "not", "set", "fixed",
        "name", "created", "parses", "attacker", "local", "process", "processes", "every", "linux", "windows"}


SECRET_RE = re.compile(r"(pass(word|wd)?|pw|token|secret|api[_-]?key|sudo\s+-S)\s*[:=]|sshpass|BEGIN [A-Z ]*PRIVATE KEY", re.I)


def redact(line: str) -> str:
    """Notes and scripts carry VM and sudo passwords; never copy those lines into outputs."""
    return "[line withheld: looks like it holds a credential]" if SECRET_RE.search(line) else line


def walk(dirs, exts):
    for d in dirs:
        d = Path(d)
        if d.is_file():
            yield d
            continue
        for p in sorted(d.rglob("*")):
            if any(part in SKIP_DIRS for part in p.parts) or not p.is_file():
                continue
            if p.suffix.lower() in exts:
                yield p


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def rel(p: Path, base: Path) -> str:
    try:
        return str(p.resolve().relative_to(base.resolve())).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


# ---------------------------------------------------------------- paragraphs
def paragraphs(text: str, markdown: bool):
    """Yield (heading, paragraph) chunks. Code blocks stay whole."""
    heading, buf, in_code = "", [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        if markdown and not in_code and re.match(r"^#{1,6}\s", line):
            if buf:
                yield heading, "\n".join(buf)
                buf = []
            heading = line.lstrip("#").strip()
            continue
        if not line.strip() and not in_code:
            if buf:
                yield heading, "\n".join(buf)
                buf = []
            continue
        # each top-level list item is its own passage: notes often pack a whole sweep into one list
        if markdown and not in_code and buf and re.match(r"^(?:[-*+]|\d+[.)])\s", line):
            yield heading, "\n".join(buf)
            buf = []
        buf.append(line)
    if buf:
        yield heading, "\n".join(buf)


# ---------------------------------------------------------------- inventory
def cmd_inventory(a):
    base = Path(a.base or Path.cwd())
    out = ["# Notes inventory", "", f"Base: `{base}`. Generated by scan_notes.py; read the files themselves before deciding anything.", ""]
    rows = []
    for p in walk(a.notes, TEXT_EXT):
        t = read(p)
        heads = [l.lstrip("#").strip() for l in t.splitlines() if re.match(r"^#{1,3}\s", l)]
        verdicts = []
        for line in t.splitlines():
            if VERDICT_RE.search(line):
                verdicts.append(redact(line.strip()[:160]))
        rows.append({"file": rel(p, base), "kind": "note", "bytes": len(t), "title": heads[0] if heads else "",
                     "headings": heads[1:25], "dates": sorted(set(DATE_RE.findall(p.name + "\n" + t)))[:6],
                     "verdict_lines": verdicts[:12], "functions": sorted(set(FUNC_RE.findall(t)))[:20],
                     "paths": sorted(set(PATH_RE.findall(t)))[:20]})
    for p in walk(a.scripts or [], SCRIPT_EXT):
        t = read(p)
        head = [redact(l.strip()) for l in t.splitlines()[:15] if l.strip().startswith(("#", "//", "REM", "::")) and not l.startswith("#!")]
        ev = re.findall(r"evidence-for:\s*(.+)", t)
        rows.append({"file": rel(p, base), "kind": "script", "bytes": len(t), "header": head[:8],
                     "evidence_for": ev[:3], "paths": sorted(set(PATH_RE.findall(t)))[:12]})
    for r in rows:
        if r["kind"] == "note":
            out += [f"## {r['file']}", f"{r['title']} · {r['bytes']} bytes · dates: {', '.join(r['dates']) or '-'}", ""]
            if r["headings"]:
                out.append("Sections: " + " | ".join(r["headings"]))
            for v in r["verdict_lines"]:
                out.append(f"- {v}")
            if r["functions"]:
                out.append("Functions: " + ", ".join(r["functions"]))
            if r["paths"]:
                out.append("Paths: " + ", ".join(f"`{x}`" for x in r["paths"]))
            out.append("")
    scripts = [r for r in rows if r["kind"] == "script"]
    if scripts:
        out += ["# Scripts", "", "| script | header | evidence-for |", "|---|---|---|"]
        for r in scripts:
            out.append(f"| `{r['file']}` | {' '.join(r['header'])[:140].replace('|', '/')} | {', '.join(r['evidence_for'])} |")
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    Path(a.out).with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"{len(rows) - len(scripts)} notes, {len(scripts)} scripts -> {a.out}")


# ---------------------------------------------------------------- surface terms
def auto_terms(s: dict) -> list[str]:
    text = " ".join(str(s.get(k) or "") for k in ("title", "access", "consumer", "program"))
    terms = set()
    for tok in re.findall(r"[\w./\\:<>-]+", text):
        tok = tok.strip(".,:()'\"")
        low = tok.lower()
        if len(tok) < 4 or low in STOP:
            continue
        if re.search(r"[/\\_.]|\d", tok) or len(tok) >= 7:
            # keep the most specific piece of a path: its last two components
            parts = [x for x in re.split(r"[/\\]", tok) if x]
            if len(parts) > 2:
                tok = "/".join(parts[-2:])
            terms.add(tok.strip("/"))
    return sorted(terms)


def load_terms(a, surfaces):
    terms = {sid: auto_terms(s) for sid, s in surfaces.items()}
    if a.terms:
        extra = yaml.safe_load(Path(a.terms).read_text(encoding="utf-8")) or {}
        for sid, v in extra.items():
            if isinstance(v, dict):         # {replace: [...]} or {add: [...]}
                if "replace" in v:
                    terms[sid] = list(v["replace"])
                terms[sid] = sorted(set(terms.get(sid, [])) | set(v.get("add", [])))
            else:
                terms[sid] = list(v)
    return terms


def cmd_terms(a):
    data = json.loads((Path(a.ledger) / "build" / "ledger.json").read_text(encoding="utf-8"))
    out = {sid: auto_terms(s) for sid, s in sorted(data["surfaces"].items())}
    print("# surface id -> search terms. Edit, then pass with --terms. Use {add: [...]} to extend the"
          "\n# automatic terms or {replace: [...]} to swap them. Specific beats short: 'supportalertstore', not 'store'.")
    for sid, t in out.items():
        print(f"{sid}:  # {data['surfaces'][sid].get('title', '')}")
        print("  replace: " + json.dumps(t))


# ---------------------------------------------------------------- worklist
def cmd_worklist(a):
    led = Path(a.ledger)
    base = led.resolve().parent
    data = json.loads((led / "build" / "ledger.json").read_text(encoding="utf-8"))
    signals = yaml.safe_load(Path(a.signals or SIGNALS).read_text(encoding="utf-8"))
    terms = load_terms(a, data["surfaces"])
    chunks = []
    for p in walk(a.notes, TEXT_EXT | ({".log"} if a.logs else set())):
        for h, para in paragraphs(read(p), True):
            chunks.append((rel(p, base), h, para))
    for p in walk(a.scripts or [], SCRIPT_EXT):
        for h, para in paragraphs(read(p), False):
            chunks.append((rel(p, base), h, para))
    print(f"{len(chunks)} paragraphs from notes and scripts", file=sys.stderr)

    want = {"not-started": {"not-started"}, "open": {"not-started", "open"}, "all": None}[a.rows]
    out = ["# Backfill worklist", "",
           f"Ledger `{led}`; rows: {a.rows}. For each catalog vector below, the paragraphs that mention the",
           "surface **and** the vector's signal words, best first. Read them (and the files around them) and decide:",
           "a vector record with candidates, `applicable: false` with a cited reason, or leave it (no evidence).", ""]
    stats = defaultdict(int)
    for g in sorted(data["goals"], key=lambda g: g["key"]):
        sid = g["surface"]
        plat = data["surfaces"][sid].get("platform")
        other = [w for k, ws in PLATFORM_HINTS.items() if k != plat for w in ws]
        sterms = [t for t in terms.get(sid, []) if t]
        s_re = re.compile("|".join(re.escape(t) for t in sterms), re.I) if sterms else None
        rows = [r for r in g["vectors"] if want is None or r["status"] in want]
        if not rows:
            continue
        out += [f"## {g['key']} ({g['status']}): {data['surfaces'][sid].get('title', '')}",
                f"Surface terms: {', '.join(sterms) or '(none: add some with --terms)'}", ""]
        for r in rows:
            stats["rows"] += 1
            sig = signals.get(g["primitive"], {}).get(r["key"], [])
            v_re = re.compile("|".join(f"(?:{x})" for x in sig), re.I) if sig else None
            hits = []
            if s_re and v_re:
                for f, h, para in chunks:
                    if other and any(w in f.lower() for w in other):
                        continue        # a note about another platform's build
                    sm = set(m.group(0).lower() for m in s_re.finditer(para + " " + h))
                    vm = set(m.group(0).lower() for m in v_re.finditer(para))
                    if sm and vm:
                        hits.append((len(sm) * 2 + len(vm), f, h, para, sm, vm))
            hits = [x for x in hits if x[0] >= a.min_score]
            hits.sort(key=lambda x: -x[0])
            title = ((data["catalog"]["vectors"].get(g["primitive"]) or {}).get(r["key"]) or {}).get("title", r["key"])
            out.append(f"### {g['key']} · {r['key']} ({title}) · {r['status']}" + (f" · records {', '.join(r['records'])}" if r["records"] else ""))
            if not hits:
                stats["no_hits"] += 1
                out += ["No passages. Leave not started unless you know otherwise; don't mark n/a without a source.", ""]
                continue
            stats["with_hits"] += 1
            for score, f, h, para, sm, vm in hits[:a.per_row]:
                ex = re.sub(r"\s+", " ", " ".join(redact(l) for l in para.splitlines())).strip()
                if len(ex) > a.chars:
                    m = v_re.search(ex)
                    start = max(0, (m.start() if m else 0) - a.chars // 3)
                    ex = ("…" if start else "") + ex[start:start + a.chars] + "…"
                cite = f"{f}#{h}" if h else f
                out.append(f"- `{cite}` [{', '.join(sorted(sm))} / {', '.join(sorted(vm))}]\n  > {ex}")
            if len(hits) > a.per_row:
                out.append(f"- …{len(hits) - a.per_row} more")
            out.append("")
    out.insert(5, f"{stats['rows']} rows: {stats['with_hits']} with passages, {stats['no_hits']} without.\n")
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{stats['rows']} rows, {stats['with_hits']} with passages -> {a.out}", file=sys.stderr)


# ---------------------------------------------------------------- citation check
def cmd_cite_check(a):
    led = Path(a.ledger)
    base = led.resolve().parent
    data = json.loads((led / "build" / "ledger.json").read_text(encoding="utf-8"))
    norm = lambda t: re.sub(r"[`*_]", "", str(t)).lower().strip()
    bad, n = [], 0
    for vid, v in sorted(data["vectors"].items()):
        refs = []
        for k in ("docs", "scripts", "outputs"):
            refs += [(k, x) for x in (v.get("evidence") or {}).get(k) or []]
        refs += [("enumeration", x) for x in (v.get("enumeration") or {}).get("docs") or []]
        for kind, ref in refs:
            n += 1
            m = re.match(r"^(.*?\.[A-Za-z0-9]+)(?:#(.*)|:\s*['\"]?(.*?)['\"]?)?$", str(ref))
            f, frag = (m.group(1), m.group(2) or m.group(3)) if m else (str(ref), None)
            p = base / f
            if not p.is_file():
                bad.append(f"{vid} {kind}: {f} does not exist")
                continue
            if frag:
                t = read(p)
                heads = [norm(l.lstrip("#")) for l in t.splitlines() if re.match(r"^#{1,6}\s", l)]
                if not any(h.startswith(norm(frag)) for h in heads) and norm(frag) not in norm(t):
                    bad.append(f"{vid} {kind}: #{frag} is neither a heading nor text in {f}")
    print(f"{n} citations checked, {len(bad)} problems")
    for b in bad:
        print("  " + b)
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inventory")
    i.add_argument("--notes", nargs="+", required=True)
    i.add_argument("--scripts", nargs="*")
    i.add_argument("--base", help="engagement folder paths are relative to (default: cwd)")
    i.add_argument("--out", default="inventory.md")
    w = sub.add_parser("worklist")
    w.add_argument("--ledger", required=True)
    w.add_argument("--notes", nargs="+", required=True)
    w.add_argument("--scripts", nargs="*")
    w.add_argument("--terms", help="YAML: surface id -> terms (see the `terms` command)")
    w.add_argument("--signals", help=f"YAML of vector signal words (default {SIGNALS.name})")
    w.add_argument("--rows", choices=["not-started", "open", "all"], default="not-started")
    w.add_argument("--per-row", type=int, default=4)
    w.add_argument("--chars", type=int, default=360)
    w.add_argument("--min-score", type=int, default=3, help="surface terms count 2, signal words 1")
    w.add_argument("--logs", action="store_true", help="also search .log files")
    w.add_argument("--out", default="worklist.md")
    t = sub.add_parser("terms")
    t.add_argument("--ledger", required=True)
    c = sub.add_parser("cite-check")
    c.add_argument("--ledger", required=True)
    a = ap.parse_args()
    {"inventory": cmd_inventory, "worklist": cmd_worklist, "terms": cmd_terms, "cite-check": cmd_cite_check}[a.cmd](a)


if __name__ == "__main__":
    main()
