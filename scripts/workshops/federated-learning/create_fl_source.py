#!/usr/bin/env python3
"""Create data/source/train.csv, the data file of the Federated Learning workshop.

The file lists the 5,656 training photos of the open iCassava 2019 dataset, with
the disease of each photo as a number. Only the list of file names is downloaded
(about 1 MB), not the photos. An existing train.csv is never changed.
"""
import argparse
import csv
import io
import os
import sys
import tempfile
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

URL = "https://storage.googleapis.com/emcassavadata/cassavaleafdata.zip"
# The list of file names is at the end of the zip file.
TAIL_BYTES = 2_000_000
LABELS = {"cbb": 0, "cbsd": 1, "cgm": 2, "cmd": 3, "healthy": 4}
EXPECTED = {"cbb": 466, "cbsd": 1443, "cgm": 773, "cmd": 2658, "healthy": 316}
DEFAULT_OUTPUT = Path(__file__).resolve().parents[3] / "data/source/train.csv"


def download_tail(url=URL):
    request = urllib.request.Request(url, headers={"Range": f"bytes=-{TAIL_BYTES}"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status != 206:
            raise ValueError("the server did not send only the end of the file")
        return response.read()


def training_rows(tail):
    """Return (image, label) for every training photo, always in the same order."""
    with zipfile.ZipFile(io.BytesIO(tail)) as archive:
        names = archive.namelist()
    rows, found = [], Counter()
    for name in sorted(names):
        parts = name.split("/")
        if len(parts) == 4 and parts[1] == "train" and name.endswith(".jpg"):
            disease = parts[2]
            if disease not in LABELS:
                raise ValueError(f"unknown disease folder: {disease}")
            found[disease] += 1
            rows.append((name, LABELS[disease]))
    if found != EXPECTED:
        raise ValueError(f"unexpected number of photos: {dict(found)}")
    return rows


def write_new(rows, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=output.parent, prefix=".train-")
    try:
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("image", "label"))
            writer.writerows(rows)
        os.chmod(temporary, 0o644)
        os.link(temporary, output)  # Fails if the file exists.
    finally:
        os.unlink(temporary)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    output = parser.parse_args(arguments).output
    if output.exists():
        print(f"Nothing to do: {output} already exists and was not changed.")
        return 0
    try:
        rows = training_rows(download_tail())
        write_new(rows, output)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"ERROR: could not create {output}: {error}", file=sys.stderr)
        return 1
    print(f"Created {output} with {len(rows)} photos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
