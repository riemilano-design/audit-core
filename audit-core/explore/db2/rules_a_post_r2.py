"""便 DB2 の形 A の規則(便 DB1 の db1.py を写して直した物。DB1 の file は凍らせたまま)。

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
            if isinstance(v, str) and re.fullmatch(r"[\s\-—ー－–‐]*|\s*[-+−△▲]?[\d.,]+\s*%?\s*", v):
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
            if r - rr > 150:
                break
        if not any(re.search(YEAR_PAT, re.sub(r"\s", "", p)) for p in parts):
            rr2 = rr
            while rr2 >= 1 and r - rr2 <= 200:
                v = self.val(rr2, c)
                if isinstance(v, str) and re.search(YEAR_PAT, re.sub(r"\s", "", nf(v))):
                    parts.append(nf(v))
                    break
                rr2 -= 1
        if not any(re.search(YEAR_PAT, re.sub(r"\s", "", p)) for p in parts):
            for rr3 in range(r - 1, max(0, r - 150), -1):
                if self.isnum(rr3, c) and not self.year_row(rr3):
                    continue
                for cc in range(c, 0, -1):
                    v = self.val(rr3, cc)
                    if isinstance(v, str) and re.search(YEAR_PAT, re.sub(r"\s", "", nf(v))):
                        parts.append(nf(v))
                        break
                    if self.isnum(rr3, cc) and not self.year_row(rr3):
                        break
                else:
                    continue
                break
        return " / ".join(reversed(parts))

    def outer_label(self, r, c):
        """札の先の行の見出しより左の列を上へ辿り、最初に当たった字(字下げの外側の区分の名)。"""
        cols = [cc for cc in range(1, c) if self.isstr(r, cc)]
        if not cols:
            return None
        lc = min(cols)
        for rr in range(r, max(0, r - 60), -1):
            left = []
            for cc in range(1, lc):
                if self.isstr(rr, cc) and nf(self.val(rr, cc)) not in left:
                    left.append(nf(self.val(rr, cc)))
            left = [x for x in left if re.search(r"[A-Za-z\u3040-\u30ff\u4e00-\u9fff]{2,}", x)]
            if left:
                return " ".join(left)
        return None

    def sibling_heads(self, c):
        """同じ列の数の行の、いちばん近い区画の名の集まり(隣の区分の見出し)。"""
        if not hasattr(self, "_sib"):
            self._sib = {}
        if c not in self._sib:
            heads = {}
            for (rr, cc) in self.g:
                if cc == c and self.isnum(rr, cc):
                    b = self.block_labels(rr, cc)[:1]
                    if b:
                        heads[b[0]] = heads.get(b[0], 0) + 1
            self._sib[c] = {h for h in heads} if len(heads) >= 2 else set()
        return self._sib[c]

    def block_labels(self, r, c):
        """札の先の行の外側の区分の名(在れば先頭)と、上の数の無い行(区画の名)。近い順に 3 つ。"""
        fdc = self.first_data_col(r) or c
        out = []
        ol = self.outer_label(r, c)
        if ol:
            out.append(ol)
        for rr in range(r - 1, 0, -1):
            left = []
            for cc in range(1, fdc):
                if self.isstr(rr, cc) and nf(self.val(rr, cc)) not in left:
                    left.append(nf(self.val(rr, cc)))
            right = any(self.isstr(rr, cc) or self.isnum(rr, cc) for cc in range(fdc, fdc + 30))
            left = [x for x in left if re.search(r"[A-Za-z\u3040-\u30ff\u4e00-\u9fff]{2,}", x)]
            if left and not right:
                out.append(" ".join(left))
                if len(out) >= 3:
                    break
        return out

    def unit(self, r, c):
        rh = re.sub(r"\s", "", self.row_header(r, c))
        if re.search(r"\((円|yen)\)|inyen|\(円\)|（円）|1株当たり|EPS|BPS|DPS|配当", rh):
            return "円"
        if re.search(r"\(%\)|（%）|率|比率|Ratio|margin|Margin|ROE|ROA", rh):
            return "%"
        if re.search(r"\(人\)|（人）|人数|従業員|\(件\)|件数|\(台\)|台数|千台|\(千", rh):
            return "数"
        best = None
        for (rr, cc), v in self.g.items():
            if isinstance(v, str):
                m = re.search(r"単位\s*[:：]?\s*(兆円|十億円|億円|百万円|千円|円)", nf(v))
                if m and rr <= r and (best is None or rr > best[0]):
                    best = (rr, m.group(1))
        return best[1] if best else None


YEAR_PAT = r"FY20\d\d|20\d\d年度|(?<!\d)\d\d年度|(?<!\d)\d\d/\d+末|FY\d\dH|FY\d\d(?!\d)|20\d\d年\d+月期|\d\d/3(?!\d)"

YEN = {"兆円": 1e12, "十億円": 1e9, "億円": 1e8, "百万円": 1e6, "千円": 1e3, "円": 1}


# ---------- 言葉の型 ----------

ITEMS = [
    ("BASE", r"基礎収益"), ("GP", r"売上総利益"), ("EBITDA", r"EBITDA"),
    ("OP", r"営業利益|(?i:operating\s*(profit|income))"), ("ORD", r"経常利益"),
    ("NI", r"純利益|当期利益|中間利益|四半期利益|四半期\(当期\)利益|帰属する|(?i:profit\s*attributable)|(?i:net\s*income)"),
    ("REV", r"(?<!基礎)(売上収益|売上高|営業収益|(?<![総利])収益|Revenue)"),
    ("EQ", r"持分法"), ("TA", r"総\s*資\s*産|資産合計|資産の部合計|(?i:total\s*assets)"), ("CAPEX", r"設備投資|Capital Investment"),
    ("EPS", r"EPS|DPS|[1一]株当たり|(?i:per\s*share)"), ("IMP", r"減損"),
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
P_Q2 = r"第2四半期単独|第2四半期\s*\(7|7-9月|7〜9月|7~9月|2Q単独|第2四半期(?!累計|決算|末|連結累計|まで|\(累計)"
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
        fc=r"予想|見通し|計画|Forecast|Outlook|予算|公表予想|(?<!\d)\d{2,4}E(?![a-z])|\(予\)|（予）|見込",
        diff=r"増減|差異|[Cc]hange|[Cc]hg|YoY|y/y|前年比|前期比|前年同期比|伸び率|成長率|[Gg]rowth|Variance|Diff",
        cum=r"上期|累計|Apr-Sep|4月～9月|4月~9月|中間|H1|1H|年度累計|YTD|Apr\.?-Sep|Total\(Apr|6M|6ヶ月|6か月|上半期",
        q2=r"7-9|７-９|Jul\.?-Sep|7月～9月|7月~9月|2Q単独|Q2単独|3ヶ月|3か月|会計期間",
        q1=r"4-6|Apr\.?-Jun|4月～6月|1Q単独",
        q3=r"10-12|Oct\.?-Dec|10月～12月|3Q単独",
        q4=r"(?<!\d)1-3(?!\d)|Jan\.?-Mar|1月～3月|4Q単独",
        fy=r"通期|通年|年間|FullYear|年度計|FY計|Annual",
    )
    d = {}
    for k, pat in pats.items():
        lim = 3 if k in ("diff", "fc") else 4
        d[k] = any(re.search(pat, x) and (k != "diff" or len(x) <= 20) for x in parts[:lim])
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


NOT_LABEL = r"\d|単位|合計|その他|うち|内|上期|下期|中間|累計|年度|四半期|円|ベース|%|率|予想|見通し|実績|計画|前年|当期|前期|増減|末|月|^[A-Za-z]{1,3}$|^(利益|収益|売上|費用|損益|資産)$|通期|年間|予想|見通し|業績|(益|費|額|率|金|高|量)$"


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
UNIT_HEAD = r"^(兆円|億円|円|百万円|千円|%|ポイント)?[)）]?(の|も)?"


def difflike(after):
    a = nf(after)
    seg = re.split(r"\d", a, maxsplit=1)[0][:10]
    if re.search(r"を(上回|下回)|から", seg):
        return False
    return re.search(UNIT_HEAD + r"(大幅)?(増|減|伸|改善|悪化)", seg) is not None


P_Q3 = r"第3四半期|3Q|10-12月|10〜12月|10~12月"
P_Q4 = r"第4四半期|4Q|1-3月|1〜3月|1~3月"
P_FY = r"通期|通年|年間|年度計|Full Year|full year"


def span_of(clause):
    c = nf(clause)
    for k, p in (("Q2", P_Q2), ("Q1", P_Q1), ("Q3", P_Q3), ("Q4", P_Q4), ("CUM", P_CUM), ("FY", P_FY)):
        if re.search(p, c):
            return k
    return None


def header_span(hp):
    for k in ("cum", "fy", "q4", "q3", "q2", "q1"):
        if hp.get(k):
            return k.upper()
    return None


def row_max_year(sh, r):
    ys = []
    for (rr, cc) in sh.g:
        if rr == r and sh.isnum(rr, cc):
            hp = header_period(sh.col_header(rr, cc))
            if hp["year"] and not hp["fc"] and not hp["diff"]:
                ys.append(hp["year"])
    return max(ys) if ys else None



def bigrams(t):
    t = re.sub(r"[\s()（）\[\]、,・:：*/\-—]+", "", nf(t))
    return {t[i:i + 2] for i in range(len(t) - 1)}


def row_score(clause, header):
    return len(bigrams(clause) & bigrams(header))


LABEL_SKIP = r"合計|計$|Total|total|連結|全社|グループ|現金|同等物|資金|残高|借入|社債|在庫|棚卸|資産|負債|資本"



MONTHS = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                          "September", "October", "November", "December"])}


def header_month(h):
    h = nf(h)
    m = re.search(r"(\d{1,2})月(\d{1,2})日|(\d{1,2})月(発表|公表|時点)", h)
    if m:
        return int(m.group(1) or m.group(3))
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)", h)
    return MONTHS[m.group(1)] if m else None


def col_words(sh, r, c):
    """同じ行の数の升の列の、近い段の見出し(短い物)。"""
    out = {}
    for (rr, cc) in sh.g:
        if rr == r and sh.isnum(rr, cc):
            parts = [x.strip() for x in sh.col_header(rr, cc).split(" / ") if x.strip()]
            out[cc] = [re.sub(r"\(注\)\S*|（注）\S*|\s", "", nf(x)) for x in parts[-2:]]
    return out


def judge(book, summary, cur_year_of=None):
    """札ごとに K1〜K5 の判定。返す: [{s, n, tag, flags:[..]}]。"""
    res = []
    labels_cache = {}
    doc_span = None
    for si, s in enumerate(summary):
        prev_item, prev_label, prev_fc, prev_span = None, None, False, None
        ctxs = contexts(s)
        sent_span = (span_of(ctxs[0][1]) if ctxs else None) or doc_span
        doc_span = doc_span or sent_span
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
            span = span_of(before) or prev_span or sent_span
            if re.search(r"月末|期末|時点", nf(txt)) and not span_of(before):
                span = None
            prev_span = span
            dl = difflike(after)
            if hp["diff"]:
                if not dl and not re.search(r"(増|減|差|比|比べ|比で)\S{0,3}$", nf(before)):
                    flags.append("K1 増減の列だが文は増減と言わない")
            else:
                if dl and ch.strip():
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
            aft = re.split(r"\d", nf(after), maxsplit=1)[0]
            tfc = bool(re.search(P_FC, cl)) or bool(re.search(P_FC, aft)) or (
                bool(re.search(r"(見込|予想|計画|予定)(む|んで|する|している|だ)", nf(txt)))
                and not re.search(r"上期|累計|実績|中間|第\d四半期|前年(?!比|同期比)|前期(?!比)", cl)) or (prev_fc and not re.search(r"上期|累計|実績|中間|第\d四半期|前年(?!比|同期比)|前期(?!比)", cl))
            if hp["fc"] and not tfc:
                flags.append("K2 列は予想・文は予想と言わない")
            if tfc and not hp["fc"] and not hp["diff"]:
                flags.append("K2 文は予想・列は実績")
            tmo = re.search(r"(\d{1,2})月(発表|公表)", cl)
            hmo = re.search(r"(\d{1,2})月(発表|公表)|Announcedin([A-Za-z]+)", re.sub(r"\s", "", ch))
            if tmo and hmo and hmo.group(1) and int(tmo.group(1)) != int(hmo.group(1)):
                flags.append("K2 発表の月が違う")
            prev_fc = tfc
            # K3 項目
            ti = last_item(before) or (None if re.search(r"[はが]", nf(before)) else prev_item)
            hi = item_terms(rh + " " + sh.name + " " + " ".join(blk))
            other = re.search(OTHER_ITEM, nf(rh))
            if ti and ti not in hi and (hi or other):
                flags.append(f"K3 文は {ti}・行は {'/'.join(sorted(hi)) or '項目の字なし'}")
            prev_item = ti
            # K8 列の言葉: 文が言う言葉が、同じ行の別の列の見出しにだけ在る
            cw = col_words(sh, r, c)
            mine = "".join(cw.get(c, []))
            ctxt = re.sub(r"\s", "", cl + re.split(r"\d", nf(after), maxsplit=1)[0])
            for cc, ws in cw.items():
                if cc == c:
                    continue
                for w in ws:
                    if 2 <= len(w) <= 12 and not re.fullmatch(r"[\d./%()（）-]+", w) and w in ctxt and w not in mine and not item_terms(w):
                        flags.append(f"K8 文の「{w}」は別の列の見出し")
                        break
                else:
                    continue
                break
            # K9 増減の額と率
            near = re.sub(r"\s", "", (ch.split(" / ")[-1] if ch else ""))
            if hp["diff"]:
                pct = bool(re.search(r"%|率|Ratio", near))
                amt = bool(re.search(r"額|Diff|Amount|差異", near)) and not pct
                if pct and x.get("unit") in YEN:
                    flags.append("K9 列は増減率・文は金額")
                if amt and x.get("unit") == "%":
                    flags.append("K9 列は増減額・文は率")
            # K10 予想の時点の月
            tmo = re.search(r"(\d{1,2})月(\d{1,2})日|(\d{1,2})月(発表|公表|時点)", cl)
            hmo = header_month(ch)
            if tmo and hmo and int(tmo.group(1) or tmo.group(3)) != hmo:
                flags.append("K10 時点の月が違う")
            # K6 近い行との比べ(同じ列の上下 10 行に、文の言葉により近い見出しの行が在れば)
            sc0 = row_score(cl, rh)
            best = max([row_score(cl, sh.row_header(rr, c)) for rr in range(max(1, r - 10), r + 11)
                        if rr != r and sh.isnum(rr, c)] or [0])
            rcore = re.sub(r"\(注\).*|（注）.*|\(.*?\)|（.*?）|[\s\-—*]+|[A-Za-z0-9]+", "", nf(rh))
            named = len(rcore) >= 2 and rcore in re.sub(r"\s", "", cl)
            if best >= 3 and best > sc0 and not named:
                flags.append("K6 同じ列の別の行の見出しの方が文に近い")
            # K7 区分・製品の行の名を文が言わない
            jp = " ".join(w for w in re.split(r"\s+", nf(rh)) if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", w))
            if jp and not item_terms(rh) and not re.search(OTHER_ITEM, rh) and not re.search(LABEL_SKIP, rh):
                core = re.sub(r"\(注\).*|（注）.*|\(.*?\)|（.*?）|[\s\-—]+", "", jp)
                if len(core) >= 2 and row_score(txt, core) == 0 and core not in nf(txt):
                    flags.append("K7 札の先は区分・製品の行だが文はその名を言わない")
            # K4 区分
            if sh.name not in labels_cache:
                labels_cache[sh.name] = sheet_labels(sh)
            labs = labels_cache[sh.name]
            said = [lb for lb in labs if lb in cl]
            said = [lb for lb in said if not any(lb != o and lb in o for o in said)]
            topic = re.search(r"[はが]", cl) is not None
            cands_lab = said or ([] if topic else ([prev_label] if prev_label else []))
            if cands_lab:
                bl = sh.block_labels(r, c)
                sib = sh.sibling_heads(c)
                keep = bl[:1] + [x for x in bl[1:] if x not in sib]
                ctx = re.sub(r"\s", "", rh + " " + " ".join(keep) + " " + sh.name + " " + ch)
                if not any(re.sub(r"\s", "", lb) in ctx for lb in cands_lab):
                    flags.append(f"K4 文の区分「{max(cands_lab, key=len)}」が札の先の区画に無い")
            prev_label = max(said, key=len) if said else (None if topic else prev_label)
            # K5 単位
            u = sh.unit(r, c)
            tu = x.get("unit", "")
            if hp["diff"]:
                u = None
            if u == "%" and tu in YEN:
                flags.append("K5 札の先は率の行・文は金額")
            if u in YEN and u != "円" and tu == "%":
                flags.append("K5 札の先は金額の行・文は率")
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
