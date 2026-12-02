"""便 DB12: 便 DB11 の db11.py を写し、封 SEAL.md §1 を直した物(期の言葉・月末の月・はっきり書いた年を読む前に、文の中の申告の項目名と区分名の字を伏せる)。

以下は DB7 の説明のまま。
便 DB7: 便 DB5 の db5.py(DB6 の形 A)を写し、封 SEAL.md §1 の 1〜4 を直した物(数字と年月の空白・成長率の言葉・かっこを挟む前年の言葉・増減と増減率の年度)。

以下は DB5 の説明のまま。
便 DB5: 便 DB4 の db4.py を写し、封 SEAL.md §1 の 1〜3 を直した物(決算期・月の範囲の言葉・年と月の照らしの種類)。

以下は DB4 の説明のまま。
便 DB4: 便 DB3 の db3.py を写し、封 SEAL.md §1 の 1〜3 を直した物(月末の月・前年の年・年の読みの範囲)。

以下は DB3 の説明のまま。
便 DB3: 列と行の意味の台帳で、札の取り違えを照らす。

使い方(素材は信頼しないので python3 -I):
    python3 -I db3.py run <素材の folder> <台帳の folder> <席の答えの folder> <業種,...> <記録の json> <詳細の json(scratchpad)>
    python3 -I db3.py agree <素材の folder> <台帳の folder> <業種,...> <記録の json>
素材の folder: <業種>/data.xlsx。台帳: <業種>_L1.json(・_L2.json)。席の答え: <業種>_answer.json(BRIEF_writer の形)。

照らす 3 つ(封 §1): (a) 写し(便 DB2 の check_copy)・(b) 札の先の台帳の意味と申告・(c) 文の言葉と申告。
(c) は会社によらない言葉の表(SPAN_WORDS など)と、その社の台帳に在る項目と区分の名だけを使う。見出しの字は読まない。
取り違えの作り方は便 DB2 の make_swaps2(形 1)。形 2 は申告も移した先の台帳の意味に替える。
"""
import copy
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "db2"))
import db2  # noqa: E402

A = db2.A
db0 = db2.db0
nf = A.nf

FIELDS = ("item", "segment", "fy", "span", "kind", "month")


# ---------- 台帳 ----------

def col_index(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


class Ledger:
    def __init__(self, data):
        self.cells, self.cols, self.rows = {}, {}, {}
        for s in data.get("sheets", []):
            name = s.get("sheet")
            for b in s.get("blocks", []):
                r0, r1 = b.get("rows", [0, 0])
                for col, m in b.get("columns", {}).items():
                    self.cols.setdefault((name, col_index(col.strip().upper())), []).append((int(r0), int(r1), m))
            for r, m in s.get("rows", {}).items():
                self.rows[(name, int(r))] = m
            for a1, m in s.get("cells", {}).items():
                mm = re.fullmatch(r"([A-Z]+)(\d+)", a1.strip().upper())
                if mm:
                    self.cells[(name, int(mm.group(2)), col_index(mm.group(1)))] = m
        self.fye = int(data.get("fiscal_year_end_month") or 3)
        self.items = {nf(m.get("item", "")) for m in list(self.rows.values()) + list(self.cells.values()) if m.get("item")}
        self.segments = {nf(m.get("segment", "")) for m in list(self.rows.values()) + list(self.cells.values()) if m.get("segment")}

    def meaning(self, sheet, r, c):
        if (sheet, r, c) in self.cells:
            return norm_meaning(self.cells[(sheet, r, c)])
        colm = None
        for r0, r1, m in self.cols.get((sheet, c), []):
            if r0 <= r <= r1:
                colm = m
        rowm = self.rows.get((sheet, r))
        if colm is None or rowm is None:
            return None
        return norm_meaning({**colm, **rowm})


def norm_meaning(m):
    out = {}
    for k in FIELDS:
        v = m.get(k)
        if k == "fy" or k == "month":
            try:
                v = int(v) if v not in (None, "", "null") else None
            except (TypeError, ValueError):
                v = None
        else:
            v = nf(v).strip() if v is not None else ""
        out[k] = v
    if out["span"] != "AT":
        out["month"] = None
    return out


# ---------- (c) 文の言葉と申告(会社によらない言葉の表) ----------

SPAN_WORDS = [
    # (言葉, その言葉と両立する span)
    # DB5 §1-1・2: 「A〜B月」の言葉はこの表から外し、決算期で読む(month_range_spans)
    (r"上期|上半期|中間期|中間連結|第2四半期累計|第2四半期まで|上期累計", {"H1"}),
    (r"第3四半期累計|第3四半期まで|9か月|9カ月|9ヶ月", {"9M"}),
    (r"通期|通年|年間|年度計|期末予想", {"FY"}),
    (r"(?<!累計)(?<!まで)第1四半期(?!累計|まで)", {"Q1"}),
    (r"第2四半期(?!累計|まで|末)", {"Q2", "H1"}),
    (r"第3四半期(?!累計|まで|末)", {"Q3"}),
    (r"第4四半期(?!累計|まで|末)", {"Q4"}),
    (r"\d{1,2}月末|期末時点|末時点|残高", {"AT"}),
]
FC_WORDS = r"予想|見通し|見込|計画|目標|予定|ガイダンス"
DIFF_WORDS = r"前年同期比|前年比|前期比|前年度比|同期比|増減|差|成長率|伸び率|増減率|YonY|YoY|QonQ"  # DB7 §1-2: 成長率の言葉
DIFF_AFTER = r"^(兆円|十億円|億円|百万円|千円|円|%|ポイント|pt|人|件)?[)）]?([(（][^)）]{0,12}[)）])?(の)?(増|減|改善|悪化|上昇|低下)"
PRIOR_WORDS = r"前年同期|前年|前期|前年度|昨年"


def window(text, value_text, prev_end):
    """その数の前(前の数の後から)と、後の 8 字。"""
    t = nf(text)
    v = nf(value_text)
    pat = r"(?<![\d.,第QFY])" + re.escape(v) + r"(?![\d]|四半期|年|月|期|か月|カ月|ヶ月)"
    m = re.compile(pat).search(t, prev_end) or re.compile(pat).search(t)
    if not m:
        return t, t, len(t)
    i = m.start()
    return t[prev_end:i], t[i + len(v):i + len(v) + 8], i + len(v)


FYE = 3  # 決算の月。judge が台帳から入れる(DB5 §1-1)


def month_range_spans(a, b):
    """「A〜B月」を決算期から数えた期に読む。読めなければ None。"""
    s = FYE % 12 + 1
    oa, ob = (a - s) % 12, (b - s) % 12
    if oa == 0:
        return {2: {"Q1"}, 5: {"H1"}, 8: {"9M"}, 11: {"FY"}}.get(ob)
    if ob - oa == 2 and oa % 3 == 0:
        return {"Q%d" % (oa // 3 + 1)}
    return None


def nearest_span(txt):
    best = None
    for m in re.finditer(r"(?<!\d)(\d{1,2})月?[〜~\-ー–](\d{1,2})月(?!末)", txt):
        sp = month_range_spans(int(m.group(1)), int(m.group(2)))
        if sp and (best is None or m.end() > best[0]):
            best = (m.end(), sp, m.group(0))
    for pat, spans in SPAN_WORDS:
        for m in re.finditer(pat, txt):
            if best is None or m.end() > best[0]:
                best = (m.end(), spans, m.group(0))
    return best


def nearest_year(txt):
    """数の前のいちばん近い年の書き方を年度の数に(3 月決算の読み。会社によらない決まった読み)。"""
    best = None
    for m in re.finditer(r"(20\d\d)年(\d{1,2})月(末|期)|(20\d\d)年度|FY(20\d\d)", txt):
        if m.group(1):
            y, mo = int(m.group(1)), int(m.group(2))
            # DB5 §1-1: 決算期で年度に直す(年度 = 期の始まりの年)
            if m.group(3) == "期":
                fy = y if FYE == 12 else y - 1
            else:
                fy = y if mo >= FYE % 12 + 1 else y - 1
        else:
            fy = int(m.group(4) or m.group(5))
        best = (m.end(), fy, m.group(0))
    return best


def strip_paren(t):
    """DB7 §1-3: かっこ(20 字まで)を飛ばして読む。"""
    return re.sub(r"[(（][^()（）]{0,20}[)）]", "", t)


BASE_AFTER_YEAR = r"^(上期|下期|上半期|中間期|通期|第\d四半期|末|[)）])*(の)?(から|比|に比べ|対比|と比べ|と比較|に対し)"  # DB9 §1-3: と比べ・と比較・に対し
BASE_AFTER_MONTH = r"^(時点)?(の)?(から|比|に比べ|対比|と比べ|と比較|に対し)"  # DB11 §1: 比べる元の月末


def mask_names(t, decl):
    """DB12 §1: 文の中の申告の項目名と区分名の字を、同じ長さの記号で伏せる(期・月末・年の読みだけに使う)。"""
    for name in (decl.get("item"), decl.get("segment")):
        if name and name != "全社":
            n = nf(str(name))
            if n:
                t = t.replace(n, "□" * len(n))
    return t


def text_flags(before, after, decl, ledger, fymax, prefix="", head=""):
    flags = []
    before_np = strip_paren(before)
    mb, mp, mh = mask_names(before, decl), mask_names(prefix, decl), mask_names(head, decl)  # DB12 §1
    # 期の言葉: 数の前(前の数の後から)のいちばん近い言葉。無ければ文の頭からの中で
    best = nearest_span(mb) or nearest_span(mp)
    if best and decl["span"] and decl["span"] not in best[1]:
        flags.append(f"c 文は{best[2]}・申告は{decl['span']}")
    # 予想か実績か
    fc_text = bool(re.search(FC_WORDS, before))
    if not fc_text and not before.strip("、,(（ ") == "":
        pass
    m_fc = [m.end() for m in re.finditer(FC_WORDS, prefix)]
    m_act = [m.end() for m in re.finditer(r"実績", prefix)]
    fc_ctx = fc_text or (bool(m_fc) and (not m_act or max(m_fc) > max(m_act)) and not nearest_span(before))
    if decl["kind"] == "予想" and not re.search(FC_WORDS, prefix + after):
        flags.append("c 申告は予想・文に予想の言葉なし")
    if decl["kind"] == "実績" and fc_ctx and not re.search(r"実績", before[-12:]):
        flags.append("c 申告は実績・文は予想")
    # 増減か水準か
    # DB9 §1-2: 増減率の札で数のすぐ後が %・ポイントなら、文の頭から数までの増減の言葉で増減の文と読む
    pct0 = bool(re.match(r"^\s*(%|％|ポイント|pt)", after))
    diff_text = ((decl["kind"] == "増減率" and pct0 and bool(re.search(DIFF_WORDS, prefix)))
                 or bool(re.search(DIFF_AFTER, after)) or bool(re.search(DIFF_WORDS + r"[^、。]{0,4}$", before))
                 or bool(re.search(r"(前年同期|前年度|前年|前期|前四半期|期首|3月末)(から|比|に比べ|に対し)[^、。0-9]{0,4}$", before_np)))
    if decl["kind"] in ("増減", "増減率") and not diff_text:
        flags.append("c 申告は増減・文は水準")
    if decl["kind"] in ("実績", "予想") and diff_text:
        flags.append("c 申告は水準・文は増減")
    # 額か率か(増減と増減率)
    pct = bool(re.match(r"^\s*(%|％|ポイント|pt)", after))
    if decl["kind"] == "増減率" and not pct:
        flags.append("c 申告は増減率・文は額")
    if decl["kind"] == "増減" and re.match(r"^\s*(%|％)", after):
        flags.append("c 申告は増減(額)・文は率")
    # 当期か前年か: 前年の言葉、なければ文にはっきり書いた年
    if decl["fy"] and fymax and decl["kind"] not in ("増減", "増減率"):  # DB5 §1-3
        prior_text = bool(re.search(PRIOR_WORDS, before))
        # DB4 §1-3: 数の前に年が無ければ、文の最初の数より前(head)だけから探す
        yr = nearest_year(mb) or (None if prior_text else nearest_year(mh))
        if yr:  # DB7 §1-3: 年がはっきり書いてあれば、前年の言葉が在っても年で照らす
            if yr[1] != decl["fy"]:
                flags.append(f"c 文は{yr[2]}・申告は fy {decl['fy']}")
        elif decl["fy"] < fymax and not prior_text:
            flags.append("c 申告は前年・文に前年の言葉なし")
        # DB4 §1-2: 前年の言葉があれば、申告の fy は要約の中の最も新しい fy − 1
        # DB8 §1-2: はっきり書いた年があれば年だけで照らす(前年の言葉の 2 つの照らしはかけない)
        if not yr and prior_text and decl["fy"] < fymax - 1:
            flags.append(f"c 文は前年・申告は fy {decl['fy']}(前年は {fymax - 1})")
        if not yr and decl["fy"] == fymax and prior_text and not re.search(r"(当期|今期|当年|当上期|今上期)", before):
            # DB8 凍らせの後の直し: 前年の言葉がかっこの中にしか無い時は照らさない(凍らせた版はここで落ちた)
            last = max((m.end() for m in re.finditer(PRIOR_WORDS, before_np)), default=-1)
            if last >= 0 and last >= len(before_np) - 10:  # DB7 §1-3: かっこを飛ばして読む
                flags.append("c 申告は当期・文は前年")
    # DB7 §1-4: 増減と増減率にも、数の前に年がはっきり書いてあれば年度の照らしをかける(年の後が「から・比」なら基準の年なので外す)
    if decl["fy"] and decl["kind"] in ("増減", "増減率"):
        yb, ysrc = nearest_year(mb), mb
        if not yb:  # DB9 §1-4: 数の前に年が無ければ、文の最初の数より前(head)から探す
            yb, ysrc = nearest_year(mh), mh
        if yb and not re.match(BASE_AFTER_YEAR, ysrc[yb[0]:]) and yb[1] != decl["fy"]:
            flags.append(f"c 文は{yb[2]}・申告は fy {decl['fy']}")
    # DB4 §1-1: 月末の月
    mm = list(re.finditer(r"(\d{1,2})月末", mb)) or list(re.finditer(r"(\d{1,2})月末", mh))
    if decl["span"] == "AT" and decl["kind"] not in ("増減", "増減率") and mm and decl["month"] and int(mm[-1].group(1)) != decl["month"]:
        flags.append(f"c 文は{mm[-1].group(0)}・申告は {decl['month']} 月")
    # DB11 §1: 増減と増減率の札にも月末の月を照らす。後に「から・比」などが続く月末は比べる元として外す
    if decl["span"] == "AT" and decl["kind"] in ("増減", "増減率") and decl["month"]:
        for src in (mb, mh):
            ms = [m for m in re.finditer(r"(\d{1,2})月末", src) if not re.match(BASE_AFTER_MONTH, src[m.end():])]
            if ms:
                if int(ms[-1].group(1)) != decl["month"]:
                    flags.append(f"c 文は{ms[-1].group(0)}・申告は {decl['month']} 月")
                break
    # 項目: 数の前のいちばん近い台帳の項目の名
    for txt in (before, prefix):
        f = name_flag(txt, decl["item"], ledger.items, "項目", strip_diff=decl["kind"] in ("増減", "増減率"))
        if f is not None:
            flags += f
            break
    if decl["kind"] == "構成比" and not re.search(r"構成比|比率|割合|シェア|占め", prefix + after):
        flags.append("c 申告は構成比・文に構成比の言葉なし")
    segs = ledger.segments - {"全社"}
    if decl["segment"] and decl["segment"] != "全社":
        core = re.sub(r"(事業)?(セグメント|グループ|分野|部門)$", "", decl["segment"])
        if core and core not in prefix:
            flags.append(f"c 申告は区分「{decl['segment']}」・文に名なし")
    if segs:
        for txt in (before, prefix):
            f = name_flag(txt, decl["segment"], segs, "区分")
            if f is not None:
                flags += f
                break
    return flags


CORE_DROP = r"前年同期比|前年度比増減率|前年度比|前年比|前期比|同期比|増減率|増減|YonY|YoY|QonQ|\(%\)|[\s　]"


def diff_core(name):
    """DB9 §1-1: 増減の言葉と空白とかっこを除いた項目の名。"""
    t = re.sub(CORE_DROP, "", nf(name))
    return re.sub(r"[(（][)）]", "", t)


DIFF_BASES = {"前年": r"前年同期比|前年度比|前年比|YonY|YoY", "前期": r"前期比|前四半期比|QonQ|QoQ"}


def diff_base(t):
    """DB9 §1-1: 比べる元(前年か前期か)の種類の組。項目の名の核が同じでも、比べる元が違えば別の項目。"""
    return {k for k, pat in DIFF_BASES.items() if re.search(pat, nf(t))}


def name_flag(before, declared, names, label, strip_diff=False):
    """数の前のいちばん近い台帳の名と申告を比べる。名が 1 つも無ければ None(判断しない)。"""
    hits = []
    for n in names:
        if len(n) < 2:
            continue
        j = before.rfind(n)
        if j >= 0:
            hits.append((j + len(n), len(n), n))
    if not hits:
        return None
    end = max(h[0] for h in hits)
    near = [h[2] for h in hits if h[0] == end]
    near = max(near, key=len)
    d = nf(declared)
    if d and d == near:
        return []
    if strip_diff and d and diff_core(d) == diff_core(near) and diff_base(d) <= diff_base(before):  # DB9 §1-1
        return []
    return [f"c 文は{label}「{near}」・申告は「{d}」"]


# ---------- 照らす ----------

def judge(book, ledger, summary):
    global FYE
    FYE = ledger.fye
    decls = [x for s in summary for x in s.get("numbers", [])]
    fys = [norm_meaning(x)["fy"] for x in decls if norm_meaning(x)["fy"]]
    # DB8 §1-1: 最も新しい年度は実績の札から(実績の札が無ければ全部の札から)
    fys_act = [norm_meaning(x)["fy"] for x in decls if norm_meaning(x)["fy"] and norm_meaning(x)["kind"] == "実績"]
    fymax = max(fys_act) if fys_act else (max(fys) if fys else None)
    res = []
    for si, s in enumerate(summary):
        prev = 0
        for ni, x in enumerate(s.get("numbers", [])):
            flags = []
            decl = norm_meaning(x)
            t = db0.parse_tag(x.get("tag", ""))
            if not t or t[0] not in book or not book[t[0]].isnum(t[1], t[2]):
                flags.append("b 札の先なし")
            else:
                m = ledger.meaning(t[0], t[1], t[2])
                if m is None:
                    flags.append("b 台帳に無い")
                else:
                    for k in FIELDS:
                        if m[k] != decl[k]:
                            flags.append(f"b {k} 台帳={m[k]} 申告={decl[k]}")
            p0 = prev
            # DB7 §1-1: 数字と年・月の間の空白を詰めてから照らす
            stext = re.sub(r"(?<=\d)\s+(?=[年月])|(?<=[年月])\s+(?=\d)", "", nf(s["text"]))
            before, after, prev = window(stext, x["value_text"].lstrip("-△▲"), prev)
            prefix = stext[:prev - len(nf(x["value_text"].lstrip("-△▲")))] if prev else stext
            if ni == 0:
                head = prefix
            flags += text_flags(before, after, decl, ledger, fymax, prefix, head)
            res.append(dict(s=si, n=ni, tag=x.get("tag"), flags=flags))
    return res


def swaps(book, ledger, summary):
    out = []
    for w in db2.make_swaps2(book, summary):
        y = w["summary"][w["s"]]["numbers"][w["n"]]
        x0 = summary[w["s"]]["numbers"][w["n"]]
        t0, t1 = db0.parse_tag(x0["tag"]), db0.parse_tag(y["tag"])
        m0 = ledger.meaning(*t0) if t0 and t0[0] in book else None
        m1 = ledger.meaning(*t1) if t1 and t1[0] in book else None
        same = m0 is not None and m1 is not None and m0 == m1
        out.append(dict(form=1, kind=w["kind"], s=w["s"], n=w["n"], summary=w["summary"], same=same, target_in=m1 is not None))
        if m1 is not None and not same:
            sm = copy.deepcopy(w["summary"])
            z = sm[w["s"]]["numbers"][w["n"]]
            z.update({k: m1[k] for k in FIELDS})
            out.append(dict(form=2, kind=w["kind"], s=w["s"], n=w["n"], summary=sm, same=False, target_in=True))
    return out


def run(folder, ldir, ansdir, inds, out, detail_out):
    folder, ldir, ansdir = Path(folder), Path(ldir), Path(ansdir)
    rows, detail = {}, {}
    for ind in inds.split(","):
        book = A.load_book(folder / ind / "data.xlsx")
        ledger = Ledger(json.loads((ldir / f"{ind}_L1.json").read_text()))
        summary = json.loads((ansdir / f"{ind}_answer.json").read_text())["sentences"]
        cc = db2.check_copy(book, summary)
        copy_ok = {(c["s"], c["n"]) for c in cc if c["ok"]}
        base = judge(book, ledger, summary)
        flagged = {(b["s"], b["n"]) for b in base if b["flags"]}
        over = [b for b in base if (b["s"], b["n"]) in copy_ok and b["flags"]]
        by = {"a": len(cc) - len(copy_ok)}
        for b in over:
            for p in {f.split(" ")[0] for f in b["flags"]}:
                by[p] = by.get(p, 0) + 1
        agg, sw_detail, same_n = {}, [], 0
        for w in swaps(book, ledger, summary):
            if (w["s"], w["n"]) in flagged or (w["s"], w["n"]) not in copy_ok:
                continue
            if w["same"]:
                same_n += 1
                continue
            j = [b for b in judge(book, ledger, w["summary"]) if b["s"] == w["s"] and b["n"] == w["n"]][0]
            key = f"形{w['form']} {w['kind']}"
            k = agg.setdefault(key, [0, 0])
            k[0] += bool(j["flags"])
            k[1] += 1
            sw_detail.append(dict(key=key, s=w["s"], n=w["n"], tag=j["tag"], target_in=w["target_in"], flags=j["flags"]))
        rng = random.Random(20261202 + 300 + sum(map(ord, ind)))
        msum, done = db0.mutate(summary, rng)
        mc = db2.check_copy(book, msum)
        copy_caught = sum(1 for dd in done if not [y for y in mc if y["s"] == dd["s"] and y["n"] == dd["n"]][0]["ok"])
        rows[ind] = dict(tags=len(base), copy_ok=len(copy_ok), over=len(over), over_by=by, swaps=agg, same_meaning=same_n,
                         copy=[copy_caught, len(done)])
        detail[ind] = dict(over=over, swaps=sw_detail)
    tot = dict(止めすぎ=[sum(r["over"] for r in rows.values()), sum(r["copy_ok"] for r in rows.values())],
               写し間違い=[sum(r["copy"][0] for r in rows.values()), sum(r["copy"][1] for r in rows.values())],
               移した先も同じ意味=sum(r["same_meaning"] for r in rows.values()))
    sw = {}
    for r in rows.values():
        for k, (a, b) in r["swaps"].items():
            sw.setdefault(k, [0, 0])
            sw[k][0] += a
            sw[k][1] += b
    tot["取り違え"] = dict(sorted(sw.items()))
    Path(out).write_text(json.dumps(dict(summary=tot, rows=rows), ensure_ascii=False, indent=1))
    Path(detail_out).write_text(json.dumps(detail, ensure_ascii=False, indent=1))
    print(json.dumps(tot, ensure_ascii=False))


def agree(folder, ldir, inds, out):
    folder, ldir = Path(folder), Path(ldir)
    rows = {}
    for ind in inds.split(","):
        book = A.load_book(folder / ind / "data.xlsx")
        l1 = Ledger(json.loads((ldir / f"{ind}_L1.json").read_text()))
        l2 = Ledger(json.loads((ldir / f"{ind}_L2.json").read_text()))
        both = per = seg = only1 = only2 = 0
        for name, sh in book.items():
            for (r, c) in sh.g:
                if not sh.isnum(r, c):
                    continue
                m1, m2 = l1.meaning(name, r, c), l2.meaning(name, r, c)
                if m1 and m2:
                    both += 1
                    per += all(m1[k] == m2[k] for k in ("fy", "span", "kind", "month"))
                    seg += m1["segment"] == m2["segment"]
                elif m1:
                    only1 += 1
                elif m2:
                    only2 += 1
        rows[ind] = dict(both=both, period_kind_same=per, segment_same=seg, only_L1=only1, only_L2=only2)
    tot = {k: sum(r[k] for r in rows.values()) for k in ("both", "period_kind_same", "segment_same", "only_L1", "only_L2")}
    old = json.loads(Path(out).read_text()) if Path(out).exists() else {}
    old["台帳の揺れ"] = dict(summary=tot, rows=rows)
    Path(out).write_text(json.dumps(old, ensure_ascii=False, indent=1))
    print(json.dumps(tot, ensure_ascii=False))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    dict(run=run, agree=agree)[cmd](*a)
