# Exam memo: from question list to badges

For organisers: how to make, give and grade an exam, step by step. The scripts are
in this repository; your exams belong in a **private** one. Never commit questions
or answers here. All other documents: [Documentation](README.md).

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
| 8 | Grade, then review by hand what the script could not grade | **4** Grade exam | `summary.csv` and reports |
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
Enter means no. The administrator menu, **5** Back up or restore private files, then sends
them to GitHub; you can also commit and push them yourself with the commands shown.

- You are asked only if the folder `Tutorials-Workshops-assessments` is next to your
  folder of Tutorials-Workshops. For another place or name, set
  `DIGITAFRICA_ASSESSMENTS_REPO` to its full path before you start the menu.
- If you change the answer model later, make a new backup with the same menu item: see
  step 9 of [Once: install the platform](workshop-organiser-memo.md#once-install-the-platform).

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
   - **Answer every question.** Run the cell after each answer, and check that it says
     *"Answer ... recorded"*.
   - **Fill in the answer before you run the cell.** The number of runs per question is
     limited (`max_runs`), and a run with an empty or wrong option counts too.
   - Run the last cell, **Submit**. After that, you cannot change anything.

## Grade and reward

7. **3** Collect submissions, after everybody has submitted. You can repeat it.
   **Always do this before a reset:** the reset deletes the participants' files.
8. **4** Grade exam. The reports are in `submissions/<name>/reports/<time>/`, a new
   folder each time you grade. Open the newest `summary.csv` and check every row:
   - `PASS`: at least half of the questions are correct. Points do not count for this.
   - `NO PASS`: fewer than half are correct.
   - `PENDING REVIEW`: the script could not grade at least one question. You decide:
     follow [Review by hand](#review-by-hand) before you create the badges.
9. **5** Create badge. It asks for:
   - the **path of `summary.csv`**: copy the line *"Summary for the badge step"* that
     **Grade exam** printed. It must be the full path, from `/home/` to
     `/summary.csv`; `~` and `*` do not work here;
   - the **workshop name** (required) and the **date** (Enter = today).

   It first does a dry run. That also prints `ISSUED` and web links, but `"mode": "mock"`
   means that nothing was sent. Then it asks *"Issue these badges now?"*: only `y`
   issues them.
   - `PASS` gets the pass badge; `NO PASS` gets the participation badge.
   - It refuses the whole list as long as one row is `PENDING REVIEW`, has no name or
     email address, or has the same email address as another row.
   - You can let it email the badges.
   - *"Network error: Name or service not known"* means that the badge service cannot be
     reached: nothing was issued. Try again later with the same `summary.csv`; see
     [Known limits](#known-limits).
10. **6** Send thanks (optional). It needs `badge_issue_<time>.csv` from step 9. Use mode
    **1** Preview and **3** test message before **4** Send.
11. The `reports` folder contains names, email addresses and grades. Git ignores it;
    never commit it. Then reset the workshop. The reset asks whether to remove the
    collected submissions, but keeps the reports: delete them yourself when you no
    longer need them.

## Review by hand

Only for rows with `PENDING REVIEW`. **Grade exam** shows how many there are. Do this
after the last time you grade: grading again makes a new `summary.csv` without your
decisions. **`summary.csv` in the newest `reports/<time>/` folder is the only file that
you change.** The reports, notebooks and `.state.json` files are only for reading.

1. **Find the question.** The column `manual_items` shows the question and the reason,
   for example `qa5:NO_ANSWER`.
2. **Look at the answer.** Open the participant's notebook in `submissions/<name>/`
   (the column `notebook` gives its name) and compare it with your answer model.

   | Reason | What it means | What you do |
   |---|---|---|
   | `NO_ANSWER` | No answer was recorded: the question was skipped, or its cell was not run | Normally wrong. If the notebook does show an answer, you decide whether it counts |
   | `PARTIAL_CLOZE` | Only some of the blanks were filled in | Normally wrong: all blanks must be correct |
   | `INVALID_VALUE` | The answer is not one of the options, for example a word instead of a letter | Correct if it is clear that the right option was meant |
   | another reason, or `(whole submission)` | The files are damaged or do not belong together | Collect and grade again. If the reason stays, grade the notebook by hand |

3. **Decide.** Add the answers that you accept to `correct_questions`. It is `PASS` if
   that is at least half of **all** questions in the exam, else `NO PASS`.
   Example: 6 correct, 3 wrong and 1 without an answer is 6 of 10: `PASS`.
4. **Write it down.** In that row of `summary.csv`, change only these two values:
   - `status`: from `INCOMPLETE` to `COMPLETE`
   - `outcome`: from `PENDING REVIEW` to `PASS` or `NO PASS`

   Type them exactly like this, in capitals, and save the file as CSV. The other
   columns can stay as they are: the badges do not use them.
5. Repeat this until no row has `PENDING REVIEW`. Then continue with **Create badge**.

## Needed once, for badges and emails

| File | Make it from | Fill in |
|---|---|---|
| `secrets/ninja_badge.ini` | `ninja-badge-client/ninja_badge.example.ini` | API key and the two badge ids |
| `secrets/mail.ini` | `ninja-badge-client/mail.ini.example` | mail server, sender and signature |

Run `chmod 600` on both files. The [badge guide](../ninja-badge-client/README.md)
explains how to find the ids. Use a different id for `pass_template_id` and
`participation_template_id`, else `PASS` and `NO PASS` get the same badge. Each badge
counts towards the limit of your BADGES.ninja account, also with the free version.

## Known limits

- **An older exam notebook** (no `template_name` in its first cell) cannot be started when the
  participant's `assessment` folder holds another exam too. Create it again.
- **BADGES.ninja was not reachable on 25 December 2026:** its internet address was
  switched off, for every user. Check that <https://badges.ninja> opens before you
  promise badges. Without it, everything up to the reviewed `summary.csv` still works.
- **What has been tested:** on 24 and 25 December 2026 one tester took an exam as two
  people in one group: create, publish, submit, collect, grade, review by hand and the
  dry run of the badges. Not tested with a real class, with two exams in one module on
  the real machines, or with Send thanks. Do a full trial before the exam day.
