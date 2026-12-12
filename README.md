# ABET course folder builder

Python scripts that build the course folder ABET program coordinators collect
each term from a Canvas course: copies of every assessment with solutions, and
High, Medium, and Low graded student samples with the instructor's feedback,
as PDF, zipped together with the syllabus and the instructor's resume. They
read from Canvas through its API and handle both classic quizzes and New
Quizzes. Everything specific to a course or a term is in a settings folder
of its own, one per course, so one copy of the scripts serves every course
you teach.

They were written for IEE 475 (Simulating Stochastic Systems) at Arizona
State University in Fall 2026; `examples/IEE475/` holds IEE 475's settings and
its two-page ABET syllabus as a worked example. The source is at
<https://github.com/tpavlic/canvas-abet-folder>.

## What it builds

```text
IEE475_TedP_Fall2026/
├── README.txt                    what is where (written by hand)
├── Syllabus/                     the two-page ABET syllabus and the course syllabus (by hand)
├── Assessments/
│   ├── Labs/, Final Project/     each assignment as posted on Canvas, with its rubric
│   ├── Interactive Canvas Activities/
│   │                             each quiz with every question, the answers, and the feedback
│   ├── Exams/                    each exam, blank, and its solution key
│   └── Homework/                 handouts and solutions (by hand)
├── Student Sample Work/          High, Medium, and Low samples of each item,
│                                 each with a page of the grader's feedback
└── Resume/                       the instructor's CV (by hand)
```

The top-level layout follows what ASU's program coordinators asked for. The
folder's name and the folders under `Assessments/` for assignments and
quizzes (`Labs`, `Final Project`, and `Interactive Canvas Activities` above)
are IEE 475's and are set in `course.json`.

## Requirements

- Python 3 (standard library only; developed with Python 3.15).
- Google Chrome or Chromium, used headless to print pages to PDF.
- `qpdf`, to join PDFs.
- For the exam keys: `lualatex` (TeX Live or MacTeX) and `pandoc`.
- A Canvas API token for an account that teaches the course.

The scripts were developed on macOS. On another system, set `chrome` in
`course.json` to the Chrome or Chromium executable.

## Quick start

New to these scripts? `GETTING_STARTED.md` walks through getting a Canvas
token, setting up a course, and a first test run. In short:

```sh
git clone https://github.com/tpavlic/canvas-abet-folder.git ~/canvas-abet-folder
export PATH="$HOME/canvas-abet-folder:$PATH"     # add to ~/.zshrc to keep it
# 1. Save your Canvas token, readable only by you (or set CANVAS_API_TOKEN).
pbpaste > ~/.config/canvas/token && chmod 600 ~/.config/canvas/token
# 2. Make a settings folder for your course from the example, and edit
#    course.json and term.json in it.
cp -R ~/canvas-abet-folder/examples/IEE475 ~/Teaching/IEE380-abet
cd ~/Teaching/IEE380-abet
# 3. Check what the settings find, then build everything Canvas can provide,
#    into a scratch folder first.
update_term_ids.py
ABET_ROOT=~/Desktop/ABET-test build_folder.py
```

## Several courses

Each course has its own settings folder holding its `course.json` and
`term.json` (and, if you like, the source of its ABET syllabus). Every script
uses the settings folder named by `--course`, or else the folder you run it
from (`build_folder.py` says which at the start), so switching courses is a
matter of which folder you name:

```sh
cd ~/Teaching/IEE380-abet && build_folder.py           # the course whose settings are here
build_folder.py --course ~/Teaching/IEE475-abet        # or name one from anywhere
exam_key.py Final --course ~/Teaching/IEE475-abet      # every script takes --course
```

Run anywhere else, a script stops and says how to make a settings folder; it
never falls back to another course's settings. Keeping each settings folder
with that course's own files (or in its repository) keeps its choices with the
course. The folders built for different courses go side by side under the
`root` in each `course.json` (default `~/Desktop/ABET`), each with its own
caches in `work/<folder name>/`, so give each course its own `folder` name.
`GETTING_STARTED.md` has a worked example with two courses.

## Usage

`build_folder.py` runs every step below in order and stops at the first
one that fails; resume with `--from <step>`. `--only` and `--skip` choose
steps, and `--list` lists them. Before zipping, it checks that the parts
added by hand are there. The examples here assume the scripts' folder is on
your `PATH`, as in the quick start; otherwise give each script's full path.

| Step | Script | What it writes |
| --- | --- | --- |
| `check` | `abet_canvas.py` | nothing; shows the course and every assignment the settings find |
| `assignments` | `export_assignments.py` | each assignment chosen by `export`, as posted, with its rubric |
| `quizzes` | `export_quizzes.py` | each quiz chosen by `quizzes` in `course.json`, with all alternates, answers, and feedback |
| `keys` | `exam_key.py --all` | for each exam, the blank exam and one solution key |
| `samples` | `make_samples.py` | High, Medium, and Low samples of each item under `samples` |
| `exam-samples` | `exam_samples.py` | High, Medium, and Low exam samples |
| `zip` | `make_zip.py` | the zip beside the folder |

The `keys` step writes `<Exam>_Exam.pdf` and one key per exam into
`Assessments/Exams/`: `<Exam>_Exam_Solution_Key_with_Feedback.pdf` if any
question has feedback, and otherwise `<Exam>_Exam_Solution_Key.pdf`. It
replaces files of those names, so skip it where you would rather keep copies
printed from Canvas (as IEE 475's Fall 2026 folder did).

Each script also runs on its own, and its docstring describes its options;
each takes `--course` too. For example, `exam_key.py Midterm --blank`
builds one blank exam, and `make_samples.py "Homework J2"` rebuilds one
item's samples.

Added by hand, before the zip:

1. The two-page ABET syllabus in your coordinators' format.
   IEE 475's, `examples/IEE475/IEE475_ABET_Syllabus.tex`, is an example to
   adapt (build it with `lualatex` twice and copy the PDF to `Syllabus/`). Its educational objectives repeat the course syllabus's
   learning outcomes word for word, because reviewers read both. Also add the
   full course syllabus and, if you have one, the semester schedule.
2. Homework handouts and solutions, project guides, and slide decks
   (exported to PDF), in `Assessments/`.
3. Your resume in `Resume/`, and a `README.txt` at the top of the folder
   saying what is where.

## Configuration

A course's settings folder holds two files. `course.json` holds what stays
the same from term to term:

- the Canvas site, the token file, the course label and title, and the
  instructor;
- where the folder is written (`root`, default `~/Desktop/ABET`) and its name
  (`folder`, where `{termtag}` becomes, for example, `Fall2026`);
- `exam_format`: how exams are described, the names of their stages, and
  which administrative exam questions to leave out of samples;
- `exam_key_notice`: the copyright notice printed on exam keys;
- `quizzes`: which quizzes to export (a `name` pattern and `skip` words),
  the folder under `Assessments/` they go in (`folder`, default `Quizzes`),
  and what to call them (`kind`);
- `assignments`, which assignments to use, named by pattern:
  - `export`: one entry per folder under `Assessments/`, with a pattern; every
    published, graded assignment whose name matches is exported there, with
    its instructions and rubric (IEE 475: `"Labs": "^Lab \\d+ Report"` and
    `"Final Project": "^Final Project:"`).
  - `samples`: one entry per item to sample, with a `label` (the folder
    name), a `name` pattern that must match exactly one published assignment,
    and an optional `rule` (see "How samples are chosen"). Whether an item is
    a group assignment comes from Canvas.
  - `exams`: for each exam, one pattern per stage (one for an ordinary exam,
    two for a two-stage exam); each must match exactly one published quiz,
    classic or New, so an "Adjustment" assignment with a similar name is
    never picked.

Patterns are case-insensitive regular expressions searched in the assignment
name (`^` anchors the start, `\b` ends a word, and parentheses are escaped as
`\(`; in JSON every backslash is written twice). A numeric assignment ID may
stand in for any pattern, and then no search is done. A pattern that matches
nothing, or more than it should, stops the run with a list of what it
matched; nothing is guessed.

`term.json` holds what changes each term. Usually that is only the term,
such as `{"term": "Fall 2026"}`: the course is then found among the courses
you teach by its label and term, and every assignment by its pattern. Add
`"course_id"` if the course search cannot find the course (it stops and lists
what it found), and an `"assignments"` block to override any of
`course.json`'s for one term.

Set `ABET_ROOT` to write the folder somewhere else, for example for a test
run. Caches are kept in `work/<folder name>/` beside the folder.

## Each new term

In the course's settings folder (or with `--course`):

```sh
update_term_ids.py --term "Spring 2027"           # check what it finds
update_term_ids.py --term "Spring 2027" --write   # record it in term.json
build_folder.py
```

`update_term_ids.py` searches afresh, ignoring IDs already in `term.json`,
and with `--write` records the course and each assignment as IDs, with each
assignment's Canvas name beside its ID for reading. Recording is optional; it
gives a list to check before a run and keeps later runs from depending on
names staying the same during the term. It also records the term the IDs
belong to (`ids_for_term`): if `term` is later changed without rerunning it,
every script stops and says to rerun it, and an assignment ID that is not in
the course stops the run the same way. A `course_id` typed in by hand must
look like the term (its name, code, or Canvas term contains the term's
words); if the course is named some other way, confirm it with
`--course-id`.

## How samples are chosen

Among graded submissions with a nonzero score and recorded feedback, High and
Low are at about the 90th and 10th percentiles of the score, or, for items
given `"rule": "extremes"` (IEE 475's homeworks, where nearly everyone earns
full marks), the highest and the lowest nonzero scores. Medium is the
submission whose score is nearest the midpoint of those two. If scores bunch
up so that no score lies strictly between High and Low, Low steps down to the
next lower score until one does, so that High > Medium > Low. Group
assignments use one submission per group.

Exams are chosen the same way by first-stage score, only among students whose
question-by-question points add up to their Canvas score on every stage. A
two-stage sample shows the same student's attempt on both stages, after a
table of points by question on each.

Each sample PDF begins with a page reproducing the Canvas record (the score,
every rubric rating with the grader's comments, and the submission comments),
followed by the student's files as Canvas's document viewer renders them,
with any SpeedGrader markup. Uploaded videos, and spreadsheets that would
print to more than 10 pages, are saved beside the PDF instead; other files
(such as simulation models) are listed on the feedback page. Samples include
only the students' own work, never transcripts or other material made from
it.

## Classic quizzes and New Quizzes

Quizzes and exams may be either kind, and an exam's stages may even differ.
Keys and blank exams are typeset in LaTeX the same way for both, as tagged
PDF/UA-2 files, with formulas typeset as math.

- **New Quizzes:** the questions come from the New Quizzes API, and each
  student's responses from the quiz's "student analysis" report, which
  `exam_samples.py` asks Canvas to generate. (Generating a report changes
  nothing students see; it is the only request the scripts make that is not
  a read.)
- **Classic quizzes:** the questions come from the quiz API, and each
  student's responses from the graded attempt, together with the questions
  that attempt showed.
- **Question groups** (a question drawn at random from several) are listed
  with every alternate, numbered by the slot they fill ("Question 5,
  alternate 2").
- **Question banks:** a classic group linked to a question bank has no
  questions in the quiz's own list, and the API cannot list a bank. When a
  quiz's listed questions add up to fewer points than the quiz is worth, the
  scripts gather the bank's questions from every student's attempt and list
  those, saying so in the PDF; a bank question that no student drew cannot be
  shown. Exam samples are not affected, since each shows the questions that
  student was given.

## Canvas details the scripts rely on

- An attachment's `preview_url` opens a document-viewer (DocViewer) session.
  In that session, `annotations` lists the SpeedGrader marks; POST
  `annotated.pdf`, poll `annotated.pdf/is_ready` (it returns 404 until the
  job is queued), and then GET `annotated.pdf`. This turns Word and
  PowerPoint files into PDFs without Office.
- The API has no way to get one student's quiz attempt as a PDF. (By hand, a
  New Quiz's Moderate page opens each student's attempt in a view that prints
  cleanly to PDF; that is the alternative to `exam_samples.py`.) POST
  `/api/quiz/v1/courses/{course}/quizzes/{id}/reports` with report type
  `student_analysis` returns a CSV of every response and its points; its
  `ItemID` is the question's bank entry ID.
- A New Quizzes report can list an answered question as "Not Attempted" (IEE
  475's Fall 2026 final: one question for 59 of 60 students), so its points do
  not always add up to the Canvas score. The pick rule above avoids those
  students, and a question with no recorded response says so in its PDF.
- A classic attempt's questions come from
  `/quizzes/{id}/questions?quiz_submission_id=...&quiz_submission_attempt=...`,
  and its responses and points from the assignment submission's
  `submission_history`. Formula ("calculated") questions store each generated
  variant as an answer; keys show the variable ranges, the formula, and three
  example variants, and samples show the student's own variant.

## Limitations

The scripts have been used on one course (IEE 475) at one school (Arizona
State University's Canvas), on macOS. Known gaps, and cases not yet tested:

- **New Quizzes item banks drawn at random.** A New Quiz item that draws
  questions at random from an item bank is not handled: as far as we know, the
  New Quizzes API does not list a bank's questions, so keys and blank exams
  would leave those questions out. Exam samples are unaffected, since each
  student's responses come from the quiz's report. Classic quizzes' question
  groups and banks are handled (see above).
- **Bank questions no student drew.** For a classic group linked to a
  question bank, only the questions some student was given can be shown, and
  none can be shown before anyone takes the quiz; the PDF says so.
- **Some New Quizzes question types.** Keys and blank exams lay out choice,
  multiple answer, true/false, matching, numeric, fill-in-the-blank, and essay
  questions. Others (ordering, categorization, hot spot, formula, and file
  upload) appear with their question text and a note that the answer format
  is not shown, and exam samples show such responses as plain text.
- **Classic-quiz exams** have been tested on graded classic quizzes standing
  in for exams, not yet on a real classic-quiz exam.
- **Uploaded files** other than documents, slides, spreadsheets, images, and
  videos (simulation models, archives, code) are listed by name on a sample's
  feedback page rather than included.
- **Undocumented Canvas endpoints.** The document-viewer requests that render
  submissions with SpeedGrader marks are not part of Canvas's documented API
  and may change.
- **Other systems.** Windows and Linux should work with `chrome` set in
  `course.json`, but have not been tried.

Reports of other cases, and fixes, are welcome as GitHub issues or pull
requests.

## Privacy

The scripts only read from Canvas, apart from the report requests above. The
folder, the zip, and the caches in `work/` hold student names, grades, and
work; store and share them only as your program directs, delete `work/` when
done, and keep all of them out of any repository. Never commit the Canvas
token.

## License

Released under the [MIT License](LICENSE). Copyright © 2026 Theodore P. Pavlic.
