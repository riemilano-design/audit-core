# -*- coding: utf-8 -*-
"""便 RH0 の止めすぎの内訳(結果の文書 docs/REALDATA_RH0_RESULT_2026-12-01.md §3 の出どころ)。

使い方: python3 -I stops.py <RH0 の根> <記録の path>
tally.py の後に走らせる。tally_rd0.py(explore_copy/rd0 の写し)の main を同じ設定で走らせ直して流れの元を整え、
正しい行(決めの行を除く)のうち S1〜S9 で止めた行を、会社の番号と理由・項目と理由・止めた行の期の札の形で数える。聞く項目を項目ごとに数える(社の数)。
違う行(決めの行を除く)は、社の番号・項目・止めた理由(通ったなら「通った」)・聞いた項目かを書く。
数え方は tally_rd0.py の main の行ごとの判定と同じ(S1〜S8 は tally_sv2.judge、通った行で聞く項目なら S9)。
記録は数だけ(会社は 61〜72 の番号。名・コード・file の名・値は書かない)。
"""
import collections
import json
import os
import sys

ROOT, OUT = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
EXPLORE = os.path.join(HERE, "explore_copy")
sys.argv = ["", EXPLORE, ROOT, os.devnull]
sys.path.insert(0, os.path.join(EXPLORE, "rd0"))
import tally_rd0 as R  # noqa: E402

NUMS = [str(i) for i in range(61, 73)]
R.NUMS = NUMS
R.tally.COMPANIES = NUMS
R.tally_sv10.NUMS = NUMS


def period_form(co, src):
    """止めた行の出どころの期の札の形: 札なし・時点・期間・その他。"""
    forms = []
    for s in src:
        p = co.label(s).get("期")
        forms.append("札なし" if p is None else (p.get("種類") if isinstance(p, dict) else "その他"))
    return "・".join(sorted(set(forms)))


def main():
    R.main()  # tally.py と同じ流れの元(r1/conv・r4/merged)を作る
    V, tally_sv10, tally_sv2 = R.V, R.tally_sv10, R.tally_sv2
    conv = os.path.join(ROOT, "r1", "conv")
    by_co, by_item, by_period, asked = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    wrong = []
    for n in NUMS:
        co = V.SetCompany(conv, n)
        marks = tally_sv10.load(os.path.join(ROOT, "r4", "merged", "out" + n, "紛れ.json"))["印"]
        ask = tally_sv10.ask_set(n) & set(R.SCOPE)
        decide = {x["項目"] for x in co.trap.get("決め", [])}
        asked.update(ask)
        for item in R.SCOPE:
            a = co.answers.get(item) or {}
            v, src = a.get("値"), a.get("出どころ") or []
            gold = co.gold[item]
            if v is None or gold is None or item in decide:
                continue
            w = tally_sv2.judge(co, marks, item, v, src)
            if w is None and item in ask:
                w = "S9"
            if v != gold:
                wrong.append({"社": n, "項目": item, "理由": w or "通った", "聞いた": item in ask})
                continue
            if w is None:
                continue
            by_co[(n, w)] += 1
            by_item[(item, w)] += 1
            if w in ("S2", "S3"):
                by_period[(n, w, period_form(co, src))] += 1
    rec = {
        "便": "RH0 の止めすぎの内訳",
        "社と理由": [{"社": n, "理由": w, "行": c} for (n, w), c in sorted(by_co.items())],
        "項目と理由": [{"項目": i, "理由": w, "行": c} for (i, w), c in sorted(by_item.items(), key=lambda x: (R.SCOPE.index(x[0][0]), x[0][1]))],
        "S2・S3 の期の札": [{"社": n, "理由": w, "札": f, "行": c} for (n, w, f), c in sorted(by_period.items())],
        "聞く項目の項目ごと": [{"項目": i, "社": asked[i]} for i in R.SCOPE if asked[i]],
        "違う行(決めの行を除く)": wrong,
        "合計": sum(by_co.values()),
    }
    with open(OUT, "w", encoding="utf-8") as fo:
        json.dump(rec, fo, ensure_ascii=False, indent=1)
        fo.write("\n")
    print(json.dumps(rec, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
