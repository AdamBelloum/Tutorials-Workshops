#!/usr/bin/env bash
# Workshop-owned HPC reset entry point.
# Participant workspaces, account options and neutral reconciliation remain global.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: reset-workshop.sh --runtime-only --module openmp-01-basics|mpi-01-basics

Remove the HPC staging folders on the control plane and the workers:
  /opt/digitafrica/hpc
  /opt/digitafrica/hpc-runtime
Both modules share these folders, so either module removes them. Safe to repeat.
Prepare the HPC workshop again to restore them.

Requires stopped participant servers. This helper does not stop servers or remove
participant workspaces, accounts or the HPC runtime ConfigMap; the global reset does.

Full workshop reset is NOT verified by this local helper.
USAGE
}

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
  usage
  exit 0
fi

if [[ $# -ne 3 || "$1" != --runtime-only || "$2" != --module ]]; then
  usage >&2
  exit 2
fi
case "$3" in
  openmp-01-basics|mpi-01-basics) ;;
  *)
    printf 'ERROR: Unsupported HPC module: %s\n' "$3" >&2
    usage >&2
    exit 2
    ;;
esac

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/workshop-context.sh
source "$SCRIPT_DIR/../lib/workshop-context.sh"
load_workshop_context

command -v ansible-playbook >/dev/null 2>&1 || {
  printf 'ERROR: Required command not found: ansible-playbook\n' >&2
  exit 2
}
for group in "$DIGITAFRICA_DEPLOYMENT_GROUP" "$DIGITAFRICA_DEPLOYMENT_WORKER_GROUP"; do
  [[ "$group" =~ ^[A-Za-z_][A-Za-z0-9_-]*$ && "$group" != all && "$group" != ungrouped ]] || {
    printf 'ERROR: Expected a single inventory group name: %s\n' "$group" >&2
    exit 2
  }
done

printf '%s\n' 'HPC reset: removing the staging folders shared by OpenMP and MPI.'
if ansible-playbook -i "$DIGITAFRICA_INVENTORY" \
  "$WORKSHOP_CONTEXT_REPOSITORY_ROOT/playbooks/reset-hpc-staging.yml" \
  -e "hpc_reset_hosts=$DIGITAFRICA_DEPLOYMENT_GROUP:$DIGITAFRICA_DEPLOYMENT_WORKER_GROUP"; then
  printf '%s\n' \
    'HPC cleanup verified: the staging folders are absent.' \
    'Full workshop reset is NOT verified by this local helper.'
else
  status=$?
  printf '%s\n' 'ERROR: HPC cleanup failed; cleanup remains unverified.' >&2
  exit "$status"
fi
