#!/usr/bin/env bash
# Participant workspace operations, shared by the workshop reset, the FL
# preparation and the activation check. Source this after scripts/lib/common.sh:
# the caller provides DIGITAFRICA_NAMESPACE and run_deployment_remote.

PARTICIPANT_WORKSPACES_PY="$(
  cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd
)/participant_workspaces.py"

# Print the remote script for one operation: status, stop-servers, plan, delete,
# delete-users.
participant_workspaces_script() {
  local operation="$1" code
  code="$(cat -- "$PARTICIPANT_WORKSPACES_PY")" || return 1
  [[ -n "$code" ]] || return 1
  printf 'python3 - %q %q <<'"'"'PARTICIPANT_WORKSPACES'"'"'\n%s\nPARTICIPANT_WORKSPACES\n' \
    "$operation" "${DIGITAFRICA_NAMESPACE:?Missing namespace}" "$code"
}

run_participant_workspaces() {
  local script
  script="$(participant_workspaces_script "$1")" || return $?
  run_deployment_remote "$script" </dev/null
}
