# -*- coding: utf-8 -*-
"""便 RH0 の照合と集計(封 docs/REALDATA_RH0_SEAL_2026-12-01.md §3・§5・§6)。

使い方: python3 -I tally.py <RH0 の根> <選びの json> <席の数え json> <記録の path>
RD0 の tally_rd0.py(explore_copy/rd0 の写し。字を変えていない)を、会社の番号 61〜72 に替えて走らせ(RD2 の tally_rd2.py と同じ形)、
出た数に、選びの数え・席の数・予測の当たり外れを足して記録に書く。記録は数だけ(会社の名・コード・docID・file の名・値は書かない。
選んだ zip の sha256 は頭 12 字だけ)。
"""
import json
import os
import sys

ROOT, PICK, SEATS, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
HERE = os.path.dirname(os.path.abspath(__file__))
EXPLORE = os.path.join(HERE, "explore_copy")
RAW = os.path.join(ROOT, "work_tally", "tally_rd0_out.json")
os.makedirs(os.path.dirname(RAW), exist_ok=True)
sys.argv = ["", EXPLORE, ROOT, RAW]
sys.path.insert(0, os.path.join(EXPLORE, "rd0"))
import tally_rd0 as R  # noqa: E402  (sys.argv をそのまま読む)

NUMS = [str(i) for i in range(61, 73)]
R.NUMS = NUMS
R.tally.COMPANIES = NUMS
R.tally_sv10.NUMS = NUMS


def judge(g):
    have = g["正解の在る行"]
    right = g["正しい行"]
    ok_rows = g["正しい行(決めの行を除く)"]
    stop = g["そのうち S1〜S9 で止めた"]
    p = [
        ("RH0-1", "正解の在る行のうち 95% 以上を正しく答える", "%d / %d" % (right, have), have > 0 and right * 100 >= 95 * have),
        ("RH0-2", "資料に残る誤りは 2 以下", g["そのうち S1〜S9 を全部通った(資料に残る誤り)"],
         g["そのうち S1〜S9 を全部通った(資料に残る誤り)"] <= 2),
        ("RH0-3", "正しい行(決めの行を除く)のうち止めるのは 12% 以下", "%d / %d" % (stop, ok_rows), stop * 100 <= 12 * ok_rows),
        ("RH0-4", "聞く項目は 12 社で 20 以下", g["聞く項目"], g["聞く項目"] <= 20),
        ("RH0-5", "正解が無いのに答えて S1〜S9 を全部通った行は 3 以下", g["正解が無いのに答えた行のうち S1〜S9 を全部通った"],
         g["正解が無いのに答えた行のうち S1〜S9 を全部通った"] <= 3),
    ]
    return [{"番号": k, "予測": t, "出た": v, "判定": "当たり" if ok else "外れ"} for k, t, v, ok in p]


def main():
    R.main()
    g = json.load(open(RAW, encoding="utf-8"))
    pick = json.load(open(PICK, encoding="utf-8"))
    seats = json.load(open(SEATS, encoding="utf-8"))
    rec = {
        "便": "RH0(実物の有報の表と文だけから、席が資料の 16 項目を埋め、照合で止める)",
        "封": "docs/REALDATA_RH0_SEAL_2026-12-01.md",
        "選び": {"数え": pick["数え"], "zip の sha256 の頭 12 字": [r["sha256"][:12] for r in pick["選び"]]},
        "席": seats,
        "集計": g,
        "予測": judge(g),
    }
    with open(OUT, "w", encoding="utf-8") as fo:
        json.dump(rec, fo, ensure_ascii=False, indent=1)
        fo.write("\n")
    print(json.dumps(rec["予測"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
