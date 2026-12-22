"""Build state_S0 from a record, or compare a record with it. Read-only.

state_S0 holds the organiser machine, the server and ONE worker, because the
number of workers can change between workshops. Every worker of a later record
is compared with that one worker. Names that depend on the worker (host name,
group_NN) are made neutral for the comparison and shown unchanged.

Usage: compare_state.py state-s0 RECORD
       compare_state.py compare BEFORE AFTER
BEFORE is a state_S0 or a complete record; AFTER is a complete record.
"""
import re
import sys

HEADER = "# Recorded state"
MACHINE = "# Machine: "
WORKER = "worker"
NEUTRAL_WORKER = "WORKER"  # Stands for any worker host name.


class RecordError(Exception):
    pass


class Record:
    def __init__(self, path):
        self.path = path
        self.header, self.roles, self.items = [], {}, {}
        with open(path, encoding="utf-8") as stream:
            lines = stream.read().splitlines()
        if not lines or lines[0] != HEADER:
            raise RecordError(f"not a recorded state: {path}")
        for line in lines[1:]:
            if line.startswith(MACHINE):
                role, name = line[len(MACHINE):].split(" ", 1)
                self.roles[name] = role
                self.items[name] = set()
            elif line.startswith("#"):
                self.header.append(line)
            else:
                name, separator, item = line.partition(" | ")
                if not separator or name not in self.items:
                    raise RecordError(f"unexpected line in {path}: {line}")
                self.items[name].add(item)
        # Kubernetes chooses which machine stores a volume, so this belongs to
        # the cluster as a whole, not to one worker.
        for server in self.named("control-plane")[:1]:
            for name in self.named(WORKER):
                volumes = {
                    item for item in self.items[name]
                    if item.startswith("volume-data ")
                }
                self.items[name] -= volumes
                self.items[server] |= volumes
        for role in ("organiser", "control-plane", WORKER):
            if not any(self.items[name] for name in self.named(role)):
                raise RecordError(f"no {role} recorded in {path}")

    def named(self, role):
        return [name for name, value in self.roles.items() if value == role]

    def neutral(self, name):
        """Return {neutral item: recorded item} for one machine."""
        workers = sorted(self.named(WORKER), key=len, reverse=True)
        host = re.compile(
            r"(?<![A-Za-z0-9-])(?:" + "|".join(map(re.escape, workers))
            + r")(?![A-Za-z0-9-])"
        )
        return {
            re.sub(r"\bgroup([_-])[0-9]+(?![0-9])", r"group\1NN",
                   host.sub(NEUTRAL_WORKER, item)): item
            for item in self.items[name]
        }

    def baseline(self, role):
        """The one state for this role; workers must agree about it."""
        first, *others = self.named(role)
        expected = self.neutral(first)
        for other in others:
            if difference(expected, self.neutral(other)):
                raise RecordError(
                    f"{first} and {other} are not in the same state, so "
                    f"{self.path} cannot give one worker state:\n"
                    + "\n".join(difference(expected, self.neutral(other)))
                )
        return expected


def difference(before, after):
    return [f"- {before[key]}" for key in sorted(before.keys() - after.keys())] + [
        f"+ {after[key]}" for key in sorted(after.keys() - before.keys())
    ]


def show_state_s0(path):
    record = Record(path)
    lines = [HEADER, *record.header]
    count = len(record.named(WORKER))
    if not any(line.startswith("# Workers: ") for line in record.header):
        lines.append(f"# Workers: {count}")
    for role in ("organiser", "control-plane", WORKER):
        items = record.baseline(role)
        # Not "worker": that ordinary word also occurs in file names.
        name = NEUTRAL_WORKER if role == WORKER else role
        lines.append(f"{MACHINE}{role} {name}")
        lines += [f"{name} | {item}" for item in sorted(items)]
    print("\n".join(lines))
    return 0


def worker_count(record):
    for line in record.header:
        if line.startswith("# Workers: "):
            return int(line.split(": ")[1])
    return len(record.named(WORKER))


def compare(before_path, after_path):
    before, after = Record(before_path), Record(after_path)
    if worker_count(before) != worker_count(after):
        print(
            f"Note: {worker_count(before)} worker(s) before, "
            f"{worker_count(after)} after. Server files generated from the "
            "worker list, such as jhub-values.yaml, are expected to differ."
        )
    found = 0
    for role in ("organiser", "control-plane", WORKER):
        expected = before.baseline(role)
        for name in after.named(role):
            changes = difference(expected, after.neutral(name))
            found += len(changes)
            print(f"{name}: " + (f"{len(changes)} difference(s)" if changes
                                 else "no differences"))
            for change in changes:
                print("  " + change)
    return 1 if found else 0


def main(arguments):
    try:
        if arguments[:1] == ["state-s0"] and len(arguments) == 2:
            return show_state_s0(arguments[1])
        if arguments[:1] == ["compare"] and len(arguments) == 3:
            return compare(*arguments[1:])
        raise RecordError("wrong arguments")
    except (RecordError, OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
