# 便 EP0 の集計(封 §3・§4)。入力は仕掛けの出力だけ。記録は数だけ(会社の名・コード・値は書かない。本は一覧の番号)。
import json, sys, glob, collections
D = sys.argv[1]
inj = [o for f in sorted(glob.glob(D + "/inject_*.json")) for o in json.load(open(f))]
w1p = {o["d"]: o for f in sorted(glob.glob(D + "/w1p_*.json")) for o in json.load(open(f))}
w1u = {o["d"]: o for f in sorted(glob.glob(D + "/w1u_*.json")) for o in json.load(open(f))}
R = {"本": len(inj), "読めなかった本": [o["d"] for o in inj if o.get("err")]}
V = collections.Counter(); VC = collections.Counter(); cells = judged = 0; flagged = []
for o in inj:
    if o.get("err"): continue
    for g in o["period"]: V[g["v"]] += 1; VC[g["v"]] += g["n"]
    judged += o["judged"]
    if any(g["v"].startswith("diff") for g in o["period"]): flagged.append(o["d"])
cells = sum(len(w1p[d]["w1"]) and 0 for d in []) or None
R["組の判定"] = dict(V); R["組の判定の欄"] = dict(VC); R["判定が付いた欄"] = judged
R["候補が1組以上の本"] = flagged
C = collections.Counter()
for o in inj:
    for k, v in (o.get("inj") or {}).items(): C[k] += v
R["注入"] = dict(sorted(C.items()))
def rate(pred):
    n = sum(v for k, v in C.items() if pred(k.split("|")) ); y = sum(v for k, v in C.items() if pred(k.split("|")) and k.endswith("|true"))
    return [y, n]
R["E-3 A 末日の型 3欄以上"] = rate(lambda k: k[0] == "A" and k[1] == "3" and k[2] == "end")
R["E-4 A 1欄"] = rate(lambda k: k[0] == "A" and k[1] == "1")
R["E-5 B 3欄以上"] = rate(lambda k: k[0] == "B" and k[1] == "3")
R["A 2欄"] = rate(lambda k: k[0] == "A" and k[1] == "2")
R["A 0欄"] = rate(lambda k: k[0] == "A" and k[1] == "0")
R["A 3欄以上 末日でない"] = rate(lambda k: k[0] == "A" and k[1] == "3" and k[2] == "other")
R["W-1 同じ"] = sum(w1p[d]["w1"] == w1u[d]["w1"] for d in w1p if d in w1u); R["W-1 比べた"] = len(w1p)
R["W-1 違う本"] = [d for d in w1p if w1p[d].get("w1") != w1u.get(d, {}).get("w1")]
print(json.dumps(R, ensure_ascii=False, indent=1))
