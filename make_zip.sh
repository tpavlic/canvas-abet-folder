#!/bin/sh
# Rebuild the ABET course-folder zip beside the folder (names come from abet_canvas.py).
# Removes .DS_Store files and leaves out Word lock files (~$*).
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE" && python3 -c 'import abet_canvas as c; print(c.ROOT)') || exit 1
F=$(cd "$HERE" && python3 -c 'import abet_canvas as c; print(c.FOLDER)') || exit 1
cd "$ROOT" || exit 1
find "$F" -name .DS_Store -delete
rm -f "$F.zip"
zip -r -q -X "$F.zip" "$F" -x '*/~$*'
ls -l "$F.zip"
