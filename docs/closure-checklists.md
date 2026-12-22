# What closing a vector must have checked

A closed vector says "no way in by this route". Use the relevant list when you set
`enumeration.complete: true` and mark candidates' checks `fails`: record how you covered each line in
`enumeration.method`, and anything you could not check in `enumeration.gaps` (which keeps the vector
open). If a line's answer depends on the host or the build, it's a fact: record it and cite it as a
guard, which makes the candidate `blocked-if` rather than `blocked`.

## For every vector
- [ ] Attacker tier stated, and you tested **as** that tier (not from an admin shell or High IL).
- [ ] Build and binary IDs recorded; live binary matches the one in Ghidra (hash or size).
- [ ] **Reach:** can the attacker make the consumer act at all, on demand or on a schedule?
- [ ] **Effect:** when it acts, does attacker input reach the primitive?
- [ ] **Delivery, not just acceptance:** input accepted by a transport (socket accept, pipe
      connect, queue mint) is not input delivered to the handler. Show the handler ran (log line,
      trace, breakpoint).
- [ ] Every dispatch case enumerated, including the default case and any runtime-registered
      handlers.
- [ ] Every caller of the sink: direct xrefs, data refs, vtables/function-pointer tables, exports,
      callbacks, lookups by string (`dlsym`, `GetProcAddress`).
- [ ] Other processes that touch the same path or object (helpers, installers, updaters, crash
      handlers), not only the one you traced.

## file-write / file-read
- [ ] All writers/readers of the path over a trigger window (strace `%file` / Procmon).
- [ ] Open flags: `O_NOFOLLOW`, `O_EXCL`, `O_CREAT`, `O_TRUNC`, `O_APPEND`; Windows
      `FILE_FLAG_OPEN_REPARSE_POINT`, create disposition.
- [ ] Temp-then-rename patterns: what the rename lands on, and whether a pre-existing target
      changes behaviour (create vs overwrite).
- [ ] `chown`/`chmod` vs `lchown`/`fchown`/`fchmod` after the write.
- [ ] Parent dir owner, mode, sticky bit; who can pre-create the dir or name.
- [ ] Name predictability (pid, timestamp resolution) and the race window.
- [ ] Kernel or OS link protections that apply (`protected_*`, Windows hardlink/junction rules,
      owner-aware reparse checks) → facts.
- [ ] Namespace or root view used for the path (`setns`, `chroot`, `/proc/<pid>/root`).
- [ ] Content control: what bytes land, and where read content goes (world-readable output,
      network, logs).

## perm-change
- [ ] Is the target path fixed, or attacker-influenced?
- [ ] Is the call link-following? What uid/gid does it set, and does the attacker belong to that group?

## code-exec
- [ ] Every exec site: `execv*`, `system`, `popen`, `posix_spawn`, `fexecve`, `CreateProcess*`
      (and whether it searches PATH).
- [ ] Where argv, env and the target path come from; `getenv` vs `secure_getenv` in privileged code.
- [ ] Config- or cluster-driven exec targets, and who can write that config.
- [ ] Plugin/extension loading: signature check and its ordering relative to use (TOCTOU).
- [ ] Library loading: preload files, `LD_*`, DLL search order, writable dirs on the search path.
- [ ] Who can execute the privileged binary at all (mode, group, ACL).

## mem-safety
- [ ] Input provably reaches the parser (see "Delivery, not just acceptance").
- [ ] Each length or offset field checked against the real buffer size; subtractions checked
      for underflow; signedness of compares.
- [ ] Fuzzing was schema-aware (valid framing and checksums, real message types), not only
      random bytes.
- [ ] **A fuzz-only negative is `untested`.** A `fails` needs a bounds argument from the code, or
      proof that the input never reaches the parser.

## integrity
- [ ] Which trusted consumer accepts it, and where the data ends up (local state, tenant, other hosts).
- [ ] Server-side filtering or reconciliation (check the authoritative view, not a derived chart).
- [ ] By design vs crossing a boundary: would the attacker's own data have landed there anyway?

## control (auth bypass)
- [ ] Peer authentication: `SO_PEERCRED` / `getpeereid`, `ImpersonateNamedPipeClient`,
      `GetNamedPipeClientProcessId`, token checks.
- [ ] DACL or mode read directly, not inferred from error codes or "busy".
- [ ] Which privileged operations the control path can start, enumerated like dispatch cases above.

## dos
- [ ] Crash vs graceful restart; whether repeatable; whether it blocks monitoring or security
      features (often the real impact).
