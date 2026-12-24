# Operations and validation

For administrators and organisers who check the platform or look for the cause of
a problem. Commands run on the admin machine, in the repository folder, with
`.venv` active. The examples use the Tier-2 inventory.

A successful check at one level says nothing about the next level:

| Level | It works when | How to check |
|---|---|---|
| Infrastructure | the machines and JupyterHub are available | [Health check](#health-check) |
| Login and server | a participant can log in, start a server and see the files | [Test as a participant](#test-as-a-participant) |
| Workshop | a participant can run the first exercise | the last part of the [memo](workshop-organiser-memo.md#part-c-test-and-hand-out-the-passwords) |

## Health check

Run `scripts/admin/admin-main.sh`, choose **1** Run infrastructure health check and
select the tier. It changes nothing. You must see "All requested checks passed".

For one part only, run the script directly:

```bash
scripts/admin/health-check.sh --tier tier2 infrastructure
```

| Scope | What it checks |
|---|---|
| `deployment` | infrastructure and JupyterHub (default) |
| `infrastructure` | k3s machines, workloads and recent events |
| `jupyterhub` | the JupyterHub release and its public login page |
| `identity` | Keycloak, its database and its public address |
| `all` | everything in `deployment`, and the participants' runtime on each worker |

## Test as a participant

1. Open the JupyterHub address in a private browser window.
2. Log in as a participant and start the server.
3. Check that the workshop files are in the home folder.
4. Create a small file, stop the server and start it again. The file must still be
   there.

| What you see | Where to look |
|---|---|
| The page does not open | firewall, DNS, certificate; run the health check |
| The login fails | the password, or Keycloak: scope `identity` of the health check |
| "403 Forbidden" after the login | the account has no workshop group: show the participant-account status in the organiser menu |
| The server does not start | the [logs](#look-at-the-logs): image download, disk space, memory |
| The workshop files are missing | the server was started before the workshop was published: stop it and start it again |

## Look at the logs

```bash
ansible -i inventories/workshop/tier2/hosts.ini tier2_server -b \
  -m ansible.builtin.shell -a '
    k3s kubectl -n digitafrica get pods -o wide
    k3s kubectl -n digitafrica get events --sort-by=.lastTimestamp | tail -n 30
    k3s kubectl -n digitafrica logs deployment/hub --tail=80
  '
```

To see why the server of one participant does not start, take its pod name from
the first list:

```bash
ansible -i inventories/workshop/tier2/hosts.ini tier2_server -b \
  -m ansible.builtin.shell -a 'k3s kubectl -n digitafrica describe pod <pod-name>'
```

## Common problems

**Ansible cannot connect to a machine.** Test it with:

```bash
ansible -i inventories/workshop/tier2/hosts.ini all -m ping
```

Check that the machine is on, that the network or VPN works, and that you can log
in with SSH. If the message says that the host identification has changed, see
[Target nodes](infrastructure-deployment.md#target-nodes).

**A worker is missing or `NotReady`.** Look at its service, then deploy again with
the administrator menu:

```bash
ansible -i inventories/workshop/tier2/hosts.ini <worker> -b -m command -a 'systemctl status k3s-agent'
```

**A Flower client cannot reach the server.** See
[Federated-learning application](federated-learning-application.md#if-something-goes-wrong).

**Helm reports a schema validation error.** A setting in
`roles/k8s_apps/templates/jhub-values.yaml.j2` does not fit the chart version. Correct
the template, not the generated file on the server, and deploy again.

## After changing the repository

Check the playbook first:

```bash
ansible-playbook -i inventories/workshop/tier2/hosts.ini playbooks/tier2.yml --syntax-check
```

Then apply the change with **2** Reconcile workshop applications in the organiser
menu, or deploy again with `scripts/admin/deploy-infrastructure.sh tier2
applications`. Both change the running platform. Afterwards, repeat the checks
above.

## Compare the state before and after a workshop

`scripts/workshops/record-state.sh` records what exists on all machines and shows
the differences between two records. Use it to check that a reset removed
everything. `record-state.sh --help` explains the options.

## Related documentation

- [Memo: prepare a workshop](workshop-organiser-memo.md)
- [Infrastructure deployment](infrastructure-deployment.md)
- [Federated-learning application](federated-learning-application.md)
- [Architecture](architecture.md)
