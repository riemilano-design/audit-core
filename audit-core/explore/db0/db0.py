"""便 DB0: 公開のデータ集の Excel を正本に、説明資料と AI の席の要約の数を照らす(封 SEAL.md)。

使い方(素材は信頼しないので python3 -I):
    python3 -I db0.py e12 <素材の folder> <記録の json>
    python3 -I db0.py screen <素材の folder> <画面の folder(scratchpad)>
    python3 -I db0.py check <素材の folder> <席の答えの folder(scratchpad)> <記録の json> <候補の json(scratchpad)>
素材の folder: <業種>/data.xlsx と <業種>/deck.pdf。記録には数だけ。

走らせる前に決めた解釈(2026-12-02。結果を見る前):
- 符号は字に入れない(説明資料の △ と Excel の負の数を同じ字と見る)。数の字は絶対値で比べる。
- 浮動小数の升は repr の字(末尾の .0 は落とす)。整数の升は整数の字。
- E1 の参考の「億円」の字は、どの升にも round(値 / 100, 1) を 1 桁の小数で当てる(升の単位は分からないので全部に)。
- E3c の「札の付かない数」は、文の字の中の数の字のうち、席が札を付けた数の字(value_text)に無い物。後ろが 年・月・日・期・四半期・Q・カ月・ヶ月 の物、前が 第・FY・Q の物は数えない。
- E3b の一致: 文の数 n、升の値 v、席の倍率 m で |n − |v|×m| ≤ 0.5 × 10^(−n の小数の桁数)。
- E4 の書き換えは乱数の種 20261202 で、社ごとに席の札つきの数から 10 個を選ぶ(同じ数を 2 度選ばない)。
  1 字 4: 最後の数字を (d+1) mod 10 に。桁 3: 小数点が在れば 1 桁右へずらし、無ければ末尾に 0 を足す。
  入れ替え 3: 同じ要約の別の札つきの数の字に替える(字が同じなら次の数)。札・倍率はそのまま。
"""
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

sys.path.append("/Users/midoriko/Library/Python/3.9/lib/python/site-packages")
import fitz  # noqa: E402
import openpyxl  # noqa: E402

INDS = ["通信", "商社", "医薬"]
NUM = re.compile(r"(?<![\d.])\d+(?:\.\d+)?(?![\d])")


def norm(t):
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"(?<=\d),(?=\d{3})", "", t)


def cell_str(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return str(abs(v))
    if isinstance(v, float):
        s = repr(abs(v))
        if "e" in s:
            return None
        return s[:-2] if s.endswith(".0") else s
    return None


def sheets(xlsx):
    wb = openpyxl.load_workbook(xlsx, data_only=True, read_only=True)
    out = {}
    for ws in wb.worksheets:
        grid = {}
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None and hasattr(c, "column"):
                    grid[(c.row, c.column)] = c.value
        out[ws.title] = grid
    return out


def is_yearlike(s):
    return re.fullmatch(r"(19|20)\d\d", s) is not None


def deck_numbers(pdf):
    out = []
    for pg in fitz.open(pdf):
        for m in NUM.finditer(norm(pg.get_text())):
            s = m.group(0)
            if len(s.replace(".", "")) >= 3 and not is_yearlike(s):
                out.append(s)
    return out


def e12(folder, out):
    folder = Path(folder)
    rows = {}
    for ind in INDS:
        sh = sheets(folder / ind / "data.xlsx")
        strs, oku = set(), set()
        num_cells = hdr_ok = 0
        for grid in sh.values():
            for (r, c), v in grid.items():
                s = cell_str(v)
                if s is None:
                    continue
                num_cells += 1
                strs.add(s)
                if s.isdigit():
                    strs.add(s)
                oku.add(f"{round(abs(v) / 100, 1):.1f}")
                left = any(isinstance(grid.get((r, cc)), str) and grid[(r, cc)].strip() for cc in range(1, c))
                up = any(
                    (isinstance(grid.get((rr, c)), str) and grid[(rr, c)].strip())
                    or (isinstance(grid.get((rr, c)), int) and 1900 <= grid[(rr, c)] <= 2100)
                    for rr in range(1, r)
                )
                hdr_ok += left and up
        dn = deck_numbers(folder / ind / "deck.pdf")
        hit = sum(s in strs for s in dn)
        hit_ref = sum((s in strs) or (s in oku) for s in dn)
        rows[ind] = dict(deck_nums=len(dn), E1_hit=hit, E1_ref_hit=hit_ref, xl_num_cells=num_cells, E2_hdr=hdr_ok, sheets=len(sh))
    tot = lambda k: sum(r[k] for r in rows.values())
    summary = dict(
        E1=[tot("E1_hit"), tot("deck_nums")],
        E1_参考_億円も=[tot("E1_ref_hit"), tot("deck_nums")],
        E2=[tot("E2_hdr"), tot("xl_num_cells")],
    )
    Path(out).write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))
    print(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))


def colname(c):
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def screen(folder, outdir):
    folder, outdir = Path(folder), Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for ind in INDS:
        lines = []
        for name, grid in sheets(folder / ind / "data.xlsx").items():
            lines.append(f"### シート「{name}」")
            for (r, c) in sorted(grid):
                v = grid[(r, c)]
                if isinstance(v, str):
                    v = v.replace("\n", " ").strip()
                    if not v:
                        continue
                lines.append(f"{colname(c)}{r}\t{v}")
        (outdir / f"{ind}_screen.txt").write_text("\n".join(lines))
        print(ind, len(lines), sum(len(x) for x in lines))


def parse_tag(tag):
    m = re.fullmatch(r"(.+)!([A-Z]+)(\d+)", tag.strip())
    if not m:
        return None
    col = 0
    for ch in m.group(2):
        col = col * 26 + ord(ch) - 64
    return m.group(1).strip("'「」"), int(m.group(3)), col


def num_ok(n_text, v, m):
    try:
        n = float(norm(n_text).replace(",", ""))
    except ValueError:
        return False
    dec = len(n_text.split(".")[1]) if "." in n_text else 0
    return abs(n - abs(v) * float(m)) <= 0.5 * 10 ** (-dec) + 1e-9


def untagged(summary):
    cnt = tot = 0
    for s in summary:
        txt = norm(s["text"])
        tagged = [norm(x["value_text"]).replace(",", "") for x in s.get("numbers", [])]
        for m in NUM.finditer(txt):
            a, b = txt[max(0, m.start() - 2):m.start()], txt[m.end():m.end() + 3]
            if re.match(r"(年|月|日|期|四半期|Q|カ月|ヶ月)", b) or re.search(r"(第|FY|Q)$", a):
                continue
            tot += 1
            if m.group(0) in tagged:
                tagged.remove(m.group(0))
            else:
                cnt += 1
    return cnt, tot


def check_one(sh, summary):
    res = []
    for si, s in enumerate(summary):
        for x in s.get("numbers", []):
            t = parse_tag(x.get("tag", ""))
            exists = t is not None and t[0] in sh and isinstance(sh[t[0]].get((t[1], t[2])), (int, float)) \
                and not isinstance(sh[t[0]].get((t[1], t[2])), bool)
            in_text = norm(x["value_text"]) in norm(s["text"])
            ok = exists and in_text and num_ok(x["value_text"], sh[t[0]][(t[1], t[2])], x.get("multiplier", 1))
            res.append(dict(s=si, tag=x.get("tag"), value_text=x["value_text"], exists=exists, in_text=in_text, ok=ok))
    return res


def mutate(summary, rng):
    import copy
    sm = copy.deepcopy(summary)
    pool = [(si, ni) for si, s in enumerate(sm) for ni, _ in enumerate(s.get("numbers", []))]
    pick = rng.sample(pool, min(10, len(pool)))
    kinds = ["1字"] * 4 + ["桁"] * 3 + ["入れ替え"] * 3
    done = []
    for (si, ni), kind in zip(pick, kinds):
        x = sm[si]["numbers"][ni]
        old = x["value_text"]
        if kind == "1字":
            idx = max(i for i, ch in enumerate(old) if ch.isdigit())
            new = old[:idx] + str((int(old[idx]) + 1) % 10) + old[idx + 1:]
        elif kind == "桁":
            if "." in old:
                i = old.index(".")
                rest = old[i + 1:]
                new = old[:i] + rest[0] + ("." + rest[1:] if len(rest) > 1 else "")
            else:
                new = old + "0"
        else:
            others = [y["value_text"] for s2 in sm for y in s2.get("numbers", []) if y["value_text"] != old]
            new = others[(si * 7 + ni) % len(others)] if others else old + "0"
        sm[si]["text"] = sm[si]["text"].replace(old, new, 1)
        x["value_text"] = new
        done.append(dict(kind=kind, s=si, n=ni))
    return sm, done


def check(folder, ansdir, out, cand_out):
    folder, ansdir = Path(folder), Path(ansdir)
    rows, cands = {}, {}
    for ind in INDS:
        sh = sheets(folder / ind / "data.xlsx")
        summary = json.loads((ansdir / f"{ind}_answer.json").read_text())["sentences"]
        r = check_one(sh, summary)
        un, tot_nums = untagged(summary)
        rng = random.Random(20261202 + INDS.index(ind))
        msum, done = mutate(summary, rng)
        mr = check_one(sh, msum)
        caught = 0
        for d in done:
            x = msum[d["s"]]["numbers"][d["n"]]
            hit = [y for y in mr if y["s"] == d["s"] and y["tag"] == x.get("tag") and y["value_text"] == x["value_text"]]
            if hit and not hit[0]["ok"]:
                caught += 1
            d["caught"] = bool(hit and not hit[0]["ok"])
        rows[ind] = dict(
            sentences=len(summary), tagged=len(r), E3a=sum(x["exists"] for x in r), E3b=sum(x["ok"] for x in r),
            E3c_untagged=un, text_nums=tot_nums, E4_caught=caught, E4_total=len(done),
            E4_by_kind={k: [sum(d["caught"] for d in done if d["kind"] == k), sum(d["kind"] == k for d in done)] for k in ["1字", "桁", "入れ替え"]},
        )
        cands[ind] = dict(not_ok=[x for x in r if not x["ok"]], mut=done)
    tot = lambda k: sum(r[k] for r in rows.values())
    summary = dict(
        E3a=[tot("E3a"), tot("tagged")], E3b=[tot("E3b"), tot("tagged")],
        E3c=[tot("E3c_untagged"), tot("text_nums")], E4=[tot("E4_caught"), tot("E4_total")],
    )
    old = json.loads(Path(out).read_text()) if Path(out).exists() else {}
    old.update(dict(summary_e34=summary, rows_e34=rows))
    Path(out).write_text(json.dumps(old, ensure_ascii=False, indent=1))
    Path(cand_out).write_text(json.dumps(cands, ensure_ascii=False, indent=1))
    print(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    dict(e12=e12, screen=screen, check=check)[cmd](*a)
