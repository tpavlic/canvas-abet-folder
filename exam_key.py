#!/usr/bin/env python3
"""Build exam PDFs for the ABET folder from Canvas quizzes: the solution key, or the blank exam.

Canvas's own printed views of a quiz (the exam and its solution key) have no
API, so this script builds both from the quiz APIs instead; an exam may be a
New Quiz or a classic quiz. It reads the exam's first stage, writes a LaTeX
document with every question (and text block) in exam order and its points,
and lualatex turns that into a tagged PDF/UA-2 file, the same standard as
the course's other PDFs; Canvas's HTML fragments are converted to LaTeX with
pandoc. It began as a copy of IEE 475's
FinalExam/Archived/2026-Fall/sources/FinalExamKey.py; the exams, course label,
instructor, and copyright notice come from course.json.

Each exam gets one key: if any question has feedback, the key includes it and
is named <Exam>_Exam_Solution_Key_with_Feedback.pdf; otherwise it is the plain
<Exam>_Exam_Solution_Key.pdf. With --blank, the script writes the exam as
students saw it (<Exam>_Exam.pdf): every question and option, nothing marked.

    exam_key.py Midterm            # the midterm's solution key
    exam_key.py Midterm --blank    # the blank midterm
    exam_key.py --all              # the key and the blank exam for every exam in course.json
    exam_key.py Final --tex        # also keeps the LaTeX source (FinalExamKey.tex) in the settings folder

Layout:
  - fill-in-the-blank: each blank is replaced, in the question, by its number and
    correct answer, highlighted in green (the other choices are on the blank exam);
  - multiple choice, multiple answer, and true/false: every option in exam order, as on
    the exam, the correct ones checked and highlighted in green, with each option's own
    feedback (if any) in a blue box under it;
  - matching and numeric: the answer in a green box after the question;
  - general feedback: a blue box at the end of the question;
  - formulas (Canvas equation images, which carry their LaTeX source, and math typed
    between \\( \\), \\[ \\], or $$ $$): typeset as math, displayed when a formula is
    alone in its paragraph and inline otherwise, and tagged as MathML.

Classic quizzes are converted to the form of New Quiz items first, so both
kinds look the same. A classic question group lists every alternate, numbered
by the slot it fills ("Question 5, alternate 2"); formula questions show their
variables, answer formula, tolerance, and example variants; and questions a
group draws from a question bank, which the API cannot list, are gathered from
the students' attempts (see abet_canvas.classic_quiz).

Images are taken from the course's settings folder when a file of the same
name is there and are otherwise downloaded from Canvas.
"""
import datetime
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import abet_canvas as canvas  # noqa: E402

HERE = canvas.SETTINGS   # the course's settings folder: local images, and where --tex writes

TERM = canvas.TERM
# Set by render() for the document being made.
QUIZ = None          # the quiz's assignment ID (a New Quiz or a classic quiz)
SOURCE = ''          # how the intro names it, e.g. "Midterm Exam Stage 1"
KIND = 'exam'        # "exam" or "quiz", for the intro of a blank document
TITLE = None
NOTICE = ''          # copyright or other notice printed under the intro
BLANK = False        # the blank exam: no answers marked, no feedback
FEEDBACK = False     # the key includes feedback

# Check marks for options: checked/unchecked boxes (multiple answer) and filled/empty
# circles (one answer). They are real characters, so the marking does not rely on color.
MARKS = {True: ('\u2611', '\u2610'), False: ('\u25c9', '\u25cb')}

PREAMBLE = r"""\DocumentMetadata{lang=en-US, pdfversion=2.0, pdfstandard=ua-2, tagging=on,
                  tagging-setup={math/setup={mathml-SE,mathml-AF,tex-AF}, math/alt/use}}
\documentclass[11pt]{article}
\usepackage[letterpaper, margin=0.75in]{geometry}
\usepackage{fontspec}
% STIX Two Math and DejaVu Sans supply the few characters STIX Two Text lacks
\directlua{luaotfload.add_fallback("keyfallback", {"STIXTwoMath-Regular.otf:mode=harf;", "DejaVuSans:mode=harf;"})}
\setmainfont{STIXTwoText}[Extension=.otf, UprightFont=*-Regular, BoldFont=*-Bold, ItalicFont=*-Italic,
    BoldItalicFont=*-BoldItalic, RawFeature={fallback=keyfallback}]
\newfontfamily\markfont{DejaVuSans.ttf}
% Canvas formulas (equation images carry their LaTeX source) are typeset as real math,
% tagged as MathML for PDF/UA-2.
\usepackage{amsmath}
\usepackage{unicode-math}
\setmathfont{STIXTwoMath-Regular.otf}
\linespread{1.12}
\usepackage{xcolor, graphicx, longtable, booktabs, array, calc, luacolor, lua-ul}
\usepackage[most]{tcolorbox}
\usepackage[hidelinks]{hyperref}
\hypersetup{pdftitle={@TITLE@}, pdfauthor={@AUTHOR@}, pdfdisplaydoctitle=true}
\newcounter{none}% pandoc's longtables refer to it
\setcounter{secnumdepth}{0}
\setlength{\parindent}{0pt}
\setlength{\parskip}{5pt plus 1pt}
\renewcommand{\arraystretch}{1.25}
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\makeatletter
\renewcommand\section{\@startsection{section}{1}{\z@}{-18pt plus -3pt minus -2pt}{4pt}%
    {\normalfont\fontsize{13}{16}\selectfont\bfseries}}
\renewcommand\@maketitle{{\raggedright\fontsize{18}{22}\selectfont\bfseries\@title\par}\vspace{6pt}}
\makeatother
\newcommand{\headrule}{\par\vspace{-3pt}\hrule\vspace{6pt}}
% Black text on these backgrounds has a contrast ratio above 14:1
\definecolor{highlight}{HTML}{CFE8CF}
\definecolor{answerbg}{HTML}{EEF6EE}\definecolor{answerbar}{HTML}{1A5E20}
\definecolor{feedbackbg}{HTML}{EEF2FA}\definecolor{feedbackbar}{HTML}{0B3D91}
\newcommand{\answer}[1]{\highLight[highlight]{#1}}
\providecommand{\ul}[1]{\underLine{#1}}% pandoc writes \ul for underlining
\newcommand{\optmark}[1]{{\markfont #1}}
\tcbset{keybox/.style={breakable, enhanced, boxrule=0pt, arc=0pt, outer arc=0pt, left=10pt, right=8pt,
    top=6pt, bottom=6pt, before skip=8pt, after skip=8pt}}
\newtcolorbox{answerbox}{keybox, colback=answerbg, colframe=answerbg, borderline west={3pt}{0pt}{answerbar}}
\newtcolorbox{feedbackbox}{keybox, colback=feedbackbg, colframe=feedbackbg, borderline west={3pt}{0pt}{feedbackbar}}
\newtcolorbox{textblock}{keybox, colback=white, colframe=black!60, boxrule=0.6pt, before skip=12pt, after skip=12pt}
\title{@TITLE@}
\begin{document}
\maketitle
"""


# ----------------------------------------------------------------------------- helpers
def entry_of(item):
    """The question or text block itself, whether standalone or linked from a bank."""
    e = item['entry']
    return e.get('entry', e)


def tex_escape(text):
    """Plain text made safe for LaTeX."""
    repl = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#',
            '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}
    return ''.join(repl.get(ch, ch) for ch in strip_emoji(text))


def strip_emoji(text):
    """Emoji (from the closing messages) have no glyphs in the PDF fonts; drop them."""
    return re.sub('[\U0001F000-\U0001FAFF\u2728\uFE0F\u200D]', '', text)


class Images:
    """Course-file images used by the questions, saved where lualatex can read them."""

    def __init__(self, folder):
        self.folder, self.saved = folder, {}

    def path(self, tag):
        fid = None
        for attr in ('data-api-endpoint', 'data-old-link'):
            m = re.search(attr + r'="[^"]*/files/(\d+)', tag)
            if m:
                fid = m.group(1)
                break
        if fid is None:
            m = re.search(r'\bid="(\d+)"', tag)
            fid = m.group(1) if m else None
        src = re.search(r'src="([^"]*)"', tag)
        name = os.path.basename(src.group(1).split('?')[0]) if src else ''
        key = fid or (src.group(1).split('?')[0] if src else name)
        if key not in self.saved:
            local = os.path.join(HERE, name)
            dest = os.path.join(self.folder, f'img{len(self.saved) + 1}' + (os.path.splitext(name)[1] or '.png'))
            if name and os.path.isfile(local):
                shutil.copy(local, dest)
            elif fid:
                meta = canvas.get(f'/files/{fid}')
                with urllib.request.urlopen(meta['url']) as f, open(dest, 'wb') as out:
                    out.write(f.read())
            elif src and src.group(1).startswith('http'):
                # Classic quiz images are served from assessment-question URLs with a verifier.
                req = urllib.request.Request(html.unescape(src.group(1)), headers=canvas.HDR)
                with canvas._open(req, 120) as f:
                    data, ctype = f.read(), f.headers.get('Content-Type', '')
                ext = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif',
                       'application/pdf': '.pdf'}.get(ctype.split(';')[0].strip(), '.png')
                dest = os.path.splitext(dest)[0] + ext
                with open(dest, 'wb') as out:
                    out.write(data)
            else:
                raise SystemExit('cannot resolve image: ' + tag[:200])
            self.saved[key] = os.path.basename(dest)
        return self.saved[key]


# Canvas's equation editor accepts whole display environments; inside \\[ \\] or \\( \\) they
# must be their inner forms.
INNER_ENV = {'align': 'aligned', 'flalign': 'aligned', 'alignat': 'alignedat', 'gather': 'gathered',
             'multline': 'gathered', 'equation': None, 'split': 'split'}


def math_tex(latex, display):
    """LaTeX math for a Canvas formula: display math for a formula alone in its paragraph."""
    latex = latex.strip()

    def env(m):
        inner = INNER_ENV[m.group(2)]
        return f'\\{m.group(1)}{{{inner}}}' if inner else ''
    latex = re.sub(r'\\(begin|end)\{(alignat|align|flalign|gather|multline|equation|split)\*?\}', env, latex)
    return f'\\[ {latex} \\]' if display else f'\\( {latex} \\)'


def promote_header_row(m):
    """Canvas puts a table's header row (all <th> cells) in <tbody>; pandoc only treats
    <thead> rows as headers, so move that row there."""
    table = m.group(0)
    if '<thead' in table:
        return table
    row = re.search(r'<tr\b[^>]*>(.*?)</tr>', table, flags=re.S)
    if not row or '<td' in row.group(1) or '<th' not in row.group(1):
        return table
    table = table.replace(row.group(0), '', 1)
    return re.sub(r'(<table\b[^>]*>)', r'\1<thead>' + row.group(0).replace('\\', '\\\\') + '</thead>', table, count=1)


def to_tex(fragment, images, tokens=None):
    """Canvas HTML converted to LaTeX by pandoc. Images become \\includegraphics with their
    alt text; `tokens` maps placeholder words in the fragment to LaTeX inserted afterward."""
    if not fragment:
        return ''
    tokens = dict(tokens or {})

    def eq_source(tag):
        eq = re.search(r'data-equation-content="([^"]*)"', tag)
        return html.unescape(eq.group(1)) if eq else ''

    def math(latex, display):
        key = f'XXMATH{len(tokens) + 1}XX'
        tokens[key] = math_tex(latex, display)
        return f'<p>{key}</p>' if display else key

    def img(m):
        tag = m.group(0)
        if 'equation_image' in tag:
            return math(eq_source(tag), False)
        alt = html.unescape(re.search(r'alt="([^"]*)"', tag).group(1)) if 'alt="' in tag else ''
        width = re.search(r'width="(\d+)"', tag)
        frac = min(int(width.group(1)) / 640, 1.0) if width else 0.8
        key = f'XXIMG{len(tokens) + 1}XX'
        tokens[key] = ('\n\n{\\centering\\includegraphics[width=%.2f\\linewidth, alt={%s}]{%s}\\par}\n\n'
                       % (frac, tex_escape(alt), images.path(tag)))
        return f'<p>{key}</p>'

    s = strip_emoji(fragment)
    # A formula alone in its paragraph is display math; any other formula is inline. Canvas
    # stores formulas as equation images carrying their LaTeX source, and math typed with
    # \( \), \[ \], or $$ $$ delimiters is handled the same way.
    s = re.sub(r'<p\b[^>]*>\s*(<img\b[^>]*equation_image[^>]*>)\s*</p>',
               lambda m: math(eq_source(m.group(1)), True), s)
    s = re.sub(r'<img\b[^>]*>', img, s)
    s = re.sub(r'\\\[(.+?)\\\]|\$\$(.+?)\$\$', lambda m: math(html.unescape(m.group(1) or m.group(2)), True), s, flags=re.S)
    s = re.sub(r'\\\((.+?)\\\)', lambda m: math(html.unescape(m.group(1)), False), s, flags=re.S)
    header_cols = []

    def table(m):
        t = promote_header_row(m)
        rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', t.split('</thead>')[-1], flags=re.S)
        header_cols.append(bool(rows) and all(re.match(r'\s*<th\b', r) for r in rows))
        return t

    s = re.sub(r'<table\b.*?</table>', table, s, flags=re.S)
    # pandoc ignores CSS, so keep centered paragraphs (marked here) and underlining (as <u>)
    s = re.sub(r'<p style="[^"]*text-align:\s*center[^"]*">(.*?)</p>', r'<p>XXCENTERONXX\1XXCENTEROFFXX</p>', s, flags=re.S)
    tokens['XXCENTERONXX'] = '{\\centering '
    tokens['XXCENTEROFFXX'] = '\\par}'
    s = re.sub(r'<span style="[^"]*text-decoration:\s*underline[^"]*">(.*?)</span>', r'<u>\1</u>', s, flags=re.S)
    out = subprocess.run(['pandoc', '-f', 'html', '-t', 'latex', '--wrap=none'], input=s,
                         capture_output=True, text=True, check=True).stdout
    out = grid_tables(out, header_cols)
    for key, value in tokens.items():
        out = out.replace(key, value)
    return out.strip()


def column_specs(spec):
    """Split a tabular column specification into its columns (each may carry >{...} and {...})."""
    cols, i = [], 0
    while i < len(spec):
        j = i
        while spec.startswith('>{', j) or spec.startswith('<{', j):
            j = brace_end(spec, j + 1)
        k = j + 1
        while k < len(spec) and spec[k] == '{':
            k = brace_end(spec, k)
        while spec.startswith('<{', k):
            k = brace_end(spec, k + 1)
        cols.append(spec[i:k])
        i = k
    return cols


def brace_end(text, i):
    """Index just past the brace group that starts at text[i] == '{'."""
    depth = 0
    for k in range(i, len(text)):
        depth += {'{': 1, '}': -1}.get(text[k], 0)
        if depth == 0:
            return k + 1
    raise ValueError('unbalanced braces')


def grid_tables(tex, header_cols=()):
    """pandoc's booktabs longtables redrawn with a rule around every cell, as Canvas shows them.
    Header rows, and the first column of tables whose rows start with a <th> (header_cols, one
    flag per table in order), are set in bold and tagged as headers."""
    begin = '\\begin{longtable}[]'
    out, pos, n = [], 0, 0
    while True:
        i = tex.find(begin, pos)
        if i < 0:
            break
        spec_start = i + len(begin)
        spec_end = brace_end(tex, spec_start)
        spec = re.sub(r'\s+', '', tex[spec_start + 1:spec_end - 1])
        spec = re.sub(r'^@\{\}|@\{\}$', '', spec)
        end = tex.index('\\end{longtable}', spec_end)
        rows = re.sub(r'\\(?:top|mid|bottom)rule\\noalign\{\}\n?', '', tex[spec_end:end])
        setup = []
        if n < len(header_cols) and header_cols[n]:
            body_start = rows.rfind('\\endlastfoot')
            body_start = rows.rfind('\\endhead') if body_start < 0 else body_start
            body_start = max(body_start, 0)
            body = re.sub(r'^(?!\\end)(\s*)(\S[^\n]*?&)', r'\1\\bfseries \2', rows[body_start:], flags=re.M)
            rows = rows[:body_start] + body
            setup.append('table/header-columns={1}')
        n += 1
        if '\\endhead' in rows:
            # header rows (before \endhead): bold, and tagged as table headers
            head, rest = rows.split('\\endhead', 1)
            lines = [ln for ln in head.split('\\\\\n') if ln.strip()]
            if lines:
                head = '\\\\\n'.join(' & '.join('\\bfseries ' + cell.strip() for cell in re.split(r'(?<!\\)&', ln))
                                     for ln in lines) + '\\\\\n'
                setup.append(f'table/header-rows={{{",".join(str(k + 1) for k in range(len(lines)))}}}')
            rows = '\n' + (head if lines else '') + '\\endhead' + rest
        rows = rows.replace('\\\\\n', '\\\\ \\hline\n')
        # set both keys for every table, so no setting carries over from an earlier table
        if not any(k.startswith('table/header-rows') for k in setup):
            setup.append('table/header-rows={}')
        if not any(k.startswith('table/header-columns') for k in setup):
            setup.append('table/header-columns={}')
        setup = f'\\tagpdfsetup{{{", ".join(setup)}}}\n'
        out.append(tex[pos:i] + setup + begin + '{|' + '|'.join(column_specs(spec)) + '|}\n\\hline' + rows)
        pos = end
    out.append(tex[pos:])
    return ''.join(out)


def unwrap_p(fragment):
    m = re.fullmatch(r'\s*<p>(.*)</p>\s*', fragment or '', flags=re.S)
    return m.group(1) if m and '<p>' not in m.group(1) else (fragment or '')


# ----------------------------------------------------------------------------- classic quizzes
# A classic quiz's questions are converted to the form of New Quiz items, so that one layout
# serves both kinds of quiz. Types with no New Quiz counterpart get slugs of their own
# ('text-answers', 'calculated', 'essay').
def classic_html(a):
    return a.get('html') or html.escape(a.get('text') or '')


def classic_comments(a):
    return a.get('comments_html') or html.escape(a.get('comments') or '')


def classic_entry(q):
    """A classic quiz question in the form of a New Quiz item's entry."""
    t = q['question_type']
    A = q.get('answers') or []
    e = {'id': q['id'], 'title': q.get('question_name') or '', 'item_body': q.get('question_text') or '',
         'feedback': {'correct': q.get('correct_comments_html') or html.escape(q.get('correct_comments') or ''),
                      'incorrect': q.get('incorrect_comments_html') or html.escape(q.get('incorrect_comments') or ''),
                      'neutral': q.get('neutral_comments_html') or html.escape(q.get('neutral_comments') or '')},
         'answer_feedback': {a['id']: classic_comments(a) for a in A if classic_comments(a)}}
    if t == 'text_only_question':
        return {'id': q['id'], 'title': '', 'body': q.get('question_text') or ''}
    if t in ('multiple_choice_question', 'true_false_question', 'multiple_answers_question'):
        multi = t == 'multiple_answers_question'
        right = [a['id'] for a in A if (a.get('weight') or 0) > 0]
        e.update(interaction_type_slug='multi-answer' if multi else 'choice',
                 interaction_data={'choices': [{'id': a['id'], 'position': k, 'item_body': classic_html(a)}
                                               for k, a in enumerate(A)]},
                 scoring_data={'value': right if multi else (right[0] if right else None)})
    elif t == 'matching_question':
        rights = [a.get('right') or '' for a in A]
        extra = [x for x in (q.get('matching_answer_incorrect_matches') or '').splitlines() if x.strip()]
        e.update(interaction_type_slug='matching',
                 interaction_data={'questions': [{'id': a['id'], 'item_body': html.escape(a.get('left') or '')}
                                                 for a in A],
                                   'answers': list(dict.fromkeys(rights + extra))},
                 scoring_data={'value': {a['id']: a.get('right') or '' for a in A}})
    elif t == 'numerical_question':
        vals = []
        for a in A:
            nt = a.get('numerical_answer_type')
            if nt == 'range_answer':
                vals.append({'type': 'withinARange', 'start': f'{a.get("start"):g}', 'end': f'{a.get("end"):g}'})
            elif nt == 'precision_answer':
                vals.append({'type': 'preciseResponse', 'value': f'{a.get("approximate"):g}',
                             'precision': a.get('precision')})
            else:
                vals.append({'type': 'marginOfError', 'value': f'{a.get("exact"):g}',
                             'margin': f'{a.get("margin") or 0:g}', 'margin_type': 'absolute'})
        e.update(interaction_type_slug='numeric', scoring_data={'value': vals})
    elif t in ('fill_in_multiple_blanks_question', 'multiple_dropdowns_question'):
        names = list(dict.fromkeys(a.get('blank_id') for a in A))
        body, blanks, score = e['item_body'], [], []
        for k, name in enumerate(names):
            bid = f'classic{k + 1}'
            body = body.replace(f'[{name}]', f'<span id="blank_{bid}"></span>')
            mine = [a for a in A if a.get('blank_id') == name]
            right = [a.get('text') or '' for a in mine if (a.get('weight') or 0) > 0 or t.startswith('fill')]
            blank = {'id': bid}
            if t == 'multiple_dropdowns_question':
                blank['choices'] = [{'id': a['id'], 'position': j, 'item_body': html.escape(a.get('text') or '')}
                                    for j, a in enumerate(mine)]
            blanks.append(blank)
            score.append({'id': bid, 'scoring_data': {'blank_text': ' or '.join(right)}})
        e.update(item_body=body, interaction_type_slug='rich-fill-blank',
                 interaction_data={'blanks': blanks}, scoring_data={'value': score})
    elif t == 'short_answer_question':
        e.update(interaction_type_slug='text-answers', scoring_data={'value': [a.get('text') or '' for a in A]})
    elif t == 'calculated_question':
        e.update(interaction_type_slug='calculated', calculated=q)
    else:   # essay, file upload: graded by hand
        e.update(interaction_type_slug='essay')
    return e


def classic_items(quiz_id):
    """A classic quiz's questions as New Quiz-like items. Every alternate of a question group
    is listed, introduced by a text block saying how many are drawn."""
    qs, groups, missing = canvas.classic_quiz(quiz_id)
    items, seen = [], set()
    for q in qs:
        g = q.get('quiz_group_id')
        if g and g not in seen:
            seen.add(g)
            members = [x for x in qs if x.get('quiz_group_id') == g]
            info = groups[g]
            pts = info.get('question_points') or 0
            drawn = len(members) > (info.get('pick_count') or 0)     # alternates, of which some are drawn
            # The group's points count once, on this block, when alternates are drawn; otherwise
            # every member is a question of its own and counts its own points.
            items.append({'points_possible': (info.get('pick_count') or 0) * pts if drawn else 0,
                          'slots': (info.get('pick_count') or 0) if drawn else 0,
                          'entry': {'id': f'group{g}', 'title': '', 'body': (
                f'<p><strong>{html.escape(info.get("name") or "Question group")}</strong>: each student is given '
                f'{canvas.group_drawn(info, len(members))}.</p>')}})
            items += [{'points_possible': pts, 'alternate': drawn, 'entry': classic_entry(x)} for x in members]
        elif not g:
            items.append({'points_possible': q.get('points_possible') or 0, 'entry': classic_entry(q)})
    if missing:
        items.append({'points_possible': missing, 'entry': {'id': 'bank', 'title': '', 'body': (
            f'<p>Questions worth {missing:g} points are drawn from a question bank that the Canvas API does not '
            'list, and no student attempt shows them yet, so they are not included here.</p>')}})
    return items


def exam_items(aid):
    """The items of a quiz assignment, a New Quiz or a classic quiz, in New Quiz form."""
    quiz = canvas.classic_quiz_id(aid)
    return classic_items(quiz) if quiz else canvas.quiz_items(aid)


# ----------------------------------------------------------------------------- answers
def shaded(kind, heading, body):
    """A green answer box or a blue feedback box, each with a colored bar on its left."""
    return f'\\begin{{{kind}box}}\\textbf{{{heading}}}\\par\n{body}\n\\end{{{kind}box}}\n'


def option_list(choices, correct_ids, feedback, multi, images):
    """Every option in exam order, as on the exam, the correct ones checked and highlighted,
    each option's own feedback in a blue box under it."""
    if BLANK:
        correct_ids, feedback = set(), {}
    on, off = MARKS[multi]
    rows = []
    for c in sorted(choices, key=lambda c: c.get('position', 0)):
        ok = c['id'] in correct_ids
        text = to_tex(unwrap_p(c['item_body']), images)
        line = f'\\item[\\optmark{{{on if ok else off}}}] ' + (f'\\answer{{{text}}}' if ok else text)
        if feedback.get(c['id']):
            line += '\n' + shaded('feedback', 'Feedback', to_tex(feedback[c['id']], images))
        rows.append(line)
    return '\\begin{itemize}\n' + '\n'.join(rows) + '\n\\end{itemize}\n'


def blanks(e, images):
    """The stem with each blank replaced by its number and highlighted correct answer."""
    body = e['item_body']
    score = {v['id']: v for v in e['scoring_data']['value']}
    af = {k: v for k, v in (e.get('answer_feedback') or {}).items() if v}
    tokens, lists = {}, []
    for n, bl in enumerate(e['interaction_data']['blanks'], 1):
        correct = score[bl['id']]['scoring_data'].get('blank_text', '')
        key = f'XXBLANK{n}XX'
        body = body.replace(f'<span id="blank_{bl["id"]}"></span>', key)
        choices = bl.get('choices', [])
        if BLANK:
            tokens[key] = f'\\textbf{{[Blank {n}]}}'
            if choices:
                lists.append(f'Blank ({n}) options:\n' + option_list(choices, set(), {}, False, images))
            continue
        tokens[key] = f'\\answer{{({n})~\\textbf{{{tex_escape(correct)}}}}}'
        if any(c['id'] in af for c in choices):
            ids = {c['id'] for c in choices if canvas.strip_tags(c['item_body']) == correct}
            lists.append(f'Blank ({n}) options:\n' + option_list(choices, ids, af, False, images))
    return to_tex(body, images, tokens) + '\n' + '\n'.join(lists)


def matching(e, images):
    d, key = e['interaction_data'], e['scoring_data']['value']
    if BLANK:
        rows = '\n'.join(f'{to_tex(unwrap_p(q["item_body"]), images)} & \\\\ \\hline' for q in d['questions'])
        options = ', '.join(tex_escape(a) for a in d.get('answers', []))
        return ('\\tagpdfsetup{table/header-rows={1}, table/header-columns={}}\n'
                '\\begin{tabular}{|p{0.66\\linewidth}|p{0.22\\linewidth}|}\\hline\n'
                '\\textbf{Item} & \\textbf{Match} \\\\ \\hline\n' + rows + '\n\\end{tabular}\n\n'
                f'Choices: {options}')
    rows = '\n'.join(f'{to_tex(unwrap_p(q["item_body"]), images)} & \\answer{{{tex_escape(key[q["id"]])}}} \\\\ \\hline'
                     for q in d['questions'])
    return ('\\tagpdfsetup{table/header-rows={1}, table/header-columns={}}\n'
            '\\begin{tabular}{|p{0.66\\linewidth}|p{0.22\\linewidth}|}\\hline\n'
            '\\textbf{Item} & \\textbf{Correct match} \\\\ \\hline\n' + rows + '\n\\end{tabular}')


def numeric(e):
    parts = []
    for v in e['scoring_data']['value']:
        t = v.get('type')
        if t == 'marginOfError':
            unit = '\\%' if v.get('margin_type') == 'percent' else ''
            parts.append(f'\\answer{{\\textbf{{{v["value"]}}}}} (accepted within \u00b1{v["margin"]}{unit})')
        elif t == 'withinARange':
            parts.append(f'any value from \\answer{{\\textbf{{{v["start"]}}}}} to \\answer{{\\textbf{{{v["end"]}}}}}')
        elif t in ('exactResponse', 'preciseResponse'):
            parts.append(f'\\answer{{\\textbf{{{v.get("value")}}}}}')
        else:
            parts.append(tex_escape(str(v)))
    return '; or '.join(parts)


def calculated(q, images):
    """A formula question: its random variables, answer formula, tolerance, and example variants."""
    note = ('Each student sees values drawn at random for the bracketed variables'
            + (' (ranges below).' if not BLANK else '.'))
    if BLANK:
        return f'\n\\par\\medskip {note}\n\n\\textbf{{Answer:}} \\rule{{4cm}}{{0.4pt}}\n'
    head = '\\tagpdfsetup{table/header-rows={1}, table/header-columns={}}\n'
    rows = ''.join(f'{tex_escape(v.get("name"))} & {v.get("min"):g} & {v.get("max"):g} & {v.get("scale")} \\\\ \\hline\n'
                   for v in q.get('variables') or [])
    body = [note, head + '\\begin{tabular}{|l|r|r|r|}\\hline\n\\textbf{Variable} & \\textbf{Minimum} & '
            '\\textbf{Maximum} & \\textbf{Decimal places} \\\\ \\hline\n' + rows + '\\end{tabular}\\par\\smallskip']
    for f in q.get('formulas') or []:
        body.append(f'Answer formula: \\answer{{\\texttt{{{tex_escape(f.get("formula"))}}}}}')
    tol = q.get('answer_tolerance')
    if tol not in (None, ''):
        body.append(f'Accepted tolerance: \u00b1{tex_escape(str(tol))}')
    ex = (q.get('answers') or [])[:3]
    if ex:
        names = [v['name'] for v in ex[0].get('variables', [])]
        rows = ''.join(' & '.join(f'{v.get("value"):g}' for v in a.get('variables', []))
                       + f' & \\answer{{{a.get("answer"):g}}} \\\\ \\hline\n' for a in ex)
        body.append(f'Example variants ({len(q["answers"])} were generated):\n\n' + head
                    + '\\begin{tabular}{|' + 'r|' * (len(names) + 1) + '}\\hline\n'
                    + ' & '.join(f'\\textbf{{{tex_escape(n)}}}' for n in names) + ' & \\textbf{Answer} \\\\ \\hline\n'
                    + rows + '\\end{tabular}\\par')
    return shaded('answer', 'Answer', '\n\n'.join(body))


def question(e, images):
    """The question with its answers in place (or in a green box) and its feedback."""
    slug = e.get('interaction_type_slug')
    af = {k: v for k, v in (e.get('answer_feedback') or {}).items() if v}
    if slug == 'rich-fill-blank':
        out = blanks(e, images)
    else:
        out = to_tex(e.get('item_body', ''), images) + '\n'
        if slug in ('choice', 'multi-answer'):
            multi = slug == 'multi-answer'
            sd = e['scoring_data']['value']
            out += option_list(e['interaction_data']['choices'], set(sd if multi else [sd]), af, multi, images)
        elif slug == 'true-false':
            d, v = e['interaction_data'], e['scoring_data']['value']
            opts = [{'id': 't', 'position': 1, 'item_body': html.escape(d['true_choice'])},
                    {'id': 'f', 'position': 2, 'item_body': html.escape(d['false_choice'])}]
            out += option_list(opts, {'t' if v else 'f'}, {}, False, images)
        elif slug == 'matching':
            out += ('\n\\par\\medskip\n' + matching(e, images) + '\n') if BLANK else shaded('answer', 'Answer', matching(e, images))
        elif slug == 'numeric':
            out += ('\n\\par\\medskip\\textbf{Answer:} \\rule{4cm}{0.4pt}\n' if BLANK
                    else shaded('answer', 'Answer', numeric(e)))
        elif slug == 'text-answers':
            accepted = ', '.join(f'\\answer{{\\textbf{{{tex_escape(a)}}}}}' for a in e['scoring_data']['value'])
            out += ('\n\\par\\medskip\\textbf{Answer:} \\rule{6cm}{0.4pt}\n' if BLANK
                    else shaded('answer', 'Accepted answers', accepted))
        elif slug == 'calculated':
            out += calculated(e['calculated'], images)
        elif slug == 'essay':
            out += ('\n\\par\\medskip(Written answer.)\n' if BLANK
                    else shaded('answer', 'Answer', 'Written answer, graded by the instructor.'))
        elif BLANK:
            pass
        else:
            out += shaded('answer', 'Answer', f'(Answer format ``{tex_escape(str(slug))}\'\' is not shown.)')
    fb = {} if BLANK else (e.get('feedback') or {})
    for k, label in (('neutral', 'Feedback'), ('correct', 'Feedback when correct'),
                     ('incorrect', 'Feedback when incorrect')):
        if fb.get(k):
            out += shaded('feedback', label, to_tex(fb[k], images))
    return out


# ----------------------------------------------------------------------------- document
def intro(total, today):
    kind = 'classic quiz' if canvas.classic_quiz_id(QUIZ) else 'New Quiz'
    source = f'based on a Canvas {kind} ({tex_escape(SOURCE)}, {total:g} points), generated \\mbox{{{today}}}.'
    if BLANK:
        return f'The {KIND} as students saw it, {source}'
    return (f'Solution key{" with feedback" if FEEDBACK else ""}, {source} Correct answers are highlighted in '
            'green: in fill-in-the-blank questions, each blank is replaced by its number and its correct answer '
            f'(the other choices appear on the blank {KIND}), and in choice questions the correct options are also '
            'checked.' + (' Feedback is in blue.' if FEEDBACK else ''))


def build_tex(folder):
    images = Images(folder)
    items = exam_items(QUIZ)
    total = sum(i['points_possible'] for i in items if not i.get('alternate'))
    today = datetime.date.today().isoformat()
    parts = [PREAMBLE.replace('@TITLE@', tex_escape(TITLE)).replace('@AUTHOR@', tex_escape(canvas.INSTRUCTOR)),
             intro(total, today) + '\n\n'
             + tex_escape(NOTICE.format(year=canvas.YEAR, instructor=canvas.INSTRUCTOR))
             + '\n']
    n, slot, alt = 1, None, 0      # alternates of a question group share their slot's number
    for it in items:
        e = entry_of(it)
        title = tex_escape(e.get('title') or '')
        if 'body' in e and 'item_body' not in e:
            parts.append(f'\\begin{{textblock}}\n{to_tex(e.get("body"), images)}\n\\end{{textblock}}\n')
            slot = None
            if it.get('slots'):
                k = it['slots']
                slot, alt, n = (f'Question {n}' if k == 1 else f'Questions {n}\u2013{n + k - 1}'), 0, n + k
            continue
        pts = it['points_possible']
        pts_txt = f'{pts:g} point' + ('' if pts == 1 else 's')
        if it.get('alternate') and slot:
            alt += 1
            label = f'{slot}, alternate {alt}'
        else:
            label, slot = f'Question {n}', None
            n += 1
        parts.append(f'\\section{{{label}: {title} ({pts_txt})}}\\headrule\n{question(e, images)}\n')
    parts.append('\\end{document}\n')
    return '\n'.join(parts)


def has_feedback(quiz_id):
    """True if any question in the exam has general or per-answer feedback."""
    def text(x):
        return re.sub(r'<[^>]+>|&nbsp;|\s', '', x or '')
    for it in exam_items(quiz_id):
        e = entry_of(it)
        if any(text(v) for v in (e.get('feedback') or {}).values()) or \
                any(text(v) for v in (e.get('answer_feedback') or {}).values()):
            return True
    return False


def render(quiz_id, source, title, out, blank=False, feedback=False, kind='exam', notice=''):
    """Write one PDF of a quiz (a New Quiz or a classic quiz, by assignment ID): its solution key
    (with feedback if `feedback`) or, if `blank`, the quiz as students saw it. Used for exams
    here and for New Quizzes by export_quizzes.py."""
    global QUIZ, SOURCE, KIND, TITLE, NOTICE, BLANK, FEEDBACK
    QUIZ, SOURCE, KIND, TITLE, NOTICE = quiz_id, source, kind, title, notice
    BLANK, FEEDBACK = blank, feedback and not blank
    with tempfile.TemporaryDirectory() as work:
        tex = build_tex(work)
        with open(os.path.join(work, 'FinalExamKey.tex'), 'w') as f:
            f.write(tex)
        for _ in range(2):
            r = subprocess.run(['lualatex', '-interaction=nonstopmode', '-halt-on-error', 'FinalExamKey.tex'],
                               cwd=work, capture_output=True, text=True)
            if r.returncode:
                sys.stdout.write(r.stdout[-3000:])
                raise SystemExit('lualatex failed')
        log = open(os.path.join(work, 'FinalExamKey.log'), errors='replace').read()
        for line in sorted(set(re.findall(r'Missing character[^\n]*', log))):
            print('warning:', line)
        if '--tex' in sys.argv:
            shutil.copy(os.path.join(work, 'FinalExamKey.tex'), HERE)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy(os.path.join(work, 'FinalExamKey.pdf'), out)
    print('wrote', os.path.abspath(out))


def build(exam, blank):
    """Write one PDF: the blank exam or the solution key of one exam."""
    stages = canvas.exams()[exam]
    source = f'{exam} Exam' + (' Stage 1' if len(stages) > 1 else '')
    feedback = False if blank else has_feedback(stages[0])
    folder = os.path.join(canvas.PACKET, 'Assessments', 'Exams')
    if blank:
        title = f'{canvas.LABEL} {exam} Exam ({TERM})'
        out = os.path.join(folder, f'{exam}_Exam.pdf')
    elif feedback:
        title = f'{canvas.LABEL} {exam} Exam ({TERM}): Questions, Answers, and Feedback'
        out = os.path.join(folder, f'{exam}_Exam_Solution_Key_with_Feedback.pdf')
    else:
        title = f'{canvas.LABEL} {exam} Exam ({TERM}): Questions and Answers'
        out = os.path.join(folder, f'{exam}_Exam_Solution_Key.pdf')
    render(stages[0], source, title, out, blank=blank, feedback=feedback, kind='exam',
           notice=canvas.COURSE_CFG.get('exam_key_notice', ''))
    # Only one key per exam: remove the other kind if an earlier run made it.
    if not blank:
        for other in (f'{exam}_Exam_Solution_Key.pdf', f'{exam}_Exam_Solution_Key_with_Feedback.pdf'):
            path = os.path.join(folder, other)
            if path != out and os.path.exists(path):
                os.remove(path)


def main():
    names = [a for a in sys.argv[1:] if not a.startswith('-')]
    if '--all' in sys.argv:
        for exam in canvas.exams():
            build(exam, False)
            build(exam, True)
    elif len(names) == 1 and names[0] in canvas.exams():
        build(names[0], '--blank' in sys.argv)
    else:
        raise SystemExit(f'usage: exam_key.py <exam> [--blank] [--tex] [--course DIR], or exam_key.py --all; '
                         f'exams in course.json: {", ".join(canvas.exams())}')


if __name__ == '__main__':
    main()
