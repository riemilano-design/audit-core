"""便 SD1: 有報のサステナビリティの数(A)が統合報告書の PDF にどう載るか(封 SEAL.md §2)。

使い方: python3 -I count_sd1.py <素材の folder> <記録の json> <候補の json(scratchpad)>
素材の folder: <業種>.zip(有報)と ir/<業種>.pdf または ir/<業種>/*.pdf。
記録には数だけ。候補(値・頁・行の字)は scratchpad にだけ書く。

走らせる前に決めた解釈(2026-12-02。結果を見る前):
- 値の字は、有報の ix の表示の字(札)・節の数の字から桁区切りを除いた物。PDF の字も NFKC の後に数の間の桁区切りを除く。
- 字の前後が数字か小数点なら同じ字と見ない。
- 参考として、3 字以上の値だけの B も出す(1 字・2 字の値は偶然に当たりやすい)。
- 役員の男の数も「女性役員・女性取締役・役員に占める女性」の行で見る。
"""
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sd0"))
import count_sd0 as s0  # noqa: E402

sys.path.append("/Users/midoriko/Library/Python/3.9/lib/python/site-packages")
import fitz  # noqa: E402

KW = [
    (re.compile(r"FemaleEmployeesInManagerialPositions"), r"女性管理職|管理職に占める女性"),
    (re.compile(r"MaleEmployeesTakingChildcareLeave"), r"育児休業|育休"),
    (re.compile(r"DifferencesInWages"), r"賃金"),
    (re.compile(r"DirectorsAndOtherOfficers"), r"女性役員|女性取締役|役員に占める女性"),
    (re.compile(r"GrossScope1GreenhouseGas"), r"(Scope|スコープ)\s*1(?!\s*[+・,、&と]\s*2)"),
    (re.compile(r"GrossScope2GreenhouseGas"), r"(Scope|スコープ)\s*2(?!\s*[+・,、&と]\s*3)"),
    (re.compile(r"GrossScope3GreenhouseGas"), r"(Scope|スコープ)\s*3"),
    (re.compile(r"GrossScope1And2Greenhouse"), r"(Scope|スコープ)\s*1\s*[+・,、&と]\s*2"),
    (re.compile(r"GrossScope12And3"), r"(Scope|スコープ)\s*1\s*[+・,、&と]\s*2\s*[+・,、&と]\s*3"),
]
NUMTXT = re.compile(r"\d+(?:\.\d+)?")


def norm(t):
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"(?<=\d),(?=\d{3})", "", t)


def tagged(zpath):
    """札つきの人的資本・役員の男女・GHG の fact: (要素の名, 表示の字)。"""
    out = []
    z = zipfile.ZipFile(zpath)
    for n in z.namelist():
        if not (n.startswith("XBRL/PublicDoc/") and n.endswith("_ixbrl.htm")):
            continue
        h = z.read(n).decode("utf-8", "replace")
        for m in re.finditer(r"<ix:nonFraction\b([^>]*)>(.*?)</ix:nonFraction>", h, re.S):
            a = m.group(1)
            nm = re.search(r'name="([^"]+)"', a)
            if not nm or 'xsi:nil="true"' in a:
                continue
            if s0.HC.match(nm.group(1)) or s0.GHG.match(nm.group(1)):
                txt = norm(re.sub(r"<[^>]+>", "", m.group(2))).strip()
                out.append((nm.group(1), txt))
    return out


def tb_numbers(zpath):
    vals = []
    z = zipfile.ZipFile(zpath)
    for n in z.namelist():
        if n.endswith("_ixbrl.htm"):
            f = s0.textblock(z.read(n).decode("utf-8", "replace"))
            if f is None:
                continue
            for sen in s0.sentences(f):
                for m in s0.NUM.finditer(sen):
                    vals.append(norm(NUMTXT.match(m.group(0).replace(",", "")).group(0)))
    return vals


def pdf_pages(paths):
    pages = []
    for p in paths:
        doc = fitz.open(p)
        for i, pg in enumerate(doc):
            pages.append((f"{p.name}:{i + 1}", norm(pg.get_text())))
    return pages


def found(val, text):
    return re.search(r"(?<![\d.])" + re.escape(val) + r"(?![\d]|\.\d)", text) is not None


def one(folder, ind):
    z = folder / f"{ind}.zip"
    ir = folder / "ir"
    pdfs = sorted((ir / ind).glob("*.pdf")) if (ir / ind).is_dir() else [ir / f"{ind}.pdf"]
    pages = pdf_pages(pdfs)
    alltext = "\n".join(t for _, t in pages)
    tg = tagged(z)
    tb = tb_numbers(z)
    a_vals = [v for _, v in tg] + tb
    b = sum(found(v, alltext) for v in a_vals)
    b3 = [v for v in a_vals if len(v.replace(".", "")) >= 3]
    lines = [(pid, ln) for pid, t in pages for ln in t.split("\n")]
    cands, unmatched_kw, checked = [], 0, 0
    for name, v in tg:
        kw = next((k for r, k in KW if r.search(name)), None)
        if kw is None:
            continue
        hits = [(pid, ln) for pid, ln in lines if re.search(kw, ln)]
        nums = [(pid, ln) for pid, ln in hits if NUMTXT.search(ln)]
        if not nums:
            unmatched_kw += 1
            continue
        checked += 1
        if not any(found(v, ln) for _, ln in nums):
            cands.append(dict(element=name.split(":")[1], value=v, lines=[f"{p} | {l[:120]}" for p, l in nums[:6]]))
    row = dict(
        A=len(a_vals), A_tagged=len(tg), A_ghg=sum(bool(s0.GHG.match(n)) for n, _ in tg), A_tb=len(tb),
        B=b, B3_A=len(b3), B3=sum(found(v, alltext) for v in b3),
        C_checked=checked, C_no_number_line=unmatched_kw, C_candidates=len(cands), pages=len(pages),
    )
    return row, cands


def main(folder, out, cand_out):
    folder = Path(folder)
    rows, allc = {}, {}
    for ind in ["自動車", "電機", "商社", "銀行", "食品"]:
        rows[ind], allc[ind] = one(folder, ind)
    tot = lambda k: sum(r[k] for r in rows.values())
    import statistics
    summary = dict(
        A_中央値=statistics.median(r["A"] for r in rows.values()),
        B合計_A合計=[tot("B"), tot("A")],
        B_中央値=statistics.median(r["B"] for r in rows.values()),
        参考_3字以上のB_A=[tot("B3"), tot("B3_A")],
        GHGの札の社=sum(r["A_ghg"] > 0 for r in rows.values()),
        候補の在る社=sum(r["C_candidates"] > 0 for r in rows.values()),
        候補合計=tot("C_candidates"),
        項目の行に数が無い札=tot("C_no_number_line"),
    )
    Path(out).write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))
    Path(cand_out).write_text(json.dumps(allc, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:4])
