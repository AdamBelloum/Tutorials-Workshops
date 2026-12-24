# Workshop dataset metadata

## Contents

- `source/train.csv` — cassava training metadata with `image` and `label`
  columns.
- `partitions/group_XX/train.csv` — one prepared local metadata partition for
  each workshop group. The number of groups is determined when the organiser
  prepares the workshop.
- `partitions/partition-manifest.json` — records the source-row count, source
  SHA-256 digest, partition configuration, and partition metadata.

The prepared `group_XX` files are disjoint partitions of `source/train.csv`.
Together, they must cover every source metadata row exactly. The organiser
workflow verifies this relationship using the manifest.

## Partition lifecycle

`source/` and `partitions/` are prepared locally on the admin machine and are
not committed.

- **Prepare:** FL workshop preparation creates one partition per worker VM in
  the selected inventory, with a fixed seed. If `partitions/` already holds a
  complete split for that number of workers and the same source, it is reused
  unchanged. The partitions are then copied to the workers.
- **Restart or stop Flower:** the partitions are left alone.
- **Readiness check:** each worker's manifest must match
  `partitions/partition-manifest.json`.
- **Reset:** the FL workshop reset deletes `partitions/` and keeps
  `source/train.csv`.

## Source, citation, and terms

The source is the training set of the iCassava 2019 challenge: 5,656 photos of
cassava leaves in five classes. The
[public dataset file](https://storage.googleapis.com/emcassavadata/cassavaleafdata.zip)
(1.3 GB) contains only photos. To create `source/train.csv` from its list of file
names, without downloading the photos, run:

```bash
scripts/workshops/federated-learning/create_fl_source.py
```

The script never changes an existing `train.csv`. The label is the folder of the
photo: `cbb` 0, `cbsd` 1, `cgm` 2, `cmd` 3, `healthy` 4.

See also the [challenge page](https://www.kaggle.com/c/cassava-disease/overview)
and [TensorFlow Datasets](https://www.tensorflow.org/datasets/catalog/cassava).

Recommended academic citation:

> Mwebaze, E., Gebru, T., Frome, A., Nsumba, S., & Tusubira, J. (2019).
> *iCassava 2019 Fine-Grained Visual Categorization Challenge*.
> arXiv:1908.02900. https://arxiv.org/abs/1908.02900

This repository must **not** represent the source images or metadata as
CC0-licensed. Use, access, and any redistribution remain subject to the
terms of the challenge and any required permissions. Confirm
those terms before publishing or distributing prepared metadata outside the
authorised workshop context.

## Data handling and workshop scope

The CSV files contain image identifiers and class labels only. The source image
files are not included in this repository.

The workshop uses these metadata records to demonstrate partitioning and
federated-learning workflow mechanics. Its current client creates synthetic
features from local metadata and does not open or classify image pixels.
