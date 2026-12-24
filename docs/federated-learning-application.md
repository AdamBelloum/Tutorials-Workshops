# Federated-learning application

How the Federated Learning workshop works. For the steps to prepare it, follow the
[memo](workshop-organiser-memo.md#federated-learning).

## The idea

Federated learning trains one shared model without collecting the data in one
place:

1. The Flower server sends the current model to every group.
2. Each group trains it on its own data.
3. Each group sends the changed model back, not its data.
4. The server combines the results and starts the next round.

## The parts

| Part | Where it runs | Who starts it |
|---|---|---|
| Flower server | on the server machine, port 8080 | the organiser, by publishing the workshop |
| Flower client | in the JupyterHub server of each group, on the worker of that group | the participants, in notebook 02 |
| Data of a group | on the worker of that group, read-only | copied when the workshop is published |

- Every worker machine is one group. The number of groups changes only after a
  reset.
- Publishing splits `data/source/train.csv` into one part per group. Restarting the
  Flower server keeps the same split. A reset removes it, and keeps the source file.
- Training starts when all groups have started their client, and stops after the
  configured number of rounds.

The workshop demonstrates how federated learning works. The client uses only the
labels in the CSV file and generates artificial features from them. It does not
look at images, so the accuracy has no scientific meaning.

## Manage the Flower server

In the organiser menu: **3** Select workshops, **2** Federated Learning, **4**
Manage Flower server. There you can show the status and the recent logs, start,
stop or restart the server, and set the number of rounds and required clients.

## If something goes wrong

- **A client keeps waiting:** the server waits until all required clients are
  connected. Check that every group has started notebook 02.
- **A client cannot connect:** check the status of the Flower server, then its
  recent logs. The server stops after the last round. To train again, restart it in
  the menu, then let every group run notebook 02 again.
- **A group has no data:** check that the workshop is published. Then stop the
  group's JupyterHub server and start it again.

## Limits

- The connection to the Flower server is not encrypted, and the server accepts any
  client. Run it only during the workshop.
- Federated learning does not make data anonymous: a changed model can still reveal
  something about the data. Do not use sensitive or personal data on this platform.

The application itself is described in the
[runtime README](../workshop_assets/federated-learning/runtime/README.md).

## Related documentation

- [Memo: prepare a workshop](workshop-organiser-memo.md)
- [Operations and validation](operations-and-validation.md)
- [Architecture](architecture.md)
