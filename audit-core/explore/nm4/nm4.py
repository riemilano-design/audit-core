"""便 NM4: 入力の段(PDF の取り出し)を直した規則。便 NM2 の nm2.py を元にする。

使い方(素材は信頼しないので python3 -I。PyMuPDF は user site に在る):
    python3 -I nm4.py inventory <PDF> <目録の json>             頁の全部の行(1〜13 頁、0 から数えて)
    python3 -I nm4.py render    <PDF> <目録の json> <画の dir>   目録に出る頁の画
    python3 -I nm4.py extract   <PDF> <目録の json> <取り出しの json>
    python3 -I nm4.py score     <目録の dir> <取り出しの dir> <正解の dir> <記録の json>
"""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

USER_SITE = str(Path.home() / "Library/Python/3.9/lib/python/site-packages")
if USER_SITE not in sys.path:
    sys.path.append(USER_SITE)


def nf(s):
    return unicodedata.normalize("NFKC", s or "")


def compact(s):
    return re.sub(r"\s+", "", nf(s))


def page_lines(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            text = "".join(s["text"] for s in spans)
            bold = any((s["flags"] & 16) or re.search(r"Bold|W[6-9]|Heavy|Black|Gothic-?B", s["font"]) for s in spans)
            out.append(dict(text=nf(text).strip(), x0=round(ln["bbox"][0], 1), y0=round(ln["bbox"][1], 1),
                            x1=round(ln["bbox"][2], 1), y1=round(ln["bbox"][3], 1),
                            size=round(max(s["size"] for s in spans), 1), bold=bool(bold)))
    out.sort(key=lambda d: (round(d["y0"] / 2), d["x0"]))
    return out


def inventory(pdf, out):
    import fitz
    doc = fitz.open(pdf)
    rows = []
    for p in range(1, min(len(doc), 14)):
        for d in page_lines(doc[p]):
            rows.append(dict(page=p, **d))
    lines = [dict(id=k, **r) for k, r in enumerate(rows)]
    Path(out).write_text(json.dumps(dict(pdf=Path(pdf).name, lines=lines), ensure_ascii=False, indent=0))
    print(Path(out).stem, len(lines))


def render(pdf, invfile, outdir):
    import fitz
    pages = sorted({ln["page"] for ln in json.loads(Path(invfile).read_text())["lines"]})
    Path(outdir).mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf)
    for p in pages:
        doc[p].get_pixmap(matrix=fitz.Matrix(1.6, 1.6)).save(f"{outdir}/page{p}.png")
    print(Path(invfile).stem, pages)



# ---------- 節を見つける ----------

START = r"連結経営成績に関する定性的情報|経営成績(等)?の概況|経営成績に関する説明|経営成績等に関する説明|当期の経営成績の概況|当中間期の経営成績の概況"
END = r"キャッシュ・フロー|見通し|業績予想|将来予測情報|継続企業の前提|財務諸表"
LEADER = r"[.．・…‥]{3,}|\.{2,}\s*\d+$"


def toc_pages(lines):
    """目次の頁: 頁の中に「目次」の行が在る頁。"""
    return {ln["page"] for ln in lines if re.search(r"目次", compact(ln["text"])) and len(compact(ln["text"])) <= 20}


def is_toc_line(lines, i, tocp):
    ln = lines[i]
    t = compact(ln["text"])
    if ln["page"] in tocp or re.search(LEADER, nf(ln["text"])):
        return True
    # 同じ高さに頁の番号だけの行が在る(目次の並び)
    return any(o is not ln and o["page"] == ln["page"] and abs(o["y0"] - ln["y0"]) < 2 and re.fullmatch(r"\d{1,3}", compact(o["text"]))
               and o["x0"] > ln["x1"] + 30 for o in lines[max(0, i - 3):i + 4])


def head_text(t):
    """見出しの番号の頭を除いた字。"""
    return re.sub(r"^([(（]?\d{1,2}[.．)）]?|[①-⑳]|[■□◆◇●○▼▽◎])\s*", "", t)


def find_section(lines):
    tocp = toc_pages(lines)
    texts = [compact(ln["text"]) for ln in lines]
    def has_body(i):
        return any("。" in y for y in texts[i + 1:i + 150])
    start, status = None, "節なし"
    for i, x in enumerate(texts):
        if len(x) < 40 and re.search(START, x) and not is_toc_line(lines, i, tocp) and has_body(i):
            start, status = i, "既知の題"
            break
    if start is None and tocp:
        # 目次の 1 つ目の項の題を、目次の外で探す(題の言葉を既知の型に当てはめない)
        entries = [head_text(re.sub(LEADER + r"|\d+$", "", texts[i])) for i, ln in enumerate(lines)
                   if ln["page"] in tocp and re.match(r"^1[.．]", texts[i])]
        for e in entries[:1]:
            if len(e) < 3:
                continue
            for i, x in enumerate(texts):
                if lines[i]["page"] not in tocp and len(x) < 40 and head_text(x) == e and has_body(i):
                    start, status = i, "未知の題"
                    break
    if start is None:
        return dict(status="節なし", start=None, end=None)
    end = None
    for j in range(start + 1, len(lines)):
        if (len(texts[j]) < 40 and re.search(END, texts[j]) and not texts[j].endswith("。") and not is_toc_line(lines, j, tocp)
                and (head_class(texts[j]) or re.match(r"^[(（<＜【]", texts[j])
                     or (lines[j - 1]["page"] == lines[j]["page"] and abs(lines[j - 1]["y0"] - lines[j]["y0"]) < 2 and re.fullmatch(r"\d{1,2}|[①-⑳]", texts[j - 1])))):
            end = j
            break
    if end is None:  # 終わりの題が無い時は、始めの見出しと同じ型の次の見出し
        c = head_class(texts[start])
        num = re.match(r"^[(（]?(\d{1,2})", texts[start])
        for j in range(start + 1, len(lines)):
            if c and head_class(texts[j]) == c and num and re.match(r"^[(（]?" + str(int(num.group(1)) + 1) + r"(?!\d)", texts[j]) and len(texts[j]) < 40:
                end = j
                break
    if end is None:
        end = min(len(lines), start + 600)
    return dict(status=status, start=start, end=end)


# ---------- 行の種類 ----------

HEAD_PATTERNS = [  # (種類の名, 型)
    ("括弧数字", r"^[(（]\d{1,2}[)）]"),
    ("数字括弧", r"^\d{1,2}[)）]"),
    ("数字点", r"^\d{1,2}[.．](?!\d)"),
    ("丸数字", r"^[①-⑳]"),
    ("四角", r"^[■□◆◇●○▼▽◎]"),
    ("隅付き", r"^[【<＜〈](?!表)|^\[(?!表)"),
    ("丸数字の字揃え", r"^\d{1,2}\s?(?=[^\d.,%年月日期億万千百円\s)）])"),  # ① は字を揃えると 1 になる
    ("括弧だけ", r"^[(（][^()（）]{1,24}[)）]$"),
    ("ローマ数字", r"^[ivx]{1,4}\.\s?"),
]


def head_class(t):
    for name, pat in HEAD_PATTERNS:
        if re.match(pat, t):
            return name
    return None


TABLE_TITLE = r"^\[表|^【表|^<表|^表\d|^[(（](単位|百万円|千円|億円|円|%|％)"
NOTE = r"^[(（](注|※)|^※|^注\s?\d|^\*\d"  # 注の行(表の注の種類)


def ends_sentence(t):
    """「。」で終わるか、「。」の後の括弧書きで終わるか。"""
    return t.endswith("。") or bool(re.search(r"。[(（][^。]*[)）]$", t))


def is_fragment(lines, i):
    """重ね刷りの断片: 次の行が同じ頁・同じ高さ・ほぼ同じ左端で、この行の字から始まる。"""
    if i + 1 >= len(lines):
        return False
    a, b = lines[i], lines[i + 1]
    return (a["page"] == b["page"] and abs(a["y0"] - b["y0"]) < 1 and abs(a["x0"] - b["x0"]) < 2
            and compact(b["text"]).startswith(compact(a["text"])))


def kana_ratio(t):
    return len(re.findall(r"[ぁ-ん]", t)) / max(1, len(t))



def row_cluster(lines, i):
    """同じ頁・同じ高さに、短い行が 3 つ以上横に並ぶ(枠の無い表の行)。"""
    ln = lines[i]
    row = [o for o in lines[max(0, i - 12):i + 13] if o["page"] == ln["page"] and abs(o["y0"] - ln["y0"]) < 2]
    xs = []
    for x in sorted(o["x0"] for o in row):  # 重ね刷りの断片(左端の差 5pt 未満)は 1 つに数える
        if not xs or x - xs[-1] >= 5:
            xs.append(x)
    return len(xs) >= 3 and all(len(compact(o["text"])) <= 15 for o in row)


def extract(pdf, invfile, out):
    import fitz
    inv = json.loads(Path(invfile).read_text())
    alllines = inv["lines"]
    sec = find_section(alllines)
    if sec["status"] == "節なし":
        Path(out).write_text(json.dumps(dict(section=sec, lines=[], sentences=[]), ensure_ascii=False, indent=0))
        print(Path(invfile).stem, sec)
        return
    lines = alllines[sec["start"]:sec["end"]]
    doc = fitz.open(pdf)
    boxes = {}
    for p in sorted({ln["page"] for ln in lines}):
        try:
            boxes[p] = [tb.bbox for tb in doc[p].find_tables().tables]
        except Exception:  # noqa: BLE001
            boxes[p] = []
    heights = {p: doc[p].rect.height for p in boxes}
    edge = Counter()
    for ln in alllines:  # 頭と足の繰り返しは頁の全部で数える
        h = doc[ln["page"]].rect.height
        if ln["y0"] < 70 or ln["y1"] > h - 50:
            edge[re.sub(r"\d", "", compact(ln["text"]))] += 1
    body_size = Counter(ln["size"] for ln in lines if kana_ratio(compact(ln["text"])) > 0.2).most_common(1)
    body_size = body_size[0][0] if body_size else 10.0
    widths = sorted(ln["x1"] - ln["x0"] for ln in lines if kana_ratio(compact(ln["text"])) > 0.2)
    body_width = widths[int(len(widths) * 0.75)] if widths else 400.0
    lefts = sorted(ln["x0"] for ln in lines if kana_ratio(compact(ln["text"])) > 0.2)
    body_left = lefts[int(len(lefts) * 0.1)] if lefts else 60.0
    frag = [is_fragment(lines, i) for i in range(len(lines))]
    kinds = [None] * len(lines)
    attach = {}
    last = None
    for i, ln in enumerate(lines):
        if frag[i]:
            continue
        t = compact(ln["text"])
        h = heights[ln["page"]]
        cx, cy = (ln["x0"] + ln["x1"]) / 2, (ln["y0"] + ln["y1"]) / 2
        at_edge = ln["y0"] < 70 or ln["y1"] > h - 50
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        pk = kinds[last] if last is not None else None
        prev_t = compact(lines[last]["text"]) if last is not None else ""
        same_page_prev = last is not None and lines[last]["page"] == ln["page"]
        prev_done = (last is None or not same_page_prev or pk in ("表", "飾り", "見出し", "表の注") or ends_sentence(prev_t))
        next_starts = nxt is not None and nxt["page"] == ln["page"] and nxt["y0"] > ln["y1"] - 1 and (
            nxt["x0"] > ln["x0"] + 3 or head_class(compact(nxt["text"])) is not None
            or re.match(TABLE_TITLE, compact(nxt["text"])) is not None)
        lone_num = (re.fullmatch(r"\d{1,2}", t) and nxt is not None and nxt["page"] == ln["page"]
                    and abs(nxt["y0"] - ln["y0"]) < 2 and len(compact(nxt["text"])) <= 40 and not ends_sentence(compact(nxt["text"])))
        in_box = any(x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1 for (x0, y0, x1, y1) in boxes.get(ln["page"], []))
        same_y_next = nxt is not None and nxt["page"] == ln["page"] and abs(nxt["y0"] - ln["y0"]) < 2
        if at_edge and ((re.fullmatch(r"[-‐－―]?\d{1,3}[-‐－―]?", t) and not same_y_next) or (len(t) >= 10 and edge[re.sub(r"\d", "", t)] >= 2)):
            k = "飾り"
        elif in_box:
            k = "表"
        elif (re.fullmatch(r"\d{1,2}", t) and pk in ("表", "表の注") and same_page_prev and nxt is not None and nxt["page"] == ln["page"]
              and abs(nxt["y0"] - ln["y0"]) < 2):
            k = "表の注"  # 表や注の後の、番号だけの行(番号付きの注の頭)
            attach[ln["id"]] = attach.get(lines[last]["id"], "表") if pk == "表の注" else "表"
        elif lone_num and pk != "表の注":
            k = "見出し"
        elif (pk == "見出し" and same_page_prev and abs(lines[last]["y0"] - ln["y0"]) < 2
              and len(t) <= 40 and not ends_sentence(t)):
            k = "見出し"  # 見出しと同じ高さに続く字(番号だけの行の右の題・重ね刷りの題)
        elif (re.match(NOTE, t) and ln["x0"] <= body_left + 30) or (pk == "表の注" and same_page_prev and not ends_sentence(prev_t) and not head_class(t)) \
                or (pk == "表の注" and same_page_prev and re.match(r"^\d{1,2}", t) and ln["x0"] >= lines[last]["x0"] - 2):
            k = "表の注"  # 注の行と、その続きの行・番号付きの続きの注
            attach[ln["id"]] = attach.get(lines[last]["id"], None) if pk == "表の注" else ("表" if pk == "表" else "本文")
        elif re.match(TABLE_TITLE, t) or row_cluster(lines, i) or (len(t) <= 40 and re.search(r"\S\s{3,}\S", nf(ln["text"]))):
            k = "表"  # 表の題・単位・枠の無い表の行
        elif len(t) <= 40 and not t.endswith("。") and not t.startswith("・") and (head_class(t) or (ln["bold"] and kana_ratio(t) < 0.5) or ln["size"] >= body_size + 1):
            k = "見出し"
        elif (len(t) <= 40 and not re.search(r"[。、,]$", t) and not t.startswith("・") and not re.match(r"^[\d,.△▲%+\-]+$", t)
              and prev_done and (ln["x1"] - ln["x0"]) < 0.8 * body_width and next_starts):
            k = "見出し"
        elif kana_ratio(t) == 0 and len(re.findall(r"\d[\d,.]*", t)) >= 3 and "。" not in t:
            # 平仮名の無い数の行: 本文の続きなら本文、広い行なら本文、どちらでもなければ不明(候補として残す)
            if pk == "本文" and same_page_prev and not ends_sentence(prev_t):
                k = "本文"
            elif (ln["x1"] - ln["x0"]) >= 0.6 * body_width:
                k = "本文"
            else:
                k = "不明"
        else:
            k = "本文"
        kinds[i] = k
        last = i
    for i in range(len(lines) - 1, -1, -1):
        if frag[i]:
            kinds[i] = kinds[i + 1]
    stack, levels, parents = [], {}, {}
    prev_h = None
    for ln, k in zip(lines, kinds):
        if k == "見出し" and prev_h is not None and prev_h["page"] == ln["page"] and abs(prev_h["y0"] - ln["y0"]) < 2 and stack:
            # 同じ高さに続く見出しの行(番号だけの行の右の題・重ね刷り)は、1 つの見出しとして後の行を使う
            levels[ln["id"]] = len(stack)
            stack[-1] = (stack[-1][0], ln["id"])
            prev_h = ln
            continue
        prev_h = ln if k == "見出し" else None
        if k == "見出し":
            c = head_class(compact(ln["text"])) or ("太字" if ln["bold"] else "大きい字")
            names = [s[0] for s in stack]
            if c in names:
                stack = stack[:names.index(c)]
            stack.append((c, ln["id"]))
            levels[ln["id"]] = len(stack)
        elif k in ("本文", "不明"):
            parents[ln["id"]] = stack[-1][1] if stack else None
    # 本文と不明(候補)の行を文に
    byid = {ln["id"]: ln for ln in lines}
    sents, cur, cur_ids, cand = [], "", [], False
    prev_ln = None
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k not in ("本文", "不明") or frag[i]:
            continue
        t = compact(ln["text"])
        if prev_ln is not None and prev_ln["page"] == ln["page"] and abs(prev_ln["y0"] - ln["y0"]) < 1 and ln["x0"] < prev_ln["x1"]:
            ov = next((n for n in range(min(len(cur), len(t)), 2, -1) if cur.endswith(t[:n])), 0)
            t = t[ov:]
        prev_ln = ln
        cur += t
        cur_ids.append(ln["id"])
        cand = cand or k == "不明"
        while "。" in cur:
            s, cur = cur.split("。", 1)
            sents.append(dict(text=s + "。", lines=list(cur_ids), path=path_of(parents.get(cur_ids[0]), levels, list(byid.values()), stack_of=parents), 候補の行を含む=cand))
            cur_ids = [ln["id"]] if cur else []
            cand = k == "不明" if cur else False
    if cur:
        sents.append(dict(text=cur, lines=cur_ids, path=path_of(parents.get(cur_ids[0]), levels, list(byid.values()), stack_of=parents), 候補の行を含む=cand))
    Path(out).write_text(json.dumps(dict(section=sec, lines=[dict(id=ln["id"], kind=k, level=levels.get(ln["id"]), parent=parents.get(ln["id"]), attach=attach.get(ln["id"]))
                                                           for ln, k in zip(lines, kinds)], sentences=sents), ensure_ascii=False, indent=0))
    print(Path(invfile).stem, sec, dict(Counter(kinds)))


def path_of(hid, levels, lines, stack_of):
    """いちばん内側の見出しから外へたどった見出しの字の並び(外から内)。"""
    if hid is None:
        return []
    byid = {ln["id"]: ln for ln in lines}
    out = [compact(byid[hid]["text"])]
    lv = levels.get(hid, 1)
    for i in range(hid - 1, -1, -1):
        if i in levels and levels[i] < lv:
            out.insert(0, compact(byid[i]["text"]))
            lv = levels[i]
    return out




# ---------- score ----------

def score(invdir, exdir, truthdir, out):
    rows, tot = {}, Counter()
    for tf in sorted(Path(truthdir).glob("*.json")):
        name = tf.stem
        T = json.loads(tf.read_text())
        E = json.loads((Path(exdir) / f"{name}.json").read_text())
        inv = json.loads((Path(invdir) / f"{name}.json").read_text())["lines"]
        c = Counter()
        ts, es = T["section"], E["section"]
        t_has, e_has = ts["status"] != "節なし", es["status"] != "節なし"
        c["文書"] += 1
        c[f"規則の節の状態・{es['status']}"] += 1
        if not t_has:
            c["正解が節なし"] += 1
            c["節なしと告げた"] += not e_has
            rows[name] = dict(c)
            tot.update(c)
            continue
        c["正解に節が在る"] += 1
        TL = {x["id"]: x for x in T["lines"]}

        def headish(i):  # 封の追記 2: 見出しの行(正解の種類、正解の節の外は目録の字で)
            if i in TL:
                return TL[i]["kind"] in ("見出し", "飾り")
            x = compact(inv[i]["text"])
            return bool(re.fullmatch(r"\d{1,3}|[-‐－―]?\d{1,3}[-‐－―]?", x) or (len(x) < 40 and head_class(x)))

        def same(a, b):
            return a is not None and b is not None and all(headish(i) for i in range(min(a, b), max(a, b)))
        st_ok = e_has and same(es["start"], ts["start"])
        en_ok = e_has and same(es["end"], ts["end"])
        c["始めが同じ"] += st_ok
        c["終わりが同じ"] += en_ok
        c["始めと終わりが同じ"] += st_ok and en_ok
        XL = {x["id"]: x for x in E.get("lines", [])}
        sent_of = Counter()
        for s in E.get("sentences", []):
            for i in set(s["lines"]):
                sent_of[i] += 1
        for i, tl in TL.items():
            k = tl["kind"]
            if i not in XL:
                c[f"節の取りこぼし・{k}"] += 1
                continue
            xk = XL[i]["kind"]
            c[f"正解・{k}"] += 1
            if k == "本文":
                c["本文・本文にした" if xk == "本文" else "本文・候補にした" if xk == "不明" else "本文・落とした"] += 1
                if xk in ("本文", "不明"):
                    c["本文・親が同じ"] += XL[i].get("parent") == tl.get("parent")
                # 原位置(封の追記): 少なくとも 1 つの文に入る。断片は、つながる先の行で見る
                j = i
                while j in XL and sent_of[j] == 0 and j + 1 in XL and inv[j]["page"] == inv[j + 1]["page"] and abs(inv[j]["y0"] - inv[j + 1]["y0"]) < 1:
                    j += 1
                c["本文・文に入った"] += sent_of[j] >= 1
                c["本文・3 つ以上の文に入った"] += sent_of[i] >= 3
            if k == "見出し":
                c["見出し・見つけた"] += xk == "見出し"
            if xk == "見出し":
                c["規則の見出し"] += 1
                c["規則の見出し・正しい"] += k == "見出し"
            if k == "表":
                c["表・本文にした"] += xk == "本文"
                c["表・候補にした"] += xk == "不明"
            if k == "表の注":
                c["表の注・見つけた"] += xk == "表の注"
            if xk == "表の注":
                c["規則の表の注"] += 1
                c["規則の表の注・正しい"] += k == "表の注"
        for i in XL:
            if i not in TL:
                c[f"節の外を取った・{XL[i]['kind']}"] += 1
        rows[name] = dict(c)
        tot.update(c)
    Path(out).write_text(json.dumps(dict(合計=dict(tot), 文書ごと=rows), ensure_ascii=False, indent=1))
    print(json.dumps(dict(tot), ensure_ascii=False))


TRUTH_END = r"キャッシュ・フロー|見通し|業績予想|財務諸表"


def align_truth(truthfile, invfile, out):
    """封の追記 2: 正解の終わりを、始めの後に最初に来るキャッシュ・フロー・見通し・業績予想・財務諸表の題の行に揃える案を出す。
    司令塔が頁の画で確かめてから使う。"""
    T = json.loads(Path(truthfile).read_text())
    inv = json.loads(Path(invfile).read_text())["lines"]
    s = T["section"]
    if s["status"] == "節なし":
        Path(out).write_text(json.dumps(T, ensure_ascii=False, indent=0))
        return
    TL = {x["id"]: x for x in T["lines"]}
    new_end = None
    for j in range(s["start"] + 1, len(inv)):
        x = compact(inv[j]["text"])
        prev_num = j > 0 and inv[j - 1]["page"] == inv[j]["page"] and abs(inv[j - 1]["y0"] - inv[j]["y0"]) < 2 and re.fullmatch(r"\d{1,2}|[①-⑳]", compact(inv[j - 1]["text"]))
        kind_ok = TL[j]["kind"] == "見出し" if j in TL else bool(head_class(x) or re.match(r"^[(（<＜【]", x) or prev_num)
        if len(x) < 40 and re.search(TRUTH_END, x) and not x.endswith("。") and kind_ok:
            new_end = j
            break
    if new_end is not None and new_end != s["end"]:
        print(Path(truthfile).stem, "終わり", s["end"], "→", new_end, compact(inv[new_end]["text"])[:30])
        if new_end < s["end"]:
            T["lines"] = [x for x in T["lines"] if x["id"] < new_end]
        else:
            print("  正解の席が付けていない行が", new_end - s["end"], "行在る(種類は司令塔が付ける)")
        s["end"] = new_end
        s["note"] = (s.get("note") or "") + " [司令塔: 終わりを指示の字どおりに揃えた]"
    Path(out).write_text(json.dumps(T, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"inventory": lambda: inventory(*sys.argv[2:4]), "render": lambda: render(*sys.argv[2:5]),
     "extract": lambda: extract(*sys.argv[2:5]), "score": lambda: score(*sys.argv[2:6]), "align": lambda: align_truth(*sys.argv[2:5])}[cmd]()
