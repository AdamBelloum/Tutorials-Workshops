# Exam memo: from question list to badges

For organisers: how to make, give and grade an exam, step by step. The scripts are
in this repository; your exams belong in a **private** one. Never commit questions
or answers here.

## The process at a glance

| Step | You do | Menu **4** Assessment | Result |
|---|---|---|---|
| 1 | Write the question list | – | `<name>.yaml` |
| 2 | Write the answer model | – | `<name>_answer_model` |
| 3 | Check both files | – | |
| 4 | Make the exam notebook | **1** Create exam | `<name>_exam.ipynb` |
| 5 | Save in the private repository | asked at the end of **1** Create exam | copy of the three files |
| 6 | Give the exam | **2** Publish exam | participants get the notebook |
| 7 | Get the answers | **3** Collect submissions | `submissions/<name>/` |
| 8 | Grade, then check every grade | **4** Grade exam | `summary.csv` and reports |
| 9 | Issue badges | **5** Create badge | `badge_issue_<time>.csv` |
| 10 | Send thank-you emails | **6** Send thanks | |
| 11 | Reset the workshop | – (main menu) | |

**You write steps 1 and 2 yourself.** No script makes the question list or the
answer model.

Start the menu on the admin machine, then choose **4** Assessment:

```bash
cd ~/edge-ai-blueprint        # your folder of Tutorials-Workshops
source .venv/bin/activate
scripts/workshops/organizer-main.sh
```

## Where the files go

```text
workshop_assets/<workshop>/<module>/assessment/
    <name>.yaml              question list, you write it
    <name>_answer_model      answer model, you write it: same name, no .md at the end
    <name>_exam.ipynb        made by "Create exam"
    submissions/<name>/      made by "Collect submissions"
        reports/<time>/      made by "Grade exam": summary.csv and one report per person
```

- Use only letters, digits, `.`, `_` and `-` in file names.
- **Use the same `<name>` for all files of one exam**, and do not rename the exam
  notebook. A module can then have more than one exam. If the names differ, grading
  works only when the folder has one exam and one answer model.
- **Federated Learning has no modules:** its folder is
  `workshop_assets/federated-learning/assessment/`, and the menu shows it as
  `federated-learning`.
- The menu shows only workshops that have an `assessment` folder. If yours is missing,
  make the folder first.

## Make the exam

### 1. Write the question list

```yaml
assessment_title: "Module 2 Assessment"
mode: "timed"
duration_minutes: 30
max_cell_retries: 3

questions:
  - id: "m1_intro"
    type: "markdown"
    content: |
      ## Part 1
      Choose the best answer.

  - id: "qa1"
    type: "qa"
    content: "Which option best describes the concept?"
    options:
      - "A) First option"
      - "B) Second option"
      - "C) Third option"
    correct_answer: "B) Second option"
    max_runs: 2
```

- `duration_minutes` is only the suggested time: you choose the time when you create
  and when you publish the exam.
- Every `id` occurs only once. Use `qa1`, `qa2` ... for multiple choice, `c1` ... for
  code, `oq1` ... for fill in the blanks (`cloze`), and `m1_...` for text.
- Do not use `open_question`: it is not graded automatically.
- The [grading guide](../scripts/workshops/assessment/GRADING_GUIDE.md) explains code
  and fill-in questions.

### 2. Write the answer model

One block for every question, with the same `id`. Copy this layout exactly, also the
`-` signs and the word `yaml`:

````markdown
### `qa1`
- **type:** `qa`
- **graded:** `true`
- **points:** `1`

#### `answer_key`
```yaml
correct_letter: B
```
````

If you use an AI chat to write these files, give it both examples and check the
result. A copied text often loses the word `yaml` or gets `*` instead of `-`; the
grading script then finds no answers.

### 3. Check both files

Fill in your own workshop, module and name:

```bash
E=workshop_assets/introduction-to-ai/module2-foundations-of-ml/assessment/NAME
python3 scripts/workshops/assessment/build_exam.py $E.yaml --validate-only
python3 -c 'import sys; sys.path.insert(0, "scripts/workshops/assessment"); import grade_exam as g; m, w = g.parse_model(sys.argv[1]); print(len(m), "answers,", sum(q["points"] for q in m.values()), "points")' ${E}_answer_model
```

The first command must end with "Validation complete". The second must show as many
answers as you have questions, without the text blocks. **No script compares the
answers in the two files:** check that yourself.

### 4. Create the exam notebook

Menu **4** Assessment > **1** Create exam. Choose the module and the question list,
how many questions to include (empty = all) and the time limit in minutes (Enter keeps
the time shown, `0` = no limit). Open the notebook and check that it shows no answers.

### 5. Save it in your private repository

**Create exam** ends with the question *"Copy these files to the private
repository?"*. Type `y` to copy the question list, the exam and the answer model;
Enter means no. You still commit and push them yourself: the commands are shown.

- You are asked only if the folder `Tutorials-Workshops-assessments` is next to your
  folder of Tutorials-Workshops. For another place or name, set
  `DIGITAFRICA_ASSESSMENTS_REPO` to its full path before you start the menu.
- If you change the answer model later, create the exam again or use `copy-files.sh`:
  see step 10 of [Once: install the platform](workshop-organiser-memo.md#once-install-the-platform).

## Give the exam

6. The workshop of this exam must be published and active. Then:
   1. **2** Publish exam. It asks for the time limit again, so you can still change it,
      and asks you to confirm that the notebook has no answers. Participants who already
      have this exam in their folder keep the old time.
   2. Participants get the exam **when their server starts**. If it is running:
      **File > Hub Control Panel > Stop My Server**, then **Start My Server**.
   3. Test it first as one group. Everything you submit in a test is collected too.

   Tell the participants:
   - Open the folder `assessment` and the exam notebook, and run the first cell.
   - Type your **full name** (at least 5 characters). You get your own copy: open it
     with the link and run its first cell. **The time starts now.**
   - Type your **email address** correctly: the badge is sent there.
   - **Answer every question.** Run the cell after each answer.
   - Run the last cell, **Submit**. After that, you cannot change anything.

## Grade and reward

7. **3** Collect submissions, after everybody has submitted. You can repeat it.
   **Always do this before a reset:** the reset deletes the participants' files.
8. **4** Grade exam. The reports are in `submissions/<name>/reports/<time>/`, a new
   folder each time you grade. Open the newest `summary.csv` and check every row:
   - `PASS`: at least half of the questions are correct. Points do not count for this.
   - `PENDING REVIEW`: the script could not grade something, for example a question
     without an answer. Read the participant's report and decide yourself. Then set
     `status` to `COMPLETE` and `outcome` to `PASS` or `NO PASS` in `summary.csv`.
9. **5** Create badge. It needs the path of `summary.csv`, the workshop name and the
   date. It first does a dry run, then asks before it issues anything.
   - `PASS` gets the pass badge; `NO PASS` gets the participation badge.
   - It refuses the whole list as long as one row is `PENDING REVIEW`, has no name or
     email address, or has the same email address as another row.
   - You can let it email the badges.
10. **6** Send thanks (optional). It needs `badge_issue_<time>.csv` from step 9. Use mode
    **1** Preview and **3** test message before **4** Send.
11. The `reports` folder contains names, email addresses and grades. Git ignores it;
    never commit it. Then reset the workshop. The reset asks whether to remove the
    collected submissions, but keeps the reports: delete them yourself when you no
    longer need them.

## Needed once, for badges and emails

| File | Make it from | Fill in |
|---|---|---|
| `secrets/ninja_badge.ini` | `ninja-badge-client/ninja_badge.example.ini` | API key and the two badge ids |
| `secrets/mail.ini` | `ninja-badge-client/mail.ini.example` | mail server, sender and signature |

Run `chmod 600` on both files. The [badge guide](../ninja-badge-client/README.md)
explains how to find the ids. Each badge uses one credit of your BADGES.ninja account.

## Known limits

- **An older exam notebook** (no `template_name` in its first cell) cannot be started when the
  participant's `assessment` folder holds another exam too. Create it again.
- The complete process has been tested with made-up submissions, not yet with a real
  exam. Do a full trial with one group before the exam day.
