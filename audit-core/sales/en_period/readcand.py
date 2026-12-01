import json, sys, re, collections
sys.argv = [sys.argv[0], sys.argv[1], "120", "250", "40", "120", "2"]
import importlib.util
spec = importlib.util.spec_from_file_location("p3", "bin/proto3.py"); P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
NAME = re.compile(r"(Co\.|Ltd|Inc\.|Corporation|Holdings|Group|Company|K\.K\.)", re.I)
def mask(s):
    s = "\n".join(l for l in s.split("\n") if not NAME.search(l))
    return re.sub(r"\d", "9", s).replace("\n", " / ")
r = json.load(open(sys.argv[1]))
for o in r:
    for g in P.check(o):
        if not g["v"].startswith("diff"): continue
        pg = g["page"]; t = o["texts"][pg - 1]
        print("==", o["d"], g["v"], P.stmt(g["f"]), "page", pg, "n", g["n"], "ok", g["ok"], "bad", g["bad"], "order", g["order"])
        ev = sorted([(d["pos"], "D " + d["ymd"]) for d in o["dates"][pg - 1]] + [(p["pos"], "c " + p["end"] + " " + re.sub(r"_.*", "", p["c"])[:26]) for p in o["pairs"] if p["page"] == pg and p["f"] == g["f"] and p["end"]])
        badpos = [p["pos"] for p in o["pairs"] if p["page"] == pg and p["f"] == g["f"] and p["end"] in g["bad"]]
        q = min(badpos) if badpos else ev[0][0]
        seq = [e for e in ev if q - 400 <= e[0] <= q + 200]
        last = None
        for e in seq:
            if e[1] != last: print("   ", e[0], e[1])
            last = e[1]
        print("   TEXT:", mask(t[max(0, q - 260):q + 60]).encode("ascii", "replace").decode()[:420])
