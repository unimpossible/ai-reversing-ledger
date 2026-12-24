# ledger map (viz/)

A drill-down map of a v0.3 ledger build: **program → surface → goal → vector → case**, with the
facts the checks rest on in decks of cards at the top. You can triage from it: mark cases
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

- **From / Gets / Depends on:** the filters: where the attacker starts, what they get, and what the answer
  depends on. Tick several in one menu to see any of them; the three menus combine. The number is how many goals
  (or cases, for *Depends on*) are left, so `0` is a question nobody has asked. Program and surface statuses
  count only what passes. *Depends on* uses the facts that decide a case: its guards if it's blocked, otherwise
  what it needs.
- **View:** sort by status (attacker-favourable first, closed work last and greyed) or by newest first, and hide
  closed or not-started nodes. The button is outlined while something is hidden. Hiding closed nodes keeps the one
  you have selected and anything a what-if changed. Recency uses the newest date on a case's checks and
  follow-ups, else its file's modification time, which a fresh `git clone` resets.
- **Facts:** three decks, by who decides the fact: the product, the operating system, or an admin. Click a deck to
  fan out its cards. Hover a card to outline every case that cites it, click it for its record, or flip its switch
  to ask what changes if it were the other way. Orange marks what to be careful with: weak evidence, false on the
  current build, or not known to be the default. Fact IDs in the side panel open the record too.
- **Positions:** every place an attacker can start (host, network, cloud) against what they get: found, tried,
  or only listed. Click a cell to filter the map to it. Positions ruled out in `ledger.yaml` show the reason.
- **♡** in the side panel saves a vector or case for you to come back to. Saved ones get a ♥ on the map and are listed
  under **Saved** in the header. They're kept in your browser's local storage per engagement, not in the ledger, so
  agents never see them, and another browser or port has its own list. For work that needs doing, use a follow-up.
- **Find:** opens only the branches that lead to a match; everything else is collapsed and greyed.
  Clearing it puts back what was open before.
- **Footer:** goals per status for whatever the filters leave. Hover a status for what it means.
- **Stripe and label:** the computed status. Red = found, orange = found if a fact holds,
  purple = disputed, amber = open, blue = closed only by a fact, grey = closed. Dashed boxes are
  catalog vectors nobody has started.
- **R C E** on a case: reach, control, effect. All three must hold.
- **Pills** under a case:
  - `blocked if F-…`: a guard;
  - `works if F-…`: a requirement;
  - `needs …`: an attacker precondition; click it to jump there;
  - `F-… doesn't apply`.
  ⚠ marks a weak fact or a precondition that isn't found.
- **⚑n** shows open follow-ups. On a collapsed node it counts everything underneath.

Drag the side panel's left edge to resize it, or focus the edge and use ← →. Double-click it for the default width.

The page opens as you left it: filters, sort, what's hidden, open decks and branches, the open record, the
side panel's width and the scroll position. They're kept in one cookie per engagement in your browser. A search or a what-if isn't kept, so
the map never opens showing something the ledger doesn't say.

If the page shows a build message instead of the map, the ledger didn't build or was built by another version
of the tool; the message says what to run.

## Editing

| where | action | writes |
|---|---|---|
| case | **Not feasible…** / **Edit a check…** | `checks.<reach/control/effect>`: result, evidence level, note (markdown), optional guard fact; stamped `by` / `date` |
| case | **Edit case…** | `title`, `where` |
| vector | **Mark n/a…** / **Undo n/a** | `applicable: false` + `reason` |
| not-started vector | **Start this vector**, **Mark n/a…**, **Follow up…** | creates the record with `ledger.py new vector` first |
| vector, fact, surface | **Edit notes** | the record's markdown body |
| fact | **Edit fact…** | `evidence_level`, `controlled_by`, `currently`, `on_default_install`, `applies_when` |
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
