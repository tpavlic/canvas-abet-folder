#!/usr/bin/env python3
"""Zip the course folder beside it, as the file to submit.

Removes .DS_Store files first and leaves out Office lock files (~$*). Like
every script, it uses the settings folder named by --course, or else the
current folder.
"""
import os
import subprocess

import abet_canvas as canvas


def main():
    if not os.path.isdir(canvas.PACKET):
        raise SystemExit(f'No course folder to zip: {canvas.PACKET} does not exist yet.')
    for top, _, files in os.walk(canvas.PACKET):
        if '.DS_Store' in files:
            os.remove(os.path.join(top, '.DS_Store'))
    out = canvas.PACKET + '.zip'
    if os.path.exists(out):
        os.remove(out)
    subprocess.run(['zip', '-r', '-q', '-X', os.path.basename(out), canvas.FOLDER, '-x', '*/~$*'],
                   cwd=canvas.ROOT, check=True)
    print(f'wrote {out} ({os.path.getsize(out) / 2**20:.1f} MB)')


if __name__ == '__main__':
    main()
