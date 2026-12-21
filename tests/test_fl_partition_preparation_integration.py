"""Offline FL preparation tests: synthetic data, fake Ansible, no network."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/workshops/federated-learning"

FAKE_COMMAND = r'''#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path
import sys

name = Path(sys.argv[0]).name
if name == "readiness-python":
    name = "readiness"
args = sys.argv[1:]
event = {"type": name, "args": args}
status = 0
if name == "ansible-playbook":
    def argument(flag):
        return args[args.index(flag) + 1]
    values = json.loads(argument("--extra-vars"))
    assert argument("--tags") == "fl_partition_data"
    assert argument("-i") == os.environ["WORKSHOP_INVENTORY"]
    assert values["fl_data_root"] == os.environ["EXPECTED_DATA_ROOT"]
    assert values["workshop_worker_group"] == os.environ["WORKSHOP_WORKER_GROUP"]
    assert values["fl_workshop_client_hosts"] == json.loads(os.environ["EXPECTED_WORKERS"])
    assert values["fl_silo_runtime_root"] == os.environ["WORKSHOP_RUNTIME_ROOT"]
    output = Path(values["fl_data_root"]) / "partitions"
    raw = (output / "partition-manifest.json").read_bytes()
    manifest = json.loads(raw)
    assert manifest["groups"] == len(values["fl_workshop_client_hosts"])
    for group, entry in manifest["partitions"].items():
        data = (output / group / "train.csv").read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
    event.update(
        type="stage", variables=values,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
    )
    status = int(os.environ.get("STAGE_STATUS", "0"))
elif name == "cohort":
    status = int(os.environ.get("COHORT_STATUS", "0"))
elif name == "readiness":
    phase = "prerequisite" if "--skip-participant-mapping" in args else "participant"
    event["phase"] = phase
    key = "PREREQUISITE_STATUS" if phase == "prerequisite" else "PARTICIPANT_STATUS"
    status = int(os.environ.get(key, "0"))
elif name != "flower":
    raise SystemExit("Unexpected fake command: " + name)

with Path(os.environ["EVENT_LOG"]).open("a") as handle:
    handle.write(json.dumps(event) + "\n")
sys.exit(status)
'''


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve() / "repository"
        self.script_dir = self.root / "scripts/workshops/federated-learning"
        self.script_dir.mkdir(parents=True)
        for name in ("prepare-workshop.sh", "prepare_fl_partitions.py", "reset_fl_partitions.py"):
            shutil.copyfile(SCRIPTS / name, self.script_dir / name)
        playbook = self.root / "playbooks/fl-workshop-stage-partitions.yml"
        playbook.parent.mkdir()
        shutil.copyfile(ROOT / "playbooks/fl-workshop-stage-partitions.yml", playbook)
        self.inventory = self.root / "inventory.ini"
        self.inventory.write_text("# Offline fixture: never used by real Ansible.\n")
        self.bin = self.root / "fake-bin"
        self.bin.mkdir()
        for name in ("ansible-playbook", "cohort", "flower", "readiness"):
            command = self.bin / name
            command.write_text(FAKE_COMMAND)
            command.chmod(0o755)
        # The scripts call python3; use the interpreter that has the test
        # requirements (numpy, pandas) whatever python3 is first on PATH.
        python3 = self.bin / "python3"
        python3.write_text(
            "#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n'
        )
        python3.chmod(0o755)
        readiness_impl = self.bin / "readiness-python"
        readiness_impl.write_text(FAKE_COMMAND)
        (self.bin / "readiness").write_text("\n".join((
            "#!/usr/bin/env bash",
            "exec python3 " + shlex.quote(str(readiness_impl)) + ' "$@"',
            "",
        )))
        self.events_path = self.root / "events.jsonl"
        self.data = self.root / "data"
        self.partitions = self.data / "partitions"
        self.source = self.data / "source/train.csv"
        self.source.parent.mkdir(parents=True)
        with self.source.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("image", "label"))
            for label in ("class_a", "class_b"):
                for index in range(12):
                    writer.writerow((f"{label}_{index}.png", label))
        self.original_source = self.source.read_bytes()

    def partition_snapshot(self):
        """Contents and modification times of every generated file."""
        return {
            str(path.relative_to(self.partitions)): (
                hashlib.sha256(path.read_bytes()).hexdigest(),
                path.stat().st_mtime_ns,
            )
            for path in self.partitions.rglob("*") if path.is_file()
        }

    def run_preparation(self, workers=None, group="tier2_workers", **statuses):
        workers = workers if workers is not None else ["worker_z", "worker_a"]
        self.events_path.write_text("")
        environment = os.environ.copy()
        for key in ("STAGE_STATUS", "COHORT_STATUS", "PREREQUISITE_STATUS", "PARTICIPANT_STATUS"):
            environment.pop(key, None)
        environment.update({
            "PATH": str(self.bin) + os.pathsep + environment.get("PATH", ""),
            "SCRIPT_DIR": str(self.script_dir),
            "COHORT_WORKFLOW": str(self.bin / "cohort"),
            "FLOWER_MANAGER": str(self.bin / "flower"),
            "WORKSHOP_READINESS_CHECKER": str(self.bin / "readiness"),
            "WORKSHOP_INVENTORY": str(self.inventory),
            "WORKSHOP_WORKER_GROUP": group,
            "WORKSHOP_RUNTIME_ROOT": "/srv/offline-fixture/fl-runtime",
            "EXPECTED_DATA_ROOT": str(self.data),
            "EXPECTED_WORKERS": json.dumps(workers),
            "EVENT_LOG": str(self.events_path),
        })
        environment.update({key: str(value) for key, value in statuses.items()})
        ordered = " ".join(shlex.quote(worker) for worker in workers)
        group_ids = " ".join(f"group_{index:02d}" for index in range(1, len(workers) + 1))
        runner = r'''
set -euo pipefail
source "$SCRIPT_DIR/prepare-workshop.sh"
die() { printf '%s\n' "$*" >&2; exit 2; }
print_heading() { :; }
record_event() {
  python3 -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); f=p.open("a"); f.write(json.dumps({"type":sys.argv[2],"args":sys.argv[3:]})+"\n"); f.close()' "$EVENT_LOG" "$@"
}
ensure_workshop_activation_allowed() { record_event activation "$@"; }
publish_prepared_fl_cohort() { record_event publish "$@"; }
# Stub destructive workspace cleanup; retain publication in lifecycle assertions.
start_new_cohort() { publish_prepared_fl_cohort "$1"; }
resolve_participant_workers() {
  WORKSHOP_WORKERS=(__ORDERED_WORKERS__)
  WORKSHOP_GROUP_IDS=(__GROUP_IDS__)
}
# Conditional callers disable automatic errexit inside called functions.
if prepare_federated_learning_workshop beginner; then
  exit 0
else
  status=$?
  exit "$status"
fi
'''.replace("__ORDERED_WORKERS__", ordered).replace("__GROUP_IDS__", group_ids)
        result = subprocess.run(
            ["bash", "-c", runner], env=environment,
            capture_output=True, text=True, timeout=60,
        )
        events = [json.loads(line) for line in self.events_path.read_text().splitlines()]
        self.assertEqual(self.source.read_bytes(), self.original_source)
        return result, events

    def reset(self):
        result = subprocess.run(
            [sys.executable, str(self.script_dir / "reset_fl_partitions.py"),
             "--repository-root", str(self.root)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def stage_events(self, events):
        return [event for event in events if event["type"] == "stage"]

    def assert_no_stage_or_publication(self, events):
        self.assertFalse(any(event["type"] in ("stage", "readiness", "publish") for event in events))
        self.assertFalse(any(event["type"] == "flower" and event["args"][0] == "restart" for event in events))

    def test_success_preserves_inventory_order_and_lifecycle_order(self):
        for group in ("tier1_agents", "tier2_workers"):
            with self.subTest(group=group):
                result, events = self.run_preparation(group=group)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([event["type"] for event in events], [
                    "cohort", "activation", "flower", "stage",
                    "readiness", "publish", "readiness", "flower",
                ])
                self.assertEqual(events[0]["args"], ["require-complete"])
                self.assertEqual(events[2]["args"], ["stop"])
                self.assertEqual(events[3]["variables"]["fl_workshop_client_hosts"], ["worker_z", "worker_a"])
                self.assertEqual(events[4]["phase"], "prerequisite")
                self.assertEqual(events[5]["args"], ["beginner"])
                self.assertEqual(events[6]["phase"], "participant")
                self.assertEqual(events[7]["args"], ["restart", "--defaults"])

    def test_first_preparation_generates_split_for_inventory_workers(self):
        self.assertFalse(self.partitions.exists())
        result, events = self.run_preparation(workers=["w1", "w2", "w3"])
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.partitions / "partition-manifest.json").read_text())
        self.assertEqual(manifest["groups"], 3)
        self.assertEqual(len(self.stage_events(events)), 1)
        self.assertNotIn("[y/N]", result.stdout + result.stderr)

    def test_preparing_twice_reuses_the_same_split(self):
        result, first_events = self.run_preparation()
        self.assertEqual(result.returncode, 0, result.stderr)
        first = self.partition_snapshot()
        result, second_events = self.run_preparation()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.partition_snapshot(), first)
        self.assertEqual(
            self.stage_events(first_events)[0]["manifest_sha256"],
            self.stage_events(second_events)[0]["manifest_sha256"],
        )

    def test_different_worker_count_after_reset_gives_new_split(self):
        result, first_events = self.run_preparation(workers=["w1", "w2"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.reset()
        result, second_events = self.run_preparation(workers=["w1", "w2", "w3"])
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.partitions / "partition-manifest.json").read_text())
        self.assertEqual(manifest["groups"], 3)
        self.assertNotEqual(
            self.stage_events(first_events)[0]["manifest_sha256"],
            self.stage_events(second_events)[0]["manifest_sha256"],
        )

    def test_reset_returns_data_to_the_clean_state(self):
        result, _ = self.run_preparation()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.reset()
        remaining = sorted(
            str(path.relative_to(self.data))
            for path in self.data.rglob("*") if path.is_file()
        )
        self.assertEqual(remaining, ["source/train.csv"])
        self.assertEqual(self.source.read_bytes(), self.original_source)

    def test_flower_server_manager_never_touches_partitions(self):
        manager = (SCRIPTS / "manage-flower-server.sh").read_text()
        for reference in ("partitions", "prepare_fl_partitions", "reset_fl_partitions"):
            self.assertNotIn(reference, manager)

    def test_generation_failure_blocks_staging_and_publication(self):
        self.source.write_text("image,label\n")
        self.original_source = self.source.read_bytes()
        result, events = self.run_preparation()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("contains no rows", result.stderr)
        self.assert_no_stage_or_publication(events)

    def test_unreadable_inventory_blocks_generation(self):
        self.inventory.unlink()
        result, events = self.run_preparation()
        self.assertEqual(result.returncode, 2)
        self.assertIn("inventory is not readable", result.stderr)
        self.assertFalse(self.partitions.exists())
        self.assert_no_stage_or_publication(events)

    def test_staging_failure_preserves_status_and_blocks_publication(self):
        result, events = self.run_preparation(STAGE_STATUS=23)
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertTrue(any(event["type"] == "stage" for event in events))
        self.assertFalse(any(event["type"] in ("readiness", "publish") for event in events))
        self.assertFalse(any(event["type"] == "flower" and event["args"][0] == "restart" for event in events))

    def test_incomplete_cohort_blocks_preparation_in_conditional_caller(self):
        result, events = self.run_preparation(COHORT_STATUS=13)
        self.assertEqual(result.returncode, 13, result.stderr)
        self.assertEqual([event["type"] for event in events], ["cohort"])
        self.assertFalse(self.partitions.exists())

    def test_prerequisite_failure_blocks_publication_in_conditional_caller(self):
        result, events = self.run_preparation(PREREQUISITE_STATUS=7)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertFalse(any(event["type"] == "publish" for event in events))
        self.assertFalse(any(event["type"] == "flower" and event["args"][0] == "restart" for event in events))

    def test_participant_readiness_failure_blocks_restart_in_conditional_caller(self):
        result, events = self.run_preparation(PARTICIPANT_STATUS=9)
        self.assertEqual(result.returncode, 9, result.stderr)
        self.assertTrue(any(event["type"] == "publish" for event in events))
        self.assertFalse(any(event["type"] == "flower" and event["args"][0] == "restart" for event in events))


if __name__ == "__main__":
    unittest.main(verbosity=2)
