# 便 DK0 の測り。使い方: python3 -I measure.py <短信の置き場> <説明資料の置き場> <組の番号,..> <記録の出し先.json>
# 記録には数と組の番号だけを書く(会社の名・コード・値・字は書かない)。
import sys, os, re, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dk, xb, rule
TOL = 0.02
def toks_of(ln, i0):
    out = []
    for w in ln[i0 + 1:]:
        t = dk.numtok(w[4])
        if not t or t["pct"] or len(t["int"].lstrip("0")) + len(t["dec"]) < 3: continue
        out.append(t)
    return out
def line_verdict(js):
    """行の判定。合う期が 1 つ以上在り、合う期に無い期に「近い」数が在れば候補。"""
    ok = set(j[1] for j in js if j[0] == "合う"); near = set(j[1] for j in js if j[0] == "近い") - ok
    return "候補" if (ok and near) else "合う" if ok else "近いだけ" if near else "当たりなし"
def alter(t, how):
    s = t["int"] + t["dec"]
    if how == "A": s2 = s[:-1] + str((int(s[-1]) + 1) % 10)            # 末の桁を 1 つ変える
    elif how == "B":                                                     # 末の 2 桁を入れ替える
        if s[-1] == s[-2]: return None
        s2 = s[:-2] + s[-1] + s[-2]
    else: s2 = str(int(s[0]) % 9 + 1) + s[1:]                            # C: 頭の桁を変える
    d = len(t["dec"]); t2 = dict(t); t2["int"] = s2[:len(s2) - d] if d else s2; t2["dec"] = s2[len(s2) - d:] if d else ""
    return t2
def one(pdf, zp):
    ref = collections.defaultdict(list)
    for k, per, v, src in xb.labeled(zp):
        if src == "sm" and k in dict(rule.ITEMS) and per in ("当期", "前期", "予想") and (per, v) not in ref[k]: ref[k].append((per, v))
    R = {"頁": 0, "語": 0, "行": collections.Counter(), "相手の数": sum(len(v) for v in ref.values()), "見張りの下": 0, "候補の頁": [], "注入": collections.defaultdict(lambda: [0, 0])}
    seen = set(); pages = dk.words(pdf); R["頁"] = len(pages); R["語"] = sum(len(p) for p in pages)
    for pi, ws in enumerate(pages):
        for ln in rule.lines(ws):
            its = [(i, rule.item_of(w[4])) for i, w in enumerate(ln)]; its = [(i, k) for i, k in its if k]
            if len(set(k for _, k in its)) != 1: continue
            i0, k = its[0]
            if not ref[k]: continue
            ts = toks_of(ln, i0); js = [rule.judge(t, ref[k], TOL) for t in ts]; v0 = line_verdict(js)
            R["行"][v0] += 1
            for j in js:
                if j[0] == "合う": seen.add((k, j[1]))
            if v0 == "候補": R["候補の頁"].append(pi + 1)
            if v0 != "合う": continue
            nper = len(set(j[1] for j in js if j[0] == "合う"))
            for i, j in enumerate(js):
                if j[0] != "合う": continue
                for how in "ABC":
                    t2 = alter(ts[i], how)
                    if t2 is None: continue
                    js2 = list(js); js2[i] = rule.judge(t2, ref[k], TOL)
                    key = how + ("・合う期が 2 つ以上の行" if nper >= 2 else "・合う期が 1 つの行")
                    R["注入"][key][1] += 1; R["注入"][key][0] += 1 if line_verdict(js2) == "候補" else 0
    R["見張りの下"] = len(seen); R["行"] = dict(R["行"]); R["注入"] = dict(R["注入"]); R["候補の頁"] = sorted(set(R["候補の頁"]))
    return R
if __name__ == "__main__":
    ep, dkd, nums, outp = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4]
    rec = {"tol": TOL, "組": {}}; T = collections.Counter(); INJ = collections.defaultdict(lambda: [0, 0])
    for n in nums:
        try: r = one(os.path.join(dkd, n, "deck.pdf"), os.path.join(ep, n, "jp.zip"))
        except Exception as e: rec["組"][n] = {"読めない": type(e).__name__}; T["読めない本"] += 1; continue
        rec["組"][n] = r
        for k, v in r["行"].items(): T["行・" + k] += v
        T["相手の数"] += r["相手の数"]; T["見張りの下"] += r["見張りの下"]; T["候補の本"] += 1 if r["候補の頁"] else 0
        T["合う行が 0 の本"] += 1 if not r["行"].get("合う") and not r["行"].get("候補") else 0; T["語が 0 の本"] += 1 if r["語"] == 0 else 0
        for k, (a, b) in r["注入"].items(): INJ[k][0] += a; INJ[k][1] += b
    rec["計"] = dict(T); rec["注入の計"] = {k: v for k, v in sorted(INJ.items())}; rec["本"] = len(nums)
    json.dump(rec, open(outp, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"計": rec["計"], "注入の計": rec["注入の計"], "本": rec["本"]}, ensure_ascii=False))
