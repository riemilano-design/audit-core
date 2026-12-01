# 期の字の規則 v3 の試し(開発の 30 組だけ)
import json, sys, collections, re
MINC = 3
ROWD = int(sys.argv[2]) if len(sys.argv) > 2 else 120
COLD = int(sys.argv[3]) if len(sys.argv) > 3 else 250
RUNGAP = int(sys.argv[4]) if len(sys.argv) > 4 else 40
DISTS = collections.Counter()
USED = set()
LABN = collections.Counter()
ROWBAD = int(sys.argv[6]) if len(sys.argv) > 6 else 99
SPAN = int(sys.argv[5]) if len(sys.argv) > 5 else 120
def stmt(f):
    m = re.search(r"-[a-z][cn]([a-z]{2})\d\d-", f); return m.group(1) if m else "sm"
def check(o):
    res = []
    for pg in range(len(o["texts"])):
        cells = [p for p in o["pairs"] if p["page"] == pg + 1 and p["end"] and not (p["part"] == "fs" and stmt(p["f"]) in ("ss", "ce"))]
        if not cells: continue
        F = collections.defaultdict(lambda: {"ok": 0, "bad": collections.Counter(), "order": 0, "none": 0, "n": 0, "mode": collections.Counter(), "rowbad": 0, "lab": collections.defaultdict(lambda: [0, 0])})
        for fl in sorted(set(c["f"] for c in cells)):  # 表の file ごとに回す(ほかの file の当て違いの欄が見出しを割らないように)
          ev = sorted([(d["pos"], 0, d) for d in o["dates"][pg]] + [(c["pos"], 1, c) for c in cells if c["f"] == fl], key=lambda x: (x[0], x[1]))
          pend, pendp, label, lpos, prev, lastd, dist = [], [], None, [], None, 0, 0
          for _, kind, x in ev:
              if kind == 0: pend.append(x["ymd"]); pendp.append(x["pos"]); lastd = x["pos"]; continue
              if pend:
                  k = len(pendp) - 1
                  while k > 0 and pendp[k] - pendp[k - 1] <= SPAN: k -= 1   # 見出しの塊: 後ろから、間が SPAN 字以内で続く日付
                  label, lpos, lastpos, pend, pendp = pend[k:], pendp[k:], lastd, [], []; prev = None; dist = x["pos"] - lastpos
              g = F[x["f"]]; g["n"] += 1
              if not label: g["none"] += 1; continue
              ds = label
              if len(ds) >= 2: DISTS[min(dist // 50 * 50, 600)] += 1 if prev is None else 0
              if (len(ds) == 1 and dist > ROWD) or (len(ds) >= 2 and dist > COLD): g["none"] += 1; prev = x; continue
              if len(ds) == 1 and prev is not None and (x["pos"] - prev["pos"] > RUNGAP or x["end"] != prev["end"]): g["none"] += 1; prev = x; label = None; continue
              USED.update((pg + 1, q) for q in lpos)
              for q in lpos: LABN[(pg + 1, q)] += 1
              if len(ds) == 1:
                  g["mode"]["row"] += 1
                  if x["end"] == ds[0]: g["ok"] += 1; g["lab"][lpos[-1]][0] += 1
                  else: g["bad"][x["end"]] += 1; g["rowbad"] += 1; g["lab"][lpos[-1]][1] += 1
              else:
                  g["mode"]["col"] += 1
                  if x["end"] in ds:
                      g["ok"] += 1
                      if prev and prev["name"] == x["name"] and prev["f"] == x["f"] and prev["end"] in ds and prev["end"] != x["end"] and (len(ds) - 1 - ds[::-1].index(prev["end"])) > (len(ds) - 1 - ds[::-1].index(x["end"])): g["order"] += 1
                  else: g["bad"][x["end"]] += 1
              prev = x
        for f, g in F.items():
            if g["n"] < MINC: v = "few"
            elif g["ok"] == 0: v = "none"
            elif any(n >= MINC for n in g["bad"].values()) or any(b >= ROWBAD and ok == 0 for ok, b in g["lab"].values()): v = "diff_miss"
            elif g["order"] >= 2: v = "diff_order"
            else: v = "same"
            res.append({"v": v, "f": f, "page": pg + 1, "n": g["n"], "ok": g["ok"], "bad": dict(g["bad"]), "order": g["order"], "mode": dict(g["mode"])})
    return res
if __name__ == "__main__":
    r = json.load(open(sys.argv[1]))
    C = collections.Counter(); cells = collections.Counter(); okc = 0
    for o in r:
        if "pairs" not in o: continue
        for g in check(o):
            C[g["v"]] += 1; cells[g["v"]] += g["n"]; okc += g["ok"] if g["v"] == "same" else 0
            if g["v"].startswith("diff"): print(o["d"], g["v"], stmt(g["f"]), g["page"], g["n"], g["ok"], g["bad"], g["order"], g["mode"])
    print("col dists", sorted(DISTS.items())); print("groups", dict(C)); print("cells", dict(cells), "ok-in-same", okc, "of", sum(len(o.get("pairs", [])) for o in r))
