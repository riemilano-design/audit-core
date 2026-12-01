# 便 DK0 の規則(試作)。説明資料の「項目の名の在る行」の数を、短信のサマリーの同じ項目の数と照らす。
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dk, xb
ITEMS = (("営業利益", ("営業利益",)), ("経常利益", ("経常利益",)), ("純利益", ("純利益", "中間利益", "四半期利益")), ("売上高", ("売上高", "売上収益", "営業収益")))
BAD = ("率", "比", "構成", "増減", "差", "進捗", "あたり", "当たり", "EPS", "ROE")
def lines(ws):
    """頁の語を行に分ける。語の縦の中心が、行の最初の語の高さの 0.4 倍以内なら同じ行。"""
    ws = sorted(ws, key=lambda w: ((w[1] + w[3]) / 2, w[0])); out = []
    for w in ws:
        c = (w[1] + w[3]) / 2
        if out and abs(c - out[-1][0]) <= 0.4 * out[-1][1]: out[-1][2].append(w)
        else: out.append([c, max(w[3] - w[1], 1.0), [w]])
    return [sorted(l[2], key=lambda w: w[0]) for l in out]
def item_of(t):
    hit = [k for k, ss in ITEMS if any(s in t for s in ss)]
    if len(hit) != 1 or any(b in t for b in BAD): return None
    return hit[0]
def judge(tok, vals, tol):
    """tok: dk.numtok の返り。vals: [(期, 円の値)]。返すのは ("合う", 期) / ("近い", 期, 単位) / ("他",)。"""
    key = (tok["int"], tok["dec"]); n = float(tok["int"] + ("." + tok["dec"] if tok["dec"] else ""))
    for per, v in vals:
        if key in dk.forms(v): return ("合う", per)
    for per, v in vals:
        for u, s, decs in dk.UNITS:
            if len(tok["dec"]) not in decs: continue
            x = abs(v) / s
            if x >= 100 and abs(n - x) / x <= tol: return ("近い", per, u)
    return ("他",)
def check(pdf, zp, tol=0.02):
    ref = collections.defaultdict(list)
    for k, per, v, src in xb.labeled(zp):
        if src == "sm" and k in dict(ITEMS) and per in ("当期", "前期", "予想") and (per, v) not in ref[k]: ref[k].append((per, v))
    rows = []
    for pi, ws in enumerate(dk.words(pdf)):
        for ln in lines(ws):
            its = [(i, item_of(w[4])) for i, w in enumerate(ln)]; its = [(i, k) for i, k in its if k]
            if len(set(k for _, k in its)) != 1: continue
            i0, k = its[0]
            if not ref[k]: continue
            for w in ln[i0 + 1:]:
                t = dk.numtok(w[4])
                if not t or t["pct"] or len(t["int"].lstrip("0")) + len(t["dec"]) < 3: continue
                rows.append((pi, k, judge(t, ref[k], tol)))
    return ref, rows
if __name__ == "__main__":
    ep, dkd, nums = sys.argv[1], sys.argv[2], sys.argv[3].split(","); tol = float(sys.argv[4]) if len(sys.argv) > 4 else 0.02
    T = collections.Counter()
    for n in nums:
        ref, rows = check(os.path.join(dkd, n, "deck.pdf"), os.path.join(ep, n, "jp.zip"), tol)
        c = collections.Counter(r[2][0] for r in rows)
        seen = set((r[1], r[2][1]) for r in rows if r[2][0] == "合う"); allf = set((k, p) for k, vs in ref.items() for p, _ in vs)
        cp = set((r[0], r[1]) for r in rows if r[2][0] == "近い")
        print(n, "合う", c["合う"], "近い", c["近い"], "他", c["他"], "見張りの下", len(seen & allf), "/", len(allf), "近いの頁×項目", len(cp))
        T.update(c); T["見"] += len(seen & allf); T["全"] += len(allf); T["本"] += 1 if c["近い"] else 0; T["組"] += len(cp)
    print(dict(T))
