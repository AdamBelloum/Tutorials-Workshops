#!/usr/bin/env bash
# Workshop-owned FL reset entry point.
# Participant workspaces, account options and neutral reconciliation remain global.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: reset-federated-learning-workshop.sh --runtime-only|--data-only

--runtime-only  Stop the Flower server and remove the number of rounds and
                clients set by the organiser. Run this first.
--data-only     Remove the generated FL data from the workers, then the
                generated partitions and readiness-check logs on this machine.
                Participant servers must be stopped.

Both are safe to repeat. The installed Flower service, application files,
dependencies and data/source/train.csv are preserved.

Full workshop reset is NOT verified by this local helper; the global reset
handles participant workspaces, accounts and neutral reconciliation.
USAGE
}

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
  usage
  exit 0
fi

if [[ $# -ne 1 || ( "$1" != --runtime-only && "$1" != --data-only ) ]]; then
  usage >&2
  exit 2
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

reset_runtime() {
  local manager="$SCRIPT_DIR/manage-flower-server.sh" status
  [[ -x "$manager" ]] || fail "Missing executable Flower manager: $manager"

  printf '%s\n' 'FL reset: stopping the Flower server and removing its organiser parameters.'
  if "$manager" reset; then
    printf '%s\n' \
      'FL runtime stop verified and organiser parameters removed; installed assets preserved.' \
      'FL data cleanup and full workshop reset are NOT verified.'
  else
    status=$?
    printf '%s\n' 'ERROR: FL runtime reset failed; cleanup remains unverified.' >&2
    exit "$status"
  fi
}

reset_data() {
  local context="$SCRIPT_DIR/../lib/workshop-context.sh"
  local partitions="$SCRIPT_DIR/reset_fl_partitions.py"
  local playbook status

  [[ -r "$context" ]] || fail "Missing workshop context helper: $context"
  # shellcheck source=../lib/workshop-context.sh
  source "$context"
  load_workshop_context
  playbook="$WORKSHOP_CONTEXT_REPOSITORY_ROOT/playbooks/reset-fl-worker-data.yml"

  # Check everything that is needed before removing anything.
  [[ -r "$playbook" ]] || fail "Missing FL worker-data cleanup playbook: $playbook"
  [[ -r "$partitions" ]] || fail "Missing FL partition cleanup helper: $partitions"
  command -v ansible-playbook >/dev/null 2>&1 ||
    fail 'Required command not found: ansible-playbook.'

  printf '%s\n' 'FL reset: removing generated FL data from the workers.'
  if ansible-playbook -i "$DIGITAFRICA_INVENTORY" "$playbook" \
    -e "fl_reset_worker_group=$DIGITAFRICA_DEPLOYMENT_WORKER_GROUP"; then
    printf '%s\n' 'FL worker-data cleanup verified; installed application assets preserved.'
  else
    status=$?
    printf '%s\n' 'ERROR: FL worker-data cleanup failed; cleanup remains unverified.' >&2
    exit "$status"
  fi

  printf '%s\n' 'FL reset: removing generated partitions on this machine; preserving the source data.'
  if python3 "$partitions" --repository-root "$WORKSHOP_CONTEXT_REPOSITORY_ROOT"; then
    printf '%s\n' 'Local FL partition cleanup verified.'
  else
    status=$?
    printf '%s\n' 'ERROR: Local FL partition cleanup failed; cleanup remains unverified.' >&2
    exit "$status"
  fi

  # Written by check-workshop-readiness.sh, one for every check.
  printf '%s\n' 'FL reset: removing the readiness-check logs on this machine.'
  find "${TMPDIR:-/tmp}/" -maxdepth 1 -type f -user "$(id -u)" \
    -name 'edge-ai-workshop-wizard-[0-9]*T[0-9]*.log' -print -delete ||
    fail 'Could not remove the readiness-check logs; cleanup remains unverified.'
  printf '%s\n' 'Full workshop reset is NOT verified by this local helper.'
}

case "$1" in
  --runtime-only) reset_runtime ;;
  --data-only) reset_data ;;
esac
