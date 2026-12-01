import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dk, xb, rule, measure
ep, dkd, nums = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
for n in nums:
    pdf, zp = os.path.join(dkd, n, "deck.pdf"), os.path.join(ep, n, "jp.zip")
    ref = collections.defaultdict(list)
    for k, per, v, src in xb.labeled(zp):
        if src == "sm" and k in dict(rule.ITEMS) and per in ("当期", "前期", "予想") and (per, v) not in ref[k]: ref[k].append((per, v))
    for pi, ws in enumerate(dk.words(pdf)):
        for ln in rule.lines(ws):
            its = [(i, rule.item_of(w[4])) for i, w in enumerate(ln)]; its = [(i, k) for i, k in its if k]
            if len(set(k for _, k in its)) != 1: continue
            i0, k = its[0]
            if not ref[k]: continue
            ts = measure.toks_of(ln, i0); js = [rule.judge(t, ref[k], 0.02) for t in ts]
            if measure.line_verdict(js) != "候補": continue
            ok = set(j[1] for j in js if j[0] == "合う"); out = []
            for t, j in zip(ts, js):
                if j[0] == "近い" and j[1] not in ok:
                    x = float(t["int"] + ("." + t["dec"] if t["dec"] else "")); s = dict((u, s) for u, s, _ in dk.UNITS)[j[2]]; v = [v for p, v in ref[k] if p == j[1]][0]
                    out.append("%s/%s 差%+.2f%%" % (j[1], j[2], (x - abs(v) / s) / (abs(v) / s) * 100))
            print(n, "p%d" % (pi + 1), k, "合う", sorted(ok), "|", "; ".join(out), "| y=%d" % ln[0][1], "|", " ".join(re.sub(r"\d", "9", w[4]) for w in ln)[:90])
