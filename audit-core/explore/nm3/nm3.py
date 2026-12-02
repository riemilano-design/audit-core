"""便 NM3: 便 NM2 の取り出しの出力から、主張を取る席への file を作り、席の主張を正解と照らす。

使い方(素材は信頼しないので python3 -I):
    python3 -I nm3.py make  <前提の json> <取り出しの dir> <席の入力の dir> <伏せの対応の json>
    python3 -I nm3.py score <前提の json> <取り出しの dir> <目録の dir> <正解の dir> <席の答えの dir> <伏せの対応の json> <記録の json> <食い違いの json>

- make: 文書ごとに、条件 A(見出しの道筋あり)と B(道筋なし)の file を、伏せた名(文書_1〜)で書く(封 §2・§7)。
- score: 封 §5 の通りに対応付けて数える。食い違いの json(区分の違い・余計・取りこぼしの中身)は repo の外に出す。
"""
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path


def nf(s):
    return unicodedata.normalize("NFKC", str(s if s is not None else ""))


def compact(s):
    return re.sub(r"\s+", "", nf(s))


def digits(q):
    """数の字から、桁区切り・空白・符号の印を除いた数字と小数点。"""
    return re.sub(r"[^0-9.]", "", nf(q))


def seg_norm(s):
    return re.sub(r"[\s<>()【】\[\]〈〉《》「」]", "", nf(s))


# ---------- make ----------

def make(premfile, exdir, outdir, mapfile):
    prem = json.loads(Path(premfile).read_text())
    docs = sorted(prem)
    rng = random.Random(20261216)
    slots = list(range(1, 2 * len(docs) + 1))
    rng.shuffle(slots)
    mapping = {}
    Path(outdir).mkdir(parents=True, exist_ok=True)
    for k, (doc, cond) in enumerate([(d, c) for d in docs for c in ("A", "B")]):
        ex = json.loads((Path(exdir) / f"{doc}.json").read_text())
        sents = []
        for i, s in enumerate(ex["sentences"]):
            row = dict(id=i, text=s["text"])
            if cond == "A":
                row["見出し"] = s["path"]
            sents.append(row)
        name = f"文書_{slots[k]}"
        Path(outdir, f"{name}.json").write_text(json.dumps(dict(前提=prem[doc], 文=sents), ensure_ascii=False, indent=0))
        mapping[name] = dict(doc=doc, cond=cond)
    Path(mapfile).write_text(json.dumps(mapping, ensure_ascii=False, indent=1))
    print(len(mapping))


# ---------- score ----------

SEG_WRONG = ("取り違え", "全社と見た", "余計に付けた", "推して埋めた")


def seg_class(t, e):
    ts, es = t.get("segment"), e.get("segment")
    tu, eu = ts == "unreadable", es == "unreadable"
    tz, ez = seg_norm(ts) == "全社", seg_norm(es) == "全社"
    if tu:
        return "正しい" if eu else "推して埋めた"
    if eu:
        return "不明にした"
    if tz:
        return "正しい" if ez else "余計に付けた"
    if ez:
        return "全社と見た"
    return "正しい" if seg_norm(ts) == seg_norm(es) else "取り違え"


def score(premfile, exdir, invdir, truthdir, ansdir, mapfile, out, diffout):
    prem = json.loads(Path(premfile).read_text())
    mapping = json.loads(Path(mapfile).read_text())
    rows, tot, diffs = {}, {"A": Counter(), "B": Counter()}, []
    for name, m in sorted(mapping.items(), key=lambda kv: (kv[1]["doc"], kv[1]["cond"])):
        doc, cond = m["doc"], m["cond"]
        ex = json.loads((Path(exdir) / f"{doc}.json").read_text())
        inv = {ln["id"]: ln for ln in json.loads((Path(invdir) / f"{doc}.json").read_text())["lines"]}
        kind = {x["id"]: x["kind"] for x in ex["lines"]}
        sents = ex["sentences"]
        truth = json.loads((Path(truthdir) / f"{doc}.json").read_text())["claims"]
        ans = json.loads((Path(ansdir) / f"{name}.json").read_text())["claims"]
        c = Counter()
        used = set()

        def pos(t):
            return compact(inv[t["line"]]["text"]).find(compact(t["quote"]))
        for t in sorted(truth, key=lambda t: (t["line"], pos(t))):
            c["正解の主張"] += 1
            if kind.get(t["line"]) != "本文":
                c["入力で消えた"] += 1
                diffs.append(dict(doc=doc, cond=cond, 型="入力で消えた", 正解=t))
                continue
            cand = [j for j, e in enumerate(ans) if j not in used and isinstance(e.get("sentence"), int)
                    and 0 <= e["sentence"] < len(sents) and t["line"] in sents[e["sentence"]]["lines"]
                    and digits(e.get("quote")) == digits(t["quote"]) and digits(t["quote"])]
            if not cand:
                c["取りこぼし"] += 1
                diffs.append(dict(doc=doc, cond=cond, 型="取りこぼし", 正解=t))
                continue
            j = cand[0]
            used.add(j)
            e = ans[j]
            c["対応"] += 1
            try:
                c["符号が正しい"] += (float(e["value"]) < 0) == (float(t["value"]) < 0)
            except (TypeError, ValueError):
                pass
            c["単位が正しい"] += compact(e.get("unit")) == compact(t.get("unit"))
            per_ok = all(e.get(k) == t.get(k) for k in ("fy", "span", "month"))
            c["期間が正しい"] += per_ok
            if t.get("kind") in ("増減", "増減率"):
                c["比べる元の対象"] += 1
                c["比べる元が正しい"] += e.get("base") == t.get("base")
            c["kind が同じ"] += e.get("kind") == t.get("kind")
            c["item が同じ"] += compact(e.get("item")) == compact(t.get("item"))
            sc = seg_class(t, e)
            c[f"区分・{sc}"] += 1
            if sc in SEG_WRONG:
                c["区分の誤り"] += 1
            if sc != "正しい":
                diffs.append(dict(doc=doc, cond=cond, 型=f"区分・{sc}", 正解=t, 取った=e))
            if not per_ok:
                diffs.append(dict(doc=doc, cond=cond, 型="期間", 正解=t, 取った=e))
            src = "".join(compact(inv[i]["text"]) for i in sents[e["sentence"]]["lines"])
            c["原位置に戻れる"] += compact(e.get("quote")) in src
            c[f"正解の区分の出所・{t.get('segment_from')}"] += 1
        for j, e in enumerate(ans):
            c["取った主張"] += 1
            if j not in used:
                c["余計"] += 1
                diffs.append(dict(doc=doc, cond=cond, 型="余計", 取った=e))
        rows[f"{doc}・{cond}"] = dict(c)
        tot[cond].update(c)
    Path(out).write_text(json.dumps(dict(合計={k: dict(v) for k, v in tot.items()}, 文書ごと=rows), ensure_ascii=False, indent=1))
    Path(diffout).write_text(json.dumps(diffs, ensure_ascii=False, indent=1))
    for k, v in tot.items():
        print(k, json.dumps(dict(v), ensure_ascii=False))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"make": lambda: make(*sys.argv[2:6]), "score": lambda: score(*sys.argv[2:10])}[cmd]()
