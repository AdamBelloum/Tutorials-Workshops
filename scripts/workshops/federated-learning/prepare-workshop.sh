#!/usr/bin/env bash
# Preparation implementation; sourced by fl-workshop.sh.
# Uses the caller's shared context, helpers, and configuration.

prepare_federated_learning_workshop() {
  local mode="$1"

  case "$mode" in
    beginner|advanced) ;;
    *) die "Invalid preparation mode: $mode" ;;
  esac

  [[ -x "$COHORT_WORKFLOW" ]] ||
    die "Cohort workflow helper is missing or not executable: $COHORT_WORKFLOW"
  [[ -x "$FLOWER_MANAGER" ]] ||
    die "Flower server manager is missing or not executable: $FLOWER_MANAGER"
  [[ -x "$WORKSHOP_READINESS_CHECKER" ]] ||
    die "Workshop readiness checker is missing or not executable: $WORKSHOP_READINESS_CHECKER"

  print_heading "Prepare Federated Learning workshop"

  "$COHORT_WORKFLOW" require-complete || return $?
  ensure_workshop_activation_allowed federated-learning || return $?

  printf '%s\n' "Stopping any existing organiser-controlled Flower server."
  "$FLOWER_MANAGER" stop || return $?

  printf '%s\n' "Preparing and staging participant partitions."
  prepare_and_stage_fl_partitions || return $?

  printf '%s\n' "Checking workshop prerequisites."
  bash "$WORKSHOP_READINESS_CHECKER" --non-interactive --skip-participant-mapping || return $?

  start_new_cohort "$mode" || return $?

  printf '%s\n' "Checking participant workshop readiness."
  bash "$WORKSHOP_READINESS_CHECKER" --non-interactive || return $?

  printf '%s\n' "Starting Flower with inventory-derived default parameters."
  "$FLOWER_MANAGER" restart --defaults || return $?

  printf '%s\n' "Federated Learning workshop preparation completed."
}

start_new_cohort() {
  local mode="$1"
  local confirmation

  case "$mode" in
    ""|beginner|advanced) ;;
    *) die "Invalid cohort mode: ${mode}" ;;
  esac

  resolve_participant_workers || return $?

  if [[ -n "$mode" ]]; then
    print_heading "Start a fresh workshop cohort"
    printf 'Selected mode: %s\n' "$mode"
  else
    print_heading "Delete participant workspaces"
  fi
  printf 'Participant identities: %s\n' "${WORKSHOP_GROUP_IDS[*]}"
  cat <<'EOF'

This action deletes the persistent JupyterHub home workspaces of all
participants (group_NN), including groups that are no longer in the inventory.
Participant servers must not be running: the workshop reset stops them first;
when using this helper directly, stop them through JupyterHub.

Administrator, hub, PostgreSQL, Redis, and non-participant storage are excluded.
EOF

  run_participant_workspaces plan || return $?

  confirmation="Delete the listed participant workspaces"
  [[ -n "$mode" ]] && confirmation+=" and initialise the new cohort"

  if "$ASSUME_COHORT_RESET"; then
    log "Proceeding with the explicitly confirmed participant-workspace reset."
  elif ! confirm "$confirmation"; then
    log "Cohort initialisation cancelled; no change made."
    return 3
  fi

  run_participant_workspaces delete || return $?

  if [[ -n "$mode" ]]; then
    publish_prepared_fl_cohort "$mode" || return $?
  fi
}

# Generate the participant partitions for the inventory's workers, or reuse a
# complete split already in data/partitions/, then stage them on the workers.
# Restarting or stopping Flower never touches the partitions; only a workshop
# reset removes them.
prepare_and_stage_fl_partitions() {
  local repository_root runtime_root worker extra_vars

  repository_root="$(cd "$SCRIPT_DIR/../../.." && pwd)" || return $?
  [[ -r "${WORKSHOP_INVENTORY:-}" ]] || {
    printf 'ERROR: Selected workshop inventory is not readable.\n' >&2
    return 2
  }
  [[ "${WORKSHOP_WORKER_GROUP:-}" =~ ^[A-Za-z0-9_.-]+$ ]] || {
    printf 'ERROR: Selected worker group is missing or unsafe.\n' >&2
    return 2
  }
  runtime_root="${WORKSHOP_RUNTIME_ROOT:-/opt/digitafrica/fl-workshop}"
  [[ "$runtime_root" == /* && "$runtime_root" != / ]] || {
    printf 'ERROR: Worker runtime root must be an absolute non-root path.\n' >&2
    return 2
  }

  resolve_participant_workers || return $?
  ((${#WORKSHOP_WORKERS[@]} > 0)) || {
    printf 'ERROR: No participant workers resolved.\n' >&2
    return 2
  }
  for worker in "${WORKSHOP_WORKERS[@]}"; do
    [[ "$worker" =~ ^[A-Za-z0-9_.-]+$ ]] || {
      printf 'ERROR: Unsafe inventory worker identifier.\n' >&2
      return 2
    }
  done

  [[ -r "$SCRIPT_DIR/prepare_fl_partitions.py" &&
     -r "$repository_root/playbooks/fl-workshop-stage-partitions.yml" ]] || {
    printf 'ERROR: Partition generator or staging playbook is missing.\n' >&2
    return 2
  }
  command -v ansible-playbook >/dev/null || {
    printf 'ERROR: ansible-playbook is not available.\n' >&2
    return 2
  }

  printf 'Preparing partitions for %s workers.\n' "${#WORKSHOP_WORKERS[@]}"
  python3 "$SCRIPT_DIR/prepare_fl_partitions.py" \
    --groups "${#WORKSHOP_WORKERS[@]}" \
    --data-root "$repository_root/data" \
    --reuse-existing || return $?

  extra_vars="$(python3 - "$repository_root/data" "$WORKSHOP_WORKER_GROUP" \
    "$runtime_root" "${WORKSHOP_WORKERS[@]}" <<'PY_VARS'
import json
import sys

print(json.dumps({
    "fl_data_root": sys.argv[1],
    "workshop_worker_group": sys.argv[2],
    "fl_workshop_client_group": sys.argv[2],
    "fl_silo_runtime_root": sys.argv[3],
    "fl_workshop_client_hosts": sys.argv[4:],
}))
PY_VARS
)" || return $?

  ansible-playbook -i "$WORKSHOP_INVENTORY" \
    "$repository_root/playbooks/fl-workshop-stage-partitions.yml" \
    --tags fl_partition_data \
    --extra-vars "$extra_vars" || return $?
}
