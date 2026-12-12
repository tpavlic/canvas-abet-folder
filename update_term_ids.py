#!/usr/bin/env python3
"""Find this term's Canvas course and assignments by name and record their IDs in term.json.

The other scripts can find everything by name on every run, so this step is
optional. Recording the IDs gives a reviewable list of exactly what will be
used, and keeps later runs from depending on names staying unchanged during
the term. The search ignores any course ID or assignment IDs already in
term.json (they may be last term's) and uses only the name patterns in
course.json.

    update_term_ids.py                         # show what the current term resolves to
    update_term_ids.py --term "Spring 2027"    # the same for a new term
    update_term_ids.py --term "Spring 2027" --write          # save it to term.json
    update_term_ids.py --term "Spring 2027" --course-id 312345 --write
    update_term_ids.py --course ~/Teaching/IEE380/abet ...   # another course's settings folder

Like every script, it uses the settings folder named by --course, or else the
current folder, and --write saves term.json there.

Use --course-id when the course search cannot find the course by its label
and term. A pattern that matches nothing, or more than it should, stops the
run with a list of what it found; fix the pattern in course.json (or put the
numeric ID there) and run this again.
"""
import argparse
import datetime
import json
import os

import abet_canvas as canvas


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--term', help='term name, e.g. "Spring 2027" (default: the term in term.json)')
    ap.add_argument('--course-id', type=int, help='Canvas course ID, if the search by name cannot find it')
    ap.add_argument('--write', action='store_true', help='save the result to term.json (default: only show it)')
    ap.add_argument('--course', metavar='DIR', help='the course settings folder (default: the current folder)')
    args = ap.parse_args()

    term = args.term or canvas.TERM_CFG.get('term')
    if not term:
        raise SystemExit('No term yet: give one, for example --term "Fall 2026".')
    # Resolve afresh: ignore IDs already recorded in term.json.
    canvas.TERM = term
    # A course ID given here is the user's confirmation, so skip the term-name check on it.
    canvas.TERM_CFG = {'term': term, **({'course_id': args.course_id, 'ids_for_term': term} if args.course_id else {})}
    canvas.ASSIGN_CFG = dict(canvas.COURSE_CFG.get('assignments', {}))
    canvas._course_id = None
    canvas._assignments = None

    course = canvas.get(f'{canvas.HOST}/api/v1/courses/{canvas.course_id()}', 'include[]=term')
    names = {a['id']: a['name'] for a in canvas.assignments()}
    folders = canvas.export_folders()
    samples, exams = canvas.sample_items(), canvas.exams()

    print(f'Settings: {canvas.SETTINGS}')
    print(f'{term}: Canvas course {course["id"]} "{course["name"]}" [{(course.get("term") or {}).get("name")}]')
    for folder, ids in folders.items():
        print(f'Assessments/{folder}:', *[f'  {i}  {names.get(i)}' for i in ids], sep='\n')
    print('Samples:', *[f'  {label:38} {i}  {names.get(i)}  ({"group, " if g else ""}{rule})'
                        for label, i, g, rule in samples], sep='\n')
    print('Exams:', *[f'  {exam} stage {k + 1}: {i}  {names.get(i)}'
                      for exam, ids in exams.items() for k, i in enumerate(ids)], sep='\n')

    rules = {s['label']: s.get('rule') for s in canvas.COURSE_CFG['assignments'].get('samples', [])}
    out = {
        '_comment': (f'Recorded by update_term_ids.py on {datetime.date.today().isoformat()} from the name '
                     'patterns in course.json. The IDs below are used as is; the "canvas_name" fields and '
                     'the "..._names" lists are for reading only. The scripts stop if "term" is changed without '
                     'rerunning update_term_ids.py, since "ids_for_term" then no longer matches. To find '
                     'everything by name on every run instead, delete "ids_for_term", "course_id", and '
                     '"assignments".'),
        'term': term,
        'ids_for_term': term,
        'course_id': course['id'],
        'assignments': {
            'export': folders,
            'export_names': {folder: [names.get(i) for i in ids] for folder, ids in folders.items()},
            'samples': [{'label': label, 'id': i, 'canvas_name': names.get(i),
                         **({'rule': rules[label]} if rules.get(label) else {})}
                        for label, i, g, rule in samples],
            'exams': exams,
            'exams_names': {exam: [names.get(i) for i in ids] for exam, ids in exams.items()},
        },
    }
    path = os.path.join(canvas.SETTINGS, 'term.json')
    if args.write:
        with open(path, 'w') as f:
            f.write(json.dumps(out, indent=2, ensure_ascii=False) + '\n')
        print(f'\nwrote {path}')
    else:
        print('\nDry run: nothing written. Add --write to save these IDs to term.json.')


if __name__ == '__main__':
    main()
