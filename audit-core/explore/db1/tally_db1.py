"""便 DB1: 取り違えの止めた数を、元から「人に聞く」に回った札を除いて数え直す(監査の指摘 1)。規則の file ではない。

元から旗の付いた札に作った取り違えは、移した先と関係なく旗が付くので、止めた数に入れない。
使い方: python3 -I tally_db1.py <詳細の json(db1.py run の 5 つ目の出力)>
"""
import json
import sys

d = json.load(open(sys.argv[1]))
agg_all, agg_clean, excluded = {}, {}, {}
for ind, v in d.items():
    flagged = {(a["s"], a["n"]) for a in v["ask"]}
    for w in v["swaps"]:
        k = w["kind"]
        a = agg_all.setdefault(k, [0, 0])
        a[0] += w["caught"]
        a[1] += 1
        if (w["s"], w["n"]) in flagged:
            excluded[k] = excluded.get(k, 0) + 1
            continue
        c = agg_clean.setdefault(k, [0, 0])
        c[0] += w["caught"]
        c[1] += 1
print(json.dumps(dict(元の数え方=agg_all, 元から旗の札を除く=agg_clean, 除いた数=excluded), ensure_ascii=False))
