#!/usr/bin/env python3
"""Export the course's quizzes (other than its exams) to PDF with their answers and feedback.

Which quizzes, and the folder they go in, come from "quizzes" in course.json:
every published quiz whose title matches the "name" pattern and contains none
of the "skip" words, other than the quizzes configured as exams. Both kinds of
Canvas quiz are covered:

  - classic quizzes: every question, with every alternate of a question drawn
    at random from a group, the correct answers, and the feedback written for
    each question, printed from HTML with Chrome;
  - New Quizzes: the questions with their correct answers, and the feedback if
    any question has some, typeset the same way as the exam keys (exam_key.py).

IEE 475 uses this for its Interactive Canvas Activities ("ICA" quizzes).
"""
import html
import os
import re

import abet_canvas as canvas
import html2pdf

QCFG = canvas.COURSE_CFG.get('quizzes') or {}
OUT = os.path.join(canvas.PACKET, 'Assessments', QCFG.get('folder', 'Quizzes'))
SKIP = tuple(QCFG.get('skip', ()))
KIND = QCFG.get('kind', 'Quiz')


def h(x):
    return html.escape(x or '')


def ans_text(a):
    return a.get('html') or h(a.get('text'))


def fb(label, body):
    return f'<div class="fb"><b>{label}:</b> {body}</div>' if body and re.sub('<[^>]+>', '', body).strip() else ''


def answers(q):
    t = q['question_type']
    out = []
    A = q.get('answers') or []
    if t in ('multiple_choice_question', 'true_false_question', 'multiple_answers_question'):
        mark = '&#9745;' if t == 'multiple_answers_question' else '&#9673;'
        empty = '&#9744;' if t == 'multiple_answers_question' else '&#9675;'
        for a in A:
            ok = (a.get('weight') or 0) > 0
            out.append(f'<div class="ans{" correct" if ok else ""}">{mark if ok else empty} {ans_text(a)}'
                       f'{" (correct)" if ok else ""}</div>{fb("Feedback", a.get("comments_html") or h(a.get("comments")))}')
    elif t == 'matching_question':
        rows = ''.join(f'<tr><td>{h(a.get("left"))}</td><td class="correct">{h(a.get("right"))}</td></tr>' for a in A)
        out.append(f'<table><thead><tr><th>Prompt</th><th>Correct match</th></tr></thead><tbody>{rows}</tbody></table>')
        if q.get('matching_answer_incorrect_matches'):
            out.append(f'<div class="small">Distractors: {h(q["matching_answer_incorrect_matches"])}</div>')
    elif t == 'numerical_question':
        for a in A:
            nt = a.get('numerical_answer_type')
            if nt == 'range_answer':
                s = f'between {a.get("start")} and {a.get("end")}'
            elif nt == 'precision_answer':
                s = f'{a.get("approximate")} (precision {a.get("precision")})'
            else:
                s = f'{a.get("exact")} &plusmn; {a.get("margin") or 0}'
            out.append(f'<div class="ans correct">Accepted answer: {s}</div>{fb("Feedback", a.get("comments_html"))}')
    elif t in ('multiple_dropdowns_question', 'fill_in_multiple_blanks_question'):
        blanks = {}
        for a in A:
            blanks.setdefault(a.get('blank_id'), []).append(a)
        for b, lst in blanks.items():
            opts = ', '.join((f'<span class="correct">{h(a.get("text"))}</span>' if (a.get('weight') or 0) > 0
                              else h(a.get('text'))) for a in lst)
            label = 'Options (correct highlighted)' if t == 'multiple_dropdowns_question' else 'Accepted answers'
            out.append(f'<div class="ans">[{h(b)}] {label}: {opts}</div>')
    elif t == 'calculated_question':
        rows = ''.join(f'<tr><td>{h(v.get("name"))}</td><td>{v.get("min"):g}</td><td>{v.get("max"):g}</td>'
                       f'<td>{v.get("scale")}</td></tr>' for v in q.get('variables') or [])
        out.append('<div class="small">Formula question: each student sees values drawn at random for the '
                   'bracketed variables.</div>'
                   '<table><thead><tr><th>Variable</th><th>Minimum</th><th>Maximum</th><th>Decimal places</th></tr>'
                   f'</thead><tbody>{rows}</tbody></table>')
        for f in q.get('formulas') or []:
            out.append(f'<div class="ans correct">Answer formula: <code>{h(f.get("formula"))}</code></div>')
        tol = q.get('answer_tolerance')
        if tol not in (None, ''):
            out.append(f'<div class="ans">Accepted tolerance: &plusmn;{h(str(tol))}</div>')
        ex = (q.get('answers') or [])[:3]
        if ex:
            names = [v['name'] for v in ex[0].get('variables', [])]
            rows = ''.join('<tr>' + ''.join(f'<td>{v.get("value"):g}</td>' for v in a.get('variables', []))
                           + f'<td class="correct">{a.get("answer"):g}</td></tr>' for a in ex)
            out.append(f'<div class="small">Example variants ({len(q["answers"])} were generated):</div>'
                       '<table><thead><tr>' + ''.join(f'<th>{h(n)}</th>' for n in names)
                       + f'<th>Answer</th></tr></thead><tbody>{rows}</tbody></table>')
    elif t == 'short_answer_question':
        out.append('<div class="ans">Accepted answers: ' + ', '.join(f'<span class="correct">{h(a.get("text"))}</span>' for a in A) + '</div>')
    elif t in ('essay_question', 'file_upload_question', 'text_only_question'):
        pass
    else:
        for a in A:
            out.append(f'<div class="ans">{ans_text(a)} (weight {a.get("weight")})</div>')
    return ''.join(out)


def question(q):
    if q['question_type'] == 'text_only_question':
        return f'<div class="q">{q.get("question_text") or ""}</div>'
    pts = q.get('points_possible') or 0
    return (f'<div class="q"><h3>{h(q.get("question_name"))} <span class="small">({pts:g} pt{"s" if pts != 1 else ""}, '
            f'{q["question_type"].replace("_question", "").replace("_", " ")})</span></h3>'
            f'{q.get("question_text") or ""}{answers(q)}'
            f'{fb("Feedback if correct", q.get("correct_comments_html") or h(q.get("correct_comments")))}'
            f'{fb("Feedback if incorrect", q.get("incorrect_comments_html") or h(q.get("incorrect_comments")))}'
            f'{fb("General feedback", q.get("neutral_comments_html") or h(q.get("neutral_comments")))}</div>')


def out_path(title):
    name = re.sub(r'[^A-Za-z0-9-]+', '_', title.split(':')[0]).strip('_')
    return os.path.join(OUT, f'{name}.pdf')


def export_new_quiz(a):
    """A New Quiz: its key, typeset like the exam keys, with feedback if any question has some."""
    import exam_key
    feedback = exam_key.has_feedback(a['id'])
    title = (f'{a["name"]} ({canvas.LABEL}, {canvas.TERM}): Questions, Answers'
             + (', and Feedback' if feedback else ''))
    exam_key.render(a['id'], a['name'], title, out_path(a['name']), feedback=feedback, kind='quiz',
                    notice=QCFG.get('notice', ''))


def export(quiz):
    qs, groups, missing = canvas.classic_quiz(quiz['id'])
    body = [f'<h1>{h(quiz["title"])}</h1><div class="meta">{canvas.header(html.escape(KIND))} '
            f'(Canvas quiz) &middot; {quiz.get("points_possible") or 0:g} points &middot; '
            f'{quiz["question_count"]} questions per attempt</div>',
            f'<h2>Instructions as posted on Canvas</h2>{quiz.get("description") or ""}',
            '<h2>Questions, answers, and feedback</h2><p class="small">Correct answers are highlighted in green; '
            'feedback shown to students after submission is in blue. Where a question is drawn at random from a '
            'group, every alternate in the group is listed.</p>']
    seen = set()
    for q in qs:
        gid = q.get('quiz_group_id')
        if gid and gid not in seen:
            seen.add(gid)
            g = groups[gid]
            members = [x for x in qs if x.get('quiz_group_id') == gid]
            body.append(f'<h2>{h(g.get("name"))}</h2><p class="small">Each student is given '
                        f'{canvas.group_drawn(g, len(members))}.</p>')
            body += [question(x) for x in members]
        elif not gid:
            body.append(question(q))
    if missing:
        body.append(f'<p class="fb">Questions worth {missing:g} points are drawn from a question bank that the '
                    'Canvas API does not list, and no student attempt shows them yet, so they are not included '
                    'here.</p>')
    out = out_path(quiz['title'])
    html2pdf.to_pdf(quiz['title'], ''.join(body), out)
    print('wrote', out)


def main():
    pattern = QCFG.get('name')
    if not pattern:
        print('No "name" pattern under "quizzes" in course.json, so no quizzes are exported.')
        return
    rx = re.compile(pattern, re.I)
    exams = {q for ids in canvas.exams().values() for q in ids}

    def wanted(title, assignment_id):
        return (rx.search(title) and not any(w.lower() in title.lower() for w in SKIP)
                and assignment_id not in exams)

    classic = [q for q in canvas.get('/quizzes', 'per_page=100')
               if q.get('published') and wanted(q['title'], q.get('assignment_id'))]
    new = [a for a in canvas.assignments()
           if a.get('is_quiz_lti_assignment') and a.get('published') and wanted(a['name'], a['id'])]
    if not classic and not new:
        raise SystemExit(f'quizzes: the pattern {pattern!r} matches no published quiz (other than the exams). '
                         'Fix "name" under "quizzes" in course.json, or remove it to export no quizzes.')
    os.makedirs(OUT, exist_ok=True)
    for quiz in classic:
        export(quiz)
    for a in new:
        export_new_quiz(a)


if __name__ == '__main__':
    main()
