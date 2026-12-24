# Surface classes and how to enumerate each completely

Use these class names as `sweep_class` on surfaces and in a sweep's `classes_covered` /
`classes_missing`, so `ledger.py` can report blind spots.

Rules that apply to every class:
- **Don't filter by vendor name or known ports.** Injected libraries, helpers and children run
  under other names. Map results to the target by PID tree, owning user, or binary path instead.
- **No `| head`.** Save the full raw output (`scripts/run_evidence.sh SW-L001 -- <cmd>`). Triage
  afterwards in the sweep record.
- **Search the whole filesystem view the privileged process has**, not just the install tree.
  Collect the real path set by tracing the process (strace / Procmon) over a few minutes and while
  triggering its features.
- **Test access as the attacker tier**, e.g. `sudo -u <attacker> test -w <path>` or accesschk for
  the Users/Everyone/INTERACTIVE groups. Don't infer access from mode bits alone.
- **Record host settings as facts as you go** (list at the bottom).

## Linux

| class | enumerate with |
|---|---|
| `file-caps` | `getcap -r / 2>/dev/null` (whole fs) |
| `setuid-setgid` | `find / -xdev -perm /6000 -type f -ls` |
| `process-caps` | for every pid: `grep -E 'Uid|CapEff' /proc/<pid>/status`, keep any with non-zero CapEff or uid 0 |
| `world-writable-in-tree` | `find <roots> -xdev -perm -0002 ! -type l -ls` (exclude symlinks; mode 777 on a link means nothing) |
| `paths-outside-tree` | `strace -f -e trace=%file -p <pid>` per privileged process, union of absolute paths; check each with `test -w` as the attacker |
| `files-read-by-privileged-procs` | same trace, filter `openat(...O_RDONLY...)` and `stat`/ENOENT polls on attacker-writable paths |
| `tmp-files` | trace for `/tmp`, `/var/tmp`, `/dev/shm` paths; `find /tmp /var/tmp -user <svc-user>` |
| `unix-sockets-in-tree` | `find / -xdev -type s -ls` |
| `unix-listeners-by-name` | `ss -xlp` (no grep) |
| `abstract-unix-sockets` | `grep ' @' /proc/net/unix`, map inode → pid via `ss -xlp` |
| `tcp-udp-listeners-by-name` | `ss -lntup` (no grep), map pid → exe |
| `sysv-ipc` | `ipcs -a`, `ipcs -m -p` (creator/last pid); note perms column |
| `posix-shm` | `ls -la /dev/shm` |
| `mqueue` | `ls -la /dev/mqueue` |
| `watchdog-pipes` / fifos | `find / -xdev -type p -ls` |
| `dbus` | `busctl list`, then `busctl introspect` for names owned by target pids |
| `netlink` | `ss -f netlink -p` |
| `core-pattern` | `cat /proc/sys/kernel/{core_pattern,core_pipe_limit}`, `/proc/sys/fs/suid_dumpable`, plus the agent's own crash-handler config |
| `ld-so-preload` | `/etc/ld.so.preload` content + perms, perms of every listed lib and its dir, `/etc/ld.so.conf.d/` |
| `init-systemd-cron` | `systemctl list-units --all`, `systemctl cat <unit>` for target units, timers, `/etc/cron*` |
| `ebpf-progs` | `bpftool prog show`, `bpftool map show`, perms under `/sys/fs/bpf` |
| `container-injection-mounts` | start a fresh container, read `/proc/<ctr-pid>/mountinfo` for injected host paths and rw flags |
| `exec-classification-inputs` | trace privileged processes for reads of other processes' `/proc/<pid>/{cmdline,exe,environ,root}` and for ELF parsing of attacker binaries |
| `config-dir-perms` | `ls -ld` every config/runtime dir the trace shows, plus group membership of the attacker |
| `sdk-endpoint` | product-specific; enumerate via the listener classes above rather than by name |
| `captured-traffic` | processes that read traffic they didn't listen for: `getcap` / CapEff for `cap_net_raw` and `cap_bpf`, `ss -0 -p` (packet sockets), pcap or eBPF imports. Remote input, even with no open port |
| `tailed-log-files` | log rules in the product's config or console × writability of each path by the attacker tier |
| `plugin-interpreters` | bundled interpreters and plugin runtimes the agent starts: their processes, module search paths, working directories, and who can change the plugin's configuration |
| `outbound-connections` | connections the product opens: `ss -tnp` while it starts, updates and idles; its server list, proxy and CA settings; every fallback address |
| `pushed-commands` | settings, code and actions the cloud can send: message types in the binary, the vendor's API and permission docs, and what changes on disk after a change in the console |
| `in-process-request-hooks` | code the product loads into other applications that reads their requests: headers, cookies, special URLs, beacons. List the hooks per language agent |
| `cloud-endpoints` | APIs and consoles in the vendor's cloud and any relay (gateway, proxy) in front of them, per credential type. Check the programme scope first |

## Windows

| class | enumerate with |
|---|---|
| `fs-acl-programdata` / `fs-acl-programfiles` | `accesschk -uwdsq Users <root>`, repeat for `Everyone`, `"Authenticated Users"`, `INTERACTIVE`; or `icacls <root> /T` and filter ACEs |
| `service-config` | `sc qc` + `sc sdshow` per service; `Get-CimInstance Win32_Service` for unquoted `PathName`; ACL of `HKLM\SYSTEM\CurrentControlSet\Services\<svc>` |
| `named-pipes-by-name` | list **all** of `\\.\pipe\`, map server pid with a handle tool, read each DACL directly (`accesschk -lv \pipe\<name>`). "All pipe instances are busy" is not access denied. |
| `tcp-udp-listeners` | `Get-NetTCPConnection -State Listen`, `Get-NetUDPEndpoint`, with `OwningProcess` |
| `alpc-ports` / `named-sections-object-manager` | NtObjectManager module (`Get-AccessibleObject` and related cmdlets; check names in your version), or WinObj |
| `device-objects` | NtObjectManager `Get-AccessibleDevice`, or read the driver's device SDDL |
| `registry-acl` | `accesschk -kwsu Users HKLM\SOFTWARE\<vendor>` |
| `scheduled-tasks` | `schtasks /query /v /fo csv`, ACLs on `C:\Windows\System32\Tasks\*` |
| `com-servers` | out-of-process COM servers the agent registers: `HKLM\SOFTWARE\Classes\CLSID\*\LocalServer32` and AppIDs pointing at agent binaries; launch/access permissions with OleViewDotNet or `Get-ComClass` (NtObjectManager) |
| `dll-search-order` | Procmon on each privileged agent process, filter `NAME NOT FOUND` for `.dll`; check every searched directory (and each `PATH` entry) with `accesschk -dwq Users <dir>` |
| `wer-crash-handlers` | `HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\RuntimeExceptionHelperModules` and `\LocalDumps`, plus any vendor crash handler (its triggering conditions and the dirs it writes to) |

## Host settings to record as facts

Linux: `fs.protected_symlinks`, `fs.protected_regular`, `fs.protected_hardlinks`,
`fs.protected_fifos`, `kernel.yama.ptrace_scope`, `kernel.apparmor_restrict_unprivileged_userns`,
`kernel.unprivileged_userns_clone`, `kernel.unprivileged_bpf_disabled`, `fs.suid_dumpable`,
attacker's group memberships, Docker userns-remap/rootless.

Windows: OS build, UAC level and whether your test shell is Medium or High integrity (an OpenSSH
admin session is High), `SeCreateSymbolicLinkPrivilege` holders, Developer Mode, Defender/ASR
state.
