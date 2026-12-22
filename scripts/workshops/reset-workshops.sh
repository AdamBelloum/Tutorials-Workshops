#!/usr/bin/env bash
# Reset the workshop cycle; preserve identities unless deletion is selected.
#
# Order:
#   1. After organiser confirmation, stop the Flower server and the participant
#      Jupyter servers.
#   2. Run the cleanup of every workshop. If one fails, stop after the others.
#   3. Delete the participants' persistent JupyterHub workspaces.
#   4. Optionally delete inventory-derived Keycloak users and matching groups, and
#      the participants in the JupyterHub database.
#
# The active workshop state is restored to neutral. Administrators, service accounts,
# and unrelated realm records are preserved.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
IDENTITY_RESET_HELPER="$SCRIPT_DIR/identity/reset-participant-environment.sh"
ACCOUNT_HELPER="$SCRIPT_DIR/identity/create-participant-accounts.sh"
RESET_AUTH_SESSION="$SCRIPT_DIR/lib/reset-auth-session.sh"
COHORT_HELPER="$SCRIPT_DIR/federated-learning/fl-workshop.sh"
FL_RESET_HELPER="$SCRIPT_DIR/federated-learning/reset-federated-learning-workshop.sh"
RECONCILIATION_HELPER="$SCRIPT_DIR/reconcile-workshop-applications.sh"
COMMON="$REPOSITORY_ROOT/scripts/lib/common.sh"
WORKSHOP_CONTEXT="$SCRIPT_DIR/lib/workshop-context.sh"
PARTICIPANT_WORKSPACES="$SCRIPT_DIR/lib/participant-workspaces.sh"

ACCOUNT_ACTION="keep"
SERVER_URL=""
REALM="digitafrica"
ADMIN_REALM=""
ADMIN_USER=""
ADMIN_CLIENT_ID=""
ADMIN_CLIENT_SECRET_FILE=""

usage() {
  cat <<'EOF'
Usage:
  reset-workshops.sh [--accounts keep|delete] [identity options]

Deletes selected participant workspaces and restores neutral workshop state.
Accounts, groups, passwords and credential exports are preserved by default.

  --accounts keep                 Preserve participant identities (default)
  --accounts delete               Delete identities and matching exports

Identity options, required only with --accounts delete:
  --server-url URL                HTTPS Keycloak URL
  --realm NAME                    Participant realm (default: digitafrica)
  --admin-realm NAME               Administration realm
  --admin-user USER                Administrator authentication
  --admin-client-id ID --admin-client-secret-file FILE
                                  Service-account authentication

The administrator password is read privately by the account helper, or from
KEYCLOAK_ADMIN_PASSWORD_FILE when set. This helper does not recreate accounts.
EOF
}

fail() { printf '\n------ ERROR: %s ------\n\n' "$*" >&2; exit 1; }

while (($#)); do
  case "$1" in
    --accounts) ACCOUNT_ACTION="${2:-}"; shift 2 ;;
    --server-url) SERVER_URL="${2:-}"; shift 2 ;;
    --realm) REALM="${2:-}"; shift 2 ;;
    --admin-realm) ADMIN_REALM="${2:-}"; shift 2 ;;
    --admin-user) ADMIN_USER="${2:-}"; shift 2 ;;
    --admin-client-id) ADMIN_CLIENT_ID="${2:-}"; shift 2 ;;
    --admin-client-secret-file) ADMIN_CLIENT_SECRET_FILE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

case "$ACCOUNT_ACTION" in
  keep|delete) ;;
  *) fail '--accounts must be keep or delete.' ;;
esac
[[ -x "$COHORT_HELPER" ]] || fail "Missing executable cohort helper: $COHORT_HELPER"
[[ -x "$FL_RESET_HELPER" ]] || fail "Missing executable FL reset helper: $FL_RESET_HELPER"
for workshop in big-data hpc cloud-computing-soa; do
  [[ -x "$SCRIPT_DIR/$workshop/reset-workshop.sh" ]] ||
    fail "Missing executable workshop reset helper: $SCRIPT_DIR/$workshop/reset-workshop.sh"
done
[[ -x "$RECONCILIATION_HELPER" ]] || fail "Missing executable reconciliation helper: $RECONCILIATION_HELPER"
[[ -r "$COMMON" ]] || fail "Missing common helper: $COMMON"
if [[ "$ACCOUNT_ACTION" == delete ]]; then
  [[ "$SERVER_URL" =~ ^https:// ]] || fail '--server-url must be an HTTPS URL.'
  [[ -x "$IDENTITY_RESET_HELPER" ]] || fail "Missing executable identity reset helper: $IDENTITY_RESET_HELPER"
  [[ -z "$ADMIN_USER" || -z "$ADMIN_CLIENT_ID$ADMIN_CLIENT_SECRET_FILE" ]] || \
    fail 'Choose either --admin-user or service-account authentication, not both.'
  if [[ -n "$ADMIN_CLIENT_ID$ADMIN_CLIENT_SECRET_FILE" ]]; then
    [[ -n "$ADMIN_CLIENT_ID" && -n "$ADMIN_CLIENT_SECRET_FILE" ]] || \
      fail 'Service-account authentication requires both client ID and secret-file options.'
  else
    [[ -n "$ADMIN_USER" ]] || fail 'Supply --admin-user or service-account authentication.'
  fi
fi

[[ -r "$WORKSHOP_CONTEXT" ]] ||
  fail "Missing workshop context helper: $WORKSHOP_CONTEXT"
# shellcheck source=workshop-context.sh
source "$WORKSHOP_CONTEXT"
load_workshop_context || exit 1

# shellcheck source=/dev/null
source "$COMMON"
[[ -r "$PARTICIPANT_WORKSPACES" ]] ||
  fail "Missing participant workspace helper: $PARTICIPANT_WORKSPACES"
# shellcheck source=lib/participant-workspaces.sh
source "$PARTICIPANT_WORKSPACES"
command -v ansible-inventory >/dev/null 2>&1 || fail 'Required command not found: ansible-inventory'

deployment_worker_group >/dev/null || fail 'Could not determine the active workshop worker group.'
WORKER_GROUP="$(deployment_worker_group)"
INVENTORY_PATH="${DIGITAFRICA_INVENTORY}"

mapfile -t GROUP_IDS < <(
  ansible-inventory -i "$INVENTORY_PATH" --list | python3 -c '
import json, sys
inventory = json.load(sys.stdin)
group = inventory.get(sys.argv[1], {})
hosts = group.get("hosts", [])
if not isinstance(hosts, list) or not hosts:
    raise SystemExit("selected worker group has no ordered hosts")
for index, host in enumerate(hosts, 1):
    if not isinstance(host, str) or not host:
        raise SystemExit("invalid worker name")
    print(f"group_{index:02d}")
' "$WORKER_GROUP"
)
((${#GROUP_IDS[@]} > 0)) || fail 'No participant identities were derived from the active workshop inventory.'

# Also refuses workspaces with an unexpected owner, before any workshop data is removed.
stop_selected_participant_servers() {
  printf '%s\n' 'Checking user workspaces and stopping participant Jupyter servers...'
  run_participant_workspaces stop-servers ||
    fail 'Participant servers were not stopped; cleanup remains in_progress.'
}

printf '%s\n' \
  "Participant identities: ${GROUP_IDS[*]}" \
  '' \
  '============================================================' \
  'WARNING — DESTRUCTIVE WORKSHOP RESET' \
  '============================================================' \
  'This reset is intended to permanently destroy ALL workshop-specific' \
  'deployments, runtimes, participant workspaces, files, datasets and results.' \
  'This covers every workshop, not only the active one.' \
  'For Cloud Computing SOA Module 3 this includes its containers, networks,' \
  'locally built images, stored user and URL records, and generated keys.' \
  'Participants must copy any needed data BEFORE you continue.' \
  'Keeping accounts preserves login access ONLY, not workspace contents.' \
  'Shared Kubernetes, JupyterHub, Keycloak, networking and TLS remain.' \
  'Administrators, service accounts and unrelated realm records are preserved.' \
  'A failed or unverified cleanup blocks preparation of another workshop.'
if [[ "$ACCOUNT_ACTION" == delete ]]; then
  printf '%s\n' 'Also DELETE participant Keycloak users/groups, JupyterHub users and matching credential exports.'
  printf 'Confirm DESTRUCTIVE workshop reset AND account deletion? [y/N]: '
else
  printf '%s\n' 'KEEP participant accounts, groups, passwords and credential exports.'
  printf 'Confirm DESTRUCTIVE workshop reset, keeping accounts only? [y/N]: '
fi
read -r answer
case "$answer" in y|Y|yes|YES) ;; *) printf 'No change made.\n'; exit 0 ;; esac


# Authenticate before recording cleanup or removing any runtime/workspace.
# Keep-account resets do not load the authentication library or call Keycloak.
if [[ "$ACCOUNT_ACTION" == delete ]]; then
  [[ -x "$ACCOUNT_HELPER" ]] ||
    fail "Missing executable account helper: $ACCOUNT_HELPER"
  [[ -r "$RESET_AUTH_SESSION" ]] ||
    fail "Missing reset authentication library: $RESET_AUTH_SESSION"

  ACCOUNT_ARGS=(--server-url "$SERVER_URL" --realm "$REALM")
  [[ -n "$ADMIN_REALM" ]] && ACCOUNT_ARGS+=(--admin-realm "$ADMIN_REALM")
  if [[ -n "$ADMIN_USER" ]]; then
    ACCOUNT_ARGS+=(--admin-user "$ADMIN_USER")
  else
    ACCOUNT_ARGS+=(
      --admin-client-id "$ADMIN_CLIENT_ID"
      --admin-client-secret-file "$ADMIN_CLIENT_SECRET_FILE"
    )
  fi

  # shellcheck source=lib/reset-auth-session.sh
  source "$RESET_AUTH_SESSION"
  trap clear_admin_password_session EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM

  printf '%s\n' 'Checking Keycloak access before destructive cleanup...'
  if run_account_helper --status; then
    :
  else
    auth_status=$?
    printf '%s\n' 'Keycloak preflight failed; no destructive cleanup was started.' >&2
    exit "$auth_status"
  fi
fi

# Persist retry context before the first destructive operation.
# Existing incomplete resets retain their original workshop and module,
# even if a previous attempt already changed the selection to none.
run_deployment_remote "$(cat <<REMOTE
set -euo pipefail
namespace="${DIGITAFRICA_NAMESPACE}"

state="\$(k3s kubectl -n "\$namespace" \
  get configmap digitafrica-workshop-state -o json)"

patch="\$(printf '%s' "\$state" | python3 -c '
import json, sys

state = json.load(sys.stdin)
data = state.get("data", {})
status = data.get("cleanup_status", "legacy")
allowed = {
    "none", "introduction-to-ai", "federated-learning",
    "cloud-computing-soa", "big-data", "hpc",
}

if status in {"in_progress", "failed"}:
    workshop = data.get("cleanup_workshop_type")
    module = data.get("cleanup_workshop_module")
    delivery_scope = data.get("cleanup_cloud_module3_delivery_scope", "unknown")
elif status in {"legacy", "complete"}:
    workshop = data.get("workshop_type")
    module = data.get("workshop_module", "none")
    delivery_scope = data.get("cloud_module3_delivery_scope", "unknown")
else:
    raise SystemExit("Unknown cleanup status; reset refused.")

if workshop not in allowed or not isinstance(module, str) or not module:
    raise SystemExit("Missing or invalid cleanup retry context; reset refused.")

print(json.dumps({
    "metadata": {
        "resourceVersion": state["metadata"]["resourceVersion"],
    },
    "data": {
        "cleanup_status": "in_progress",
        "cleanup_workshop_type": workshop,
        "cleanup_workshop_module": module,
        **({"cleanup_cloud_module3_delivery_scope": delivery_scope}
           if (workshop, module) == ("cloud-computing-soa", "module3")
           else {}),
    },
}))
')"

k3s kubectl -n "\$namespace" \
  patch configmap digitafrica-workshop-state \
  --type merge -p "\$patch"
REMOTE
)" </dev/null

printf '%s\n' 'Stopping the organiser-controlled Flower server before participant reset...'
"$FL_RESET_HELPER" --runtime-only </dev/null


stop_selected_participant_servers

# BEGIN WORKSHOP CLEANUPS
# Run the cleanup of every workshop, not only of the recorded one: a runtime can
# be started without publishing its workshop, or be left by another module.
# Each cleanup does nothing when there is nothing to remove.
# Not listed, because they leave nothing outside the participant workspaces:
# Introduction to AI, and Cloud Computing SOA modules 1, 2 and 5. Module 4 cannot
# be published. The Flower server was stopped above, before the participant servers.
failed_cleanups=()
run_workshop_cleanup() {
  local name="$1"
  shift
  printf '\n=== Cleaning up: %s ===\n' "$name"
  if "$@" </dev/null; then
    printf 'Cleanup finished: %s\n' "$name"
  else
    printf 'ERROR: Cleanup failed (status %s): %s\n' "$?" "$name" >&2
    failed_cleanups+=("$name")
  fi
}

run_workshop_cleanup 'Federated Learning' \
  "$FL_RESET_HELPER" --data-only
run_workshop_cleanup 'Big Data (Spark)' \
  "$SCRIPT_DIR/big-data/reset-workshop.sh" --runtime-only --module spark
run_workshop_cleanup 'HPC (OpenMP and MPI)' \
  "$SCRIPT_DIR/hpc/reset-workshop.sh" --runtime-only --module openmp-01-basics
run_workshop_cleanup 'Cloud Computing SOA Module 3' \
  "$SCRIPT_DIR/cloud-computing-soa/reset-workshop.sh" --runtime-only --module module3

if ((${#failed_cleanups[@]})); then
  printf '\nThese workshop cleanups failed:\n' >&2
  printf '  - %s\n' "${failed_cleanups[@]}" >&2
  fail 'No workspace was deleted; cleanup remains in_progress. Fix the problems above, then run the reset again.'
fi
# END WORKSHOP CLEANUPS

workspace_args=(delete-workspaces --yes)
"$COHORT_HELPER" "${workspace_args[@]}"

if [[ "$ACCOUNT_ACTION" == delete ]]; then
  identity_reset_args=(
    --server-url "$SERVER_URL"
    --realm "$REALM"
    --yes
  )
  [[ -n "$ADMIN_REALM" ]] && identity_reset_args+=(--admin-realm "$ADMIN_REALM")
  if [[ -n "$ADMIN_USER" ]]; then
    identity_reset_args+=(--admin-user "$ADMIN_USER")
  else
    identity_reset_args+=(--admin-client-id "$ADMIN_CLIENT_ID" --admin-client-secret-file "$ADMIN_CLIENT_SECRET_FILE")
  fi

  "$IDENTITY_RESET_HELPER" "${identity_reset_args[@]}"

  printf '%s\n' 'Deleting the participants from the JupyterHub database...'
  run_participant_workspaces delete-users ||
    fail 'JupyterHub users were not deleted; cleanup remains in_progress.'
else
  printf '%s\n' 'Participant identities and credential exports preserved.'
fi

# BEGIN NEUTRAL RESET RECONCILIATION
run_deployment_remote "$(cat <<REMOTE
set -euo pipefail
k3s kubectl -n "${DIGITAFRICA_NAMESPACE}" \
  patch configmap digitafrica-workshop-state \
  --type merge \
  -p '{"data":{"workshop_type":"none","workshop_module":"none","mode":"beginner","solutions_released":"false"}}'
REMOTE
)" </dev/null

"$RECONCILIATION_HELPER" --neutral-for-reset || {
  reconciliation_status=$?
  printf '%s\n' \
    'Neutral reconciliation or release verification failed; cleanup remains in_progress.' >&2
  exit "$reconciliation_status"
}

# Complete only if the state still belongs to a neutral reset in progress.
run_deployment_remote "$(cat <<REMOTE
set -euo pipefail
k3s kubectl -n "${DIGITAFRICA_NAMESPACE}" \
  patch configmap digitafrica-workshop-state \
  --type json \
  -p '[
    {"op":"test","path":"/data/cleanup_status","value":"in_progress"},
    {"op":"test","path":"/data/workshop_type","value":"none"},
    {"op":"test","path":"/data/workshop_module","value":"none"},
    {"op":"test","path":"/data/mode","value":"beginner"},
    {"op":"test","path":"/data/solutions_released","value":"false"},
    {"op":"replace","path":"/data/cleanup_status","value":"complete"}
  ]'
REMOTE
)" </dev/null || fail 'Could not record reset completion; inspect workshop state before activation.'
# END NEUTRAL RESET RECONCILIATION

printf '%s\n' \
  'RESET COMPLETE — supported cleanup stages and neutral release reconciliation succeeded.' \
  'Participant workspaces were removed; identity handling followed the selected account option.'

# Collected assessment submissions are organiser output outside Kubernetes state.
# Warn and ask separately; never removed automatically, even with --yes.
# Exams, questions and solutions are not managed here.
ASSESSMENT_RESET_HELPER="$SCRIPT_DIR/assessment/reset-assessment-artifacts.sh"
if [[ -x $ASSESSMENT_RESET_HELPER ]]; then
  if ! "$ASSESSMENT_RESET_HELPER"; then
    warn "Collected assessment submissions remain or could not be checked; the reset itself completed. Re-run: $ASSESSMENT_RESET_HELPER"
  fi
else
  warn "Assessment reset helper missing or not executable: $ASSESSMENT_RESET_HELPER"
fi

warn 'Automated verification covers neutral release configuration and rollout, not effective Hub configuration or fresh notebook startup.'
warn 'Cloud module 5 cleanup covers offline rehearsal only; any live external deployment requires separate verified cleanup.'
