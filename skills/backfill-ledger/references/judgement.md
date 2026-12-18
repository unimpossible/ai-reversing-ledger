# Judgement: from a passage to a decision

The scan finds passages; it can't tell a result from a plan or a Linux note from a Windows one.
These are the calls you make. They exist because each one went wrong at least once in real notes.

## Results versus plans

A passage is evidence only if it says what was done and what was seen.

| the note says | record |
|---|---|
| "strace shows…", "live PoC…", "confirmed on the VM", output pasted | the check, `evidence_level: observed` |
| "decompiled FUN_…", "the code does…", RE of this binary | the check, `code` |
| vendor docs, man pages, defaults read from config | `documented` |
| "same as on Windows", "by analogy", another build or platform, inferred from error codes | `inferred` |
| "should", "likely", "probably", with nothing behind it | `asserted`, which decides nothing; usually just a follow-up |
| "worth checking", "next step", "TODO", "[ ]", "[~]", "unexplored" | a candidate with the check `untested` and a follow-up. Never a result |
| "KILLED", "DEAD", "CLOSED" | look for *why*. If the why is a host setting or guard, it's a guard fact (`blocked if`), not a plain fail |

A script with no recorded output is a lead, not evidence: `untested`, cite the script, add a follow-up
to find or re-run its output.

## Silence

If the notes don't speak to a row, leave it **not started**. Don't mark it n/a because nobody
mentioned it, and don't invent a candidate to make the row look covered. The point of the catalog
is to show what nobody looked at.

`applicable: false` needs a structural reason the route can't exist here, with a citation:
"no path is built from input", "the writes run in-process as the target's own uid", "the device
SDDL admits only SYSTEM and Administrators".

## Closures

- A **fuzz run with no crash** is `untested`, with the run described in the note. It isn't a fail.
- A fail **because of a host setting or guard** cites the fact as a guard, with `applies: yes|no`
  and a why. Check the fact's `applies_when` against this case: `protected_symlinks` covers sticky
  world-writable dirs, not every symlink.
- A **program-scoped guard can't close another program's case**; the build rejects it. If two
  binaries share a protection, record it for each.
- A **blocked case doesn't close its vector** unless the enumeration is complete. Only set
  `enumeration.complete: true` when the notes describe a method that covers every case: a full
  strace of the operation, every xref to the sink APIs, every dispatch case including defaults.

## Preconditions

What the attacker must already have goes in `needs:` as a tier (`tier:dtuser`) or as another goal or
case on the map (`S-L005:file-write@unpriv`, `V-L013#c1`). Notes often hide these in a clause:
"dtuser-only lead", "needs cluster/admin", "if the attacker is in the docker group". Never write a
precondition as prose, and never assume credentials.

## Contradictions

When two notes disagree (an early "closed" and a later "proven", or two agents' live results),
record the check as `disputed` and cite both. Don't pick the later one silently; corrections are
sometimes wrong too.

## Platform and build

Notes about the Windows build aren't evidence for the Linux one, and the reverse. The scan skips
files whose path names another platform. Inside a mixed note, check which build each sentence is
about. Something true on an old build but changed since is a `requires:` fact with `scope: build`
and `currently: false`.

## Duplicates

One bug can be the answer to several catalog rows: an O_CREAT without O_NOFOLLOW is a write sink,
a temp-file problem and a link-following problem. Recording it under each row it genuinely answers
is fine; say so in the note ("exploited through the link-following vector"). If an existing vector
already covers the row, update that vector rather than adding a second one.

## Citations

Cite `file.md#Heading` with the heading copied exactly, or `file.md: 'a short exact phrase'` when the
spot isn't a heading. Don't paraphrase an anchor: `cite-check` fails it, and the viewer can't jump there.

## Secrets

Engagement notes and scripts carry VM passwords, sudo passwords, tokens and SSH details. Never copy
them into records, notes, follow-ups or decisions files, even when they're in the passage you're citing.
