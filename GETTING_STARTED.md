# Getting started: building an ABET course folder from your Canvas course

These scripts build the course folder that ABET program coordinators ask for
(syllabus, copies of assessments, and High, Medium, and Low graded student
samples with the feedback you gave) from a Canvas course. They were written
for IEE 475, but everything specific to a course is in two settings files.
This guide takes you from nothing to a first test run. `README.md` is the full
reference.

The scripts only **read** from Canvas. The one exception is that, for exams
given as New Quizzes, `exam_samples.py` asks Canvas to generate response
reports (a spreadsheet of every student's answers), which students never see.
Nothing is posted, graded, or published.

## 1. What you need

- A Mac. The default Chrome path in `course.json` is the macOS one; on another
  system, set `"chrome"` to your Chrome or Chromium executable.
- Python 3. The scripts use only the standard library, so there is nothing to
  install with `pip`. (They were developed with Python 3.15.)
- Google Chrome, used in the background to print pages to PDF.
- `qpdf`, to join PDFs: `brew install qpdf` with [Homebrew](https://brew.sh).
- For the exam keys and blank exams, and for quizzes given as New Quizzes:
  `pandoc` (`brew install pandoc`) and a TeX distribution with `lualatex`,
  such as [MacTeX](https://tug.org/mactex/). The fonts they use come with
  TeX Live.

## 2. Get a Canvas API token

The token lets the scripts read your courses as you. Treat it like a password.

1. In Canvas, open **Account** (your picture at the top left), then
   **Settings**.
2. Under **Approved Integrations**, click **+ New Access Token**.
3. For **Purpose**, enter something like "ABET course folder". Set an
   **Expires** date; the end of the term is a sensible choice.
4. Click **Generate Token** and copy the token right away. Canvas shows it
   only once.
5. Save it in a file that only you can read. In Terminal, with the token still
   on the clipboard:

   ```sh
   mkdir -p ~/.config/canvas
   pbpaste > ~/.config/canvas/token
   chmod 600 ~/.config/canvas/token
   ```

   Then check the file holds just the token: `wc -c ~/.config/canvas/token`
   should show about 70 characters.

The token acts with all of your Canvas permissions in every course you teach,
so never email it, paste it into a document, or put it in a folder that is
shared or under version control. When you no longer need it, delete it on the
same Settings page. If a script later stops with an HTTP 401 error, the token
has expired or was deleted; make a new one the same way.

If you would rather not keep the token in a file, set it for one Terminal
session instead: `export CANVAS_API_TOKEN='...'`.

## 3. Get the scripts and make a settings folder for your course

Get your own copy of the scripts: clone
<https://github.com/tpavlic/canvas-abet-folder> (or use its **Code >
Download ZIP** button), or copy the folder a colleague gave you. So that
Terminal finds the scripts from any folder, add that folder to your `PATH`;
for example, if the scripts are in `~/canvas-abet-folder`:

```sh
echo 'export PATH="$HOME/canvas-abet-folder:$PATH"' >> ~/.zshrc
```

and open a new Terminal window. (Otherwise, type each script's full path,
such as `~/canvas-abet-folder/build_folder.py`.)

Each course you teach gets a settings folder of its own, kept wherever you
like, for example with that course's other files. Make one from the example:

```sh
cp -R ~/canvas-abet-folder/examples/IEE475 ~/Teaching/IEE380-abet
```

Then, in the new folder, delete `IEE475_ABET_Syllabus.tex` (or keep it as a
model for your own ABET syllabus) and edit two files.

**`term.json`**: replace everything in it with just the term, written the way
it appears in your Canvas course's name or term (both words must appear there):

```json
{ "term": "Fall 2026" }
```

**`course.json`**: change these settings to your course's:

- `canvas`: your school's Canvas address (ASU: `https://canvas.asu.edu`).
- `course_label` and `course_title`, for example `"IEE 380"` and
  `"Probability and Statistics for Engineering Problem Solving"`. The label is
  also how your course is found in Canvas, so it must appear in the course's
  name or code there (spaces are ignored).
- `instructor`: your name as it should appear on exam keys.
- `folder`: the name of the folder to build (and of its zip), for example
  `"IEE380_JaneD_{termtag}"`, where `{termtag}` becomes `Fall2026`. Follow
  the naming your coordinators asked for. `root` is where it is built
  (default `~/Desktop/ABET`); folders for different courses go side by side
  there.
- `exam_format`: a sentence describing your exams, the names of the stages (if
  your exams have two stages), and `admin_titles`, words that appear in the
  titles of exam questions to leave out of student samples (attendance,
  honor pledge, and so on). Use `[]` if there are none.
- `quizzes`: which Canvas quizzes (classic or New) to export as
  assessments, other than your exams: `name` is a pattern for their titles
  (IEE 475's is `"^ICA"`, for titles that begin with "ICA"), `skip` lists
  words that exclude a quiz (such as `PRACTICE`), `folder` is where they go
  under `Assessments/` (for example `"Quizzes"`), and `kind` is what to
  call them. If you have none, remove `name`.
- `assignments`: which of your assignments to use, by name:
  - `export`: the folders under `Assessments/` to export assignments into,
    each with a pattern; every published, graded assignment whose name
    matches goes into that folder with its instructions and rubric. IEE
    475's are `"Labs": "^Lab \\d+ Report"` and
    `"Final Project": "^Final Project:"`; yours might be, for example,
    `"Projects": "^Project"` and `"Design Reports": "^Design Report"`.
    Use `{}` for none.
  - `samples`: one entry per assignment to take High, Medium, and Low samples
    from, with a `label` (the folder name) and a `name` pattern matching
    exactly one assignment. Add `"rule": "extremes"` where nearly everyone
    scores near full marks, so that the samples span the real range.
  - `exams`: for each exam, the pattern of its quiz, classic or New (or two
    patterns, for a two-stage exam). If your exams are on paper, use `{}`
    and add the exams and samples by hand.

Patterns are searched in assignment names, ignoring case. Most of the time the
start of the name is enough, written with `^` in front. In a pattern, `\b`
marks the end of a word and `\(` stands for a literal parenthesis, and inside
`course.json` every backslash is written twice. So `"^Homework 3\\b"` matches
"Homework 3 - Regression" but not "Homework 30", and
`"^Final Exam \\(Stage 1\\)"` matches "Final Exam (Stage 1)". Instead of a
pattern, you may give the assignment's number from its Canvas address
(`.../assignments/1234567`).

## 4. Check what the settings find

Every script uses the settings folder you run it from, or the one named with
`--course`. In your course's settings folder:

```sh
cd ~/Teaching/IEE380-abet
update_term_ids.py
```

This prints your Canvas course and every assignment each setting matched. If
a pattern matches nothing or too much, it stops and lists what it found; fix
the pattern and run it again. If your course is not found (for example because
its Canvas name does not contain the term), it lists your courses; add
`"course_id": <number>` to `term.json`, taking the number from the course's
Canvas address. When the list is right, save it:

```sh
update_term_ids.py --write
```

Each new term, run `update_term_ids.py --term "Spring 2027" --write` instead
of editing `term.json` by hand. If the term changes without rerunning it, every
script stops and says so, rather than quietly using last term's course.

## 5. Build the folder

For a first try, write everything to a scratch folder instead of the default
`~/Desktop/ABET`:

```sh
export ABET_ROOT=~/Desktop/ABET-test
build_folder.py
```

This runs every step in order: the assignments with their rubrics,
the quizzes with answers and feedback, the blank exams and solution keys, the
High, Medium, and Low samples, and the exam samples. If a step fails, fix
it and continue with `build_folder.py --from <step>`; `build_folder.py
--list` lists the steps, and each one is also a script you can run on its
own. The samples step downloads every sample through Canvas's document
viewer, including any marks made in SpeedGrader, so it takes several minutes,
and more for video submissions.

Then add by hand what Canvas cannot provide: the two-page ABET syllabus (in
the format your coordinators ask for; IEE 475's
`examples/IEE475/IEE475_ABET_Syllabus.tex` is an example to adapt, and its educational objectives
repeat the course syllabus's learning outcomes word for word, since reviewers
read both), your full course syllabus, your homework handouts and solutions,
any slide decks, your resume, and a short `README.txt` at the top of the
folder explaining what is where. Then make the zip with
`build_folder.py --only zip`, which first checks that
the syllabus, the resume, and `README.txt` are there.

## 6. Several courses: switching from one to another

Every course gets its own settings folder, made the same way as in step 3,
and the scripts are shared. Suppose you teach IEE 380 and IEE 475 this term:

```text
~/Teaching/IEE380-abet/     course.json, term.json   (IEE 380's settings)
~/Teaching/IEE475-abet/     course.json, term.json   (IEE 475's settings)
~/canvas-abet-folder/       the scripts (on your PATH)
```

Give each course its own `folder` name in its `course.json` (for example
`"IEE380_JaneD_{termtag}"` and `"IEE475_JaneD_{termtag}"`), so that their
folders and zips sit side by side in `~/Desktop/ABET/` without overwriting
each other.

To work on a course, either go to its settings folder and run the scripts
there, or stay where you are and name the folder with `--course`:

```sh
cd ~/Teaching/IEE380-abet
update_term_ids.py --term "Fall 2026" --write
build_folder.py

build_folder.py --course ~/Teaching/IEE475-abet          # from anywhere
exam_key.py Midterm --course ~/Teaching/IEE475-abet      # works for every script
```

`build_folder.py` and `update_term_ids.py` start by naming the course, the
term, and the settings folder they are using, so you can tell at a glance
which course you are building. A
script run in a folder without a `course.json` (and with no `--course`) stops
and says so rather than guess. Each new term, run `update_term_ids.py --term
"<new term>" --write` once in each course's settings folder.

If you switch often, a shell alias per course saves typing; for example, in
`~/.zshrc`:

```sh
alias abet380='build_folder.py --course ~/Teaching/IEE380-abet'
```

Then `abet380`, `abet380 --only keys`, and so on build IEE 380's folder.

## 7. Student privacy

The folder and zip contain student names, grades, and work. Store and share
them only as your program directs. The scripts also keep caches with every
student's exam responses in `work/` beside the folder (for example
`~/Desktop/ABET/work/IEE380_JaneD_Fall2026/`); delete it when you are done. Do not copy
either into a shared drive or a code repository other than as your
coordinators instruct.

## 8. If something goes wrong

- **"No course settings in ..."**: run the script in your course's settings
  folder, or add `--course <folder>` (step 4).

- **HTTP 401**: the token expired, was deleted, or the token file has extra
  text in it. Make a new token (step 2).
- **"Found 0 courses"** or **"Found 2 courses"**: add `"course_id"` to
  `term.json` (step 4).
- **"the pattern ... matches 0 (or 3) published assignments"**: adjust that
  pattern in `course.json`; the message lists what it matched.
- **"Questions worth N points are drawn from a question bank ..."** in a quiz
  or exam PDF: a classic quiz draws questions from a linked question bank,
  which the Canvas API cannot list, and no student attempt shows them yet.
  Once students have taken the quiz, rerun the step; the questions they were
  given are then listed.
- **`lualatex failed`** from `exam_key.py`: check that MacTeX is installed and
  that `lualatex` and `pandoc` run in Terminal. A formula Canvas accepted but
  LaTeX does not is also possible; run `exam_key.py <exam> --tex` to keep the
  LaTeX source (it is saved in the settings folder) and look at the end of
  the error.
- Anything else: the error names the step and the assignment; `README.md`
  explains each script in more detail.
