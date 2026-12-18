#!/usr/bin/env bash
# Run a command and keep its full output as citable evidence for a ledger record.
#   run_evidence.sh <record-id> -- <command> [args...]
#   run_evidence.sh C-L034 -- ssh vm 'sudo -u junkuser bash -s' < staging/shm_poll.sh
# Writes $LEDGER_DIR/evidence/<record-id>/<UTC-timestamp>_<cmd>.txt with a header (command, host,
# exit code) and prints the path plus sha256 to cite in evidence.outputs. LEDGER_DIR defaults to ./ledger.
set -u
if [ $# -lt 3 ] || [ "$2" != "--" ]; then
  echo "usage: $0 <record-id> -- <command> [args...]" >&2; exit 2
fi
id=$1; shift 2
dir="${LEDGER_DIR:-ledger}/evidence/$id"
mkdir -p "$dir"
name=$(basename -- "$1" | tr -d '\n' | tr -c 'A-Za-z0-9._-' '_')
ts=$(date -u +%Y%m%dT%H%M%SZ)
out="$dir/${ts}_${name}.txt"
{
  echo "# record: $id"
  echo "# when:   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# host:   $(hostname)"
  printf '# cmd:   '; printf '%q ' "$@"; echo
  echo "# ----"
} > "$out"
"$@" 2>&1 | tee -a "$out"
rc=${PIPESTATUS[0]}
echo "# ---- exit: $rc" >> "$out"
sum=$(sha256sum "$out" 2>/dev/null | cut -d' ' -f1 || shasum -a 256 "$out" | cut -d' ' -f1)
echo
echo "evidence: $out"
echo "sha256:   $sum"
exit "$rc"
