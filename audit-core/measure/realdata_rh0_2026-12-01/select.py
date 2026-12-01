# -*- coding: utf-8 -*-
"""便 RH0 の会社の選び(封 docs/REALDATA_RH0_SEAL_2026-12-01.md §1)。

使い方: python3 -I select.py <audit-core の folder> <選びを書く json の path>
書くのは [{"番号": "61", "sha256": ..., "path": ...}, ...](12 社)と、除外ごとの数。
path は手元の cache の path で、会社の名・コードは書かない。この json は repo の外(scratchpad)に置く。
zip は信頼しない data: 読むだけで、中の物は走らせない。engine は load_instance を読むだけに使う。
"""
import collections
import hashlib
import json
import os
import re
import sys
import zipfile

AC, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, AC)
from adapters.xbrl.instance import load_instance  # noqa: E402

CACHE = os.path.expanduser("~/.cache/audit-core")
SUBS = ("edinet", "edinet-fresh-2026-10-21", "edinet-prior-2026-11-02")
N = 12
FIRST = 61


DEI_RE = re.compile(r'name="jpdei_cor:EDINETCodeDEI"[^>]*>\s*(?:<[^>]+>\s*)*([A-Z]\d{5})')


def dei_filer(p):
    """DEI の EDINETCodeDEI(load_instance は字の fact を持たないので、PublicDoc の htm の字から読む)。"""
    z = zipfile.ZipFile(p)
    for n in sorted(z.namelist()):
        if n.startswith("XBRL/PublicDoc/") and n.endswith(".htm"):
            m = DEI_RE.search(z.read(n).decode("utf-8", "ignore"))
            if m:
                return m.group(1)
    return None


def main():
    used = {r["有報の ZIP の sha256"] for r in
            json.load(open(os.path.join(AC, "fixtures/xbrl/tanshin/fetched_2026-11-09.json"), encoding="utf-8"))["行"]}
    pool = {}
    for sub in SUBS:
        for f in sorted(os.listdir(os.path.join(CACHE, sub))):
            p = os.path.join(CACHE, sub, f)
            if not f.endswith(".zip"):
                continue
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            pool.setdefault(h, p)
    c = collections.Counter()
    c["候補(重ねを除いた zip)"] = len(pool)
    picked, filers = [], set()
    for h in sorted(pool):
        if len(picked) == N:
            break
        p = pool[h]
        try:
            names = zipfile.ZipFile(p).namelist()
        except zipfile.BadZipFile:
            c["(a) 有報でない(zip が読めない)"] += 1
            continue
        if not any(n.startswith("XBRL/PublicDoc/") and "-asr-" in n and n.endswith(".htm") for n in names):
            c["(a) 有報でない"] += 1
            continue
        if not any(n.startswith("XBRL/PublicDoc/") and "-asr-" in n and n.endswith(".htm")
                   and re.search(r"_header_jpcrp\d*-asr|/\d{7}_\d{2}_jpcrp|jpcrp\d{6}-asr", n) for n in names):
            c["(f) 様式が jpcrp でない有報(特定有価証券など)"] += 1
            continue
        if h in used:
            c["(b) RD0〜RD2 で使った"] += 1
            continue
        try:
            inst = load_instance(open(p, "rb").read())
        except Exception:  # noqa: BLE001 ― 読めない書類は (c) として数えて飛ばす
            c["(c) load_instance で読めない"] += 1
            continue
        facts = inst["facts"]
        if any((f["name"] or "").startswith("jpigp_cor:") for f in facts):
            c["(d) 日本基準でない"] += 1
            continue
        filer = dei_filer(p)
        if filer is None or filer in filers:
            c["(e) 同じ提出者の 2 つ目以降(または提出者が読めない)"] += 1
            continue
        filers.add(filer)
        picked.append({"番号": str(FIRST + len(picked)), "sha256": h, "path": p})
    c["選んだ"] = len(picked)
    with open(OUT, "w", encoding="utf-8") as fo:
        json.dump({"選び": picked, "数え": dict(c)}, fo, ensure_ascii=False, indent=1)
    print(json.dumps(dict(c), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
