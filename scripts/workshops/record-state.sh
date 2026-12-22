#!/usr/bin/env bash
# Record what exists on the organiser machine, the control plane and the
# workers, or compare a record with state_S0. Read-only: it changes nothing.
#
# state_S0 is the state before any workshop is published. A record made after
# Reset active workshop should show no differences with it.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage:
  record-state.sh FILE                     Record the current state in a new FILE
  record-state.sh --state-s0 RECORD FILE   Make state_S0 from a record
  record-state.sh --compare BEFORE AFTER   Show what was removed (-) and added (+)

A record is written only when every machine could be read completely.
state_S0 keeps the server and one worker, so it stays valid when the number of
workers changes. It can be made only when all recorded workers are in the same
state. The comparison checks every worker against that one worker.
A changed file appears twice: once removed, once added.
Not recorded: Keycloak accounts (use "Show participant-account status" in the
organiser menu) and container images held by k3s.

Exit status: 0 recorded, or no differences; 1 differences; 2 error.
USAGE
}

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
  usage
  exit 0
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
recorder="$SCRIPT_DIR/lib/record_state.py"
comparer="$SCRIPT_DIR/lib/compare_state.py"
umask 077

if [[ "${1:-}" == --compare ]]; then
  [[ $# -eq 3 ]] || { usage >&2; exit 2; }
  exec python3 "$comparer" compare "$2" "$3"
fi
if [[ "${1:-}" == --state-s0 ]]; then
  [[ $# -eq 3 ]] || { usage >&2; exit 2; }
  [[ ! -e "$3" ]] || fail "File already exists: $3"
  state="$(python3 "$comparer" state-s0 "$2")" || exit 2
  printf '%s\n' "$state" >"$3"
  printf 'Wrote state_S0 (server and one worker) to %s\n' "$3"
  exit 0
fi

[[ $# -eq 1 && "$1" != -* ]] || { usage >&2; exit 2; }
output="$1"
[[ ! -e "$output" ]] || fail "File already exists: $output"

# shellcheck source=lib/workshop-context.sh
source "$SCRIPT_DIR/lib/workshop-context.sh"
load_workshop_context || exit 2
# shellcheck source=../lib/common.sh
source "$SCRIPT_DIR/../lib/common.sh"

hosts="$(ansible-inventory -i "$DIGITAFRICA_INVENTORY" --list | python3 -c '
import json, sys
inventory = json.load(sys.stdin)
for role, group in zip(("control-plane", "worker"), sys.argv[1:]):
    names = inventory.get(group, {}).get("hosts", [])
    if not names:
        raise SystemExit("no hosts in inventory group " + group)
    for name in names:
        print(role, name)
' "$DIGITAFRICA_DEPLOYMENT_GROUP" "$DIGITAFRICA_DEPLOYMENT_WORKER_GROUP")" ||
  fail "Could not read the hosts from $DIGITAFRICA_INVENTORY"

temporary="$(mktemp "$output.XXXXXX")" || fail "Cannot write next to $output"
trap 'rm -f -- "$temporary"' EXIT

record_host() {
  local role="$1" host="$2" script reply encoded
  local -a arguments=("$role" "$host")
  [[ "$role" != control-plane ]] || arguments+=("$DIGITAFRICA_NAMESPACE")
  [[ -z "${WORKSHOP_RUNTIME_ROOT:-}" ]] || arguments+=("$WORKSHOP_RUNTIME_ROOT")
  [[ -z "${FLOWER_RUNTIME_ROOT:-}" ]] || arguments+=("$FLOWER_RUNTIME_ROOT")
  script="$(printf 'python3 -'; printf ' %q' "${arguments[@]}"
    printf " <<'RECORD_STATE'\n"; cat -- "$recorder"; printf 'RECORD_STATE\n')"
  if ! reply="$(run_inventory_target_remote "$host" "$script" </dev/null 2>&1)"; then
    printf '%s\n' "$reply" >&2
    return 1
  fi
  encoded="$(sed -n 's/^RECORDED-STATE:\([A-Za-z0-9+/=]*\):END$/\1/p' <<<"$reply")"
  [[ -n "$encoded" ]] || return 1
  base64 -d <<<"$encoded"
}

{
  printf '# Recorded state\n# Date: %s\n# Repository: %s\n' \
    "$(date -Is)" "$(git -C "$REPOSITORY_ROOT" rev-parse HEAD)"
} >"$temporary"

printf 'Recording organiser machine...\n'
printf '# Machine: organiser organiser\n' >>"$temporary"
python3 "$recorder" organiser organiser "$REPOSITORY_ROOT" >>"$temporary" ||
  fail 'The organiser machine could not be recorded; no record was written.'
while read -r role host; do
  printf 'Recording %s (%s)...\n' "$host" "$role"
  printf '# Machine: %s %s\n' "$role" "$host" >>"$temporary"
  record_host "$role" "$host" >>"$temporary" ||
    fail "$host could not be recorded; no record was written."
done <<<"$hosts"

mv -n -- "$temporary" "$output"
printf 'Recorded %s items in %s\n' "$(grep -vc '^#' -- "$output")" "$output"
