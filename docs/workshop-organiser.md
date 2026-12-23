
# Workshop organiser guide

## Purpose and responsibility boundary

The workshop organiser manages disposable, participant-level workshop state after the platform administrator has deployed and validated the infrastructure.

The administrator is responsible for the long-lived platform configuration: trusted TLS, Keycloak availability and realm configuration, the confidential JupyterHub OIDC client, JupyterHub OIDC redirect configuration, and infrastructure health checks.

The organiser does not create or reconfigure the JupyterHub OIDC client. The organiser prepares and cleans up workshop cohorts.

## Entry point

Run the organiser menu from the repository root:

```bash
scripts/workshops/organizer-main.sh
```

The main menu offers:

1. **Manage participant cohort**: create the accounts, issue the passwords and
   show the account status.
2. **Reconcile workshop applications**: needed only when the repository was
   updated since the last reset.
3. **Select workshops**: check, prepare and publish a workshop.
4. **Assessment**: create and publish exams, collect submissions, create badges.
5. **Reset workshop cycle**: see [below](#reset-workshop-cycle).

Most menu items also exist as a command, for example `organizer-main.sh status`.
`organizer-main.sh --help` lists them.

After an update of the repository (`git pull`), also set `EDGE_AI_BLUEPRINT_REF`
in `scripts/workshops/workshop-release.env` to the new commit
(`git rev-parse HEAD`).

## Prepare a workshop

Follow the [memo](workshop-organiser-memo.md): it has one numbered list per
workshop. The order is the same for every workshop:

1. Start from a clean state: the last reset ended with "RESET COMPLETE".
2. Provision the participant accounts, unless they were kept.
3. Prepare and publish the workshop from its own menu.
4. Issue the passwords.
5. Log in as one participant and run the first exercise.
6. Hand out the passwords.

Only one workshop can be active. Publishing a different one is refused until
"Reset active workshop" has completed.

Participants receive the files when their JupyterHub server starts. A server
that is already running does not receive them.

Federated Learning can also be prepared without the menu. The confirmation
option is required because this can replace participant workspaces:

```bash
scripts/workshops/organizer-main.sh \
  --non-interactive \
  --mode beginner \
  --confirm-cohort-reset \
  fl-prepare
```

## Reset workshop cycle

Choose **Reset workshop cycle** in the main menu. It offers two actions.

### Reset active workshop

Use this when a workshop is finished (also: `organizer-main.sh reset`). Its
purpose is to put the infrastructure back as it was before the workshop was
published, so that it can be used for a different workshop.

It first asks what to do with the participant accounts:

- **Keep accounts, groups, passwords and credential exports** (default): the
  same accounts are reused for the following workshop.
- **Delete participant accounts, matching groups and credential exports**:
  also removes the participants from JupyterHub's user list. Provision new
  accounts before the next workshop.

With either choice, it then:

- stops the Flower server and the participants' JupyterHub servers;
- cleans up every workshop, not only the active one: the Federated Learning
  data, the Spark runtime, the HPC staging folders and the Cloud Computing SOA
  Module 3 runtime;
- deletes the workspaces of all participants (`group_NN`), including groups
  that are no longer in the inventory; and
- returns JupyterHub to its neutral state, with no workshop selected.

Participants must copy any work they want to keep before the reset.
Administrators' workspaces are kept and listed in the output. Installed
software and published teaching files also stay.

If a workspace belongs to neither a participant nor an administrator, the
reset stops and shows it. Check who owns it, then run the reset again. No
workshop can be activated until the reset has completed.

If the cleanup of one workshop fails, the others still run. The reset then
lists what failed and stops before deleting any workspace. Fix the problem and
run the reset again; repeating it is safe. All worker machines must be
reachable, with Docker running, whichever workshop was active.

Prepare the HPC workshop again before you use it: every reset removes its
staging folders.

**Tested on the Tier 2 platform (22-23 December 2026):** for Introduction to AI
(modules 1, 2 and 3), Federated Learning, Spark with Livy, Cloud Computing SOA
Module 3 and HPC, all Beginner level, the state after the reset was the same as
before the workshop was published. The other workshops and levels are not tested
yet.

### Remove identities and credential exports

This removes only the participants' Keycloak accounts and groups and the
matching credential exports under `secrets/workshops/` (also:
`organizer-main.sh reset-participants`). It preserves workspaces, servers,
runtimes and the workshop selection.

Both actions leave the Keycloak realm and administrator credentials, JupyterHub
OIDC client material, TLS certificates/private keys, SSH keys, and deployment
inventory/configuration intact.

## Cloud Computing SOA Module 3 runtime reset

Use this after the Module 3 exercise runtime has been started on participant
VMs. It stops the workshop-specific services and removes the workshop
artifacts. It selects resources by name or label.

"Reset active workshop" always does this, whichever workshop is active. Its
warning names the Module 3 data, and there is no second confirmation.

(In the Module 3 menu, option `5` starts the beginner containerization runtime
on the assigned VMs and option `6` shows its status. Starting the runtime does
not publish the workshop.)

### What the reset removes

For each current or previously recorded Module 3 target VM:

- the Docker Compose project `m3-containerization-group_NN`: its containers,
  networks and named volumes (the volumes hold the services' stored user and
  URL records) and its images that have no custom tag, via
  `docker compose down --volumes --remove-orphans --rmi local`, followed by a
  sweep for remaining resources that carry the project label;
- the runtime directory `/var/lib/digitafrica/module3-runtime/group_NN`,
  including the generated authentication keys, and its marker file;
- the directories `/var/lib/digitafrica/module3-runtime` and then
  `/var/lib/digitafrica`, when they are empty.

In Kubernetes, every NetworkPolicy named `module3-group-<N>-runtime-egress` in
the `digitafrica` namespace is deleted, for any group number. The organiser's
local record of target VMs is pruned only for VMs whose cleanup was verified.

### What it is not intended to touch

The reset does not delete the Module 3 teaching ConfigMaps
(`…-module3-*`), the staging directory under `/opt/digitafrica/k8s-notebooks/`,
JupyterHub resources, other workshops' resources, or the Docker build cache.
Direct-credential Secrets or ConfigMaps, if any were created, are not removed
either.

Do not give unrelated resources names or Compose labels matching the patterns
above, because they would be removed.

### Safety checks and failure handling

- The reset refuses a runtime directory or Compose project without a matching
  Module 3 marker file. The marker is a safety guard, not proof of ownership.
- If the reset reports a failure, state may be partly removed. Fix the reported
  problem, then repeat the reset and verify the result.

### Validation status

Start, preview and reset were exercised in two live cycles on the Tier-2
inventory with two worker VMs; independent post-checks were run. This is not
full acceptance. Concurrent organisers, failure paths, other tiers and
pod-level access are untested.

## Participant guidance

Give participants their passwords only after the workshop is published and you
have tested it as one participant. Tell them which folder to open in JupyterLab:
the [memo](workshop-organiser-memo.md) names it for every workshop.
