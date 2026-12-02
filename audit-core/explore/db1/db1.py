"""便 DB1: 札の先の見出しと文の言葉を照らし、意味の取り違えを止める(封 SEAL.md)。

使い方(素材は信頼しないので python3 -I):
    python3 -I db1.py run <素材の folder> <席の答えの folder> <業種,業種,...> <記録の json> <詳細の json(scratchpad)>
素材の folder: <業種>/data.xlsx。席の答え: <業種>_answer.json(便 DB0 の形)。

規則(K1〜K5)は作る組(便 DB0 の 3 社)だけを見て作る。測る組の素材を取る前に凍らせる。
規則が合わないと見た札は「人に聞く」(誤りと決めない)。
"""
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

sys.path.append("/Users/midoriko/Library/Python/3.9/lib/python/site-packages")
import openpyxl  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "db0"))
import db0  # noqa: E402

NUM = db0.NUM


def nf(t):
    return unicodedata.normalize("NFKC", str(t)).replace("\n", " ")


# ---------- 表を読む ----------

class Sheet:
    def __init__(self, ws):
        self.name = ws.title
        g = {}
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    g[(c.row, c.column)] = c.value
        # 結合した升は、範囲の全部に左上の値を広げる(見出しのため)
        self.merged_of = {}
        for mr in ws.merged_cells.ranges:
            v = g.get((mr.min_row, mr.min_col))
            for r in range(mr.min_row, mr.max_row + 1):
                for c in range(mr.min_col, mr.max_col + 1):
                    self.merged_of[(r, c)] = v
        self.g = g

    def val(self, r, c):
        v = self.g.get((r, c))
        if v is None:
            v = self.merged_of.get((r, c))
        return v

    def isnum(self, r, c):
        v = self.g.get((r, c))
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def isstr(self, r, c):
        v = self.val(r, c)
        return isinstance(v, str) and v.strip() != ""

    def year_row(self, r):
        """その行の数の升が全部 2000〜2035 の整数なら、年の見出しの行と見る。"""
        if not hasattr(self, "_yr"):
            self._yr = {}
        if r not in self._yr:
            vs = [v for (rr, cc), v in self.g.items() if rr == r and isinstance(v, (int, float)) and not isinstance(v, bool)]
            self._yr[r] = bool(vs) and all(isinstance(v, int) and 2000 <= v <= 2035 for v in vs)
        return self._yr[r]

    def first_data_col(self, r):
        cs = [c for (rr, c) in self.g if rr == r and self.isnum(rr, c)]
        return min(cs) if cs else None

    def row_header(self, r, c):
        return " ".join(nf(self.val(r, cc)) for cc in range(1, c) if self.isstr(r, cc))

    def col_header(self, r, c):
        """同じ列の上の字(結合を広げた後)。表の上の端(数の升の上の、字の続き)まで。"""
        parts = []
        rr = r - 1
        seen_text = False
        while rr >= 1 and len(parts) < 4:
            v = self.val(rr, c)
            if isinstance(v, str) and re.fullmatch(r"[\s\-—ー－–‐]*", v):
                rr -= 1
                continue
            if isinstance(v, str) and v.strip():
                if not parts or parts[-1] != nf(v):
                    parts.append(nf(v))
                seen_text = True
            elif isinstance(v, int) and not isinstance(v, bool) and self.year_row(rr):
                parts.append(str(v))
                seen_text = True
            elif self.isnum(rr, c) and seen_text:
                break
            rr -= 1
            if r - rr > 40:
                break
        return " / ".join(reversed(parts))

    def block_labels(self, r, c):
        """札の先の行より上で、左の列にだけ字が在り数の無い行(区画の名)。近い順に 3 つ。"""
        fdc = self.first_data_col(r) or c
        out = []
        for rr in range(r - 1, 0, -1):
            left = []
            for cc in range(1, fdc):
                if self.isstr(rr, cc) and nf(self.val(rr, cc)) not in left:
                    left.append(nf(self.val(rr, cc)))
            right = any(self.isstr(rr, cc) or self.isnum(rr, cc) for cc in range(fdc, fdc + 30))
            if left and not right:
                out.append(" ".join(left))
                if len(out) >= 3:
                    break
        return out

    def unit(self, r, c):
        best = None
        for (rr, cc), v in self.g.items():
            if isinstance(v, str):
                m = re.search(r"単位\s*[:：]?\s*(兆円|十億円|億円|百万円|千円|円)", nf(v))
                if m and rr <= r and (best is None or rr > best[0]):
                    best = (rr, m.group(1))
        return best[1] if best else None


YEN = {"兆円": 1e12, "十億円": 1e9, "億円": 1e8, "百万円": 1e6, "千円": 1e3, "円": 1}


# ---------- 言葉の型 ----------

ITEMS = [
    ("BASE", r"基礎収益"), ("GP", r"売上総利益"), ("EBITDA", r"EBITDA"),
    ("OP", r"営業利益|Operating profit"), ("ORD", r"経常利益"),
    ("NI", r"純利益|当期利益|中間利益|四半期利益|四半期\(当期\)利益|帰属する|Profit attributable"),
    ("REV", r"(?<!基礎)(売上収益|売上高|営業収益|(?<![総利])収益|Revenue)"),
    ("EQ", r"持分法"), ("TA", r"総\s*資\s*産|Total assets"), ("CAPEX", r"設備投資|Capital Investment"),
    ("EPS", r"EPS|1株当たり"), ("IMP", r"減損"),
]


def item_terms(t):
    t = nf(t)
    found = set()
    for k, p in ITEMS:
        if re.search(p, t):
            found.add(k)
    if "GP" in found:
        found.discard("REV")
    if "BASE" in found:
        found.discard("REV")
    return found


def last_item(t):
    t = nf(t)
    best, pos = None, -1
    for k, p in ITEMS:
        for m in re.finditer(p, t):
            if m.start() >= pos:
                best, pos = k, m.start()
    if best == "REV" and re.search(r"売上総利益", t[pos:]):
        best = "GP"
    return best


P_PRIOR = r"前年|前期|昨年|前年度|前年同期"
P_Q2 = r"第2四半期単独|第2四半期\s*\(7|7-9月|7〜9月|7~9月|2Q単独|第2四半期は|うち第2四半期"
P_Q1 = r"第1四半期|1Q|4-6月|4〜6月"
P_CUM = r"上期|中間|上半期|4〜9月|4~9月|4-9月|累計"
P_FC = r"予想|見通し|見込|計画|目標|予定"
P_DIFFWORD = r"^[^、。,]{0,8}(増|減|伸|差|改善|悪化|%|ポイント|上回|下回)"


def text_period(clause):
    c = nf(clause)
    if re.search(P_PRIOR, c):
        return "PRIOR"
    if re.search(P_Q2, c):
        return "Q2"
    if re.search(P_Q1, c):
        return "Q1"
    if re.search(P_CUM, c):
        return "CUM"
    return None


def header_period(h):
    """h は col_header の字(遠い段 / ... / 近い段)。属性ごとに近い段から見て最初に当たった段で決める。"""
    parts = [re.sub(r"\s", "", nf(x)) for x in str(h).split(" / ") if x.strip()][::-1]
    pats = dict(
        fc=r"予想|見通し|計画|Forecast|Outlook|予算|公表予想",
        diff=r"増減|差異|Change|YoY|前年比|前期比",
        cum=r"上期|累計|Apr-Sep|4月～9月|4月~9月|中間|H1|年度累計",
        q2=r"2Q|第2四半期|第２四半期|7-9|７-９|Jul-Sep|7月～9月",
        q1=r"1Q|第1四半期|4-6|Apr-Jun",
    )
    d = {}
    for k, pat in pats.items():
        lim = 2 if k == "diff" else 3 if k == "fc" else 4
        d[k] = any(re.search(pat, x) and (k != "diff" or len(x) <= 15) for x in parts[:lim])
    d["year"] = None
    for x in parts:
        ys = [int(y) for y in re.findall(r"(?:FY|^|\D)(20\d\d)(?:年度|\D|$)", x)]
        ys += [2000 + int(y) for y in re.findall(r"(?<!\d)(\d\d)年度", x)]
        ys += [2000 + int(y) for y in re.findall(r"(?<!\d)(\d\d)/\d+末", x)]
        ys += [2000 + int(y) for y in re.findall(r"FY(\d\d)H", x)]
        if ys:
            d["year"] = max(ys)
            break
    return d


# ---------- 札ごとの文脈 ----------

def contexts(sentence):
    """文の中の札つきの数ごとに、その数の前の句(前の数の後から)と後ろの字。"""
    txt = nf(sentence["text"])
    out, prev_end, used = [], 0, 0
    for x in sentence.get("numbers", []):
        vt = nf(x["value_text"])
        i = txt.find(vt, used)
        if i < 0:
            i = txt.find(vt)
        if i < 0:
            out.append((x, "", "", txt))
            continue
        out.append((x, txt[prev_end:i], txt[i + len(vt):i + len(vt) + 12], txt))
        prev_end = used = i + len(vt)
    return out


NOT_LABEL = r"\d|単位|合計|その他|うち|内|上期|下期|中間|累計|年度|四半期|円|ベース|%|率|予想|見通し|実績|計画|前年|当期|前期|増減|末|月|^[A-Za-z]{1,3}$"


def sheet_labels(sh):
    labs = set()
    for (r, c), v in sh.g.items():
        if isinstance(v, str) and v.strip():
            fdc = sh.first_data_col(r)
            if fdc is None or c < fdc:
                for part in re.split(r"[\s/()（）\[\]]+", nf(v)):
                    if 2 <= len(part) <= 30 and not item_terms(part) and not re.search(NOT_LABEL, part):
                        labs.add(part)
    return labs


OTHER_ITEM = r"費用|費|原価|損失|損益|資産|負債|資本|税|キャッシュ|フロー|償却|投資|配当|株式|人数|件数"
UNIT_HEAD = r"^(兆円|億円|円|百万円|千円|%|ポイント)?(の|も|と)?"


def difflike(after):
    a = nf(after)
    seg = re.split(r"\d", a, maxsplit=1)[0][:10]
    if re.search(r"を(上回|下回)|から", seg):
        return False
    return re.search(UNIT_HEAD + r"(大幅)?(増|減|伸|改善|悪化)", seg) is not None


def span_of(clause):
    c = nf(clause)
    if re.search(P_Q2, c):
        return "Q2"
    if re.search(P_Q1, c):
        return "Q1"
    if re.search(P_CUM, c):
        return "CUM"
    return None


def header_span(hp):
    return "CUM" if hp["cum"] else "Q2" if hp["q2"] else "Q1" if hp["q1"] else None


def row_max_year(sh, r):
    ys = []
    for (rr, cc) in sh.g:
        if rr == r and sh.isnum(rr, cc):
            hp = header_period(sh.col_header(rr, cc))
            if hp["year"] and not hp["fc"] and not hp["diff"]:
                ys.append(hp["year"])
    return max(ys) if ys else None


def judge(book, summary, cur_year_of=None):
    """札ごとに K1〜K5 の判定。返す: [{s, n, tag, flags:[..]}]。"""
    res = []
    labels_cache = {}
    doc_span = None
    for si, s in enumerate(summary):
        prev_item, prev_label, prev_fc = None, None, False
        ctxs = contexts(s)
        sent_span = (span_of(ctxs[0][1]) if ctxs else None) or doc_span
        doc_span = sent_span
        for ni, (x, before, after, txt) in enumerate(ctxs):
            flags = []
            t = db0.parse_tag(x.get("tag", ""))
            if not t or t[0] not in book:
                res.append(dict(s=si, n=ni, tag=x.get("tag"), flags=["札の先なし"]))
                continue
            sh = book[t[0]]
            r, c = t[1], t[2]
            rh, ch = sh.row_header(r, c), sh.col_header(r, c)
            hp = header_period(ch)
            blk = sh.block_labels(r, c)[:1]
            # K1 期
            prior = re.search(P_PRIOR, nf(before)) is not None
            span = span_of(before) or sent_span
            dl = difflike(after)
            if hp["diff"]:
                if not dl and not re.search(r"(増|減|差)\S{0,3}$", nf(before)):
                    flags.append("K1 増減の列だが文は増減と言わない")
            else:
                if dl:
                    flags.append("K1 文は増減・列は水準")
                ymax = row_max_year(sh, r)
                if not hp["fc"] and hp["year"] and ymax:
                    if prior and hp["year"] >= ymax:
                        flags.append("K1 文は前年・列は当期")
                    if not prior and hp["year"] < ymax:
                        flags.append("K1 文は当期・列は前年")
                hs = header_span(hp)
                if span and hs and span != hs:
                    flags.append(f"K1 文は{span}・列は{hs}")
                tm = re.search(r"(\d{1,2})月末", nf(before))
                hm = re.search(r"/(\d{1,2})末", re.sub(r"\s", "", ch))
                if tm and hm and int(tm.group(1)) != int(hm.group(1)):
                    flags.append("K1 月末が違う")
            # K2 実績と予想
            cl = nf(before)
            tfc = bool(re.search(P_FC, cl)) or (prev_fc and not re.search(r"上期|累計|実績|中間|第\d四半期|前年(?!比|同期比)|前期(?!比)", cl))
            if hp["fc"] and not tfc:
                flags.append("K2 列は予想・文は予想と言わない")
            if tfc and not hp["fc"] and not hp["diff"]:
                flags.append("K2 文は予想・列は実績")
            prev_fc = tfc
            # K3 項目
            ti = last_item(before) or prev_item
            hi = item_terms(rh + " " + sh.name + " " + " ".join(blk))
            other = re.search(OTHER_ITEM, nf(rh))
            if ti and ti not in hi and (hi or other):
                flags.append(f"K3 文は {ti}・行は {'/'.join(sorted(hi)) or '項目の字なし'}")
            prev_item = ti
            # K4 区分
            if sh.name not in labels_cache:
                labels_cache[sh.name] = sheet_labels(sh)
            labs = labels_cache[sh.name]
            said = [lb for lb in labs if lb in cl]
            said = [lb for lb in said if not any(lb != o and lb in o for o in said)]
            lab = max(said, key=len) if said else prev_label
            if lab:
                ctx = rh + " " + " ".join(blk)
                if lab not in ctx:
                    flags.append(f"K4 文の区分「{lab}」が札の先の区画に無い")
            prev_label = lab
            # K5 単位
            u = sh.unit(r, c)
            tu = x.get("unit", "")
            if u in YEN and tu in YEN:
                exp = YEN[u] / YEN[tu]
                if abs(float(x.get("multiplier", 1)) - exp) > 1e-9 * max(1, exp):
                    flags.append(f"K5 表は{u}・文は{tu}・倍率が合わない")
            res.append(dict(s=si, n=ni, tag=x.get("tag"), flags=flags))
    return res


def load_book(xlsx):
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    return {ws.title: Sheet(ws) for ws in wb.worksheets}


def cur_years(book):
    out = {}
    for name, sh in book.items():
        ys = []
        for (r, c) in sh.g:
            if sh.isnum(r, c):
                y = header_period(sh.col_header(r, c))["year"]
                if y:
                    ys.append(y)
        out[name] = max(ys) if ys else None
    return out


# ---------- 取り違えを作る ----------

def fmt_like(old, value):
    dec = len(old.split(".")[1]) if "." in old else 0
    s = f"{abs(value):,.{dec}f}" if "," in old else f"{abs(value):.{dec}f}"
    return s


def make_swaps(book, summary, seed):
    import copy
    rng = random.Random(seed)
    out = []
    for si, s in enumerate(summary):
        for ni, x in enumerate(s.get("numbers", [])):
            t = db0.parse_tag(x.get("tag", ""))
            if not t or t[0] not in book:
                continue
            sh = book[t[0]]
            r, c = t[1], t[2]
            m = float(x.get("multiplier", 1))
            hp0 = header_period(sh.col_header(r, c))
            rh0 = sh.row_header(r, c)
            cands = {}
            row_cells = [cc for (rr, cc) in sh.g if rr == r and cc != c and sh.isnum(rr, cc)]
            per = []
            fc = []
            for cc in sorted(row_cells, key=lambda z: abs(z - c)):
                hp = header_period(sh.col_header(r, cc))
                if hp["diff"] or hp0["diff"]:
                    continue
                if hp["fc"] and not hp0["fc"]:
                    fc.append(cc)
                elif not hp["fc"] and not hp0["fc"] and (hp["year"] != hp0["year"] or hp["cum"] != hp0["cum"] or hp["q2"] != hp0["q2"]):
                    per.append(cc)
            if per:
                cands["期"] = (r, per[0])
            if fc:
                cands["予想"] = (r, fc[0])
            col_rows = [rr for (rr, cc) in sh.g if cc == c and rr != r and sh.isnum(rr, cc) and abs(rr - r) <= 6 and sh.row_header(rr, cc) != rh0]
            if col_rows:
                cands["項目"] = (rng.choice(sorted(col_rows)), c)
            bl0 = sh.block_labels(r, c)[:1]
            same = [rr for (rr, cc) in sh.g if cc == c and rr != r and sh.isnum(rr, cc)
                    and sh.row_header(rr, cc) == rh0 and sh.block_labels(rr, cc)[:1] != bl0]
            if same:
                cands["区分"] = (min(same, key=lambda z: abs(z - r)), c)
            u, tu = sh.unit(r, c), x.get("unit", "")
            for kind, (rr, cc) in cands.items():
                v = sh.g[(rr, cc)]
                new = fmt_like(x["value_text"], v * m)
                if new == x["value_text"]:
                    continue
                sm = copy.deepcopy(summary)
                y = sm[si]["numbers"][ni]
                sm[si]["text"] = sm[si]["text"].replace(x["value_text"], new, 1)
                y["value_text"] = new
                y["tag"] = f"{t[0]}!{db0.colname(cc)}{rr}"
                out.append(dict(kind=kind, s=si, n=ni, summary=sm))
            if u in YEN and tu in YEN and u != tu:
                v = sh.g[(r, c)]
                new = fmt_like(x["value_text"], v)
                if new != x["value_text"]:
                    sm = copy.deepcopy(summary)
                    y = sm[si]["numbers"][ni]
                    sm[si]["text"] = sm[si]["text"].replace(x["value_text"], new, 1)
                    y["value_text"] = new
                    y["multiplier"] = 1
                    out.append(dict(kind="単位", s=si, n=ni, summary=sm))
    return out


def run(folder, ansdir, inds, out, detail_out, seed=20261203):
    folder, ansdir = Path(folder), Path(ansdir)
    rows, detail = {}, {}
    for ind in inds.split(","):
        book = load_book(folder / ind / "data.xlsx")
        cy = cur_years(book)
        summary = json.loads((ansdir / f"{ind}_answer.json").read_text())["sentences"]
        base = judge(book, summary, cy)
        ask = [b for b in base if b["flags"]]
        sw = make_swaps(book, summary, seed + sum(map(ord, ind)))
        kinds = {}
        sw_detail = []
        for w in sw:
            j = judge(book, w["summary"], cy)
            hit = [b for b in j if b["s"] == w["s"] and b["n"] == w["n"]][0]
            caught = bool(hit["flags"])
            k = kinds.setdefault(w["kind"], [0, 0])
            k[0] += caught
            k[1] += 1
            sw_detail.append(dict(kind=w["kind"], s=w["s"], n=w["n"], tag=hit["tag"], flags=hit["flags"], caught=caught))
        # 写し間違い(便 DB0 の E4 と同じ書き換え)
        sh0 = db0.sheets(folder / ind / "data.xlsx")
        rng = random.Random(20261202 + 100 + len(rows))
        msum, done = db0.mutate(summary, rng)
        mr = db0.check_one(sh0, msum)
        copy_caught = 0
        for d in done:
            x = msum[d["s"]]["numbers"][d["n"]]
            h = [y for y in mr if y["s"] == d["s"] and y["tag"] == x.get("tag") and y["value_text"] == x["value_text"]]
            copy_caught += bool(h and not h[0]["ok"])
        e3 = db0.check_one(sh0, summary)
        rows[ind] = dict(tags=len(base), ask=len(ask), swaps=kinds, copy_caught=[copy_caught, len(done)],
                         e3b=[sum(e["ok"] for e in e3), len(e3)])
        detail[ind] = dict(ask=ask, swaps=sw_detail)
    tot_tags = sum(r["tags"] for r in rows.values())
    tot_ask = sum(r["ask"] for r in rows.values())
    agg = {}
    for r in rows.values():
        for k, (a, b) in r["swaps"].items():
            agg.setdefault(k, [0, 0])
            agg[k][0] += a
            agg[k][1] += b
    summary = dict(止めすぎ=[tot_ask, tot_tags], 取り違え=agg,
                   写し間違い=[sum(r["copy_caught"][0] for r in rows.values()), sum(r["copy_caught"][1] for r in rows.values())])
    Path(out).write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))
    Path(detail_out).write_text(json.dumps(detail, ensure_ascii=False, indent=1))
    print(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    dict(run=run)[cmd](*a)
