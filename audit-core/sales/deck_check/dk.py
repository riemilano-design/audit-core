# 説明資料の PDF の語(位置つき)と数、短信の主な数の表し方(単位ごとの字)を作る共通の部品。
import sys, re, unicodedata, collections
sys.path.append('/Users/midoriko/Library/Python/3.9/lib/python/site-packages')
import fitz
NUM = re.compile(r"^[△▲▼\-−–(（+＋]*\d{1,3}(?:,\d{3})+(?:\.\d+)?[)）%％]*$|^[△▲▼\-−–(（+＋]*\d+(?:\.\d+)?[)）%％]*$")
def words(pdf):
    """頁ごとの語: (x0, y0, x1, y1, 字)。字は NFKC。"""
    out = []
    d = fitz.open(pdf)
    for pg in d:
        ws = []
        for w in pg.get_text("words"):
            t = unicodedata.normalize("NFKC", w[4]).strip()
            if t: ws.append((w[0], w[1], w[2], w[3], t))
        out.append(ws)
    return out
def numtok(t):
    """語から数の字を取る(金額の候補)。返すのは (桁の字(コンマなし), 小数の桁数, 負か, 率か)。"""
    m = re.match(r"^([△▲▼\-−–(（+＋]*)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?([)）]?)(%?)", t)
    if not m: return None
    rest = t[m.end():]
    if rest and not re.match(r"^(百万円|億円|兆円|千円|円|億|兆|pt|ポイント|倍|年|月|期|日|件|名|人|社|店|%)*$", rest): return None
    neg = any(c in m.group(1) for c in "△▲▼-−–") or ("(" in m.group(1) or "（" in m.group(1))
    return {"int": m.group(2).replace(",", ""), "dec": m.group(3) or "", "neg": neg, "pct": bool(m.group(5)) or rest.startswith("%"), "rest": rest, "comma": "," in m.group(2)}
UNITS = (("百万円", 1e6, (0,)), ("億円", 1e8, (0, 1, 2)), ("十億円", 1e9, (0, 1, 2)), ("千円", 1e3, (0,)), ("兆円", 1e12, (1, 2, 3, 4)))
def forms(v):
    """円の値 v の表し方の一覧: {(桁の字, 小数の字): [(単位, 四捨五入か切り捨てか)]}。符号は別。"""
    out = collections.defaultdict(list); a = abs(v)
    for u, s, decs in UNITS:
        for dc in decs:
            x = a / s * 10 ** dc
            for how, k in (("四捨五入", int(x + 0.5 + 1e-9)), ("切り捨て", int(x + 1e-9))):
                if k == 0: continue
                st = str(k).rjust(dc + 1, "0")
                key = (st[:-dc] if dc else st, st[-dc:] if dc else "")
                if (u, how) not in out[key]: out[key].append((u, how))
    return out
