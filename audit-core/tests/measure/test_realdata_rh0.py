# -*- coding: utf-8 -*-
u"""結果の門: 便 RH0(封 docs/REALDATA_RH0_SEAL_2026-12-01.md・結果 docs/REALDATA_RH0_RESULT_2026-12-01.md)。

追跡されている記録 2 つ(fixtures/realdata/rh0_2026-12-01.json・rh0_stops_2026-12-01.json)と結果の文書だけを読む(席の出力・書類の置き場は読まない)。
 a 予測 RH0-1〜5 の当たり外れを、記録の集計の数から封 §6 の境で決め直し、記録の「予測」と合う
 b 2 つの記録が互いに合う(止めた 38 の内訳の和・理由ごとの和・聞く項目の和・違う行の数)
 c 結果の文書の §1〜§4 の行を記録から組み直し、文書と行ごとに一致する(数を 1 つ変えると赤)
 d 記録に会社の名・コードの形が無い(EDINET コード・docID の形・6 桁より長い数)
検査は「問題の一覧を返す関数」。実物で空、MUTATIONS の変異で空でない(test_mutations_turn_red)。
"""
import copy
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RECORD = os.path.join(ROOT, "fixtures/realdata/rh0_2026-12-01.json")
STOPS = os.path.join(ROOT, "fixtures/realdata/rh0_stops_2026-12-01.json")
DOC = os.path.join(ROOT, "docs/REALDATA_RH0_RESULT_2026-12-01.md")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f) if p.endswith(".json") else f.read()


def ctx():
    return {"rec": load(RECORD), "stops": load(STOPS), "doc": load(DOC)}


def judge(g):
    u"""封 §6 の境(整数で比べる)。"""
    have, right = g["正解の在る行"], g["正しい行"]
    ok_rows, stop = g["正しい行(決めの行を除く)"], g["そのうち S1〜S9 で止めた"]
    left = g["そのうち S1〜S9 を全部通った(資料に残る誤り)"]
    noans = g["正解が無いのに答えた行のうち S1〜S9 を全部通った"]
    return [
        ("RH0-1", "正解の在る行のうち 95% 以上を正しく答える", "%d / %d" % (right, have), have > 0 and right * 100 >= 95 * have),
        ("RH0-2", "資料に残る誤りは 2 以下", left, left <= 2),
        ("RH0-3", "正しい行(決めの行を除く)のうち止めるのは 12% 以下", "%d / %d" % (stop, ok_rows), stop * 100 <= 12 * ok_rows),
        ("RH0-4", "聞く項目は 12 社で 20 以下", g["聞く項目"], g["聞く項目"] <= 20),
        ("RH0-5", "正解が無いのに答えて S1〜S9 を全部通った行は 3 以下", noans, noans <= 3),
    ]


def check_predictions(c):
    errs = []
    want = [{"番号": k, "予測": t, "出た": v, "判定": "当たり" if ok else "外れ"} for k, t, v, ok in judge(c["rec"]["集計"])]
    if want != c["rec"]["予測"]:
        errs.append("予測の当たり外れが集計から決め直した物と違う")
    return errs


def check_records_agree(c):
    g, s = c["rec"]["集計"], c["stops"]
    errs = []
    if sum(r["行"] for r in s["社と理由"]) != s["合計"] or sum(r["行"] for r in s["項目と理由"]) != s["合計"]:
        errs.append("内訳の和が合計と違う")
    if s["合計"] != g["そのうち S1〜S9 で止めた"]:
        errs.append("内訳の合計が集計の止めた数と違う")
    by_reason = {}
    for r in s["社と理由"]:
        by_reason[r["理由"]] = by_reason.get(r["理由"], 0) + r["行"]
    if by_reason != g["正しい行を止めた理由"]:
        errs.append("理由ごとの数が集計と違う")
    if sum(r["社"] for r in s["聞く項目の項目ごと"]) != g["聞く項目"]:
        errs.append("聞く項目の和が集計と違う")
    if len(s["違う行(決めの行を除く)"]) != g["違う行(決めの行を除く)"]:
        errs.append("違う行の数が集計と違う")
    if sum(r["理由"] == "通った" for r in s["違う行(決めの行を除く)"]) != g["そのうち S1〜S9 を全部通った(資料に残る誤り)"]:
        errs.append("通った違う行の数が集計と違う")
    return errs


def section(doc, head):
    m = re.search(r"^## %s\..*?\n(.*?)(?=^## |\Z)" % re.escape(head), doc, re.S | re.M)
    return [l for l in (m.group(1) if m else "").split("\n") if l.strip()]


def render(c):
    u"""記録から §1〜§4 の行を組み直す(§3・§4 の「読み」の字は記録に縛れる数だけ組む)。"""
    g, s, pick = c["rec"]["集計"], c["stops"], c["rec"]["選び"]["数え"]
    s1 = ["| 番号 | 予測 | 出た | 判定 |", "|---|---|---|---|"]
    s1 += ["| %s | %s | %s | %s |" % (p["番号"], p["予測"], p["出た"], p["判定"]) for p in c["rec"]["予測"]]
    zero = [k for k in ("(a)", "(c)", "(d)", "(e)") if not any(x.startswith(k) for x in pick)]
    s2 = [
        "- 会社 %d・行 %d・正解の在る行 %d。" % (g["会社"], g["行"], g["正解の在る行"]),
        "- 正しい行 %d・違う行 %d・正解が在るのに無いと答えた %d・正解が無いのに答えた %d・無いと答えて正解も無い %d。" % (
            g["正しい行"], g["違う行"], g["正解が在るのに無いと答えた"], g["正解が無いのに答えた"], g["無いと答えて正解も無い"]),
        "- 正しい行(決めの行を除く) %d、そのうち S1〜S9 で止めた %d。" % (g["正しい行(決めの行を除く)"], g["そのうち S1〜S9 で止めた"]),
        "- 違う行(決めの行を除く) %d、そのうち S1〜S9 を全部通った(資料に残る誤り) %d。" % (
            g["違う行(決めの行を除く)"], g["そのうち S1〜S9 を全部通った(資料に残る誤り)"]),
        "- 決めの行で値の在る行 %d、そのうち止めた %d。" % (g["決めの行で値の在る行"], g["決めの行を S1〜S9 で止めた"]),
        "- 違う行のうち単体か前期の値に当たる %d。" % g["違う行のうち単体か前期の値に当たる"],
        "- 聞く項目 %d。" % g["聞く項目"],
        "- 選び: 候補 %d・(f) で除いた %d・(b) で除いた %d・選んだ %d(%s は 0)。" % (
            pick["候補(重ねを除いた zip)"], pick.get("(f) 様式が jpcrp でない有報(特定有価証券など)", 0),
            pick.get("(b) RD0〜RD2 で使った", 0), pick["選んだ"], "".join(zero)),
    ]
    reasons = sorted(g["正しい行を止めた理由"].items(), key=lambda x: (-x[1], x[0]))
    per = s["S2・S3 の期の札"]
    slip = sum(r["行"] for r in per)
    rest = s["合計"] - slip
    other = [(w, c_) for w, c_ in reasons if w not in ("S2", "S3")]
    co = {r["社"]: r for r in per}
    names = {"S9": "聞く項目で止めた", "S8": "紛れの印", "S6": "範囲"}
    s2b = [r for r in per if r["理由"] == "S2" and r["札"] == "札なし"]
    s3t = [r for r in per if r["理由"] == "S3" and r["札"] == "時点"]
    asks = "・".join("%s %d 社" % (r["項目"], r["社"]) for r in sorted(s["聞く項目の項目ごと"], key=lambda r: -r["社"]))
    top = max(s["聞く項目の項目ごと"], key=lambda r: r["社"])
    s3 = [
        "- 理由ごと: %s。" % "・".join("%s %d" % (w, n) for w, n in reasons),
        "- **%d のうち %d は %d 社の、表 1 つの期の札の付け違い**(保存の席の札)。社 %s と社 %s は貸借の表の列に期の札が無く(S2)、%d 行ずつ止めた。"
        "社 %s は損益の表に「時点」の札が付き(S3)、%d 行を止めた。値はどれも正しい。" % (
            s["合計"], slip, len(co), s2b[0]["社"], s2b[1]["社"], s2b[0]["行"], s3t[0]["社"], s3t[0]["行"]),
        "- 残りの %d は %s。" % (rest, "・".join("%s %d(%s)" % (w, n, names[w]) for w, n in other)),
        "- 聞く %d の項目ごと: %s。項目の席は%sを %d 社のうち %d 社で聞いた。読み(記録に欄は無い): 1 年内返済予定を含むかで値が変わる表が多いため。" % (
            g["聞く項目"], asks, top["項目"].split("_")[0], g["会社"], top["社"]),
        "- 読み(予測の判定は変えない): 期の札の付け違い %d つが無ければ止めすぎは %d / %d で、12%% の内に入る。外れの主因は照合の規則ではなく、"
        "保存の席が表 1 つに付ける期の札。封 §6 の外れ方の見立ては RH0-1・RH0-2 に付けた物で、RH0-3 には事前の見立てが無かった。" % (
            len(per), rest, g["正しい行(決めの行を除く)"]),
    ]
    w = s["違う行(決めの行を除く)"]
    s4 = ["- 社 %s の%s。%s(紛れの印)で止めたので、資料には残らない。%s" % (
        w[0]["社"], w[0]["項目"], w[0]["理由"], "同じ社で項目の席もこの項目を聞いた。" if w[0]["聞いた"] else "")] if len(w) == 1 else []
    return {"1": s1, "2": s2, "3": s3, "4": s4}, rest * 100 <= 12 * g["正しい行(決めの行を除く)"]


def check_doc(c):
    errs = []
    want, _ = render(c)
    for k, lines in want.items():
        got = section(c["doc"], k)
        if k == "4":
            got = got[:len(lines)]
        if got != lines:
            errs.append("文書 §%s が記録から組み直した行と違う" % k)
    lose = [p["番号"] for p in c["rec"]["予測"] if p["判定"] == "外れ"]
    for k in lose:
        p = [x for x in c["rec"]["予測"] if x["番号"] == k][0]
        if ("予測 %s" % k) not in c["doc"].split("## 1.")[0] or p["出た"] not in c["doc"].split("## 1.")[0]:
            errs.append("外れ %s を文書の頭に書いていない" % k)
    return errs


def check_no_names(c):
    errs = []
    for name in ("rec", "stops"):
        o = copy.deepcopy(c[name])
        o.get("選び", {}).pop("zip の sha256 の頭 12 字", None)  # 16 進の頭 12 字は数字が続きうるので外して見る
        t = json.dumps(o, ensure_ascii=False)
        if re.search(r"\b[EG]\d{5}\b", t) or re.search(r"\bS1[0-9A-Z]{6}\b", t) or re.search(r"\d{7,}", t):
            errs.append("記録 %s にコード・docID・長い数の形が在る" % name)
    return errs


CHECKS = (check_predictions, check_records_agree, check_doc, check_no_names)


def problems(c):
    out = []
    for f in CHECKS:
        try:
            out += f(c)
        except (KeyError, IndexError, ValueError, TypeError) as e:
            out.append("%s で読めない: %r" % (f.__name__, e))
    return out


def _set(path, v):
    def m(c):
        o = c
        for k in path[:-1]:
            o = o[k]
        o[path[-1]] = v
    return m


def _doc(old, new):
    def m(c):
        assert old in c["doc"], old
        c["doc"] = c["doc"].replace(old, new, 1)
    return m


MUTATIONS = [
    ("記録の正しい行を 1 減らす", _set(["rec", "集計", "正しい行"], 184)),
    ("記録の止めた数を 1 減らす", _set(["rec", "集計", "そのうち S1〜S9 で止めた"], 37)),
    ("記録の聞く項目を 21 に", _set(["rec", "集計", "聞く項目"], 21)),
    ("記録の予測の判定を当たりに", _set(["rec", "予測", 2, "判定"], "当たり")),
    ("内訳の合計を変える", _set(["stops", "合計"], 39)),
    ("内訳の社の行を変える", _set(["stops", "社と理由", 0, "行"], 6)),
    ("記録に EDINET コードの形", _set(["rec", "席", "注"], "E12345")),
    ("文書 §1 の出たを変える", _doc("| 185 / 186 |", "| 186 / 186 |")),
    ("文書 §2 の数を変える", _doc("無いと答えて正解も無い 6。", "無いと答えて正解も無い 5。")),
    ("文書 §3 の数を変える", _doc("残りの 17 は", "残りの 16 は")),
    ("文書 §3 の理由の数を変える", _doc("S2 14・", "S2 13・")),
    ("文書 §4 の社を変える", _doc("社 69 の", "社 68 の")),
    ("文書 §2 の選びの数を変える", _doc("(f) で除いた 17", "(f) で除いた 16")),
    ("内訳の社の番号を変える", _set(["stops", "S2・S3 の期の札", 0, "社"], "63")),
    ("文書の頭の負けを消す", _doc("予測 RH0-3", "予測")),
]


class RH0Gate(unittest.TestCase):
    def test_real_is_clean(self):
        self.assertEqual(problems(ctx()), [])

    def test_mutations_turn_red(self):
        base = ctx()
        for name, mut in MUTATIONS:
            c = copy.deepcopy(base)
            mut(c)
            self.assertNotEqual(problems(c), [], name)

    def test_reading_without_slips_is_within_bound(self):
        u"""§3 の読み「付け違いが無ければ 12% の内」が記録の数で成り立つ。"""
        self.assertTrue(render(ctx())[1])


if __name__ == "__main__":
    unittest.main()
