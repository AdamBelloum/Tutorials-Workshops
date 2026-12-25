# Memo: prepare a workshop

For organisers of Tutorials-Workshops: a list of steps, so that you forget nothing.
All other documents: [Documentation](README.md).

| When | What to do |
|---|---|
| Once, on new machines | [Install the platform](#once-install-the-platform) |
| For every workshop | [Before you start](#before-you-start), then the list of your workshop in [Part B](#part-b-prepare-and-publish-your-workshop). It tells you when to do Parts A and C |
| When the workshop has ended | [After the workshop](#after-the-workshop) |
| When no workshop is planned | [Switch the machines off](#when-no-workshop-is-planned) |
| After a crash, or on a new admin machine | [Restore the private files](#after-a-crash-restore-the-private-files) |

The platform is for short teaching workshops, not for permanent services or
sensitive data.

## Once: install the platform

Skip this part if someone already installed the platform for you. The steps are
for Tier 2 with the Managed-Keycloak profile, which this memo uses.

**You need:**

- one admin machine with Linux, Git, `jq`, `curl` and Python 3.12 or 3.13;
- one server and at least two workers with Debian 13. Each needs about 4 CPUs,
  8 GB of memory and 100 GB of disk. Every worker is one group;
- an account on those machines that has `sudo` rights, is not `root`, and lets
  you log in with an SSH key;
- a host name for the server, with ports 80 and 443 open to the internet. They
  are needed for the Let's Encrypt certificate.

**Steps, on the admin machine:**

1. Get the repository and install Ansible:

   ```bash
   git clone https://github.com/AdamBelloum/Tutorials-Workshops.git
   cd Tutorials-Workshops
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install ansible-core==2.18.19
   python -m pip install -r scripts/workshops/federated-learning/requirements.txt
   python -m pip install -r scripts/workshops/assessment/requirements.txt
   ansible-galaxy collection install -r requirements.yml
   ```

2. Open the administrator menu and choose **2** Configure and deploy
   infrastructure:

   ```bash
   scripts/admin/admin-main.sh
   ```

3. Choose **2** Tier-2, then **2** Managed-Keycloak OIDC, and answer the
   questions. Write down the Keycloak master administrator password: every
   reset asks for it.
4. If the deployment pauses because the certificate is not ready, wait some
   minutes. Then choose **4** Resume paused Managed-Keycloak OIDC deployment.
5. Choose **1** Run infrastructure health check. You must see "All requested
   checks passed".
6. Create the workshop settings file. Copy these lines as one block:

   ```bash
   record=scripts/workshops/workshop-release.env
   hosts=inventories/workshop/tier2/hosts.ini
   lock=workshop_assets/federated-learning/runtime/requirements.lock
   server=$(sed -n '/^\[tier2_server\]/,/^\[/s/.*ansible_host=\([^ ]*\).*/\1/p' "$hosts")
   sed -e "s#^WORKSHOP_INVENTORY=.*#WORKSHOP_INVENTORY=$hosts#" \
       -e "s#^WORKSHOP_CONTROL_PLANE_GROUP=.*#WORKSHOP_CONTROL_PLANE_GROUP=tier2_server#" \
       -e "s#^WORKSHOP_WORKER_GROUP=.*#WORKSHOP_WORKER_GROUP=tier2_agents#" \
       -e "s#^EDGE_AI_BLUEPRINT_REF=.*#EDGE_AI_BLUEPRINT_REF=$(git rev-parse HEAD)#" \
       -e "s#^FLOWER_SERVER_ADDRESS=.*#FLOWER_SERVER_ADDRESS=$server:8080#" \
       -e "s#^RUNTIME_REQUIREMENTS_SHA256=.*#RUNTIME_REQUIREMENTS_SHA256=$(sha256sum "$lock" | cut -d' ' -f1)#" \
       "$record.example" > "$record"
   grep -E '^(WORKSHOP|EDGE|FLOWER|RUNTIME)' "$record"
   ```

   The last command shows the result. No value may be empty or contain
   `REPLACE_WITH`.
7. Create the JupyterHub administrator in Keycloak. This is optional, but useful
   to help participants: see
   [the steps](infrastructure-deployment.md#create-the-jupyterhub-administrator-in-keycloak).
8. Only for Federated Learning: create the data file. It is not in the
   repository; see [data/README.md](../data/README.md).

   ```bash
   scripts/workshops/federated-learning/create_fl_source.py
   ```

9. Make a backup of the files that are not in Git. Repeat this after you change a
   password or a setting, or create an exam:

   ```bash
   scripts/admin/admin-main.sh
   ```

   Choose **5** Back up or restore private files, and answer `y` to the first question.
   You need your own **private** Git repository, by default the folder
   `Tutorials-Workshops-assessments` next to this one; the first time, the menu asks for
   its address.

   - Passwords, inventories, settings and SSH keys are stored as one **encrypted** file
     per machine. The first time you choose its password. **Store it in your password
     manager:** after a crash you need it, and nobody can recover it.
   - Exams and answer models are copied too, not encrypted, if the private repository
     has the script `copy-files.sh`. Only people who may see the exams should have
     access to it.
   - Student work and grades are never stored.

10. Never put exams, answer models or passwords in this public repository. How to make,
    give and grade an exam: see the [exam memo](exam-memo.md).

## Before you start

- **Start from a clean state:** the last reset ended with "RESET COMPLETE", or
  nothing has been published yet. If a reset failed, repeat it first.
- **One workshop at a time.** To change to a different one, reset first: see
  [After the workshop](#after-the-workshop).
- **Open the menu** on the admin machine, in the repository folder, with its
  Python environment (`.venv`) active:

  ```bash
  scripts/workshops/organizer-main.sh
  ```

- In the lists, **bold numbers** are what you type. `0` goes back one menu.
- When asked for the Keycloak URL, press Enter for the default. Then type the
  Keycloak administrator password.
- If you see an error, stop and solve it before the next step.
- **Only if the repository was updated since the last reset:** record the new
  version with the command below. Then choose **2** Reconcile workshop
  applications in the main menu before you publish.

  ```bash
  sed -i "s/^EDGE_AI_BLUEPRINT_REF=.*/EDGE_AI_BLUEPRINT_REF=$(git rev-parse HEAD)/" scripts/workshops/workshop-release.env
  ```

## Part A: participant accounts

1. Main menu: **1** Manage participant cohort.
2. **3** Show participant-account status. If you see `status=complete`, the
   accounts already exist: go to step 4.
3. **1** Provision identities and groups. This creates one account per worker
   machine: `group_01`, `group_02`, and so on.
4. **0** Back to main menu.

## Part B: prepare and publish your workshop

Choose one list:

- [Introduction to AI: module 1](#introduction-to-ai-module-1),
  [module 2](#introduction-to-ai-module-2),
  [module 3](#introduction-to-ai-module-3)
- [Federated Learning](#federated-learning)
- Cloud Computing SOA: [module 1](#cloud-computing-soa-module-1-rest-api),
  [module 2](#cloud-computing-soa-module-2-microservices-and-jwt),
  [module 3](#cloud-computing-soa-module-3-containerization)
- [Big Data: Spark](#big-data-spark)
- [HPC](#hpc-openmp-and-mpi)

Not available yet: Cloud Computing SOA modules 4 and 5, and the Advanced levels
of Introduction to AI module 1, Spark and HPC.

**Several modules of Introduction to AI:** you can publish the next module without
a reset. Skip Part A and new passwords. Participants then restart their server to
receive the files: in JupyterLab, **File** > **Hub Control Panel** > **Stop My
Server**, then **Start My Server**. Their earlier files stay.

### Introduction to AI: module 1

Only the Beginner level is available.

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **1** Introduction to AI.
3. **1** Module 1.
4. **2** Publish Beginner workshop; answer `y`.
5. Check that you see "Introduction to AI module1 (beginner) is now active".
6. **1** Check publication readiness. In this module, the check works only after publishing.
7. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Introduction-to-AI/Module-1`.

### Introduction to AI: module 2

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **1** Introduction to AI.
3. **2** Module 2.
4. **1** Check publication readiness: choose the same level as in the next step.
5. **2** Publish Beginner workshop, or **3** Publish Advanced workshop.
6. Check that you see "Introduction to AI module2 (...) is now active", with the level you chose.
7. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Introduction-to-AI/Module-2`.

### Introduction to AI: module 3

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **1** Introduction to AI.
3. **3** Module 3.
4. **1** Check publication readiness: choose the same level as in the next step.
5. **2** Publish Beginner workshop, or **3** Publish Advanced workshop.
6. Check that you see "Introduction to AI module3 (...) is now active", with the level you chose.
7. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Introduction-to-AI/Module-3`.

### Federated Learning

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **2** Federated Learning.
3. **1** Publish Beginner workshop, or **2** Publish Advanced workshop; answer `y`. This prepares the data, copies it to the workers and starts the Flower server.
4. Check that you see "Federated Learning workshop preparation completed".
5. **4** Manage Flower server, then **1** Show status: the server must be running.
6. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `digitafrica`.

### Cloud Computing SOA: module 1, REST API

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **3** Cloud Computing SOA.
3. **1** Module 1.
4. **1** Check publication readiness: choose the same level as in the next step.
5. **3** Publish Beginner, **4** Publish Intermediate, or **5** Publish Advanced workshop.
6. Check that you see "Cloud Module 1 (...) is now active", with the level you chose.
7. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Cloud-Computing-SOA/Module-1`.

### Cloud Computing SOA: module 2, microservices and JWT

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **3** Cloud Computing SOA.
3. **2** Module 2.
4. **1** Check publication readiness: choose the same level as in the next step.
5. **3** Publish Beginner, **4** Publish Intermediate, or **5** Publish Advanced workshop.
6. Check that you see "Cloud Module 2 (...) is now active", with the level you chose.
7. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Cloud-Computing-SOA/Module-2`.

### Cloud Computing SOA: module 3, containerization

Steps 5 and 6 are only for the Beginner level.

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **3** Cloud Computing SOA.
3. **3** Module 3.
4. **1** Check local assets.
5. **5** Start beginner containerization runtime; answer `y`. This takes some minutes. You must see an `AUTH_ENDPOINT` and a `SHORTENER_ENDPOINT` for every group. This does not publish the workshop yet.
6. **6** Show beginner containerization runtime status: `auth` and `shortener` must be up for every group.
7. **7** Publish Beginner, **8** Publish Intermediate, or **9** Publish Advanced workshop; answer `y`.
8. Check that you see "Module 3 state updated for subsequent participant spawns only". If you don't, the workshop is not published: solve the error and repeat step 7.
9. **3** Check publication readiness. In this module, the check works only after publishing.
10. Beginner: give each group its own two addresses; see [Addresses for the notebook](#addresses-for-the-notebook).
11. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Cloud-Computing-SOA/Module-3`.

#### Addresses for the notebook

The Beginner notebook asks for two addresses. To see them again, run this on the
admin machine, with the same user that started the runtime:

```bash
cat ~/.local/state/digitafrica/module3-runtime/endpoints.tsv
```

Each line is for one group. Put `http://` in front of the last two values. For
example, if the line of `group_01` ends with `10.42.1.1:5001` and
`10.42.1.1:5000`, that group types:

| The notebook asks for | Type |
|---|---|
| Auth service base URL | `http://10.42.1.1:5001` |
| Shortener service base URL | `http://10.42.1.1:5000` |

A group can reach only its own services, so the addresses of another group do
not work. The addresses can differ in your installation.

#### If something goes wrong

- **The JupyterHub server does not start, with "Back-off restarting failed
  container seed-notebooks":** the delivery of the Module 3 files is probably
  switched off, for example because **2** Reconcile workshop applications was
  used after publishing. Do steps 7 and 8 again. Then wait until JupyterHub
  reports that the start failed (up to 15 minutes), and start the server again.
- **The notebook says "Could not reach ..." or "Connection refused":** first
  check that the group typed its own two addresses. Then check the services with
  **6** Show beginner containerization runtime status.
- **The notebook prints "Observed 403":** this is the correct result.

### Big Data: Spark

Only the Beginner level is available. Do the numbered menu items in order and
answer `y` when asked.

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **4** Big Data.
3. **1** Spark Beginner.
4. **1** Stage 1 - direct submission workflow.
5. **1** Check selected context and participant cohort.
6. **2** Prepare direct runtime and credential exports. This can take many minutes.
7. **3** Start direct runtime and apply network access.
8. **4** Plan, confirm and stage participant credentials.
9. **5** Publish Step 1.
10. Check that you see "Spark beginner workspace publication completed".
11. Do [Part C](#part-c-test-and-hand-out-the-passwords). Participants find the files in the folder `Big-Data/Spark`.

**Later, for the exercises with Livy:** wait until participants have finished the
direct Spark exercises and no job is running. Then choose **3** Select
workshops > **4** Big Data > **1** Spark Beginner > **2** Step 2 > **4** Switch
all worker nodes to local Livy, and answer `y`. This can take many minutes.

### HPC: OpenMP and MPI

One workshop: participants always receive both the OpenMP and the MPI files.
Only the Beginner level is available.

1. **Accounts:** do [Part A](#part-a-participant-accounts).
2. Main menu: **3** Select workshops, then **5** HPC.
3. **3** Publish Beginner workshop; answer `y`. This also prepares the teaching files, so you can skip item 1.
4. Check that you see "HPC publication (OpenMP and MPI) completed".
5. Do [Part C](#part-c-test-and-hand-out-the-passwords). The first start of a participant's server installs the compilers and can take up to 15 minutes. Participants find the files in the folders `HPC/OpenMP` and `HPC/MPI`.

## Part C: test and hand out the passwords

1. Go back to the main menu with **0**.
2. **1** Manage participant cohort > **2** Issue and export credentials. This sets
   new passwords and saves them in `secrets/workshops/`. Skip this step if you
   kept the accounts and the participants still have their passwords.
3. In a private browser window, log in to JupyterHub as one participant and run
   the first exercise.
4. Give each group its password over a secure channel. If you logged in as a
   group and changed its password, give that group the new one.

Participants should log in only after you have published the workshop. A
JupyterHub server that is already running does not receive the new files.

## After the workshop

1. If the workshop has reference solutions, publish them with "Release ...
   reference solutions" in its menu.
2. For an exam, follow the [exam memo](exam-memo.md). Collect the submissions before
   you reset.
3. Ask participants to copy the work they want to keep.
4. **5** Reset workshop cycle > **1** Reset active workshop. **This deletes all
   participants' files.** Wait for "RESET COMPLETE" before you prepare a
   different workshop.

## When no workshop is planned

The machines are open to the internet, so do not leave them running without a
reason.

1. Check that the last reset ended with "RESET COMPLETE".
2. Switch off the workers, then the server.
3. Before the next workshop, switch on the server, then the workers. Wait some
   minutes and run the health check: `scripts/admin/admin-main.sh`, then **1**.

To remove the platform completely, use **3** Clean VMs for a fresh deployment in
the administrator menu. **This deletes everything the platform installed**, so
use it only on machines that have no other purpose.

More detail: [workshop-organiser.md](workshop-organiser.md).

## After a crash: restore the private files

When the admin machine is lost, the platform itself keeps running. On the new machine:

1. Give it access to your GitHub account: make an SSH key with `ssh-keygen`, and add the
   public key on github.com under **Settings > SSH and GPG keys**.
2. Clone Tutorials-Workshops and install Ansible: see
   [Getting started](../README.md#getting-started).
3. Run `scripts/admin/admin-main.sh` and choose **5**. Answer `n` to back up and `y` to
   restore. Give the address of your private repository, the machine that was lost and
   the password of the backup.
4. Choose **1** Run infrastructure health check.

Restoring never overwrites a file that already exists: it says `KEPT YOURS`. That is
normal for the SSH key that you made in step 1.
