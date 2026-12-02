"""便 NM1: 本物の既存文書(決算短信の本文)を標準の形 v1 で照らす。便 NM0 の nm0.py の道具を使い、封 §1 の 2 つを直す。

使い方(素材は信頼しないので python3 -I):
    python3 -I nm1.py build  <短信の dir> <文書の dir> <業種:決算の月,...>
    python3 -I nm1.py judge  <素材の dir> <台帳の dir> <主張の dir> <判定の json>
    python3 -I nm1.py inject <素材の dir> <台帳の dir> <文書の dir> <主張の dir> <判定の json> <誤りの文書の dir> <誤りの正解の dir>
    python3 -I nm1.py score  <判定の json(元)> <判定の json(誤り)> <誤りの正解の dir> <記録の json>

- build: 短信の PDF から、経営成績と財政状態の説明の節の文を取り出す(1 文書 60 文まで)。
- judge: 段 2。主張と台帳だけを読む。根拠は意味だけで引き、数の値で探さない。
- inject: 元の文書で一致になった数に誤りを入れる(封 §2)。正しい意味は、元の一致の主張の根拠の升の意味。
- score: 判定を数える(封 §3)。
"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nm0"))
import nm0  # noqa: E402

A, db12, nf, key = nm0.A, nm0.db12, nm0.nf, nm0.key
same_number, decimals, ledger_index, link = nm0.same_number, nm0.decimals, nm0.ledger_index, nm0.link

# ---------- build ----------

START = r"連結経営成績に関する定性的情報|経営成績(等)?の概況|経営成績に関する説明|経営成績等に関する説明|当期の経営成績の概況|当中間期の経営成績の概況"
END = r"今後の見通し|将来予測情報に関する説明|中間連結財務諸表|四半期連結財務諸表|連結財務諸表及び主な注記|業績予想などの将来予測情報|連結業績予想などの将来予測情報|キャッシュ・フローの状況|継続企業の前提"


def pdf_text(path):
    import fitz  # PyMuPDF
    doc = fitz.open(path)
    pages = [doc[i].get_text() for i in range(min(len(doc), 12))]
    return pages


def is_table_line(x):
    kana = len(re.findall(r"[ぁ-ん]", x))
    return bool(re.search(r"\d", x)) and kana < 0.2 * len(x)


def build(srcdir, docdir, spec):
    """見出しの行(40 字未満)で節の始めと終わりを決める。目次の行(後の 150 行に「。」が無い)は外す。表の行(仮名が 2 割未満で数を含む行)は落とす。
    凍らせの後・席の前の直し: 最初の版(字をつないで探す)は 7 社のうち 5 社で節が取れなかった。"""
    srcdir, docdir = Path(srcdir), Path(docdir)
    docdir.mkdir(parents=True, exist_ok=True)
    for part in spec.split(","):
        ind, fye = part.split(":")
        pages = pdf_text(srcdir / ind / "tanshin.pdf")
        p0 = [re.sub(r"\s+", " ", nf(x)).strip() for x in pages[0].splitlines()]
        period = next((x for x in p0 if re.search(r"20\d\d年\d{1,2}月期", x)), "")
        title = next((x for x in p0 if "決算短信" in x), "")
        period = title if re.search(r"20\d\d年\d{1,2}月期", title) else (period + " " + title).strip()
        lines = [re.sub(r"\s+", "", nf(x)) for pg in pages[1:] for x in pg.splitlines()]
        lines = [x for x in lines if x]
        b = None
        for i, x in enumerate(lines):
            if len(x) < 40 and re.search(START, x) and any("。" in y for y in lines[i + 1:i + 150]):
                b = i
                break
        if b is None:
            print(ind, "節が見つからない")
            continue
        e = next((j for j in range(b + 1, len(lines)) if len(lines[j]) < 40 and re.search(END, lines[j])), min(len(lines), b + 400))
        sec = "".join(x for x in lines[b:e] if not is_table_line(x))
        sents = [x + "。" for x in sec.split("。") if x.strip()][:60]
        (docdir / f"{ind}.txt").write_text(f"決算の月: {fye}\n文書の題: {period}\n" + "".join(f"{i}\t{t}\n" for i, t in enumerate(sents)))
        print(ind, len(sents))


# ---------- 段 2(封 §1 の直し) ----------

SUFFIX = r"前年同期比|前年同四半期比|前年比|前期比|前年度比|増減率|増減額|増減|伸び率|累計|実績|合計|計"


def core(s):
    """台帳の名から付いた語を除いた本体の名(封 §1)。"""
    return key(re.sub(SUFFIX, "", nf(str(s or ""))))


def name_match(cands, field, want):
    """名の寄せを 3 段で: 字の一致 → 本体の名の一致 → 本体の名の包含。各段で候補が在ればそこで止める。"""
    w = key(want)
    exact = [x for x in cands if key(x[0][field]) == w]
    if exact:
        return exact
    wc = core(want)
    corem = [x for x in cands if wc and core(x[0][field]) == wc]
    if corem:
        return corem
    return [x for x in cands if wc and core(x[0][field]) and len(wc) >= 2 and (wc in core(x[0][field]) or core(x[0][field]) in wc)]


def find_cells(idx, meaning):
    cands = idx.get((meaning["fy"], meaning["span"], meaning["kind"], meaning["month"]), [])
    seg = meaning["segment"] if meaning["segment"] not in (None, "", "not_stated") else "全社"
    cands = name_match(cands, "segment", seg)
    return name_match(cands, "item", meaning["item"])


def verdict(idx, c):
    base = dict(sentence=c.get("sentence"), quote=c.get("quote"), start=c.get("start"), claim=c)
    fields = ["value", "fy", "span", "kind", "month", "item", "segment"]
    if any(c.get(k) == "unreadable" for k in fields):
        return dict(base, verdict="判定不能", why="主張の欄に unreadable")
    if any(c.get(k) in (None, "not_stated") for k in ("fy", "span", "kind")) or not isinstance(c.get("value"), (int, float)):
        return dict(base, verdict="判定不能", why="主張の欠け")
    span = nf(str(c["span"])).strip()
    kind = nf(str(c["kind"])).strip()
    meaning = dict(item=c.get("item"), segment=c.get("segment"), fy=nm0.num(c["fy"]), span=span,
                   kind=kind, month=nm0.num(c.get("month")) if span == "AT" else None)
    cells = find_cells(idx, meaning)
    refs = [x[2] for x in cells]
    if not cells:
        return dict(base, verdict="判定不能", why="根拠なし", cells=refs)
    vals = {round(float(x[1]), 9) for x in cells}
    if len(vals) > 1:
        return dict(base, verdict="要確認", why="値の揃わない候補", cells=refs)
    v = float(c["value"])
    if c.get("direction") == "減" and v > 0 and kind in ("増減", "増減率"):  # 封 §1: 向きは増減・増減率だけ
        v = -v
    d = decimals(str(c.get("quote", "")))
    ok = same_number(v, cells[0][1], d)
    return dict(base, verdict="一致" if ok else "不一致", cells=refs, meaning=cells[0][0], cell_value=cells[0][1])


def load(matdir, ldir, ind):
    book = A.load_book(Path(matdir) / ind / "data.xlsx")
    ledger = db12.Ledger(json.loads((Path(ldir) / f"{ind}_L1.json").read_text()))
    return book, ledger, ledger_index(book, ledger)


def judge(matdir, ldir, claimdir, out):
    res, cache = {}, {}
    for f in sorted(Path(claimdir).glob("*.json")):
        name = f.stem
        ind = name.split("_")[0]
        if ind not in cache:
            cache[ind] = load(matdir, ldir, ind)[2]
        try:
            claims = json.loads(f.read_text())["claims"]
        except Exception as e:  # noqa: BLE001
            res[name] = dict(error=str(e), verdicts=[])
            continue
        res[name] = dict(verdicts=[verdict(cache[ind], c) for c in claims])
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))


# ---------- inject ----------

DIR_SWAP = [("増加", "減少"), ("減少", "増加"), ("増収", "減収"), ("減収", "増収"), ("増益", "減益"), ("減益", "増益"),
            ("上昇", "低下"), ("低下", "上昇"), ("改善", "悪化"), ("悪化", "改善")]


def inject(matdir, ldir, docdir, claimdir, vfile, outdoc, outtruth):
    V = json.loads(Path(vfile).read_text())
    outdoc, outtruth = Path(outdoc), Path(outtruth)
    outdoc.mkdir(parents=True, exist_ok=True)
    outtruth.mkdir(parents=True, exist_ok=True)
    for f in sorted(Path(docdir).glob("*.txt")):
        ind = f.stem
        lines = f.read_text().splitlines()
        head, sents = lines[:2], [x.split("\t", 1)[1] for x in lines[2:]]
        book, ledger, idx = load(matdir, ldir, ind)
        segs = sorted({m["segment"] for v in idx.values() for (m, _, _) in v if m["segment"] and m["segment"] != "全社"})
        ok = [v for v in V.get(ind, {}).get("verdicts", []) if v["verdict"] == "一致" and isinstance(v.get("start"), int)]
        rng = random.Random(20261212 + sum(map(ord, ind)))
        rng.shuffle(ok)
        texts, used, injected = list(sents), set(), []
        quota = {"数": 2, "区分": 2, "向き": 2}
        # 同じ文の前の数の終わり(窓の始まり)
        ends = {}
        for v in V.get(ind, {}).get("verdicts", []):
            if isinstance(v.get("start"), int):
                ends.setdefault(v["sentence"], []).append((v["start"], v["start"] + len(str(v.get("quote", "")))))
        for kind in ["数", "区分", "向き"]:
            for v in ok:
                if quota[kind] == 0:
                    break
                i, a = v["sentence"], v["start"]
                if i in used or i >= len(texts):
                    continue
                txt = texts[i]
                q = str(v["quote"])
                if txt[a:a + len(q)] != q:
                    continue
                b = a + len(q)
                w0 = max([e for (s, e) in ends.get(i, []) if e <= a], default=0)
                m = dict(v["meaning"])
                c = v["claim"]
                d = decimals(q)
                val = float(c["value"])
                if c.get("direction") == "減" and val > 0 and m["kind"] in ("増減", "増減率"):
                    val = -val
                new = None
                if kind == "数":
                    digits = [p for p, ch in enumerate(q) if ch.isdigit()][1:]
                    if not digits:
                        continue
                    p = rng.choice(digits)
                    nq = q[:p] + str((int(q[p]) + 1) % 10) + q[p + 1:]
                    nval = float(re.sub(r"[^\d.]", "", nq)) * (1 if val >= 0 else -1)
                    if not any(same_number(nval, x[1], d) for x in find_cells(idx, m)):
                        new = (txt[:a] + nq + txt[b:], m, "値が違う", nval, nq)
                elif kind == "区分":
                    if m["segment"] in ("", "全社"):
                        continue
                    seg_txt = c.get("segment")
                    if not seg_txt or seg_txt == "not_stated" or seg_txt not in txt[w0:a]:
                        continue
                    others = [s for s in segs if s != m["segment"] and key(s) != key(seg_txt)]
                    rng.shuffle(others)
                    for s in others:
                        m2 = dict(m, segment=s)
                        cells = find_cells(idx, m2)
                        if cells and not any(same_number(val, x[1], d) for x in cells):
                            p0 = txt.index(seg_txt, w0)
                            new = (txt[:p0] + s + txt[p0 + len(seg_txt):], m2, "値が違う", val, q)
                            break
                elif kind == "向き":
                    if m["kind"] not in ("増減", "増減率") or val == 0:
                        continue
                    after = txt[b:b + 12]
                    for w, r in DIR_SWAP:
                        k = after.find(w)
                        if k >= 0:
                            new = (txt[:b + k] + r + txt[b + k + len(w):], m, "向きが逆", -val, q)
                            break
                if new:
                    texts[i] = new[0]
                    used.add(i)
                    quota[kind] -= 1
                    injected.append(dict(kind=kind, sentence=i, start=a, quote_after=new[4], meaning=new[1], wrong=new[2], value_after=new[3]))
        (outdoc / f"{ind}.txt").write_text("\n".join(head) + "\n" + "".join(f"{i}\t{t}\n" for i, t in enumerate(texts)))
        (outtruth / f"{ind}.json").write_text(json.dumps(dict(injected=injected), ensure_ascii=False, indent=1))
        print(ind, {k: 2 - n for k, n in quota.items()})


# ---------- score ----------

def score(vorig, vinj, truthdir, out):
    Vo, Vi = json.loads(Path(vorig).read_text()), json.loads(Path(vinj).read_text())
    orig = {}
    for name, r in Vo.items():
        c = {}
        for v in r.get("verdicts", []):
            k = v["verdict"] + ("・" + v["why"] if v.get("why") else "")
            c[k] = c.get(k, 0) + 1
        orig[name] = c
    inj, rows = {}, {}
    for tf in sorted(Path(truthdir).glob("*.json")):
        ind = tf.stem
        T = json.loads(tf.read_text())
        vs = Vi.get(ind, {}).get("verdicts", [])
        rows[ind] = []
        for x in T["injected"]:
            t = dict(sentence=x["sentence"], pos=(x["start"], x["start"] + len(x["quote_after"])), value_text=nf(x["quote_after"]).lstrip("-△▲"))
            v = link(t, vs)
            vd = v["verdict"] if v else "取れず"
            k = f"{x['kind']}・{x['wrong']}"
            inj.setdefault(k, {})
            inj[k][vd] = inj[k].get(vd, 0) + 1
            rows[ind].append(dict(kind=x["kind"], verdict=vd))
    tot = {}
    for c in orig.values():
        for k, n in c.items():
            tot[k] = tot.get(k, 0) + n
    Path(out).write_text(json.dumps(dict(元=dict(合計=tot, 文書ごと=orig), 誤り=dict(合計=inj, 文書ごと=rows)), ensure_ascii=False, indent=1))
    print(json.dumps(dict(元=tot, 誤り=inj), ensure_ascii=False))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"build": lambda: build(*sys.argv[2:5]), "judge": lambda: judge(*sys.argv[2:6]),
     "inject": lambda: inject(*sys.argv[2:9]), "score": lambda: score(*sys.argv[2:6])}[cmd]()
