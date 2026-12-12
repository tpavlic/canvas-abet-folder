#!/usr/bin/env python3
"""Build High, Medium, and Low exam samples from Canvas quiz data (New Quizzes or classic quizzes).

The API has no way to get one student's quiz attempt as a PDF (a New Quiz's
Moderate page, or a classic quiz's submission view, prints one by hand), so
each sample is rendered from Canvas data:

  - New Quizzes: the quiz's "student analysis" report (the student's response
    and earned points for every question) and the quiz items (question text,
    answer key, and points);
  - classic quizzes: the student's graded attempt (every response, whether it
    was correct, and its points) and the questions that attempt showed,
    including those drawn from question groups and banks.

Each exam in course.json names one quiz per stage (one for an ordinary exam;
two for a two-stage exam such as IEE 475's), and the stages may be either kind
of quiz. Students are picked by their first-stage score (see pick()), and a
multi-stage sample shows the same student's attempt on every stage, after a
table of points by question on each stage. The exam description, stage names,
and administrative questions to leave out are in "exam_format" in course.json.
"""
import csv
import html
import json
import os
import re
import time
import urllib.request

import abet_canvas as canvas
import html2pdf

OUT = os.path.join(canvas.PACKET, 'Student Sample Work')
FMT = canvas.COURSE_CFG.get('exam_format', {})
SKIP_TITLES = tuple(FMT.get('admin_titles', ()))


def stage_names(n):
    names = FMT.get('stages') or []
    if n == 1:
        return ['Exam']
    return [names[k] if k < len(names) else f'Stage {k + 1}' for k in range(n)]


def report(quiz):
    path = os.path.join(canvas.WORK, 'reports', f'{quiz}.csv')
    if not os.path.exists(path):
        u = f'{canvas.quiz_api()}/quizzes/{quiz}/reports'
        body = json.dumps({'quiz_report': {'report_type': 'student_analysis', 'format': 'csv'}}).encode()
        req = urllib.request.Request(u, data=body, method='POST', headers={**canvas.HDR, 'Content-Type': 'application/json'})
        prog = json.load(urllib.request.urlopen(req, timeout=60))['progress']['url']
        for _ in range(100):
            p = canvas.get(prog)
            if p['workflow_state'] in ('completed', 'failed'):
                break
            time.sleep(3)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        canvas.download(p['results']['url'], path, auth=False)
    rows = list(csv.reader(open(path, encoding='utf-8-sig')))
    head, data = rows[0], rows[1:]
    out = {}
    for r in data:
        if not r or not r[1]:
            continue
        resp = {}
        i = 7
        while i + 4 < len(head) + 1 and i + 4 <= len(r):
            if head[i] != 'ItemID':
                i += 1
                continue
            resp[r[i]] = {'type': r[i + 1], 'response': r[i + 2], 'earned': r[i + 3], 'status': r[i + 4]}
            i += 5
        out[r[1]] = {'submitted': r[4], 'attempt': r[6], 'items': resp}
    return out


def entry(it):
    e = it['entry']
    return e.get('entry', e) if it.get('entry_type') == 'BankEntry' else e


def strip(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', x or ''))).strip()


def split(resp):
    return next(csv.reader([resp])) if resp else []


def render_item(it, r):
    e = entry(it)
    t = e.get('interaction_type_slug')
    pts = it.get('points_possible') or 0
    earned = r.get('earned', '') if r else ''
    resp = r.get('response', '') if r else ''
    head = (f'<h3>{html.escape(e.get("title") or "")} <span class="small">(earned <b>{earned or "0"}</b> of '
            f'{pts:g})</span></h3>')
    body = e.get('item_body') or ''
    sd = (e.get('scoring_data') or {}).get('value')
    idata = e.get('interaction_data') or {}
    extra = ''
    if t in ('choice', 'multi-answer'):
        chosen = {strip(x) for x in (split(resp) if t == 'multi-answer' else [resp])}
        correct = set(sd if isinstance(sd, list) else [sd])
        rows = []
        for c in sorted(idata.get('choices', []), key=lambda c: c.get('position', 0)):
            picked = strip(c['item_body']) in chosen
            ok = c['id'] in correct
            mark = ('&#9745;' if picked else '&#9744;') if t == 'multi-answer' else ('&#9673;' if picked else '&#9675;')
            rows.append(f'<div class="ans{" correct" if ok else ""}">{mark} {strip(c["item_body"])}'
                        f'{" <i>(student&rsquo;s choice)</i>" if picked else ""}{" <b>(correct)</b>" if ok else ""}</div>')
        extra = ''.join(rows)
    elif t == 'true-false':
        extra = (f'<div class="ans">Student answer: <b>{html.escape(resp)}</b></div>'
                 f'<div class="ans correct">Correct answer: {sd}</div>')
    elif t == 'matching':
        given = dict(x.split('=>', 1) for x in split(resp) if '=>' in x)
        given = {strip(k): v for k, v in given.items()}
        rows = []
        for q in idata.get('questions', []):
            k = strip(q['item_body'])
            ans = given.get(k, '(no answer)')
            cor = sd.get(q['id'])
            rows.append(f'<tr><td>{html.escape(k)}</td><td>{html.escape(ans)}</td><td class="correct">{html.escape(cor)}</td>'
                        f'<td>{"&#10003;" if ans == cor else "&#10007;"}</td></tr>')
        extra = ('<table><thead><tr><th>Prompt</th><th>Student answer</th><th>Correct answer</th><th></th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table>')
    elif t == 'rich-fill-blank':
        vals = split(resp)
        blanks = {b['id']: b for b in (sd or [])}
        order = [b['id'] for b in idata.get('blanks', [])]
        rows = []
        for k, bid in enumerate(order):
            b = blanks.get(bid, {})
            cor = (b.get('scoring_data') or {}).get('blank_text') or (b.get('scoring_data') or {}).get('value')
            ans = vals[k] if k < len(vals) else '(no answer)'
            body = body.replace(f'<span id="blank_{bid}"></span>', f'<b>[Blank {k + 1}]</b>')
            rows.append(f'<tr><td>{k + 1}</td><td>{html.escape(ans)}</td><td class="correct">{html.escape(str(cor))}</td>'
                        f'<td>{"&#10003;" if strip(ans) == strip(str(cor)) else "&#10007;"}</td></tr>')
        extra = ('<table><thead><tr><th>Blank</th><th>Student answer</th><th>Correct answer</th><th></th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table>')
    elif t == 'numeric':
        v = sd[0] if isinstance(sd, list) and sd else {}
        cor = f'{v.get("value")} &plusmn; {v.get("margin")}' if v.get('type') == 'marginOfError' else html.escape(json.dumps(v))
        extra = (f'<div class="ans">Student answer: <b>{html.escape(resp) or "(no answer)"}</b></div>'
                 f'<div class="ans correct">Accepted answer: {cor}</div>')
    else:
        extra = f'<div class="ans">Student response: {html.escape(resp)}</div>'
    if r and r.get('status') == 'Not Attempted':
        extra = ('<div class="fb">The Canvas response report records no response for this question, so the '
                 'student&rsquo;s answer cannot be shown; the points above are as recorded in Canvas.</div>'
                 + re.sub(r'<td>\(no answer\)</td>', '<td>&ndash;</td>', extra)
                 .replace('<b>(no answer)</b>', '<b>&ndash;</b>').replace('&#10007;', ''))
    return f'<div class="q">{head}{body}{extra}</div>'


def render_classic(q, d, possible):
    """One classic quiz question with the student's response (d, from the attempt's submission data)."""
    t = q['question_type']
    d = d or {}
    A = q.get('answers') or []
    earned = d.get('points')
    head = (f'<h3>{html.escape(q.get("question_name") or "")} <span class="small">(earned <b>'
            f'{float(earned or 0):g}</b> of {possible:g})</span></h3>')
    body = q.get('question_text') or ''

    def text(a):
        return a.get('html') or html.escape(a.get('text') or '')

    extra = ''
    if t in ('multiple_choice_question', 'true_false_question', 'multiple_answers_question'):
        multi = t == 'multiple_answers_question'
        rows = []
        for a in A:
            picked = (str(d.get(f'answer_{a["id"]}')) == '1') if multi else (str(d.get('answer_id')) == str(a['id']))
            ok = (a.get('weight') or 0) > 0
            mark = ('&#9745;' if picked else '&#9744;') if multi else ('&#9673;' if picked else '&#9675;')
            rows.append(f'<div class="ans{" correct" if ok else ""}">{mark} {strip(text(a))}'
                        f'{" <i>(student&rsquo;s choice)</i>" if picked else ""}{" <b>(correct)</b>" if ok else ""}</div>')
        extra = ''.join(rows)
    elif t == 'matching_question':
        matches = {str(m.get('match_id')): m.get('text') for m in q.get('matches') or []}
        rows = []
        for a in A:
            ans = matches.get(str(d.get(f'answer_{a["id"]}')), '(no answer)')
            cor = a.get('right') or matches.get(str(a.get('match_id')), '')
            rows.append(f'<tr><td>{html.escape(a.get("left") or "")}</td><td>{html.escape(ans)}</td>'
                        f'<td class="correct">{html.escape(cor)}</td><td>{"&#10003;" if ans == cor else "&#10007;"}</td></tr>')
        extra = ('<table><thead><tr><th>Prompt</th><th>Student answer</th><th>Correct answer</th><th></th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table>')
    elif t in ('fill_in_multiple_blanks_question', 'multiple_dropdowns_question'):
        names = list(dict.fromkeys(a.get('blank_id') for a in A))
        # In an attempt's copy of the question, each [blank] is already an input field or a menu.
        count = iter(range(1, len(names) + 1))
        body = re.sub(r'<select\b.*?</select>|<input\b[^>]*>', lambda m: f'<b>[Blank {next(count, "?")}]</b>',
                      body, flags=re.S)
        by_id = {str(a['id']): a.get('text') or '' for a in A}
        rows = []
        for k, name in enumerate(names):
            mine = [a for a in A if a.get('blank_id') == name]
            if t == 'multiple_dropdowns_question':
                ans = by_id.get(str(d.get(f'answer_id_for_{name}')), '(no answer)')
                right = [a.get('text') or '' for a in mine if (a.get('weight') or 0) > 0]
            else:
                ans = d.get(f'answer_for_{name}') or '(no answer)'
                right = [a.get('text') or '' for a in mine]
            ok = strip(ans).lower() in {strip(r).lower() for r in right}
            body = body.replace(f'[{name}]', f'<b>[Blank {k + 1}]</b>')
            rows.append(f'<tr><td>{k + 1}</td><td>{html.escape(ans)}</td>'
                        f'<td class="correct">{html.escape(" or ".join(right))}</td><td>{"&#10003;" if ok else "&#10007;"}</td></tr>')
        extra = ('<table><thead><tr><th>Blank</th><th>Student answer</th><th>Correct answer</th><th></th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table>')
    elif t in ('numerical_question', 'short_answer_question', 'calculated_question'):
        if t == 'short_answer_question':
            cor = ', '.join(html.escape(a.get('text') or '') for a in A)
        elif t == 'calculated_question':
            cor = ', '.join(f'{a.get("answer"):g}' for a in A if a.get('answer') is not None)
            tol = q.get('answer_tolerance')
            cor += f' &plusmn; {html.escape(str(tol))}' if tol not in (None, '') else ''
        else:
            parts = []
            for a in A:
                nt = a.get('numerical_answer_type')
                if nt == 'range_answer':
                    parts.append(f'between {a.get("start"):g} and {a.get("end"):g}')
                elif nt == 'precision_answer':
                    parts.append(f'{a.get("approximate"):g} (precision {a.get("precision")})')
                else:
                    parts.append(f'{a.get("exact"):g} &plusmn; {a.get("margin") or 0:g}')
            cor = '; or '.join(parts)
        extra = (f'<div class="ans">Student answer: <b>{html.escape(str(d.get("text") or "")) or "(no answer)"}</b></div>'
                 f'<div class="ans correct">Accepted answer: {cor}</div>')
    elif t in ('essay_question', 'file_upload_question'):
        extra = f'<div class="ans">Student response:</div><div class="fb">{d.get("text") or "(no answer)"}</div>'
    else:
        extra = f'<div class="ans">Student response: {html.escape(str(d.get("text") or ""))}</div>'
    if not d:
        extra = ('<div class="fb">Canvas records no response for this question; the points above are as '
                 'recorded in Canvas.</div>' + extra)
    return f'<div class="q">{head}{body}{extra}</div>'


def norm_title(t):
    return re.sub(r'\s*\(Stage [12]\)', '', t or '').strip()


def admin(title):
    return any(x in (title or '') for x in SKIP_TITLES)


class NewQuizStage:
    """One exam stage given as a New Quiz: its items and its student analysis report."""
    SOURCE = 'the quiz &ldquo;student analysis&rdquo; report (the student&rsquo;s responses and points)'

    def __init__(self, aid):
        self.aid = aid
        self.items = canvas.quiz_items(aid)
        self.rep = report(aid)
        self.possible = canvas.get(f'/assignments/{aid}')['points_possible']
        self.scores = {s['user_id']: s['score'] for s in canvas.get(f'/assignments/{aid}/submissions', 'per_page=100')
                       if (s.get('score') or 0) > 0}

    def questions(self, uid):
        """The graded questions in exam order, each with the student's response (or None)."""
        resp = (self.rep.get(str(uid)) or {}).get('items', {})
        return [{'id': str(entry(it).get('id')), 'title': entry(it).get('title') or '',
                 'possible': it.get('points_possible') or 0, 'response': resp.get(str(entry(it).get('id'))),
                 'item': it} for it in self.items if entry(it).get('interaction_type_slug')]

    def attempt(self, uid):
        r = self.rep.get(str(uid))
        return (r['submitted'], r['attempt']) if r else None

    def itemized_total(self, uid):
        """Sum of the points the response report gives a student, or None if absent."""
        if str(uid) not in self.rep:
            return None
        return sum(float((q['response'] or {}).get('earned') or 0) for q in self.questions(uid))

    @staticmethod
    def points(q):
        r = q['response']
        if r is None:
            return '&ndash;'
        if r.get('status') == 'Not Attempted' and not r.get('earned'):
            return '0 <span class="small">(no response recorded)</span>'
        return f'{float(r.get("earned") or 0):g}'

    @staticmethod
    def render(q):
        return render_item(q['item'], q['response'])


class ClassicStage:
    """One exam stage given as a classic quiz: each student's graded attempt and the questions it showed."""
    SOURCE = 'the student&rsquo;s graded quiz attempt (responses and points)'

    def __init__(self, aid, quiz):
        self.aid, self.quiz = aid, quiz
        self.possible = canvas.get(f'/assignments/{aid}')['points_possible']
        self.qsub = {s['user_id']: s for s in canvas.get_pages(f'/quizzes/{quiz}/submissions', 'quiz_submissions')}
        self.scores, self.kept, self._shown = {}, {}, {}
        for s in canvas.get(f'/assignments/{aid}/submissions', 'include[]=submission_history&per_page=100'):
            if (s.get('score') or 0) <= 0:
                continue
            self.scores[s['user_id']] = s['score']
            # The attempt that counts is the one whose score is the recorded score (Canvas may keep
            # the highest, latest, or average); the latest graded attempt if none matches.
            hist = [h for h in s.get('submission_history') or [] if h.get('submission_data')]
            same = [h for h in hist if h.get('score') is not None and abs(h['score'] - s['score']) < 1e-9]
            if same or hist:
                self.kept[s['user_id']] = (same or hist)[-1]

    def shown(self, uid):
        if uid not in self._shown:
            sub, kept = self.qsub.get(uid), self.kept.get(uid)
            qs = []
            if sub and kept:
                qs = canvas.get(f'/quizzes/{self.quiz}/questions', f'quiz_submission_id={sub["id"]}'
                                f'&quiz_submission_attempt={kept.get("attempt") or sub["attempt"]}&per_page=100')
            self._shown[uid] = qs
        return self._shown[uid]

    def questions(self, uid):
        data = {d.get('question_id'): d for d in (self.kept.get(uid) or {}).get('submission_data') or []}
        return [{'id': str(q['id']), 'title': q.get('question_name') or '', 'possible': q.get('points_possible') or 0,
                 'response': data.get(q['id']), 'question': q}
                for q in self.shown(uid) if q.get('question_type') != 'text_only_question']

    def attempt(self, uid):
        h = self.kept.get(uid)
        return ((h.get('submitted_at') or '').replace('T', ' ').replace('Z', ' UTC'), str(h.get('attempt'))) if h else None

    def itemized_total(self, uid):
        h = self.kept.get(uid)
        return sum(float(d.get('points') or 0) for d in h['submission_data']) if h else None

    @staticmethod
    def points(q):
        return '&ndash;' if q['response'] is None else f'{float(q["response"].get("points") or 0):g}'

    @staticmethod
    def render(q):
        return render_classic(q['question'], q['response'], q['possible'])


def stage_for(aid):
    quiz = canvas.classic_quiz_id(aid)
    return ClassicStage(aid, quiz) if quiz else NewQuizStage(aid)


def summary(stages, uid):
    """A first-page table of points per question on each stage."""
    lookups = []
    for st in stages:
        qs = st['data'].questions(uid)
        lookups.append(({q['id']: q for q in qs}, {norm_title(q['title']): q for q in qs}))
    rows = []
    for q in stages[0]['data'].questions(uid):
        if admin(q['title']):
            continue
        cells = []
        for st, (by_id, by_title) in zip(stages, lookups):
            other = by_id.get(q['id']) or by_title.get(norm_title(q['title']))
            cells.append(st['data'].points(other) if other else '&ndash;')
        rows.append(f'<tr><td>{html.escape(q["title"])}</td><td>{q["possible"]:g}</td>'
                    + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>')
    rows.append(f'<tr><th>Exam score (including administrative items)</th><th>{stages[0]["possible"]:g}</th>'
                + ''.join(f'<th>{st["score"]:g}</th>' for st in stages) + '</tr>')
    return ('<h2>Points by question</h2><table><thead><tr><th>Question</th><th>Points possible</th>'
            + ''.join(f'<th>{html.escape(st["name"])}</th>' for st in stages) + '</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            '<p class="small">Each stage is shown in full on the pages that follow.</p>')


def section(title, data, uid, score, possible):
    att = data.attempt(uid)
    if not att:
        return f'<h2>{title}</h2><p>No attempt found in Canvas.</p>'
    parts = [f'<h2>{title}: {score:g} / {possible:g}</h2>',
             f'<div class="meta">Submitted {html.escape(att[0])}, attempt {html.escape(att[1])}</div>']
    parts += [data.render(q) for q in data.questions(uid) if not admin(q['title'])]
    return ''.join(parts)


def pick(data):
    """High, Medium, and Low students by first-stage score.

    Candidates have a nonzero score on every stage, and the question-by-question
    points add up to their Canvas score on every stage (the Fall 2026 final's
    Stage 1 New Quizzes report left out some responses, so not every attempt is
    complete). High and Low sit at about the 90th and 10th percentiles; Medium
    is nearest the midpoint of their scores, strictly between them."""
    scores = [d.scores for d in data]
    ok = []
    for u, sc in scores[0].items():
        good = True
        for S, d in zip(scores, data):
            t = d.itemized_total(u) if u in S else None
            if t is None or abs(t - S[u]) > 1e-9:
                good = False
                break
        if good:
            ok.append((sc, u))
    ok.sort()
    n = len(ok)
    if n < 3:
        raise SystemExit(f'only {n} students have complete attempts on every stage; at least 3 are needed')
    hi, i = ok[round(0.9 * (n - 1))], round(0.1 * (n - 1))
    while i > 0 and not any(ok[i][0] < x[0] < hi[0] for x in ok):
        i -= 1
    lo = ok[i]
    between = [x for x in ok if lo[0] < x[0] < hi[0]] or [x for x in ok if x not in (hi, lo)]
    mid = min(between, key=lambda x: abs(x[0] - (hi[0] + lo[0]) / 2))
    print(f'  {n} of {len(scores[0])} first-stage attempts have complete records on every stage')
    return [{'level': lev, 'user_id': u, 'scores': [S[u] for S in scores]} for lev, (sc, u) in
            (('High', hi), ('Medium', mid), ('Low', lo))]


def main():
    for exam, quizzes in canvas.exams().items():
        data = [stage_for(q) for q in quizzes]
        names = stage_names(len(quizzes))
        folder = os.path.join(OUT, f'{exam} Exam')
        os.makedirs(folder, exist_ok=True)
        print(exam)
        for p in pick(data):
            uid = p['user_id']
            u = canvas.get(f'/users/{uid}')
            stages = [{'name': nm, 'data': d, 'score': sc, 'possible': d.possible}
                      for nm, d, sc in zip(names, data, p['scores'])]
            scores_line = ' &middot; '.join(f'{html.escape(st["name"])}: <b>{st["score"]:g} / {st["possible"]:g}</b>'
                                            for st in stages)
            body = (f'<h1>{html.escape(exam)} Exam: {p["level"]} sample</h1>'
                    f'<div class="meta">{canvas.header("Student: " + html.escape(u["name"]))}<br>{scores_line}</div>'
                    f'<p class="small">{html.escape(FMT.get("description", ""))} This record is built from Canvas '
                    f'data: {"; ".join(dict.fromkeys(d.SOURCE for d in data))} '
                    'and the quiz questions with their answer keys. Correct answers are highlighted in green. '
                    f'{html.escape(FMT.get("admin_note", "")) if SKIP_TITLES else ""} The full exam and its solution '
                    'key are in the Assessments folder.</p>')
            if len(stages) > 1:
                body += summary(stages, uid)
            for st in stages:
                body += ('<div style="break-before: page"></div>' if len(stages) > 1 else '') + section(
                    st['name'], st['data'], uid, st['score'], st['possible'])
            name = re.sub(r'[^A-Za-z0-9.()-]+', '_', u.get('sortable_name') or u['name']).strip('_')
            if len(stages) > 1:
                tag = '_'.join(f'Stage{k + 1}-{st["score"]:g}of{st["possible"]:g}' for k, st in enumerate(stages))
            else:
                tag = f'{stages[0]["score"]:g}of{stages[0]["possible"]:g}'
            for old in os.listdir(folder):
                if old.startswith(p['level'] + '_') and old.endswith('.pdf'):
                    os.remove(os.path.join(folder, old))
            out = os.path.join(folder, f'{p["level"]}_{tag}_{name}.pdf')
            html2pdf.to_pdf(f'{exam} Exam {p["level"]}', body, out)
            print('wrote', out)


if __name__ == '__main__':
    main()
