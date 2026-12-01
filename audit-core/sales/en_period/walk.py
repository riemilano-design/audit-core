# 便 EP0(期の字): 枠(JPX 英文開示の一覧 2026-10 版・Prime・決算短信 Available・Simultaneously・TDnet)を種 20261201 の順に歩き、
# 中間の決算短信の組(日本語 ZIP つき 2026-10-01〜2026-11-30・英文 PDF は 0〜3 日後)を 150 組で止める。ページを読むだけ。
import sys, json, re, html, time, datetime, random, collections, unicodedata, http.cookiejar, urllib.request, urllib.parse
sys.path.append('/Users/midoriko/Library/Python/3.9/lib/python/site-packages')
import openpyxl
frame, out = sys.argv[1], sys.argv[2]
ws = openpyxl.load_workbook(frame, read_only=True, data_only=True)['English Disclosure']
fr = [str(r[0]) for r in ws.iter_rows(min_row=6, values_only=True) if r[2] == 'Prime' and r[5] == 'Available' and r[6] == 'Simultaneously' and r[7] and 'TDnet' in r[7]]
order = sorted(set(fr)); random.Random(20261201).shuffle(order)
print("frame", len(fr), len(order), flush=True)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(url, data=None):
    with op.open(urllib.request.Request(url, data=data, headers={"User-Agent": UA}), timeout=60) as r: return r.read().decode("utf-8", "replace")
get("https://www2.jpx.co.jp/tseHpFront/JJK020010Action.do?Show=Show")
D = lambda s: datetime.date(*map(int, s.split("/")))
LO, HI = datetime.date(2026, 10, 1), datetime.date(2026, 11, 30)
N = lambda t: unicodedata.normalize("NFKC", t)
EI = ("Six Months", "Six-Month", "Second Quarter", "2nd Quarter", "Interim", "First Half", "Half Year", "Semi-Annual")
EX = ("Correction", "Presentation", "Supplement", "Material", "Notice", "Briefing", "Forecast", "Revision", "Nine", "Three", "First Quarter", "Third Quarter")
jp_ok = lambda t: "決算短信" in t and ("中間" in t or "第2四半期" in t) and "訂正" not in t
en_ok = lambda t: "Financial Results" in t and any(w in t for w in EI) and not any(w in t for w in EX)
def rows(page):
    for m in re.finditer(r"(?s)<tr[^>]*>(.*?)</tr>", page):
        row = m.group(1)
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", "", c))).strip() for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
        if len(cells) < 2 or not re.match(r"\d{4}/\d{2}/\d{2}$", cells[0]): continue
        pdf = re.findall(r"/disc/[0-9A-Z]+/(\d+)\.pdf", row)
        z = re.findall(r"'/[0-9A-Z]+/(\d+)\.zip'", row)
        yield {"d": cells[0], "t": N(cells[1]), "pdf": pdf[0] if pdf else None, "zip": z[0] if z else None}
def pick(rs):
    jp = [r for r in rs if jp_ok(r["t"]) and r["zip"] and LO <= D(r["d"]) <= HI]
    if not jp: return None, "日本語の中間の短信が期間内に無い"
    j = max(jp, key=lambda r: D(r["d"]))
    en = sorted({r["pdf"]: r for r in rs if r["pdf"] and en_ok(r["t"]) and 0 <= (D(r["d"]) - D(j["d"])).days <= 3}.values(), key=lambda r: (D(r["d"]) - D(j["d"])).days)
    if not en: return None, "英文の中間の短信が 3 日以内に無い"
    if len(en) > 1 and en[0]["d"] == en[1]["d"]: return None, "英文の候補が同じ日に 2 本以上"
    return {"jp": j, "en": en[0]}, None
R = {"pairs": [], "skipped": []}; n = 0
for code in order:
    body = urllib.parse.urlencode({"BaseJh": "BaseJh", "mgrCd": code + "0", "jjHisiFlg": "1", "lstDspPg": "1", "dspGs": "10", "souKnsu": "1", "sniMtGmnId": "JJK020010", "dspJnKbn": "0", "dspJnKmkNo": "0"}).encode()
    try: rs = list(rows(get("https://www2.jpx.co.jp/tseHpFront/JJK020030Action.do", body)))
    except Exception as e: rs = []; print("err", n, type(e).__name__, flush=True)
    time.sleep(1); n += 1
    p, why = pick(rs)
    if p: p["code"] = code; R["pairs"].append(p)
    else: R["skipped"].append({"code": code, "why": why, "rows": len(rs)})
    if n % 25 == 0: print(n, "pairs", len(R["pairs"]), flush=True)
    if len(R["pairs"]) >= 150: break
R["walked"] = n
json.dump(R, open(out + "/pairs.json", "w"), ensure_ascii=False, indent=1)
print("walked", n, "pairs", len(R["pairs"]), "skipped", dict(collections.Counter(s["why"] for s in R["skipped"])), "rows0", sum(1 for s in R["skipped"] if not s["rows"]))
