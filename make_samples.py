#!/usr/bin/env python3
"""Build the Student Sample Work PDFs for the uploaded (non-exam) items.

Reads Canvas only. For each item, High and Low are the submissions nearest
the 90th and 10th percentiles of the nonzero scores (among submissions with
feedback); Medium is the submission whose score is nearest the midpoint of
those two, so the three levels differ even when most scores sit near full
marks. Group items use one submission per group.

Each sample is one PDF: a feedback cover page made from the Canvas record
(score, rubric ratings and rubric comments, and grader comments), followed by
each submitted document as Canvas DocViewer renders it, including any marks
graders made in SpeedGrader. Videos are downloaded beside the PDF;
other files DocViewer cannot show (Arena models) are listed on the cover page.
"""
import html
import http.cookiejar
import json
import os
import re
import sys
import subprocess
import tempfile
import time
import urllib.parse
import urllib.error
import urllib.request

import abet_canvas as canvas
import html2pdf

OUT = os.path.join(canvas.PACKET, 'Student Sample Work')
HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = ('.mp4', '.mov', '.m4v', '.webm')
SHEET = ('.xls', '.xlsx', '.csv')
MAX_SHEET_PAGES = 10   # a longer spreadsheet rendering is replaced by the original workbook
VIEWABLE = ('.pdf', '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.txt', '.rtf', '.odt', '.png', '.jpg', '.jpeg')


def has_feedback(s):
    return bool(s.get('rubric_assessment')) or any(
        c['author_id'] != s['user_id'] for c in s.get('submission_comments', []))


def nearest(cands, target, used):
    best = sorted(cands, key=lambda s: (abs(s['score'] - target), -s['score']))
    for s in best:
        if s['score'] not in used:
            return s
    return best[0]


def choose(cands, rule='percentile'):
    """High, Medium, and Low with High > Medium > Low.

    With rule 'extremes' (for items whose scores bunch near full marks, such as
    homework), High is the highest score and Low the lowest nonzero score.
    Otherwise High and Low start at about the 90th and 10th percentiles. When scores bunch
    up so that no score lies strictly between them, Low steps down to the next
    lower score until one does. Medium is then the submission whose score is
    nearest the midpoint, among scores strictly between Low and High.
    """
    cands = sorted(cands, key=lambda s: s['score'])
    n = len(cands)
    if rule == 'extremes':
        hi, i = cands[-1], 0
    else:
        hi, i = cands[round(0.9 * (n - 1))], round(0.1 * (n - 1))
    while i > 0 and not any(lo_s < s['score'] < hi['score'] for s in cands
                            for lo_s in [cands[i]['score']]):
        i -= 1
    lo = cands[i]
    between = [s for s in cands if lo['score'] < s['score'] < hi['score']]
    mid = nearest(between or [s for s in cands if s is not hi and s is not lo],
                  (hi['score'] + lo['score']) / 2, {hi['score'], lo['score']})
    return [('High', hi), ('Medium', mid), ('Low', lo)]


def docviewer_pdf(preview_url, out):
    """Download the DocViewer rendering of an attachment, with annotations.

    Returns the number of SpeedGrader annotations on it."""
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    r = op.open(urllib.request.Request('https://canvas.asu.edu' + preview_url, headers=canvas.HDR), timeout=120)
    base = r.geturl().split('/view')[0]
    r.read()
    ann = json.load(op.open(base + '/annotations', timeout=60)).get('data', [])
    op.open(urllib.request.Request(base + '/annotated.pdf', data=b'', method='POST'), timeout=120).read()
    for _ in range(60):
        try:
            if json.load(op.open(base + '/annotated.pdf/is_ready', timeout=60)).get('ready'):
                break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
        time.sleep(3)
    data = op.open(base + '/annotated.pdf', timeout=300).read()
    if not data.startswith(b'%PDF'):
        raise RuntimeError('DocViewer did not return a PDF')
    with open(out, 'wb') as f:
        f.write(data)
    return len(ann)


def fmt(x):
    return f'{x:g}' if isinstance(x, (int, float)) else str(x)


def cover_html(item, level, a, s, who, files, other, videos):
    rub = {c['id']: c for c in (a.get('rubric') or [])}
    ra = s.get('rubric_assessment') or {}
    parts = [f'<h1>{html.escape(item)}: {level} sample</h1>',
             f'<div class="meta">{canvas.header(html.escape(a["name"]))}<br>'
             f'{who}<br>Score: <b>{fmt(s["score"])} / {fmt(a["points_possible"])}</b></div>',
             '<p class="small">This cover page reproduces the feedback recorded for this submission in Canvas '
             '(rubric ratings, rubric comments, and grader comments). The submitted documents follow, as '
             'rendered by Canvas DocViewer with any marks graders made on them in SpeedGrader.</p>']
    if ra:
        rows = []
        for cid, c in rub.items():
            r = ra.get(cid)
            if r is None:
                continue
            rating = next((x for x in c.get('ratings', []) if x.get('id') == r.get('rating_id')), None)
            desc = rating.get('description') if rating else ''
            comment = r.get('comments') or ''
            rows.append(f'<tr><td><b>{html.escape(c.get("description") or "")}</b></td>'
                        f'<td>{html.escape(desc or "")}</td>'
                        f'<td style="white-space:nowrap">{fmt(r.get("points", ""))} / {fmt(c.get("points", ""))}</td>'
                        f'<td>{html.escape(comment).replace(chr(10), "<br>")}</td></tr>')
        parts.append('<h2>Rubric assessment</h2><table><thead><tr><th>Criterion</th><th>Rating</th>'
                     f'<th>Points</th><th>Grader comment</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')
    comments = [c for c in s.get('submission_comments', []) if c['author_id'] != s['user_id']]
    student_comments = [c for c in s.get('submission_comments', []) if c['author_id'] == s['user_id']]
    if comments or student_comments:
        parts.append('<h2>Submission comments</h2>')
        for c in s.get('submission_comments', []):
            role = 'student' if c['author_id'] == s['user_id'] else 'grader'
            parts.append(f'<div class="comment"><b>{html.escape(c.get("author_name") or "")}</b> ({role}, '
                         f'{c["created_at"][:10]}):\n{html.escape(c.get("comment") or "")}</div>')
    parts.append('<h2>Submitted files</h2><ul>')
    for name, n in files:
        note = f' &ndash; {n} SpeedGrader annotation{"s" if n != 1 else ""}' if n else ''
        parts.append(f'<li>{html.escape(name)} (included below{note})</li>')
    for name, saved, note in videos:
        parts.append(f'<li>{html.escape(name)} ({note} {html.escape(saved)})</li>')
    for name in other:
        kind = 'Arena simulation model' if name.lower().endswith('.doe') else 'file'
        parts.append(f'<li>{html.escape(name)} ({kind}; not viewable as PDF, available on request)</li>')
    parts.append('</ul>')
    return ''.join(parts)


def safe(text):
    return re.sub(r'[^A-Za-z0-9.()-]+', '_', text).strip('_')


def main():
    users = {u['id']: u for u in canvas.get('/users', 'enrollment_type[]=student&per_page=100')}
    log = []
    only = sys.argv[1:]
    for item, aid, group, rule in canvas.sample_items():
        if only and item not in only:
            continue
        a = canvas.get(f'/assignments/{aid}')
        subs = canvas.get(f'/assignments/{aid}/submissions',
                      'include[]=submission_comments&include[]=rubric_assessment&include[]=group&per_page=100')
        ok = [s for s in subs if s.get('workflow_state') == 'graded' and (s.get('score') or 0) > 0
              and s.get('attachments')]
        if group:
            by = {}
            for s in ok:
                by.setdefault((s.get('group') or {}).get('id') or s['user_id'], s)
            ok = list(by.values())
        fb = [s for s in ok if has_feedback(s)]
        folder = os.path.join(OUT, item)
        os.makedirs(folder, exist_ok=True)
        for level, s in choose(fb if len(fb) >= 6 else ok, rule):
            g = s.get('group') or {}
            if group and g.get('id'):
                names = ', '.join(sorted(users[x['user_id']]['name'] for x in subs
                                         if (x.get('group') or {}).get('id') == g['id'] and x['user_id'] in users))
                who = f'{html.escape(g.get("name") or "")}: {html.escape(names)}'
                label = g.get('name') or users[s['user_id']]['sortable_name']
            else:
                u = users[s['user_id']]
                who = f'Student: {html.escape(u["name"])}'
                label = u['sortable_name']
            stem = f'{level}_{fmt(s["score"])}of{fmt(a["points_possible"])}_{safe(label)}'
            for old in os.listdir(folder):
                if old.startswith(level + '_'):
                    os.remove(os.path.join(folder, old))
            with tempfile.TemporaryDirectory() as d:
                pdfs, files, other, videos = [], [], [], []
                for i, att in enumerate(s['attachments']):
                    fname = urllib.parse.unquote_plus(att['filename'])
                    if fname.lower().endswith(VIEWABLE) and att.get('preview_url'):
                        p = os.path.join(d, f'att{i}.pdf')
                        n = docviewer_pdf(att['preview_url'], p)
                        pages = int(subprocess.run(['qpdf', '--show-npages', p], capture_output=True,
                                                   text=True).stdout.strip() or 0)
                        if fname.lower().endswith(SHEET) and pages > MAX_SHEET_PAGES:
                            saved = f'{stem}_{safe(os.path.splitext(fname)[0])}{os.path.splitext(fname)[1].lower()}'
                            canvas.download(att['url'], os.path.join(folder, saved))
                            videos.append((fname, saved, f'spreadsheet of {pages} printed pages; the original '
                                                         'workbook is included beside this PDF as'))
                            continue
                        pdfs.append(p)
                        files.append((fname, n))
                    elif fname.lower().endswith(VIDEO):
                        saved = f'{stem}_video{os.path.splitext(fname)[1].lower()}'
                        canvas.download(att['url'], os.path.join(folder, saved))
                        if os.path.getsize(os.path.join(folder, saved)) != att.get('size', -1):
                            raise RuntimeError(f'size mismatch downloading {fname}')
                        videos.append((fname, saved, 'video recording; included beside this PDF as'))
                    else:
                        other.append(fname)
                cover = os.path.join(d, 'cover.pdf')
                html2pdf.to_pdf(f'{item} {level}', cover_html(item, level, a, s, who, files, other,
                                                               videos), cover)
                out = os.path.join(folder, stem + '.pdf')
                subprocess.run(['qpdf', '--warning-exit-0', '--empty', '--pages', cover, *pdfs, '--', out], check=True)
            print(f'{item:38} {level:6} {fmt(s["score"]):>6} {label}  files={files} videos={videos} other={other}')
            log.append({'item': item, 'level': level, 'score': s['score'], 'label': label,
                        'files': files, 'other': other, 'out': out})
    os.makedirs(canvas.WORK, exist_ok=True)
    json.dump(log, open(os.path.join(canvas.WORK, 'samples_built.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
