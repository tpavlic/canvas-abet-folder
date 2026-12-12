#!/usr/bin/env python3
"""Read-only Canvas API helpers and settings for the ABET course-folder scripts.

Each course has its own settings folder holding two files: course.json (the
course, instructor, Canvas site, and exam format, which stay the same from
term to term, including the assignments to use, named by pattern) and
term.json (the term, and optionally the Canvas course ID or other settings to
override for that term). Every script uses the settings folder named by
--course DIR, or else the current folder; switching courses means running
from (or naming) another folder. examples/IEE475 is a complete example.

The course and the assignments are found by name when a script first needs
them; anything given as a numeric ID is used as is. A name that matches
nothing, or more than it should, stops the run with a list of what it found.
Run this file directly to see what the settings resolve to.

The Canvas API token is read from the CANVAS_API_TOKEN environment variable
or, failing that, from the token_file named in course.json.
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

TOOL = os.path.dirname(os.path.abspath(__file__))     # where the scripts are


def _settings_folder():
    """The folder named by --course (taken out of sys.argv), or else the current folder."""
    folder = None
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg == '--course' and i + 1 < len(sys.argv):
            folder = sys.argv[i + 1]
            del sys.argv[i:i + 2]
            break
        if arg.startswith('--course='):
            folder = arg.split('=', 1)[1]
            del sys.argv[i]
            break
    folder = os.path.abspath(os.path.expanduser(folder or os.getcwd()))
    if os.path.isfile(folder):        # a course.json named directly
        folder = os.path.dirname(folder)
    if not os.path.isfile(os.path.join(folder, 'course.json')):
        raise SystemExit(
            f'No course settings in {folder} (there is no course.json).\n'
            'Run the scripts from a course\'s settings folder, or name one with --course DIR. To make one '
            f'for a new course, copy the example and edit it:\n  cp -R {os.path.join(TOOL, "examples", "IEE475")} '
            '<new folder>')
    return folder


SETTINGS = _settings_folder()                          # this course's settings folder
COURSE_CFG = json.load(open(os.path.join(SETTINGS, 'course.json')))
_term_file = os.path.join(SETTINGS, 'term.json')
TERM_CFG = json.load(open(_term_file)) if os.path.isfile(_term_file) else {}

HOST = COURSE_CFG['canvas'].rstrip('/')
LABEL = COURSE_CFG['course_label']             # e.g. "IEE 475"
TITLE = COURSE_CFG['course_title']
INSTRUCTOR = COURSE_CFG['instructor']
TERM = TERM_CFG.get('term') or ''              # e.g. "Fall 2026"
TERMTAG = TERM.replace(' ', '')                # e.g. "Fall2026"
YEAR = (re.findall(r'\d{4}', TERM) or [''])[0]

# ABET_ROOT overrides root, e.g. for a test run; a relative root is relative to the settings folder.
ROOT = os.path.join(SETTINGS, os.path.expanduser(os.environ.get('ABET_ROOT') or COURSE_CFG['root']))
FOLDER = COURSE_CFG['folder'].format(termtag=TERMTAG)
PACKET = os.path.join(ROOT, FOLDER)            # the course folder that gets zipped
WORK = os.path.join(ROOT, 'work', FOLDER)      # caches with student data (New Quizzes reports, picks)

TOKEN = (os.environ.get('CANVAS_API_TOKEN')
         or open(os.path.expanduser(COURSE_CFG.get('token_file', '~/.config/canvas/token'))).read().strip())
HDR = {'Authorization': 'Bearer ' + TOKEN}


def header(kind=''):
    """The course line at the top of every generated page, e.g. "IEE 475, Fall 2026"."""
    return f'{html.escape(LABEL)}, {html.escape(TERM)}' + (f' &middot; {kind}' if kind else '')


def _open(req, timeout):
    """urlopen with three tries, for the occasional dropped connection."""
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code < 500 or attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def get(url, params=''):
    """GET a Canvas API URL (relative to the course or absolute), following pagination."""
    if not url.startswith('http'):
        url = f'{HOST}/api/v1/courses/{course_id()}' + url
    if params:
        url += ('&' if '?' in url else '?') + params
    out = None
    while url:
        r = _open(urllib.request.Request(url, headers=HDR), 60)
        d = json.load(r)
        if isinstance(d, list):
            out = (out or []) + d
        else:
            return d
        url = None
        for p in r.headers.get('Link', '').split(','):
            if 'rel="next"' in p:
                url = p[p.find('<') + 1:p.find('>')]
    return out


def download(url, path, auth=True):
    """Download a file (Canvas file URLs are pre-signed, but auth does no harm)."""
    req = urllib.request.Request(url, headers=HDR if auth else {})
    with _open(req, 300) as r, open(path, 'wb') as f:
        f.write(r.read())
    return path


def quiz_api():
    """Base URL of the course in the New Quizzes API."""
    return f'{HOST}/api/quiz/v1/courses/{course_id()}'


def quiz_items(quiz_id):
    """All items of a New Quiz, sorted by position."""
    return sorted(get(f'{quiz_api()}/quizzes/{quiz_id}/items', 'per_page=100'), key=lambda it: it['position'])


def get_pages(url, key, params=''):
    """GET a paginated Canvas endpoint that wraps its list in an object, e.g. {"quiz_submissions": [...]}."""
    out, page = [], 1
    while True:
        d = get(url, f'{params}&page={page}&per_page=100'.lstrip('&'))
        batch = d.get(key) or []
        out += batch
        if len(batch) < 100:
            return out
        page += 1


_classic = {}


def classic_quiz(quiz_id):
    """A classic quiz's questions, in quiz order, and its question groups (fetched once per run).

    Returns (questions, groups, missing): groups maps each group ID to its settings
    (name, pick_count, question_points, assessment_question_bank_id), and missing is
    the number of points still unaccounted for. A group linked to a question bank
    has no questions in the quiz's own list, and the API cannot list a bank, so its
    questions are gathered from the questions each student's attempt showed; the
    bank may hold others that no student drew."""
    if quiz_id in _classic:
        qs, groups, missing = _classic[quiz_id]
        return list(qs), groups, missing
    quiz = get(f'/quizzes/{quiz_id}')
    listed = sorted(get(f'/quizzes/{quiz_id}/questions', 'per_page=100'), key=lambda q: q['position'] or 0)
    # A group's alternates are numbered within the group (1, 2, ...), so the sort scatters
    # them; keep each group's questions together, where its first one falls.
    qs, gids = [], []
    for q in listed:
        g = q.get('quiz_group_id')
        if not g:
            qs.append(q)
        elif g not in gids:
            gids.append(g)
            qs += [x for x in listed if x.get('quiz_group_id') == g]
    groups = {g: get(f'/quizzes/{quiz_id}/groups/{g}') for g in gids}

    def accounted():
        return (sum(q.get('points_possible') or 0 for q in qs if not q.get('quiz_group_id'))
                + sum((g.get('pick_count') or 0) * (g.get('question_points') or 0) for g in groups.values()))

    possible = quiz.get('points_possible') or 0
    if possible > accounted() + 1e-9:
        known, drawn, after = {q['id'] for q in qs}, {}, {}
        for sub in get_pages(f'/quizzes/{quiz_id}/submissions', 'quiz_submissions'):
            if sub.get('workflow_state') not in ('complete', 'pending_review'):
                continue
            shown = get(f'/quizzes/{quiz_id}/questions', f'quiz_submission_id={sub["id"]}'
                        f'&quiz_submission_attempt={sub["attempt"]}&per_page=100')
            for q in shown:
                if q['id'] not in known and q.get('quiz_group_id'):
                    drawn.setdefault(q['quiz_group_id'], {})[q['id']] = q
            # Canvas lists bank questions last, but their positions say where they belong:
            # after the quiz's own question shown just before them.
            for g in drawn:
                if g not in after:
                    first = min(q.get('position') or 0 for q in shown if q.get('quiz_group_id') == g) \
                        if any(q.get('quiz_group_id') == g for q in shown) else None
                    if first is not None:
                        before = [q for q in shown if q['id'] in known and (q.get('position') or 0) < first]
                        after[g] = max(before, key=lambda q: q.get('position') or 0)['id'] if before else None
        for g, found in drawn.items():
            groups.setdefault(g, get(f'/quizzes/{quiz_id}/groups/{g}'))['drawn_from_bank'] = True
            # Bank questions come in no set order; sort by name, then ID.
            members = sorted(found.values(), key=lambda q: (_natural(q.get('question_name')), q['id']))
            prev = after.get(g)
            if prev is None:
                at = 0 if g in after else len(qs)
            else:
                # after the whole group (or the question) that the anchor question belongs to
                anchor = next(q for q in qs if q['id'] == prev)
                ag = anchor.get('quiz_group_id')
                at = max(k for k, q in enumerate(qs) if (ag and q.get('quiz_group_id') == ag) or q['id'] == prev) + 1
            qs[at:at] = members
    _classic[quiz_id] = (qs, groups, max(possible - accounted(), 0))
    return list(qs), groups, _classic[quiz_id][2]


def group_drawn(group, n):
    """How a question group's n listed questions reach students, and their points, e.g.
    "1 of the following 4 questions, drawn at random, worth 2 points"."""
    pick, pts = group.get('pick_count') or 0, group.get('question_points') or 0
    given = n if pick >= n and not group.get('drawn_from_bank') else pick
    worth = f'worth {pts:g} point{"" if pts == 1 else "s"}' + (' each' if given > 1 else '')
    if group.get('drawn_from_bank'):
        return (f'{pick} question{"" if pick == 1 else "s"} drawn at random from a question bank (the {n} below are '
                f'those that students were given; the bank may hold others), {worth}')
    if pick >= n:
        return ('the following question' if n == 1 else f'all {n} of the following questions') + f', {worth}'
    return f'{pick} of the following {n} questions, drawn at random, {worth}'


def _natural(text):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', text or '')]


# ----------------------------------------------------------------------------- finding the course
def _norm(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


_course_id = None
UPDATE_HINT = f'update_term_ids.py --term "{TERM}" --write'


def course_id():
    """The Canvas course ID: term.json's course_id if given, otherwise found by name.

    The search looks through the courses you teach for one whose name or course
    code contains the course label (spaces ignored, so "IEE 475" also matches
    "IEE475") and whose Canvas term, name, or code contains every word of the
    term (for example both "Fall" and "2026"). It must find exactly one."""
    global _course_id
    if _course_id is None:
        if not TERM:
            raise SystemExit(f'No term is set: {_term_file} is missing or has no "term". Set it with, for example:'
                             '\n  update_term_ids.py --term "Fall 2026" --write')
        recorded = TERM_CFG.get('ids_for_term')
        if recorded is not None and _norm(recorded) != _norm(TERM):
            raise SystemExit(f'term.json is for "{TERM}", but its course and assignment IDs were recorded for '
                             f'"{recorded}". Find this term\'s IDs with:\n  {UPDATE_HINT}')
        if TERM_CFG.get('course_id'):
            _course_id = int(TERM_CFG['course_id'])
            if recorded is None:
                # A course ID typed in by hand: check that it looks like this term's course.
                c = get(f'{HOST}/api/v1/courses/{_course_id}', 'include[]=term')
                text = _norm(' '.join([c.get('name') or '', c.get('course_code') or '',
                                       (c.get('term') or {}).get('name') or '']))
                if not all(_norm(w) in text for w in TERM.split()):
                    raise SystemExit(
                        f'term.json is for "{TERM}", but its course_id {_course_id} is "{c.get("name")}" '
                        f'[{(c.get("term") or {}).get("name")}], which does not look like that term. If it is '
                        f'the right course anyway, confirm it with:\n  update_term_ids.py --term "{TERM}" '
                        f'--course-id {_course_id} --write\nOtherwise find this term\'s IDs with:\n  {UPDATE_HINT}')
        else:
            courses = get(f'{HOST}/api/v1/courses', 'enrollment_type=teacher&include[]=term&per_page=100'
                          '&state[]=available&state[]=completed&state[]=unpublished')
            label, words = _norm(LABEL), [_norm(w) for w in TERM.split()]
            found = []
            for c in courses:
                text = _norm(' '.join([c.get('name') or '', c.get('course_code') or '',
                                       (c.get('term') or {}).get('name') or '']))
                if label in _norm((c.get('name') or '') + (c.get('course_code') or '')) and all(w in text for w in words):
                    found.append(c)
            if len(found) != 1:
                listing = '\n'.join(f'  {c["id"]}  {c.get("name")}  [{(c.get("term") or {}).get("name")}]'
                                     for c in (found or [c for c in courses if label in _norm(c.get('name'))]))
                raise SystemExit(f'Found {len(found)} courses for "{LABEL}" in "{TERM}". Set "course_id" in '
                                 f'term.json to the right one (or pass --course-id to update_term_ids.py).'
                                 f'\n{listing}')
            _course_id = found[0]['id']
    return _course_id


# ----------------------------------------------------------------------------- finding assignments
ASSIGN_CFG = {**COURSE_CFG.get('assignments', {}), **TERM_CFG.get('assignments', {})}
_assignments = None


def assignments():
    """Every assignment in the course (fetched once)."""
    global _assignments
    if _assignments is None:
        _assignments = get('/assignments', 'per_page=100')
    return _assignments


def is_new_quiz(a):
    return bool(a.get('is_quiz_lti_assignment'))


def is_classic_quiz(a):
    return 'online_quiz' in (a.get('submission_types') or []) and bool(a.get('quiz_id'))


def _matches(pattern, quiz=False):
    rx = re.compile(pattern, re.I)
    return [a for a in assignments() if a.get('published') and rx.search(a['name'])
            and (not quiz or is_new_quiz(a) or is_classic_quiz(a))]


def assignment(aid):
    """One assignment of the course, by ID."""
    return next((a for a in assignments() if a['id'] == aid), None) or get(f'/assignments/{aid}')


def classic_quiz_id(aid):
    """The classic quiz ID behind an assignment, or None if it is a New Quiz (or no quiz)."""
    a = assignment(aid)
    return a.get('quiz_id') if is_classic_quiz(a) else None


def find_one(spec, what, quiz=False):
    """One assignment ID from a numeric ID (used as is) or a name pattern (exactly one match)."""
    if isinstance(spec, int):
        if spec not in {a['id'] for a in assignments()}:
            raise SystemExit(f'{what}: assignment ID {spec} is not in this term\'s course ({course_id()}, '
                             f'"{TERM}"); it may be from another term. Find this term\'s IDs with:\n  '
                             f'update_term_ids.py --term "{TERM}" --write\nor give a name pattern in '
                             'course.json instead of the ID.')
        return spec
    found = _matches(spec, quiz)
    if len(found) != 1:
        kind = 'published quiz' if quiz else 'published assignment'
        listing = '\n'.join(f'  {a["id"]}  {a["name"]}' for a in found) or '  (none)'
        raise SystemExit(f'{what}: the pattern {spec!r} matches {len(found)} {kind}s; it must match exactly one. '
                         f'Fix the pattern in course.json or give the numeric ID.\n{listing}')
    return found[0]['id']


def find_many(spec, what):
    """Assignment IDs from a list of IDs, or every published, graded assignment matching a pattern."""
    if isinstance(spec, list):
        return [find_one(x, what) for x in spec]
    found = [a for a in _matches(spec) if (a.get('points_possible') or 0) > 0]
    if not found:
        raise SystemExit(f'{what}: the pattern {spec!r} matches no published, graded assignment. '
                         'Fix the pattern in course.json or give a list of numeric IDs.')
    return [a['id'] for a in sorted(found, key=lambda a: (a.get('position') or 0, a['id']))]


def export_folders():
    """{folder under Assessments/: [assignment IDs]}, from "export" in the settings: each folder's
    pattern takes every published, graded assignment that matches (or give a list of IDs)."""
    return {folder: find_many(spec, f'export to "{folder}"') for folder, spec in ASSIGN_CFG.get('export', {}).items()
            if not folder.startswith('_')}


def sample_items():
    """(label, assignment ID, group assignment?, rule) for each item to sample."""
    out = []
    for item in ASSIGN_CFG.get('samples', []):
        aid = find_one(item.get('id') or item['name'], f'sample "{item["label"]}"')
        a = assignment(aid)
        out.append((item['label'], aid, bool(a.get('group_category_id')), item.get('rule', 'percentile')))
    return out


def exams():
    """{exam: [assignment ID of each stage]}; each stage is a New Quiz or a classic quiz."""
    return {exam: [find_one(s, f'{exam} exam, stage {k + 1}', quiz=True) for k, s in enumerate(stages)]
            for exam, stages in ASSIGN_CFG.get('exams', {}).items()}


def strip_tags(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()


if __name__ == '__main__':
    c = get(f'{HOST}/api/v1/courses/{course_id()}', 'include[]=term')
    print(f'{LABEL} {TITLE}, {TERM}: Canvas course {c["id"]} "{c["name"]}"\nSettings: {SETTINGS}\n'
          f'Folder: {PACKET}\n')
    names = {a['id']: a['name'] for a in assignments()}
    for folder, ids in export_folders().items():
        print(f'Assessments/{folder}:')
        for i in ids:
            print(f'  {i}  {names.get(i)}')
    print('Samples:')
    for label, i, group, rule in sample_items():
        print(f'  {label:38} {i}  {names.get(i)}  ({"group, " if group else ""}{rule})')
    print('Exams:')
    for exam, ids in exams().items():
        for k, i in enumerate(ids):
            print(f'  {exam} stage {k + 1}: {i}  {names.get(i)}')
