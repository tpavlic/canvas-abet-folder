"""Render Canvas HTML to PDF with headless Chrome (read-only on Canvas).

Images that point at Canvas are fetched with the API token and inlined as
data URIs, so the PDF does not depend on a Canvas session.
"""
import base64
import html
import mimetypes
import os
import re
import subprocess
import tempfile
import urllib.request

import abet_canvas as canvas

CHROME = os.environ.get('CHROME') or canvas.COURSE_CFG.get('chrome') or \
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
CSS = """
body { font-family: "Helvetica Neue", Arial, sans-serif; font-size: 11pt; line-height: 1.35; margin: 0; }
h1 { font-size: 16pt; margin: 0 0 4pt 0; }
h2 { font-size: 13pt; border-bottom: 1px solid #888; padding-bottom: 2pt; margin-top: 14pt; }
h3 { font-size: 11.5pt; margin: 10pt 0 3pt 0; }
.meta { color: #444; margin-bottom: 8pt; }
table { border-collapse: collapse; margin: 4pt 0; }
td, th { border: 1px solid #999; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #eee; }
img { max-width: 100%; }
.q { break-inside: avoid; border: 1px solid #ccc; border-radius: 4px; padding: 6pt 8pt; margin: 8pt 0; }
.ans { margin: 2pt 0 2pt 1.2em; }
.correct { background: #dff3df; font-weight: bold; }
.fb { background: #e8f0fb; border-left: 3px solid #3b6fb6; padding: 3pt 6pt; margin: 4pt 0; }
.comment { background: #f6f6f6; border-left: 3px solid #777; padding: 3pt 6pt; margin: 4pt 0; white-space: pre-wrap; }
.small { font-size: 9.5pt; color: #444; }
"""


def _inline(m):
    src = html.unescape(m.group(2))
    url = src
    if url.startswith('/'):
        url = canvas.HOST + url
    if not url.startswith(canvas.HOST) and 'instructure' not in url and 'inscloudgate' not in url:
        return m.group(0)
    try:
        req = urllib.request.Request(url, headers=canvas.HDR)
        with canvas._open(req, 60) as r:
            data = r.read()
            ctype = r.headers.get_content_type()
    except Exception as e:
        print(f'warning: image not inlined ({e}): {url[:120]}')
        return m.group(0)
    if not ctype.startswith('image/'):
        ctype = mimetypes.guess_type(url)[0] or 'image/png'
    return f'{m.group(1)}data:{ctype};base64,{base64.b64encode(data).decode()}{m.group(3)}'


def inline_images(fragment):
    return re.sub(r'(<img[^>]*?\ssrc=")([^"]+)(")', _inline, fragment or '')


def page(title, body):
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}</style></head><body>{body}</body></html>')


def to_pdf(title, body, out):
    """Write the HTML body (with Canvas images inlined) to the PDF path out."""
    doc = page(title, inline_images(body))
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, 'page.html')
        with open(src, 'w') as f:
            f.write(doc)
        subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
                        '--generate-pdf-document-outline', f'--user-data-dir={d}/prof',
                        f'--print-to-pdf={out}', 'file://' + src],
                       check=True, capture_output=True, timeout=180)
    return out
