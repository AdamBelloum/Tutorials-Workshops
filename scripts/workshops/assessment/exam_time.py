#!/usr/bin/env python3
"""Show or change the time limit of an exam notebook made by build_exam.py.

  exam_time.py EXAM.ipynb               print the time limit in minutes (0 = no limit)
  exam_time.py EXAM.ipynb --minutes N   change it (0 = no limit)

The time is changed in the setup cell, in the text at the top and in the notebook
metadata. Nothing is written unless the notebook has exactly one setup cell.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

MAX_MINUTES = 600
DURATION = re.compile(r"(?m)^(\s*duration_minutes=)(None|[0-9]+)(,)$")
MODE = re.compile(r"(?m)^(\s*mode=)'(timed|manual)'(,)$")
TIME_TEXT = re.compile(r"(?m)^(\s*⏱ \*\*Time limit:\*\* )(?:[0-9]+ minutes|Unlimited)")
MODE_TEXT = re.compile(r"(?m)^(\s*🕹 \*\*Mode:\*\* )(?:Timed \(auto-submit on expiry\)|Manual submit)")


class ExamTimeError(Exception):
    pass


def text_of(cell):
    source = cell.get("source", "")
    return "".join(source) if isinstance(source, list) else source


def load(path):
    try:
        notebook = json.loads(Path(path).read_text(encoding="utf-8"))
        cells = notebook["cells"]
        setup = [c for c in cells
                 if "assessment-setup" in c.get("metadata", {}).get("tags", [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ExamTimeError("not a readable notebook: %s" % path) from exc
    if len(setup) != 1:
        raise ExamTimeError("expected one setup cell, found %d" % len(setup))
    source = text_of(setup[0])
    if len(DURATION.findall(source)) != 1 or len(MODE.findall(source)) != 1:
        raise ExamTimeError("the setup cell has no recognisable time limit")
    return notebook, setup[0]


def minutes_of(setup):
    source = text_of(setup)
    duration = DURATION.search(source).group(2)
    # Without the timed mode the timer never starts, whatever the duration says.
    if MODE.search(source).group(2) != "timed" or duration == "None":
        return 0
    return int(duration)


def change(notebook, setup, minutes):
    mode = "timed" if minutes else "manual"
    source = DURATION.sub(r"\g<1>%s\g<3>" % (minutes or None), text_of(setup))
    source = MODE.sub(r"\g<1>'%s'\g<3>" % mode, source)
    setup["source"] = source.splitlines(keepends=True)

    time_text = "%d minutes" % minutes if minutes else "Unlimited"
    mode_text = "Timed (auto-submit on expiry)" if minutes else "Manual submit"
    for cell in notebook["cells"]:
        text = text_of(cell)
        if cell.get("cell_type") == "markdown" and TIME_TEXT.search(text):
            text = TIME_TEXT.sub(r"\g<1>" + time_text, text)
            text = MODE_TEXT.sub(r"\g<1>" + mode_text, text)
            cell["source"] = text.splitlines(keepends=True)
            break
    else:
        raise ExamTimeError("the text at the top shows no time limit")

    details = notebook.setdefault("metadata", {}).setdefault("assessment", {})
    details["mode"] = mode
    details["duration_minutes"] = minutes or None


def save(path, notebook):
    path = Path(path)
    descriptor, temporary = tempfile.mkstemp(prefix=".exam-time.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(notebook, handle, indent=1, ensure_ascii=False)
            handle.write("\n")
        os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("exam")
    parser.add_argument("--minutes", type=int)
    args = parser.parse_args()
    if args.minutes is not None and not 0 <= args.minutes <= MAX_MINUTES:
        parser.error("--minutes must be 0 (no limit) to %d" % MAX_MINUTES)
    try:
        notebook, setup = load(args.exam)
        if args.minutes is None:
            print(minutes_of(setup))
        else:
            change(notebook, setup, args.minutes)
            save(args.exam, notebook)
    except (ExamTimeError, OSError) as exc:
        sys.exit("ERROR: %s" % exc)


if __name__ == "__main__":
    main()
