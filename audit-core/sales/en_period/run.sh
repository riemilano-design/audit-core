#!/bin/sh
# run.sh <harness.html> <dl の根> <番号の並び(カンマ区切り)> <出力>
C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; P="${TMPDIR:-/tmp}/chrome-ep0-$$"
"$C" --headless=new --disable-gpu --user-data-dir="$P" --allow-file-access-from-files --virtual-time-budget=600000 --dump-dom "file://$1#$2|$3" 2>/dev/null > "$4.dom"
rm -rf "$P"
python3 -I -c "
import sys,re,html
s=open(sys.argv[1],encoding='utf-8').read(); m=re.search(r'<pre id=\"out\">(.*?)</pre>',s,re.S)
open(sys.argv[2],'w',encoding='utf-8').write(html.unescape(m.group(1)) if m else '')
" "$4.dom" "$4"; rm -f "$4.dom"; wc -c "$4"
