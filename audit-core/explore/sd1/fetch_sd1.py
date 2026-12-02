"""便 SD1: 選んだ社の最新の有報(docTypeCode 120)の XBRL の zip を EDINET API v2 から取る。

使い方: EDINET_API_KEY は環境変数で渡す(値を読まない・印字しない・記録しない)。
    python3 -I fetch_sd1.py <対象の json(業種→E の番号。scratchpad)> <保存先> <対応の json(scratchpad)>
URL は印字しない。社の名・E の番号・docID は repo に書かない。
"""
import datetime
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://api.edinet-fsa.go.jp/api/v2"


def get(path, params):
    key = os.environ["EDINET_API_KEY"]
    q = "&".join(f"{k}={v}" for k, v in params.items())
    req = urllib.request.Request(f"{BASE}/{path}?{q}&Subscription-Key={key}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except Exception as e:
        raise RuntimeError(f"取れない: {type(e).__name__}") from None


def main(targets_path, out_dir, map_path):
    targets = json.loads(Path(targets_path).read_text())
    want = {e: k for k, e in targets.items()}
    found = {}
    d = datetime.date(2026, 6, 10)
    while d <= datetime.date(2026, 7, 15):
        res = json.loads(get("documents.json", {"date": d.isoformat(), "type": 2}))
        for r in res.get("results") or []:
            if r.get("edinetCode") in want and r.get("docTypeCode") == "120" and r.get("xbrlFlag") == "1":
                found[r["edinetCode"]] = dict(docID=r["docID"], period=r.get("periodEnd"), filer=r.get("filerName"))
        d += datetime.timedelta(days=1)
        time.sleep(0.5)
    out = Path(out_dir)
    for e, v in found.items():
        z = get(f"documents/{v['docID']}", {"type": 1})
        (out / f"{want[e]}.zip").write_bytes(z)
        v["bytes"] = len(z)
    Path(map_path).write_text(json.dumps(found, ensure_ascii=False, indent=1))
    print({want[e]: (v["period"], v["bytes"]) for e, v in found.items()}, "取れない業種:", [k for k, e in targets.items() if e not in found])


if __name__ == "__main__":
    main(*sys.argv[1:4])
