#!/usr/bin/env python3
"""Build the ABET course folder from Canvas: run every step in order, then zip it.

    build_folder.py                          # every step, for the course whose settings are here
    build_folder.py --course ~/Teaching/IEE380/abet   # another course's settings folder
    build_folder.py --list                   # list the steps
    build_folder.py --from samples           # start at one step, e.g. after fixing it
    build_folder.py --only keys zip          # run only these steps
    build_folder.py --skip samples           # run every step but these

Each course has its own settings folder (course.json and term.json); the
run uses the one named by --course, or else the current folder, and says
which at the start. The run stops at the first step that fails, so a step
can be fixed and the run resumed with --from. Before zipping, it checks that
the parts added by hand are there (the syllabus, the resume, and README.txt
at the top of the folder); if any is missing, it lists them and does not make
the zip. Set ABET_ROOT to build somewhere other than the "root" in
course.json, for example for a test run.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

STEPS = [
    ('check', 'show the course and assignments the settings find', ['abet_canvas.py']),
    ('assignments', 'assignments as posted, with rubrics', ['export_assignments.py']),
    ('quizzes', 'quizzes with answers and feedback', ['export_quizzes.py']),
    ('keys', 'blank exams and solution keys', ['exam_key.py', '--all']),
    ('samples', 'High, Medium, and Low samples with feedback', ['make_samples.py']),
    ('exam-samples', 'exam samples', ['exam_samples.py']),
    ('zip', 'the zip to submit', ['make_zip.py']),
]
NAMES = [name for name, _, _ in STEPS]


def missing_by_hand(canvas):
    """The parts of the folder that are added by hand and are not there yet."""
    out = []
    for sub in ('Syllabus', 'Resume'):
        folder = os.path.join(canvas.PACKET, sub)
        if not os.path.isdir(folder) or not [f for f in os.listdir(folder) if not f.startswith('.')]:
            out.append(f'{sub}/ (empty)')
    if not os.path.isfile(os.path.join(canvas.PACKET, 'README.txt')):
        out.append('README.txt')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog='steps: ' + ', '.join(NAMES))
    ap.add_argument('--list', action='store_true', help='list the steps and stop')
    ap.add_argument('--from', dest='start', choices=NAMES, metavar='STEP', help='start at this step')
    ap.add_argument('--only', nargs='+', choices=NAMES, metavar='STEP', help='run only these steps')
    ap.add_argument('--skip', nargs='+', choices=NAMES, metavar='STEP', default=[], help='leave out these steps')
    ap.add_argument('--course', metavar='DIR', help='the course settings folder (default: the current folder)')
    args = ap.parse_args()

    if args.list:
        for name, what, cmd in STEPS:
            print(f'  {name:13} {what}  ({" ".join(cmd)})')
        return
    steps = STEPS[NAMES.index(args.start):] if args.start else STEPS
    if args.only:
        steps = [s for s in steps if s[0] in args.only]
    steps = [s for s in steps if s[0] not in args.skip]

    sys.argv[1:] = ['--course', args.course] if args.course else []
    sys.path.insert(0, HERE)
    import abet_canvas as canvas      # reads the settings folder (and stops if there is none)
    course = ['--course', canvas.SETTINGS]
    again = f'build_folder.py{" --course " + args.course if args.course else ""}'
    print(f'{canvas.LABEL}, {canvas.TERM or "(no term set)"}: settings in {canvas.SETTINGS}\n'
          f'Building {canvas.PACKET}')

    for name, what, cmd in steps:
        if name == 'zip':
            missing = missing_by_hand(canvas)
            if missing:
                print(f'\nNot zipping yet: add these to {canvas.PACKET} by hand (see README.md), then run '
                      f'{again} --only zip:', *[f'  {m}' for m in missing], sep='\n')
                return
        print(f'\n=== {name}: {what}', flush=True)
        r = subprocess.run([sys.executable, os.path.join(HERE, cmd[0]), *cmd[1:], *course])
        if r.returncode:
            raise SystemExit(f'\nStep "{name}" failed (exit {r.returncode}). Fix it and resume with: '
                             f'{again} --from {name}')


if __name__ == '__main__':
    main()
