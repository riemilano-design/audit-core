"""便 NM2: 決算短信の PDF の取り出し(LLM を使わない規則)と、行の正解との照らし。

使い方(素材は信頼しないので python3 -I。PyMuPDF は user site に在るので sys.path に足して読む):
    python3 -I nm2.py inventory <PDF> <目録の json>
    python3 -I nm2.py extract   <PDF> <目録の json> <取り出しの json>
    python3 -I nm2.py score     <目録の dir> <取り出しの dir> <正解の dir> <記録の json>

- inventory: 節(経営成績と財政状態の説明)の頁ごとの全部の行を、番号・頁・字・位置・字の大きさ・太さ付きで書く。行は落とさない。
- extract: 行ごとに種類(見出し・本文・表・飾り・不明)と見出しの階層を付け、本文の行を文にまとめる(封 §3)。
- score: 正解と照らして数える(封 §4)。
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


START = r"連結経営成績に関する定性的情報|経営成績(等)?の概況|経営成績に関する説明|経営成績等に関する説明|当期の経営成績の概況|当中間期の経営成績の概況"
END = r"今後の見通し|将来予測情報に関する説明|業績予想などの将来予測情報|キャッシュ・フローの状況|継続企業の前提|中間連結財務諸表|四半期連結財務諸表|連結財務諸表及び主な注記"


def compact(s):
    return re.sub(r"\s+", "", nf(s))


# ---------- inventory ----------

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
    texts = [compact(r["text"]) for r in rows]
    b = None
    for i, x in enumerate(texts):
        if len(x) < 40 and re.search(START, x) and any("。" in y for y in texts[i + 1:i + 150]):
            b = i
            break
    if b is None:
        raise SystemExit("節が見つからない")
    e = next((j for j in range(b + 1, len(texts)) if len(texts[j]) < 40 and re.search(END, texts[j])), min(len(texts), b + 600))
    lines = [dict(id=k, **r) for k, r in enumerate(rows[b:e])]
    Path(out).write_text(json.dumps(dict(pdf=Path(pdf).name, lines=lines), ensure_ascii=False, indent=0))
    print(Path(pdf).parent.name, len(lines))


# ---------- extract ----------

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
NOTE = r"^[(（](注|※)"  # 注の行は見出しにしない(本文として残す)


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


def extract(pdf, invfile, out):
    import fitz
    inv = json.loads(Path(invfile).read_text())
    lines = inv["lines"]
    doc = fitz.open(pdf)
    # 表の枠(頁ごと)
    boxes = {}
    for p in sorted({ln["page"] for ln in lines}):
        try:
            boxes[p] = [t.bbox for t in doc[p].find_tables().tables]
        except Exception:  # noqa: BLE001
            boxes[p] = []
    heights = {p: doc[p].rect.height for p in boxes}
    # 頁の飾り: 頁の頭・足に在り、数字を除くと 2 頁以上で繰り返す字、または頁の番号だけの行
    edge = Counter()
    for ln in lines:
        h = heights[ln["page"]]
        if ln["y0"] < 70 or ln["y1"] > h - 50:
            edge[re.sub(r"\d", "", compact(ln["text"]))] += 1
    body_size = Counter(ln["size"] for ln in lines if kana_ratio(compact(ln["text"])) > 0.2).most_common(1)
    body_size = body_size[0][0] if body_size else 10.0
    widths = sorted(ln["x1"] - ln["x0"] for ln in lines if kana_ratio(compact(ln["text"])) > 0.2)
    body_width = widths[int(len(widths) * 0.75)] if widths else 400.0
    frag = [is_fragment(lines, i) for i in range(len(lines))]
    kinds = [None] * len(lines)
    last = None  # 直前の、断片でない行の番号
    for i, ln in enumerate(lines):
        if frag[i]:
            continue
        t = compact(ln["text"])
        h = heights[ln["page"]]
        cx, cy = (ln["x0"] + ln["x1"]) / 2, (ln["y0"] + ln["y1"]) / 2
        at_edge = ln["y0"] < 70 or ln["y1"] > h - 50
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        pk = kinds[last] if last is not None else None
        prev_done = (last is None or lines[last]["page"] != ln["page"] or pk in ("表", "飾り", "見出し")
                     or ends_sentence(compact(lines[last]["text"])))
        next_starts = nxt is not None and nxt["page"] == ln["page"] and (
            nxt["x0"] > ln["x0"] + 3 or head_class(compact(nxt["text"])) is not None
            or re.match(TABLE_TITLE, compact(nxt["text"])) is not None)
        lone_num = (re.fullmatch(r"\d{1,2}", t) and nxt is not None and nxt["page"] == ln["page"]
                    and abs(nxt["y0"] - ln["y0"]) < 2 and len(compact(nxt["text"])) <= 40 and not ends_sentence(compact(nxt["text"])))
        if at_edge and (re.fullmatch(r"[-‐－―]?\d{1,3}[-‐－―]?", t) or edge[re.sub(r"\d", "", t)] >= 2):
            k = "飾り"
        elif any(x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1 for (x0, y0, x1, y1) in boxes.get(ln["page"], [])):
            k = "表"
        elif lone_num:
            k = "見出し"  # 字揃えで番号だけが別の行になった見出し
        elif re.match(TABLE_TITLE, t):
            k = "表"  # 表の題・単位・注
        elif re.match(NOTE, t):
            k = "本文"
        elif len(t) <= 40 and not t.endswith("。") and not t.startswith("・") and (head_class(t) or (ln["bold"] and kana_ratio(t) < 0.5) or ln["size"] >= body_size + 1):
            k = "見出し"
        elif (len(t) <= 40 and not re.search(r"[。、,]$", t) and not t.startswith("・") and not re.match(r"^[\d,.△▲%+\-]+$", t)
              and prev_done and (ln["x1"] - ln["x0"]) < 0.8 * body_width and next_starts):
            k = "見出し"  # 前の文が終わった後に立ち、次の行が字下げの段落・見出し・表で始まる短い行(下線の小見出しなど)
        elif kana_ratio(t) == 0 and len(re.findall(r"\d[\d,.]*", t)) >= 3 and "。" not in t:
            k = "表"
        else:
            k = "本文"
        kinds[i] = k
        last = i
    for i in range(len(lines) - 1, -1, -1):  # 断片は、つながる先の行と同じ種類
        if frag[i]:
            kinds[i] = kinds[i + 1]
    # 見出しの階層: 型の種類が初めて出た順に深くなる。既に在る型が出たら、そこまで戻る
    stack, levels, parents = [], {}, {}
    for ln, k in zip(lines, kinds):
        if k == "見出し":
            c = head_class(compact(ln["text"])) or ("太字" if ln["bold"] else "大きい字")
            names = [s[0] for s in stack]
            if c in names:
                stack = stack[:names.index(c)]
            stack.append((c, ln["id"]))
            levels[ln["id"]] = len(stack)
        elif k == "本文":
            parents[ln["id"]] = stack[-1][1] if stack else None
    # 本文の行を文に
    sents, cur, cur_ids = [], "", []
    prev_ln = None
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k != "本文" or frag[i]:
            continue
        t = compact(ln["text"])
        if prev_ln is not None and prev_ln["page"] == ln["page"] and abs(prev_ln["y0"] - ln["y0"]) < 1 and ln["x0"] < prev_ln["x1"]:
            ov = next((n for n in range(min(len(cur), len(t)), 2, -1) if cur.endswith(t[:n])), 0)
            t = t[ov:]  # 重ね刷りで同じ字が重なる所を 1 回に
        prev_ln = ln
        cur += t
        cur_ids.append(ln["id"])
        while "。" in cur:
            s, cur = cur.split("。", 1)
            sents.append(dict(text=s + "。", lines=list(cur_ids), path=path_of(parents.get(cur_ids[0]), levels, lines, stack_of=parents)))
            cur_ids = [ln["id"]] if cur else []
    if cur:
        sents.append(dict(text=cur, lines=cur_ids, path=path_of(parents.get(cur_ids[0]), levels, lines, stack_of=parents)))
    Path(out).write_text(json.dumps(dict(lines=[dict(id=ln["id"], kind=k, level=levels.get(ln["id"]), parent=parents.get(ln["id"]))
                                                for ln, k in zip(lines, kinds)], sentences=sents), ensure_ascii=False, indent=0))
    print(Path(invfile).stem, Counter(kinds))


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
        T = {x["id"]: x for x in json.loads(tf.read_text())["lines"]}
        X = {x["id"]: x for x in json.loads((Path(exdir) / f"{name}.json").read_text())["lines"]}
        c = Counter()
        for i, t in T.items():
            x = X.get(i, {})
            if t["kind"] == "本文":
                c["本文の行"] += 1
                if x.get("kind") != "本文":
                    c["本文の取りこぼし"] += 1
                elif x.get("parent") == t.get("parent"):
                    c["見出しの結び付きが正しい"] += 1
            if t["kind"] == "表":
                c["表の行"] += 1
                if x.get("kind") == "本文":
                    c["表の行の混入"] += 1
            if t["kind"] == "見出し":
                c["正解の見出し"] += 1
                if x.get("kind") == "見出し":
                    c["見出しを見つけた"] += 1
            if x.get("kind") == "見出し":
                c["規則の見出し"] += 1
                if t["kind"] == "見出し":
                    c["規則の見出しが正しい"] += 1
            c[f"種類の一致・{t['kind']}"] += x.get("kind") == t["kind"]
        rows[name] = dict(c)
        tot.update(c)
    Path(out).write_text(json.dumps(dict(合計=dict(tot), 文書ごと=rows), ensure_ascii=False, indent=1))
    print(json.dumps(dict(tot), ensure_ascii=False))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"inventory": lambda: inventory(*sys.argv[2:4]), "extract": lambda: extract(*sys.argv[2:5]),
     "score": lambda: score(*sys.argv[2:6])}[cmd]()
