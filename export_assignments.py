#!/usr/bin/env python3
"""Export Canvas assignments (instructions and rubrics) to PDF, in folders under Assessments/.

Which assignments, and the folder each goes in, come from "export" under
"assignments" in course.json: for each folder, a name pattern (every
published, graded assignment that matches) or a list of assignment IDs.
"""
import html
import os
import re

import abet_canvas as canvas
import html2pdf

OUTROOT = os.path.join(canvas.PACKET, 'Assessments')


def rubric_html(a):
    rub = a.get('rubric')
    if not rub:
        return ''
    rs = a.get('rubric_settings') or {}
    rows = []
    for c in rub:
        ratings = ''.join(f'<li><b>{r["points"]:g} pts</b>: {html.escape(r.get("description") or "")}'
                          f'{(" &ndash; " + html.escape(r["long_description"])) if r.get("long_description") else ""}</li>'
                          for r in c.get('ratings', []))
        rows.append(f'<tr><td><b>{html.escape(c.get("description") or "")}</b>'
                    f'<div class="small">{html.escape(c.get("long_description") or "")}</div></td>'
                    f'<td><ul style="margin:0;padding-left:1.1em">{ratings}</ul></td>'
                    f'<td style="white-space:nowrap">{c.get("points", 0):g}</td></tr>')
    return (f'<h2>Grading rubric: {html.escape(rs.get("title") or "")}</h2>'
            '<table><thead><tr><th>Criterion</th><th>Ratings</th><th>Points</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<p>Total points: {rs.get("points_possible", a.get("points_possible")):g}</p>')


def safe(name):
    return re.sub(r'_+', '_', re.sub(r'[^A-Za-z0-9 ()&,.+-]+', '_', name).strip().replace(' ', '_'))


def export(aid, folder):
    a = canvas.get(f'/assignments/{aid}')
    title = a['name']
    pts = a.get('points_possible')
    meta = f'<div class="meta">{canvas.header("Canvas assignment")} &middot; {pts:g} points'
    if a.get('group_category_id'):
        meta += ' &middot; group assignment'
    meta += '</div>'
    body = (f'<h1>{html.escape(title)}</h1>{meta}<h2>Instructions as posted on Canvas</h2>'
            f'{a.get("description") or "<p>(No description.)</p>"}{rubric_html(a)}')
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, safe(title) + '.pdf')
    html2pdf.to_pdf(title, body, out)
    print('wrote', out)


def main():
    folders = canvas.export_folders()
    if not folders:
        print('No "export" under "assignments" in course.json, so no assignments are exported.')
    for folder, ids in folders.items():
        for aid in ids:
            export(aid, os.path.join(OUTROOT, folder))


if __name__ == '__main__':
    main()
