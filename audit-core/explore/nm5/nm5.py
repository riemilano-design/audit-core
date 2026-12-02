"""便 NM5: 節を見つける段だけを、A(目次との対応の規則)と B(LLM の席の答え)で差し替え、行の分けは便 NM4 の nm4.py のまま走らせる。

使い方(素材は信頼しないので python3 -I):
    python3 -I nm5.py a       <PDF> <目録の json> <節の json>                  A で節を決める
    python3 -I nm5.py extract <PDF> <目録の json> <節の json> <取り出しの json>  決めた節で nm4.py の行の分けを走らせる
    python3 -I nm5.py score   <目録の dir> <取り出しの dir> <正解の dir> <節の dir> <記録の json>
    python3 -I nm5.py agree   <節の dir 1> <節の dir 2> <目録の dir> <正解の dir> <記録の json>   B の 2 席の揃い
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nm4"))
import nm4  # noqa: E402  便 NM4 の凍らせた規則(行の目録・行の分け・数え方)

compact, nf, head_class, head_text = nm4.compact, nm4.nf, nm4.head_class, nm4.head_text

START_KW = r"経営成績|業績|決算|概況|定性的情報"
END_KW = r"キャッシュ・フロー|見通し|業績予想|財務諸表"


def norm_title(t):
    """題を比べるための揃え: 番号の頭・点線・頁の番号・括弧・空白を除く。"""
    t = compact(t)
    t = re.sub(nm4.LEADER + r".*$", "", t)
    t = re.sub(r"(P\.?)?\d{1,3}$", "", t) if re.search(r"[^\d]\d{1,3}$", t) and len(t) > 4 else t
    t = re.sub(r"^([(（]?\d{1,2}[.．)）]?|[①-⑳]|[ivx]{1,4}\.)", "", t)
    return re.sub(r"[()（）【】<>＜＞〈〉\[\]「」\s・.．]", "", t)


def toc_entries(lines, tocp):
    """目次の項: (題・階層・目次の行の番号)。頁の番号だけ・点線だけの行は除き、折り返しの行はつなぐ。"""
    out = []
    started = False
    for ln in lines:
        if ln["page"] not in tocp:
            continue
        t = compact(ln["text"])
        if re.search(r"目次", t) and len(t) <= 20:
            started = True
            continue
        if not started or not t or re.fullmatch(r"(P\.?)?\d{1,3}|[.．・…‥]+", t):
            continue
        if re.match(r"^\d{1,2}[.．]", t):
            lv = 1
        elif re.match(r"^[(（]\d{1,2}[)）]", t):
            lv = 2
        elif out and not re.match(r"^[(（【〔]", t) and out[-1]["open"]:
            out[-1]["title"] += t  # 折り返し
            out[-1]["open"] = not re.search(nm4.LEADER + r"|\d{1,3}$", t)
            continue
        else:
            lv = 3
        out.append(dict(title=t, level=lv, id=ln["id"], open=not re.search(nm4.LEADER + r"|\d{1,3}$", t) and len(t) > 25))
    return out


def locate(lines, entry, tocp, after):
    """目次の項の題に対応する本文の見出しの行を、after より後から探す。"""
    key = norm_title(entry["title"])
    if len(key) < 2:
        return None
    for i in range(after, len(lines)):
        ln = lines[i]
        if ln["page"] in tocp:
            continue
        t = compact(ln["text"])
        if len(t) > 70 or t.endswith("。"):
            continue
        k = norm_title(t)
        if not k and i + 1 < len(lines) and abs(lines[i + 1]["y0"] - ln["y0"]) < 2:
            continue  # 番号だけの行は、右の題の行で見る
        if k == key or (len(key) >= 10 and (k.startswith(key[:12]) or key.startswith(k) and len(k) >= 10)):
            j = i
            if i > 0 and lines[i - 1]["page"] == ln["page"] and abs(lines[i - 1]["y0"] - ln["y0"]) < 2 and re.fullmatch(r"\d{1,2}|[①-⑳]|[(（]?\d{1,2}[.．)）]", compact(lines[i - 1]["text"])):
                j = i - 1  # 番号だけの行から始める
            return j
    return None


def table_boxes(pdf, pages):
    import fitz
    doc = fitz.open(pdf)
    out = {}
    for p in pages:
        try:
            out[p] = [t.bbox for t in doc[p].find_tables().tables]
        except Exception:  # noqa: BLE001
            out[p] = []
    return out


def in_table(ln, boxes):
    cx, cy = (ln["x0"] + ln["x1"]) / 2, (ln["y0"] + ln["y1"]) / 2
    return any(x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1 for (x0, y0, x1, y1) in boxes.get(ln["page"], []))


def body_end(lines, start, stop, boxes, tocp):
    """start と stop の間で、表の外の見出しの形の行のうち、終わりの言葉を持つ最初の行。"""
    for j in range(start + 1, stop):
        ln = lines[j]
        t = compact(ln["text"])
        if ln["page"] in tocp or len(t) >= 40 or t.endswith("。") or not re.search(END_KW, t):
            continue
        if in_table(ln, boxes) or nm4.row_cluster(lines, j):
            continue
        prev_num = j > 0 and lines[j - 1]["page"] == ln["page"] and abs(lines[j - 1]["y0"] - ln["y0"]) < 2 and re.fullmatch(r"\d{1,2}|[①-⑳]", compact(lines[j - 1]["text"]))
        if head_class(t) or re.match(r"^[(（<＜【〔]", t) and re.search(r"[)）>＞】〕]$", t) or prev_num:
            return j - 1 if prev_num else j
    return None


def method_a(pdf, invfile, out):
    lines = json.loads(Path(invfile).read_text())["lines"]
    tocp = nm4.toc_pages(lines)
    pages = sorted({ln["page"] for ln in lines})
    boxes = table_boxes(pdf, pages)
    res = None
    ents = toc_entries(lines, tocp) if tocp else []
    if ents:
        si = next((k for k, e in enumerate(ents) if e["level"] == 1 and re.search(START_KW, e["title"])), None)
        if si is None:
            si = next((k for k, e in enumerate(ents) if re.search(START_KW, e["title"])), None)
        if si is not None:
            last_toc = max(ln["id"] for ln in lines if ln["page"] in tocp)
            st = locate(lines, ents[si], tocp, last_toc + 1)
            if st is not None:
                en = None
                for e in ents[si + 1:]:
                    if re.search(END_KW, e["title"]):
                        en = locate(lines, e, tocp, st + 1)
                        if en is not None:
                            break
                stop = en if en is not None else min(len(lines), st + 800)
                be = body_end(lines, st, stop, boxes, tocp)
                if be is not None:
                    en = be
                check = en is None
                res = dict(status="在る", start=st, end=en if en is not None else stop, check=check, method="目次")
    if res is None:
        # 目次が無い・対応しない: 見出しの行だけで、便 NM4 の題の型。終わりは表の外の見出しの行だけ
        st = None
        for i, ln in enumerate(lines):
            t = compact(ln["text"])
            top = head_class(t) in ("数字点", "隅付き") and re.search(START_KW, t) and not re.search(r"資料|入手|説明会", t)
            if (ln["page"] not in tocp and ln["page"] >= 2 and len(t) < 40 and (re.search(nm4.START, t) or top)
                    and not nm4.is_toc_line(lines, i, tocp)
                    and not in_table(ln, boxes) and any("。" in compact(x["text"]) for x in lines[i + 1:i + 150])):
                st = i
                break
        if st is None:
            res = dict(status="節なし", start=None, end=None, check=bool(tocp) and bool(ents), method="見出し")
        else:
            en = body_end(lines, st, min(len(lines), st + 800), boxes, tocp)
            res = dict(status="在る", start=st, end=en if en is not None else min(len(lines), st + 800), check=True, method="見出し")
    Path(out).write_text(json.dumps(res, ensure_ascii=False))
    print(Path(invfile).stem, res)


def extract(pdf, invfile, secfile, out):
    sec = json.loads(Path(secfile).read_text())
    s = dict(status=sec["status"] if sec["status"] == "節なし" else "在る", start=sec.get("start"), end=sec.get("end"))
    nm4.find_section = lambda lines: s  # 節を決める所だけを差し替える
    nm4.extract(pdf, invfile, out)


def score(invdir, exdir, truthdir, secdir, out):
    tmp = Path(out).with_suffix(".nm4.json")
    nm4.score(invdir, exdir, truthdir, str(tmp))
    base = json.loads(tmp.read_text())
    rows, tot = {}, Counter()
    for name, c in base["文書ごと"].items():
        c = Counter(c)
        sec = json.loads((Path(secdir) / f"{name}.json").read_text())
        has = c.get("正解に節が在る", 0)
        c["要確認"] += bool(sec.get("check"))
        if has:
            found = c.get("正解・本文", 0) + c.get("正解・表", 0) + c.get("正解・見出し", 0) > 0
            c["見つけられなかった"] += not found
            c["本文の全部"] += c.get("正解・本文", 0) + c.get("節の取りこぼし・本文", 0)
            c["本文の落とし(取りこぼしを含む)"] += c.get("本文・落とした", 0) + c.get("節の取りこぼし・本文", 0)
            if sec.get("check"):
                c["要確認・正しかった"] += c.get("始めと終わりが同じ", 0)
            else:
                c["要確認なし・誤り"] += 1 - c.get("始めと終わりが同じ", 0)
        else:
            c["節の無い文書に節を言った"] += sec["status"] != "節なし"
        rows[name] = dict(c)
        tot.update(c)
    Path(out).write_text(json.dumps(dict(合計=dict(tot), 文書ごと=rows), ensure_ascii=False, indent=1))
    keys = ["文書", "正解に節が在る", "始めと終わりが同じ", "始めが同じ", "終わりが同じ", "見つけられなかった", "本文の全部",
            "本文の落とし(取りこぼしを含む)", "正解・表", "表・本文にした", "要確認", "要確認・正しかった", "要確認なし・誤り", "節の無い文書に節を言った"]
    print(json.dumps({k: tot.get(k, 0) for k in keys}, ensure_ascii=False))


def agree(dir1, dir2, invdir, truthdir, out):
    """B の 2 席の答えが同じか(始めと終わりの間に見出しの行しか無ければ同じ。正解の種類で見る)。"""
    rows = {}
    n = same = 0
    for f in sorted(Path(dir1).glob("*.json")):
        a = json.loads(f.read_text())
        b = json.loads((Path(dir2) / f.name).read_text())
        T = json.loads((Path(truthdir) / f.name).read_text())
        TL = {x["id"]: x["kind"] for x in T["lines"]}
        inv = json.loads((Path(invdir) / f.name).read_text())["lines"]

        def headish(i):
            if i in TL:
                return TL[i] in ("見出し", "飾り")
            x = compact(inv[i]["text"])
            return bool(re.fullmatch(r"\d{1,3}|[-‐－―]?\d{1,3}[-‐－―]?", x) or (len(x) < 40 and head_class(x)))

        def eq(x, y):
            if x is None or y is None:
                return x == y
            return all(headish(i) for i in range(min(x, y), max(x, y)))
        ok = a["status"] == b["status"] and eq(a.get("start"), b.get("start")) and eq(a.get("end"), b.get("end"))
        rows[f.stem] = dict(同じ=ok, 一席目=[a["status"], a.get("start"), a.get("end")], 二席目=[b["status"], b.get("start"), b.get("end")])
        n += 1
        same += ok
    Path(out).write_text(json.dumps(dict(文書=n, 同じ=same, 文書ごと=rows), ensure_ascii=False, indent=1))
    print(n, same)


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"a": lambda: method_a(*sys.argv[2:5]), "extract": lambda: extract(*sys.argv[2:6]),
     "score": lambda: score(*sys.argv[2:7]), "agree": lambda: agree(*sys.argv[2:7])}[cmd]()
