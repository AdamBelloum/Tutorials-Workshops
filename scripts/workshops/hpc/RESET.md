# HPC reset

`reset-workshop.sh` removes the two HPC staging folders on the control plane and
the workers of the released inventory:

- `/opt/digitafrica/hpc`: teaching files;
- `/opt/digitafrica/hpc-runtime`: files used to set up the HPC toolchain.

`openmp-01-basics` and `mpi-01-basics` share these folders, so either module
removes them. Participants cannot store anything there: the first folder is
mounted read-only when a participant server starts, the second is never mounted.

All machines are checked before anything is removed. The cleanup is refused if a
path is a symlink, is not a folder, or was moved in the inventory. It does not
compare the files with the repository, so it also works after a `git pull`.
Repeating it is safe.

```bash
scripts/workshops/hpc/reset-workshop.sh --runtime-only --module mpi-01-basics
```

Stop participant servers first. "Reset active workshop" does this, and it also
handles workspaces, accounts and the HPC ConfigMap. Afterwards, prepare the HPC
workshop again to restore the folders.
