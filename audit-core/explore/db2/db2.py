"""便 DB2: 形 A(文だけ)と形 B(意味の申告)で、意味の取り違えと止めすぎを測る(封 SEAL.md)。

使い方(素材は信頼しないので python3 -I):
    python3 -I db2.py run <素材の folder> <席の答えの folder> <業種,...> <記録の json> <詳細の json(scratchpad)>
素材の folder: <業種>/data.xlsx。席の答え: <業種>_answer.json(BRIEF_v2 の形。item・period・segment・kind つき)。

規則は rules_a.py(形 A)と、この file の judge_b(形 B)。回ごとに凍らせる。
取り違えの作り方(make_swaps2)と数え方(元から旗の付いた札を除く)は封 §3 のとおりで、規則の見出しの読み方に頼らない。
"""
import copy
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules_a as A  # noqa: E402

db0 = A.db0
nf = A.nf


# ---------- 写し間違い(便 DB0 の照合。負の符号を落として照らす) ----------

def num_ok(n_text, v, m):
    t = nf(n_text).replace(",", "").replace("△", "").replace("▲", "").lstrip("-−")
    try:
        n = float(t)
    except ValueError:
        return False
    dec = len(t.split(".")[1]) if "." in t else 0
    return abs(n - abs(v) * float(m)) <= 0.5 * 10 ** (-dec) + 1e-9


def check_copy(book, summary):
    out = []
    for si, s in enumerate(summary):
        for ni, x in enumerate(s.get("numbers", [])):
            t = db0.parse_tag(x.get("tag", ""))
            ok = False
            if t and t[0] in book and book[t[0]].isnum(t[1], t[2]):
                v = book[t[0]].g[(t[1], t[2])]
                ok = nf(x["value_text"]) in nf(s["text"]) and num_ok(x["value_text"], v, x.get("multiplier", 1))
            out.append(dict(s=si, n=ni, ok=ok))
    return out


# ---------- 形 B: 意味の申告 ----------

def tokens(t):
    t = re.sub(r"[()（）\[\]【】「」・/,、。:：\-—\s]+", " ", nf(t))
    return {w for w in t.split() if len(w) >= 2}


def overlap(a, b):
    """a の語のどれかが b の字に入るか、b の語のどれかが a の字に入るか。"""
    na, nb = nf(a), nf(b)
    return any(w in nb for w in tokens(a)) or any(w in na for w in tokens(b))


def decl_period(p):
    p = nf(p)
    fy = None
    m = re.search(r"(20\d\d)年(3|３)月期|March\s*(20\d\d)|(\d\d)/3(?!\d)", p)
    if m:
        y = int(m.group(1) or m.group(3) or 2000 + int(m.group(4)))
        fy = y - 1
    else:
        ys = [int(y) for y in re.findall(r"(20\d\d)", p)] + [2000 + int(y) for y in re.findall(r"(?<!\d)(\d\d)年度", p)]
        fy = max(ys) if ys else None
    return dict(fy=fy, span=A.span_of(p), fc=bool(re.search(A.P_FC, p)),
                end=re.search(r"(\d{1,2})月末", p).group(1) if re.search(r"(\d{1,2})月末", p) else None)


def judge_b(book, summary):
    """形 B = 形 A の旗 + 申告と升の見出しの旗。"""
    base = A.judge(book, summary)
    fys = [decl_period(x.get("period", ""))["fy"] for s in summary for x in s.get("numbers", [])]
    fys = [y for y in fys if y]
    fymax = max(fys) if fys else None
    res = []
    k = 0
    for si, s in enumerate(summary):
        for ni, x in enumerate(s.get("numbers", [])):
            flags = list(base[k]["flags"])
            k += 1
            t = db0.parse_tag(x.get("tag", ""))
            if not t or t[0] not in book:
                res.append(dict(s=si, n=ni, tag=x.get("tag"), flags=flags or ["札の先なし"]))
                continue
            sh = book[t[0]]
            r, c = t[1], t[2]
            rh, ch = sh.row_header(r, c), sh.col_header(r, c)
            hp = A.header_period(ch)
            blk = sh.block_labels(r, c)[:2]
            item, seg, kind = x.get("item", ""), x.get("segment", "全社"), x.get("kind", "実績")
            dp = decl_period(x.get("period", ""))
            ti, hi = A.item_terms(item), A.item_terms(rh + " " + " ".join(blk[:1]))
            if ti and hi and not (ti & hi):
                flags.append("B 申告の項目と行の見出しが違う")
            if ti and not hi and re.search(A.OTHER_ITEM, nf(rh)):
                flags.append("B 申告の項目と行の見出し(別の種類)が違う")
            if kind in ("増減", "増減率") and ch.strip() and not hp["diff"]:
                flags.append("B 申告は増減・列は水準")
            if kind in ("実績", "予想") and hp["diff"]:
                flags.append("B 申告は水準・列は増減")
            if kind == "予想" and ch.strip() and not hp["fc"]:
                flags.append("B 申告は予想・列は実績")
            if kind == "実績" and hp["fc"]:
                flags.append("B 申告は実績・列は予想")
            if not hp["diff"] and not hp["fc"]:
                ymax = A.row_max_year(sh, r)
                if dp["fy"] and fymax and hp["year"] and ymax:
                    if (dp["fy"] < fymax) != (hp["year"] < ymax):
                        flags.append("B 申告の期(当期か前年か)と列が違う")
                hs = A.header_span(hp)
                if dp["span"] and hs and dp["span"] != hs:
                    flags.append(f"B 申告は{dp['span']}・列は{hs}")
                hm = re.search(r"/(\d{1,2})末", re.sub(r"\s", "", ch))
                if dp["end"] and hm and int(dp["end"]) != int(hm.group(1)):
                    flags.append("B 申告の月末と列が違う")
            if seg and seg not in ("全社", "連結") and not overlap(seg, rh + " " + " ".join(blk) + " " + sh.name + " " + ch):
                flags.append("B 申告の区分が札の先に無い")
            if (not seg or seg in ("全社", "連結")):
                rcore = re.sub(r"\(注\).*|（注）.*|\(.*?\)|（.*?）|[\s\-—*]+|[A-Za-z0-9]+", "", nf(rh))
                if rcore and not A.item_terms(rh) and not re.search(A.OTHER_ITEM, rh) and not re.search(A.LABEL_SKIP, rh) and len(rcore) >= 2:
                    flags.append("B 申告は全社・行は区分か製品")
            res.append(dict(s=si, n=ni, tag=x.get("tag"), flags=flags))
    return res


# ---------- 取り違えの作り方(見出しの読み方に頼らない) ----------

def make_swaps2(book, summary):
    out = []
    for si, s in enumerate(summary):
        for ni, x in enumerate(s.get("numbers", [])):
            t = db0.parse_tag(x.get("tag", ""))
            if not t or t[0] not in book or not book[t[0]].isnum(t[1], t[2]):
                continue
            sh = book[t[0]]
            r, c = t[1], t[2]
            m = float(x.get("multiplier", 1))
            rh0 = sh.row_header(r, c)
            cands = []
            cols = sorted((cc for (rr, cc) in sh.g if rr == r and cc != c and sh.isnum(rr, cc)), key=lambda z: (abs(z - c), z))
            cands += [("列ずらし", r, cc) for cc in cols[:3]]
            rows = sorted((rr for (rr, cc) in sh.g if cc == c and rr != r and abs(rr - r) <= 6 and sh.isnum(rr, cc)
                           and sh.row_header(rr, cc) != rh0), key=lambda z: (abs(z - r), z))
            cands += [("行ずらし", rr, c) for rr in rows[:3]]
            bl0 = sh.block_labels(r, c)[:1]
            same = [rr for (rr, cc) in sh.g if cc == c and rr != r and sh.isnum(rr, cc)
                    and sh.row_header(rr, cc) == rh0 and sh.block_labels(rr, cc)[:1] != bl0]
            cands += [("区分", rr, c) for rr in sorted(same)]
            for kind, rr, cc in cands:
                new = A.fmt_like(x["value_text"].lstrip("-△▲"), sh.g[(rr, cc)] * m)
                if new == x["value_text"].lstrip("-△▲"):
                    continue
                sm = copy.deepcopy(summary)
                y = sm[si]["numbers"][ni]
                sm[si]["text"] = sm[si]["text"].replace(x["value_text"].lstrip("-△▲"), new, 1)
                y["value_text"] = new
                y["tag"] = f"{t[0]}!{db0.colname(cc)}{rr}"
                out.append(dict(kind=kind, s=si, n=ni, summary=sm))
            u, tu = sh.unit(r, c), x.get("unit", "")
            if u in A.YEN and tu in A.YEN and u != tu:
                new = A.fmt_like(x["value_text"].lstrip("-△▲"), sh.g[(r, c)])
                if new != x["value_text"].lstrip("-△▲"):
                    sm = copy.deepcopy(summary)
                    y = sm[si]["numbers"][ni]
                    sm[si]["text"] = sm[si]["text"].replace(x["value_text"].lstrip("-△▲"), new, 1)
                    y["value_text"] = new
                    y["multiplier"] = 1
                    out.append(dict(kind="単位", s=si, n=ni, summary=sm))
    return out


def run(folder, ansdir, inds, out, detail_out):
    folder, ansdir = Path(folder), Path(ansdir)
    rows, detail = {}, {}
    for ind in inds.split(","):
        book = A.load_book(folder / ind / "data.xlsx")
        summary = json.loads((ansdir / f"{ind}_answer.json").read_text())["sentences"]
        base = {"A": A.judge(book, summary), "B": judge_b(book, summary)}
        flagged = {f: {(b["s"], b["n"]) for b in base[f] if b["flags"]} for f in base}
        sw = make_swaps2(book, summary)
        agg = {"A": {}, "B": {}}
        sw_detail = []
        for w in sw:
            ja = [b for b in A.judge(book, w["summary"]) if b["s"] == w["s"] and b["n"] == w["n"]][0]
            jb = [b for b in judge_b(book, w["summary"]) if b["s"] == w["s"] and b["n"] == w["n"]][0]
            d = dict(kind=w["kind"], s=w["s"], n=w["n"], tag=ja["tag"])
            for f, j in (("A", ja), ("B", jb)):
                if (w["s"], w["n"]) in flagged[f]:
                    d[f] = "除く"
                    continue
                k = agg[f].setdefault(w["kind"], [0, 0])
                k[0] += bool(j["flags"])
                k[1] += 1
                d[f] = j["flags"]
            sw_detail.append(d)
        # 写し間違い(便 DB0 の E4 と同じ書き換え・符号を落として照らす)
        rng = random.Random(20261202 + 200 + sum(map(ord, ind)))
        msum, done = db0.mutate(summary, rng)
        mc = check_copy(book, msum)
        copy_caught = sum(1 for dd in done if not [y for y in mc if y["s"] == dd["s"] and y["n"] == dd["n"]][0]["ok"])
        cc = check_copy(book, summary)
        rows[ind] = dict(
            tags=len(base["A"]), ask_A=len(flagged["A"]), ask_B=len(flagged["B"]),
            ask_AB=len(flagged["A"] | flagged["B"]), swaps=agg, copy=[copy_caught, len(done)],
            copy_ok=[sum(c["ok"] for c in cc), len(cc)],
        )
        detail[ind] = dict(ask_A=[b for b in base["A"] if b["flags"]], ask_B=[b for b in base["B"] if b["flags"]], swaps=sw_detail)
    tot = {}
    for f in ("A", "B"):
        a = {}
        for r in rows.values():
            for k, (x, y) in r["swaps"][f].items():
                a.setdefault(k, [0, 0])
                a[k][0] += x
                a[k][1] += y
        tot[f] = dict(止めすぎ=[sum(r[f"ask_{f}"] for r in rows.values()), sum(r["tags"] for r in rows.values())], 取り違え=a)
    tot["写し間違い"] = [sum(r["copy"][0] for r in rows.values()), sum(r["copy"][1] for r in rows.values())]
    tot["席の札の写しが合う"] = [sum(r["copy_ok"][0] for r in rows.values()), sum(r["copy_ok"][1] for r in rows.values())]
    Path(out).write_text(json.dumps(dict(summary=tot, rows=rows), ensure_ascii=False, indent=1))
    Path(detail_out).write_text(json.dumps(detail, ensure_ascii=False, indent=1))
    print(json.dumps(tot, ensure_ascii=False))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    dict(run=run)[cmd](*a)
