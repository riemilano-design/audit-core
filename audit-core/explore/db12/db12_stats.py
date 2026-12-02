"""便 DB12: 席ごとの checker の数と、1 社 2 席の揺れを集める。checker(db12.py)の判定には触れない。

使い方: python3 -I db12_stats.py <作業 dir> <db12.py の dir> <template_re.py の dir> <業種,業種,...>
作業 dir には ans_S1・ans_S2(答え)・test_<席>.json と test_<席>_det.json(db9.py run の出力)・ledger/ が在ること。
"""
import json
import re
import sys
from pathlib import Path

W, D9, TR = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, D9)
sys.path.insert(0, TR)
import db12 as db9  # noqa: E402
import template_re  # noqa: E402

INDS = sys.argv[4].split(",")
SEATS = {"B": ["S1", "S2"]}


def norm(t):
    return t.replace("（", "(").replace("）", ")")


def seat_rows(seat):
    res = json.loads((W / f"test_{seat}.json").read_text())["rows"]
    out = {}
    for ind in INDS:
        r = res[ind]
        ss = json.loads((W / f"ans_{seat}" / f"{ind}_answer.json").read_text())["sentences"]
        L = db9.Ledger(json.loads((W / "ledger" / f"{ind}_L1.json").read_text()))
        db9.FYE = L.fye
        nums = [(s, x) for s in ss for x in s.get("numbers", [])]
        noper = 0
        for s in ss:
            if not s.get("numbers"):
                continue
            t = re.sub(r"(?<=\d)\s+(?=[年月])|(?<=[年月])\s+(?=\d)", "", db9.nf(s["text"]))
            if not db9.nearest_span(t) and not db9.nearest_year(t):
                noper += 1
        sw = r["swaps"]
        out[ind] = dict(
            tags=r["tags"], copy_ok=r["copy_ok"], over=r["over"], copy=r["copy"],
            col2=sw.get("形2 列ずらし", [0, 0]), row2=sw.get("形2 行ずらし", [0, 0]),
            col1=sw.get("形1 列ずらし", [0, 0]), row1=sw.get("形1 行ずらし", [0, 0]),
            seg2=sw.get("形2 区分", [0, 0]), seg1=sw.get("形1 区分", [0, 0]),
            verbatim=[sum(1 for s, x in nums if norm(x["item"]) in norm(s["text"])), len(nums)],
            noperiod=[noper, sum(1 for s in ss if s.get("numbers"))],
            diff_tags=sum(1 for s, x in nums if x["kind"] in ("増減", "増減率")),
            at_diff_tags=sum(1 for s, x in nums if x["kind"] in ("増減", "増減率") and x["span"] == "AT"),
            template=[sum(1 for s in ss if template_re.ok(s["text"])), len(ss)],
        )
    return out


def rate(a, b):
    return a / b if b else None


def main():
    seats = {s: seat_rows(s) for f in SEATS.values() for s in f}
    summary = {}
    for form, ss in SEATS.items():
        tot = lambda k, i: sum(seats[s][ind][k][i] for s in ss for ind in INDS)
        over = [sum(seats[s][ind]["over"] for s in ss for ind in INDS), sum(seats[s][ind]["copy_ok"] for s in ss for ind in INDS)]
        spreads_over, spreads_col = {}, {}
        for ind in INDS:
            ro = [rate(seats[s][ind]["over"], seats[s][ind]["copy_ok"]) for s in ss]
            rc = [rate(*seats[s][ind]["col2"]) for s in ss]
            ro = [x for x in ro if x is not None]
            rc = [x for x in rc if x is not None]
            spreads_over[ind] = round(100 * (max(ro) - min(ro)), 1) if ro else None
            spreads_col[ind] = round(100 * (max(rc) - min(rc)), 1) if rc else None
        so = [v for v in spreads_over.values() if v is not None]
        sc = [v for v in spreads_col.values() if v is not None]
        summary[form] = dict(
            止めすぎ=over,
            形2列=[tot("col2", 0), tot("col2", 1)], 形2行=[tot("row2", 0), tot("row2", 1)],
            形1列=[tot("col1", 0), tot("col1", 1)], 形1行=[tot("row1", 0), tot("row1", 1)],
            形1区分=[tot("seg1", 0), tot("seg1", 1)], 形2区分=[tot("seg2", 0), tot("seg2", 1)],
            写し=[tot("copy", 0), tot("copy", 1)],
            項目名を台帳の字のまま=[tot("verbatim", 0), tot("verbatim", 1)],
            期の言葉の無い文=[tot("noperiod", 0), tot("noperiod", 1)],
            型を守った文=[tot("template", 0), tot("template", 1)],
            増減の札=sum(seats[s][ind]["diff_tags"] for s in ss for ind in INDS),
            月末の増減の札=sum(seats[s][ind]["at_diff_tags"] for s in ss for ind in INDS),
            止めすぎの率の幅_社ごと=spreads_over,
            止めすぎの率の幅_平均=round(sum(so) / len(so), 2) if so else None,
            止めすぎの率の幅_最大=max(so) if so else None,
            形2列を止めた率の幅_社ごと=spreads_col,
            形2列を止めた率の幅_平均=round(sum(sc) / len(sc), 2) if sc else None,
            形2列を止めた率の幅_最大=max(sc) if sc else None,
        )
    print(json.dumps(dict(summary=summary, seats=seats), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
