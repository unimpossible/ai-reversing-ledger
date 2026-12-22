# ledger map (viz/)

A drill-down map of a v0.3 ledger build: **program → surface → goal → vector → case**, with the
facts the checks rest on in an Environment strip at the top. You can triage from it: mark cases
not feasible, rule out vectors, flag follow-ups, and read the cited evidence. Every edit is written
back into the ledger's markdown records, so it shows up in `git diff` like any other change.

```
cd viz
npm install                                          # once
npm start                                            # fictional acme example (editable)
npm start -- E:\Projects\hackerone\x\ledger         # a real ledger: editable
npm start -- E:\Projects\hackerone\x\ledger --user jonathan --rebuild
npm start -- path\to\ledger\build\ledger.json      # a build only: read-only
```

Open http://127.0.0.1:8077 (`PORT` changes it). It listens on 127.0.0.1 only and refuses
cross-origin writes, because the ledger holds undisclosed findings.

- `--user` is stamped on edits and follow-ups (default `$LEDGER_AUTHOR`, then your login).
- `--rebuild` rebuilds on every page load, to pick up changes agents or your editor made.
- The server rebuilds with `python` on Windows and `python3` elsewhere; `PYTHON` overrides it.

## Reading the map

- **Order and colour:** attacker-favourable first, closed work last and greyed out. *Hide closed*
  drops blocked and closed nodes, except the one you have selected and anything a what-if changed.
  *Hide not started* drops catalog vectors nobody has a record for.
- **Stripe and label:** the computed status. Red = found, orange = found if a fact holds,
  purple = disputed, amber = open, blue = closed only by a fact, grey = closed. Dashed boxes are
  catalog vectors nobody has started.
- **R C E** on a case: reach, control, effect. All three must hold.
- **Pills** under a case:
  - `blocked if A-…`: a guard;
  - `works if A-…`: a requirement;
  - `needs …`: an attacker precondition; click it to jump there;
  - `A-… doesn't apply`.
  ⚠ marks a weak fact or a precondition that isn't found.
- **⚑n** shows open follow-ups. On a collapsed node it counts everything underneath.
- **Environment:** hover a fact to outline every case that cites it. Click it for "what if this
  is false?"; right-click it for its record.

## Editing

| where | action | writes |
|---|---|---|
| case | **Not feasible…** / **Edit a check…** | `checks.<reach/control/effect>`: result, evidence level, note (markdown), optional guard fact; stamped `by` / `date` |
| case | **Edit case…** | `title`, `where` |
| vector | **Mark n/a…** / **Undo n/a** | `applicable: false` + `reason` |
| not-started vector | **Start this vector**, **Mark n/a…**, **Follow up…** | creates the record with `ledger.py new vector` first |
| vector, fact, surface | **Edit notes** | the record's markdown body |
| fact | **Edit fact…** | `evidence_level`, `controlled_by`, `currently`, `applies_when` |
| anything | **Follow up…** | appends to `followups:` |

Every edit is checked against `schema.yaml` before it's kept: a value the schema doesn't allow is
refused and the file is left as it was. The dropdowns come from the schema too. The server changes
only those fields. IDs, surfaces, evidence lists and everything else stay
read-only here, and comments and formatting in the YAML are kept (round-trip editing with the
`yaml` package). If a file changed on disk since you loaded it, for example because an agent wrote
it, the edit is refused with a 409. Reload and redo it.

**"Not feasible" still follows the evidence rules.** You choose the evidence level:
- `observed`, `code` or `documented` closes the case (`blocked`).
- `inferred`, or citing a fact, gives `blocked if`.
- `asserted` is recorded, but the case stays open, because asserted evidence decides nothing.

To park something without evidence, use a follow-up.

A blocked case closes its **vector** only when the vector's enumeration is also complete. Closed
cases grey out straight away, but their vector stays amber until someone records the enumeration.

## Follow-ups and the to-do list

Follow-ups live on the record they're about, so they travel with it in git:

```yaml
followups:
  - {text: "Walk the plugin table at 0x6040a0", next: true, done: false, by: jonathan, added: 2026-12-18}
```

**To-do** in the header lists them: *Next*, then *Later*, then *Done*. You can tick, star and jump
from there, and export Markdown, CSV or JSON, or copy the Markdown. `ledger.py build` also writes
`build/TODO.md`, so the list exists without the viewer.

## Evidence documents

Click a doc, script or output under **Evidence** to open it rendered in place: Markdown via
marked, code via highlight.js.

- **`file.md#Heading`:** jumps to that heading. If there's no such heading, it highlights the
  text instead; Dynatrace citations like `#runtime/` are text.
- **`file.md: 'quote'`:** highlights the quote.
- **A citation with no anchor:** highlights the vector's functions and record IDs. Use ↑ ↓ to step
  through matches.
- **Links between notes:** open in the same viewer.

Only files the ledger cites, plus `.md` files in the notes folder, are served, and only from inside
the engagement folder. Cited paths that don't exist are looked up by file name, and the viewer says
when it did that.

## Components

Nothing hand-rolled where a standard part exists:

- marked: Markdown;
- DOMPurify: sanitising agent-written Markdown before it's shown;
- highlight.js: code;
- EasyMDE (CodeMirror), with Font Awesome 4 icons: every Markdown field;
- `yaml`: round-trip frontmatter edits on the server;
- native `<dialog>`: dialogs.

The map layout is still custom SVG, because nodes have variable heights. `d3-flextree` is the
library to swap in if it grows.

## Not done yet

- One what-if fact at a time (the build precomputes single flips).
- No undo in the viewer; use git.
- No live push when files change underneath; use Reload or `--rebuild`.
