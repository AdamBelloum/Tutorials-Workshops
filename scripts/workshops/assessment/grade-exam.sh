#!/usr/bin/env bash
# Organiser tool: grade the collected submissions of one exam (deterministic, private reports).
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: grade-exam.sh

Interactively select a workshop/module exam, then grade the collected
submissions in
  workshop_assets/<workshop>/<module-dir>/assessment/submissions/<exam>/
against the answer model with the same name as the exam:
  <exam>_exam.ipynb  ->  <exam>_answer_model
Another name is accepted only if the folder has one exam and one answer model.

Private reports (summary.csv and per-participant reports) are written to a NEW
folder next to the submissions:
  .../assessment/submissions/<exam>/reports/<UTC>/
The reports contain participant names and e-mail addresses. Git ignores this
folder; never commit them.

Submissions are only read. Run "Collect submissions" first.
Exit status: 0 clean, 1 failed, 2 usage or missing prerequisite.
USAGE
}

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
  usage
  exit 0
elif [[ $# -ne 0 ]]; then
  usage >&2
  exit 2
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
context="$SCRIPT_DIR/../lib/workshop-context.sh"
[[ -r "$context" ]] || {
  printf 'ERROR: Missing workshop context helper.\n' >&2
  exit 2
}
# shellcheck source=../lib/workshop-context.sh
source "$context"
load_workshop_context

repository_root="$WORKSHOP_CONTEXT_REPOSITORY_ROOT"
assets_root="$repository_root/workshop_assets"
manager="$SCRIPT_DIR/assessment-manager.sh"
grader="$SCRIPT_DIR/grade_exam.py"

[[ -t 0 ]] || {
  printf 'ERROR: An interactive terminal is required. Nothing was graded.\n' >&2
  exit 2
}
for command in python3 find; do
  command -v "$command" >/dev/null 2>&1 || {
    printf 'ERROR: Required command not found: %s\n' "$command" >&2
    exit 2
  }
done
for file in "$manager" "$grader"; do
  [[ -r "$file" ]] || {
    printf 'ERROR: Missing or unreadable: %s\n' "$file" >&2
    exit 2
  }
done
cd -- "$repository_root"

umask 077
work="$(mktemp -d "${TMPDIR:-/tmp}/digitafrica-grade.XXXXXXXX")"
work_re='/digitafrica-grade\.[A-Za-z0-9]{8}$'
cleanup_work() {
  if [[ -d "$work" && ! -L "$work" && "$work" =~ $work_re ]]; then
    rm -rf -- "$work"
  fi
}
trap cleanup_work EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

result_file="$work/exam-path"
: > "$result_file"

select_rc=0
bash "$manager" select-exam "$result_file" || select_rc=$?
if (( select_rc != 0 )); then
  printf 'No exam selected (exit code %s). Nothing was graded.\n' "$select_rc" >&2
  exit 1
fi
exam_path="$(<"$result_file")"

# A workshop without modules has its exams in <workshop>/assessment/.
exam_re='^([a-z0-9-]+)/(([A-Za-z0-9][A-Za-z0-9._-]*)/)?assessment/([A-Za-z0-9][A-Za-z0-9._-]*)_exam\.ipynb$'
[[ "$exam_path" =~ ^/[A-Za-z0-9._/-]+$ ]] || {
  printf 'ERROR: Exam path has unsupported characters. Nothing was graded.\n' >&2
  exit 1
}
[[ "$exam_path" == "$assets_root"/* ]] || {
  printf 'ERROR: Exam is not under %s. Nothing was graded.\n' "$assets_root" >&2
  exit 1
}
relative="${exam_path#"$assets_root"/}"
[[ "$relative" =~ $exam_re ]] || {
  printf 'ERROR: Unexpected exam location (want <workshop>/[<module-dir>/]assessment/<name>_exam.ipynb): %s\n' \
    "$relative" >&2
  exit 1
}
workshop="${BASH_REMATCH[1]}"
module_dir="${BASH_REMATCH[3]:-none}"
exam_name="${BASH_REMATCH[4]}"

assessment_dir="${exam_path%/*}"
harvest="$assessment_dir/submissions/$exam_name"

[[ -d "$harvest" && ! -L "$harvest" ]] || {
  printf 'ERROR: No submissions folder: %s\nRun "Collect submissions" first. Nothing was graded.\n' \
    "$harvest" >&2
  exit 1
}
mapfile -t submissions < <(find "$harvest" -maxdepth 1 -type f -name '*.ipynb' -print)
if (( ${#submissions[@]} == 0 )); then
  printf 'ERROR: No collected notebooks in %s. Nothing was graded.\n' "$harvest" >&2
  exit 1
fi

model="$assessment_dir/${exam_name}_answer_model"
if [[ ! -f "$model" ]]; then
  # With one exam and one answer model in the folder, they belong together.
  # Never guess with more: two exams can use the same question names.
  mapfile -t models < <(find "$assessment_dir" -maxdepth 1 -type f -name '*_answer_model' -print)
  mapfile -t exams < <(find "$assessment_dir" -maxdepth 1 -type f -name '*_exam.ipynb' -print)
  if (( ${#models[@]} != 1 || ${#exams[@]} != 1 )); then
    printf 'ERROR: No answer model for this exam. Expected: %s\n' "$model" >&2
    printf 'Found %s answer model(s) and %s exam(s) in this folder:\n' "${#models[@]}" "${#exams[@]}" >&2
    printf '  %s\n' "${models[@]##*/}" "${exams[@]##*/}" >&2
    printf 'Nothing was graded.\n' >&2
    exit 1
  fi
  model="${models[0]}"
fi

# Next to the submissions they belong to; Git ignores the whole assessment folder.
reports_root="$harvest/reports"
[[ ! -L "$reports_root" ]] || {
  printf 'ERROR: The reports folder is a symlink: %s. Nothing was graded.\n' "$reports_root" >&2
  exit 1
}
# Private because of the umask above.
mkdir -p -- "$reports_root"
out_dir="$reports_root/$(date -u +%Y%m%dT%H%M%SZ)"

printf '%s\n' \
  "Workshop:     $workshop" \
  "Module:       $module_dir" \
  "Exam:         $exam_name" \
  "Answer model: ${model#"$repository_root"/}" \
  "Submissions:  ${harvest#"$repository_root"/} (${#submissions[@]} notebook(s))" \
  "Reports:      $out_dir" \
  'Submissions are only read. Reports contain participant e-mail addresses: keep them private.'

grade_rc=0
PYTHONDONTWRITEBYTECODE=1 python3 "$grader" \
  --model "$model" --harvest "$harvest" --out "$out_dir" || grade_rc=$?

if (( grade_rc != 0 )); then
  printf 'ERROR: Grading failed (exit code %s). See messages above.\n' "$grade_rc" >&2
  exit 1
fi
if [[ -f "$out_dir/summary.csv" ]]; then
  printf 'Grading complete.\nSummary for the badge step: %s\n' "$out_dir/summary.csv"
  pending="$(python3 -c 'import csv, sys
print(sum(row["outcome"] == "PENDING REVIEW" for row in csv.DictReader(open(sys.argv[1], encoding="utf-8", newline=""))))' \
    "$out_dir/summary.csv")"
  if (( pending > 0 )); then
    printf '%s\n' '' \
      "REVIEW BY HAND: $pending participant(s) with outcome PENDING REVIEW." \
      'For each of these rows in summary.csv:' \
      '  1. The column manual_items shows the question and the reason.' \
      '  2. Look at the answer in the notebook. PASS = at least half of all questions correct.' \
      '  3. Change status to COMPLETE, and outcome to PASS or NO PASS.' \
      'Create badge refuses the list until this is done. See docs/exam-memo.md, "Review by hand".'
  fi
else
  printf 'ERROR: Grading reported success but %s/summary.csv is missing.\n' "$out_dir" >&2
  exit 1
fi
