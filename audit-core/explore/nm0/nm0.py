"""便 NM0: 標準の形 v1 の二つの段のうち、段 2(根拠を引いて照らす)と、素材を作る・数える script。

使い方(素材は信頼しないので python3 -I):
    python3 -I nm0.py make  <DB10 の作業 dir> <文書の dir> <正解の dir>
    python3 -I nm0.py judge <素材の dir> <台帳の dir> <文書の dir> <主張の dir> <判定の json>
    python3 -I nm0.py score <正解の dir> <判定の json> <記録の json>

- make: DB10 の形 A の答え(ans_A1〜A3)から、札と申告を消した文書(元 18・誤りを入れた写し 18)と、正解(別の dir)を作る。
- judge: 段 2。主張と台帳だけを読む(正解は読まない)。根拠は意味だけで引き、数の値で探さない(封 §3)。
- score: 正解と判定を突き合わせて数える(封 §4)。
"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "db12"))
import db12  # noqa: E402

A = db12.A
db0 = db12.db0
nf = A.nf
SEATS = ["A1", "A2", "A3"]
INDS = ["IT機器", "フリマ", "中古車", "医薬3", "機械", "ソフト"]
FYE = {}  # make が台帳から入れる


# ---------- 数の照らし(make と judge が同じ物を使う) ----------

def decimals(q):
    m = re.search(r"\.(\d+)", q)
    return len(m.group(1)) if m else 0


def same_number(v, cell, d):
    """主張の数 v(小数 d 桁)と升の値 cell を、10 の整数乗の広さで丸めて(または切り捨てて)比べる。"""
    for k in range(-9, 10):
        t = cell * (10 ** k)
        for u in (round(t, d), int(t * 10 ** d) / 10 ** d):
            if abs(u - v) < 1e-9 * max(1.0, abs(v)):
                return True
    return False


def key(s):
    """名の寄せ: 記号と空白を除いた字。"""
    return re.sub(r"[^0-9A-Za-zぁ-んァ-ヶー一-龥々]", "", nf(str(s or "")))


# ---------- 台帳の升の索引 ----------

def ledger_index(book, ledger):
    idx = {}
    for name, sh in book.items():
        for (r, c) in sh.g:
            if not sh.isnum(r, c):
                continue
            m = ledger.meaning(name, r, c)
            if m is None:
                continue
            k = (m["fy"], m["span"], m["kind"], m["month"])
            idx.setdefault(k, []).append((m, sh.g[(r, c)], f"{name}!{col_letters(c)}{r}"))
    return idx


def col_letters(c):
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def name_match(cands, field, want):
    w = key(want)
    exact = [x for x in cands if key(x[0][field]) == w]
    if exact:
        return exact
    return [x for x in cands if w and key(x[0][field]) and len(w) >= 2 and (w in key(x[0][field]) or key(x[0][field]) in w)]


def find_cells(idx, meaning):
    """意味だけで升を引く(数の値は使わない)。"""
    cands = idx.get((meaning["fy"], meaning["span"], meaning["kind"], meaning["month"]), [])
    seg = meaning["segment"] if meaning["segment"] not in (None, "", "not_stated") else "全社"
    cands = name_match(cands, "segment", seg)
    cands = name_match(cands, "item", meaning["item"])
    return cands


# ---------- make ----------

SPAN_SWAP = [  # (文の言葉, その言葉の span, 入れ替える言葉, 入れ替えた span)
    (r"第3四半期累計", "9M", "上期", "H1"),
    (r"上期|上半期|中間期", "H1", "通期", "FY"),
    (r"通期", "FY", "上期", "H1"),
    (r"第([1-4])四半期(?!累計)", None, "通期", "FY"),
]


def positions(text, numbers):
    out, prev = [], 0
    for x in numbers:
        v = nf(x["value_text"]).lstrip("-△▲")
        pat = r"(?<![\d.,])" + re.escape(v) + r"(?![\d])"
        m = re.compile(pat).search(text, prev) or re.compile(pat).search(text)
        out.append((m.start(), m.end()) if m else None)
        if m:
            prev = m.end()
    return out


def make(d10, docdir, truthdir):
    d10, docdir, truthdir = Path(d10), Path(docdir), Path(truthdir)
    docdir.mkdir(parents=True, exist_ok=True)
    truthdir.mkdir(parents=True, exist_ok=True)
    for ind in INDS:
        book = A.load_book(d10 / "mat" / ind / "data.xlsx")
        ledger = db12.Ledger(json.loads((d10 / "ledger" / f"{ind}_L1.json").read_text()))
        idx = ledger_index(book, ledger)
        segs = sorted({m["segment"] for v in idx.values() for (m, _, _) in v if m["segment"] and m["segment"] != "全社"})
        for si, seat in enumerate(SEATS):
            sents = json.loads((d10 / f"ans_{seat}" / f"{ind}_answer.json").read_text())["sentences"]
            texts = [nf(s["text"]) for s in sents]
            truth = []
            for i, s in enumerate(sents):
                pos = positions(texts[i], s.get("numbers", []))
                prev_end = 0
                for j, x in enumerate(s.get("numbers", [])):
                    t = db0.parse_tag(x.get("tag", ""))
                    m = ledger.meaning(*t) if t and t[0] in book else None
                    cell = book[t[0]].g.get((t[1], t[2])) if t and t[0] in book else None
                    truth.append(dict(sentence=i, n=j, value_text=nf(x["value_text"]).lstrip("-△▲"),
                                      pos=pos[j], win=prev_end, meaning=m, tag=x.get("tag"), cell=cell))
                    if pos[j]:
                        prev_end = pos[j][1]
            name = f"{ind}_{seat}"
            write_doc(docdir / f"{name}_orig.txt", ledger.fye, texts)
            (truthdir / f"{name}_orig.json").write_text(json.dumps(dict(numbers=truth, injected=[]), ensure_ascii=False, indent=1))
            rng = random.Random(20261210 + si * 1000 + sum(map(ord, ind)))
            itexts, injected = inject(rng, texts, truth, idx, segs)
            write_doc(docdir / f"{name}_inj.txt", ledger.fye, itexts)
            (truthdir / f"{name}_inj.json").write_text(json.dumps(dict(numbers=truth, injected=injected), ensure_ascii=False, indent=1))


def write_doc(path, fye, texts):
    path.write_text(f"決算の月: {fye}\n" + "".join(f"{i}\t{t}\n" for i, t in enumerate(texts)))


def wrongness(idx, meaning, value, d):
    """入れた後の意味の升を引き、文の数と合うかを見る。合う升が在れば None(使わない)。"""
    cells = find_cells(idx, meaning)
    if not cells:
        return "升なし"
    if any(same_number(value, c[1], d) for c in cells):
        return None
    return "値が違う"


def inject(rng, texts, truth, idx, segs):
    texts = list(texts)
    injected, used = [], set()
    kinds = ["数", "年", "期", "区分"]
    rng.shuffle(kinds)
    for kind in kinds:
        cand = [k for k, t in enumerate(truth) if t["pos"] and t["meaning"] and t["sentence"] not in used
                ]
        rng.shuffle(cand)
        for k in cand:
            t = truth[k]
            i, (a, b) = t["sentence"], t["pos"]
            txt = texts[i]
            w0 = t["win"]  # 追記: 年・期・区分は、その数の手前の窓(前の数の後から)の言葉だけを変える
            vt = t["value_text"]
            d = decimals(vt)
            m = dict(t["meaning"])
            val = float(vt.replace(",", "")) if re.fullmatch(r"[\d,]+(\.\d+)?", vt) else None
            if val is None:
                continue
            if re.match(r"\s*[△▲]|-", txt[max(0, a - 1):a]):
                val = -val
            new = None
            if kind == "数":
                digits = [p for p, ch in enumerate(vt) if ch.isdigit()][1:]
                if not digits:
                    continue
                p = rng.choice(digits)
                nv = vt[:p] + str((int(vt[p]) + 1) % 10) + vt[p + 1:]
                nval = float(nv.replace(",", "")) * (1 if val >= 0 else -1)
                w = "値が違う" if t["cell"] is not None and not any(same_number(nval, c[1], d) for c in find_cells(idx, m)) else None
                if w:
                    new = (txt[:a] + nv + txt[b:], dict(m), w, nval, nv)
            elif kind == "年":
                ys = [y for y in re.finditer(r"20\d\d", txt[:a]) if y.start() >= w0]
                if not ys or m["fy"] is None:
                    continue
                y = ys[-1]
                m2 = dict(m, fy=m["fy"] - 1)
                w = wrongness(idx, m2, val, d)
                if w:
                    new = (txt[:y.start()] + str(int(y.group(0)) - 1) + txt[y.end():], m2, w, val)
            elif kind == "期":
                for pat, sp, rep, sp2 in SPAN_SWAP:
                    ws = [x for x in re.finditer(pat, txt[:a]) if x.start() >= w0]
                    # 追記: 期の言葉の直後に月の範囲(「(4〜9月)」など)が在ると、替えた文が食い違うので外す
                    ws = [x for x in ws if not re.match(r"\s*[(（]\s*\d{1,2}\s*[〜~\-ー–]", txt[x.end():])]
                    if not ws:
                        continue
                    wsp = sp or ("Q" + ws[-1].group(1))
                    if wsp != m["span"]:
                        break
                    m2 = dict(m, span=sp2, month=None)
                    w = wrongness(idx, m2, val, d)
                    if w:
                        new = (txt[:ws[-1].start()] + rep + txt[ws[-1].end():], m2, w, val)
                    break
            elif kind == "区分":
                if m["segment"] in ("", "全社") or m["segment"] not in txt[w0:a]:
                    continue
                others = [s for s in segs if s != m["segment"] and s not in m["segment"] and m["segment"] not in s]
                rng.shuffle(others)
                withcell = [s for s in others if find_cells(idx, dict(m, segment=s))]
                for s in withcell + [s for s in others if s not in withcell]:
                    m2 = dict(m, segment=s)
                    w = wrongness(idx, m2, val, d)
                    if w:
                        p0 = txt.index(m["segment"], w0)
                        new = (txt[:p0] + s + txt[p0 + len(m["segment"]):], m2, w, val)
                        break
            if new:
                texts[i] = new[0]
                used.add(i)
                injected.append(dict(kind=kind, truth_index=k, sentence=i, meaning_after=new[1], wrong=new[2], value_after=new[3],
                                     value_text_after=new[4] if len(new) > 4 else t["value_text"]))
                break
    return texts, injected


# ---------- judge(段 2) ----------

def judge(matdir, ldir, docdir, claimdir, out):
    matdir, ldir, docdir, claimdir = Path(matdir), Path(ldir), Path(docdir), Path(claimdir)
    res, cache = {}, {}
    for f in sorted(claimdir.glob("*.json")):
        name = f.stem
        ind = name.split("_")[0]
        if ind not in cache:
            book = A.load_book(matdir / ind / "data.xlsx")
            ledger = db12.Ledger(json.loads((ldir / f"{ind}_L1.json").read_text()))
            cache[ind] = ledger_index(book, ledger)
        idx = cache[ind]
        try:
            claims = json.loads(f.read_text())["claims"]
        except Exception as e:  # noqa: BLE001
            res[name] = dict(error=str(e), verdicts=[])
            continue
        res[name] = dict(verdicts=[verdict(idx, c) for c in claims])
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))


def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def verdict(idx, c):
    base = dict(sentence=c.get("sentence"), quote=c.get("quote"), start=c.get("start"), claim=c)
    fields = ["value", "fy", "span", "kind", "month", "item", "segment"]
    if any(c.get(k) == "unreadable" for k in fields):
        return dict(base, verdict="判定不能", why="主張の欄に unreadable")
    if any(c.get(k) in (None, "not_stated") for k in ("fy", "span", "kind")) or not isinstance(c.get("value"), (int, float)):
        return dict(base, verdict="判定不能", why="主張の欠け")
    span = nf(str(c["span"])).strip()
    meaning = dict(item=c.get("item"), segment=c.get("segment"), fy=num(c["fy"]), span=span,
                   kind=nf(str(c["kind"])).strip(), month=num(c.get("month")) if span == "AT" else None)
    cells = find_cells(idx, meaning)
    refs = [x[2] for x in cells]
    if not cells:
        return dict(base, verdict="判定不能", why="根拠なし", cells=refs)
    vals = {round(float(x[1]), 9) for x in cells}
    if len(vals) > 1:
        return dict(base, verdict="要確認", why="値の揃わない候補", cells=refs)
    v = float(c["value"])
    if c.get("direction") == "減" and v > 0:
        v = -v
    d = decimals(str(c.get("quote", "")))
    ok = same_number(v, cells[0][1], d)
    return dict(base, verdict="一致" if ok else "不一致", cells=refs, meaning=cells[0][0])


# ---------- score ----------

def score(truthdir, vfile, out):
    truthdir = Path(truthdir)
    V = json.loads(Path(vfile).read_text())
    agg = {"元": {}, "誤り": {}}
    rows = {}
    for tf in sorted(truthdir.glob("*.json")):
        name = tf.stem
        T = json.loads(tf.read_text())
        claims_v = V.get(name, {}).get("verdicts", [])
        part = "誤り" if name.endswith("_inj") else "元"
        r = rows[name] = dict(numbers=len(T["numbers"]), matched=0, verdicts={}, fields_ok=0, wrong_cell=0, ok_judged=0)
        inj_idx = {x["truth_index"]: x for x in T["injected"]}
        for k, t in enumerate(T["numbers"]):
            if k in inj_idx:
                t = dict(t, value_text=inj_idx[k]["value_text_after"])  # 数の誤りは、入れた後の数の字で結ぶ
            v = link(t, claims_v)
            if part == "誤り" and k not in inj_idx:
                continue
            if v is None:
                vd = "取れず"
            else:
                vd = v["verdict"]
            if part == "元":
                r["verdicts"][vd] = r["verdicts"].get(vd, 0) + 1
                if v is not None:
                    r["matched"] += 1
                    r["fields_ok"] += fields_ok(v["claim"], t)
                if vd == "一致":
                    r["ok_judged"] += 1
                    if v.get("meaning") != t["meaning"]:
                        r["wrong_cell"] += 1
            else:
                x = inj_idx[k]
                key2 = f"{x['kind']}・{x['wrong']}"
                r["verdicts"].setdefault(key2, {})
                r["verdicts"][key2][vd] = r["verdicts"][key2].get(vd, 0) + 1
        for k2, val in r["verdicts"].items():
            if isinstance(val, dict):
                g = agg[part].setdefault(k2, {})
                for a, b in val.items():
                    g[a] = g.get(a, 0) + b
            else:
                agg[part][k2] = agg[part].get(k2, 0) + val
    Path(out).write_text(json.dumps(dict(summary=agg, rows=rows), ensure_ascii=False, indent=1))
    print(json.dumps(agg, ensure_ascii=False))


def fields_ok(c, t):
    """value・fy・span・kind の 4 つが正解と同じか(value は数の字の大きさで比べる)。"""
    m = t["meaning"] or {}
    try:
        vok = abs(abs(float(c.get("value"))) - float(t["value_text"].replace(",", ""))) < 1e-9
    except (TypeError, ValueError):
        vok = False
    return int(vok and num(c.get("fy")) == m.get("fy") and nf(str(c.get("span"))).strip() == m.get("span")
               and nf(str(c.get("kind"))).strip() == m.get("kind"))


def link(t, claims_v):
    """正解の数と、席の主張(判定)を、文の番号と数の字で結ぶ。同じ字が複数なら位置の近い物。"""
    if not t["pos"]:
        return None
    c = [v for v in claims_v if v.get("sentence") == t["sentence"] and nf(str(v.get("quote", ""))).lstrip("-△▲") == t["value_text"]]
    if not c:
        return None
    return min(c, key=lambda v: abs((v.get("start") or 0) - t["pos"][0]))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "make":
        make(*sys.argv[2:5])
    elif cmd == "judge":
        judge(*sys.argv[2:7])
    elif cmd == "score":
        score(*sys.argv[2:5])
