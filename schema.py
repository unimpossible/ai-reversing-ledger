"""schema.py: load schema.yaml, validate records against it, and render it for docs and agents.

schema.yaml is the one definition of record types, fields and values. Nothing else hard-codes them:
ledger.py, attack_tree.py, add_records.py and the viewer all read the values from here.
"""
from __future__ import annotations

import copy
import datetime
import difflib
import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
_SCHEMA = None


def load() -> dict:
    global _SCHEMA
    if _SCHEMA is None:
        _SCHEMA = yaml.safe_load((HERE / "schema.yaml").read_text(encoding="utf-8"))
    return _SCHEMA


def values(name: str) -> list:
    """The allowed values of an enum definition, e.g. values('evidence_level')."""
    return list(load()["definitions"][name]["enum"])


def required(record_type: str) -> list:
    return list(load()["definitions"][record_type].get("required", []))


def fields(record_type: str) -> list:
    return list(load()["definitions"][record_type].get("properties", {}))


def enums() -> dict:
    """Every enum with its description and per-value notes, for the viewer and for agents."""
    out = {}
    for name, d in load()["definitions"].items():
        if "enum" in d:
            out[name] = {"values": d["enum"], "description": d.get("description", ""),
                         "notes": d.get("enumDescriptions", {})}
    return out


def resolved(cfg: dict, catalog: dict) -> dict:
    """The schema for one engagement: its tier names and catalog vector keys filled in."""
    s = copy.deepcopy(load())
    d = s["definitions"]
    tiers = cfg.get("tiers") or []
    if tiers:
        d["tier"] = {"description": d["tier"]["description"], "enum": list(tiers),
                     "enumDescriptions": dict(tiers) if isinstance(tiers, dict) else {}}
    rules = []
    for prim, vecs in (catalog.get("vectors") or {}).items():
        rules.append({"if": {"properties": {"primitive": {"const": prim}}, "required": ["primitive"]},
                      "then": {"properties": {"vector": {"enum": sorted(vecs)}}}})
    d["vector"].setdefault("allOf", []).extend(rules)
    return s


# ---------------------------------------------------------------- validation
def _plain(v):
    """YAML gives dates as date objects; the schema speaks JSON."""
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items() if not str(k).startswith("_")}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


class Validator:
    def __init__(self, schema: dict):
        try:
            import jsonschema
        except ImportError as e:   # pragma: no cover
            raise SystemExit("ledger.py needs jsonschema: pip install -r requirements.txt") from e
        self.js = jsonschema
        self.schema = schema
        self._by_type = {}

    def _for(self, t):
        if t not in self._by_type:
            sub = {"$schema": self.schema.get("$schema"), "definitions": self.schema["definitions"],
                   "$ref": f"#/definitions/{t}"}
            self._by_type[t] = self.js.Draft7Validator(sub)
        return self._by_type[t]

    def errors(self, record: dict) -> list[str]:
        rid = record.get("id", "?")
        t = record.get("type")
        if t not in self.schema["records"]:
            return [f"{rid}: type '{t}' is not one of {self.schema['records']}"]
        out = []
        for e in sorted(self._for(t).iter_errors(_plain(record)), key=lambda e: list(map(str, e.absolute_path))):
            out.append(f"{rid}: {_where(e)}{_message(e)}")
        return _dedupe(out)


def _where(e) -> str:
    parts = []
    for p in e.absolute_path:
        if isinstance(p, int):
            parts[-1] = f"{parts[-1]}[{p}]" if parts else f"[{p}]"
        else:
            parts.append(str(p))
    return (".".join(parts) + ": ") if parts else ""


def _message(e) -> str:
    v = e.instance
    if e.validator == "additionalProperties":
        allowed = list((e.schema.get("properties") or {}).keys())
        extra = [k for k in v if k not in allowed] if isinstance(v, dict) else []
        hints = []
        for k in extra:
            close = difflib.get_close_matches(k, allowed, n=1, cutoff=0.6)
            hints.append(f"'{k}'" + (f" (did you mean '{close[0]}'?)" if close else ""))
        return f"unknown field {', '.join(hints)}; allowed: {', '.join(allowed)}"
    if e.validator == "enum":
        hint = ""
        if isinstance(v, bool) and any(isinstance(x, str) and x in ("yes", "no") for x in e.validator_value):
            hint = ' (write "yes" / "no" in quotes: bare yes/no is a YAML boolean)'
        elif isinstance(v, str):
            close = difflib.get_close_matches(v, [str(x) for x in e.validator_value], n=1, cutoff=0.6)
            if close:
                hint = f" (did you mean '{close[0]}'?)"
        allowed = list(e.validator_value)
        if len(allowed) > 10:
            name = next((n for n, d in load()["definitions"].items() if d.get("enum") == allowed), "value")
            return (f"{json.dumps(v, default=str)} is not a known {name}{hint}; "
                    f"run `python ledger.py schema` for the list, or add it to schema.yaml")
        return f"{json.dumps(v, default=str)} is not one of {', '.join(map(str, allowed))}{hint}"
    if e.validator == "required":
        return e.message.replace("is a required property", "is required")
    if e.validator == "pattern":
        desc = e.schema.get("description")
        return f"{json.dumps(v)} doesn't match the expected form" + (f": {desc}" if desc else f" ({e.validator_value})")
    if e.validator in ("anyOf", "oneOf"):
        # report the most specific sub-error instead of "is not valid under any of the given schemas"
        best = None
        for sub in e.context:
            if best is None or len(sub.absolute_path) > len(best.absolute_path):
                best = sub
        if best is not None:
            return _message(best)
    return e.message


def _dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# ---------------------------------------------------------------- rendering
def _type_of(prop: dict, defs: dict) -> str:
    if "$ref" in prop:
        name = prop["$ref"].split("/")[-1]
        d = defs.get(name, {})
        if "enum" in d or d.get("type") == "object":
            return f"[{name}](#{name})"
        if d.get("type") == "array":
            return f"list of {_type_of(d.get('items', {}), defs)}"
        if d.get("pattern") or d.get("description"):
            return f"`{name}`"
        return name
    if "const" in prop:
        return f"`{prop['const']}`"
    if "enum" in prop:
        return " · ".join(f"`{x}`" for x in prop["enum"])
    if "anyOf" in prop:
        return " or ".join(_type_of(p, defs) for p in prop["anyOf"])
    t = prop.get("type", "any")
    if t == "array":
        return f"list of {_type_of(prop.get('items', {}), defs)}"
    return " or ".join(t) if isinstance(t, list) else str(t)


def _desc(prop: dict, defs: dict) -> str:
    d = prop.get("description", "")
    if not d and "$ref" in prop:
        ref = defs.get(prop["$ref"].split("/")[-1], {})
        if "enum" not in ref and ref.get("type") != "object":
            d = ref.get("description", "")
    return d.replace("\n", " ").replace("|", "\\|")


def markdown(catalog: dict | None = None) -> str:
    """The field reference for docs/schema.md."""
    s = load()
    defs = s["definitions"]
    out = ["### Values", ""]
    for name, d in defs.items():
        if "enum" not in d:
            continue
        out.append(f"#### `{name}`")
        out.append("")
        out.append(d.get("description", ""))
        out.append("")
        notes = d.get("enumDescriptions") or {}
        if notes and len(notes) < len(d["enum"]):
            out.append(" · ".join(f"`{v}`" + (f" ({notes[v]})" if v in notes else "") for v in d["enum"]))
        elif notes:
            out += ["| value | meaning |", "|---|---|"]
            out += [f"| `{v}` | {notes.get(v, notes.get(str(v), ''))} |" for v in d["enum"]]
        else:
            out.append(" · ".join(f"`{v}`" for v in d["enum"]))
        out.append("")
    if catalog:
        out += ["#### `vector` keys (catalog.yaml)", "",
                "Allowed `vector:` values per primitive. Engagements can add with `catalog_add:` in ledger.yaml.", ""]
        for prim, vecs in catalog.get("vectors", {}).items():
            out.append(f"- **{prim}**: " + " · ".join(f"`{k}`" for k in vecs))
        out.append("")
    out += ["### Records", ""]
    for t in s["records"]:
        d = defs[t]
        out += [f"#### {d.get('title', t)} (`type: {t}`)", "", d.get("description", "").strip(), ""]
        req = set(d.get("required", []))
        out += ["| field | type | | description |", "|---|---|---|---|"]
        for k, p in d.get("properties", {}).items():
            out.append(f"| `{k}` | {_type_of(p, defs)} | {'required' if k in req else ''} | {_desc(p, defs)} |")
        out.append("")
    out += ["### Parts", ""]
    for name, d in defs.items():
        if d.get("type") != "object" or name in s["records"]:
            continue
        out += [f"#### `{name}`", "", d.get("description", "").strip(), ""]
        req = set(d.get("required", []))
        out += ["| field | type | | description |", "|---|---|---|---|"]
        for k, p in d.get("properties", {}).items():
            out.append(f"| `{k}` | {_type_of(p, defs)} | {'required' if k in req else ''} | {_desc(p, defs)} |")
        out.append("")
    out += ["### Forms", "", "| name | form |", "|---|---|"]
    for name, d in defs.items():
        if d.get("pattern"):
            pat = d["pattern"].replace("|", "\\|")
            out.append(f"| `{name}` | {_desc(d, defs) or ''} `{pat}` |")
    return "\n".join(out) + "\n"


def summary(record_type: str | None, cfg: dict, catalog: dict) -> str:
    """Plain text for agents: what a record of this type may contain, with every allowed value."""
    s = resolved(cfg, catalog)
    defs = s["definitions"]
    types = [record_type] if record_type else list(s["records"])
    out = []

    def show(name, d, indent=""):
        req = set(d.get("required", []))
        for k, p in d.get("properties", {}).items():
            ref = p.get("$ref", "").split("/")[-1] or (p.get("items", {}).get("$ref", "").split("/")[-1])
            target = defs.get(ref, {})
            vals = target.get("enum") or p.get("enum")
            line = f"{indent}{k}{'*' if k in req else ''}"
            if vals:
                line += ": " + " | ".join(map(str, vals))
            elif "const" in p:
                line += f": {p['const']}"
            elif target.get("pattern"):
                line += f": <{ref}> {target.get('description', '')}".rstrip()
            elif p.get("description"):
                line += f"  # {p['description']}"
            out.append(line)

    for t in types:
        d = defs[t]
        out.append(f"== {t}: {d.get('description', '').strip()}")
        show(t, d, "  ")
        if t == "vector":
            out.append("  vector keys by primitive:")
            for prim, vecs in (catalog.get("vectors") or {}).items():
                out.append(f"    {prim}: {' | '.join(vecs)}")
            for part in ("candidate", "check", "guard", "enumeration", "followup", "evidence"):
                out.append(f"  -- {part}:")
                show(part, defs[part], "    ")
        out.append("")
    out.append("* = required. Full reference: docs/schema.md. Check a file: python ledger.py check <file>.")
    return "\n".join(out)


GEN_START = "<!-- generated from schema.yaml by `python ledger.py schema --write-docs`; edit schema.yaml, not this block -->"
GEN_END = "<!-- end generated -->"


def write_docs(doc: Path, catalog: dict, check_only: bool = False) -> bool:
    """Replace the generated block in docs/schema.md. Returns True if it was already current."""
    text = doc.read_text(encoding="utf-8")
    if GEN_START not in text or GEN_END not in text:
        raise SystemExit(f"{doc} has no generated block markers")
    head, rest = text.split(GEN_START, 1)
    _, tail = rest.split(GEN_END, 1)
    new = f"{head}{GEN_START}\n\n{markdown(catalog)}\n{GEN_END}{tail}"
    current = new == text
    if not check_only and not current:
        doc.write_text(new, encoding="utf-8")
    return current


def lint_against_docs(sweep_doc: Path) -> list[str]:
    """Every sweep_class value must have a row in docs/sweep-classes.md (the commands live there)."""
    if not sweep_doc.exists():
        return []
    text = sweep_doc.read_text(encoding="utf-8")
    return [f"sweep_class '{v}' has no row in {sweep_doc.name}" for v in values("sweep_class")
            if not re.search(rf"`{re.escape(v)}`", text)]
