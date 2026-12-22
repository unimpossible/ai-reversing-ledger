# Naming

Names are how records, notes, scripts and evidence find each other. `ledger.py build` checks the
rules marked **(checked)**; the rest show up as warnings in `REVIEW.md` under "Naming". Use
`ledger.py new` to create records and you get correct names for free.

## Record IDs (checked)

`<KIND>-<P><NNN>`

| Part | Values |
|---|---|
| KIND | `V` vector · `S` surface · `F` fact · `SW` sweep |
| P | platform letter: `L` linux · `W` windows · `M` macos · `A` android · `I` ios · `X` any / cross-platform |
| NNN | three digits, zero-padded, counted per KIND + P |

Examples: `V-L014`, `S-W003`, `F-X002`, `SW-L001`. Candidates inside a vector are `c1`, `c2`, … and referred to as `V-L014#c2`.

- The platform letter must match the record's `platform` field (`X` ↔ `any`).
- IDs are never reused or renumbered. A retired record stays, with `status: superseded`.
- Refer to records by ID everywhere: in notes, script headers, commit messages, chat.

## Record files (checked)

`<folder>/<ID>-<slug>.md`, where the folder matches the kind (`vectors/`, `surfaces/`,
`facts/`, `sweeps/`) and the slug is lowercase kebab-case, at most 48 characters, made from
the title when the record is created. If the title changes later, the file name may keep its old
slug; the ID prefix is what matters.

## Titles

- Vector: the route, short, e.g. `Symlink at spool/<pid>.tmp`. Candidate: the concrete case, e.g.
  `Plant spool/<pid>.tmp → /etc/cron.d/x before acmed opens it`. State the attempt, not the outcome:
  the checks say whether it works.
- Surface: `<path or name> (<mode / ACL as observed>)`, e.g. `agent/runtime/ (1777 root:root)`.
- Fact: the condition, checkable as written, e.g. `fs.protected_symlinks = 1`.
- Sweep: `<platform> <scope> sweep (<script>)`.

## Binaries and functions (checked, as warnings)

- **Program name:** the decompiler project name. With pyghidra-mcp that's
  `<file name>-<first 6 hex of SHA-1>`, e.g. `acmed-1a2b3c`, `acmesvc.exe-9f00c1`. Use it
  in `where` and function references. Two builds of the same file get different names, so a record can't silently
  cover the wrong build.
- **Function reference:** `<program>:<FUN_xxxxxxxx | 0x<addr> | Symbol::name>`, e.g.
  `acmed-1a2b3c:FUN_00403c10`. Renamed functions keep their address in the reference
  (`acmesvc.exe-9f00c1:0x140073ef10`), because names change and addresses don't.
- **Build:** the vendor's version string in `build.agent`, e.g. `1.343.57.20260720-161218`.

## Scripts (warnings)

`<area>_<verb>[_<detail>].<ext>`, lowercase snake case.

- `area` is a short subsystem name (`ipc`, `shm`, `dumpproc`, `eec`, `pipe`, `acl`).
- `verb` is one of: `recon`, `sweep`, `probe`, `poc`, `fuzz`, `trace`, `capture`, `forge`, `harness`, `util`.
- **No iteration suffixes** (`2.sh`, `_v3`, `_new`, `_final`). Edit the script and let git keep the
  history, or create a differently named script with `# supersedes: <old name>`.
- Header lines, in the first 10 lines:
  ```
  # evidence-for: V-L014            (one or more IDs, or "scratch")
  # supersedes: dumpproc_poc.sh     (optional)
  # run as: junkuser on ubuntu24, agent 1.343.57
  # success looks like: <output line or state>
  ```
  `evidence-for: scratch` marks a throwaway script, so `REVIEW.md` doesn't count it as missing
  evidence.

## Evidence (checked by `run_evidence`)

`ledger/evidence/<ID>/<yyyymmddThhmmssZ>_<script or command>.txt`, written by
`scripts/run_evidence.sh` / `.ps1`. Cite the path in `evidence.outputs`.

## Notes

`<notes>/<area>/<YYYY-MM-DD>_<topic>.md`, so a directory listing sorts by date. Mention the record
IDs a note supports in its first lines (`Records: V-L014, S-L005`) so a reader can get from the
note to the record.
